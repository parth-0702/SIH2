"""
app.py — Netra-Screen backend (Flask).
Powered by MongoDB Atlas, GridFS image persistence, and Render-ready WSGI deployment.
"""
import io
import os
import sys
import uuid
import random
import math
import base64
import hashlib
import secrets
import datetime
import re
import logging
from pathlib import Path
import json
from PIL import Image, UnidentifiedImageError

from flask import Flask, request, jsonify, send_file, g
from flask_cors import CORS
import bcrypt
from itsdangerous import BadSignature, URLSafeSerializer
from pymongo.errors import DuplicateKeyError, PyMongoError

backend_dir = str(Path(__file__).resolve().parent)
if sys.path[0] != backend_dir:
    sys.path.insert(0, backend_dir)
if "config" in sys.modules:
    cfg_file = getattr(sys.modules["config"], "__file__", "")
    if cfg_file and not cfg_file.startswith(backend_dir):
        del sys.modules["config"]

from config import (
    MAX_UPLOAD_BYTES, ALLOWED_MIME, MAX_IMAGE_PIXELS,
    URGENT_GRADE_THRESHOLD, URGENT_CONFIDENCE_THRESHOLD,
    GRADE_LABELS, OVERFLOW_THRESHOLD, CORS_ORIGINS,
    ALLOW_DEMO_MUTATIONS, PORT, HOST, IS_PRODUCTION, SECRET_KEY, PUBLIC_APP_URL,
    PUBLIC_REPORT_BASE_URL, MODEL_MIN_CONFIDENCE, TRANSFER_REASON_TYPES,
)
from db import init_db, get_db, get_next_user_id, ping_db, doc_to_dict
from template_policy import approved, demo_enabled
from auth import make_token, role_required
from request_validation import RequestJSONProvider, validate_request
from case_identity import REFERENCE, FIELDS as IDENTITY_FIELDS, legacy_identity, read_identity, reference_filter, replace_identity, with_identity, write_identity
from private_records import PrivateDataUnavailable, check_key, email_lookup_key, init_local_key
from rate_limit import rate_limit
from routing import assign_doctor, build_forward_options, pending_case_count, haversine_km, nearest_referral_facility, referral_directory, EYE_HOSPITALS
from follow_up import apply_grade_follow_up
from transfers import (
    compute_expires_at, expire_overdue_transfers, is_transfer_urgent,
    new_transfer_id, to_iso, transfer_summary, utc_now, validate_reason_type,
)
from duplicate_eye import same_capture
from image_qc import check_quality, enhance_dark_image, ENHANCEMENT_VERSION
from geocoding import GeocodingError, resolve_place_token, search_place, reverse_geocode_place
from model_service import ImageQualityError, ModelUnavailableError, predict as model_predict
from pdf_report import build_pdf, build_referral_slip
from storage import save_image_to_gridfs, get_image_from_gridfs, delete_case_images
from patient_api import bp as patient_bp, normalize_email, validate_plan, finalize_case
from care_suggestions import options_for, selection_record, COLLECTION_VERSION, REVIEW_DUE
from care_rag import (generate_care_plan_options, input_fingerprint, validate_retinal_activity,
                      validate_care_context, PatientDraftUnavailable)
from rag_indexer import start_background_index, corpus_version
from exercise_policy import suggest_exercises, validate_approved_against_policy
from exercise_recommendations import exercise_options, validate_exercise_context, validate_exercise_selection
from config_api import bp as config_bp
from walkthrough_api import bp as walkthrough_bp
from notifications import (
    notify_case_received,
    notify_doctor_moved,
    notify_review_completed,
    resolve_unsubscribe_token,
)

logger = logging.getLogger("netrascreen.app")

app = Flask(__name__)
app.json = RequestJSONProvider(app)
app.register_blueprint(patient_bp)
app.register_blueprint(config_bp)
app.register_blueprint(walkthrough_bp)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES + 1024 * 1024


@app.before_request
def allow_paired_upload():
    if request.endpoint == "hw_submit":
        # Two selected photos plus two immutable originals, individually bounded.
        request.max_content_length = 4 * MAX_UPLOAD_BYTES + 1024 * 1024
    elif request.endpoint == "walkthrough.doc_save_walkthrough":
        request.max_content_length = 29 * 1024 * 1024
    return validate_request()

report_signer = URLSafeSerializer(SECRET_KEY, salt="netrascreen-public-report-v1")

# Setup CORS with explicit origin whitelist
CORS(
    app,
    origins=CORS_ORIGINS,
    supports_credentials=True,
    allow_headers=["Content-Type", "Authorization"],
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)


@app.after_request
def protect_api_response(response):
    if request.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "private, no-store")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.errorhandler(413)
def upload_too_large(error):
    return jsonify({"error": "Upload too large (photo limit 15 MB)"}), 413


@app.errorhandler(500)
def api_internal_error(error):
    """Mobile clients must never receive an HTML crash page as API data."""
    return jsonify({"error": "The care service could not finish this request. Please retry or contact your clinic.",
                    "code": "service_error"}), 500


@app.errorhandler(PrivateDataUnavailable)
def private_data_unavailable(_error):
    logger.error("Patient identity storage is unavailable")
    return jsonify(error="Patient data is temporarily unavailable.", code="patient_data_unavailable"), 503


# ── Health & Liveness Endpoints ──────────────────────────────────────────────

@app.route("/healthz", methods=["GET"])
@app.route("/api/health", methods=["GET"])
def healthz():
    """Liveness probe: verifies the WSGI server is running and responding."""
    return jsonify({
        "status": "ok",
        "service": "netrascreen-backend",
        "revision": os.getenv("RENDER_GIT_COMMIT", "")[:12] or None,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }), 200


@app.route("/readyz", methods=["GET"])
@app.route("/api/ready", methods=["GET"])
def readyz():
    """Readiness probe: verifies connection to MongoDB Atlas."""
    check_key()
    if ping_db():
        return jsonify({
            "status": "ready",
            "database": "connected",
        }), 200
    else:
        return jsonify({
            "status": "unavailable",
            "database": "disconnected",
            "message": "Database ping failed. Check MONGODB_URI and Atlas network access."
        }), 503


# ── Helpers ──────────────────────────────────────────────────────────────────

def is_urgent(grade: int, confidence: float) -> bool:
    return grade >= URGENT_GRADE_THRESHOLD or confidence < URGENT_CONFIDENCE_THRESHOLD


def _verify_image_bytes(raw: bytes) -> tuple[str, str, tuple[int, int]]:
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.format not in ("JPEG", "PNG"):
                raise ValueError("Only JPEG/PNG accepted")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions too large")
            image_format = image.format
            size = image.size
            image.verify()
        extension = "jpg" if image_format == "JPEG" else "png"
        return extension, image_format, size
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError("Invalid JPEG/PNG or excessive image dimensions") from exc


def log_event(db, case_id: str, actor_id: int | None, event_type: str, detail: str = ""):
    db.case_events.insert_one({
        "case_id": case_id,
        "actor_id": actor_id,
        "event_type": event_type,
        "detail": detail,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    })


def enrich_case(db, case: dict, *, allow_unavailable_identity=False) -> dict:
    """Attach doctor name, doctor place, and health worker name to a case dict."""
    try:
        case = with_identity(db, case)
    except PrivateDataUnavailable:
        if not allow_unavailable_identity:
            raise
        # Preserve queue visibility without exposing stale contact fields or
        # allowing a case with an unverifiable identity to be opened.
        case = {key: value for key, value in case.items() if key not in IDENTITY_FIELDS}
        case["identity_unavailable"] = True
        case["patient_name"] = "Patient identity unavailable"
        case["patient_mobile"] = ""
        case["patient_place"] = ""
    for field in (REFERENCE, "public_report_access_token", "patient_latitude", "patient_longitude", "geocoding_place_id", "geocoding_display_name"):
        case.pop(field, None)
    assigned_doc_id = case.get("assigned_doctor_id")
    hw_id = case.get("health_worker_id")
    forwarded_by = case.get("forwarded_by")
    transferred_from = case.get("transferred_from_doctor_id")

    doc = db.users.find_one({"id": assigned_doc_id}, {"name": 1, "place_name": 1, "_id": 0}) if assigned_doc_id else None
    hw = db.users.find_one({"id": hw_id}, {"name": 1, "place_name": 1, "_id": 0}) if hw_id else None
    forwarder = (
        db.users.find_one({"id": forwarded_by}, {"name": 1, "_id": 0})
        if forwarded_by is not None else None
    )
    previous_doc = (
        db.users.find_one({"id": transferred_from}, {"name": 1, "place_name": 1, "_id": 0})
        if transferred_from is not None else None
    )

    case["doctor_name"] = doc["name"] if doc else "—"
    case["doctor_place"] = doc["place_name"] if doc else "—"
    case["health_worker_name"] = hw["name"] if hw else "—"
    if case.get("forwarded_at"):
        case["forwarded_by_name"] = forwarder["name"] if forwarder else (hw["name"] if hw else "Health worker")
    if transferred_from is not None:
        case["transferred_from_doctor_name"] = previous_doc["name"] if previous_doc else "—"
    return case


def redact_patient_contact(case: dict) -> dict:
    """Doctors and public report payloads must never include patient email fields."""
    for key in (
        "patient_email",
        "email_consent",
        "email_consent_at",
        "email_opt_out",
        "patient_email_consent",
    ):
        case.pop(key, None)
    return case


def _require_hw_case(db, case_id: str):
    """Return (case, error_response). Ownership failures are 403; missing cases are 404."""
    case = db.cases.find_one({"id": case_id})
    if not case:
        return None, (jsonify({"error": "Case not found"}), 404)
    if case.get("health_worker_id") != g.user["id"]:
        return None, (jsonify({"error": "You do not own this case"}), 403)
    return case, None


def _require_assigned_doctor_case(db, case_id: str):
    case = db.cases.find_one({"id": case_id})
    if not case:
        return None, (jsonify({"error": "Case not found"}), 404)
    if case.get("assigned_doctor_id") != g.user["id"]:
        return None, (jsonify({"error": "Only the assigned doctor can access this case"}), 403)
    return case, None


def _open_transfer_for_case(db, case_id: str):
    return db.transfer_requests.find_one({"case_id": case_id, "status": "pending"})


def make_report_token(case_id: str) -> str:
    """Create a durable, tamper-evident bearer token for a printed report."""
    return report_signer.dumps({"case_id": case_id, "scope": "public-report"})


def resolve_report_token(token: str) -> str | None:
    try:
        payload = report_signer.loads(token)
    except BadSignature:
        return None
    if not isinstance(payload, dict) or payload.get("scope") != "public-report":
        return None
    case_id = payload.get("case_id")
    return case_id if isinstance(case_id, str) and case_id else None


def ensure_public_report_token(db, case: dict) -> str:
    """Return a deployment-independent bearer token stored with the case."""
    token = case.get("public_report_access_token")
    if isinstance(token, str) and token:
        return token
    token = secrets.token_urlsafe(32)
    db.cases.update_one(
        {"id": case["id"], "public_report_access_token": {"$exists": False}},
        {"$set": {"public_report_access_token": token}},
    )
    persisted = db.cases.find_one({"id": case["id"]}, {"public_report_access_token": 1})
    return str((persisted or {}).get("public_report_access_token") or token)


def report_scan_url(db, case: dict) -> str:
    """Phone-reachable report URL for PDF QR codes and patient emails (never loopback)."""
    return f"{PUBLIC_REPORT_BASE_URL}/report/{ensure_public_report_token(db, case)}"


def public_report_case(token: str):
    db = get_db()
    case = db.cases.find_one({"public_report_access_token": token})
    if case:
        return db, case

    # Compatibility for reports issued before database-backed access tokens.
    case_id = resolve_report_token(token)
    if not case_id:
        return db, None
    case = db.cases.find_one({"id": case_id})
    return db, case


# ── Patient email unsubscribe (public, signed) ───────────────────────────────

@app.route("/api/notifications/unsubscribe/<token>", methods=["GET"])
def notifications_unsubscribe(token):
    """Opt the patient out of further emails for this case. Returns a simple HTML page."""
    payload = resolve_unsubscribe_token(token)
    if not payload:
        return (
            "<!DOCTYPE html><html><body><h1>Invalid or expired link</h1>"
            "<p>This unsubscribe link is invalid or has expired. "
            "Ask your clinic for help if you still receive messages.</p></body></html>",
            400,
            {"Content-Type": "text/html; charset=utf-8"},
        )

    db = get_db()
    case = db.cases.find_one({"id": payload["case_id"]})
    if not case:
        return (
            "<!DOCTYPE html><html><body><h1>Case not found</h1>"
            "<p>We could not find this screening case.</p></body></html>",
            404,
            {"Content-Type": "text/html; charset=utf-8"},
        )

    case_email = str(read_identity(db, case).get("patient_email") or "").strip().lower()
    expected = email_lookup_key(case_email) if case_email and "email_key" in payload else case_email
    if not case_email or expected != payload.get("email_key", payload.get("email")):
        return (
            "<!DOCTYPE html><html><body><h1>Invalid link</h1>"
            "<p>This unsubscribe link does not match the case contact email.</p></body></html>",
            400,
            {"Content-Type": "text/html; charset=utf-8"},
        )

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    result = db.cases.update_one(
        {"id": payload["case_id"], **reference_filter(case)},
        {"$set": {"email_opt_out": True, "updated_at": now_iso}},
    )
    if not result.matched_count:
        return jsonify(error="Patient contact changed. Use the latest unsubscribe link."), 409
    log_event(db, payload["case_id"], None, "email_opt_out", "Patient unsubscribed via email link")
    return (
        "<!DOCTYPE html><html><body style='font-family:sans-serif;max-width:32rem;margin:3rem auto'>"
        "<h1>You are unsubscribed</h1>"
        "<p>You will no longer receive status emails for this eye screening case.</p>"
        "<p>यह केस के लिए ईमेल सूचनाएँ बंद कर दी गई हैं।</p>"
        "</body></html>",
        200,
        {"Content-Type": "text/html; charset=utf-8"},
    )


# ── Signed QR report routes ─────────────────────────────────────────────────

def _can_read_report(case):
    user = g.user
    return ((user["role"] == "patient" and bool(user.get("patient_id"))
             and user["patient_id"] == case.get("patient_id"))
            or (user["role"] == "doctor" and user["id"] == case.get("assigned_doctor_id"))
            or (user["role"] == "health_worker" and user["id"] == case.get("health_worker_id")))


@app.route("/api/public/report/<token>", methods=["GET"])
def public_report(token):
    db, case = public_report_case(token)
    if not case:
        return jsonify(error="Report unavailable"), 404
    if case.get("status") == "Pending":
        return jsonify(verified=True, awaiting_doctor_review=True, status="Pending",
                       message="This screening is awaiting doctor review.",
                       has_photo=False, has_heatmap=False)
    return _reviewed_report(db, case)


@role_required("patient", "doctor", "health_worker", limit=30)
def _reviewed_report(db, case):
    if not _can_read_report(case) or case.get("status") not in ("Reviewed", "Referred"):
        return jsonify(error="Report unavailable"), 403
    item = enrich_case(db, doc_to_dict(case))
    status = item["status"]
    payload = {
        "verified": True,
        "awaiting_doctor_review": False,
        "report_id": str(item.get("id", ""))[:8].upper(),
        "patient_name": item.get("patient_name"),
        "patient_age": item.get("patient_age"),
        "patient_place": item.get("patient_place"),
        "diabetes_duration": item.get("diabetes_duration"),
        "submitted_at": item.get("submitted_at"),
        "updated_at": item.get("updated_at"),
        "status": status,
        "urgent": bool(item.get("urgent")),
        "uncertainty": item.get("uncertainty"),
        "uncertain_eyes": item.get("uncertain_eyes", []),
        "severity_priority": item.get("severity_priority"),
        "primary_eye": item.get("primary_eye"),
        "eye_results": {
            side: {**{key: scan.get(key) for key in (
                "ai_grade", "ai_confidence", "image_enhanced", "qc_blur", "qc_brightness",
                "qc_circle", "qc_message", "model_version", "model_calibrated", "explanation_type", "uncertainty")},
                "grade_label": GRADE_LABELS.get(scan.get("ai_grade"), "Unknown")}
            for side, scan in item.get("eyes", {}).items()
        },
        "eye_grades": item.get("eye_grades"),
        "ai_grade": item.get("ai_grade"),
        "ai_confidence": item.get("ai_confidence"),
        "grade_label": GRADE_LABELS.get(item.get("ai_grade"), "Unknown"),
        "doctor_grade": item.get("doctor_grade"),
        "doctor_grade_label": GRADE_LABELS.get(item.get("doctor_grade"), None),
        "doctor_name": item.get("doctor_name"),
        "doctor_place": item.get("doctor_place"),
        "doctor_note": item.get("doctor_note") or "",
        "referral_note": item.get("referral_note") or "",
        "routing_note": item.get("routing_note"),
        "qc_blur": item.get("qc_blur"),
        "qc_brightness": item.get("qc_brightness"),
        "qc_circle": item.get("qc_circle"),
        "qc_message": item.get("qc_message"),
        "model_version": item.get("model_version"),
        "model_mode": item.get("model_mode"),
        "model_calibrated": bool(item.get("model_calibrated")),
        "explanation_type": item.get("explanation_type"),
        "class_probabilities": item.get("class_probabilities") or {},
        "simulated": bool(item.get("simulated")),
        "has_photo": bool(item.get("image_file_id")),
        "has_heatmap": bool(item.get("heatmap_file_id")),
    }
    response = jsonify(payload)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/api/public/report/<token>/image", methods=["GET"])
def public_report_image(token):
    db, case = public_report_case(token)
    if not case:
        return jsonify({"error": "Report not found"}), 404
    if case.get("status") == "Pending":
        return jsonify({
            "error": "Images are unavailable until a doctor completes the review.",
            "awaiting_doctor_review": True,
        }), 409
    return _reviewed_image(db, case)


@role_required("patient", "doctor", "health_worker", limit=30)
def _reviewed_image(db, case):
    if not _can_read_report(case) or case.get("status") not in ("Reviewed", "Referred"):
        return jsonify(error="Report unavailable"), 403
    image_type = request.args.get("type", "photo")
    file_fields = {"photo": "image_file_id", "heatmap": "heatmap_file_id"}
    if image_type not in file_fields:
        return jsonify({"error": "Image type must be photo or heatmap"}), 400
    file_id, image_type = _eye_file(case, file_fields[image_type], image_type)
    if not image_type:
        return jsonify(error="Eye not found"), 404
    result = get_image_from_gridfs(
        db, file_id=file_id, case_id=case["id"], image_type=image_type
    )
    if not result:
        return jsonify({"error": "Image not found"}), 404
    data_bytes, filename, content_type = result
    response = send_file(io.BytesIO(data_bytes), mimetype=content_type, download_name=filename)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/api/public/report/<token>/pdf", methods=["GET"])
def public_report_pdf(token):
    db, case = public_report_case(token)
    if not case:
        return jsonify({"error": "Report not found"}), 404
    if case.get("status") == "Pending":
        return jsonify({
            "error": "The PDF report is unavailable until a doctor completes the review.",
            "awaiting_doctor_review": True,
        }), 409
    return _reviewed_pdf(db, case)


@role_required("patient", "doctor", "health_worker", limit=30)
def _reviewed_pdf(db, case):
    if not _can_read_report(case) or case.get("status") not in ("Reviewed", "Referred"):
        return jsonify(error="Report unavailable"), 403
    case_id = case["id"]
    item = enrich_case(db, doc_to_dict(case))
    photo_res = get_image_from_gridfs(db, file_id=item.get("image_file_id"), case_id=case_id, image_type="photo")
    heatmap_res = get_image_from_gridfs(db, file_id=item.get("heatmap_file_id"), case_id=case_id, image_type="heatmap")
    buffer = io.BytesIO()
    build_pdf(item, buffer, photo_bytes=photo_res[0] if photo_res else None,
              heatmap_bytes=heatmap_res[0] if heatmap_res else None,
              eye_photos=_report_photos(db, case), verify_url=report_scan_url(db, case))
    response = send_file(buffer, as_attachment=True, download_name=f"netrascreen_{case_id[:8]}.pdf",
                         mimetype="application/pdf")
    response.headers["Cache-Control"] = "private, no-store"
    return response


# ── Auth routes ───────────────────────────────────────────────────────────────

@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400

    if data.keys() - {"username", "password", "role"}:
        return jsonify(error="Unexpected sign-in field"), 400
    username = data.get("username", "")
    password = data.get("password", "")
    role = data.get("role")

    if role not in ("health_worker", "doctor", "admin"):
        return jsonify({"error": "Select health_worker, doctor or admin role"}), 400
    if not isinstance(username, str) or not isinstance(password, str) or len(username) > 120:
        return jsonify({"error": "Invalid username or password format"}), 400
    username = username.strip()
    if len(password.encode("utf-8")) > 72:
        return jsonify({"error": "Invalid credentials"}), 401
    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400

    db = get_db()
    limited = rate_limit(db, "staff_login", request.remote_addr or "unknown", 12, 60)
    if limited is not None:
        return limited
    user = db.users.find_one({"username": username})
    if not user or user.get("role") != role:
        return jsonify({"error": "Invalid credentials"}), 401

    try:
        valid = bcrypt.checkpw(password.encode("utf-8"), user.get("password", "").encode("utf-8"))
    except (ValueError, AttributeError):
        valid = False
    if not valid:
        return jsonify({"error": "Invalid credentials"}), 401

    token = make_token(user["id"], user["role"], user.get("session_version", 0))
    resp = jsonify({
        "token": token,
        "role": user["role"],
        "name": user["name"],
        "id": user["id"],
    })
    resp.set_cookie(
        "netra_token",
        token,
        httponly=True,
        samesite="Lax",
        secure=IS_PRODUCTION,
        max_age=43200,  # 12 h
    )
    return resp


@app.get("/api/admin/audit")
@role_required("admin", limit=30)
def admin_audit():
    projection = {"_id": 0, "case_id": 1, "actor_id": 1, "event_type": 1, "created_at": 1}
    cursor = get_db().case_events.find({}, projection).sort("created_at", -1).limit(100)
    return jsonify(events=list(cursor))


@app.get("/api/admin/operations")
@role_required("admin", limit=30)
def admin_operations():
    db = get_db()
    staff = db.users.find({"role": {"$in": ["doctor", "health_worker"]}},
                          {"_id": 0, "id": 1, "role": 1, "name": 1, "username": 1}).sort("name", 1)
    templates = list(db.care_templates.find({"status": {"$in": ["draft", "active"]}}))
    return jsonify(staff=list(staff), facilities=referral_directory(db),
                   templates={"approved": sum(approved(t) for t in templates),
                              "total": len(templates), "demo": demo_enabled()})


def _admin_change(db, action, target):
    db.config_audit.insert_one({"actor_id": g.user["id"], "action": action,
                                "target_id": str(target),
                                "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()})


@app.post("/api/admin/staff")
@role_required("admin", limit=15)
def admin_create_staff():
    if not request.is_json:
        return jsonify(error="JSON required."), 415
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Staff account must be a JSON object."), 400
    role = data.get("role")
    if role not in ("doctor", "health_worker"):
        return jsonify(error="Choose Doctor or Health worker."), 400
    fields = {"username": 120, "name": 100, "place_name": 160, "city": 100, "region": 100}
    staff = {"role": role}
    for field, limit in fields.items():
        value = data.get(field)
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
            return jsonify(error=f"Enter a valid {field.replace('_', ' ')} (up to {limit} characters)."), 400
        staff[field] = value.strip()
    staff["username"] = staff["username"].lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,119}", staff["username"]):
        return jsonify(error="Use 3–120 letters, numbers, periods, underscores or hyphens for the username. Start with a letter or number."), 400
    if role == "doctor":
        for field, bound in (("latitude", 90), ("longitude", 180)):
            value = data.get(field)
            if type(value) not in (int, float) or not -bound <= value <= bound:
                return jsonify(error=f"Hospital {field} must be a number between {-bound} and {bound}."), 400
            staff[field] = float(value)

    db = get_db()
    password = secrets.token_urlsafe(18)
    record = {**staff, "password": bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
              "created_by": g.user["id"], "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    # The ID index protects concurrent inserts. Retry ID collisions without overwriting usernames.
    for _ in range(5):
        staff["id"] = get_next_user_id()
        try:
            db.users.insert_one({**record, "id": staff["id"]})
            break
        except DuplicateKeyError:
            if db.users.find_one({"username": staff["username"]}, {"_id": 1}):
                return jsonify(error="This username is already in use."), 409
    else:
        return jsonify(error="Could not allocate a staff ID. Please retry."), 503

    try:
        _admin_change(db, "staff_created", staff["id"])
    except PyMongoError:
        logger.warning("Could not append staff creation audit entry for user ID %s", staff["id"])
    response = jsonify(staff=staff, initial_password=password)
    response.headers["Cache-Control"] = "no-store"
    return response, 201


@app.post("/api/admin/staff/<int:user_id>/sign-out")
@role_required("admin", limit=15)
def admin_end_sessions(user_id):
    if not request.is_json:
        return jsonify(error="JSON required."), 415
    db = get_db()
    result = db.users.update_one({"id": user_id, "role": {"$in": ["doctor", "health_worker"]}},
                                 {"$inc": {"session_version": 1}})
    if not result.matched_count:
        return jsonify(error="Staff account not found."), 404
    _admin_change(db, "staff_sign_out", user_id)
    return jsonify(ok=True)


@app.post("/api/admin/referrals")
@role_required("admin", limit=15)
def admin_referrals():
    data = request.get_json(silent=True)
    if (not isinstance(data, dict) or type(data.get("active")) is not bool
            or data.get("osm") not in [site["osm"] for site in EYE_HOSPITALS]):
        return jsonify(error="Select a directory entry and a routing status."), 400
    db = get_db()
    db.referral_settings.update_one({"_id": data["osm"]}, {"$set": {
        "excluded": not data["active"], "actor_id": g.user["id"],
        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}}, upsert=True)
    _admin_change(db, "routing_enabled" if data["active"] else "routing_disabled", data["osm"])
    return jsonify(ok=True)


@app.route("/api/logout", methods=["POST"])
def logout():
    resp = jsonify({"ok": True})
    resp.delete_cookie("netra_token")
    return resp


@app.route("/api/me", methods=["GET"])
@role_required("health_worker", "doctor", "admin", "patient")
def me():
    return _profile_response()


def _profile_response():
    return jsonify({key: g.user[key] for key in ("id", "name", "username", "role", "place_name",
        "city", "region", "specialty", "latitude", "longitude", "contact_phone") if key in g.user})


def _handle_profile_request(role: str):
    if request.method == "GET":
        return _profile_response()

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Profile must be a JSON object"}), 400

    fields = {
        "name": 100,
        "place_name": 160,
        "city": 100,
        "region": 100,
        "specialty": 120,
        "contact_phone": 30,
    }
    values = {}
    for field, limit in fields.items():
        value = data.get(field, "")
        if not isinstance(value, str) or len(value.strip()) > limit:
            return jsonify({"error": f"Invalid {field.replace('_', ' ')} (maximum {limit} characters)"}), 400
        values[field] = value.strip()

    if any(not values[field] for field in ("name", "place_name", "city", "region")):
        place_word = "hospital" if role == "doctor" else "hospital / centre"
        return jsonify({"error": f"Name, {place_word}, city and state / region are required"}), 400

    if values["contact_phone"] and not re.fullmatch(r"\+?[0-9 ()-]{7,30}", values["contact_phone"]):
        return jsonify({"error": "Enter a valid contact phone number"}), 400

    for field, bound in (("latitude", 90), ("longitude", 180)):
        value = data.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not -bound <= value <= bound:
            return jsonify({"error": f"{field.capitalize()} must be a number between {-bound} and {bound}"}), 400
        values[field] = float(value)

    db = get_db()
    db.users.update_one(
        {"id": g.user["id"], "role": role},
        {"$set": values},
    )
    g.user.update(values)
    return _profile_response()


@app.route("/api/doc/profile", methods=["GET", "PUT"])
@role_required("doctor")
def doctor_profile():
    return _handle_profile_request("doctor")


@app.route("/api/hw/profile", methods=["GET", "PUT"])
@role_required("health_worker")
def health_worker_profile():
    return _handle_profile_request("health_worker")


@app.route("/api/hw/geocode", methods=["GET"])
@role_required("health_worker", limit=30)
def hw_geocode():
    try:
        results = search_place(request.args.get("q", ""))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except GeocodingError:
        return jsonify(error="Location service unavailable. Please try again."), 503
    return jsonify({
        "results": results,
        "attribution": "Location data © OpenStreetMap contributors",
        "usage": "Explicit searches only; results are cached and are not autocomplete.",
    })


@app.route("/api/hw/reverse-geocode", methods=["GET"])
@role_required("health_worker")
def hw_reverse_geocode():
    lat_str = request.args.get("lat")
    lon_str = request.args.get("lon")
    try:
        lat = float(lat_str)
        lon = float(lon_str)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Coordinates out of range")
    except (TypeError, ValueError):
        return jsonify({"error": "Valid lat and lon coordinates required"}), 400

    try:
        result = reverse_geocode_place(lat, lon)
        return jsonify(result)
    except Exception as exc:
        logger.warning("Reverse geocode failed: %s", type(exc).__name__)
        return jsonify(error="Location service unavailable. Please try again."), 503


@app.route("/api/hw/doctors", methods=["GET"])
@role_required("health_worker")
def hw_doctors():
    db = get_db()
    doctors = list(db.users.find(
        {"role": "doctor"},
        {"_id": 0, "id": 1, "name": 1, "place_name": 1, "city": 1, "region": 1, "specialty": 1, "latitude": 1, "longitude": 1}
    ))
    for doc in doctors:
        doc["pending_count"] = db.cases.count_documents({
            "assigned_doctor_id": doc["id"],
            "status": "Pending",
        })
    return jsonify(doctors)


@app.route("/api/hw/enhance", methods=["POST"])
@role_required("health_worker", limit=15)
def hw_enhance():
    """Return an optional, deterministic derivative without storing either image."""
    photo = request.files.get("photo")
    if photo is None or photo.content_type not in ALLOWED_MIME:
        return jsonify({"error": "JPEG/PNG eye photo required"}), 415
    raw = photo.read()
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        return jsonify({"error": "Invalid image size"}), 413
    try:
        _verify_image_bytes(raw)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 415
    original_qc = check_quality(raw)
    if "dark" not in original_qc.get("issue_codes", []):
        return jsonify({"error": "Enhancement is available only for an underexposed image", "qc": original_qc}), 400
    other_original_failures = [code for code in original_qc.get("issue_codes", []) if code != "dark"]
    if other_original_failures:
        return jsonify({
            "error": "A blurry or otherwise ungradable image must be retaken; enhancement cannot recover missing retinal detail.",
            "qc": original_qc,
        }), 422
    try:
        enhanced, metadata = enhance_dark_image(raw)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 415
    enhanced_qc = check_quality(enhanced)
    eligible = enhanced_qc["passed"] and not other_original_failures
    return jsonify({
        "image": "data:image/png;base64," + base64.b64encode(enhanced).decode("ascii"),
        "originalQc": original_qc,
        "enhancedQc": enhanced_qc,
        "eligibleForInference": eligible,
        "blockingIssues": other_original_failures,
        "metadata": metadata,
        "warning": "Enhancement is an unvalidated viewing aid and does not prove that clinical features are preserved.",
    })


# ── Health Worker routes ──────────────────────────────────────────────────────

@app.route("/api/hw/cases", methods=["GET"])
@role_required("health_worker")
def hw_cases():
    db = get_db()
    cursor = db.cases.find(
        {"health_worker_id": g.user["id"]}
    ).sort("submitted_at", -1)

    result = []
    for c in cursor:
        cdict = doc_to_dict(c)
        result.append(enrich_case(db, cdict, allow_unavailable_identity=True))
    return jsonify(result)


@app.route("/api/hw/cases/<case_id>", methods=["GET"])
@role_required("health_worker")
def hw_case_detail(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case or case.get("health_worker_id") != g.user["id"]:
        return jsonify({"error": "Not found"}), 404
    cdict = enrich_case(db, doc_to_dict(case))
    events_cursor = db.case_events.find({"case_id": case_id}).sort("created_at", 1)
    cdict["events"] = [doc_to_dict(e) for e in events_cursor]
    return jsonify(cdict)


@app.route("/api/cases/<case_id>/patient-contact", methods=["PATCH"])
@role_required("health_worker")
def case_patient_contact(case_id):
    """Update or remove the patient email / consent for the owning health worker."""
    db = get_db()
    case, error = _require_hw_case(db, case_id)
    if error:
        return error
    identity = read_identity(db, case)

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if "patient_email" not in data and "email_consent" not in data and "patient_email_consent" not in data:
        return jsonify({"error": "Provide patient_email and/or email_consent"}), 400

    raw_email = data.get("patient_email", identity.get("patient_email"))
    if raw_email is None or raw_email == "":
        patient_email = ""
    else:
        try:
            patient_email = normalize_email(raw_email)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    if "email_consent" in data or "patient_email_consent" in data:
        consent_val = data.get("email_consent", data.get("patient_email_consent"))
        email_consent = bool(consent_val) if not isinstance(consent_val, str) else consent_val.lower() in ("true", "1", "yes")
    else:
        email_consent = bool(case.get("email_consent") or case.get("patient_email_consent"))

    if not patient_email:
        email_consent = False
        updates = {
            "email_consent": False,
            "email_consent_at": None,
            "patient_email_consent": False,
            "updated_at": now_iso,
        }
    else:
        if not email_consent:
            return jsonify({
                "error": "Patient email consent is required when an email address is provided"
            }), 400
        updates = {
            "email_consent": True,
            "email_consent_at": case.get("email_consent_at") or now_iso,
            "patient_email_consent": True,
            "email_opt_out": False,
            "updated_at": now_iso,
        }

    if not replace_identity(db, case, {**identity, "patient_email": patient_email or None},
                            case_changes=updates, guards={"health_worker_id": g.user["id"]}):
        return jsonify(error="Patient contact changed. Reload the case and try again."), 409
    log_event(db, case_id, g.user["id"], "patient_contact_updated",
              "Email removed" if not patient_email else f"Email updated (consent={email_consent})")
    updated = db.cases.find_one({"id": case_id})
    return jsonify(enrich_case(db, doc_to_dict(updated)))


def _prepare_eye(prefix):
    form = request.form
    # 1. Validate file existence and client MIME
    if prefix + "photo" not in request.files:
        return jsonify({"error": "Eye photo required"}), 400
    photo = request.files[prefix + "photo"]
    if photo.content_type not in ALLOWED_MIME:
        return jsonify({"error": "Only JPEG/PNG accepted"}), 415

    photo_bytes = photo.read()
    if len(photo_bytes) > MAX_UPLOAD_BYTES:
        return jsonify({"error": "File too large (max 15 MB)"}), 413

    # 3. Check actual image format and dimensions with PIL
    try:
        ext, _img_format, _selected_size = _verify_image_bytes(photo_bytes)
    except ValueError:
        return jsonify({"error": "Invalid JPEG/PNG or excessive image dimensions. Please retake."}), 415

    # 4. Verify an enhanced derivative against the immutable original. A client
    # cannot upload an arbitrary edited image and label it as our enhancement.
    image_variant = form.get(prefix + "image_variant", "original")
    original_bytes = photo_bytes
    original_qc = None
    enhancement_meta = None
    if image_variant == "enhanced":
        original_upload = request.files.get(prefix + "original_photo")
        if original_upload is None or original_upload.content_type not in ALLOWED_MIME:
            return jsonify({"error": "Original eye photo is required with an enhanced derivative"}), 400
        original_bytes = original_upload.read()
        if not original_bytes or len(original_bytes) > MAX_UPLOAD_BYTES:
            return jsonify({"error": "Invalid original image size"}), 413
        try:
            _verify_image_bytes(original_bytes)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 415
        original_qc = check_quality(original_bytes)
        blocking = [code for code in original_qc.get("issue_codes", []) if code != "dark"]
        if "dark" not in original_qc.get("issue_codes", []) or blocking:
            return jsonify({"error": "Enhancement cannot bypass blur, exposure, or retinal-field failures", "qc": original_qc}), 422
        try:
            expected, enhancement_meta = enhance_dark_image(original_bytes)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 415
        if not hashlib.sha256(expected).digest() == hashlib.sha256(photo_bytes).digest():
            return jsonify({"error": "Enhanced image does not match the approved deterministic transformation"}), 400
        with Image.open(io.BytesIO(original_bytes)) as original_image, Image.open(io.BytesIO(photo_bytes)) as enhanced_image:
            if original_image.size != enhanced_image.size:
                return jsonify({"error": "Enhanced image geometry must match the original"}), 400
    elif image_variant != "original":
        return jsonify({"error": "Image variant must be original or enhanced"}), 400

    # 5. Image quality check using the explicitly selected image.
    qc = check_quality(photo_bytes)
    if not qc["passed"]:
        return jsonify({"error": "image_quality", "message": qc["message"], "qc": qc}), 422

    return {
        "ext": ext, "photo": photo_bytes, "original": original_bytes,
        "original_mime": original_upload.content_type if image_variant == "enhanced" else None,
        "variant": image_variant, "qc": qc, "original_qc": original_qc,
        "enhancement": enhancement_meta,
    }


def uncertainty_for(pred):
    """Review flags are operational heuristics, not diagnostic cutoffs."""
    score = pred["confidence"]
    raw = pred.get("raw_confidence", score)
    probs = sorted((pred.get("class_probabilities") or {}).values(), reverse=True)
    reasons = []
    if score < MODEL_MIN_CONFIDENCE:
        reasons.append("very_low_score")
    elif score < URGENT_CONFIDENCE_THRESHOLD:
        reasons.append("low_score")
    if raw < URGENT_CONFIDENCE_THRESHOLD and score >= URGENT_CONFIDENCE_THRESHOLD:
        reasons.append("low_raw_score")
    margin = entropy = None
    if len(probs) == 5:
        margin = probs[0] - probs[1]
        entropy = -sum(p * math.log(p) for p in probs if p > 0) / math.log(5)
        if margin < .12:
            reasons.append("close_grades")
        if entropy >= .80:
            reasons.append("diffuse_probabilities")
    return {"flagged": bool(reasons), "reasons": reasons, "margin": margin,
            "normalized_entropy": entropy, "policy": "review-v1"}


def _store_eye(db, case_id, side, analysis, now_iso):
    prefix = side + "_" if side else ""
    ext, photo_bytes = analysis["ext"], analysis["photo"]
    original_bytes, image_variant = analysis["original"], analysis["variant"]
    qc, original_qc = analysis["qc"], analysis["original_qc"]
    enhancement_meta, pred = analysis["enhancement"], analysis["pred"]
    grade, confidence = pred["grade"], pred["confidence"]
    heatmap_bytes = pred["heatmap_bytes"]
    photo_filename = f"{prefix}{case_id}.{ext}"
    photo_mime = "image/jpeg" if ext == "jpg" else "image/png"

    photo_file_id = save_image_to_gridfs(
        db,
        photo_bytes,
        filename=photo_filename,
        content_type=photo_mime,
        metadata={"case_id": case_id, "type": prefix + "photo", "variant": image_variant},
    )
    original_photo_file_id = None
    if image_variant == "enhanced":
        original_photo_file_id = save_image_to_gridfs(
            db, original_bytes, filename=f"{prefix}original_{case_id}", content_type=analysis["original_mime"],
            metadata={"case_id": case_id, "type": prefix + "original_photo", "immutable": True},
        )
    heatmap_file_id = save_image_to_gridfs(
        db,
        heatmap_bytes,
        filename=f"{prefix}hm_{case_id}.png",
        content_type="image/png",
        metadata={"case_id": case_id, "type": prefix + "heatmap"},
    )
    return {
        "image_file_id": photo_file_id,
        "original_image_file_id": original_photo_file_id,
        "image_variant": image_variant,
        "image_enhanced": image_variant == "enhanced",
        "enhancement_version": enhancement_meta["version"] if enhancement_meta else None,
        "enhancement_metadata": enhancement_meta,
        "original_qc": original_qc,
        "enhancement_selected_at": now_iso if image_variant == "enhanced" else None,
        "heatmap_file_id": heatmap_file_id,
        "image_path": f"gridfs://{photo_file_id}",
        "heatmap_path": f"gridfs://{heatmap_file_id}",
        "qc_blur": qc["blur"],
        "qc_brightness": qc["brightness"],
        "qc_circle": qc["circle"],
        "qc_retina_likeness": qc.get("retina_likeness"),
        "qc_retina_identity_passed": qc.get("retina_identity_passed"),
        "qc_passed": 1,
        "qc_message": qc["message"],
        "ai_grade": grade,
        "ai_confidence": confidence,
        "model_mode": pred["model_mode"],
        "model_version": pred["model_version"],
        "class_probabilities": pred.get("class_probabilities"),
        "explanation_type": pred["explanation_type"],
        "model_calibrated": pred["model_calibrated"],
        "raw_confidence": pred.get("raw_confidence", confidence),
        "calibration": pred.get("calibration"),
        "uncertainty": analysis["uncertainty"],
        "lesion_aware_grading": pred.get("lesion_aware_grading", False),
        "lesion_model_version": pred.get("lesion_model_version"),
        "urgent": analysis["urgent"],
        "original_sha256": hashlib.sha256(original_bytes).hexdigest(),
        "selected_sha256": hashlib.sha256(photo_bytes).hexdigest(),
    }


def _eye_file(case, field, kind):
    side = request.args.get("eye")
    if side is None:
        return case.get(field), kind
    if side not in ("left", "right") or side not in case.get("eyes", {}):
        return None, None
    return case["eyes"][side].get(field), f"{side}_{kind}"


def _report_photos(db, case):
    photos = {}
    for side, eye in case.get("eyes", {}).items():
        result = get_image_from_gridfs(db, file_id=eye["image_file_id"], case_id=case["id"],
                                       image_type=f"{side}_photo")
        if result:
            photos[side] = result[0]
    return photos


@app.route("/api/hw/submit", methods=["POST"])
@role_required("health_worker", limit=20)
def hw_submit():
    # Validate shared patient fields
    form = request.form
    hw = g.user
    submission_id = form.get("submission_id", "")
    submission_key = None
    if submission_id:
        try:
            submission_uuid = str(uuid.UUID(submission_id))
        except ValueError:
            return jsonify(error="Invalid screening submission ID."), 400
        submission_key = f"screening:{hw['id']}:{submission_uuid}"
        existing = get_db().cases.find_one({"_id": submission_key})
        if existing:
            return jsonify(enrich_case(get_db(), doc_to_dict(existing)))
    screening_patient_id = form.get("screening_patient_id", "").strip()
    if (screening_patient_id or submission_id) and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{2,39}", screening_patient_id):
        return jsonify(error="Enter a pseudonymous patient ID with 3–40 letters, numbers, hyphens or underscores."), 400
    patient_name = form.get("patient_name", "").strip()
    patient_mobile = form.get("patient_mobile", "").strip()
    patient_place = form.get("patient_place", "").strip()
    patient_age_str = form.get("patient_age", "")
    consent = form.get("consent", "false")
    try:
        patient_email = normalize_email(form.get("patient_email"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    email_consent = (
        form.get("email_consent", form.get("patient_email_consent", "false")) == "true"
    )
    if patient_email and not email_consent:
        return jsonify({
            "error": "Patient email consent is required when an email address is provided"
        }), 400
    if email_consent and not patient_email:
        return jsonify({"error": "Email is required when email notification consent is given"}), 400

    if not all([patient_name, patient_mobile, patient_place, patient_age_str]):
        return jsonify({"error": "All required fields must be filled"}), 400
    if consent != "true":
        return jsonify({"error": "Patient consent is required"}), 400

    if not re.fullmatch(r"[0-9]{10}", patient_mobile):
        return jsonify({"error": "Mobile number must be 10 digits"}), 400

    try:
        patient_age = int(patient_age_str)
        if not (1 <= patient_age <= 120):
            raise ValueError
    except ValueError:
        return jsonify({"error": "Invalid age"}), 400

    diabetes_duration = None
    if form.get("diabetes_duration"):
        try:
            diabetes_duration = int(form.get("diabetes_duration"))
            if not 0 <= diabetes_duration <= patient_age:
                raise ValueError
        except ValueError:
            return jsonify({"error": "Diabetes duration must be between zero and patient age"}), 400

    if len(patient_name) > 120 or len(patient_place) > 200:
        return jsonify({"error": "Name or place is too long"}), 400

    try:
        resolved_place = resolve_place_token(form.get("place_token", ""), patient_place)
    except (ValueError, KeyError, TypeError):
        return jsonify(error="Select a verified match for the entered place / village before submitting.",
                       code="place_verification_required"), 400
    patient_latitude = resolved_place["latitude"]
    patient_longitude = resolved_place["longitude"]
    coordinate_source = "geocoded"

    mode = form.get("capture_mode", "")
    modes = {"both": ("right", "left"), "right": ("right",), "left": ("left",), "": ("",)}
    if not mode and any(k in form for k in ("eyes_confirmed", "capture_mode", "missing_eye_reason", "laterality_override")):
        return jsonify(error="Capture mode required"), 400
    if mode not in modes:
        return jsonify(error="Invalid capture mode"), 400
    sides = modes[mode]
    missing_reason = form.get("missing_eye_reason", "").strip()
    override = form.get("laterality_override", "").strip()
    if mode in ("left", "right") and not 5 <= len(missing_reason) <= 300:
        return jsonify(error="Explain why the other eye could not be captured (5–300 characters)."), 400
    if mode and form.get("eyes_confirmed") != "true":
        return jsonify(error="Confirm the patient and eye labels before submission."), 400
    allowed = set()
    conflicts = []
    for side in sides:
        prefix = side + "_" if side else ""
        allowed.add(prefix + "photo")
        original = prefix + "photo"
        if form.get(prefix + "image_variant") == "enhanced":
            original = prefix + "original_photo"
            allowed.add(original)
        if side and original in request.files:
            labels = set(re.split("[^a-z]+", (request.files[original].filename or "").lower()))
            if labels.intersection({"left", "os"} if side == "right" else {"right", "od"}):
                conflicts.append(side)
    if set(request.files) != allowed or any(len(request.files.getlist(k)) != 1 for k in allowed):
        return jsonify(error="Provide exactly one selected photo per required eye and matching originals."), 400
    if conflicts and not 5 <= len(override) <= 300:
        return jsonify(error="Check conflicting eye labels and document the correction.", eye=conflicts[0]), 400

    analyses = {}
    for side in sides:
        result = _prepare_eye(side + "_" if side else "")
        if isinstance(result, tuple):
            response, status = result
            return (jsonify(**response.get_json(), eye=side), status) if side else result
        analyses[side] = result
    if mode == "both":
        left, right = analyses["left"], analyses["right"]
        try:
            duplicate = any(same_capture(a, b)
                            for a in {left["original"], left["photo"]}
                            for b in {right["original"], right["photo"]})
        except (ValueError, OSError):
            return jsonify(error="Could not compare eye photos. Please replace the files."), 422
        if duplicate:
            return jsonify(error="These look like copies of the same photo. Capture each eye separately.",
                           code="duplicate_eye"), 422

    for side, analysis in analyses.items():
        try:
            pred = model_predict(analysis["photo"])
        except ImageQualityError as exc:
            return jsonify(error="image_quality", message=str(exc), eye=side,
                           qc={"passed": False, "issue_codes": ["ml_quality"]}), 422
        except ModelUnavailableError as exc:
            logger.warning("Real model analysis unavailable: %s", type(exc).__name__)
            return jsonify(error="model_unavailable", message=str(exc), eye=side), 503
        uncertainty = uncertainty_for(pred)
        # A low score on a QC-passing image must not discard the patient.
        analysis.update(pred=pred, uncertainty=uncertainty,
                        urgent=is_urgent(pred["grade"], pred["confidence"]) or uncertainty["flagged"])
    flagged = [side or "scan" for side, a in analyses.items() if a["uncertainty"]["flagged"]]
    primary = max(sides, key=lambda side: analyses[side]["pred"]["grade"])
    grade = analyses[primary]["pred"]["grade"]
    confidence = analyses[primary]["pred"]["confidence"]
    urgent = any(a["urgent"] for a in analyses.values())

    # 7. Assign from the patient's validated case coordinates, not the health
    # worker profile or the free-text village name.
    db = get_db()
    try:
        doctor_id, routing_note, routing_details = assign_doctor(
            patient_latitude, patient_longitude, db=db, return_details=True
        )
    except RuntimeError:
        return jsonify({"error": "No doctors available. Contact the administrator."}), 503

    # 8. Store images in GridFS and create the screening and identity records.
    check_key()
    case_id = str(uuid.uuid4())
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        records = {side: _store_eye(db, case_id, side, analysis, now_iso)
                   for side, analysis in analyses.items()}
    except Exception:
        logger.exception("Failed to store images in GridFS for case %s", case_id)
        delete_case_images(db, case_id)
        return jsonify({"error": "Failed to store image durably. Please try again."}), 500

    capture = {}
    if mode:
        capture = {"capture_mode": mode, "primary_eye": primary, "eyes": records,
                   "missing_eye_reason": missing_reason if mode != "both" else "",
                   "laterality_override": override if conflicts else "",
                   "laterality_conflicts": conflicts, "eyes_confirmed_at": now_iso,
                   "eyes_confirmed_by": hw["id"]}
    case_doc = {
        "id": case_id,
        "public_report_access_token": secrets.token_urlsafe(32),
        "health_worker_id": hw["id"],
        "assigned_doctor_id": doctor_id,
        "routing_note": routing_note,
        "routing_distance_km": routing_details["distance_km"],
        "routing_details": routing_details,
        "patient_name": patient_name,
        "patient_email": patient_email or None,
        "email_consent": bool(patient_email and email_consent),
        "email_consent_at": now_iso if (patient_email and email_consent) else None,
        "email_opt_out": False,
        "patient_email_consent": bool(patient_email and email_consent),
        "patient_mobile": patient_mobile,
        "patient_place": patient_place,
        "patient_latitude": patient_latitude,
        "patient_longitude": patient_longitude,
        "coordinate_source": coordinate_source,
        "geocoding_provider": resolved_place["provider"],
        "geocoding_place_id": resolved_place["place_id"],
        "geocoding_display_name": resolved_place["display_name"],
        "patient_age": patient_age,
        "diabetes_duration": diabetes_duration,
        **({"screening_patient_id": screening_patient_id} if screening_patient_id else {}),
        **records[primary],
        "uncertain_eyes": flagged,
        "severity_priority": grade >= URGENT_GRADE_THRESHOLD,
        **capture,
        "doctor_grade": None,
        "doctor_note": "",
        "referral_note": "",
        "status": "Pending",
        "urgent": 1 if urgent else 0,
        "simulated": 0,
        "consent_at": now_iso,
        "submitted_at": now_iso,
        "updated_at": now_iso,
    }

    if submission_key:
        case_doc["_id"] = submission_key
    identity = legacy_identity(case_doc)
    for field in IDENTITY_FIELDS:
        case_doc.pop(field, None)
    identity_ref = None
    try:
        identity_ref = write_identity(db, case_id, identity)
        case_doc[REFERENCE] = identity_ref
        db.cases.insert_one(case_doc)
    except DuplicateKeyError:
        if identity_ref:
            db.case_identities.delete_one({"_id": identity_ref})
        delete_case_images(db, case_id)
        existing = db.cases.find_one({"_id": submission_key}) if submission_key else None
        if existing:
            return jsonify(enrich_case(db, doc_to_dict(existing)))
        return jsonify(error="Database error recording screening case. Please try again."), 500
    except Exception:
        logger.error("Failed to insert screening %s", case_id)
        # Do not delete files or identity when MongoDB may have committed the case.
        if db.cases.find_one({"id": case_id}):
            return jsonify(enrich_case(db, doc_to_dict(case_doc))), 200
        if identity_ref:
            db.case_identities.delete_one({"_id": identity_ref})
        delete_case_images(db, case_id)
        return jsonify(error="Database error recording screening case. Please try again."), 500

    try:
        log_event(db, case_id, hw["id"], "submitted", f"Grade {grade}, conf {confidence:.2f}")
        log_event(db, case_id, hw["id"], "consent_recorded", "Health worker confirmed patient consent")
        log_event(db, case_id, None, "doctor_assigned", routing_note)
        if mode:
            log_event(db, case_id, hw["id"], "eyes_confirmed", f"Capture={mode}; filename conflicts={conflicts}")
        if any(a["variant"] == "enhanced" for a in analyses.values()):
            log_event(db, case_id, hw["id"], "image_enhanced", f"{ENHANCEMENT_VERSION}; original preserved; selected for inference")
        if flagged:
            log_event(db, case_id, None, "uncertainty_review", ", ".join(flagged))
        if urgent:
            log_event(db, case_id, None, "flagged_urgent", ", ".join(
                f"{side or 'scan'}: Grade={a['pred']['grade']}, Conf={a['pred']['confidence']:.2f}"
                for side, a in analyses.items() if a["urgent"]))
    except Exception as e:
        logger.error("Failed to insert case document for case %s: %s", case_id, type(e).__name__)
        # Never leave a submitted case pointing at deleted files after an audit failure.
        db.cases.delete_one({"id": case_id})
        db.case_identities.delete_many({"case_id": case_id})
        db.case_events.delete_many({"case_id": case_id})
        delete_case_images(db, case_id)
        return jsonify({"error": "Database error recording screening case."}), 500

    case_dict = doc_to_dict(case_doc)
    enriched = enrich_case(db, case_dict)

    doctor_row = db.users.find_one({"id": doctor_id}, {"name": 1, "place_name": 1, "_id": 0}) or {}
    try:
        notify_case_received(db, case_doc, doctor_row)
    except Exception:
        logger.exception("Patient email notify failed after create for case %s", case_id)

    notification = (
        f"Doctor notified in-app: the case is in {enriched['doctor_name']}'s queue "
        f"({enriched['doctor_place']})."
    )
    if patient_email and email_consent:
        notification += " Patient status email queued when SMTP is configured."
    else:
        notification += " No patient email notifications for this case."
    if grade >= URGENT_GRADE_THRESHOLD:
        notification = f"Priority grade. {notification}"
    elif flagged:
        notification = f"Uncertain model result. Prioritized for doctor review. {notification}"

    enriched["notification"] = notification
    enriched["grade_label"] = GRADE_LABELS.get(grade, "Unknown")
    return jsonify(enriched), 201


@app.route("/api/cases/<case_id>/forward-options", methods=["GET"])
@role_required("health_worker")
def case_forward_options(case_id):
    """List all doctors for forwarding, nearest first with one Recommended marker."""
    db = get_db()
    case, error = _require_hw_case(db, case_id)
    if error:
        return error
    case = with_identity(db, case)

    doctors = list(db.users.find(
        {"role": "doctor"},
        {"_id": 0, "id": 1, "name": 1, "place_name": 1, "latitude": 1, "longitude": 1},
    ))
    pending_counts = {doc["id"]: pending_case_count(db, doc["id"]) for doc in doctors}
    payload = build_forward_options(
        doctors,
        pending_counts,
        case.get("patient_latitude"),
        case.get("patient_longitude"),
        case.get("assigned_doctor_id"),
    )
    payload["case_id"] = case_id
    payload["current_doctor_id"] = case.get("assigned_doctor_id")
    return jsonify(payload)


@app.route("/api/cases/<case_id>/forward", methods=["POST"])
@role_required("health_worker")
def case_forward(case_id):
    """Atomically reassign a pending case to another doctor and audit the forward."""
    db = get_db()
    case, error = _require_hw_case(db, case_id)
    if error:
        return error
    case = with_identity(db, case)

    if case.get("status") != "Pending":
        return jsonify({
            "error": f"Only pending cases can be forwarded (current status: {case.get('status')})."
        }), 409

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400

    doctor_id = data.get("doctor_id")
    try:
        doctor_id = int(doctor_id)
    except (TypeError, ValueError):
        return jsonify({"error": "doctor_id must be an integer"}), 400

    reason = str(data.get("reason") or "").strip()
    if len(reason) > 300:
        return jsonify({"error": "reason must be at most 300 characters"}), 400

    current_doctor_id = case.get("assigned_doctor_id")
    if doctor_id == current_doctor_id:
        return jsonify({"error": "Case is already assigned to this doctor"}), 400

    target = db.users.find_one({"id": doctor_id, "role": "doctor"}, {"_id": 0})
    if not target:
        return jsonify({"error": "Doctor not found"}), 404

    target_pending = pending_case_count(db, doctor_id)
    warning = None
    if target_pending >= OVERFLOW_THRESHOLD:
        warning = (
            f"{target['name']}'s queue is at capacity "
            f"({target_pending} pending ≥ {OVERFLOW_THRESHOLD}). Forwarding was still applied."
        )

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    distance_km = None
    lat, lon = case.get("patient_latitude"), case.get("patient_longitude")
    try:
        if lat is not None and lon is not None:
            distance_km = round(
                haversine_km(float(lat), float(lon), float(target["latitude"]), float(target["longitude"])),
                1,
            )
    except (TypeError, ValueError):
        distance_km = None

    doctors = list(db.users.find(
        {"role": "doctor"},
        {"_id": 0, "id": 1, "name": 1, "place_name": 1, "latitude": 1, "longitude": 1},
    ))
    pending_counts = {doc["id"]: pending_case_count(db, doc["id"]) for doc in doctors}
    options = build_forward_options(doctors, pending_counts, lat, lon, current_doctor_id)
    recommended_id = next((row["doctor_id"] for row in options["doctors"] if row["is_recommended"]), None)
    was_recommended = recommended_id == doctor_id

    if distance_km is not None:
        routing_note = (
            f"Forwarded by health worker to {target['name']} "
            f"({target.get('place_name') or '—'}, {distance_km:.1f} km away)."
        )
    else:
        routing_note = (
            f"Forwarded by health worker to {target['name']} "
            f"({target.get('place_name') or '—'})."
        )
    if reason:
        routing_note += f" Reason: {reason}"

    next_forward_count = int(case.get("forward_count") or 0) + 1
    result = db.cases.update_one(
        {
            "id": case_id,
            "health_worker_id": g.user["id"],
            "assigned_doctor_id": current_doctor_id,
            "status": "Pending",
        },
        {
            "$set": {
                "assigned_doctor_id": doctor_id,
                "routing_note": routing_note,
                "routing_distance_km": distance_km,
                "forwarded_from_doctor_id": current_doctor_id,
                "forwarded_to_doctor_id": doctor_id,
                "forwarded_by": g.user["id"],
                "forward_reason": reason,
                "forwarded_at": now_iso,
                "forwarded_recommended": was_recommended,
                "forward_count": next_forward_count,
                "updated_at": now_iso,
            },
        },
    )
    if result.matched_count == 0:
        return jsonify({
            "error": "Case could not be forwarded because it changed concurrently "
                     "(already reviewed or reassigned)."
        }), 409

    db.case_events.insert_one({
        "case_id": case_id,
        "actor_id": g.user["id"],
        "event_type": "forwarded",
        "detail": routing_note,
        "from_doctor_id": current_doctor_id,
        "to_doctor_id": doctor_id,
        "forwarded_by": g.user["id"],
        "reason": reason,
        "was_recommended": was_recommended,
        "forward_count": next_forward_count,
        "created_at": now_iso,
    })

    updated = db.cases.find_one({"id": case_id})
    try:
        notify_doctor_moved(
            db, updated, event_type="case_forwarded", doctor=target,
            unique_part=f"fwd-{doctor_id}-c{next_forward_count}",
        )
    except Exception:
        logger.exception("Patient email notify failed after forward for case %s", case_id)

    payload = enrich_case(db, doc_to_dict(updated))
    payload["grade_label"] = GRADE_LABELS.get(payload.get("ai_grade"), "Unknown")
    if warning:
        payload["warning"] = warning
    return jsonify(payload)


# ── Doctor-to-doctor transfer ─────────────────────────────────────────────────

@app.route("/api/cases/<case_id>/transfer-options", methods=["GET"])
@role_required("doctor")
def case_transfer_options(case_id):
    """Doctor list for transfer requests; excludes the sender (current assignee)."""
    db = get_db()
    expire_overdue_transfers(db)
    case, error = _require_assigned_doctor_case(db, case_id)
    if error:
        return error
    case = with_identity(db, case)
    doctors = list(db.users.find(
        {"role": "doctor"},
        {"_id": 0, "id": 1, "name": 1, "place_name": 1, "latitude": 1, "longitude": 1},
    ))
    pending_counts = {doc["id"]: pending_case_count(db, doc["id"]) for doc in doctors}
    payload = build_forward_options(
        doctors,
        pending_counts,
        case.get("patient_latitude"),
        case.get("patient_longitude"),
        case.get("assigned_doctor_id"),
    )
    # Sender is never a transfer target.
    payload["doctors"] = [row for row in payload["doctors"] if not row["is_current"]]
    for row in payload["doctors"]:
        row["is_recommended"] = False
    if not payload["location_missing"]:
        for row in payload["doctors"]:
            row["is_recommended"] = True
            break
    payload["case_id"] = case_id
    payload["current_doctor_id"] = case.get("assigned_doctor_id")
    payload["reason_types"] = list(TRANSFER_REASON_TYPES)
    open_req = _open_transfer_for_case(db, case_id)
    payload["open_transfer_request"] = transfer_summary(db, open_req) if open_req else None
    return jsonify(payload)


@app.route("/api/cases/<case_id>/transfer-request", methods=["POST"])
@role_required("doctor")
def case_transfer_request(case_id):
    """Create a pending transfer request; case stays with the sender until accepted."""
    db = get_db()
    expire_overdue_transfers(db)
    case, error = _require_assigned_doctor_case(db, case_id)
    if error:
        return error
    if case.get("status") != "Pending":
        return jsonify({
            "error": f"Only pending cases can be transferred (current status: {case.get('status')})."
        }), 409
    if _open_transfer_for_case(db, case_id):
        return jsonify({"error": "An open transfer request already exists for this case"}), 409

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400
    try:
        to_doctor_id = int(data.get("doctor_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "doctor_id must be an integer"}), 400
    reason_type = validate_reason_type(data.get("reason_type"))
    if not reason_type:
        return jsonify({
            "error": f"reason_type must be one of: {', '.join(TRANSFER_REASON_TYPES)}"
        }), 400
    note = str(data.get("note") or "").strip()
    if len(note) > 300:
        return jsonify({"error": "note must be at most 300 characters"}), 400
    if to_doctor_id == g.user["id"]:
        return jsonify({"error": "Cannot transfer a case to yourself"}), 400

    target = db.users.find_one({"id": to_doctor_id, "role": "doctor"}, {"_id": 0})
    if not target:
        return jsonify({"error": "Doctor not found"}), 404

    now = utc_now()
    now_iso = to_iso(now)
    urgent = is_transfer_urgent(case)
    expires = compute_expires_at(urgent, now)
    request_id = new_transfer_id()
    doc = {
        "id": request_id,
        "case_id": case_id,
        "from_doctor_id": g.user["id"],
        "to_doctor_id": to_doctor_id,
        "reason_type": reason_type,
        "note": note,
        "is_urgent": urgent,
        "status": "pending",
        "decline_reason": "",
        "created_at": now_iso,
        "responded_at": None,
        "expires_at": to_iso(expires),
    }
    db.transfer_requests.insert_one(doc)
    db.case_events.insert_one({
        "case_id": case_id,
        "actor_id": g.user["id"],
        "event_type": "transfer_requested",
        "detail": f"Transfer requested to {target.get('name')} ({reason_type}).",
        "transfer_request_id": request_id,
        "from_doctor_id": g.user["id"],
        "to_doctor_id": to_doctor_id,
        "reason_type": reason_type,
        "note": note,
        "created_at": now_iso,
    })
    return jsonify(transfer_summary(db, doc)), 201


@app.route("/api/doctor/transfer-requests", methods=["GET"])
@role_required("doctor")
def doctor_transfer_requests():
    """Incoming and outgoing transfer summaries for the logged-in doctor."""
    db = get_db()
    expire_overdue_transfers(db)
    doctor_id = g.user["id"]
    incoming_rows = list(db.transfer_requests.find({"to_doctor_id": doctor_id}))
    outgoing_rows = list(db.transfer_requests.find({"from_doctor_id": doctor_id}))
    incoming = [transfer_summary(db, row) for row in incoming_rows]
    outgoing = [transfer_summary(db, row) for row in outgoing_rows]

    def _sort_key(item):
        pending_first = 0 if item.get("status") == "pending" else 1
        urgent_first = 0 if item.get("is_urgent") else 1
        return (pending_first, urgent_first, item.get("created_at") or "")

    incoming.sort(key=_sort_key)
    outgoing.sort(key=_sort_key)
    return jsonify({"incoming": incoming, "outgoing": outgoing})


@app.route("/api/transfer-requests/<request_id>/accept", methods=["POST"])
@role_required("doctor")
def transfer_accept(request_id):
    db = get_db()
    expire_overdue_transfers(db)
    req_doc = db.transfer_requests.find_one({"id": request_id})
    if not req_doc:
        return jsonify({"error": "Transfer request not found"}), 404
    if req_doc.get("to_doctor_id") != g.user["id"]:
        return jsonify({"error": "Only the receiving doctor can accept this transfer"}), 403
    if req_doc.get("status") != "pending":
        return jsonify({"error": f"Transfer request is {req_doc.get('status')}, not pending"}), 409

    case = db.cases.find_one({"id": req_doc["case_id"]})
    if not case:
        return jsonify({"error": "Case not found"}), 404

    now_iso = to_iso(utc_now())
    next_forward_count = int(case.get("forward_count") or 0) + 1
    sender_id = req_doc["from_doctor_id"]
    target = db.users.find_one({"id": g.user["id"]}, {"name": 1, "place_name": 1, "_id": 0}) or {}
    routing_note = (
        f"Transferred from doctor to {target.get('name') or 'receiving doctor'} "
        f"({target.get('place_name') or '—'}). Reason: {req_doc.get('reason_type')}."
    )
    if req_doc.get("note"):
        routing_note += f" Note: {req_doc['note']}"

    case_result = db.cases.update_one(
        {
            "id": req_doc["case_id"],
            "assigned_doctor_id": sender_id,
            "status": "Pending",
        },
        {"$set": {
            "assigned_doctor_id": g.user["id"],
            "routing_note": routing_note,
            "transferred_from_doctor_id": sender_id,
            "transferred_at": now_iso,
            "transfer_reason_type": req_doc.get("reason_type"),
            "transfer_note": req_doc.get("note") or "",
            "forward_count": next_forward_count,
            "updated_at": now_iso,
        }},
    )
    if case_result.matched_count == 0:
        return jsonify({
            "error": "Case could not be transferred because it changed concurrently "
                     "(already reviewed, reassigned, or no longer pending)."
        }), 409

    req_result = db.transfer_requests.update_one(
        {"id": request_id, "status": "pending", "to_doctor_id": g.user["id"]},
        {"$set": {"status": "accepted", "responded_at": now_iso}},
    )
    if req_result.matched_count == 0:
        # Extremely unlikely after case move; surface race clearly.
        return jsonify({"error": "Transfer request changed concurrently before accept"}), 409

    db.case_events.insert_one({
        "case_id": req_doc["case_id"],
        "actor_id": g.user["id"],
        "event_type": "transfer_accepted",
        "detail": routing_note,
        "transfer_request_id": request_id,
        "from_doctor_id": sender_id,
        "to_doctor_id": g.user["id"],
        "forward_count": next_forward_count,
        "created_at": now_iso,
    })
    updated = db.cases.find_one({"id": req_doc["case_id"]})
    try:
        notify_doctor_moved(
            db, updated, event_type="doctor_assigned", doctor=target,
            unique_part=f"xfer-{request_id}",
        )
    except Exception:
        logger.exception("Patient email notify failed after transfer accept %s", request_id)

    payload = redact_patient_contact(enrich_case(db, doc_to_dict(updated)))
    payload["grade_label"] = GRADE_LABELS.get(payload.get("ai_grade"), "Unknown")
    payload["transfer_request"] = transfer_summary(db, {**req_doc, "status": "accepted", "responded_at": now_iso})
    return jsonify(payload)


@app.route("/api/transfer-requests/<request_id>/decline", methods=["POST"])
@role_required("doctor")
def transfer_decline(request_id):
    db = get_db()
    expire_overdue_transfers(db)
    req_doc = db.transfer_requests.find_one({"id": request_id})
    if not req_doc:
        return jsonify({"error": "Transfer request not found"}), 404
    if req_doc.get("to_doctor_id") != g.user["id"]:
        return jsonify({"error": "Only the receiving doctor can decline this transfer"}), 403
    if req_doc.get("status") != "pending":
        return jsonify({"error": f"Transfer request is {req_doc.get('status')}, not pending"}), 409

    data = request.get_json(silent=True) or {}
    if data and not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400
    decline_reason = str((data or {}).get("decline_reason") or "").strip()
    if len(decline_reason) > 300:
        return jsonify({"error": "decline_reason must be at most 300 characters"}), 400

    now_iso = to_iso(utc_now())
    result = db.transfer_requests.update_one(
        {"id": request_id, "status": "pending", "to_doctor_id": g.user["id"]},
        {"$set": {
            "status": "declined",
            "decline_reason": decline_reason,
            "responded_at": now_iso,
        }},
    )
    if result.matched_count == 0:
        return jsonify({"error": "Transfer request changed concurrently before decline"}), 409

    detail = "Transfer declined by receiving doctor."
    if decline_reason:
        detail += f" Reason: {decline_reason}"
    db.case_events.insert_one({
        "case_id": req_doc["case_id"],
        "actor_id": g.user["id"],
        "event_type": "transfer_declined",
        "detail": detail,
        "transfer_request_id": request_id,
        "from_doctor_id": req_doc.get("from_doctor_id"),
        "to_doctor_id": g.user["id"],
        "decline_reason": decline_reason,
        "created_at": now_iso,
    })
    updated = db.transfer_requests.find_one({"id": request_id})
    return jsonify(transfer_summary(db, updated))


@app.route("/api/transfer-requests/<request_id>/cancel", methods=["POST"])
@role_required("doctor")
def transfer_cancel(request_id):
    db = get_db()
    expire_overdue_transfers(db)
    req_doc = db.transfer_requests.find_one({"id": request_id})
    if not req_doc:
        return jsonify({"error": "Transfer request not found"}), 404
    if req_doc.get("from_doctor_id") != g.user["id"]:
        return jsonify({"error": "Only the sending doctor can cancel this transfer"}), 403
    if req_doc.get("status") != "pending":
        return jsonify({"error": f"Transfer request is {req_doc.get('status')}, not pending"}), 409

    now_iso = to_iso(utc_now())
    result = db.transfer_requests.update_one(
        {"id": request_id, "status": "pending", "from_doctor_id": g.user["id"]},
        {"$set": {"status": "cancelled", "responded_at": now_iso}},
    )
    if result.matched_count == 0:
        return jsonify({"error": "Transfer request changed concurrently before cancel"}), 409

    db.case_events.insert_one({
        "case_id": req_doc["case_id"],
        "actor_id": g.user["id"],
        "event_type": "transfer_cancelled",
        "detail": "Transfer request cancelled by sending doctor.",
        "transfer_request_id": request_id,
        "from_doctor_id": g.user["id"],
        "to_doctor_id": req_doc.get("to_doctor_id"),
        "created_at": now_iso,
    })
    updated = db.transfer_requests.find_one({"id": request_id})
    return jsonify(transfer_summary(db, updated))


@app.route("/api/hw/cases/<case_id>/image", methods=["GET"])
@role_required("health_worker")
def hw_image(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case or case.get("health_worker_id") != g.user["id"]:
        return jsonify({"error": "Not found"}), 404

    img_type = request.args.get("type", "photo")
    file_fields = {"photo": "image_file_id", "heatmap": "heatmap_file_id", "original_photo": "original_image_file_id"}
    if img_type not in file_fields:
        return jsonify({"error": "Image type must be photo, original_photo, or heatmap"}), 400
    file_id, img_type = _eye_file(case, file_fields[img_type], img_type)
    if not img_type:
        return jsonify(error="Eye not found"), 404

    res = get_image_from_gridfs(db, file_id=file_id, case_id=case_id, image_type=img_type)
    if not res:
        return jsonify({"error": "Image not found"}), 404

    data_bytes, filename, content_type = res
    return send_file(io.BytesIO(data_bytes), mimetype=content_type, download_name=filename)


@app.route("/api/hw/cases/<case_id>/pdf", methods=["GET"])
@role_required("health_worker")
def hw_pdf(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case or case.get("health_worker_id") != g.user["id"]:
        return jsonify({"error": "Not found"}), 404

    cdict = enrich_case(db, doc_to_dict(case))

    # Fetch photo and heatmap bytes from GridFS for PDF embedding
    photo_res = get_image_from_gridfs(db, file_id=cdict.get("image_file_id"), case_id=case_id, image_type="photo")
    photo_bytes = photo_res[0] if photo_res else None

    heatmap_res = get_image_from_gridfs(db, file_id=cdict.get("heatmap_file_id"), case_id=case_id, image_type="heatmap")
    heatmap_bytes = heatmap_res[0] if heatmap_res else None

    buffer = io.BytesIO()
    build_pdf(cdict, buffer, photo_bytes=photo_bytes, heatmap_bytes=heatmap_bytes,
              eye_photos=_report_photos(db, case), verify_url=report_scan_url(db, case))
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"netra_report_{case_id[:8]}.pdf",
        mimetype="application/pdf",
    )


# ── Doctor routes ─────────────────────────────────────────────────────────────

@app.route("/api/doc/cases", methods=["GET"])
@role_required("doctor", limit=60)
def doc_cases():
    db = get_db()
    doc_id = g.user["id"]
    cursor = db.cases.find(
        {"assigned_doctor_id": doc_id}
    ).sort([("urgent", -1), ("submitted_at", 1)])

    cases = []
    for c in cursor:
        cases.append(redact_patient_contact(enrich_case(db, doc_to_dict(c), allow_unavailable_identity=True)))

    pending_count = db.cases.count_documents({
        "assigned_doctor_id": doc_id,
        "status": "Pending",
    })

    return jsonify({
        "cases": cases,
        "pending_count": pending_count,
    })


@app.put("/api/doc/cases/<case_id>/appointment")
@role_required("doctor", limit=30)
def doc_save_appointment(case_id):
    from appointments import validate_appointment
    db = get_db()
    assigned_case = {"id": case_id, "assigned_doctor_id": g.user["id"]}
    if not db.cases.find_one(assigned_case, {"_id": 1}):
        return jsonify(error="Not found"), 404
    try:
        appointment = validate_appointment(request.get_json(silent=True))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    result = db.cases.update_one(assigned_case, {"$set": {"next_appointment": appointment}})
    if not result.matched_count:
        return jsonify(error="Case assignment changed. Refresh the queue."), 409
    log_event(db, case_id, g.user["id"], "appointment_scheduled", f"Appointment date: {appointment['date']}")
    return jsonify(appointment)


@app.route("/api/doc/cases/<case_id>", methods=["GET"])
@role_required("doctor")
def doc_case_detail(case_id):
    db = get_db()
    expire_overdue_transfers(db)
    case = db.cases.find_one({"id": case_id})
    if not case or case.get("assigned_doctor_id") != g.user["id"]:
        return jsonify({"error": "Not found"}), 404

    cdict = redact_patient_contact(enrich_case(db, doc_to_dict(case)))
    events_cursor = db.case_events.find({"case_id": case_id}).sort("created_at", 1)
    cdict["events"] = [doc_to_dict(e) for e in events_cursor]
    cdict["grade_label"] = GRADE_LABELS.get(cdict.get("ai_grade"), "—")
    cdict["doctor_grade_label"] = GRADE_LABELS.get(cdict.get("doctor_grade"), None)
    latest_plan = db.care_plans.find_one({"case_id": case_id}, sort=[("version", -1)])
    cdict["care_plan"] = doctor_plan_record(db, latest_plan) if latest_plan else None
    open_req = _open_transfer_for_case(db, case_id)
    cdict["open_transfer_request"] = transfer_summary(db, open_req) if open_req else None
    return jsonify(cdict)


def doctor_plan_record(db, plan):
    from appointments import patient_appointment
    record = doc_to_dict(plan)
    author = db.users.find_one({"id": plan.get("author_id")}, {"name": 1})
    record["author_name"] = (author or {}).get("name") or "Doctor name unavailable"
    case = db.cases.find_one({"id": plan["case_id"]})
    appointment = patient_appointment(case, plan)
    if case and case.get("care_plan_version") == plan.get("version") and appointment:
        from config_resolver import resolve_patient_config
        config = resolve_patient_config(case.get("patient_id"), case=case, db=db)["config"]
        if config["features"]["reminders"]:
            due = datetime.date.fromisoformat(appointment["date"])
            record["reminder_dates"] = sorted((due - datetime.timedelta(days=lead)).isoformat()
                for lead in config["follow_up"]["reminder_lead_days"])
    return record


@app.route("/api/doc/cases/<case_id>/care-plan-history", methods=["GET"])
@role_required("doctor")
def doc_care_plan_history(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id, "assigned_doctor_id": g.user["id"]})
    if not case:
        return jsonify({"error": "Not found"}), 404
    plans = [doctor_plan_record(db, plan) for plan in
             db.care_plans.find({"case_id": case_id}).sort("version", -1)]
    response = jsonify({"plans": plans})
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/doc/cases/<case_id>/care-plan-options", methods=["GET"])
@role_required("doctor")
def doc_care_plan_options(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id, "assigned_doctor_id": g.user["id"]})
    if not case:
        return jsonify({"error": "Not found"}), 404
    context = care_suggestion_context(db, case)
    return jsonify({"options": options_for(case, context), "collection_version": COLLECTION_VERSION,
                    "review_due": REVIEW_DUE, "draft_only": True})


def care_suggestion_context(db, case):
    context = {}
    latest = db.care_plans.find_one({"case_id": case["id"]}, sort=[("version", -1)])
    if latest:
        context["previous_approved_plan_version"] = latest["version"]
    if case.get("patient_id"):
        rows = db.patient_entries.find({"patient_id": case["patient_id"],
            "kind": {"$in": ["glucose", "hba1c"]}}).sort("recorded_at", -1).limit(5)
        context["recent_measurements"] = [{"kind": row["kind"], "value": row.get("value"),
            "unit": row.get("unit"), "recorded_at": row.get("recorded_at")} for row in rows]
    return context


def recent_care_entries(db, case):
    if not case.get("patient_id"):
        return []
    return list(db.patient_entries.find({"patient_id": case["patient_id"],
        "kind": {"$in": ["glucose", "hba1c", "steps"]}}).sort("recorded_at", -1).limit(10))


@app.route("/api/doc/cases/<case_id>/exercise-options", methods=["POST"])
@role_required("doctor")
def doc_exercise_options(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id, "assigned_doctor_id": g.user["id"]})
    if not case:
        return jsonify({"error": "Not found"}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) - {"doctor_grade", "exercise_context"}:
        return jsonify({"error": "Doctor grade and exercise assessment object required"}), 400
    if "doctor_grade" in data and (type(data["doctor_grade"]) is not int or not 0 <= data["doctor_grade"] <= 4):
        return jsonify({"error": "Invalid doctor grade"}), 400
    try:
        assessment = validate_exercise_context(data.get("exercise_context", case.get("exercise_context", {})))
        result = exercise_options({**case, **data}, assessment)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/doc/cases/<case_id>/generate-ai-draft", methods=["POST"])
@role_required("doctor", limit=20)
def doc_generate_ai_draft(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id, "assigned_doctor_id": g.user["id"]})
    if not case:
        return jsonify({"error": "Not found"}), 404
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    if not isinstance(data, dict) or set(data) - {"doctor_grade", "doctor_note", "exercise_context", "care_context"}:
        return jsonify({"error": "Only doctor grade, note, exercise assessment and patient care context may be supplied"}), 400
    if "doctor_grade" in data and (type(data["doctor_grade"]) is not int or not 0 <= data["doctor_grade"] <= 4):
        return jsonify({"error": "doctor_grade must be an integer from 0 to 4"}), 400
    if "doctor_note" in data and (not isinstance(data["doctor_note"], str) or len(data["doctor_note"]) > 4000):
        return jsonify({"error": "doctor_note must be at most 4000 characters"}), 400
    if "doctor_note" in data:
        data["doctor_note"] = data["doctor_note"].strip()
    if "exercise_context" in data:
        try:
            data["exercise_context"] = validate_exercise_context(data["exercise_context"])
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
    if "care_context" in data:
        try:
            data["care_context"] = validate_care_context(data["care_context"])
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
    draft_case = {**case, **data}
    entries = recent_care_entries(db, case)
    try:
        result = generate_care_plan_options(draft_case, entries,
            guidelines_only=request.args.get("source") == "guidelines", single=request.args.get("plan") == "single")
    except PatientDraftUnavailable as exc:
        return jsonify({"error": str(exc), "code": "personalized_ai_unavailable", "retryable": True}), 503
    except ValueError:
        return jsonify({"error": "Required guideline evidence is unavailable. Enter the plan manually or retry after indexing."}), 503
    draft_id = str(uuid.uuid4())
    created_at = datetime.datetime.now(datetime.timezone.utc)
    # This collection is never queried by patient/config endpoints.
    db.care_plan_drafts.insert_one({"id": draft_id, "case_id": case_id,
        "doctor_id": g.user["id"], "created_at": created_at,
        "expires_at": created_at + datetime.timedelta(hours=24),
        "case_updated_at": case.get("updated_at"), "draft": result})
    response = jsonify({**result, "draft_id": draft_id})
    response.headers["Cache-Control"] = "no-store"
    return response


def rag_selection_record(db, case, data, care_plan):
    draft_id = data.get("suggestion_draft_id")
    if not isinstance(draft_id, str) or len(draft_id) > 100:
        raise ValueError("Invalid care-plan draft")
    saved = db.care_plan_drafts.find_one({"id": draft_id, "case_id": case["id"],
        "doctor_id": g.user["id"],
        "expires_at": {"$gt": datetime.datetime.now(datetime.timezone.utc)}})
    if not saved or saved.get("approved_at"):
        raise ValueError("Draft expired or unavailable. Generate a new draft.")
    draft = saved["draft"]
    if draft["collection_version"] != corpus_version():
        raise ValueError("Guideline evidence changed. Generate a new draft before approval.")
    review_case = {**case, "doctor_grade": data.get("doctor_grade"), "doctor_note": str(data.get("doctor_note", "")).strip(),
        **({"exercise_context": validate_exercise_context(data["exercise_context"])} if "exercise_context" in data else {}),
        **({"care_context": validate_care_context(data["care_context"])} if "care_context" in data else {})}
    if (saved.get("case_updated_at") != case.get("updated_at") or
        draft["input_fingerprint"] != input_fingerprint(review_case, recent_care_entries(db, case))):
        raise ValueError("Clinical context changed. Generate a new draft before approval.")
    option = next((o for o in draft["options"] if o["id"] == data.get("suggestion_option_id")), None)
    if option is None:
        raise ValueError("Select an option from this care-plan draft")
    original = option["plan"]
    edits = {key: {"suggested": original.get(key), "approved": care_plan.get(key)}
        for key in original.keys() | care_plan.keys() if original.get(key) != care_plan.get(key)}
    return {"draft_id": draft_id, "option_id": option["id"], "collection_version": draft["collection_version"],
        "sources": option["sources"], "field_citations": option["field_citations"],
        "personalization": option.get("personalization", {}),
        "missing_information": option["missing_information"], "safety_audit": draft["safety_audit"],
        "generation_mode": draft["generation_mode"], "provider_model": draft.get("provider_model"),
        "retrieval_engine": draft["retrieval_engine"], "edits": edits}


@app.route("/api/doc/cases/<case_id>/review", methods=["POST"])
@role_required("doctor", limit=30)
def doc_review(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case or case.get("assigned_doctor_id") != g.user["id"]:
        return jsonify({"error": "Not found"}), 404
    case = with_identity(db, case)

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400

    action = data.get("action")   # "review" | "refer"
    doctor_grade = data.get("doctor_grade")
    eye_grades = data.get("eye_grades")
    if case.get("eyes"):
        if (not isinstance(eye_grades, dict) or set(eye_grades) != set(case["eyes"])
                or any(type(x) is not int or not 0 <= x <= 4 for x in eye_grades.values())
                or doctor_grade != max(eye_grades.values())):
            return jsonify(error="Grade each submitted eye. The overall grade must be the higher grade."), 400
    if any(not isinstance(data.get(field, ""), str) for field in ("doctor_note", "referral_note")):
        return jsonify(error="Notes must be text"), 400
    doctor_note = data.get("doctor_note", "").strip()
    referral_note = data.get("referral_note", "").strip()
    exercise_overrides = []
    try:
        care_context = validate_care_context(data.get("care_context", case.get("care_context", {})))
        exercise_context = validate_exercise_context(data.get("exercise_context", case.get("exercise_context"))) if "exercise_context" in data or "exercise_context" in case else None
        existing_plan = db.care_plans.find_one({"case_id": case_id}, sort=[("version", -1)])
        care_plan = validate_plan(data.get("care_plan", existing_plan["plan"] if existing_plan else {}))
        if (data.get("suggestion_option_id") or data.get("suggestion_draft_id")) and data.get("approve_care_plan") is not True:
            raise ValueError("Doctor approval is required for a suggested care plan")
        review_case = {**case, "doctor_grade": doctor_grade, "care_context": care_context}
        if exercise_context is not None:
            review_case["exercise_context"] = exercise_context
        from care_rag import clinical_context, effective_grade
        _, missing_info = clinical_context(review_case, recent_care_entries(db, case))
        plan_context = {
            "effective_grade": effective_grade(review_case),
            "doctor_grade": doctor_grade,
            "missing_information": missing_info,
            "exercise_context": exercise_context or case.get("exercise_context") or {},
        }
        policy_suggestions = suggest_exercises(plan_context)
        exercise_approvals = data.get("exercise_approvals")
        if exercise_approvals is not None and not isinstance(exercise_approvals, list):
            raise ValueError("exercise_approvals must be a list")
        exercise_overrides = validate_approved_against_policy(
            care_plan, policy_suggestions, exercise_approvals or [])
        validate_retinal_activity(review_case, care_plan)
        if exercise_context is not None:
            validate_exercise_selection(review_case, care_plan, exercise_context)
        care_plan = validate_plan(care_plan)
        if data.get("suggestion_draft_id"):
            suggestion = rag_selection_record(db, case, data, care_plan)
        else:
            suggestion = selection_record(case, data["suggestion_option_id"], care_plan,
                                          care_suggestion_context(db, case)) if data.get("suggestion_option_id") else None
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if action not in ("review", "refer"):
        return jsonify({"error": "action must be 'review' or 'refer'"}), 400
    if type(doctor_grade) is not int or not 0 <= doctor_grade <= 4:
        return jsonify({"error": "doctor_grade must be an integer from 0 to 4"}), 400
    if len(doctor_note) > 4000 or len(referral_note) > 4000:
        return jsonify({"error": "Notes must be at most 4000 characters"}), 400
    if action == "refer" and not referral_note:
        return jsonify({"error": "Referral note required"}), 400

    new_status = "Reviewed" if action == "review" else "Referred"
    reviewed_at = datetime.datetime.now(datetime.timezone.utc)
    now_iso = reviewed_at.isoformat()
    care_plan = apply_grade_follow_up(db, doctor_grade, care_plan, reviewed_at)
    referral = nearest_referral_facility(case, referral_directory(db)) if action == "refer" else None

    update = db.cases.update_one(
        {"id": case_id, "assigned_doctor_id": g.user["id"]},
        {"$set": {
            "doctor_grade": doctor_grade,
            **({"eye_grades": eye_grades} if case.get("eyes") else {}),
            "doctor_note": doctor_note,
            "referral_note": referral_note,
            "referral": referral,
            "status": new_status,
            "reviewed_at": now_iso,
            "updated_at": now_iso,
            **({"exercise_context": exercise_context} if exercise_context is not None else {}),
            "care_context": care_context,
        }}
    )
    if not update.matched_count:
        return jsonify(error="Case assignment changed. Refresh the queue."), 409
    log_event(
        db,
        case_id,
        g.user["id"],
        action,
        f"Status={new_status}, Grade={doctor_grade}",
    )
    model_grades = {side: eye.get("ai_grade") for side, eye in (case.get("eyes") or {}).items()}
    before, after = (model_grades, eye_grades) if model_grades else (case.get("ai_grade"), doctor_grade)
    if before != after:
        log_event(db, case_id, g.user["id"], "grade_override",
                  json.dumps({"model": before, "doctor": after}, sort_keys=True))
    for override in exercise_overrides:
        log_event(
            db,
            case_id,
            g.user["id"],
            "exercise_policy_override",
            (
                f"exercise={override['exercise_id']}; policy_status={override['policy_status']}; "
                f"policy_version={override['policy_version']}; reason={override['reason'][:200]}"
            ),
        )

    delivery_status = finalize_case(db, case, g.user["id"], care_plan, suggestion=suggestion,
                                    exercise_assessment=exercise_context,
                                    review_snapshot={"doctor_grade": doctor_grade, "eye_grades": eye_grades if case.get("eyes") else None, "doctor_note": doctor_note,
                                        "care_context": care_context,
                                        "referral_note": referral_note, "decision": new_status, "reviewed_at": now_iso})
    if data.get("suggestion_draft_id"):
        db.care_plan_drafts.update_one({"id": data["suggestion_draft_id"]}, {"$set": {"approved_at": now_iso}})
    db.cases.update_one({"id": case_id}, {"$set": {"invitation_status": delivery_status}})

    updated_case = db.cases.find_one({"id": case_id})
    try:
        report_url = report_scan_url(db, updated_case)
        doctor_place = (
            (db.users.find_one({"id": g.user["id"]}, {"place_name": 1}) or {}).get("place_name")
            or updated_case.get("doctor_place")
            or ""
        )
        notify_review_completed(
            db, updated_case, report_url,
            referred=(action == "refer"),
            referral_hospital=referral["facility"] if referral else doctor_place,
        )
    except Exception:
        logger.exception("Patient email notify failed after review for case %s", case_id)

    result = redact_patient_contact(enrich_case(db, doc_to_dict(updated_case)))
    latest_plan = db.care_plans.find_one({"case_id": case_id}, sort=[("version", -1)])
    result["care_plan"] = doctor_plan_record(db, latest_plan) if latest_plan else None
    return jsonify(result)


@app.get("/api/<workspace>/cases/<case_id>/referral-slip")
@role_required("health_worker", "doctor", limit=30)
def referral_slip(workspace, case_id):
    role = g.user["role"]
    if workspace != ("hw" if role == "health_worker" else "doc"):
        return jsonify(error="Forbidden"), 403
    db = get_db()
    ownership = "health_worker_id" if role == "health_worker" else "assigned_doctor_id"
    case = db.cases.find_one({"id": case_id, ownership: g.user["id"], "status": "Referred"})
    if not case:
        return jsonify(error="Referral not found"), 404
    buffer = io.BytesIO()
    build_referral_slip(enrich_case(db, doc_to_dict(case)), buffer)
    return send_file(buffer, as_attachment=True, download_name=f"netra_referral_{case_id[:8]}.pdf",
                     mimetype="application/pdf")


@app.route("/api/doc/cases/<case_id>/image", methods=["GET"])
@role_required("doctor")
def doc_image(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case or case.get("assigned_doctor_id") != g.user["id"]:
        return jsonify({"error": "Not found"}), 404

    img_type = request.args.get("type", "photo")
    file_fields = {"photo": "image_file_id", "heatmap": "heatmap_file_id", "original_photo": "original_image_file_id"}
    if img_type not in file_fields:
        return jsonify({"error": "Image type must be photo, original_photo, or heatmap"}), 400
    file_id, img_type = _eye_file(case, file_fields[img_type], img_type)
    if not img_type:
        return jsonify(error="Eye not found"), 404

    res = get_image_from_gridfs(db, file_id=file_id, case_id=case_id, image_type=img_type)
    if not res:
        return jsonify({"error": "Image not found"}), 404

    data_bytes, filename, content_type = res
    return send_file(io.BytesIO(data_bytes), mimetype=content_type, download_name=filename)


@app.route("/api/doc/cases/<case_id>/pdf", methods=["GET"])
@role_required("doctor")
def doc_pdf(case_id):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case or case.get("assigned_doctor_id") != g.user["id"]:
        return jsonify({"error": "Not found"}), 404

    cdict = enrich_case(db, doc_to_dict(case))

    # Fetch photo and heatmap bytes from GridFS
    photo_res = get_image_from_gridfs(db, file_id=cdict.get("image_file_id"), case_id=case_id, image_type="photo")
    photo_bytes = photo_res[0] if photo_res else None

    heatmap_res = get_image_from_gridfs(db, file_id=cdict.get("heatmap_file_id"), case_id=case_id, image_type="heatmap")
    heatmap_bytes = heatmap_res[0] if heatmap_res else None

    buffer = io.BytesIO()
    build_pdf(cdict, buffer, photo_bytes=photo_bytes, heatmap_bytes=heatmap_bytes,
              eye_photos=_report_photos(db, case), verify_url=report_scan_url(db, case))
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"netra_report_{case_id[:8]}.pdf",
        mimetype="application/pdf",
    )


# ── Simulation (Controlled Competition Mode) ──────────────────────────────────

@app.route("/api/simulate", methods=["POST"])
@role_required("health_worker")
def simulate():
    """
    Generate 100 fake cases through the real routing logic.
    Disabled in production unless ALLOW_DEMO_MUTATIONS or COMPETITION_MODE is true.
    """
    if not ALLOW_DEMO_MUTATIONS and IS_PRODUCTION:
        return jsonify({
            "error": "Simulation mutations are disabled in production by default. "
                     "Configure ALLOW_DEMO_MUTATIONS=true to enable competition mode."
        }), 403

    db = get_db()
    doctors = list(db.users.find({"role": "doctor"}, {"id": 1, "name": 1, "place_name": 1, "_id": 0}))
    if not doctors:
        return jsonify({"error": "No doctors available for simulation"}), 503

    hw = g.user
    LAT_MIN, LAT_MAX = 15.8, 19.9
    LON_MIN, LON_MAX = 77.2, 81.3

    queue_counts = {str(doc["id"]): 0 for doc in doctors}
    overflow_count = 0
    results = []
    cases_to_insert = []
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

    for i in range(100):
        lat = random.uniform(LAT_MIN, LAT_MAX)
        lon = random.uniform(LON_MIN, LON_MAX)
        grade = random.randint(0, 4)
        confidence = round(random.uniform(0.35, 0.99), 2)
        urgent = is_urgent(grade, confidence)
        case_id = str(uuid.uuid4())

        try:
            doctor_id, routing_note = assign_doctor(lat, lon, db=db, simulated_by=hw["id"])
        except RuntimeError:
            return jsonify({"error": "No doctors available for simulation"}), 503

        doctor_name = next((d["name"] for d in doctors if d["id"] == doctor_id), "—")
        cases_to_insert.append({
            "id": case_id,
            "health_worker_id": hw["id"],
            "assigned_doctor_id": doctor_id,
            "routing_note": routing_note,
            "patient_name": f"Simulated Patient {i + 1}",
            "patient_mobile": "0000000000",
            "patient_place": f"Sim Location ({lat:.2f},{lon:.2f})",
            "patient_age": random.randint(30, 75),
            "diabetes_duration": None,
            "image_file_id": None,
            "heatmap_file_id": None,
            "image_path": "simulated",
            "heatmap_path": "simulated",
            "qc_passed": 0,
            "ai_grade": grade,
            "ai_confidence": confidence,
            "urgent": 1 if urgent else 0,
            "simulated": 1,
            "status": "Pending",
            "submitted_at": now_iso,
            "updated_at": now_iso,
        })
        queue_counts[str(doctor_id)] = queue_counts.get(str(doctor_id), 0) + 1
        if "full" in routing_note.lower() or "capacity" in routing_note.lower():
            overflow_count += 1
        results.append({
            "case_id": case_id,
            "grade": grade,
            "confidence": confidence,
            "urgent": urgent,
            "doctor_id": doctor_id,
            "doctor_name": doctor_name,
            "routing_note": routing_note,
        })

    if cases_to_insert:
        db.cases.insert_many(cases_to_insert)

    distribution = [
        {
            "doctor_id": doc["id"],
            "doctor_name": doc["name"],
            "place_name": doc["place_name"],
            "assigned": queue_counts.get(str(doc["id"]), 0),
        }
        for doc in doctors
    ]

    return jsonify({
        "total": 100,
        "distribution": distribution,
        "overflow_count": overflow_count,
        "overflow_threshold": OVERFLOW_THRESHOLD,
        "results": results,
    })


@app.route("/api/simulate/clear", methods=["DELETE"])
@role_required("health_worker")
def simulate_clear():
    if not ALLOW_DEMO_MUTATIONS and IS_PRODUCTION:
        return jsonify({
            "error": "Simulation mutations are disabled in production by default."
        }), 403

    db = get_db()
    # Find all simulated cases for this health worker
    sim_cases = list(db.cases.find(
        {"simulated": 1, "health_worker_id": g.user["id"]},
        {"id": 1}
    ))
    case_ids = [c["id"] for c in sim_cases]
    if case_ids:
        db.case_events.delete_many({"case_id": {"$in": case_ids}})
        db.cases.delete_many({"id": {"$in": case_ids}})

    return jsonify({"ok": True, "message": "Your simulated cases cleared."})


# ── Grade labels (public / authenticated) ─────────────────────────────────────

@app.route("/api/grades", methods=["GET"])
@role_required("health_worker", "doctor")
def grade_labels():
    return jsonify(GRADE_LABELS)


# ── Startup & WSGI ─────────────────────────────────────────────────────────────

def init_app():
    """Initialize database indexes on application startup."""
    start_background_index()
    try:
        init_db()
        logger.info("Application startup and database index verification successful.")
        try:
            from seed_templates import seed as seed_care_defaults
            created, corrected = seed_care_defaults(get_db())
            if created or corrected:
                logger.info(
                    "Care defaults seed: %s new drafts, %s automatic approvals withdrawn (catalog upserted).",
                    created, corrected,
                )
        except Exception as seed_exc:
            logger.warning("Care template/catalog seed skipped: %s", type(seed_exc).__name__)
    except Exception as e:
        logger.warning("Database not initialized on import: %s (will retry on readiness)", type(e).__name__)


# Attempt initial index check upon WSGI import
if __name__ != "__main__" and os.getenv("MONGODB_URI"):
    try:
        init_app()
    except Exception:
        pass

if __name__ == "__main__":
    if IS_PRODUCTION:
        check_key()
    else:
        init_local_key()
    reload_api = not IS_PRODUCTION and os.getenv("NETRA_DEV_RELOAD") == "1"
    if not reload_api or os.getenv("WERKZEUG_RUN_MAIN") == "true":
        init_app()
    app.run(host=HOST, port=PORT, debug=False, use_reloader=reload_api)
