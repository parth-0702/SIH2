"""
app.py — Netra-Screen backend (Flask).

Run:
    python app.py

Serves on http://127.0.0.1:5001
Proxied by Vite dev server at /api → http://127.0.0.1:5001
"""
import os
import sys
import uuid
import random
import math
import datetime
import re
from PIL import Image, UnidentifiedImageError
from pathlib import Path

from flask import Flask, request, jsonify, send_file, g
from flask_cors import CORS
import bcrypt

sys.path.insert(0, str(Path(__file__).parent))

from config import (
    UPLOAD_DIR, MAX_UPLOAD_BYTES, ALLOWED_MIME,
    URGENT_GRADE_THRESHOLD, URGENT_CONFIDENCE_THRESHOLD,
    GRADE_LABELS, OVERFLOW_THRESHOLD, MAX_IMAGE_PIXELS
)
from db import init_db, db
from auth import make_token, login_required, role_required
from routing import assign_doctor, haversine_km
from image_qc import check_quality
from model_service import predict as model_predict
from pdf_report import build_pdf
from seed import seed as run_seed

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES + 1024 * 1024
CORS(app, supports_credentials=True, origins=["http://127.0.0.1:5173", "http://localhost:5173"])

PDF_DIR = UPLOAD_DIR / "pdfs"
PDF_DIR.mkdir(parents=True, exist_ok=True)


@app.errorhandler(413)
def upload_too_large(error):
    return jsonify({"error": "Upload too large (photo limit 15 MB)"}), 413


# ── Helpers ──────────────────────────────────────────────────────────────────

def row_to_dict(row):
    if row is None:
        return None
    return dict(row)


def is_urgent(grade: int, confidence: float) -> bool:
    return grade >= URGENT_GRADE_THRESHOLD or confidence < URGENT_CONFIDENCE_THRESHOLD


def log_event(conn, case_id: str, actor_id: int | None, event_type: str, detail: str = ""):
    conn.execute(
        "INSERT INTO case_events (case_id, actor_id, event_type, detail) VALUES (?,?,?,?)",
        (case_id, actor_id, event_type, detail)
    )


def enrich_case(conn, case: dict) -> dict:
    """Attach doctor name and health worker name to a case dict."""
    doc = conn.execute("SELECT name, place_name FROM users WHERE id=?",
                       (case["assigned_doctor_id"],)).fetchone()
    hw = conn.execute("SELECT name, place_name FROM users WHERE id=?",
                      (case["health_worker_id"],)).fetchone()
    case["doctor_name"] = doc["name"] if doc else "—"
    case["doctor_place"] = doc["place_name"] if doc else "—"
    case["health_worker_name"] = hw["name"] if hw else "—"
    return case


# ── Auth routes ───────────────────────────────────────────────────────────────

@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    role = data.get("role")
    if role not in ("health_worker", "doctor"):
        return jsonify({"error": "Select health_worker or doctor role"}), 400
    if len(password.encode()) > 72:
        return jsonify({"error": "Invalid credentials"}), 401
    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400
    with db() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE username=?", (username,)
        ).fetchone()
    if not user or user["role"] != role:
        return jsonify({"error": "Invalid credentials"}), 401
    if not bcrypt.checkpw(password.encode(), user["password"].encode()):
        return jsonify({"error": "Invalid credentials"}), 401
    token = make_token(user["id"], user["role"])
    resp = jsonify({
        "token": token,
        "role": user["role"],
        "name": user["name"],
        "id": user["id"],
    })
    resp.set_cookie(
        "netra_token", token,
        httponly=True, samesite="Lax",
        max_age=43200  # 12 h
    )
    return resp


@app.route("/api/logout", methods=["POST"])
def logout():
    resp = jsonify({"ok": True})
    resp.delete_cookie("netra_token")
    return resp


@app.route("/api/me", methods=["GET"])
@login_required
def me():
    return jsonify(g.user)


@app.route("/api/doc/profile", methods=["GET", "PUT"])
@role_required("doctor")
def doctor_profile():
    if request.method == "GET":
        return jsonify(g.user)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Profile must be a JSON object"}), 400
    fields = {"name": 100, "place_name": 160, "city": 100,
              "region": 100, "specialty": 120, "contact_phone": 30}
    values = {}
    for field, limit in fields.items():
        value = data.get(field, "")
        if not isinstance(value, str) or len(value.strip()) > limit:
            return jsonify({"error": f"Invalid {field.replace('_', ' ')} (maximum {limit} characters)"}), 400
        values[field] = value.strip()
    if any(not values[field] for field in ("name", "place_name", "city", "region")):
        return jsonify({"error": "Name, hospital, city and state / region are required"}), 400
    if values["contact_phone"] and not re.fullmatch(r"\+?[0-9 ()-]{7,30}", values["contact_phone"]):
        return jsonify({"error": "Enter a valid contact phone number"}), 400
    for field, bound in (("latitude", 90), ("longitude", 180)):
        value = data.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not -bound <= value <= bound:
            return jsonify({"error": f"{field.capitalize()} must be a number between {-bound} and {bound}"}), 400
        values[field] = value
    with db() as conn:
        conn.execute("""UPDATE users SET name=?, place_name=?, city=?, region=?, specialty=?,
                     contact_phone=?, latitude=?, longitude=? WHERE id=? AND role='doctor'""",
                     tuple(values[k] for k in (*fields, "latitude", "longitude")) + (g.user["id"],))
    return jsonify({**g.user, **values})


# ── Health Worker routes ──────────────────────────────────────────────────────

@app.route("/api/hw/cases", methods=["GET"])
@role_required("health_worker")
def hw_cases():
    with db() as conn:
        rows = conn.execute(
            """SELECT c.*, u.name as doctor_name, u.place_name as doctor_place,
                      hw.name as health_worker_name
               FROM cases c
               JOIN users u ON u.id = c.assigned_doctor_id
               JOIN users hw ON hw.id = c.health_worker_id
               WHERE c.health_worker_id = ?
               ORDER BY c.submitted_at DESC""",
            (g.user["id"],)
        ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/hw/cases/<case_id>", methods=["GET"])
@role_required("health_worker")
def hw_case_detail(case_id):
    with db() as conn:
        case = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if not case or case["health_worker_id"] != g.user["id"]:
            return jsonify({"error": "Not found"}), 404
        case = enrich_case(conn, dict(case))
    return jsonify(case)


@app.route("/api/hw/submit", methods=["POST"])
@role_required("health_worker")
def hw_submit():
    # Validate file
    if "photo" not in request.files:
        return jsonify({"error": "Eye photo required"}), 400
    photo = request.files["photo"]
    if photo.content_type not in ALLOWED_MIME:
        return jsonify({"error": "Only JPEG/PNG accepted"}), 415
    photo.seek(0, 2)
    size = photo.tell(); photo.seek(0)
    if size > MAX_UPLOAD_BYTES:
        return jsonify({"error": "File too large (max 15 MB)"}), 413

    # Validate form fields
    form = request.form
    patient_name = form.get("patient_name", "").strip()
    patient_mobile = form.get("patient_mobile", "").strip()
    patient_place = form.get("patient_place", "").strip()
    patient_age_str = form.get("patient_age", "")
    consent = form.get("consent", "false")

    if not all([patient_name, patient_mobile, patient_place, patient_age_str]):
        return jsonify({"error": "All required fields must be filled"}), 400
    if consent != "true":
        return jsonify({"error": "Patient consent is required"}), 400

    # Validate mobile (10-digit Indian format)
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

    # Check actual image format and dimensions, not just the client MIME header.
    try:
        with Image.open(photo.stream) as image:
            if image.format not in ("JPEG", "PNG"):
                raise ValueError("Only JPEG/PNG accepted")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions too large")
            ext = "jpg" if image.format == "JPEG" else "png"
            image.verify()
        photo.seek(0)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return jsonify({"error": "Invalid JPEG/PNG or excessive image dimensions. Please retake."}), 415

    # Save photo
    case_id = str(uuid.uuid4())
    img_filename = f"{case_id}.{ext}"
    img_path = UPLOAD_DIR / img_filename
    photo.save(str(img_path))

    # Image quality check
    qc = check_quality(str(img_path))
    if not qc["passed"]:
        img_path.unlink(missing_ok=True)
        return jsonify({"error": "image_quality", "message": qc["message"], "qc": qc}), 422

    # AI prediction
    pred = model_predict(str(img_path))
    grade = pred["grade"]
    confidence = pred["confidence"]
    heatmap_path = pred.get("heatmap_path", "")
    urgent = is_urgent(grade, confidence)

    # Get health worker location for routing
    hw = g.user
    hw_lat = hw.get("latitude", 17.385)
    hw_lon = hw.get("longitude", 78.4867)

    # Serialize routing and insertion so concurrent submissions see queue updates.
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            doctor_id, routing_note = assign_doctor(hw_lat, hw_lon, conn=conn)
        except RuntimeError:
            img_path.unlink(missing_ok=True)
            Path(heatmap_path).unlink(missing_ok=True)
            return jsonify({"error": "No doctors available. Contact the administrator."}), 503
        conn.execute(
            """INSERT INTO cases
               (id, health_worker_id, assigned_doctor_id, routing_note,
                patient_name, patient_mobile, patient_place, patient_age, diabetes_duration,
                image_path, heatmap_path,
                qc_blur, qc_brightness, qc_circle, qc_passed, qc_message,
                ai_grade, ai_confidence, urgent, status)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                case_id, hw["id"], doctor_id, routing_note,
                patient_name, patient_mobile, patient_place, patient_age, diabetes_duration,
                str(img_path), heatmap_path,
                qc["blur"], qc["brightness"], qc["circle"], 1, qc["message"],
                grade, confidence, 1 if urgent else 0, "Pending"
            )
        )
        log_event(conn, case_id, hw["id"], "submitted", f"Grade {grade}, conf {confidence:.2f}")
        conn.execute("UPDATE cases SET consent_at=datetime('now') WHERE id=?", (case_id,))
        log_event(conn, case_id, hw["id"], "consent_recorded", "Health worker confirmed patient consent")
        if urgent:
            log_event(conn, case_id, None, "flagged_urgent", f"Grade={grade}, Conf={confidence:.2f}")

        # Fetch enriched case
        case = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        case = enrich_case(conn, dict(case))

    notification = f"Doctor notified in-app: the case is in {case['doctor_name']}'s queue ({case['doctor_place']}). No SMS, WhatsApp, or email was sent."
    if urgent:
        notification = f"⚠ URGENT — {notification}"

    case["notification"] = notification
    case["grade_label"] = GRADE_LABELS.get(grade, "Unknown")
    return jsonify(case), 201


@app.route("/api/hw/cases/<case_id>/pdf", methods=["GET"])
@role_required("health_worker")
def hw_pdf(case_id):
    with db() as conn:
        case = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if not case or case["health_worker_id"] != g.user["id"]:
            return jsonify({"error": "Not found"}), 404
        case = enrich_case(conn, dict(case))

    pdf_path = str(PDF_DIR / f"report_{case_id}.pdf")
    build_pdf(case, pdf_path)
    return send_file(pdf_path, as_attachment=True,
                     download_name=f"netra_report_{case_id[:8]}.pdf",
                     mimetype="application/pdf")


# ── Doctor routes ─────────────────────────────────────────────────────────────

@app.route("/api/doc/cases", methods=["GET"])
@role_required("doctor")
def doc_cases():
    with db() as conn:
        rows = conn.execute(
            """SELECT c.*, u.name as health_worker_name, u.place_name as health_worker_place
               FROM cases c
               JOIN users u ON u.id = c.health_worker_id
               WHERE c.assigned_doctor_id = ?
               ORDER BY c.urgent DESC, c.submitted_at ASC""",
            (g.user["id"],)
        ).fetchall()
        pending_count = conn.execute(
            "SELECT COUNT(*) FROM cases WHERE assigned_doctor_id=? AND status='Pending'",
            (g.user["id"],)
        ).fetchone()[0]
    return jsonify({
        "cases": [dict(r) for r in rows],
        "pending_count": pending_count
    })


@app.route("/api/doc/cases/<case_id>", methods=["GET"])
@role_required("doctor")
def doc_case_detail(case_id):
    with db() as conn:
        case = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if not case or case["assigned_doctor_id"] != g.user["id"]:
            return jsonify({"error": "Not found"}), 404
        case = enrich_case(conn, dict(case))
        events = conn.execute(
            "SELECT * FROM case_events WHERE case_id=? ORDER BY created_at",
            (case_id,)
        ).fetchall()
    case["events"] = [dict(e) for e in events]
    case["grade_label"] = GRADE_LABELS.get(case.get("ai_grade"), "—")
    case["doctor_grade_label"] = GRADE_LABELS.get(case.get("doctor_grade"), None)
    return jsonify(case)


@app.route("/api/doc/cases/<case_id>/review", methods=["POST"])
@role_required("doctor")
def doc_review(case_id):
    with db() as conn:
        case = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if not case or case["assigned_doctor_id"] != g.user["id"]:
            return jsonify({"error": "Not found"}), 404

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400
    action = data.get("action")   # "review" | "refer"
    doctor_grade = data.get("doctor_grade")
    doctor_note = str(data.get("doctor_note", "")).strip()
    referral_note = str(data.get("referral_note", "")).strip()

    if action not in ("review", "refer"):
        return jsonify({"error": "action must be 'review' or 'refer'"}), 400
    if type(doctor_grade) is not int or not 0 <= doctor_grade <= 4:
        return jsonify({"error": "doctor_grade must be an integer from 0 to 4"}), 400
    if len(doctor_note) > 4000 or len(referral_note) > 4000:
        return jsonify({"error": "Notes must be at most 4000 characters"}), 400
    if action == "refer" and not referral_note:
        return jsonify({"error": "Referral note required"}), 400

    new_status = "Reviewed" if action == "review" else "Referred"

    with db() as conn:
        conn.execute(
            """UPDATE cases
               SET doctor_grade=?, doctor_note=?, referral_note=?, status=?,
                   updated_at=datetime('now')
               WHERE id=?""",
            (doctor_grade, doctor_note, referral_note, new_status, case_id)
        )
        log_event(conn, case_id, g.user["id"], action,
                  f"Status={new_status}, Grade={doctor_grade}, Note={doctor_note[:50]}")
        case = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        case = enrich_case(conn, dict(case))

    return jsonify(case)


@app.route("/api/doc/cases/<case_id>/image", methods=["GET"])
@role_required("doctor")
def doc_image(case_id):
    with db() as conn:
        case = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if not case or case["assigned_doctor_id"] != g.user["id"]:
            return jsonify({"error": "Not found"}), 404
    img_type = request.args.get("type", "photo")
    path = case["heatmap_path"] if img_type == "heatmap" else case["image_path"]
    if not path or not Path(path).exists():
        return jsonify({"error": "Image not found"}), 404
    return send_file(path)


@app.route("/api/doc/cases/<case_id>/pdf", methods=["GET"])
@role_required("doctor")
def doc_pdf(case_id):
    with db() as conn:
        case = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if not case or case["assigned_doctor_id"] != g.user["id"]:
            return jsonify({"error": "Not found"}), 404
        case = enrich_case(conn, dict(case))

    pdf_path = str(PDF_DIR / f"report_{case_id}.pdf")
    build_pdf(case, pdf_path)
    return send_file(pdf_path, as_attachment=True,
                     download_name=f"netra_report_{case_id[:8]}.pdf",
                     mimetype="application/pdf")


@app.route("/api/hw/cases/<case_id>/image", methods=["GET"])
@role_required("health_worker")
def hw_image(case_id):
    with db() as conn:
        case = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if not case or case["health_worker_id"] != g.user["id"]:
            return jsonify({"error": "Not found"}), 404
    img_type = request.args.get("type", "photo")
    path = case["heatmap_path"] if img_type == "heatmap" else case["image_path"]
    if not path or not Path(path).exists():
        return jsonify({"error": "Image not found"}), 404
    return send_file(path)


# ── Simulation ────────────────────────────────────────────────────────────────

@app.route("/api/simulate", methods=["POST"])
@role_required("health_worker")
def simulate():
    """
    Generate 100 fake cases through the real routing logic.
    Returns distribution across doctors.
    """
    # Telangana approximate bounding box
    LAT_MIN, LAT_MAX = 15.8, 19.9
    LON_MIN, LON_MAX = 77.2, 81.3

    with db() as conn:
        doctors = conn.execute(
            "SELECT id, name, place_name FROM users WHERE role='doctor'"
        ).fetchall()
        hw = g.user

    queue_counts = {str(doc["id"]): 0 for doc in doctors}
    overflow_count = 0
    results = []

    for i in range(100):
        lat = random.uniform(LAT_MIN, LAT_MAX)
        lon = random.uniform(LON_MIN, LON_MAX)
        grade = random.randint(0, 4)
        confidence = round(random.uniform(0.35, 0.99), 2)
        urgent = is_urgent(grade, confidence)
        case_id = str(uuid.uuid4())

        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                doctor_id, routing_note = assign_doctor(lat, lon, conn=conn, simulated_by=hw["id"])
            except RuntimeError:
                return jsonify({"error": "No doctors available for simulation"}), 503
            doctor_name = next((d["name"] for d in doctors if d["id"] == doctor_id), "—")
            conn.execute(
                """INSERT INTO cases
                   (id, health_worker_id, assigned_doctor_id, routing_note,
                    patient_name, patient_mobile, patient_place, patient_age,
                    image_path, qc_passed, ai_grade, ai_confidence, urgent, simulated, status)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    case_id, hw["id"], doctor_id, routing_note,
                    f"Simulated Patient {i+1}", "0000000000",
                    f"Sim Location ({lat:.2f},{lon:.2f})", random.randint(30, 75),
                    "simulated", 0, grade, confidence, 1 if urgent else 0, 1, "Pending"
                )
            )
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
    with db() as conn:
        conn.execute("DELETE FROM case_events WHERE case_id IN (SELECT id FROM cases WHERE simulated=1 AND health_worker_id=?)", (g.user["id"],))
        conn.execute("DELETE FROM cases WHERE simulated=1 AND health_worker_id=?", (g.user["id"],))
    return jsonify({"ok": True, "message": "Your simulated cases cleared."})


# ── Grade labels (public) ─────────────────────────────────────────────────────
@app.route("/api/grades", methods=["GET"])
@role_required("health_worker", "doctor")
def grade_labels():
    return jsonify(GRADE_LABELS)


# ── Startup ───────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    from seed import seed as run_seed
    init_db()
    # Seed only if no users exist
    with db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count == 0:
        run_seed()
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5001")), debug=False)
