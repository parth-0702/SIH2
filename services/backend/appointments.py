import datetime as dt


def validate_appointment(value):
    if not isinstance(value, dict) or set(value) - {"date", "notes"}:
        raise ValueError("Enter an appointment date and optional patient instructions.")
    date = value.get("date")
    notes = value.get("notes", "")
    if not isinstance(date, str):
        raise ValueError("Choose an appointment date.")
    try:
        if dt.date.fromisoformat(date).isoformat() != date:
            raise ValueError
    except ValueError:
        raise ValueError("Choose a valid appointment date.") from None
    if not isinstance(notes, str) or len(notes.strip()) > 2000:
        raise ValueError("Appointment notes must be at most 2000 characters.")
    return {"date": date, "notes": notes.strip()}


def patient_appointment(case, plan):
    """An explicit appointment takes precedence over an older follow-up date."""
    appointment = (case or {}).get("next_appointment")
    if appointment:
        return {"date": appointment["date"], "notes": appointment.get("notes", "")}
    date = ((plan or {}).get("plan") or {}).get("follow_up_date")
    return {"date": date, "notes": ""} if date else None
