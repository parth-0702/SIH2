"""Patient status email notifications (SMTP outbox). Never blocks API responses."""
from __future__ import annotations

import html
import logging
import os
import smtplib
import ssl
import threading
import time
import uuid
from email.message import EmailMessage
from typing import Callable, Optional
from urllib.error import HTTPError
from urllib.request import urlopen

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from case_identity import with_identity
from config import API_PUBLIC_URL, APP_PUBLIC_URL, SECRET_KEY
from patient_mail import patient_email_button, patient_email_card, sendgrid_request
from private_records import email_lookup_key, seal, unseal

logger = logging.getLogger("netrascreen.notifications")

unsub_signer = URLSafeTimedSerializer(SECRET_KEY, salt="netrascreen-email-unsub-v1")
UNSUB_MAX_AGE_SECONDS = 60 * 60 * 24 * 365  # 1 year
DELIVERY_FIELDS = ("to_email", "subject", "body_text", "body_html")

# Labels for timeline / subjects — no clinical content.
EVENT_LABELS = {
    "case_received": "screening received",
    "doctor_assigned": "doctor assignment updated",
    "case_forwarded": "case forwarded",
    "review_completed": "report ready",
    "referral_advised": "referral advised",
}


def _env_flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).lower() in ("true", "1", "yes")


def _smtp_settings() -> dict:
    return {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": int(os.getenv("SMTP_PORT", "587")),
        # Prefer SMTP_USER (documented in .env.example); SMTP_USERNAME is an accepted alias.
        "user": (os.getenv("SMTP_USER") or os.getenv("SMTP_USERNAME", "")).strip(),
        "password": os.getenv("SMTP_PASSWORD", "").strip(),
        "from_addr": os.getenv("SMTP_FROM", "").strip(),
        "sendgrid_key": os.getenv("SENDGRID_API_KEY", "").strip(),
        "sendgrid_from": (os.getenv("SENDGRID_FROM", "").strip() or os.getenv("SMTP_FROM", "").strip()),
        "use_tls": _env_flag("SMTP_USE_TLS", "true"),
        "enabled": _env_flag("NOTIFICATIONS_ENABLED", "true"),
        "max_attempts": int(os.getenv("NOTIFICATIONS_MAX_ATTEMPTS", "3")),
        "sync": _env_flag("NOTIFICATIONS_SYNC", "false"),
    }


def patient_may_receive_email(case: dict) -> bool:
    email = (case.get("patient_email") or "").strip()
    consent = bool(case.get("email_consent") or case.get("patient_email_consent"))
    opted_out = bool(case.get("email_opt_out"))
    return bool(email) and consent and not opted_out


def first_name(full_name: str) -> str:
    parts = str(full_name or "").strip().split()
    return parts[0] if parts else "Patient"


def make_unsubscribe_token(case_id: str, email: str) -> str:
    return unsub_signer.dumps({
        "case_id": case_id,
        "email_key": email_lookup_key(email),
        "scope": "email-unsub",
    })


def resolve_unsubscribe_token(token: str) -> Optional[dict]:
    try:
        payload = unsub_signer.loads(token, max_age=UNSUB_MAX_AGE_SECONDS)
    except SignatureExpired:
        return None
    except BadSignature:
        return None
    if not isinstance(payload, dict) or payload.get("scope") != "email-unsub":
        return None
    case_id = payload.get("case_id")
    email = payload.get("email")
    email_key = payload.get("email_key")
    if not isinstance(case_id, str) or not case_id:
        return None
    if isinstance(email_key, str) and email_key:
        return {"case_id": case_id, "email_key": email_key}
    if isinstance(email, str) and email:
        return {"case_id": case_id, "email": email.strip().lower()}
    return None


def unsubscribe_url(case_id: str, email: str) -> str:
    token = make_unsubscribe_token(case_id, email)
    base = (API_PUBLIC_URL or APP_PUBLIC_URL).rstrip("/")
    return f"{base}/api/notifications/unsubscribe/{token}"


def _build_bodies(event_type: str, case: dict, context: dict) -> tuple[str, str, str]:
    """Return (subject, plain, html). Never includes grade, diagnosis, notes, or images."""
    raw_name = first_name(case.get("patient_name") or "")
    raw_doctor = str(context.get("doctor_name") or "your assigned doctor")
    raw_hospital = str(context.get("hospital_name") or context.get("doctor_place") or "the eye clinic")
    raw_referral = str(context.get("referral_hospital") or raw_hospital)
    report_url = str(context.get("report_url") or "")
    unsub = unsubscribe_url(case["id"], case["patient_email"])

    name_h = html.escape(raw_name)
    report_h = html.escape(report_url)
    unsub_h = html.escape(unsub)

    if event_type == "case_received":
        subject = "Netra-Screen: your eye screening was received"
        en_para = (
            f"Your eye screening has been received and is being routed for clinical review. "
            f"It has been assigned to {raw_doctor} at {raw_hospital}. "
            f"You will receive another message when the review is complete."
        )
        hi_para = (
            f"आपकी आँखों की जाँच प्राप्त हो गई है और डॉक्टर समीक्षा के लिए भेजी जा रही है। "
            f"यह {raw_hospital} के {raw_doctor} को सौंपी गई है।"
        )
    elif event_type in ("doctor_assigned", "case_forwarded"):
        subject = "Netra-Screen: your screening was assigned to a doctor"
        en_para = f"Your screening case has been moved to {raw_doctor} at {raw_hospital} for review."
        hi_para = f"आपका केस समीक्षा के लिए {raw_hospital} के {raw_doctor} को सौंपा गया है।"
    elif event_type == "review_completed":
        subject = "Netra-Screen: your screening report is ready"
        en_intro = "Your eye screening review is complete."
        hi_intro = "आपकी आँखों की जाँच की समीक्षा पूरी हो गई है।"
        en_help = "Please discuss the report with your clinician if you have questions."
        hi_help = "कोई सवाल हो तो अपने डॉक्टर से बात करें।"
        en_link = f"Open your secure report: {report_url}" if report_url else "Contact your clinic to get your report."
        hi_link = f"सुरक्षित रिपोर्ट यहाँ देखें: {report_url}" if report_url else "रिपोर्ट पाने के लिए अपने क्लिनिक से संपर्क करें।"
        en_para = f"{en_intro}\n{en_link}\n{en_help}"
        hi_para = f"{hi_intro}\n{hi_link}\n{hi_help}"
    elif event_type == "referral_advised":
        subject = "Netra-Screen: please visit the referral hospital soon"
        en_para = (
            f"Your reviewing doctor has advised a referral. "
            f"Please visit {raw_referral} soon for further care. Secure report: {report_url}"
        )
        hi_para = (
            f"डॉक्टर ने रेफ़रल की सलाह दी है। कृपया जल्द {raw_referral} जाएँ। रिपोर्ट: {report_url}"
        )
    else:
        subject = "Netra-Screen update"
        en_para = "There is a status update for your screening case."
        hi_para = "आपके स्क्रीनिंग केस की स्थिति अपडेट हुई है।"

    plain = (
        f"Hello {raw_name},\n\n{en_para}\n\n"
        f"नमस्ते {raw_name},\n{hi_para}\n\n"
        f"This is an automated message, not medical advice.\n"
        f"Unsubscribe from emails for this case: {unsub}\n"
        f"यह स्वचालित संदेश है, चिकित्सा सलाह नहीं।\n"
    )
    if event_type == "review_completed":
        button = patient_email_button("Open secure report", report_url) if report_url else ""
        fallback = (
            f'<p style="font-size:13px;line-height:1.6;overflow-wrap:anywhere;word-break:break-all">'
            f'<strong>Button not working?</strong><br>Copy this private link into your browser.<br>'
            f'<a href="{report_h}" style="color:#237d68">{report_h}</a></p>'
            if report_url else f'<p style="line-height:1.6">{html.escape(en_link)}</p>'
        )
        hi_access = (
            f'<a href="{report_h}" style="color:#237d68">सुरक्षित रिपोर्ट खोलें</a>'
            if report_url else html.escape(hi_link)
        )
        content = f'''<p style="line-height:1.6">{en_intro} {en_help}</p>
{button}
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" bgcolor="#f4faf6"
 style="margin:20px 0;border:1px solid #c9dfd4;border-radius:12px">
<tr><td lang="hi" style="padding:16px;font-size:14px;line-height:1.6">
<strong>नमस्ते {name_h}</strong><br>{hi_intro} {hi_help}<br>{hi_access}
</td></tr></table>
{fallback}'''
        footer = (
            'This is an automated message, not medical advice.<br>'
            f'<a href="{unsub_h}" style="color:#237d68">Unsubscribe from emails for this case</a>'
        )
        return subject, plain, patient_email_card(
            subject, "SCREENING UPDATE", "Your screening report is ready.", f"Hello {raw_name},",
            content, footer,
        )

    report_link = (
        f'<p><a href="{report_h}">Open secure report</a></p>' if report_url else ""
    )
    html_body = (
        "<!DOCTYPE html><html><body style=\"font-family:sans-serif;line-height:1.5;color:#1a2b36\">"
        f"<p>Hello {name_h},</p>"
        f"<p>{html.escape(en_para)}</p>"
        f"{report_link}"
        f"<p>नमस्ते {name_h}<br>{html.escape(hi_para)}</p>"
        "<hr>"
        "<p style=\"font-size:12px;color:#566\">This is an automated message, not medical advice.<br>"
        f"<a href=\"{unsub_h}\">Unsubscribe from emails for this case</a></p>"
        "</body></html>"
    )
    return subject, plain, html_body


def _forbidden_clinical_leak(text: str) -> bool:
    lowered = text.lower()
    banned = (
        "grade 0", "grade 1", "grade 2", "grade 3", "grade 4",
        "npdr", "proliferative", "diabetic retinopathy", "diagnosis",
        "grad-cam", "confidence",
    )
    return any(token in lowered for token in banned)


def _record_case_event(db, case_id: str, event_type: str, status: str, error: str = ""):
    label = EVENT_LABELS.get(event_type, event_type.replace("_", " "))
    if status == "sent":
        detail = f"Email sent: {label}"
    elif status == "failed":
        detail = f"Email failed: {label}" + (f" ({error[:120]})" if error else "")
    elif status == "skipped":
        detail = f"Email skipped: {label}" + (f" ({error[:120]})" if error else "")
    else:
        detail = f"Email {status}: {label}"
    db.case_events.insert_one({
        "case_id": case_id,
        "actor_id": None,
        "event_type": "email_notification",
        "detail": detail,
        "notification_event": event_type,
        "notification_status": status,
        "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    })


def _send_smtp(msg: EmailMessage) -> None:
    cfg = _smtp_settings()
    with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15) as smtp:
        if cfg["use_tls"]:
            smtp.starttls(context=ssl.create_default_context())
        if cfg["user"]:
            smtp.login(cfg["user"], cfg["password"])
        smtp.send_message(msg)


def _send_notification(msg: EmailMessage) -> None:
    cfg = _smtp_settings()
    if not (cfg["sendgrid_key"] and cfg["sendgrid_from"]):
        _send_smtp(msg)
        return
    plain = msg.get_body(preferencelist=("plain",))
    html_part = msg.get_body(preferencelist=("html",))
    request = sendgrid_request(
        cfg["sendgrid_key"], cfg["sendgrid_from"], str(msg["To"]), str(msg["Subject"]),
        plain.get_content() if plain else "", html_part.get_content() if html_part else None,
    )
    try:
        with urlopen(request, timeout=10) as response:
            if response.status != 202:
                raise RuntimeError(f"SendGrid did not accept notification (HTTP {response.status})")
    except HTTPError as exc:
        raise RuntimeError(f"SendGrid did not accept notification (HTTP {exc.code})") from None


def _deliver_row(db, row: dict, send_fn: Optional[Callable[[EmailMessage], None]] = None) -> dict:
    """Attempt delivery with retries; update outbox row in place."""
    send_fn = send_fn or _send_notification
    cfg = _smtp_settings()
    attempts = int(row.get("attempts") or 0)
    last_error = ""
    if "delivery_payload" in row:
        row = {**row, **unseal("notification", row["id"], row["delivery_payload"])}
    while attempts < cfg["max_attempts"]:
        attempts += 1
        try:
            msg = EmailMessage()
            msg["From"] = cfg["from_addr"]
            msg["To"] = row["to_email"]
            msg["Subject"] = row["subject"]
            msg.set_content(row.get("body_text") or "")
            if row.get("body_html"):
                msg.add_alternative(row["body_html"], subtype="html")
            if _forbidden_clinical_leak(row.get("body_text") or "") or _forbidden_clinical_leak(row.get("subject") or ""):
                raise RuntimeError("Email body failed privacy check")
            send_fn(msg)
            now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
            db.notifications.update_one(
                {"id": row["id"]},
                {"$set": {"status": "sent", "attempts": attempts, "error": "", "sent_at": now}},
            )
            _record_case_event(db, row["case_id"], row["event_type"], "sent")
            row["status"] = "sent"
            row["attempts"] = attempts
            return row
        except Exception as exc:
            last_error = f"Mail delivery failed ({type(exc).__name__})"
            logger.warning("Notification %s attempt %s failed: %s", row["id"], attempts, last_error)
            db.notifications.update_one(
                {"id": row["id"]},
                {"$set": {"status": "failed", "attempts": attempts, "error": last_error}},
            )
            if attempts < cfg["max_attempts"]:
                time.sleep(0.05 * attempts)
    _record_case_event(db, row["case_id"], row["event_type"], "failed", last_error)
    row["status"] = "failed"
    row["attempts"] = attempts
    row["error"] = last_error
    return row


def enqueue_patient_email(
    db,
    case: dict,
    event_type: str,
    *,
    dedupe_suffix: str = "",
    context: Optional[dict] = None,
    sync: Optional[bool] = None,
) -> Optional[dict]:
    """
    Queue a patient status email. Returns the outbox row or None if not eligible / duplicate.
    Case creation and other API handlers must never fail because of this function.
    """
    try:
        if event_type not in EVENT_LABELS:
            logger.error("Unknown notification event_type=%s", event_type)
            return None
        case = with_identity(db, case)
        if not patient_may_receive_email(case):
            return None

        context = dict(context or {})
        to_email = str(case["patient_email"]).strip().lower()
        dedupe_key = f"{case['id']}:{event_type}:{dedupe_suffix or 'default'}"
        subject, plain, html_body = _build_bodies(event_type, case, context)

        now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        row = {
            "id": str(uuid.uuid4()),
            "case_id": case["id"],
            "event_type": event_type,
            "to_email": to_email,
            "subject": subject,
            "body_text": plain,
            "body_html": html_body,
            "status": "queued",
            "attempts": 0,
            "error": "",
            "dedupe_key": dedupe_key,
            "created_at": now,
            "sent_at": None,
        }

        existing = db.notifications.find_one({"dedupe_key": dedupe_key})
        if existing:
            logger.info("Skipping duplicate notification %s", dedupe_key)
            return None
        try:
            stored = {key: value for key, value in row.items() if key not in DELIVERY_FIELDS}
            stored["delivery_payload"] = seal("notification", row["id"], {key: row[key] for key in DELIVERY_FIELDS})
            db.notifications.insert_one(stored)
        except Exception as exc:
            if "duplicate" in str(exc).lower() or getattr(exc, "code", None) == 11000:
                logger.info("Skipping duplicate notification %s", dedupe_key)
                return None
            raise

        cfg = _smtp_settings()
        transport_configured = (cfg["sendgrid_key"] and cfg["sendgrid_from"]) or (cfg["host"] and cfg["from_addr"])
        if not cfg["enabled"] or not transport_configured:
            reason = "notifications disabled" if not cfg["enabled"] else "Mail delivery not configured"
            logger.info("Notification %s skipped (%s)", row["id"], reason)
            db.notifications.update_one(
                {"id": row["id"]},
                {"$set": {"status": "skipped", "error": reason, "attempts": 0}},
            )
            _record_case_event(db, case["id"], event_type, "skipped", reason)
            row["status"] = "skipped"
            row["error"] = reason
            return row

        run_sync = cfg["sync"] if sync is None else sync

        def _job():
            try:
                fresh = db.notifications.find_one({"id": row["id"]}) or row
                _deliver_row(db, fresh)
            except Exception:
                logger.exception("Background notification delivery crashed for %s", row["id"])

        if run_sync:
            _job()
            return {**(db.notifications.find_one({"id": row["id"]}) or row),
                    **{key: row[key] for key in DELIVERY_FIELDS}}

        threading.Thread(target=_job, name=f"notify-{row['id'][:8]}", daemon=True).start()
        return row
    except Exception:
        logger.exception("enqueue_patient_email failed (ignored)")
        return None


def notify_case_received(db, case: dict, doctor: Optional[dict] = None):
    doctor = doctor or {}
    return enqueue_patient_email(
        db, case, "case_received",
        dedupe_suffix="create",
        context={
            "doctor_name": doctor.get("name") or case.get("doctor_name"),
            "hospital_name": doctor.get("place_name") or case.get("doctor_place"),
            "doctor_place": doctor.get("place_name") or case.get("doctor_place"),
        },
    )


def notify_doctor_moved(db, case: dict, *, event_type: str, doctor: dict, unique_part: str):
    """Used for HW forward (case_forwarded) and accepted transfer (doctor_assigned)."""
    return enqueue_patient_email(
        db, case, event_type,
        dedupe_suffix=unique_part,
        context={
            "doctor_name": doctor.get("name"),
            "hospital_name": doctor.get("place_name"),
            "doctor_place": doctor.get("place_name"),
        },
    )


def notify_review_completed(db, case: dict, report_url: str, *, referred: bool = False, referral_hospital: str = ""):
    enqueue_patient_email(
        db, case, "review_completed",
        dedupe_suffix="review",
        context={"report_url": report_url},
    )
    if referred:
        enqueue_patient_email(
            db, case, "referral_advised",
            dedupe_suffix="referral",
            context={
                "report_url": report_url,
                "referral_hospital": referral_hospital or case.get("doctor_place") or "the referral hospital",
            },
        )
