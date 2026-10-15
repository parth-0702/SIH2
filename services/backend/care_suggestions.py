"""Versioned, retrieval-based clinician drafts. No patient-specific targets are inferred."""
from copy import deepcopy

SOURCES = [
    {"id": "ada-activity-2026", "title": "ADA Standards of Care 2026, Section 5: Physical Activity", "version_date": "2026-01-01", "url": "https://diabetesjournals.org/care/article/49/Supplement_1/S89/163932", "reviewed_at": "2026-10-15"},
    {"id": "ada-plate-2025", "title": "ADA Diabetes Plate flyer", "version_date": "2025-07-01", "url": "https://diabetes.org/sites/default/files/2025-07/Nutrition_DFH_Diabetes-Plate-Flyer.pdf", "reviewed_at": "2026-10-15"},
    {"id": "who-activity-2020", "title": "WHO physical activity and sedentary behaviour guidelines", "version_date": "2020-11-25", "url": "https://www.who.int/publications-detail-redirect/9789240015128", "reviewed_at": "2026-10-15"},
]
COLLECTION_VERSION = "2026-10-15.1"
REVIEW_DUE = "2027-01-15"
REQUIRED_CONTEXT = ("patient_age", "clinician_confirmed_diagnosis", "current_medications", "activity_limitations", "baseline_activity", "recent_measurements")


def missing_context(case, context=None):
    available = {**case, **(context or {})}
    return [key for key in REQUIRED_CONTEXT if not available.get(key)]


def options_for(case, context=None):
    """Only educational and assessment wording is suggested without verified context."""
    context = context or {}
    missing = missing_context(case, context)
    available = {key: value for key, value in {
        "patient_age": case.get("patient_age"),
        "self_reported_diabetes_duration_years": case.get("diabetes_duration"),
        "recent_measurements": context.get("recent_measurements"),
        "previous_approved_plan_version": context.get("previous_approved_plan_version"),
    }.items() if value is not None}
    common = {
        "clinical_findings": "Review the retinal findings and confirm the diagnosis independently.",
        "follow_up_interval": "Set a patient-specific follow-up interval after clinical assessment.",
        "referral_instructions": "Decide whether referral is needed after reviewing symptoms and examination.",
        "activity_clearance": "none",
        "activity_restrictions": "Insufficient information for exercise clearance; clinician to assess contraindications.",
        "approved_activities": [],
        "glucose_instructions": "Set monitoring frequency and targets only after reviewing diagnosis, medicines and readings.",
        "precautions": "Contact the care team about new symptoms or concerns; seek urgent care for emergencies.",
        "prescription": "",
        "medication_schedule": "",
        "nutrition_guidance": "Discuss a food plan that fits the patient's diagnosis, medicines, preferences and access to food.",
    }
    variants = [
        ("assessment", "Clinical assessment first", "Document diagnosis, medicines, measurements and limitations before setting activity, step or glucose targets.", ["ada-activity-2026"]),
        ("nutrition", "Nutrition conversation", "Discuss the ADA plate framework as general education; individualize with the care team.", ["ada-plate-2025"]),
        ("activity", "Activity conversation", "Review baseline activity, foot/eye complications, medicines and hypoglycemia risk before prescribing activity.", ["ada-activity-2026", "who-activity-2020"]),
    ]
    result = []
    for option_id, title, emphasis, source_ids in variants:
        plan = deepcopy(common)
        if option_id == "assessment":
            plan["clinical_findings"] += " " + emphasis
        elif option_id == "nutrition":
            plan["nutrition_guidance"] += " " + emphasis
        else:
            plan["activity_restrictions"] += " " + emphasis
        result.append({"id": option_id, "title": title, "plan": plan,
                       "sources": [s for s in SOURCES if s["id"] in source_ids],
                       "available_context": available,
                       "missing_information": missing,
                       "safety_status": "insufficient information" if missing else "clinician review required"})
    return result


def selection_record(case, option_id, final_plan, context=None):
    options = {option["id"]: option for option in options_for(case, context)}
    if option_id not in options:
        raise ValueError("Select a current care-plan option")
    option = options[option_id]
    edits = {key: {"suggested": value, "approved": final_plan.get(key)}
             for key, value in option["plan"].items() if final_plan.get(key) != value}
    edits.update({key: {"suggested": None, "approved": value}
                  for key, value in final_plan.items() if key not in option["plan"]})
    return {"option_id": option_id, "collection_version": COLLECTION_VERSION,
            "sources": option["sources"], "missing_information": option["missing_information"],
            "edits": edits}
