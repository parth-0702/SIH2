"""Resolve patient UI configuration without deriving clinical care from AI output.

Pure ``resolve_documents`` is the test seam. ``resolve_patient_config`` only loads
the latest finalized case and related documents before calling it.
"""
import copy
import datetime as dt
import hashlib
import json

from config_schema import validate_config
from appointments import patient_appointment
from template_policy import approved, grade_settings
from db import get_db
from exercise_videos import videos_for_activities

SAFE_FALLBACK = {
    "schema_version": 1,
    "features": {"exercise": False, "meal_logging": True, "glucose_logging": True,
                 "hba1c_logging": True, "steps": True, "assistant": False, "reminders": False},
    "exercise": {"allowed_activities": [], "requires_doctor_clearance": True,
                 "max_session_seconds": None, "videos": {}, "review_needed": False},
    "monitoring": {"glucose_frequency": {"per_day": 0, "contexts": []},
                   "hba1c_interval_days": None, "steps_goal_source": "care_plan",
                   "steps_goal_default": None},
    "follow_up": {"interval_days": None, "reminder_lead_days": [],
                  "overdue_escalation_days": None},
    "alerts": {"urgency_level": "routine", "banner_key": "", "warning_sign_keys": []},
    "content": {"message_keys": []},
    "ui": {"tab_order": ["home", "eyes", "records", "activity", "profile"],
           "hidden_tabs": []},
}

PROFILE_DEFAULT = {"preferred_language": "en", "text_scale": 1.0,
                   "simplified_mode": False, "literacy_support": False,
                   "treatment_type": "unspecified"}


def _merge(target, overlay):
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _merge(target[key], value)
        else:
            target[key] = copy.deepcopy(value)


def resolve_documents(case=None, profile=None, global_template=None, grade_template=None,
                      profile_template=None, care_plan=None, demo_schedule=None):
    """Resolve fetched documents. Explicit false safety flags veto permissive flags.

    Fallback is a default, not a veto: otherwise its locked exercise flag would
    make doctor-confirmed clearance impossible. An explicit template denial does
    veto approval. Unvalidated and invalid templates never reach the patient.
    """
    config = copy.deepcopy(SAFE_FALLBACK)
    provenance = {key: {"layer": "safe_fallback", "id": None, "version": 1}
                  for key in config if key != "schema_version"}
    explicit_denials = set()
    layers = (("global_template", global_template), ("grade_template", grade_template),
              ("profile_template", profile_template))
    for name, template in layers:
        example = name == "grade_template" and demo_schedule is not None and template is None
        if example:
            template = demo_schedule
            name = "demo_schedule"
        elif not approved(template):
            continue
        # Templates may shape navigation and deny features, but clinical advice
        # is only published after a doctor confirms it in the care plan.
        incoming = {key: value for key, value in template["config"].items()
                    if not example and key in ("schema_version", "features", "ui")}
        # Only reminder offsets may flow from a grade template. The date must
        # already exist on a finalized plan for the doctor's current grade.
        if (name in ("grade_template", "demo_schedule") and case and care_plan
                and case.get("status") in ("Reviewed", "Referred")
                and care_plan.get("status") not in ("draft", "pending")
                and care_plan.get("plan", {}).get("follow_up_date")
                and type(case.get("doctor_grade")) is int
                and case["doctor_grade"] == template.get("grade")
                and care_plan.get("review_snapshot", {}).get("doctor_grade", case["doctor_grade"]) == case["doctor_grade"]):
            leads = template["config"].get("follow_up", {}).get("reminder_lead_days")
            if leads:
                incoming["follow_up"] = {"reminder_lead_days": leads}
                incoming["features"] = {"reminders": True, **incoming.get("features", {})}
        explicit_denials.update(key for key, value in incoming.get("features", {}).items() if value is False)
        _merge(config, incoming)
        for key in incoming:
            if key != "schema_version":
                provenance[key] = {"layer": name, "id": template.get("id"),
                                   "version": template.get("version")}

    safe_profile = copy.deepcopy(PROFILE_DEFAULT)
    if profile:
        for key in PROFILE_DEFAULT:
            if key in profile:
                safe_profile[key] = profile[key]
    config["profile"] = safe_profile
    provenance["profile"] = {"layer": "patient_profile" if profile else "safe_fallback",
                             "id": profile.get("patient_id") if profile else None,
                             "version": profile.get("version") if profile else 1}

    plan = care_plan.get("plan", {}) if care_plan else {}
    confirmed = plan.get("config", {})
    if confirmed and not validate_config(confirmed):
        explicit_denials.update(key for key, value in confirmed.get("features", {}).items() if value is False)
        _merge(config, confirmed)
        for key in confirmed:
            if key != "schema_version":
                provenance[key] = {"layer": "doctor_plan", "id": care_plan.get("case_id"),
                                   "version": care_plan.get("version")}

    # A changed assessment or doctor grade invalidates the prior clearance until
    # the doctor finalizes a new plan against that information.
    review_needed = bool(case and care_plan and (
        ((bool(case.get("exercise_context")) or bool(care_plan.get("exercise_assessment"))) and
         case.get("exercise_context") != care_plan.get("exercise_assessment")) or
        ("review_snapshot" in care_plan and
         case.get("doctor_grade") != care_plan["review_snapshot"].get("doctor_grade"))))
    doctor_approved = plan.get("activity_clearance") == "approved" and not review_needed
    # A grade template never establishes a patient-specific step target.
    config["monitoring"]["steps_goal_source"] = "care_plan"
    config["monitoring"]["steps_goal_default"] = None
    doctor_activities = [item for item in plan.get("approved_activities", []) if isinstance(item, str)]
    template_activities = config["exercise"].get("allowed_activities", [])
    if template_activities:
        allowed = [item for item in doctor_activities if item in template_activities]
    else:
        allowed = doctor_activities
    config["exercise"]["allowed_activities"] = allowed if doctor_approved else []
    config["features"]["exercise"] = bool(doctor_approved and allowed and "exercise" not in explicit_denials)
    config["exercise"]["review_needed"] = review_needed
    config["exercise"]["videos"] = videos_for_activities(config["exercise"]["allowed_activities"]) if config["features"]["exercise"] else {}
    if not doctor_approved or "exercise" in explicit_denials:
        provenance["exercise"] = {"layer": "doctor_plan" if not doctor_approved else "template_denial",
                                  "id": care_plan.get("case_id") if care_plan else None,
                                  "version": care_plan.get("version") if care_plan else None}
    for key in explicit_denials:
        config["features"][key] = False

    # These values are clinician-authored and remain separate from template UI hints.
    config["doctor_plan"] = {key: copy.deepcopy(plan.get(key)) for key in (
        "activity_clearance", "activity_restrictions", "step_goal", "follow_up_date",
        "follow_up_interval", "glucose_instructions", "glucose_targets",
        "nutrition_guidance", "prescription", "medication_schedule") if key in plan}
    appointment = patient_appointment(case, care_plan)
    if appointment:
        config["doctor_plan"]["follow_up_date"] = appointment["date"]
    provenance["doctor_plan"] = {"layer": "doctor_plan" if care_plan else "none",
                                  "id": care_plan.get("case_id") if care_plan else None,
                                  "version": care_plan.get("version") if care_plan else None}
    canonical = json.dumps({"config": config, "provenance": provenance,
                            "case_id": case.get("id") if case else None},
                           sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {"config": config, "provenance": provenance,
            "config_version": hashlib.sha256(canonical.encode()).hexdigest()[:24],
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat()}


def resolve_patient_config(patient_id, case=None, db=None):
    database = db if db is not None else get_db()
    if case is None:
        case = database.cases.find_one({"patient_id": patient_id,
             "status": {"$in": ["Reviewed", "Referred"]}}, sort=[("submitted_at", -1)])
    elif case.get("patient_id") != patient_id or case.get("status") not in ("Reviewed", "Referred"):
        case = None
    profile = database.patient_profiles.find_one({"patient_id": patient_id})
    plan = database.care_plans.find_one({"case_id": case["id"]}, sort=[("version", -1)]) if case else None
    # Finalization writes approved_at. Legacy plans without that field remain
    # readable; an explicitly unfinalized record must never grant access.
    if plan and plan.get("status") in ("draft", "pending"):
        plan = None
    grade = case.get("doctor_grade") if case else None
    grade_template = grade_settings(database, grade)
    demo_schedule = None
    if grade_template and grade_template.get("demo_only"):
        demo_schedule, grade_template = grade_template, None
    global_template = database.care_templates.find_one({"scope": "global", "status": "active"})
    tag = profile.get("treatment_type") if profile else None
    profile_template = database.care_templates.find_one({"scope": "profile", "profile_tag": tag,
        "status": "active"}) if tag and tag != "unspecified" else None
    return resolve_documents(case, profile, global_template, grade_template, profile_template, plan, demo_schedule)
