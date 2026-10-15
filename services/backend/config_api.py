"""Versioned configuration, patient profile, and clinician adherence routes."""
import datetime as dt
import hashlib
import json
import threading
import uuid

from flask import Blueprint, g, jsonify, make_response, request
from pymongo.errors import DuplicateKeyError

from auth import role_required
from config_resolver import resolve_documents, resolve_patient_config
from config_schema import validate_template
from db import doc_to_dict, get_db
from patient_api import patient_entry_summary

bp = Blueprint("patient_config", __name__, url_prefix="/api/v1")
_activation_lock = threading.RLock()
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


def _page():
    try:
        limit = int(request.args.get("limit", 30))
        offset = int(request.args.get("offset", 0))
    except (TypeError, ValueError):
        raise ValueError("limit and offset must be integers")
    if not 1 <= limit <= 100 or not 0 <= offset <= 100000:
        raise ValueError("Invalid limit or offset")
    return limit, offset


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


@bp.get("/admin/templates")
@role_required("admin")
def list_templates():
    try:
        limit, offset = _page()
    except ValueError as exc:
        return _error(str(exc), 422)
    db = get_db()
    rows = [doc_to_dict(row) for row in db.care_templates.find().sort([("key", 1), ("version", -1)])
            .skip(offset).limit(limit)]
    return jsonify({"templates": rows})


@bp.post("/admin/templates/validate-draft")
@role_required("admin")
def validate_draft_preview():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error("JSON object required", 422)
    candidate = {"key": data.get("key"), "scope": data.get("scope"),
                 "grade": data.get("grade"), "profile_tag": data.get("profile_tag"),
                 "clinically_validated": False, "source": "", "config": data.get("config")}
    errors = validate_template(candidate)
    return jsonify({"valid": not errors, "fields": errors})


@bp.post("/admin/templates")
@role_required("admin")
def create_template():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error("JSON object required")
    allowed = {"key", "scope", "grade", "profile_tag", "config"}
    unknown = set(data) - allowed
    candidate = {**{key: data.get(key) for key in allowed}, "version": 1, "status": "draft",
                 "clinically_validated": False, "source": ""}
    errors = validate_template(candidate)
    if unknown:
        errors["template"] = ["Unknown fields: " + ", ".join(sorted(unknown))]
    if errors:
        return _error("Invalid template", 422, errors)
    db = get_db()
    if db.care_templates.find_one({"key": candidate["key"]}):
        return _error("Template key already exists", 409)
    item = {**candidate, "id": str(uuid.uuid4()), "created_by": g.user["id"],
            "created_at": _stamp(), "validated_by": None, "validated_at": None}
    try:
        db.care_templates.insert_one(item)
    except DuplicateKeyError:
        return _error("Template key already exists", 409)
    _audit(db, "create_draft", "care_template", item["id"], None, {"key": item["key"], "version": 1})
    return jsonify(doc_to_dict(item)), 201


@bp.put("/admin/templates/<key>")
@role_required("admin")
def revise_template(key):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != {"config"}:
        return _error("Send only a config object", 422)
    db = get_db()
    current = db.care_templates.find_one({"key": key}, sort=[("version", -1)])
    if not current:
        return _error("Not found", 404)
    candidate = {**current, "config": data["config"], "clinically_validated": False,
                 "source": "", "status": "draft"}
    errors = validate_template(candidate)
    if errors:
        return _error("Invalid template", 422, errors)
    item = {**{field: value for field, value in candidate.items() if field != "_id"},
            "id": str(uuid.uuid4()), "version": current["version"] + 1,
            "validated_by": None, "validated_at": None,
            "created_by": g.user["id"], "created_at": _stamp()}
    try:
        db.care_templates.insert_one(item)
    except DuplicateKeyError:
        return _error("A newer version was created; refresh", 409)
    _audit(db, "create_revision", "care_template", item["id"],
           {"version": current["version"]}, {"version": item["version"], "status": "draft"})
    return jsonify(doc_to_dict(item)), 201


@bp.post("/admin/templates/<key>/<int:version>/validate")
@role_required("admin")
def validate_template_route(key, version):
    data = request.get_json(silent=True) or {}
    source = data.get("source") if isinstance(data, dict) else None
    if not isinstance(source, str) or not source.strip() or len(source) > 2000:
        return _error("A non-empty validation source is required", 422, {"source": ["Required, up to 2000 characters"]})
    db = get_db()
    query = {"key": key, "version": version}
    old = db.care_templates.find_one(query)
    if not old:
        return _error("Not found", 404)
    if validate_template(old):
        return _error("Template config is invalid", 422, validate_template(old))
    db.care_templates.update_one(query, {"$set": {"clinically_validated": True,
        "validated_by": g.user["id"], "validated_at": _stamp(), "source": source.strip()}})
    _audit(db, "validate", "care_template", old["id"],
           {"clinically_validated": old.get("clinically_validated", False)},
           {"clinically_validated": True, "source": source.strip()})
    return jsonify(doc_to_dict(db.care_templates.find_one(query)))


@bp.post("/admin/templates/<key>/<int:version>/activate")
@role_required("admin")
def activate_template(key, version):
    db = get_db()
    query = {"key": key, "version": version}
    target = db.care_templates.find_one(query)
    if not target:
        return _error("Not found", 404)
    if target["status"] == "active":
        return jsonify(doc_to_dict(target))
    if target["status"] != "draft":
        return _error("Only drafts can be activated", 409)
    if target.get("clinically_validated") is not True:
        return _error("Validate the template clinically before activating", 409)
    with _activation_lock:
        current = db.care_templates.find_one({"key": key, "status": "active"})
        # Atlas uses a transaction; mongomock has no session support, so the
        # process lock and rollback retain the same behavior in isolated tests.
        try:
            session = db.client.start_session()
        except (AttributeError, NotImplementedError):
            session = None
        if session is not None:
            with session:
                with session.start_transaction():
                    db.care_templates.update_many({"key": key, "status": "active"},
                        {"$set": {"status": "retired"}}, session=session)
                    db.care_templates.update_one({**query, "status": "draft"},
                        {"$set": {"status": "active"}}, session=session)
        else:
            db.care_templates.update_many({"key": key, "status": "active"}, {"$set": {"status": "retired"}})
            try:
                db.care_templates.update_one({**query, "status": "draft"}, {"$set": {"status": "active"}})
            except Exception:
                if current:
                    db.care_templates.update_one({"_id": current["_id"]}, {"$set": {"status": "active"}})
                raise
    _audit(db, "activate", "care_template", target["id"],
           {"active_version": current.get("version") if current else None},
           {"active_version": version})
    return jsonify(doc_to_dict(db.care_templates.find_one(query)))


@bp.get("/admin/config-audit")
@role_required("admin")
def config_audit():
    try:
        limit, offset = _page()
    except ValueError as exc:
        return _error(str(exc), 422)
    rows = [doc_to_dict(row) for row in get_db().config_audit.find().sort("created_at", -1)
            .skip(offset).limit(limit)]
    return jsonify({"events": rows})


@bp.get("/admin/catalog")
@role_required("admin")
def admin_catalog():
    rows = [doc_to_dict(row) for row in get_db().message_catalog.find().sort(
        [("language", 1), ("key", 1), ("version", -1)]).limit(300)]
    return jsonify({"messages": rows})


@bp.put("/admin/catalog/<language>/<key>")
@role_required("admin")
def revise_catalog(language, key):
    if language not in ("en", "hi", "gu") or not key or len(key) > 100:
        return _error("Invalid language or message key", 422)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != {"text", "needs_review", "source"}:
        return _error("Send text, needs_review, and source", 422)
    if not isinstance(data["text"], str) or not 1 <= len(data["text"]) <= 2000:
        return _error("Message text is required", 422, {"text": ["Use 1-2000 characters"]})
    if type(data["needs_review"]) is not bool or not isinstance(data["source"], str):
        return _error("Invalid review metadata", 422)
    if not data["needs_review"] and not data["source"].strip():
        return _error("A reviewed message requires a source", 422,
                      {"source": ["Enter the clinical or editorial review record"]})
    db = get_db()
    previous = db.message_catalog.find_one({"language": language, "key": key}, sort=[("version", -1)])
    item = {"language": language, "key": key, "version": previous["version"] + 1 if previous else 1,
            "text": data["text"], "needs_review": data["needs_review"],
            "source": data["source"].strip(), "created_by": g.user["id"], "created_at": _stamp()}
    db.message_catalog.insert_one(item)
    _audit(db, "revise_catalog", "message_catalog", f"{language}:{key}",
           {"version": previous["version"]} if previous else None,
           {"version": item["version"], "needs_review": item["needs_review"]})
    return jsonify(doc_to_dict(item)), 201


@bp.get("/admin/templates/preview-resolved")
@role_required("admin")
def admin_preview():
    try:
        grade = int(request.args.get("grade", ""))
    except ValueError:
        return _error("grade must be 0-4", 422)
    if grade not in range(5):
        return _error("grade must be 0-4", 422)
    treatment = request.args.get("treatment_type", "unspecified")
    if treatment not in _treatment_types:
        return _error("Invalid treatment type", 422)
    db = get_db()
    global_t = db.care_templates.find_one({"scope": "global", "status": "active"})
    grade_t = db.care_templates.find_one({"scope": "grade", "grade": grade, "status": "active"})
    profile_t = db.care_templates.find_one({"scope": "profile", "profile_tag": treatment,
        "status": "active"}) if treatment != "unspecified" else None
    return jsonify(resolve_documents({"id": "preview", "status": "Reviewed", "doctor_grade": grade},
        {"treatment_type": treatment}, global_t, grade_t, profile_t, None))
