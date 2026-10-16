"""Versioned configuration, patient profile, and clinician adherence routes."""
import datetime as dt
import hashlib
import json

from flask import Blueprint, g, jsonify, make_response, request

from auth import role_required
from config_resolver import resolve_patient_config
from db import doc_to_dict, get_db
from patient_api import patient_entry_summary

bp = Blueprint("patient_config", __name__, url_prefix="/api/v1")
_patient_fields = {"preferred_language", "text_scale", "simplified_mode"}
_treatment_types = {"unspecified", "insulin", "oral", "diet_only"}


def _stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _error(message, status=400, fields=None):
    body = {"error": message}
    if fields:
        body["fields"] = fields
    return jsonify(body), status


def _audit(db, action, target_type, target_id, before, after):
    db.config_audit.insert_one({"actor_id": g.user["id"], "role": g.user["role"],
        "action": action, "target_type": target_type, "target_id": target_id,
        "before": before, "after": after, "created_at": _stamp()})


def _profile_errors(data, patient_edit=False):
    errors = {}
    allowed = _patient_fields if patient_edit else {"treatment_type", "literacy_support"}
    for key in set(data) - allowed:
        errors[key] = ["This field cannot be changed by this role"]
    if "preferred_language" in data and data["preferred_language"] not in ("en", "hi", "gu"):
        errors["preferred_language"] = ["Choose en, hi, or gu"]
    if "text_scale" in data and (type(data["text_scale"]) not in (int, float) or
                                 not 0.8 <= data["text_scale"] <= 1.8):
        errors["text_scale"] = ["Must be between 0.8 and 1.8"]
    if "simplified_mode" in data and type(data["simplified_mode"]) is not bool:
        errors["simplified_mode"] = ["Must be true or false"]
    if "literacy_support" in data and type(data["literacy_support"]) is not bool:
        errors["literacy_support"] = ["Must be true or false"]
    if "treatment_type" in data and (not isinstance(data["treatment_type"], str) or
                                     data["treatment_type"] not in _treatment_types):
        errors["treatment_type"] = ["Invalid treatment type"]
    return errors


def _save_profile(db, patient_id, updates):
    old = db.patient_profiles.find_one({"patient_id": patient_id}, {"_id": 0})
    previous = {key: old.get(key) for key in updates} if old else None
    db.patient_profiles.update_one({"patient_id": patient_id},
        {"$setOnInsert": {"patient_id": patient_id, "caregiver_ids": []},
         "$set": {**updates, "updated_by": g.user["id"], "updated_at": _stamp()},
         "$push": {"history": {"changed_at": _stamp(), "actor_id": g.user["id"],
                                "before": previous, "after": updates}}}, upsert=True)
    saved = db.patient_profiles.find_one({"patient_id": patient_id})
    _audit(db, "update_profile", "patient_profile", patient_id, previous, updates)
    return doc_to_dict(saved)


@bp.get("/patient/config")
@role_required("patient")
def patient_config():
    db = get_db()
    patient_id = g.user["patient_id"]
    result = resolve_patient_config(patient_id, db=db)
    db.patient_audit.insert_one({"patient_id": patient_id, "actor_id": g.user["id"],
        "kind": "read_config", "target": result["config_version"], "created_at": _stamp()})
    etag = '"' + result["config_version"] + '"'
    if request.headers.get("If-None-Match") == etag:
        response = make_response("", 304)
    else:
        response = make_response(jsonify(result))
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.put("/patient/profile")
@role_required("patient")
def patient_profile():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error("JSON object required")
    errors = _profile_errors(data, patient_edit=True)
    if errors:
        return _error("Profile update denied", 403 if set(data) - _patient_fields else 422, errors)
    return jsonify(_save_profile(get_db(), g.user["patient_id"], data))


@bp.get("/patient/catalog")
@role_required("patient")
def patient_catalog():
    language = request.args.get("language", "en")
    if language not in ("en", "hi", "gu"):
        return _error("Unsupported language", 422)
    db = get_db()
    rows = list(db.message_catalog.find({"language": language, "needs_review": False}).sort("version", -1))
    english = list(db.message_catalog.find({"language": "en", "needs_review": False}).sort("version", -1))
    messages = {}
    for row in english:
        messages.setdefault(row["key"], row["text"])
    localized = {}
    for row in rows:
        localized.setdefault(row["key"], row["text"])
    messages.update(localized)
    raw = json.dumps(messages, sort_keys=True, ensure_ascii=False)
    db.patient_audit.insert_one({"patient_id": g.user["patient_id"], "actor_id": g.user["id"],
        "kind": "read_catalog", "target": language, "created_at": _stamp()})
    response = jsonify({"language": language, "messages": messages,
                        "catalog_version": hashlib.sha256(raw.encode()).hexdigest()[:24],
                        "fallback_language": "en" if language != "en" else None})
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/doctor/templates/preview")
@role_required("doctor")
def doctor_template_preview():
    try:
        grade = int(request.args["grade"])
    except (KeyError, TypeError, ValueError):
        return _error("grade must be 0-4", 422)
    if grade not in range(5):
        return _error("grade must be 0-4", 422)
    db = get_db()
    # Only active + clinically validated templates may prefill the doctor form.
    # Unvalidated actives (ops mistake) and draft seeds must not look like usable content.
    template = db.care_templates.find_one({
        "scope": "grade", "grade": grade, "status": "active", "clinically_validated": True,
    })
    if template:
        return jsonify({
            "template": doc_to_dict(template),
            "clinically_validated": True,
            "notice": None,
        })
    return jsonify({
        "template": None,
        "clinically_validated": False,
        "notice": (
            "No clinically validated care-plan template for this grade yet. "
            "Use Draft with Clinical RAG or enter the plan manually."
        ),
    })


def _assigned_case(db, patient_id):
    return db.cases.find_one({"patient_id": patient_id, "assigned_doctor_id": g.user["id"],
        "status": {"$in": ["Reviewed", "Referred"]}}, sort=[("submitted_at", -1)])


@bp.put("/doctor/patients/<patient_id>/profile")
@role_required("doctor")
def doctor_profile(patient_id):
    db = get_db()
    if not _assigned_case(db, patient_id):
        return _error("Not found", 404)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error("JSON object required")
    errors = _profile_errors(data)
    if errors:
        return _error("Invalid profile", 422, errors)
    return jsonify(_save_profile(db, patient_id, data))


@bp.get("/doctor/patients/<patient_id>/summary")
@role_required("doctor")
def doctor_patient_summary(patient_id):
    db = get_db()
    case = _assigned_case(db, patient_id)
    if not case:
        return _error("Not found", 404)
    return _clinician_summary(db, patient_id, case, "doctor_read_summary")


def _clinician_summary(db, patient_id, case, audit_kind):
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)).isoformat()
    observations = patient_entry_summary(db, patient_id, since=since, limit=30)
    user = db.users.find_one({"patient_id": patient_id, "role": "patient"})
    latest = db.patient_entries.find_one({"patient_id": patient_id}, sort=[("updated_at", -1)])
    plan = db.care_plans.find_one({"case_id": case["id"]}, sort=[("version", -1)])
    db.patient_audit.insert_one({"patient_id": patient_id, "actor_id": g.user["id"],
        "kind": audit_kind, "target": case["id"], "created_at": _stamp()})
    return jsonify({"patient_id": patient_id, "case_id": case["id"],
        "activation_state": "activated" if user and user.get("activated_at") else "not_activated",
        "last_sync_at": latest.get("updated_at") if latest else None,
        "doctor_decision": {"final_grade": case.get("doctor_grade"),
            "reviewed_at": case.get("reviewed_at"), "plan_version": plan.get("version") if plan else None,
            "follow_up_date": plan.get("plan", {}).get("follow_up_date") if plan else None},
        "patient_entered_observations": observations})


@bp.get("/health-worker/patients/<patient_id>/summary")
@role_required("health_worker")
def health_worker_patient_summary(patient_id):
    db = get_db()
    case = db.cases.find_one({"patient_id": patient_id, "health_worker_id": g.user["id"],
        "status": {"$in": ["Reviewed", "Referred"]}}, sort=[("submitted_at", -1)])
    if not case:
        return _error("Not found", 404)
    return _clinician_summary(db, patient_id, case, "health_worker_read_summary")
