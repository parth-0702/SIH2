"""
walkthrough_api.py — Async Doctor Retina Walkthrough + D-ID Lip-Sync API.

Allows a specialist to record a voice explanation while hovering/marking spots on a
patient's retinal photograph. Patients play the walkthrough asynchronously anytime:
  - Audio + normalized pointer/pin timeline JSON (~100-300 KB) plays immediately.
  - When D_ID_API_KEY is configured and the doctor has uploaded a profile photo with
    explicit animation consent, a background job generates a D-ID lip-synced MP4 and
    stores it permanently in MongoDB GridFS (graceful fallback to real photo + audio
    if unconfigured or unavailable).

Security & privacy:
  - D_ID_API_KEY is read strictly from server environment (.env) and never logged/exposed.
  - Walkthroughs & doctor photos are accessible ONLY for owned/assigned cases or
    finalized (Reviewed/Referred) cases via signed report token or patient JWT.
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import json
import logging
import mimetypes
import os
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from flask import Blueprint, Response, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeSerializer, URLSafeTimedSerializer
from PIL import Image, UnidentifiedImageError

from auth import role_required
from config import SECRET_KEY
from db import doc_to_dict, get_db
from storage import get_image_from_gridfs, save_image_to_gridfs

logger = logging.getLogger("netrascreen.walkthrough")

bp = Blueprint("walkthrough", __name__)

report_signer = URLSafeSerializer(SECRET_KEY, salt="netrascreen-public-report-v1")
media_ticket_signer = URLSafeTimedSerializer(SECRET_KEY, salt="netrascreen-walkthrough-media-v1")
MEDIA_TICKET_MAX_AGE_SECONDS = 900  # 15 minutes


def _make_media_ticket(case_id: str, patient_id: str, kind: str) -> str:
    return media_ticket_signer.dumps({"case_id": case_id, "patient_id": patient_id, "kind": kind})


def _verify_media_ticket(ticket: str, case_id: str, kind: str) -> str | None:
    try:
        data = media_ticket_signer.loads(ticket, max_age=MEDIA_TICKET_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired, TypeError, AttributeError):
        return None
    if data.get("case_id") != case_id or data.get("kind") != kind:
        return None
    return data.get("patient_id")


def _case_doctor_id(case: dict | None):
    if not case:
        return None
    return case.get("assigned_doctor_id") if case.get("assigned_doctor_id") is not None else case.get("doctor_id")

MAX_PHOTO_BYTES = 5 * 1024 * 1024       # 5 MB
MAX_AUDIO_BYTES = 6 * 1024 * 1024       # 6 MB (D-ID limit)
MAX_TIMELINE_EVENTS = 1200
MAX_DURATION_MS = 180_000               # 3 minutes
ALLOWED_PHOTO_TYPES = {"image/jpeg", "image/png", "image/jpg"}
ALLOWED_AUDIO_TYPES = {
    "audio/webm", "video/webm", "audio/mp4", "audio/m4a", "audio/x-m4a",
    "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/ogg",
}
ALLOWED_EVENT_KINDS = {"move", "pin", "circle"}
ALLOWED_EYES = {"right", "left", "primary"}

DID_DEFAULT_BASE = "https://api.d-id.com"
DID_POLL_INTERVAL_SECONDS = 3.0
DID_MAX_POLL_ATTEMPTS = 45              # ~135 seconds max wait


def _utc_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _did_api_key() -> str:
    return os.getenv("D_ID_API_KEY", "").strip()


def _did_base_url() -> str:
    return (os.getenv("D_ID_API_BASE", DID_DEFAULT_BASE).strip() or DID_DEFAULT_BASE).rstrip("/")


def _did_auth_header(api_key: str) -> str:
    """Build D-ID HTTP Basic Authorization header safely."""
    token = base64.b64encode(f"{api_key}:".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def _encode_multipart(field: str, filename: str, content_type: str, data: bytes) -> tuple[bytes, str]:
    boundary = f"----NetraDID{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("utf-8")
    return body, boundary


def _did_json_request(method: str, url: str, api_key: str, payload: dict | None = None, timeout: int = 30) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": _did_auth_header(api_key),
        "Accept": "application/json",
        "User-Agent": "NetraScreen/1.0",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _did_upload(endpoint: str, field: str, filename: str, content_type: str, raw: bytes, api_key: str) -> str:
    body, boundary = _encode_multipart(field, filename, content_type, raw)
    req = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Authorization": _did_auth_header(api_key),
            "Accept": "application/json",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "NetraScreen/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        parsed = json.loads(resp.read().decode("utf-8"))
    uploaded_url = parsed.get("url")
    if not isinstance(uploaded_url, str) or not uploaded_url.startswith("https://"):
        raise ValueError("D-ID upload did not return a valid URL.")
    return uploaded_url


def generate_did_lipsync_video(
    *,
    photo_bytes: bytes,
    photo_mime: str,
    audio_bytes: bytes,
    audio_mime: str,
    api_key: str,
    base_url: str | None = None,
    poll_interval: float = DID_POLL_INTERVAL_SECONDS,
    max_polls: int = DID_MAX_POLL_ATTEMPTS,
) -> tuple[bytes, str]:
    """Upload doctor photo + audio to D-ID, create talk, poll until done, and return (mp4_bytes, talk_id)."""
    base = (base_url or _did_base_url()).rstrip("/")
    photo_ext = "png" if "png" in photo_mime else "jpg"
    audio_ext = "wav" if "wav" in audio_mime else ("mp3" if "mpeg" in audio_mime or "mp3" in audio_mime else ("m4a" if "mp4" in audio_mime or "m4a" in audio_mime else "webm"))
    if audio_mime == "video/webm":
        audio_mime = "audio/webm"

    image_url = _did_upload(f"{base}/images", "image", f"doctor.{photo_ext}", photo_mime, photo_bytes, api_key)
    audio_url = _did_upload(f"{base}/audios", "audio", f"walkthrough.{audio_ext}", audio_mime, audio_bytes, api_key)

    created = _did_json_request(
        "POST",
        f"{base}/talks",
        api_key,
        payload={
            "source_url": image_url,
            "script": {"type": "audio", "audio_url": audio_url},
            "config": {"fluent": False, "pad_audio": 0.0, "stitch": True},
        },
        timeout=30,
    )
    talk_id = created.get("id")
    if not isinstance(talk_id, str) or not talk_id.strip():
        raise ValueError("D-ID /talks did not return a talk ID.")

    for _ in range(max_polls):
        time.sleep(poll_interval)
        status_doc = _did_json_request("GET", f"{base}/talks/{talk_id}", api_key, timeout=20)
        status = status_doc.get("status")
        if status == "done":
            result_url = status_doc.get("result_url")
            if not isinstance(result_url, str) or not result_url.startswith("https://"):
                raise ValueError("D-ID completed without a valid result_url.")
            req = urllib.request.Request(result_url, headers={"User-Agent": "NetraScreen/1.0"})
            with urllib.request.urlopen(req, timeout=60) as video_resp:
                return video_resp.read(), talk_id
        if status in ("error", "rejected"):
            raise RuntimeError(f"D-ID talk {status}: {status_doc.get('error') or 'failed'}")
    raise TimeoutError("Timed out waiting for D-ID lip-sync video.")


def _validate_timeline(raw_timeline: str) -> dict[str, Any]:
    try:
        data = json.loads(raw_timeline)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("Timeline must be valid JSON.") from exc
    if not isinstance(data, dict):
        raise ValueError("Timeline must be a JSON object.")

    eye = str(data.get("eye", "primary")).strip().lower()
    if eye not in ALLOWED_EYES:
        raise ValueError("Eye must be right, left, or primary.")

    duration_ms = data.get("duration_ms", 0)
    if isinstance(duration_ms, bool) or not isinstance(duration_ms, (int, float)) or not (0 <= duration_ms <= MAX_DURATION_MS):
        raise ValueError(f"Duration must be between 0 and {MAX_DURATION_MS} ms.")

    raw_events = data.get("events", [])
    if not isinstance(raw_events, list):
        raise ValueError("Timeline events must be a list.")
    if len(raw_events) > MAX_TIMELINE_EVENTS:
        raise ValueError(f"Too many pointer events (max {MAX_TIMELINE_EVENTS}).")

    clean_events: list[dict[str, Any]] = []
    for ev in raw_events:
        if not isinstance(ev, dict):
            continue
        kind = str(ev.get("kind", "move")).strip().lower()
        if kind not in ALLOWED_EVENT_KINDS:
            continue
        t = ev.get("t")
        x = ev.get("x")
        y = ev.get("y")
        if (
            isinstance(t, bool) or not isinstance(t, (int, float)) or not (0 <= t <= MAX_DURATION_MS)
            or isinstance(x, bool) or not isinstance(x, (int, float)) or not (0.0 <= x <= 1.0)
            or isinstance(y, bool) or not isinstance(y, (int, float)) or not (0.0 <= y <= 1.0)
        ):
            continue
        item: dict[str, Any] = {
            "t": int(round(float(t))),
            "x": round(float(x), 4),
            "y": round(float(y), 4),
            "kind": kind,
        }
        label = ev.get("label")
        if isinstance(label, str) and label.strip():
            item["label"] = re.sub(r"[\x00-\x1f\x7f]", " ", label).strip()[:80]
        r = ev.get("r")
        if kind == "circle" and not isinstance(r, bool) and isinstance(r, (int, float)) and 0.01 <= r <= 0.35:
            item["r"] = round(float(r), 4)
        clean_events.append(item)

    clean_events.sort(key=lambda row: row["t"])
    summary_note = data.get("summary_note", "")
    if isinstance(summary_note, str):
        summary_note = re.sub(r"[\x00-\x1f\x7f]", " ", summary_note).strip()[:400]
    else:
        summary_note = ""

    return {
        "eye": eye,
        "duration_ms": int(round(float(duration_ms))),
        "events": clean_events,
        "summary_note": summary_note,
    }


def _resolve_public_case(token: str) -> dict | None:
    if not token or not isinstance(token, str):
        return None
    db = get_db()
    # Primary: deployment-independent bearer token stored on the case (matches app.py public_report_case)
    case = db.cases.find_one({"public_report_access_token": token})
    if case:
        return case
    # Compatibility fallback for signed tokens issued before DB-backed tokens
    try:
        payload = report_signer.loads(token)
        if not isinstance(payload, dict) or payload.get("scope") != "public-report":
            return None
        case_id = payload.get("case_id")
    except (BadSignature, TypeError, AttributeError):
        return None
    if not case_id:
        return None
    return db.cases.find_one({"id": case_id})


def _ensure_case_report_token(db, case: dict) -> str:
    token = case.get("public_report_access_token")
    if isinstance(token, str) and token:
        return token
    import secrets
    token = secrets.token_urlsafe(32)
    db.cases.update_one(
        {"id": case["id"], "public_report_access_token": {"$exists": False}},
        {"$set": {"public_report_access_token": token}},
    )
    persisted = db.cases.find_one({"id": case["id"]}, {"public_report_access_token": 1})
    return str((persisted or {}).get("public_report_access_token") or token)


def _serialize_walkthrough(doc: dict | None, doctor: dict | None, media_base: str, photo_url: str | None) -> dict | None:
    if not doc:
        return None
    has_video = bool(doc.get("video_file_id")) and doc.get("video_status") == "ready"
    has_audio = bool(doc.get("audio_file_id"))
    return {
        "id": doc.get("id"),
        "case_id": doc.get("case_id"),
        "eye": doc.get("eye", "primary"),
        "duration_ms": doc.get("duration_ms", 0),
        "events": doc.get("events", []),
        "summary_note": doc.get("summary_note", ""),
        "doctor_id": doc.get("doctor_id"),
        "doctor_name": (doctor or {}).get("name") or doc.get("doctor_name") or "",
        "doctor_place": (doctor or {}).get("place_name") or doc.get("doctor_place") or "",
        "has_doctor_photo": bool((doctor or {}).get("photo_file_id")),
        "doctor_photo_url": photo_url if (doctor or {}).get("photo_file_id") else None,
        "has_audio": has_audio,
        "audio_url": f"{media_base}?kind=audio" if has_audio else None,
        "has_video": has_video,
        "video_url": f"{media_base}?kind=video" if has_video else None,
        "video_status": doc.get("video_status", "fallback"),
        "video_error": doc.get("video_error"),
        "lipsync_provider": "d-id" if doc.get("video_status") in ("processing", "ready") else None,
        "lipsync_configured": bool(_did_api_key()),
        "published": bool(doc.get("published", True)),
        "updated_at": doc.get("updated_at"),
    }


def _stream_media_with_range(content: bytes, content_type: str, filename: str) -> Response:
    size = len(content)
    range_header = request.headers.get("Range")
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, max-age=300",
        "Content-Disposition": f'inline; filename="{filename}"',
        "X-Content-Type-Options": "nosniff",
    }
    if range_header and range_header.startswith("bytes="):
        try:
            spec = range_header[6:].split(",", 1)[0].strip()
            start_s, end_s = spec.split("-", 1)
            start = int(start_s) if start_s else 0
            end = int(end_s) if end_s else size - 1
            start = max(0, min(start, size - 1))
            end = max(start, min(end, size - 1))
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            headers["Content-Length"] = str(end - start + 1)
            return Response(content[start:end + 1], status=206, mimetype=content_type, headers=headers)
        except (ValueError, IndexError):
            pass
    headers["Content-Length"] = str(size)
    return Response(content, status=200, mimetype=content_type, headers=headers)


def _start_lipsync_job(walkthrough_id: str, case_id: str, doctor_id: int) -> None:
    def _run():
        try:
            db = get_db()
            doc = db.walkthroughs.find_one({"id": walkthrough_id})
            doctor = db.users.find_one({"id": doctor_id})
            if not doc or not doctor:
                return
            api_key = _did_api_key()
            if not api_key or not doctor.get("photo_file_id") or not doctor.get("lipsync_consent"):
                db.walkthroughs.update_one(
                    {"id": walkthrough_id},
                    {"$set": {"video_status": "fallback", "video_error": None, "updated_at": _utc_iso()}},
                )
                return

            photo_data = get_image_from_gridfs(db, file_id=doctor["photo_file_id"])
            audio_data = get_image_from_gridfs(db, file_id=doc["audio_file_id"])
            if not photo_data or not audio_data:
                raise RuntimeError("Stored doctor photo or walkthrough audio could not be read.")

            photo_bytes, _, photo_mime = photo_data
            audio_bytes, _, audio_mime = audio_data
            mp4_bytes, talk_id = generate_did_lipsync_video(
                photo_bytes=photo_bytes,
                photo_mime=photo_mime,
                audio_bytes=audio_bytes,
                audio_mime=audio_mime,
                api_key=api_key,
            )

            video_file_id = save_image_to_gridfs(
                db,
                mp4_bytes,
                filename=f"walkthrough_{case_id[:8]}_{walkthrough_id[:8]}.mp4",
                content_type="video/mp4",
                metadata={"case_id": case_id, "walkthrough_id": walkthrough_id, "type": "walkthrough_video"},
            )
            db.walkthroughs.update_one(
                {"id": walkthrough_id},
                {
                    "$set": {
                        "video_file_id": video_file_id,
                        "video_status": "ready",
                        "video_error": None,
                        "did_talk_id": talk_id,
                        "updated_at": _utc_iso(),
                    }
                },
            )
            logger.info("D-ID lip-sync video ready walkthrough_id=%s bytes=%d", walkthrough_id, len(mp4_bytes))
        except urllib.error.HTTPError as exc:
            logger.warning("D-ID HTTP error walkthrough_id=%s status=%d", walkthrough_id, exc.code)
            try:
                get_db().walkthroughs.update_one(
                    {"id": walkthrough_id},
                    {
                        "$set": {
                            "video_status": "failed",
                            "video_error": f"D-ID returned HTTP {exc.code}. Check API key or credits.",
                            "updated_at": _utc_iso(),
                        }
                    },
                )
            except Exception:
                pass
        except Exception as exc:
            logger.warning("D-ID lip-sync failed walkthrough_id=%s type=%s", walkthrough_id, exc.__class__.__name__)
            try:
                get_db().walkthroughs.update_one(
                    {"id": walkthrough_id},
                    {
                        "$set": {
                            "video_status": "failed",
                            "video_error": "Lip-sync video generation failed. Patients still see audio and your profile photo.",
                            "updated_at": _utc_iso(),
                        }
                    },
                )
            except Exception:
                pass

    thread = threading.Thread(target=_run, daemon=True, name=f"did-lipsync-{walkthrough_id[:8]}")
    thread.start()


# ── Doctor Profile Photo & Consent Routes ────────────────────────────────────

@bp.get("/api/doc/profile/photo/meta")
@role_required("doctor")
def doc_photo_meta():
    user = g.user
    return jsonify({
        "has_photo": bool(user.get("photo_file_id")),
        "lipsync_consent": bool(user.get("lipsync_consent")),
        "lipsync_consent_at": user.get("lipsync_consent_at"),
        "lipsync_configured": bool(_did_api_key()),
        "photo_url": "/api/doc/profile/photo" if user.get("photo_file_id") else None,
    })


@bp.post("/api/doc/profile/photo")
@role_required("doctor")
def doc_upload_photo():
    db = get_db()
    doctor = g.user
    consent_flag = str(request.form.get("lipsync_consent", "")).lower() in ("true", "1", "yes")
    upload = request.files.get("photo")

    if not upload:
        # Allow toggling consent alone when photo already exists
        if not doctor.get("photo_file_id"):
            return jsonify({"error": "Upload a JPEG or PNG profile photo."}), 400
        db.users.update_one(
            {"id": doctor["id"]},
            {"$set": {"lipsync_consent": consent_flag, "lipsync_consent_at": _utc_iso() if consent_flag else None}},
        )
        return jsonify({
            "has_photo": True,
            "lipsync_consent": consent_flag,
            "lipsync_consent_at": _utc_iso() if consent_flag else None,
            "lipsync_configured": bool(_did_api_key()),
            "photo_url": "/api/doc/profile/photo",
        })

    raw = upload.read(MAX_PHOTO_BYTES + 1)
    if len(raw) == 0:
        return jsonify({"error": "Photo file is empty."}), 400
    if len(raw) > MAX_PHOTO_BYTES:
        return jsonify({"error": "Profile photo must be 5 MB or smaller."}), 413

    try:
        with Image.open(io.BytesIO(raw)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ("JPEG", "PNG"):
                return jsonify({"error": "Upload a JPEG or PNG profile photo."}), 400
            if min(img.width, img.height) < 128:
                return jsonify({"error": "Photo resolution should be at least 128 × 128 pixels."}), 400
            img.verify()
    except (UnidentifiedImageError, OSError):
        return jsonify({"error": "Could not read image file."}), 400

    mime = "image/png" if fmt == "PNG" else "image/jpeg"
    ext = "png" if fmt == "PNG" else "jpg"
    file_id = save_image_to_gridfs(
        db,
        raw,
        filename=f"doctor_{doctor['id']}_{uuid.uuid4().hex[:8]}.{ext}",
        content_type=mime,
        metadata={"doctor_id": doctor["id"], "type": "doctor_photo"},
    )
    consent_at = _utc_iso() if consent_flag else None
    db.users.update_one(
        {"id": doctor["id"]},
        {
            "$set": {
                "photo_file_id": file_id,
                "photo_content_type": mime,
                "lipsync_consent": consent_flag,
                "lipsync_consent_at": consent_at,
            }
        },
    )
    return jsonify({
        "has_photo": True,
        "lipsync_consent": consent_flag,
        "lipsync_consent_at": consent_at,
        "lipsync_configured": bool(_did_api_key()),
        "photo_url": "/api/doc/profile/photo",
    })


@bp.get("/api/doc/profile/photo")
@role_required("doctor")
def doc_get_photo():
    db = get_db()
    file_id = g.user.get("photo_file_id")
    if not file_id:
        return jsonify({"error": "No profile photo uploaded."}), 404
    found = get_image_from_gridfs(db, file_id=file_id)
    if not found:
        return jsonify({"error": "Profile photo not found."}), 404
    content, filename, content_type = found
    return _stream_media_with_range(content, content_type, filename)


@bp.delete("/api/doc/profile/photo")
@role_required("doctor")
def doc_delete_photo():
    db = get_db()
    db.users.update_one(
        {"id": g.user["id"]},
        {"$unset": {"photo_file_id": "", "photo_content_type": ""}, "$set": {"lipsync_consent": False, "lipsync_consent_at": None}},
    )
    return jsonify({"ok": True, "has_photo": False, "lipsync_consent": False})


# ── Doctor Walkthrough Recording & Management ────────────────────────────────

@bp.post("/api/doc/cases/<case_id>/walkthrough")
@role_required("doctor")
def doc_save_walkthrough(case_id: str):
    db = get_db()
    doctor = g.user
    case = db.cases.find_one({"id": case_id})
    if not case:
        return jsonify({"error": "Case not found."}), 404
    if _case_doctor_id(case) != doctor["id"]:
        return jsonify({"error": "Forbidden"}), 403

    audio_file = request.files.get("audio")
    if not audio_file:
        return jsonify({"error": "Audio recording is required."}), 400
    audio_bytes = audio_file.read(MAX_AUDIO_BYTES + 1)
    if not audio_bytes:
        return jsonify({"error": "Audio recording is empty."}), 400
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        return jsonify({"error": "Audio recording must be 6 MB or smaller (approx. 3 minutes)."}), 413

    audio_mime = (audio_file.mimetype or "").split(";", 1)[0].strip().lower()
    if audio_mime not in ALLOWED_AUDIO_TYPES:
        guessed, _ = mimetypes.guess_type(audio_file.filename or "")
        audio_mime = guessed or "audio/webm"
        if audio_mime not in ALLOWED_AUDIO_TYPES:
            return jsonify({"error": "Unsupported audio format. Use WebM, MP4/M4A, MP3, WAV, or OGG."}), 400

    try:
        timeline = _validate_timeline(request.form.get("timeline", "{}"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    published = str(request.form.get("published", "true")).lower() in ("true", "1", "yes")
    ext = "wav" if "wav" in audio_mime else ("mp3" if "mpeg" in audio_mime or "mp3" in audio_mime else ("m4a" if "mp4" in audio_mime or "m4a" in audio_mime else ("ogg" if "ogg" in audio_mime else "webm")))
    walkthrough_id = uuid.uuid4().hex
    audio_file_id = save_image_to_gridfs(
        db,
        audio_bytes,
        filename=f"walkthrough_{case_id[:8]}_{walkthrough_id[:8]}.{ext}",
        content_type=audio_mime,
        metadata={"case_id": case_id, "walkthrough_id": walkthrough_id, "type": "walkthrough_audio"},
    )

    can_lipsync = bool(_did_api_key()) and bool(doctor.get("photo_file_id")) and bool(doctor.get("lipsync_consent"))
    now_iso = _utc_iso()
    record = {
        "id": walkthrough_id,
        "case_id": case_id,
        "doctor_id": doctor["id"],
        "doctor_name": doctor.get("name", ""),
        "doctor_place": doctor.get("place_name", ""),
        "eye": timeline["eye"],
        "duration_ms": timeline["duration_ms"],
        "events": timeline["events"],
        "summary_note": timeline["summary_note"],
        "audio_file_id": audio_file_id,
        "audio_mime": audio_mime,
        "video_file_id": None,
        "video_status": "processing" if can_lipsync else "fallback",
        "video_error": None,
        "published": published,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    db.walkthroughs.replace_one({"case_id": case_id}, record, upsert=True)

    if can_lipsync:
        _start_lipsync_job(walkthrough_id, case_id, doctor["id"])

    payload = _serialize_walkthrough(
        record,
        doctor,
        media_base=f"/api/doc/cases/{case_id}/walkthrough/media",
        photo_url="/api/doc/profile/photo",
    )
    return jsonify(payload), 201


@bp.get("/api/doc/cases/<case_id>/walkthrough")
@role_required("doctor")
def doc_get_walkthrough(case_id: str):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case:
        return jsonify({"error": "Case not found."}), 404
    if _case_doctor_id(case) != g.user["id"]:
        return jsonify({"error": "Forbidden"}), 403
    doc = db.walkthroughs.find_one({"case_id": case_id})
    if not doc:
        return jsonify({"walkthrough": None, "lipsync_configured": bool(_did_api_key())})
    doctor = db.users.find_one({"id": doc["doctor_id"]}, {"password": 0})
    return jsonify({
        "walkthrough": _serialize_walkthrough(
            doc_to_dict(doc),
            doc_to_dict(doctor) if doctor else None,
            media_base=f"/api/doc/cases/{case_id}/walkthrough/media",
            photo_url="/api/doc/profile/photo",
        ),
        "lipsync_configured": bool(_did_api_key()),
    })


@bp.post("/api/doc/cases/<case_id>/walkthrough/retry-lipsync")
@role_required("doctor")
def doc_retry_lipsync(case_id: str):
    db = get_db()
    doctor = g.user
    case = db.cases.find_one({"id": case_id})
    if not case:
        return jsonify({"error": "Case not found."}), 404
    if _case_doctor_id(case) != doctor["id"]:
        return jsonify({"error": "Forbidden"}), 403
    doc = db.walkthroughs.find_one({"case_id": case_id})
    if not doc:
        return jsonify({"error": "No walkthrough recorded for this case."}), 404
    if not _did_api_key():
        return jsonify({"error": "D_ID_API_KEY is not configured on the server."}), 503
    if not doctor.get("photo_file_id"):
        return jsonify({"error": "Upload a front-facing doctor profile photo first."}), 400
    if not doctor.get("lipsync_consent"):
        return jsonify({"error": "Enable lip-sync animation consent in My profile first."}), 400

    db.walkthroughs.update_one(
        {"id": doc["id"]},
        {"$set": {"video_status": "processing", "video_error": None, "updated_at": _utc_iso()}},
    )
    _start_lipsync_job(doc["id"], case_id, doctor["id"])
    doc["video_status"] = "processing"
    doc["video_error"] = None
    return jsonify(_serialize_walkthrough(
        doc_to_dict(doc),
        doctor,
        media_base=f"/api/doc/cases/{case_id}/walkthrough/media",
        photo_url="/api/doc/profile/photo",
    ))


@bp.delete("/api/doc/cases/<case_id>/walkthrough")
@role_required("doctor")
def doc_delete_walkthrough(case_id: str):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case:
        return jsonify({"error": "Case not found."}), 404
    if _case_doctor_id(case) != g.user["id"]:
        return jsonify({"error": "Forbidden"}), 403
    db.walkthroughs.delete_one({"case_id": case_id})
    return jsonify({"ok": True})


@bp.get("/api/doc/cases/<case_id>/report-link")
@role_required("doctor")
def doc_report_link(case_id: str):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case:
        return jsonify({"error": "Case not found."}), 404
    if _case_doctor_id(case) != g.user["id"]:
        return jsonify({"error": "Forbidden"}), 403
    if case.get("status") == "Pending":
        return jsonify({"error": "Review the case first to publish the patient report link."}), 409
    token = _ensure_case_report_token(db, case)
    return jsonify({"token": token, "path": f"/report/{token}"})


@bp.get("/api/doc/cases/<case_id>/walkthrough/media")
@role_required("doctor")
def doc_walkthrough_media(case_id: str):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case or _case_doctor_id(case) != g.user["id"]:
        return jsonify({"error": "Forbidden"}), 403
    doc = db.walkthroughs.find_one({"case_id": case_id})
    if not doc:
        return jsonify({"error": "Walkthrough not found."}), 404
    kind = request.args.get("kind", "audio")
    file_id = doc.get("video_file_id") if kind == "video" else doc.get("audio_file_id")
    if not file_id:
        return jsonify({"error": f"Walkthrough {kind} not available."}), 404
    found = get_image_from_gridfs(db, file_id=file_id)
    if not found:
        return jsonify({"error": "Media file missing."}), 404
    content, filename, content_type = found
    return _stream_media_with_range(content, content_type, filename)


# ── Public Reviewed Report Walkthrough Routes (token-signed) ─────────────────

@bp.get("/api/public/report/<token>/walkthrough")
def public_walkthrough(token: str):
    case = _resolve_public_case(token)
    if not case:
        return jsonify({"error": "Invalid report link."}), 404
    if case.get("status") == "Pending":
        return jsonify({"error": "This screening is awaiting doctor review."}), 403
    db = get_db()
    doc = db.walkthroughs.find_one({"case_id": case["id"], "published": True})
    if not doc:
        return jsonify({"walkthrough": None})
    doctor = db.users.find_one({"id": doc["doctor_id"]}, {"password": 0})
    return jsonify({
        "walkthrough": _serialize_walkthrough(
            doc_to_dict(doc),
            doc_to_dict(doctor) if doctor else None,
            media_base=f"/api/public/report/{token}/walkthrough/media",
            photo_url=f"/api/public/report/{token}/doctor-photo",
        )
    })


@bp.get("/api/public/report/<token>/walkthrough/media")
def public_walkthrough_media(token: str):
    case = _resolve_public_case(token)
    if not case:
        return jsonify({"error": "Invalid report link."}), 404
    if case.get("status") == "Pending":
        return jsonify({"error": "This screening is awaiting doctor review."}), 403
    db = get_db()
    doc = db.walkthroughs.find_one({"case_id": case["id"], "published": True})
    if not doc:
        return jsonify({"error": "Walkthrough not found."}), 404
    kind = request.args.get("kind", "audio")
    file_id = doc.get("video_file_id") if kind == "video" else doc.get("audio_file_id")
    if not file_id:
        return jsonify({"error": f"Walkthrough {kind} not available."}), 404
    found = get_image_from_gridfs(db, file_id=file_id)
    if not found:
        return jsonify({"error": "Media file missing."}), 404
    content, filename, content_type = found
    return _stream_media_with_range(content, content_type, filename)


@bp.get("/api/public/report/<token>/doctor-photo")
def public_doctor_photo(token: str):
    case = _resolve_public_case(token)
    if not case:
        return jsonify({"error": "Invalid report link."}), 404
    if case.get("status") == "Pending":
        return jsonify({"error": "This screening is awaiting doctor review."}), 403
    db = get_db()
    doc = db.walkthroughs.find_one({"case_id": case["id"], "published": True})
    doctor_id = doc.get("doctor_id") if doc else _case_doctor_id(case)
    doctor = db.users.find_one({"id": doctor_id})
    if not doctor or not doctor.get("photo_file_id"):
        return jsonify({"error": "Doctor photo unavailable."}), 404
    found = get_image_from_gridfs(db, file_id=doctor["photo_file_id"])
    if not found:
        return jsonify({"error": "Doctor photo not found."}), 404
    content, filename, content_type = found
    return _stream_media_with_range(content, content_type, filename)


# ── Authenticated Patient Walkthrough Routes ─────────────────────────────────

@bp.get("/api/v1/patient/cases/<case_id>/walkthrough")
@role_required("patient")
def patient_get_walkthrough(case_id: str):
    db = get_db()
    patient_id = g.user["patient_id"]
    case = db.cases.find_one({
        "id": case_id,
        "patient_id": patient_id,
        "status": {"$in": ["Reviewed", "Referred"]},
    })
    if not case:
        return jsonify({"error": "Case not found."}), 404
    doc = db.walkthroughs.find_one({"case_id": case_id, "published": True})
    if not doc:
        return jsonify({"walkthrough": None})
    doctor = db.users.find_one({"id": doc["doctor_id"]}, {"password": 0})
    payload = _serialize_walkthrough(
        doc_to_dict(doc),
        doc_to_dict(doctor) if doctor else None,
        media_base=f"/api/v1/patient/cases/{case_id}/walkthrough/media",
        photo_url=f"/api/v1/patient/cases/{case_id}/doctor-photo",
    )
    if payload:
        if payload.get("has_audio"):
            ticket = _make_media_ticket(case_id, patient_id, "audio")
            payload["audio_ticket_url"] = f"/api/v1/patient/cases/{case_id}/walkthrough/media?kind=audio&ticket={ticket}"
        if payload.get("has_video"):
            ticket = _make_media_ticket(case_id, patient_id, "video")
            payload["video_ticket_url"] = f"/api/v1/patient/cases/{case_id}/walkthrough/media?kind=video&ticket={ticket}"
    return jsonify({"walkthrough": payload})


@bp.get("/api/v1/patient/cases/<case_id>/walkthrough/media")
def patient_walkthrough_media(case_id: str):
    db = get_db()
    kind = request.args.get("kind", "audio")
    if kind not in ("audio", "video"):
        return jsonify({"error": "Invalid media kind."}), 400
    ticket = request.args.get("ticket", "").strip()
    if ticket:
        patient_id = _verify_media_ticket(ticket, case_id, kind)
        if not patient_id:
            return jsonify({"error": "Media link expired or invalid."}), 403
    else:
        # Standard patient JWT auth when no short-lived signed ticket is provided
        from auth import _get_token, decode_token
        import jwt as pyjwt
        raw_token = _get_token()
        if not raw_token:
            return jsonify({"error": "Authentication required"}), 401
        try:
            claims = decode_token(raw_token)
            user_id = int(claims["sub"])
        except (pyjwt.InvalidTokenError, ValueError, KeyError, TypeError):
            return jsonify({"error": "Invalid token"}), 401
        user = db.users.find_one({"id": user_id}, {"password": 0, "_id": 0})
        if not user or user.get("role") != "patient" or claims.get("role") != "patient":
            return jsonify({"error": "Forbidden"}), 403
        if claims.get("session_version", 0) != user.get("session_version", 0):
            return jsonify({"error": "Session expired"}), 401
        patient_id = user.get("patient_id")

    case = db.cases.find_one({
        "id": case_id,
        "patient_id": patient_id,
        "status": {"$in": ["Reviewed", "Referred"]},
    })
    if not case:
        return jsonify({"error": "Case not found."}), 404
    doc = db.walkthroughs.find_one({"case_id": case_id, "published": True})
    if not doc:
        return jsonify({"error": "Walkthrough not found."}), 404
    file_id = doc.get("video_file_id") if kind == "video" else doc.get("audio_file_id")
    if not file_id:
        return jsonify({"error": f"Walkthrough {kind} not available."}), 404
    found = get_image_from_gridfs(db, file_id=file_id)
    if not found:
        return jsonify({"error": "Media file missing."}), 404
    content, filename, content_type = found
    return _stream_media_with_range(content, content_type, filename)


@bp.get("/api/v1/patient/cases/<case_id>/doctor-photo")
@role_required("patient")
def patient_doctor_photo(case_id: str):
    db = get_db()
    case = db.cases.find_one({
        "id": case_id,
        "patient_id": g.user["patient_id"],
        "status": {"$in": ["Reviewed", "Referred"]},
    })
    if not case:
        return jsonify({"error": "Case not found."}), 404
    doctor = db.users.find_one({"id": _case_doctor_id(case)})
    if not doctor or not doctor.get("photo_file_id"):
        return jsonify({"error": "Doctor photo unavailable."}), 404
    found = get_image_from_gridfs(db, file_id=doctor["photo_file_id"])
    if not found:
        return jsonify({"error": "Doctor photo not found."}), 404
    content, filename, content_type = found
    return _stream_media_with_range(content, content_type, filename)
