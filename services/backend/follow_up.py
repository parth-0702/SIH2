"""Derive a follow-up from site-approved grade configuration after review."""
from datetime import timedelta


def apply_grade_follow_up(db, grade, plan, review_time):
    if plan.get("follow_up_date"):
        return plan
    template = db.care_templates.find_one({
        "scope": "grade", "grade": grade, "status": "active", "clinically_validated": True,
    })
    follow_up = ((template or {}).get("config") or {}).get("follow_up") or {}
    interval = follow_up.get("interval_days")
    if type(interval) is not int or not 1 <= interval <= 730:
        return plan
    due = review_time.date() + timedelta(days=interval)
    return {**plan, "follow_up_date": due.isoformat(),
            "follow_up_interval": plan.get("follow_up_interval") or f"{interval} days"}
