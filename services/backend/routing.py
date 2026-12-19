"""
routing.py — Haversine-based doctor assignment with overflow handling backed by MongoDB.
All distance calculations use Python stdlib math. No paid APIs.
"""
import json
import math
from pathlib import Path
from typing import Optional, Tuple
from db import get_db
from config import OVERFLOW_THRESHOLD


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return distance in kilometres between two lat/lon points using the haversine formula."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.asin(math.sqrt(min(1, a)))


def pending_case_query(doctor_id) -> dict:
    """Pending-queue filter shared with doctor dashboards (`/api/doc/cases`)."""
    return {
        "assigned_doctor_id": doctor_id,
        "status": "Pending",
    }


def pending_case_count(database, doctor_id) -> int:
    """Count pending cases for a doctor using the same filter as doctor dashboards."""
    return database.cases.count_documents(pending_case_query(doctor_id))


def _valid_coordinates(lat, lon) -> bool:
    if isinstance(lat, bool) or isinstance(lon, bool):
        return False
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    return math.isfinite(lat_f) and math.isfinite(lon_f) and -90 <= lat_f <= 90 and -180 <= lon_f <= 180


EYE_HOSPITALS = json.loads((Path(__file__).parent / "seed" / "eye_hospitals.json")
                           .read_text(encoding="utf-8"))["facilities"]


def referral_directory(database):
    """Excluded facilities stay off the routing list until explicitly restored."""
    settings = database.referral_settings
    exclusions = {doc["_id"] for doc in settings.find({"excluded": True}, {"_id": 1})}
    return [dict(site, active=site.get("active", True) and site["osm"] not in exclusions)
            for site in EYE_HOSPITALS]


def nearest_referral_facility(case, hospitals=None):
    """Rank the local eye-hospital directory without sharing a patient's location."""
    lat, lon = case.get("patient_latitude"), case.get("patient_longitude")
    if not _valid_coordinates(lat, lon):
        return None
    candidates = []
    for site in EYE_HOSPITALS if hospitals is None else hospitals:
        if (site.get("active", True) is not True or not site.get("name")
                or not _valid_coordinates(site.get("latitude"), site.get("longitude"))):
            continue
        distance = haversine_km(float(lat), float(lon), float(site["latitude"]), float(site["longitude"]))
        candidates.append((distance, site))
    if not candidates:
        return None
    distance, site = min(candidates, key=lambda row: (row[0], row[1]["name"]))
    return {"facility": site["name"], "area": site["area"], "distance_km": round(distance, 1),
            "selection": "nearest_eye_hospital", "osm": site["osm"]}


def build_forward_options(
    doctors: list,
    pending_counts: dict,
    patient_lat,
    patient_lon,
    current_doctor_id,
) -> dict:
    """Build sorted doctor forward options from patient coordinates.

    When patient coordinates are valid, sort by ascending distance_km and mark the
    nearest doctor who is not the current assignee as recommended. When location is
    missing, sort by name with distance_km=null and no recommendation.
    """
    location_missing = not _valid_coordinates(patient_lat, patient_lon)
    options = []
    for doc in doctors:
        doctor_id = doc["id"]
        pending = int(pending_counts.get(doctor_id, 0))
        distance_km = None
        if not location_missing:
            distance_km = round(
                haversine_km(
                    float(patient_lat),
                    float(patient_lon),
                    float(doc["latitude"]),
                    float(doc["longitude"]),
                ),
                1,
            )
        options.append({
            "doctor_id": doctor_id,
            "name": doc.get("name") or "",
            "hospital": doc.get("place_name") or "",
            "place_name": doc.get("place_name") or "",
            "distance_km": distance_km,
            "pending_cases": pending,
            "is_at_capacity": pending >= OVERFLOW_THRESHOLD,
            "is_current": doctor_id == current_doctor_id,
            "is_recommended": False,
        })

    if location_missing:
        options.sort(key=lambda row: (row["name"].lower(), row["doctor_id"]))
    else:
        options.sort(key=lambda row: (
            row["distance_km"] if row["distance_km"] is not None else math.inf,
            row["name"].lower(),
            row["doctor_id"],
        ))
        for row in options:
            if not row["is_current"]:
                row["is_recommended"] = True
                break

    return {
        "location_missing": location_missing,
        "overflow_threshold": OVERFLOW_THRESHOLD,
        "doctors": options,
    }


def assign_doctor(
    case_lat: float,
    case_lon: float,
    db=None,
    simulated_by: Optional[int] = None,
    return_details: bool = False,
) -> Tuple[int, str] | Tuple[int, str, dict]:
    """
    Find the nearest available doctor.
    Skip doctors whose pending case count >= OVERFLOW_THRESHOLD.
    If all doctors are over threshold, assign to the doctor with the smallest pending queue.

    Returns (doctor_id, routing_note).
    """
    database = db if db is not None else get_db()

    doctors = list(database.users.find(
        {"role": "doctor"},
        {"id": 1, "name": 1, "place_name": 1, "latitude": 1, "longitude": 1, "_id": 0}
    ))
    if not doctors:
        raise RuntimeError("No doctors seeded in database.")

    # Count pending cases per doctor
    pending = {}
    for doc in doctors:
        doc_id = doc["id"]
        if simulated_by is None:
            query = {
                "assigned_doctor_id": doc_id,
                "status": "Pending",
                "simulated": {"$ne": 1},
            }
        else:
            query = {
                "assigned_doctor_id": doc_id,
                "status": "Pending",
                "simulated": 1,
                "health_worker_id": simulated_by,
            }
        count = database.cases.count_documents(query)
        pending[doc_id] = count

    # Sort by distance
    ranked = sorted(
        doctors,
        key=lambda d: haversine_km(case_lat, case_lon, d["latitude"], d["longitude"]),
    )

    skipped_notes = []
    for doc in ranked:
        dist_km = haversine_km(case_lat, case_lon, doc["latitude"], doc["longitude"])
        if pending[doc["id"]] < OVERFLOW_THRESHOLD:
            note = f"Assigned to {doc['name']} ({doc['place_name']}, {dist_km:.0f} km away)."
            if skipped_notes:
                note += " Skipped: " + "; ".join(skipped_notes) + "."
            details = {
                "distance_km": round(dist_km, 3),
                "pending_count": pending[doc["id"]],
                "overflow_threshold": OVERFLOW_THRESHOLD,
                "queue_counts": {str(key): value for key, value in pending.items()},
                "skipped": list(skipped_notes),
                "fallback": False,
            }
            return (doc["id"], note, details) if return_details else (doc["id"], note)
        else:
            skipped_notes.append(
                f"{doc['name']}'s queue full ({pending[doc['id']]} pending)"
            )

    # Everyone is over threshold — pick smallest queue
    fallback = min(ranked, key=lambda d: pending[d["id"]])
    dist_km = haversine_km(case_lat, case_lon, fallback["latitude"], fallback["longitude"])
    note = (
        f"All doctors at capacity. Assigned to {fallback['name']} "
        f"({fallback['place_name']}, {dist_km:.0f} km away, "
        f"{pending[fallback['id']]} pending). "
        "Skipped: " + "; ".join(skipped_notes) + "."
    )
    details = {
        "distance_km": round(dist_km, 3),
        "pending_count": pending[fallback["id"]],
        "overflow_threshold": OVERFLOW_THRESHOLD,
        "queue_counts": {str(key): value for key, value in pending.items()},
        "skipped": list(skipped_notes),
        "fallback": True,
    }
    return (fallback["id"], note, details) if return_details else (fallback["id"], note)
