"""
routing.py — Haversine-based doctor assignment with overflow handling.

All calculations use only Python stdlib math. No paid APIs.
"""
import math
from contextlib import nullcontext
from typing import Optional
from db import db
from config import OVERFLOW_THRESHOLD


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return distance in kilometres between two lat/lon points."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def assign_doctor(case_lat: float, case_lon: float, conn=None, simulated_by=None) -> tuple[int, str]:
    """
    Find the nearest available doctor.
    Skip doctors whose pending count >= OVERFLOW_THRESHOLD.
    If all are over threshold, assign to the doctor with the smallest queue.

    Returns (doctor_id, routing_note).
    """
    with (nullcontext(conn) if conn is not None else db()) as conn:
        doctors = conn.execute(
            "SELECT id, name, place_name, latitude, longitude FROM users WHERE role = 'doctor'"
        ).fetchall()
        if not doctors:
            raise RuntimeError("No doctors seeded in database.")

        # Count pending cases per doctor
        pending = {}
        for doc in doctors:
            scope = "simulated=0" if simulated_by is None else "simulated=1 AND health_worker_id=?"
            args = (doc["id"],) if simulated_by is None else (doc["id"], simulated_by)
            count = conn.execute(
                f"SELECT COUNT(*) FROM cases WHERE assigned_doctor_id = ? AND status = 'Pending' AND {scope}", args
            ).fetchone()[0]
            pending[doc["id"]] = count

    # Sort by distance
    ranked = sorted(
        doctors,
        key=lambda d: haversine_km(case_lat, case_lon, d["latitude"], d["longitude"]),
    )

    skipped_notes = []
    chosen = None
    for doc in ranked:
        dist_km = haversine_km(case_lat, case_lon, doc["latitude"], doc["longitude"])
        if pending[doc["id"]] < OVERFLOW_THRESHOLD:
            chosen = doc
            note = f"Assigned to {doc['name']} ({doc['place_name']}, {dist_km:.0f} km away)."
            if skipped_notes:
                note += " Skipped: " + "; ".join(skipped_notes) + "."
            return doc["id"], note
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
    return fallback["id"], note
