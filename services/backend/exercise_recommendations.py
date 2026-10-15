"""Conservative doctor-facing exercise candidates, not an exercise prescription.

Age changes ordering, never grants clearance. Structured assessment gates selection;
the final doctor review is still the only publication step. These matching rules are
Netra-Screen product policy, informed by the cited guidance, not validated protocols.
"""
from copy import deepcopy

FACTORS = {
    "baseline_activity": ("unknown", "sedentary", "light", "active"),
    "mobility": ("unknown", "independent", "reduced"),
    "fall_risk": ("unknown", "assessed_low", "high"),
    "foot_status": ("unknown", "assessed_no_ulcer", "neuropathy", "active_ulcer"),
    "cardiovascular_status": ("unknown", "assessed_stable", "unstable"),
    "renal_status": ("unknown", "assessed_stable", "specialist_review_needed"),
    "blood_pressure_status": ("unknown", "assessed_controlled", "uncontrolled"),
    "hypoglycemia_risk": ("unknown", "assessed_low", "medication_related", "recent_severe"),
    "retinal_status": ("unknown", "assessed_stable", "active_symptoms", "recent_procedure"),
}
DEFAULT_CONTEXT = {key: "unknown" for key in FACTORS}
SOURCES = [
    {"id": "ada-exercise-2016", "title": "ADA exercise position statement — complications and precautions",
     "url": "https://doi.org/10.2337/dc16-1728"},
    {"id": "who-activity-2020", "title": "WHO physical activity guidelines — ability, chronic conditions and balance",
     "url": "https://www.who.int/publications/i/item/9789240015128"},
]
CATALOG = [
    {"id": "walking", "name": "walking", "title": "Gentle walking", "category": "Low-impact movement",
     "description": "Level surface at an individually assessed pace, with suitable footwear.",
     "standing": True, "foot_loading": True},
    {"id": "seated", "name": "seated exercise", "title": "Supported seated movement", "category": "Seated movement",
     "description": "Gentle comfortable-range movement in a stable chair; avoid straining or breath-holding.",
     "standing": False, "foot_loading": False},
    {"id": "chair-stand", "name": "chair stand", "title": "Supported chair stands", "category": "Functional movement",
     "description": "Only after assessing transfers, joint tolerance and fall risk. A stable chair and suitable support are required.",
     "standing": True, "foot_loading": True},
    {"id": "balance", "name": "gentle balance", "title": "Supported balance practice", "category": "Balance and function",
     "description": "Clinician-assessed, supervised support as needed; no unsupported single-leg tasks or head-down positions.",
     "standing": True, "foot_loading": True},
    {"id": "cycle", "name": "stationary cycling", "title": "Low-resistance stationary cycling", "category": "Low-impact movement",
     "description": "Assess safe mounting, seated balance and foot tolerance; no vigorous intervals or straining.",
     "standing": False, "foot_loading": True},
]


def validate_exercise_context(value):
    if not isinstance(value, dict) or set(value) - set(FACTORS):
        raise ValueError("exercise_context must contain only the supported assessment fields")
    result = dict(DEFAULT_CONTEXT)
    for key, item in value.items():
        if not isinstance(item, str) or item not in FACTORS[key]:
            raise ValueError(f"Invalid exercise assessment: {key}")
        result[key] = item
    return result


def exercise_options(case, context=None):
    # Imported locally to keep the existing RAG module independent of this catalog.
    from care_rag import effective_grade
    assessment = validate_exercise_context(context if context is not None else case.get("exercise_context", {}))
    age = case.get("patient_age")
    valid_age = type(age) in (int, float) and 0 < age <= 120
    grade = effective_grade(case)
    missing = [key for key, value in assessment.items() if value == "unknown"]
    if not valid_age:
        missing.append("patient_age")
    if grade is None:
        missing.append("retinal_grade")
    holds = []
    if valid_age and age < 18:
        holds.append("An individualized pediatric assessment is required; this adult catalog must not be used.")
    for key, value, message in (
        ("cardiovascular_status", "unstable", "Unstable cardiovascular status: defer exercise selection for clinical assessment."),
        ("blood_pressure_status", "uncontrolled", "Uncontrolled blood pressure: defer selection until the clinician has assessed and managed it."),
        ("renal_status", "specialist_review_needed", "Kidney status requires specialist review before selecting activities."),
        ("hypoglycemia_risk", "recent_severe", "Recent severe hypoglycemia requires assessment before selecting exercise."),
        ("retinal_status", "active_symptoms", "Active visual symptoms require eye assessment before exercise selection."),
        ("retinal_status", "recent_procedure", "Recent retinal treatment requires procedure-specific ophthalmology advice."),
        ("foot_status", "active_ulcer", "An active foot ulcer requires a foot-care plan before activity selection."),
    ):
        if assessment[key] == value:
            holds.append(message)
    warnings = []
    if grade is None or grade >= 2:
        warnings.append("No heavy lifting, Valsalva strain, head-down inversions or high-impact activity under the conservative retinal safety policy.")
    if assessment["hypoglycemia_risk"] == "medication_related":
        warnings.append("Review insulin or other hypoglycemia-causing medicines and document an individualized glucose safety plan. No dose changes are suggested.")
    if assessment["foot_status"] == "neuropathy":
        warnings.append("Neuropathy needs footwear, sensation and foot-loading assessment; foot-loading activities are withheld by this conservative catalog.")
    if assessment["fall_risk"] == "high":
        warnings.append("High fall risk: prioritize supported seated movement and obtain an individualized supervised plan for standing or cycling.")
    options = []
    for item in CATALOG:
        reasons = []
        barriers = list(holds)
        if grade is not None and grade >= 3 and item["id"] not in ("seated", "walking"):
            barriers.append("Grade 3–4: this conservative catalog withholds this activity pending a separate specialist-led activity plan.")
        if assessment["mobility"] == "reduced" and item["standing"]:
            barriers.append("Reduced mobility: a physiotherapy/transfer assessment is needed before standing activity.")
        if assessment["fall_risk"] == "high" and item["id"] != "seated":
            barriers.append("High fall risk: this activity needs a separately assessed supervised plan.")
        if assessment["foot_status"] == "neuropathy" and item["foot_loading"]:
            barriers.append("Foot-loading activity is withheld pending neuropathy-specific assessment.")
        if valid_age and age >= 65:
            reasons.append("Age 65+: prioritize functional ability, support and fall prevention rather than intensity.")
        elif valid_age and age >= 18:
            reasons.append("Adult activity candidate; intensity must follow clinical assessment and functional ability.")
        if assessment["baseline_activity"] == "sedentary":
            reasons.append("Sedentary baseline: consider a gradual start; no duration or step target is inferred.")
        if grade is not None and grade >= 2:
            reasons.append(f"Grade {grade}: low-impact, no-strain candidate only after retinal assessment.")
        reasons.append(item["description"])
        status = "withheld" if barriers else "needs_assessment" if missing else "candidate"
        options.append({key: deepcopy(item[key]) for key in ("id", "name", "title", "category")} | {
            "status": status, "selectable": status == "candidate", "reasons": reasons,
            "barriers": barriers, "missing_assessments": missing,
            "source_ids": [source["id"] for source in SOURCES]})
    preferred = ["seated", "chair-stand", "balance", "walking", "cycle"] if (
        valid_age and age >= 65 or assessment["mobility"] == "reduced" or assessment["fall_risk"] == "high"
    ) else ["walking", "cycle", "seated", "chair-stand", "balance"]
    options.sort(key=lambda item: (not item["selectable"], preferred.index(item["id"])))
    return {"age": age if valid_age else None, "effective_grade": grade, "assessment": assessment,
        "options": options, "missing_information": missing, "hold_reasons": holds, "warnings": warnings,
        "sources": SOURCES, "policy_version": "exercise-candidates-2026-10-15.1", "draft_only": True,
        "notice": "Candidates for doctor review, not automatic clearance. Document the assessments to enable selection; set activity clearance and approve the final plan separately."}


def validate_exercise_selection(case, plan, context):
    """Prevent stale/tampered picker selections from becoming an approved plan."""
    recommendations = exercise_options(case, context)
    if plan.get("activity_clearance") not in ("approved", "limited"):
        return
    approved = plan.get("approved_activities", [])
    allowed = {item["name"] for item in recommendations["options"] if item["selectable"]}
    if not approved or any(item.strip().lower() not in allowed for item in approved):
        raise ValueError("Exercise selection requires a completed assessment and eligible activities for this patient's current age, grade and risk factors")
    if context.get("hypoglycemia_risk") == "medication_related" and not plan.get("glucose_instructions", "").strip():
        raise ValueError("Document a clinician-authored glucose safety plan for medication-related hypoglycemia risk")
