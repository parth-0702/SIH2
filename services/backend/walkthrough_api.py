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
    finalized (Reviewed/Referred) cases via patient JWT.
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
from typing import Any

from flask import Blueprint, Response, g, jsonify, request
from PIL import Image, UnidentifiedImageError

from auth import role_required
from db import doc_to_dict, get_db
from storage import (
    delete_image_from_gridfs,
    get_image_from_gridfs,
    open_gridfs_stream,
    save_image_to_gridfs,
)
from portrait_motion import animate_portrait

logger = logging.getLogger("netrascreen.walkthrough")

bp = Blueprint("walkthrough", __name__)

EYE_ORDER = {"right": 0, "left": 1, "primary": 2}


def _sorted_walkthroughs(docs: list[dict]) -> list[dict]:
    return sorted(docs, key=lambda d: EYE_ORDER.get(d.get("eye", "primary"), 9))


def _find_walkthrough_for_media(db, case_id: str, *, published_only: bool = False) -> dict | None:
    base: dict[str, Any] = {"case_id": case_id}
    if published_only:
        base["published"] = True
    versions = request.args.getlist("version")
    if len(versions) > 1:
        return None
    if len(versions) == 1:
        return db.walkthroughs.find_one({**base, "id": versions[0]})
    eyes = request.args.getlist("eye")
    if len(eyes) > 1:
        return None
    if len(eyes) == 1:
        eye = eyes[0].strip().lower()
        if eye not in ALLOWED_EYES:
            return None
        return db.walkthroughs.find_one({**base, "eye": eye})
    docs = _sorted_walkthroughs(list(db.walkthroughs.find(base)))
    return docs[0] if docs else None


def _case_doctor_id(case: dict | None):
    if not case:
        return None
    return case.get("assigned_doctor_id") if case.get("assigned_doctor_id") is not None else case.get("doctor_id")

MAX_PHOTO_BYTES = 5 * 1024 * 1024       # 5 MB
MAX_AUDIO_BYTES = 8 * 1024 * 1024       # Limit for ordinary audio playback
DID_MAX_AUDIO_BYTES = 6_000_000         # D-ID audio upload limit
MAX_VIDEO_BYTES = 20 * 1024 * 1024      # 20 MB (optional direct doctor camera clip)
MAX_TIMELINE_EVENTS = 2400
MAX_DURATION_MS = 180_000               # 3 minutes
STALE_PROCESSING_SECONDS = 600          # Recover stuck D-ID jobs after 10 min
ALLOWED_PHOTO_TYPES = {"image/jpeg", "image/png", "image/jpg"}
ALLOWED_AUDIO_TYPES = {
    "audio/webm", "video/webm", "audio/mp4", "audio/m4a", "audio/x-m4a",
    "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/ogg",
}
ALLOWED_VIDEO_TYPES = {"video/mp4", "video/webm"}
ALLOWED_EVENT_KINDS = {"move", "pin", "circle"}
ALLOWED_EYES = {"right", "left", "primary"}

DID_DEFAULT_BASE = "https://api.d-id.com"
DID_POLL_INTERVAL_SECONDS = 3.0
DID_MAX_POLL_ATTEMPTS = 90              # ~270 seconds max wait for longer explanations


def _utc_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _did_api_key() -> str:
    return os.getenv("D_ID_API_KEY", "").strip()


def _did_base_url() -> str:
    return (os.getenv("D_ID_API_BASE", DID_DEFAULT_BASE).strip() or DID_DEFAULT_BASE).rstrip("/")


def _did_auth_header(api_key: str) -> str:
    """Build D-ID HTTP Basic Authorization header safely."""
    token = api_key.removeprefix("Basic ").strip()
    if ":" in token:
        token = base64.b64encode(token.encode("utf-8")).decode("ascii")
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


def _extract_did_error_message(exc: urllib.error.HTTPError, api_key: str) -> str:
    detail = ""
    try:
        raw = exc.read(2048).decode("utf-8", errors="ignore")
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            detail = str(parsed.get("description") or parsed.get("message") or parsed.get("error") or "")
        else:
            detail = raw
    except Exception:
        detail = ""
    detail = re.sub(r"[\x00-\x1f\x7f]+", " ", detail).strip()
    if api_key:
        detail = detail.replace(api_key, "[redacted]")
    if detail:
        detail = detail[:200]
        return f"D-ID returned HTTP {exc.code}: {detail}"
    return f"D-ID returned HTTP {exc.code}. Check API key, photo framing, or credits."


def _is_stale_processing(doc: dict | None) -> bool:
    if not doc or doc.get("video_status") != "processing":
        return False
    updated = doc.get("updated_at")
    if not isinstance(updated, str):
        return False
    try:
        ts = dt.datetime.fromisoformat(updated.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=dt.timezone.utc)
        return (dt.datetime.now(dt.timezone.utc) - ts).total_seconds() > STALE_PROCESSING_SECONDS
    except ValueError:
        return False


def _recover_stale_lipsync(db, doc: dict | None) -> dict | None:
    if not _is_stale_processing(doc):
        return doc
    msg = "Lip-sync rendering timed out on the server. Tap Generate lip-sync video to retry."
    now_iso = _utc_iso()
    db.walkthroughs.update_one(
        {"id": doc["id"], "video_status": "processing"},
        {"$set": {"video_status": "failed", "video_error": msg, "updated_at": now_iso}},
    )
    return {**doc, "video_status": "failed", "video_error": msg, "updated_at": now_iso}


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
    audio_ext = "ogg" if "ogg" in audio_mime else ("wav" if "wav" in audio_mime else ("mp3" if "mpeg" in audio_mime or "mp3" in audio_mime else ("m4a" if "mp4" in audio_mime or "m4a" in audio_mime else "webm")))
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
            "config": {"pad_audio": 0.0},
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
        "audio_url": f"{media_base}?kind=audio&version={doc['id']}" if has_audio else None,
        "has_video": has_video,
        "video_url": f"{media_base}?kind=video&version={doc['id']}" if has_video else None,
        "video_status": doc.get("video_status", "fallback"),
        "video_error": doc.get("video_error"),
        "lipsync_provider": doc.get("lipsync_provider") or ("d-id" if doc.get("video_status") in ("processing", "ready") else None),
        "lipsync_configured": bool(_did_api_key()),
        "published": bool(doc.get("published", True)),
        "updated_at": doc.get("updated_at"),
    }


RANGE_CHUNK_BYTES = 64 * 1024


def _parse_byte_range(range_header: str | None, size: int) -> tuple[int, int] | str | None:
    """
    Parse a single HTTP byte-range header per RFC 9110.
    Returns (start, end) inclusive on valid range, 'invalid' for 416, or None to send 200.
    """
    if not range_header or not range_header.startswith("bytes="):
        return None
    if size <= 0:
        return "invalid"
    spec = range_header[6:].split(",", 1)[0].strip()
    if "-" not in spec:
        return "invalid"
    start_s, end_s = spec.split("-", 1)
    start_s, end_s = start_s.strip(), end_s.strip()
    try:
        if not start_s:
            if not end_s:
                return "invalid"
            suffix = int(end_s)
            if suffix <= 0:
                return "invalid"
            start = max(0, size - suffix)
            end = size - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
            if start < 0 or start >= size or end < start:
                return "invalid"
            end = min(end, size - 1)
    except ValueError:
        return "invalid"
    return start, end


def _media_headers(content_type: str, filename: str, etag: str | None = None) -> dict[str, str]:
    safe_name = re.sub(r'[^A-Za-z0-9._-]', "_", filename or "media.bin")
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'inline; filename="{safe_name}"',
        "X-Content-Type-Options": "nosniff",
    }
    if etag:
        headers["ETag"] = f'"{etag}"'
    return headers


def _stream_media_with_range(content: bytes, content_type: str, filename: str, etag: str | None = None) -> Response:
    size = len(content)
    headers = _media_headers(content_type, filename, etag=etag)
    parsed = _parse_byte_range(request.headers.get("Range"), size)
    if parsed == "invalid":
        headers["Content-Range"] = f"bytes */{size}"
        return Response(b"", status=416, mimetype=content_type, headers=headers)
    if parsed is not None:
        start, end = parsed
        length = end - start + 1
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        body = b"" if request.method == "HEAD" else content[start:end + 1]
        resp = Response(body, status=206, mimetype=content_type, headers=headers)
        resp.headers["Content-Length"] = str(length)
        return resp
    body = b"" if request.method == "HEAD" else content
    resp = Response(body, status=200, mimetype=content_type, headers=headers)
    resp.headers["Content-Length"] = str(size)
    return resp


def _stream_gridfs_with_range(grid_out, content_type: str, filename: str) -> Response:
    """Stream only the requested byte range directly from GridFS in bounded chunks."""
    size = int(getattr(grid_out, "length", 0) or 0)
    etag = str(getattr(grid_out, "_id", "")) or None
    headers = _media_headers(content_type, filename, etag=etag)
    parsed = _parse_byte_range(request.headers.get("Range"), size)
    if parsed == "invalid":
        grid_out.close()
        headers["Content-Range"] = f"bytes */{size}"
        return Response(b"", status=416, mimetype=content_type, headers=headers)

    if parsed is not None:
        start, end = parsed
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    else:
        start, end = 0, max(0, size - 1)
        status = 200

    length = (end - start + 1) if size > 0 else 0
    if request.method == "HEAD" or length == 0:
        grid_out.close()
        resp = Response(b"", status=status, mimetype=content_type, headers=headers)
        resp.headers["Content-Length"] = str(length)
        return resp
    headers["Content-Length"] = str(length)

    def _generate():
        try:
            if start:
                grid_out.seek(start)
            remaining = length
            while remaining > 0:
                chunk = grid_out.read(min(RANGE_CHUNK_BYTES, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk
        finally:
            grid_out.close()

    return Response(_generate(), status=status, mimetype=content_type, headers=headers, direct_passthrough=True)


def _serve_gridfs_file(db, file_id: str) -> Response | None:
    streamed = open_gridfs_stream(db, file_id)
    if streamed is not None:
        grid_out, filename, content_type = streamed
        return _stream_gridfs_with_range(grid_out, content_type, filename)
    found = get_image_from_gridfs(db, file_id=file_id)
    if not found:
        return None
    content, filename, content_type = found
    return _stream_media_with_range(content, content_type, filename, etag=str(file_id))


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
            if len(audio_bytes) > DID_MAX_AUDIO_BYTES:
                db.walkthroughs.update_one(
                    {"id": walkthrough_id},
                    {"$set": {
                        "video_status": "failed",
                        "video_error": "D-ID requires audio of 6 MB or less. Record a shorter explanation to generate a video.",
                        "updated_at": _utc_iso(),
                    }},
                )
                return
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
                metadata={"case_id": case_id, "walkthrough_id": walkthrough_id, "type": f"walkthrough_video_{walkthrough_id}"},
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
            err_msg = _extract_did_error_message(exc, api_key)
            logger.warning("D-ID HTTP error walkthrough_id=%s status=%d", walkthrough_id, exc.code)
            try:
                get_db().walkthroughs.update_one(
                    {"id": walkthrough_id},
                    {
                        "$set": {
                            "video_status": "failed",
                            "video_error": err_msg,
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
    resp = _serve_gridfs_file(db, file_id)
    if not resp:
        return jsonify({"error": "Profile photo not found."}), 404
    return resp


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

@bp.post("/api/doc/cases/<case_id>/walkthrough/photo-animation")
@role_required("doctor", limit=6)
def doc_photo_animation(case_id: str):
    """Preview new voice recordings, or explicitly attach motion to a saved voice note."""
    db, doctor = get_db(), g.user
    case = db.cases.find_one({"id": case_id})
    if _case_doctor_id(case) != doctor["id"] or request.form.get("consent") != "true":
        return jsonify(error="Only the assigned doctor can authorize portrait animation."), 403
    if not doctor.get("photo_file_id"):
        return jsonify(error="Upload a profile photo first."), 400
    version = request.form.get("version")
    if version:
        query = {"case_id": case_id, "doctor_id": doctor["id"], "id": version,
                 "video_status": {"$in": ["failed", "fallback"]}, "video_file_id": None}
        doc = db.walkthroughs.find_one(query)
        if not doc:
            return jsonify(error="Recording changed or already has a video. Reopen it."), 409
        stored = get_image_from_gridfs(db, file_id=doc["audio_file_id"])
        audio = stored[0] if stored else b""
    else:
        upload = request.files.get("audio")
        audio = upload.read(MAX_AUDIO_BYTES + 1) if upload else b""
    if not audio or len(audio) > MAX_AUDIO_BYTES:
        return jsonify(error="A valid audio recording is required."), 400
    photo = get_image_from_gridfs(db, file_id=doctor["photo_file_id"])
    if not photo:
        return jsonify(error="Profile photo unavailable."), 404
    try:
        alignment = [float(request.form.get(k, "")) for k in ("x", "y", "width")]
    except ValueError:
        return jsonify(error="Mark your lips on the photo."), 400
    try:
        video = animate_portrait(photo[0], audio, *alignment)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except Exception:
        logger.exception("Portrait rendering failed")
        return jsonify(error="Photo animation unavailable. Try Camera + Voice."), 503
    if not version:
        return _stream_media_with_range(video, "video/webm", "preview.webm")
    file_id = save_image_to_gridfs(
        db, video, filename=f"portrait_{version}.webm", content_type="video/webm",
        metadata={"case_id": case_id, "walkthrough_id": version, "type": f"portrait_{uuid.uuid4().hex}"},
    )
    updated = db.walkthroughs.update_one(query, {"$set": {
        "video_file_id": file_id, "video_mime": "video/webm", "video_status": "ready",
        "lipsync_provider": "local", "video_error": None, "updated_at": _utc_iso(),
    }})
    if not updated.matched_count:
        delete_image_from_gridfs(db, file_id)
        return jsonify(error="Recording changed. Reopen it."), 409
    return jsonify(ok=True)


@bp.post("/api/doc/cases/<case_id>/walkthrough")
@role_required("doctor", limit=12)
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
        return jsonify({"error": "Audio recording must be 8 MB or smaller (approx. 3 minutes)."}), 413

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

    walkthrough_id = uuid.uuid4().hex
    local = request.form.get("video_provider") == "local"
    capture_mode = request.form.get("capture_mode", "").strip().lower()
    video_file = request.files.get("video")
    if capture_mode == "camera" and not video_file:
        return jsonify(error="Camera video is missing. Record this eye again before publishing."), 400
    if local and (not video_file or request.form.get("consent") != "true" or not doctor.get("photo_file_id")):
        return jsonify(error="Confirm photo animation before saving."), 400
    video_file_id = None
    video_mime = None
    if video_file and getattr(video_file, "filename", None):
        video_bytes = video_file.read(MAX_VIDEO_BYTES + 1)
        if not video_bytes:
            return jsonify(error="Video recording is empty."), 400
        if video_bytes:
            if len(video_bytes) > MAX_VIDEO_BYTES:
                return jsonify({"error": "Camera video must be 20 MB or smaller."}), 413
            raw_v_mime = (video_file.mimetype or "").split(";", 1)[0].strip().lower()
            if raw_v_mime not in ALLOWED_VIDEO_TYPES:
                guessed_v, _ = mimetypes.guess_type(video_file.filename or "")
                raw_v_mime = (guessed_v or "").lower()
                if raw_v_mime not in ALLOWED_VIDEO_TYPES:
                    return jsonify({"error": "Unsupported video format. Use MP4 or WebM."}), 400
            video_mime = raw_v_mime
            v_ext = "mp4" if "mp4" in video_mime else "webm"
            video_file_id = save_image_to_gridfs(
                db,
                video_bytes,
                filename=f"walkthrough_{case_id[:8]}_{uuid.uuid4().hex[:8]}.{v_ext}",
                content_type=video_mime,
                metadata={"case_id": case_id, "walkthrough_id": walkthrough_id,
                          "type": f"walkthrough_video_{walkthrough_id}"},
            )

    published = str(request.form.get("published", "true")).lower() in ("true", "1", "yes")
    ext = "wav" if "wav" in audio_mime else ("mp3" if "mpeg" in audio_mime or "mp3" in audio_mime else ("m4a" if "mp4" in audio_mime or "m4a" in audio_mime else ("ogg" if "ogg" in audio_mime else "webm")))
    audio_file_id = save_image_to_gridfs(
        db,
        audio_bytes,
        filename=f"walkthrough_{case_id[:8]}_{walkthrough_id[:8]}.{ext}",
        content_type=audio_mime,
        metadata={"case_id": case_id, "walkthrough_id": walkthrough_id, "type": f"walkthrough_audio_{walkthrough_id}"},
    )

    can_lipsync = (
        capture_mode != "photo"
        and video_file_id is None
        and bool(_did_api_key())
        and bool(doctor.get("photo_file_id"))
        and bool(doctor.get("lipsync_consent"))
    )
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
        "video_file_id": video_file_id,
        "video_mime": video_mime,
        "video_status": "ready" if video_file_id else ("processing" if can_lipsync else "fallback"),
        "lipsync_provider": ("local" if local else "camera") if video_file_id else ("d-id" if can_lipsync else None),
        "video_error": None,
        "published": published,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    db.walkthroughs.replace_one({"case_id": case_id, "eye": timeline["eye"]}, record, upsert=True)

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
    raw_docs = [_recover_stale_lipsync(db, d) for d in db.walkthroughs.find({"case_id": case_id})]
    docs = _sorted_walkthroughs([d for d in raw_docs if d])
    if not docs:
        return jsonify({"walkthrough": None, "walkthroughs": [], "lipsync_configured": bool(_did_api_key())})
    doctor_cache: dict[int, dict | None] = {}
    serialized: list[dict] = []
    for d in docs:
        did = d.get("doctor_id")
        if did not in doctor_cache:
            found_doc = db.users.find_one({"id": did}, {"password": 0})
            doctor_cache[did] = doc_to_dict(found_doc) if found_doc else None
        serialized.append(_serialize_walkthrough(
            doc_to_dict(d),
            doctor_cache[did],
            media_base=f"/api/doc/cases/{case_id}/walkthrough/media",
            photo_url="/api/doc/profile/photo",
        ))
    req_eye = request.args.get("eye", "").strip().lower()
    selected = next((item for item in serialized if item and item["eye"] == req_eye), None) if req_eye else serialized[0]
    return jsonify({
        "walkthrough": selected,
        "walkthroughs": serialized,
        "lipsync_configured": bool(_did_api_key()),
    })


@bp.post("/api/doc/cases/<case_id>/walkthrough/retry-lipsync")
@role_required("doctor", limit=6)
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
    if doc["doctor_id"] != doctor["id"]:
        return jsonify({"error": "Only the recording doctor can animate this explanation."}), 403
    if doc.get("video_file_id") or doc.get("video_status") == "processing":
        return jsonify({"error": "This walkthrough already has a video or is rendering."}), 400
    if not _did_api_key():
        return jsonify({"error": "D_ID_API_KEY is not configured on the server."}), 503
    if not doctor.get("photo_file_id"):
        return jsonify({"error": "Upload a front-facing doctor profile photo first."}), 400
    if not doctor.get("lipsync_consent"):
        return jsonify({"error": "Enable lip-sync animation consent in My profile first."}), 400

    updated = db.walkthroughs.update_one(
        {"id": doc["id"], "video_status": doc["video_status"], "video_file_id": None},
        {"$set": {"video_status": "processing", "lipsync_provider": "d-id", "video_error": None, "updated_at": _utc_iso()}},
    )
    if not updated.matched_count:
        return jsonify(error="Recording changed. Reopen it."), 409
    _start_lipsync_job(doc["id"], case_id, doctor["id"])
    doc["video_status"] = "processing"
    doc["lipsync_provider"] = "d-id"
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
    req_eye = request.args.get("eye", "").strip().lower()
    if req_eye:
        if req_eye not in ALLOWED_EYES:
            return jsonify({"error": "Invalid eye parameter."}), 400
        db.walkthroughs.delete_one({"case_id": case_id, "eye": req_eye})
    else:
        db.walkthroughs.delete_many({"case_id": case_id})
    return jsonify({"ok": True})


@bp.get("/api/doc/cases/<case_id>/walkthrough/media")
@role_required("doctor")
def doc_walkthrough_media(case_id: str):
    db = get_db()
    case = db.cases.find_one({"id": case_id})
    if not case or _case_doctor_id(case) != g.user["id"]:
        return jsonify({"error": "Forbidden"}), 403
    doc = _find_walkthrough_for_media(db, case_id, published_only=False)
    if not doc:
        return jsonify({"error": "Walkthrough not found."}), 404
    kind = request.args.get("kind", "audio")
    if kind not in ("audio", "video"):
        return jsonify(error="Invalid media kind."), 400
    file_id = doc.get("video_file_id") if kind == "video" else doc.get("audio_file_id")
    if not file_id:
        return jsonify({"error": f"Walkthrough {kind} not available."}), 404
    resp = _serve_gridfs_file(db, file_id)
    if not resp:
        return jsonify({"error": "Media file missing."}), 404
    return resp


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
    raw_docs = [
        _recover_stale_lipsync(db, d)
        for d in db.walkthroughs.find({"case_id": case_id, "published": True})
    ]
    docs = _sorted_walkthroughs([d for d in raw_docs if d])
    if not docs:
        return jsonify({"walkthrough": None, "walkthroughs": []})
    doctor_cache: dict[int, dict | None] = {}
    serialized: list[dict] = []
    for d in docs:
        did = d.get("doctor_id")
        if did not in doctor_cache:
            found_doc = db.users.find_one({"id": did}, {"password": 0})
            doctor_cache[did] = doc_to_dict(found_doc) if found_doc else None
        payload = _serialize_walkthrough(
            doc_to_dict(d),
            doctor_cache[did],
            media_base=f"/api/v1/patient/cases/{case_id}/walkthrough/media",
            photo_url=f"/api/v1/patient/cases/{case_id}/doctor-photo?version={d['id']}",
        )
        if payload:
            payload.pop("video_error", None)
            payload.pop("lipsync_configured", None)
            serialized.append(payload)
    req_eye = request.args.get("eye", "").strip().lower()
    selected = next((item for item in serialized if item["eye"] == req_eye), None) if req_eye else serialized[0]
    return jsonify({"walkthrough": selected, "walkthroughs": serialized})


@bp.get("/api/v1/patient/cases/<case_id>/walkthrough/media")
@role_required("patient")
def patient_walkthrough_media(case_id: str):
    patient_id = g.user["patient_id"]
    db = get_db()
    kind = request.args.get("kind", "audio")
    if kind not in ("audio", "video"):
        return jsonify({"error": "Invalid media kind."}), 400
    case = db.cases.find_one({
        "id": case_id,
        "patient_id": patient_id,
        "status": {"$in": ["Reviewed", "Referred"]},
    })
    if not case:
        return jsonify({"error": "Case not found."}), 404
    doc = _find_walkthrough_for_media(db, case_id, published_only=True)
    if not doc:
        return jsonify({"error": "Walkthrough not found."}), 404
    file_id = doc.get("video_file_id") if kind == "video" else doc.get("audio_file_id")
    if not file_id:
        return jsonify({"error": f"Walkthrough {kind} not available."}), 404
    resp = _serve_gridfs_file(db, file_id)
    if not resp:
        return jsonify({"error": "Media file missing."}), 404
    return resp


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
    doc = _find_walkthrough_for_media(db, case_id, published_only=True)
    if not doc:
        return jsonify({"error": "Walkthrough not found."}), 404
    doctor = db.users.find_one({"id": doc["doctor_id"]})
    if not doctor or not doctor.get("photo_file_id"):
        return jsonify({"error": "Doctor photo unavailable."}), 404
    resp = _serve_gridfs_file(db, doctor["photo_file_id"])
    if not resp:
        return jsonify({"error": "Doctor photo not found."}), 404
    return resp
