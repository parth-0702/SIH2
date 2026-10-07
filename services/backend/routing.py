"""
routing.py — Haversine-based doctor assignment with overflow handling backed by MongoDB.
All distance calculations use Python stdlib math. No paid APIs.
"""
import math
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
    return R * 2 * math.asin(math.sqrt(a))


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
