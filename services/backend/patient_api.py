"""Clinician-led patient handoff and narrowly scoped patient API."""
import datetime as dt
import hashlib
import hmac
import logging
import os
import re
import secrets
import smtplib
import ssl
import uuid
from email.message import EmailMessage
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

import bcrypt
from flask import Blueprint, g, jsonify, request
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from auth import make_token, role_required
from case_identity import REFERENCE, reference_filter, with_identity
from config import SECRET_KEY
from db import doc_to_dict, get_db
from config_schema import validate_config
from config_resolver import resolve_patient_config
from patient_mail import build_patient_mail, onboarding_settings, sendgrid_request
from private_records import PrivateDataUnavailable, email_lookup_key, invitation_context, invitation_email, seal

bp = Blueprint("patient", __name__, url_prefix="/api/v1")
logger = logging.getLogger("netrascreen.patient")
UTC = dt.timezone.utc
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PLAN_TEXT = ("clinical_findings", "follow_up_date", "follow_up_interval", "referral_instructions",
             "activity_clearance", "activity_restrictions", "glucose_instructions", "nutrition_guidance",
             "precautions", "prescription", "medication_schedule")
KINDS = {"glucose", "hba1c", "meal", "steps", "activity", "exercise", "note"}


def now():
    return dt.datetime.now(UTC)


def stamp():
    return now().isoformat()


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def error(message, status=400):
    return jsonify({"error": message}), status


@bp.before_request
def validate_json_body():
    if not request.is_json:
        return
    # Older patient apps advertise JSON on bodyless reads.
    if request.method in {"GET", "HEAD"} and not request.get_data(cache=True):
        return
    if not isinstance(request.get_json(silent=True), dict):
        return error("JSON object required")


def paging(default=30, maximum=100):
    try:
        limit = int(request.args.get("limit", default))
        offset = int(request.args.get("offset", 0))
    except (TypeError, ValueError):
        raise ValueError("limit and offset must be integers")
    if not 1 <= limit <= maximum or not 0 <= offset <= 100000:
        raise ValueError("Invalid limit or offset")
    return limit, offset


def normalize_email(value):
    """Lowercase/trim email; reject empty-control chars, spaces, and invalid formats."""
    raw = str(value or "")
    if any(ch in raw for ch in ("\n", "\r", "\0", "\t")):
        raise ValueError("Email must not contain spaces or line breaks")
    value = raw.strip().lower()
    if not value:
        return ""
    if " " in value or len(value) > 254 or not EMAIL.fullmatch(value):
        raise ValueError("Enter a valid email address with no spaces or line breaks")
    return value


def validate_plan(value):
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ValueError("care_plan must be an object")
    unknown = set(value) - set(PLAN_TEXT) - {"approved_activities", "step_goal", "glucose_targets", "config"}
    if unknown:
        raise ValueError("Unsupported care plan field")
    plan = {}
    for key in PLAN_TEXT:
        item = value.get(key)
        if item is not None:
            if not isinstance(item, str) or len(item) > 2000:
                raise ValueError(f"Invalid {key}")
            plan[key] = item.strip()
    if plan.get("activity_clearance") and plan["activity_clearance"] not in ("none", "limited", "approved"):
        raise ValueError("Invalid activity clearance")
    if plan.get("follow_up_date"):
        try:
            dt.date.fromisoformat(plan["follow_up_date"])
        except ValueError:
            raise ValueError("Follow-up date must be YYYY-MM-DD")
    activities = value.get("approved_activities", [])
    if not isinstance(activities, list) or len(activities) > 20 or any(not isinstance(a, str) or len(a) > 100 for a in activities):
        raise ValueError("Invalid approved activities")
    plan["approved_activities"] = [a.strip() for a in activities if a.strip()]
    goal = value.get("step_goal")
    if goal is not None:
        if type(goal) is not int or not 1 <= goal <= 50000:
            raise ValueError("Invalid step goal")
        plan["step_goal"] = goal
    targets = value.get("glucose_targets")
    if targets is not None:
        if not isinstance(targets, dict) or len(targets) > 10 or any(not isinstance(k, str) or not isinstance(v, str) or len(v) > 100 for k, v in targets.items()):
            raise ValueError("Invalid glucose targets")
        plan["glucose_targets"] = targets
    if plan.get("medication_schedule") and not plan.get("prescription"):
        raise ValueError("Medication schedule needs an entered prescription")
    if "config" in value:
        errors = validate_config(value["config"])
        if errors:
            raise ValueError("Invalid doctor-confirmed configuration")
        plan["config"] = value["config"]
    return plan


def _token(db, patient_id, kind, case_id=None):
    raw = secrets.token_urlsafe(32)
    binding = {}
    if kind == "reset":
        user = db.users.find_one({"patient_id": patient_id, "role": "patient"}, {"session_version": 1})
        binding["session_version"] = (user or {}).get("session_version", 0)
    db.patient_tokens.insert_one({"token_hash": digest(raw), "patient_id": patient_id, "kind": kind,
                                  "expires_at": now() + dt.timedelta(hours=24 if kind == "activation" else 1),
                                  "used_at": None, "case_id": case_id, **binding})
    return raw


def _send_mail(email, raw, kind):
    host = os.getenv("SMTP_HOST", "").strip()
    api_key = os.getenv("SENDGRID_API_KEY", "").strip()
    smtp_sender = os.getenv("SMTP_FROM", "").strip()
    sendgrid_sender = os.getenv("SENDGRID_FROM", "").strip()
    sender = (sendgrid_sender or smtp_sender) if api_key else (smtp_sender or sendgrid_sender)
    # Prefer SMTP_USER (.env.example); SMTP_USERNAME is an accepted alias.
    username = (os.getenv("SMTP_USER") or os.getenv("SMTP_USERNAME", "")).strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    if not sender or not (api_key or host):
        return "delivery_not_configured"
    subject, plain, html = build_patient_mail(raw, kind)
    if api_key:
        mail = sendgrid_request(api_key, sender, email, subject, plain, html)
        try:
            with urlopen(mail, timeout=10) as response:
                if response.status == 202:
                    return "sent"
                logger.warning("SendGrid did not accept invitation (HTTP %s)", response.status)
        except HTTPError as exc:
            logger.warning("SendGrid did not accept invitation (HTTP %s)", exc.code)
        except (URLError, TimeoutError, OSError) as exc:
            logger.warning("SendGrid invitation request failed (%s)", type(exc).__name__)
        return "failed"

    msg = EmailMessage()
    msg["From"], msg["To"] = sender, email
    msg["Subject"] = subject
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if username:
                smtp.login(username, password)
            smtp.send_message(msg)
        return "sent"
    except Exception as exc:
        logger.error("Invitation delivery failed (%s)", type(exc).__name__)
        return "failed"


@bp.get("/patient/onboarding")
def patient_onboarding():
    """Public installation configuration only; no patient data or credentials."""
    response = jsonify(onboarding_settings())
    response.headers["Cache-Control"] = "no-store"
    return response


def find_patient_account(db, email, *, allow_legacy_login=False):
    if not email:
        return None
    legacy = {"patient_email": email, "patient_identity": {"$exists": False},
              "patient_email_key": {"$exists": False}}
    try:
        lookup = email_lookup_key(email)
    except PrivateDataUnavailable:
        # Only pre-migration accounts can be resolved without the protected index.
        # Fail closed if the database also contains indexed patient accounts.
        if not allow_legacy_login or db.users.find_one(
            {"role": "patient", "patient_email_key": {"$exists": True}}, {"_id": 1}
        ):
            raise
        return db.users.find_one({"role": "patient", **legacy})
    return db.users.find_one({"role": "patient", "$or": [{"patient_email_key": lookup}, legacy]})


def save_invitation(db, patient_id, email, status, case_id=None):
    row = {"patient_id": patient_id, "status": status, "created_at": stamp(), "updated_at": stamp()}
    if case_id is not None:
        row["case_id"] = case_id
    row["email_payload"] = seal("invitation", invitation_context(row), {"email": email})
    db.patient_invitations.insert_one(row)


def finalize_case(db, case, doctor_id, plan, suggestion=None, exercise_assessment=None, review_snapshot=None):
    case = with_identity(db, case)
    """Called only after a successful doctor decision. Idempotent patient account handoff."""
    case_id = case["id"]
    latest = db.care_plans.find_one({"case_id": case_id}, sort=[("version", -1)])
    review_changed = review_snapshot is not None and any(
        ((latest or {}).get("review_snapshot") or {}).get(key) != review_snapshot.get(key)
        for key in ("doctor_grade", "eye_grades", "doctor_note", "referral_note", "decision"))
    if not latest or latest["plan"] != plan or suggestion is not None or review_changed or (exercise_assessment is not None and latest.get("exercise_assessment") != exercise_assessment):
        version = (latest["version"] + 1) if latest else 1
        approved_at = stamp()
        db.care_plans.insert_one({"case_id": case_id, "version": version, "plan": plan,
                                  "author_id": doctor_id, "created_at": approved_at,
                                  "approved_at": approved_at, "suggestion": suggestion,
                                  **({"exercise_assessment": exercise_assessment} if exercise_assessment is not None else {}),
                                  **({"review_snapshot": review_snapshot} if review_snapshot is not None else {})})
        db.cases.update_one({"id": case_id}, {"$set": {"care_plan_version": version}})
    consent = bool(case.get("email_consent") or case.get("patient_email_consent"))
    if not consent or not case.get("patient_email") or case.get("email_opt_out"):
        patient_id = case.get("patient_id") or str(uuid.uuid4())
        db.patients.update_one({"id": patient_id}, {"$setOnInsert": {"id": patient_id, "created_at": stamp()}}, upsert=True)
        db.cases.update_one({"id": case_id, "patient_id": {"$exists": False}}, {"$set": {"patient_id": patient_id}})
        return "no_email_consent"
    email = case["patient_email"]
    user = find_patient_account(db, email)
    if not user:
        counter = db.counters.find_one_and_update({"_id": "user_id"}, {"$max": {"value":
            (db.users.find_one(sort=[("id", -1)], projection={"id": 1}) or {"id": 0})["id"]}}, upsert=True,
            return_document=ReturnDocument.AFTER)
        counter = db.counters.find_one_and_update({"_id": "user_id"}, {"$inc": {"value": 1}},
                                                  return_document=ReturnDocument.AFTER)
        patient_id = str(uuid.uuid4())
        user = {"id": counter["value"], "patient_id": patient_id, "role": "patient",
                "patient_email_key": email_lookup_key(email), "username": f"patient:{patient_id}",
                "patient_identity": seal("account", patient_id, {"patient_email": email, "name": case["patient_name"]}),
                "password": "", "activated_at": None}
        try:
            db.users.insert_one(user)
        except DuplicateKeyError:
            existing = find_patient_account(db, email)
            if not existing:
                raise
            user = existing
    patient_id = user["patient_id"]
    db.patients.update_one({"id": patient_id}, {"$setOnInsert": {"id": patient_id, "created_at": stamp()}}, upsert=True)
    if user.get("activated_at"):
        if case.get("patient_id") == patient_id:
            return "activated"
        invite = db.patient_invitations.find_one({"case_id": case_id})
        if invite:
            return invite["status"]
        raw = _token(db, patient_id, "claim", case_id)
        status = _send_mail(email, raw, "claim")
        save_invitation(db, patient_id, email, status, case_id)
        return status
    db.cases.update_one({"id": case_id, "patient_id": {"$exists": False}},
                        {"$set": {"patient_id": patient_id}})
    invite = db.patient_invitations.find_one({"patient_id": patient_id})
    if invite:
        return invite["status"]
    raw = _token(db, patient_id, "activation")
    status = _send_mail(email, raw, "activation")
    save_invitation(db, patient_id, email, status)
    return status


def _consume(db, raw, kind, patient_id=None):
    if not isinstance(raw, str) or len(raw) > 200:
        return None
    query = {"token_hash": digest(raw), "kind": kind, "used_at": None, "expires_at": {"$gt": now()}}
    if patient_id:
        query["patient_id"] = patient_id
    return db.patient_tokens.find_one_and_update(
        query,
        {"$set": {"used_at": now()}}, return_document=ReturnDocument.BEFORE)


def _password(data):
    value = data.get("password")
    if not isinstance(value, str) or not 12 <= len(value) <= 72 or len(value.encode()) > 72:
        raise ValueError("Password must contain 12–72 characters")
    return bcrypt.hashpw(value.encode(), bcrypt.gensalt()).decode()


def _throttle(db, key, limit=8):
    since = now() - dt.timedelta(minutes=15)
    count = db.auth_attempts.count_documents({"key": key, "created_at": {"$gt": since}})
    db.auth_attempts.insert_one({"key": key, "created_at": now()})
    return count >= limit


@bp.post("/patient/activate")
def activate():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error("Invalid activation request")
    db = get_db()
    if _throttle(db, f"activate:{request.remote_addr}"):
        return error("Try again later", 429)
    try:
        hashed = _password(data)
    except ValueError as exc:
        return error(str(exc))
    token = _consume(db, data.get("token"), "activation")
    if not token:
        return error("Activation link expired or already used", 400)
    result = db.users.update_one({"patient_id": token["patient_id"], "role": "patient", "activated_at": None},
                                 {"$set": {"password": hashed, "activated_at": stamp()}})
    if not result.matched_count:
        return error("Activation link expired or already used")
    db.patient_invitations.update_one({"patient_id": token["patient_id"], "case_id": {"$exists": False}},
                                      {"$set": {"status": "activated", "updated_at": stamp()}})
    db.cases.update_many({"patient_id": token["patient_id"], "invitation_status": "sent"},
                         {"$set": {"invitation_status": "activated"}})
    return jsonify({"ok": True})


@bp.post("/patient/claim")
@role_required("patient")
def claim_case():
    data = request.get_json(silent=True) or {}
    db = get_db()
    token = _consume(db, data.get("token"), "claim", g.user["patient_id"])
    if not token:
        return error("Claim link expired, used, or belongs to another account")
    case = db.cases.find_one({"id": token["case_id"]})
    if not case or with_identity(db, case).get("patient_email") != g.user["patient_email"]:
        return error("Case could not be linked", 409)
    result = db.cases.update_one({"id": token["case_id"], **reference_filter(case),
                                  "patient_email_consent": True, "email_opt_out": {"$ne": True}, "patient_id": {"$exists": False},
                                  "status": {"$in": ["Reviewed", "Referred"]}},
                                 {"$set": {"patient_id": g.user["patient_id"], "invitation_status": "activated"}})
    if not result.modified_count:
        return error("Case could not be linked", 409)
    db.patient_invitations.update_one({"case_id": token["case_id"]}, {"$set": {"status": "activated"}})
    _audit(db, "claim_case", token["case_id"])
    return jsonify({"ok": True})


@bp.post("/patient/login")
def patient_login():
    data = request.get_json(silent=True) or {}
    try:
        email = normalize_email(data.get("email"))
    except ValueError:
        return error("Invalid credentials", 401)
    db = get_db()
    # Keep the login counter independent of patient storage and omit raw emails.
    subject = hmac.digest(SECRET_KEY.encode(), b"patient-login\x00" + email.encode(), "sha256").hex()
    if _throttle(db, f"login:{request.remote_addr}:{subject}"):
        return error("Try again later", 429)
    user = find_patient_account(db, email, allow_legacy_login=True)
    password = data.get("password", "")
    if not user or not user.get("activated_at") or not isinstance(password, str) or len(password.encode()) > 72 or not bcrypt.checkpw(password.encode(), user["password"].encode()):
        return error("Invalid credentials or account not activated", 401)
    return jsonify({"token": make_token(user["id"], "patient", user.get("session_version", 0)),
                    "patient_id": user["patient_id"]})


@bp.post("/patient/recovery")
def recovery():
    data = request.get_json(silent=True) or {}
    db = get_db()
    if _throttle(db, f"recovery:{request.remote_addr}", 5):
        return error("Try again later", 429)
    try:
        email = normalize_email(data.get("email"))
    except ValueError:
        email = ""
    user = find_patient_account(db, email, allow_legacy_login=True)
    if user and user.get("activated_at"):
        raw = _token(db, user["patient_id"], "reset")
        _send_mail(email, raw, "reset")
    return jsonify({"message": "If the account exists, recovery instructions will be sent."})


@bp.post("/patient/reset")
def reset():
    data = request.get_json(silent=True) or {}
    db = get_db()
    if _throttle(db, f"reset:{request.remote_addr}"):
        return error("Try again later", 429)
    try:
        hashed = _password(data)
    except ValueError as exc:
        return error(str(exc))
    token = _consume(db, data.get("token"), "reset")
    if not token:
        return error("Reset link expired or already used")
    # Two outstanding links can be consumed concurrently. Only the first
    # password change for the version that issued them may succeed.
    version = token.get("session_version", 0)
    result = db.users.update_one(
        {"patient_id": token["patient_id"], "role": "patient",
         "session_version": version if version else {"$in": [0, None]}},
        {"$set": {"password": hashed}, "$inc": {"session_version": 1}})
    if not result.matched_count:
        return error("Reset link expired or already used")
    return jsonify({"ok": True})


@bp.route("/doctor/cases/<case_id>/retry-invitation", methods=["GET", "POST"])
@role_required("doctor")
def retry_invitation(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id, "assigned_doctor_id": g.user["id"],
                              "status": {"$in": ["Reviewed", "Referred"]}})
    if not case:
        return error("Not found", 404)
    if case.get("email_opt_out") or not (case.get("patient_email_consent") or case.get("email_consent")):
        return error("Patient email consent is required", 409)
    invitation = db.patient_invitations.find_one({"case_id": case_id}) or (
        db.patient_invitations.find_one({"patient_id": case["patient_id"], "case_id": {"$exists": False}})
        if case.get("patient_id") else None)
    if not invitation or invitation["status"] not in ("failed", "delivery_not_configured", "sent"):
        return error("Invitation is not retryable", 409)
    kind = "claim" if invitation.get("case_id") else "activation"
    patient_id = invitation["patient_id"]
    token_scope = {"patient_id": patient_id, "kind": kind, "used_at": None,
                   **({"case_id": case_id} if kind == "claim" else {})}
    active = invitation["status"] == "sent" and db.patient_tokens.find_one({
        **token_scope, "expires_at": {"$gt": now()},
    }, {"expires_at": 1})
    if request.method != "POST":
        # Return expiry only. Never expose tokens or send email on GET/HEAD.
        expiry = active["expires_at"].replace(tzinfo=UTC).isoformat() if active else None
        return jsonify({"status": invitation["status"], "expires_at": expiry,
                        "can_retry": not active}), 200, {"Cache-Control": "no-store"}
    if active:
        return error("The existing invitation is still valid. Ask the patient to check their inbox or spam folder.", 409)
    email = invitation_email(invitation)
    if with_identity(db, case).get("patient_email") != email:
        return error("Patient contact changed. Confirm the invitation recipient before retrying.", 409)
    db.patient_tokens.update_many(token_scope, {"$set": {"used_at": now()}})
    raw = _token(db, patient_id, kind, case_id if kind == "claim" else None)
    status = _send_mail(email, raw, kind)
    db.patient_invitations.update_one({"_id": invitation["_id"]},
                                      {"$set": {"status": status, "updated_at": stamp()}})
    db.cases.update_one({"id": case_id}, {"$set": {"invitation_status": status}})
    return jsonify({"delivery_status": status})


def _audit(db, kind, target=""):
    db.patient_audit.insert_one({"patient_id": g.user["patient_id"], "actor_id": g.user["id"],
                                 "kind": kind, "target": target, "created_at": stamp()})


@bp.get("/patient/me")
@role_required("patient")
def me():
    return jsonify({"name": g.user["name"], "email": g.user["patient_email"],
                    "patient_id": g.user["patient_id"]})


def patient_plan_view(plan):
    """Publish approved text and its references without exposing draft edits or assessment notes."""
    if not plan:
        return None
    visible = {key: plan[key] for key in ("case_id", "version", "plan", "author_id",
                                         "created_at", "approved_at") if key in plan}
    suggestion = plan.get("suggestion") or {}
    mode = suggestion.get("generation_mode")
    if mode not in ("guideline_only", "gemini_patient_specific"):
        return doc_to_dict(visible)
    references = {p["id"]: {k: p.get(k) for k in ("title", "section", "version_date", "url")}
                  for p in suggestion.get("sources", []) if p.get("id") and p.get("title")}
    fields = {}
    for key in ("clinical_findings", "nutrition_guidance", "glucose_instructions",
                "precautions", "activity_restrictions"):
        if not plan["plan"].get(key):
            continue
        ids = suggestion.get("field_citations", {}).get(key, [])
        fields[key] = {"edited": key in suggestion.get("edits", {}),
                       "references": [references[i] for i in dict.fromkeys(ids) if i in references]}
    visible["draft_sources"] = {"mode": mode, "fields": fields}
    return doc_to_dict(visible)


@bp.get("/patient/cases")
@role_required("patient")
def cases():
    from appointments import patient_appointment
    db = get_db()
    try:
        limit, offset = paging(20, 50)
    except ValueError as exc:
        return error(str(exc))
    rows = db.cases.find({"patient_id": g.user["patient_id"], "status": {"$in": ["Reviewed", "Referred"]}},
                         {"_id": 0, "image_file_id": 0, "heatmap_file_id": 0, "public_report_access_token": 0}).sort("submitted_at", -1).skip(offset).limit(limit)
    rows = list(rows)
    recordings = {}
    for item in db.walkthroughs.find(
        {"case_id": {"$in": [row["id"] for row in rows]}, "published": True},
        {"case_id": 1, "eye": 1},
    ):
        recordings.setdefault(item["case_id"], set()).add(item.get("eye", "primary"))
    result = []
    for row in rows:
        plan = db.care_plans.find_one({"case_id": row["id"]}, sort=[("version", -1)])
        doctor = db.users.find_one({"id": row.get("assigned_doctor_id")}, {"name": 1})
        previous = db.care_plans.find_one({"case_id": row["id"], "version": plan["version"] - 1}) if plan and plan["version"] > 1 else None
        changed = [key.replace("_", " ") for key in sorted(set(plan["plan"]) | set(previous["plan"]))
                   if plan["plan"].get(key) != previous["plan"].get(key)] if previous else []
        result.append({"id": row["id"], "submitted_at": row["submitted_at"], "status": row["status"],
                       "doctor_name": doctor.get("name") if doctor else None,
                       "primary_eye": row.get("primary_eye"), "eye_grades": row.get("eye_grades"),
                       "ai_grade": row.get("ai_grade"), "doctor_grade": row["doctor_grade"],
                       "doctor_note": row.get("doctor_note", ""), "referral_note": row.get("referral_note", ""),
                       "reviewed_at": row.get("reviewed_at"), "care_plan": patient_plan_view(plan),
                       "next_appointment": patient_appointment(row, plan),
                       "plan_changes": changed, "has_walkthrough": row["id"] in recordings,
                       "walkthrough_eyes": [eye for eye in ("right", "left", "primary")
                                            if eye in recordings.get(row["id"], ())]})
    _audit(db, "read_cases")
    return jsonify({"cases": result})


@bp.get("/patient/summary")
@role_required("patient")
def patient_summary():
    """Observed totals only; never claims a retinal change from lifestyle metrics."""
    from appointments import patient_appointment
    db = get_db()
    patient_id = g.user["patient_id"]
    observations = patient_entry_summary(db, patient_id)
    case = db.cases.find_one({"patient_id": patient_id, "status": {"$in": ["Reviewed", "Referred"]}},
                             sort=[("submitted_at", -1)])
    plan = db.care_plans.find_one({"case_id": case["id"]}, sort=[("version", -1)]) if case else None
    _audit(db, "read_summary")
    return jsonify({"patient_entered_observations": observations,
                    "doctor_decisions": {"final_grade": case.get("doctor_grade"), "reviewed_at": case.get("reviewed_at"),
                                         "plan_version": plan["version"] if plan else None,
                                         "follow_up_date": (patient_appointment(case, plan) or {}).get("date")} if case else None,
                    "automated_summary": "Recent logged observations are shown without interpreting retinal healing."})


def patient_entry_summary(db, patient_id, since=None, limit=7):
    """Shared observed-entry listing for patient and assigned clinician views."""
    observations = {}
    for kind in ("glucose", "hba1c", "meal", "steps", "exercise", "note"):
        query = {"patient_id": patient_id, "kind": kind}
        if since:
            query["recorded_at"] = {"$gte": since}
        observations[kind] = [doc_to_dict(x) for x in db.patient_entries.find(query)
                              .sort("recorded_at", -1).limit(limit)]
    return observations


@bp.get("/patient/export")
@role_required("patient")
def export_data():
    """Authenticated, explicit download of the patient's own JSON data."""
    db = get_db()
    patient_id = g.user["patient_id"]
    cases = []
    for case in db.cases.find({"patient_id": patient_id}, {"_id": 0, "public_report_access_token": 0,
                                                       "image_file_id": 0, "heatmap_file_id": 0,
                                                       "original_image_file_id": 0, "eyes": 0}):
        if case.get("status") in ("Reviewed", "Referred"):
            plans = [doc_to_dict(p) for p in db.care_plans.find({"case_id": case["id"]}).sort("version", 1)]
            display = with_identity(db, case)
            display.pop(REFERENCE, None)
            cases.append({"case": doc_to_dict(display), "care_plan_versions": plans})
    entries = [doc_to_dict(x) for x in db.patient_entries.find({"patient_id": patient_id})]
    _audit(db, "export_data")
    response = jsonify({"patient_id": patient_id, "email": g.user["patient_email"],
                        "cases": cases, "patient_entries": entries, "exported_at": stamp()})
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Content-Disposition"] = 'attachment; filename="netrascreen-patient-export.json"'
    return response


@bp.post("/patient/privacy-requests")
@role_required("patient")
def privacy_request():
    data = request.get_json(silent=True) or {}
    if data.get("kind") not in ("account_deletion", "data_deletion"):
        return error("kind must be account_deletion or data_deletion")
    db = get_db()
    existing = db.patient_privacy_requests.find_one({"patient_id": g.user["patient_id"],
                                                     "kind": data["kind"], "status": "requested"})
    if existing:
        return jsonify({"id": existing["id"], "status": existing["status"]})
    item = {"id": str(uuid.uuid4()), "patient_id": g.user["patient_id"],
            "kind": data["kind"], "status": "requested", "created_at": stamp()}
    db.patient_privacy_requests.insert_one(item)
    _audit(db, "privacy_request", item["id"])
    return jsonify({"id": item["id"], "status": "requested",
                    "message": "Your request is recorded. The clinic will review clinical-record retention obligations."}), 201


@bp.get("/patient/cases/<case_id>/image")
@role_required("patient")
def image(case_id):
    from flask import send_file
    import io
    from storage import get_image_from_gridfs
    db = get_db()
    case = db.cases.find_one({"id": case_id, "patient_id": g.user["patient_id"],
                              "status": {"$in": ["Reviewed", "Referred"]}})
    if not case or not case.get("image_file_id"):
        return error("Not found", 404)
    side = request.args.get("eye")
    if side is not None and side not in case.get("eyes", {}):
        return error("Not found", 404)
    source = case["eyes"][side] if side else case
    found = get_image_from_gridfs(db, file_id=source.get("image_file_id"), case_id=case_id,
                                  image_type=f"{side}_photo" if side else "photo")
    if not found:
        return error("Not found", 404)
    _audit(db, "read_image", case_id)
    response = send_file(io.BytesIO(found[0]), mimetype=found[2])
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _validate_entry(kind, data):
    if kind not in KINDS or not isinstance(data, dict):
        raise ValueError("Invalid entry")
    if len(str(data)) > 10000:
        raise ValueError("Entry too large")
    when = data.get("recorded_at")
    if not isinstance(when, str) or len(when) > 40:
        raise ValueError("Valid recorded_at is required")
    try:
        parsed = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed > now() + dt.timedelta(days=1):
            raise ValueError
    except ValueError:
        raise ValueError("Invalid recorded_at")
    if kind == "glucose":
        unit, value = data.get("unit"), data.get("value")
        if unit not in ("mg/dL", "mmol/L") or type(value) not in (float, int) or not (20 <= value <= 700 if unit == "mg/dL" else 1.1 <= value <= 38.9):
            raise ValueError("Invalid glucose value or unit")
        if data.get("context") not in ("fasting", "pre-meal", "post-meal", "bedtime", "other"):
            raise ValueError("Invalid glucose context")
    elif kind == "hba1c":
        if data.get("unit") != "%" or type(data.get("value")) not in (float, int) or not 3 <= data["value"] <= 20 or not data.get("lab"):
            raise ValueError("HbA1c requires a laboratory value, percent unit, and lab/source")
    elif kind == "steps":
        if type(data.get("count")) is not int or not 0 <= data["count"] <= 100000 or data.get("source") not in ("manual", "health_connect"):
            raise ValueError("Invalid steps or source")
        if data.get("source") == "health_connect" and (not isinstance(data.get("sync_at"), str) or len(data["sync_at"]) > 40):
            raise ValueError("Health Connect sync timestamp is required")
    elif kind == "meal":
        items = data.get("items")
        if data.get("meal_type") not in ("breakfast", "lunch", "dinner", "snack", "other") or \
                not isinstance(items, list) or not 1 <= len(items) <= 30 or \
                any(not isinstance(item, str) or not 1 <= len(item.strip()) <= 200 for item in items):
            raise ValueError("Meal type, foods and portions are required")
    elif kind == "exercise":
        if data.get("movement") != "chair stand" or data.get("source") != "on_device_pose" or \
                type(data.get("repetitions")) is not int or not 1 <= data["repetitions"] <= 500 or \
                type(data.get("duration_seconds")) is not int or not 1 <= data["duration_seconds"] <= 7200:
            raise ValueError("Invalid exercise session")
    return {k: v for k, v in data.items() if k not in ("patient_id", "_id")}


def entry_write_allowed(patient_id, kind, body, db):
    """The server enforces the same resolved flags shown by the patient app."""
    config = resolve_patient_config(patient_id, db=db)["config"]
    feature = {"glucose": "glucose_logging", "hba1c": "hba1c_logging",
               "meal": "meal_logging", "steps": "steps", "exercise": "exercise"}.get(kind)
    if feature and config["features"].get(feature) is False:
        return False
    if kind == "exercise":
        activities = config["exercise"].get("allowed_activities", [])
        if not any("chair stand" in activity.lower() for activity in activities):
            return False
        maximum = config["exercise"].get("max_session_seconds")
        if maximum is not None and body.get("duration_seconds", 0) > maximum:
            return False
    return True


@bp.route("/patient/entries/<kind>", methods=["GET", "POST"])
@role_required("patient")
def entries(kind):
    if kind not in KINDS:
        return error("Not found", 404)
    db = get_db()
    patient_id = g.user["patient_id"]
    if request.method == "GET":
        try:
            limit, offset = paging()
        except ValueError as exc:
            return error(str(exc))
        rows = [doc_to_dict(x) for x in db.patient_entries.find({"patient_id": patient_id, "kind": kind}).sort("recorded_at", -1).skip(offset).limit(limit)]
        _audit(db, "read_entries", kind)
        return jsonify({"entries": rows})
    data = request.get_json(silent=True)
    try:
        body = _validate_entry(kind, data)
    except ValueError as exc:
        return error(str(exc))
    if not entry_write_allowed(patient_id, kind, body, db):
        return error("This entry is not available under the current doctor-approved configuration", 403)
    client_id = body.get("client_id")
    if not isinstance(client_id, str) or not 1 <= len(client_id) <= 100:
        return error("client_id is required for safe retry")
    entry = {**body, "id": str(uuid.uuid4()), "patient_id": patient_id, "kind": kind,
             "created_at": stamp(), "updated_at": stamp(), "history": []}
    query = {"patient_id": patient_id, "kind": kind, "client_id": client_id}
    if kind == "steps" and body.get("source") == "health_connect":
        db.patient_entries.update_one(query, {"$setOnInsert": {k: v for k, v in entry.items()
            if k not in ("count", "source", "recorded_at", "sync_at", "updated_at")},
            "$set": {"count": body["count"], "source": "health_connect", "recorded_at": body["recorded_at"],
                     "sync_at": body["sync_at"], "updated_at": stamp()}}, upsert=True)
    else:
        db.patient_entries.update_one(query, {"$setOnInsert": entry}, upsert=True)
    saved = db.patient_entries.find_one(query)
    _audit(db, "write_entry", saved["id"])
    return jsonify(doc_to_dict(saved)), 201


@bp.route("/patient/entries/<kind>/<entry_id>", methods=["PUT", "DELETE"])
@role_required("patient")
def entry_detail(kind, entry_id):
    db = get_db()
    query = {"id": entry_id, "kind": kind, "patient_id": g.user["patient_id"]}
    old = db.patient_entries.find_one(query)
    if not old:
        return error("Not found", 404)
    if request.method == "DELETE":
        db.patient_entries.delete_one(query)
        _audit(db, "delete_entry", entry_id)
        return jsonify({"ok": True})
    try:
        body = _validate_entry(kind, request.get_json(silent=True))
    except ValueError as exc:
        return error(str(exc))
    if not entry_write_allowed(g.user["patient_id"], kind, body, db):
        return error("This entry is not available under the current doctor-approved configuration", 403)
    body.pop("client_id", None)
    db.patient_entries.update_one(query, {"$set": {**body, "updated_at": stamp()},
                                          "$push": {"history": {"changed_at": stamp(), "previous": {k: v for k, v in doc_to_dict(old).items() if k not in ("history",)}}}})
    _audit(db, "update_entry", entry_id)
    return jsonify(doc_to_dict(db.patient_entries.find_one(query)))


@bp.get("/patient/assistant")
@role_required("patient")
def assistant():
    from appointments import patient_appointment
    db = get_db()
    if not resolve_patient_config(g.user["patient_id"], db=db)["config"]["features"].get("assistant", False):
        return error("Assistant is unavailable under the current care configuration", 403)
    case = db.cases.find_one({"patient_id": g.user["patient_id"], "status": {"$in": ["Reviewed", "Referred"]}}, sort=[("submitted_at", -1)])
    question = request.args.get("q", "").lower()[:200]
    if not case:
        return jsonify({"answer": "No doctor-reviewed plan is linked to this account yet.", "sources": []})
    plan = db.care_plans.find_one({"case_id": case["id"]}, sort=[("version", -1)])
    care = plan["plan"] if plan else {}
    if "follow" in question:
        appointment = patient_appointment(case, plan)
        answer = (appointment or {}).get("date") or care.get("follow_up_interval") or "No follow-up date is recorded. Ask your care team."
        source = "doctor plan: follow-up"
    elif "fasting" in question or "glucose" in question:
        rows = list(db.patient_entries.find({"patient_id": g.user["patient_id"], "kind": "glucose", "context": "fasting"}).sort("recorded_at", -1).limit(7))
        answer = "Recent fasting readings: " + ", ".join(f"{x['value']} {x['unit']} ({x['recorded_at'][:10]})" for x in rows) if rows else "No fasting readings were logged."
        source = "patient-entered fasting readings"
    else:
        answer = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in care.items() if v and k != "config") or "No detailed doctor instructions are recorded yet."
        source = f"doctor plan version {plan['version']}" if plan else "doctor review"
    _audit(db, "assistant", case["id"])
    return jsonify({"answer": answer, "sources": [source], "type": "deterministic_summary"})
