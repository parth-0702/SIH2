"""Doctor-to-doctor transfer helpers (expiry + summaries). No background workers."""
import datetime
import uuid
from typing import Optional

from case_identity import read_identity
from config import (
    TRANSFER_REASON_TYPES,
    TRANSFER_TIMEOUT_NORMAL_HOURS,
    TRANSFER_TIMEOUT_URGENT_MIN,
    URGENT_GRADE_THRESHOLD,
)


def utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def to_iso(value: datetime.datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.timezone.utc)
    return value.astimezone(datetime.timezone.utc).isoformat()


def parse_iso(value) -> Optional[datetime.datetime]:
    if isinstance(value, datetime.datetime):
        return value if value.tzinfo else value.replace(tzinfo=datetime.timezone.utc)
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.astimezone(datetime.timezone.utc)


def is_transfer_urgent(case: dict) -> bool:
    try:
        grade = int(case.get("ai_grade") if case.get("ai_grade") is not None else -1)
    except (TypeError, ValueError):
        grade = -1
    return grade >= URGENT_GRADE_THRESHOLD or bool(case.get("urgent"))


def compute_expires_at(is_urgent: bool, now: Optional[datetime.datetime] = None) -> datetime.datetime:
    now = now or utc_now()
    if is_urgent:
        return now + datetime.timedelta(minutes=TRANSFER_TIMEOUT_URGENT_MIN)
    return now + datetime.timedelta(hours=TRANSFER_TIMEOUT_NORMAL_HOURS)


def new_transfer_id() -> str:
    return str(uuid.uuid4())


def expire_overdue_transfers(db, now: Optional[datetime.datetime] = None) -> int:
    """Mark overdue pending transfer requests expired; leave cases with the sender."""
    now = now or utc_now()
    now_iso = to_iso(now)
    pending = list(db.transfer_requests.find({"status": "pending"}))
    expired = 0
    for row in pending:
        expires = parse_iso(row.get("expires_at"))
        if expires is None or expires > now:
            continue
        result = db.transfer_requests.update_one(
            {"id": row["id"], "status": "pending"},
            {"$set": {"status": "expired", "responded_at": now_iso}},
        )
        if getattr(result, "matched_count", 0) == 0:
            continue
        expired += 1
        db.case_events.insert_one({
            "case_id": row["case_id"],
            "actor_id": None,
            "event_type": "transfer_expired",
            "detail": f"Transfer request {row['id']} expired without a response.",
            "transfer_request_id": row["id"],
            "from_doctor_id": row.get("from_doctor_id"),
            "to_doctor_id": row.get("to_doctor_id"),
            "created_at": now_iso,
        })
    return expired


def transfer_summary(db, row: dict) -> dict:
    """Build an inbox/outbox summary without image or Grad-CAM fields."""
    case = db.cases.find_one({"id": row["case_id"]}) or {}
    sender = db.users.find_one({"id": row.get("from_doctor_id")}, {"name": 1, "place_name": 1, "_id": 0}) or {}
    target = db.users.find_one({"id": row.get("to_doctor_id")}, {"name": 1, "place_name": 1, "_id": 0}) or {}
    return {
        "id": row["id"],
        "case_id": row["case_id"],
        "from_doctor_id": row.get("from_doctor_id"),
        "to_doctor_id": row.get("to_doctor_id"),
        "from_doctor_name": sender.get("name") or "—",
        "to_doctor_name": target.get("name") or "—",
        "patient_name": read_identity(db, case).get("patient_name") or "—",
        "patient_id": case.get("id", "")[:8] if case.get("id") else None,
        "ai_grade": case.get("ai_grade"),
        "is_urgent": bool(row.get("is_urgent")),
        "reason_type": row.get("reason_type"),
        "note": row.get("note") or "",
        "status": row.get("status"),
        "decline_reason": row.get("decline_reason") or "",
        "created_at": row.get("created_at"),
        "responded_at": row.get("responded_at"),
        "expires_at": row.get("expires_at"),
    }


def validate_reason_type(value) -> Optional[str]:
    if value in TRANSFER_REASON_TYPES:
        return value
    return None
