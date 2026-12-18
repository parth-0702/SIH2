"""Deterministic, versioned exercise suggestion policy for doctor review.

DRAFT - pending clinician sign-off. reviewed_by is empty in exercise_policy.v1.json.

Safety status (Suggested / Use caution / Not recommended / Needs clinician decision)
comes ONLY from the policy table. RAG may attach passage IDs and optional rationale
text; policy always wins on conflict.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
from copy import deepcopy
from pathlib import Path

logger = logging.getLogger("netrascreen.exercise_policy")

POLICY_PATH = Path(__file__).with_name("exercise_policy.v1.json")
STATUSES = ("Suggested", "Use caution", "Not recommended", "Needs clinician decision")
_POLICY_CACHE = None

# Clinical findings / missing-information keys that should surface as gating flags.
CLINICAL_GATING_KEYS = (
    "clinician_confirmed_diagnosis",
    "current_medications",
    "baseline_activity",
    "renal_status",
    "cardiovascular_status",
    "foot_assessment",
    "clinician_verified_hba1c",
    "blood_pressure",
    "retinal_grade",
    "patient_age",
)


def load_policy(path: Path | None = None) -> dict:
    global _POLICY_CACHE
    target = path or POLICY_PATH
    if path is None and _POLICY_CACHE is not None:
        return deepcopy(_POLICY_CACHE)
    with open(target, encoding="utf-8") as handle:
        data = json.load(handle)
    if path is None:
        _POLICY_CACHE = deepcopy(data)
    return data


def policy_meta(policy: dict | None = None) -> dict:
    data = policy or load_policy()
    return {
        "policy_version": data["policy_version"],
        "reviewed_by": data.get("reviewed_by"),
        "header": data.get("header", "DRAFT - pending clinician sign-off"),
        "unsigned": not data.get("reviewed_by"),
    }


def _grade_key(grade) -> str:
    if grade is None:
        return "unknown"
    if isinstance(grade, int) and 0 <= grade <= 4:
        return str(grade)
    return "unknown"


def _doctor_confirmed(context: dict) -> bool:
    grade = context.get("doctor_grade")
    return isinstance(grade, int) and 0 <= grade <= 4


def _clamp_unconfirmed(status: str) -> str:
    """Doctor grade not confirmed: never Suggested."""
    if status == "Suggested":
        return "Needs clinician decision"
    return status


def _gating_flags(missing: list[str], assessment: dict | None) -> list[str]:
    flags = []
    for key in missing:
        if key in CLINICAL_GATING_KEYS or key.replace(" ", "_") in CLINICAL_GATING_KEYS:
            flags.append(f"Check before approving: {key.replace('_', ' ')}")
    assessment = assessment or {}
    for key, value, message in (
        ("cardiovascular_status", "unstable", "Check before approving: unstable cardiovascular status"),
        ("blood_pressure_status", "uncontrolled", "Check before approving: uncontrolled blood pressure"),
        ("renal_status", "specialist_review_needed", "Check before approving: kidney specialist review needed"),
        ("hypoglycemia_risk", "recent_severe", "Check before approving: recent severe hypoglycemia"),
        ("retinal_status", "active_symptoms", "Check before approving: active visual symptoms"),
        ("retinal_status", "recent_procedure", "Check before approving: recent retinal procedure"),
        ("foot_status", "active_ulcer", "Check before approving: active foot ulcer"),
    ):
        if assessment.get(key) == value:
            flags.append(message)
    # Deduplicate while preserving order
    seen = set()
    out = []
    for item in flags:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def suggest_exercises(plan_context: dict, policy: dict | None = None) -> list[dict]:
    """Pure function: deterministic exercise suggestions from the policy table.

    plan_context keys (all optional except effective_grade may be None):
      effective_grade, doctor_grade, missing_information (list), exercise_context (dict)
    """
    data = policy or load_policy()
    grade_key = _grade_key(plan_context.get("effective_grade"))
    matrix = data["matrix"].get(grade_key) or data["matrix"]["unknown"]
    confirmed = _doctor_confirmed(plan_context)
    missing = list(plan_context.get("missing_information") or [])
    assessment = plan_context.get("exercise_context") or {}
    gates = _gating_flags(missing, assessment)
    version = data["policy_version"]
    results = []
    for item in data["catalogue"]:
        cell = matrix.get(item["id"]) or {"status": "Needs clinician decision", "source": None}
        status = cell["status"]
        if status not in STATUSES:
            status = "Needs clinician decision"
        if not confirmed:
            status = _clamp_unconfirmed(status)
        reasons = [item["static_rationale"]]
        if cell.get("source"):
            reasons.append(f"Policy cell source: {cell['source']}")
        if not confirmed:
            reasons.append("Doctor grade not yet confirmed; Suggested status is withheld.")
        if gates:
            reasons.extend(gates)
        results.append({
            "exercise_id": item["id"],
            "name": item["name"],
            "title": item["title"],
            "category": item["category"],
            "intensity": item["intensity"],
            "app_trackable": bool(item.get("app_trackable")),
            "status": status,
            "reasons": reasons,
            "gating_flags": list(gates),
            "citations": [],
            "policy_source": cell.get("source"),
            "static_rationale": item["static_rationale"],
            "policy_version": version,
            # Explicitly no numeric prescription fields
        })
    return results


def _passage_section_id(passage: dict) -> str:
    if passage.get("section_id"):
        return str(passage["section_id"])
    meta = passage.get("metadata") if isinstance(passage.get("metadata"), dict) else {}
    return str(meta.get("section_id") or "")


def _match_passage_ids(wanted_prefixes: list[str], passages: list[dict]) -> list[str]:
    """Resolve policy source prefixes (e.g. ada-moderate-retina-0) to real passage IDs."""
    matched = []
    for passage in passages or []:
        pid = passage.get("id")
        if not pid:
            continue
        section = _passage_section_id(passage)
        for prefix in wanted_prefixes:
            if not prefix:
                continue
            if pid == prefix or pid.startswith(prefix + "-") or section == prefix.rstrip("-0123456789") or section == prefix:
                if pid not in matched:
                    matched.append(pid)
                break
            # Also match when prefix is a section_id like "netra-strain" or "ada-moderate-retina"
            source_section = prefix.rsplit("-", 1)[0] if prefix[-1:].isdigit() else prefix
            if section and (section == source_section or section.startswith(source_section)):
                if pid not in matched:
                    matched.append(pid)
                break
    return matched


# Tokens that mean a passage specifically addresses this activity/category.
# Broad words like "activity" alone do not count as activity-specific evidence.
_SPECIFIC_TOKENS = {
    "heavy-lifting": ("powerlift", "powerlifting", "weightlifting", "heavy weight", "blood-pressure rise"),
    "breath-hold": ("breath-hold", "breath holding", "breath-holding", "valsalva"),
    "inversion": ("head-down", "inversion", "head down"),
    "high-impact": ("jump", "jarring", "high-impact", "high impact", "vigorous"),
    "walking": ("walk", "walking", "ambulat"),
    "chair-based": ("chair", "seated", "sit-to-stand", "sit to stand"),
    "balance": ("balance",),
    "resistance-light": ("cycl", "cycling", "stationary"),
}


def _passage_blob(passage: dict) -> str:
    return " ".join([
        str(passage.get("id", "")),
        str(passage.get("section", "")),
        str(_passage_section_id(passage)),
        str(passage.get("title", "")),
        str(passage.get("excerpt", "")),
        str(passage.get("text", "")),
    ]).lower()


def _passage_addresses_activity(passage: dict, category: str, name: str) -> bool:
    blob = _passage_blob(passage)
    tokens = list(_SPECIFIC_TOKENS.get(category, ()))
    if name:
        tokens.append(name.lower())
    return any(token in blob for token in tokens)


def attach_evidence(suggestions: list[dict], passages: list[dict], policy: dict | None = None) -> list[dict]:
    """Attach passage IDs from an already-retrieved passage list. No network/LLM.

    Matching uses policy source keys and lexical category keywords against passages.
    If citations exist but none specifically mention the activity/category, label as
    general guidance (status unchanged).
    """
    data = policy or load_policy()
    source_map = data.get("sources") or {}
    by_id = {p.get("id"): p for p in (passages or []) if p.get("id")}
    out = []
    for suggestion in suggestions:
        item = deepcopy(suggestion)
        wanted = []
        source_field = item.get("policy_source") or ""
        for key in source_field.split("+") if source_field else []:
            key = key.strip()
            if key in source_map:
                pid = source_map[key].get("passage_id")
                if pid:
                    wanted.append(pid)
                wanted.append(key.replace("netra-safety-v1", "netra-strain"))
        keywords = _SPECIFIC_TOKENS.get(item["category"], ())
        keyword_hits = []
        for passage in passages or []:
            blob = _passage_blob(passage)
            if keywords and any(token in blob for token in keywords):
                pid = passage.get("id")
                if pid and pid not in keyword_hits:
                    keyword_hits.append(pid)
        resolved = _match_passage_ids(wanted, passages or [])
        for pid in keyword_hits:
            if pid not in resolved:
                resolved.append(pid)
        item["citations"] = resolved
        excerpts = []
        specific = False
        for cid in resolved:
            passage = by_id.get(cid)
            if not passage:
                continue
            excerpt = str(passage.get("excerpt") or passage.get("text") or "").strip()
            if excerpt:
                excerpts.append({"id": cid, "excerpt": excerpt[:400]})
            if _passage_addresses_activity(passage, item["category"], item.get("name", "")):
                specific = True
        item["citation_excerpts"] = excerpts
        if not resolved:
            item["evidence_label"] = "No citation"
            item["evidence_backed"] = False
            item["evidence_specific"] = False
        elif specific:
            item["evidence_label"] = "Evidence-backed"
            item["evidence_backed"] = True
            item["evidence_specific"] = True
        else:
            item["evidence_label"] = (
                "General guidance (does not address this activity specifically)"
            )
            item["evidence_backed"] = False
            item["evidence_specific"] = False
        out.append(item)
    return out


MAX_PRIMARY_SUGGESTIONS = 3
_PRIMARY_ORDER = ("walking", "chair-stand", "seated", "cycle", "balance")


def partition_for_display(suggestions: list[dict]) -> tuple[list[dict], list[dict]]:
    """At most three unique primary rows; blocked items returned separately (no duplicates)."""
    by_id = {}
    for item in suggestions:
        eid = item["exercise_id"]
        if eid not in by_id:
            by_id[eid] = item
    primary = []
    for eid in _PRIMARY_ORDER:
        item = by_id.get(eid)
        if item and item["status"] != "Not recommended":
            primary.append(item)
        if len(primary) >= MAX_PRIMARY_SUGGESTIONS:
            break
    if len(primary) < MAX_PRIMARY_SUGGESTIONS:
        for item in by_id.values():
            if item["status"] == "Not recommended":
                continue
            if any(row["exercise_id"] == item["exercise_id"] for row in primary):
                continue
            primary.append(item)
            if len(primary) >= MAX_PRIMARY_SUGGESTIONS:
                break
    restricted = [item for item in by_id.values() if item["status"] == "Not recommended"]
    return primary, restricted


def apply_rationale_text(suggestion: dict, rationale: str | None, passage_ids: list[str]) -> tuple[dict, dict | None]:
    """Optional LLM rationale: only keep if non-empty and passages exist; else static.

    If rationale text recommends a blocked action while status is Not recommended,
    discard the text, keep policy status, and return a conflict record for the caller to log.
    """
    item = deepcopy(suggestion)
    conflict = None
    text = (rationale or "").strip()
    if not text or not passage_ids:
        item["rationale"] = item.get("static_rationale", "")
        item["rationale_source"] = "policy_static"
        return item, conflict
    permissive = ("recommend", "recommended", "cleared", "approved", "safe to", "is safe")
    if item.get("status") == "Not recommended" and any(token in text.lower() for token in permissive):
        conflict = {
            "type": "llm_policy_conflict",
            "exercise_id": item["exercise_id"],
            "policy_status": item["status"],
            "policy_version": item.get("policy_version"),
            "passage_ids": list(passage_ids),
            "discarded_text": text[:500],
        }
        item["rationale"] = item.get("static_rationale", "")
        item["rationale_source"] = "policy_static_after_conflict"
        return item, conflict
    item["rationale"] = text
    item["rationale_source"] = "retrieved_passages"
    return item, conflict


def log_policy_conflict(conflict: dict) -> None:
    if not conflict:
        return
    logger.warning(
        "exercise_policy_conflict policy_version=%s exercise_id=%s status=%s passages=%s",
        conflict.get("policy_version"),
        conflict.get("exercise_id"),
        conflict.get("policy_status"),
        ",".join(conflict.get("passage_ids") or []),
    )


def retrieve_exercise_passages(grade, categories: list[str] | None = None) -> list[dict]:
    """Reuse the existing corpus/retriever; do not change embeddings or prompts."""
    from rag_indexer import load_passages, query_index
    import re

    grade_label = "unknown" if grade is None else str(grade)
    cats = " ".join(categories or [
        "walking", "chair", "balance", "cycling", "weightlifting", "Valsalva",
        "inversion", "high-impact", "retinopathy", "exercise",
    ])
    query = f"diabetic retinopathy grade {grade_label} exercise activity {cats}"
    # Nutrition and specialist draft sources must not displace exercise evidence.
    corpus = load_passages()
    passages = [row for row in corpus if row["metadata"]["section_id"] in {
        "netra-strain", "ada-moderate-retina", "ada-retinopathy", "ada-assessment",
        "who-movement", "netra-draft-boundary"}]
    canonical = {p["id"]: p for p in passages}
    try:
        ranked = query_index(query, n=len(corpus))
        ranked = [canonical[p["id"]] for p in ranked if p["id"] in canonical]
    except Exception as exc:
        logger.info("Exercise evidence lexical fallback (%s)", type(exc).__name__)
        terms = set(re.findall(r"[a-z]+", query.lower()))
        ranked = sorted(passages, key=lambda p: -len(terms & set(re.findall(r"[a-z]+", p["text"].lower()))))
    # Prefer safety + retinopathy sections when present.
    preferred = []
    for section in ("netra-strain", "ada-moderate-retina", "ada-retinopathy", "ada-assessment", "who-movement"):
        row = next((p for p in ranked if p["metadata"].get("section_id") == section), None)
        if row and row not in preferred:
            preferred.append(row)
    for row in ranked:
        if row not in preferred:
            preferred.append(row)
    selected = []
    for row in preferred[:8]:
        meta = row["metadata"]
        selected.append({**meta, "id": row["id"], "excerpt": row["section_text"], "text": row["text"]})
    return selected


def build_exercise_suggestions(plan_context: dict, passages: list[dict] | None = None,
                               rationales: dict | None = None) -> dict:
    """Assemble the draft payload block: suggestions + meta.

    rationales: optional {exercise_id: text} from an LLM constrained to passages.
    """
    policy = load_policy()
    suggestions = suggest_exercises(plan_context, policy)
    suggestions = attach_evidence(suggestions, passages or [], policy)
    finalized = []
    conflicts = []
    for item in suggestions:
        rationale = (rationales or {}).get(item["exercise_id"])
        row, conflict = apply_rationale_text(item, rationale, item.get("citations") or [])
        if conflict:
            log_policy_conflict(conflict)
            conflicts.append(conflict)
        finalized.append({
            "exercise_id": row["exercise_id"],
            "name": row["name"],
            "title": row["title"],
            "category": row["category"],
            "intensity": row["intensity"],
            "app_trackable": row["app_trackable"],
            "status": row["status"],
            "reasons": row["reasons"],
            "gating_flags": row["gating_flags"],
            "citations": row["citations"],
            "citation_excerpts": row.get("citation_excerpts") or [],
            "evidence_label": row.get("evidence_label", "No citation"),
            "evidence_backed": bool(row.get("evidence_backed")),
            "evidence_specific": bool(row.get("evidence_specific")),
            "rationale": row.get("rationale") or row.get("static_rationale", ""),
            "policy_version": row["policy_version"],
        })
    primary, restricted = partition_for_display(finalized)
    # Shared gating once (avoid repeating the same checklist on every row).
    shared_gates = []
    seen_gates = set()
    for item in primary + restricted:
        for flag in item.get("gating_flags") or []:
            if flag not in seen_gates:
                seen_gates.add(flag)
                shared_gates.append(flag)
    for item in primary:
        item["gating_flags"] = []
    meta = policy_meta(policy)
    return {
        "suggestions": primary,
        "restricted_activities": restricted,
        "shared_gating_flags": shared_gates,
        "policy_version": meta["policy_version"],
        "reviewed_by": meta["reviewed_by"],
        "header": meta["header"],
        "unsigned": meta["unsigned"],
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "draft_only": True,
        "conflicts": conflicts,
        "max_primary": MAX_PRIMARY_SUGGESTIONS,
    }


def validate_exercise_approvals(approvals: list[dict], suggestions: list[dict] | None = None,
                                plan_context: dict | None = None) -> list[dict]:
    """Server-side gate: reject approving Not recommended without override+reason.

    approvals items: {exercise_id, action: approve|exclude|override, reason?: str, confirmed?: bool}
    Returns normalized audit-ready override records.
    """
    if suggestions is None:
        suggestions = suggest_exercises(plan_context or {})
    by_id = {item["exercise_id"]: item for item in suggestions}
    overrides = []
    for raw in approvals or []:
        if not isinstance(raw, dict):
            raise ValueError("Invalid exercise approval entry")
        exercise_id = raw.get("exercise_id")
        action = raw.get("action")
        if exercise_id not in by_id:
            raise ValueError(f"Unknown exercise_id: {exercise_id}")
        status = by_id[exercise_id]["status"]
        if action == "exclude":
            continue
        if action == "approve":
            if status == "Not recommended":
                raise ValueError(
                    f"Cannot approve '{exercise_id}' while policy status is Not recommended without an override"
                )
            continue
        if action == "override":
            reason = str(raw.get("reason") or "").strip()
            if len(reason) < 12:
                raise ValueError("Override requires a typed reason (at least 12 characters)")
            if not raw.get("confirmed"):
                raise ValueError("Override requires explicit confirmation")
            if status not in ("Not recommended", "Needs clinician decision"):
                raise ValueError("Override is only valid for Not recommended or Needs clinician decision items")
            overrides.append({
                "exercise_id": exercise_id,
                "policy_status": status,
                "policy_version": by_id[exercise_id].get("policy_version"),
                "reason": reason,
            })
            continue
        raise ValueError(f"Invalid exercise action: {action}")
    return overrides


def validate_approved_against_policy(care_plan: dict, suggestions: list[dict],
                                     approvals: list[dict] | None = None) -> list[dict]:
    """Reject approved_activities that map to Not recommended without a valid override.

    Also re-runs approval action validation. Returns override audit records.
    """
    overrides = validate_exercise_approvals(approvals or [], suggestions)
    overridden = {item["exercise_id"] for item in overrides}
    by_name = {item["name"].strip().lower(): item for item in suggestions}
    activities = care_plan.get("approved_activities") or []
    for raw in activities:
        if not isinstance(raw, str):
            continue
        item = by_name.get(raw.strip().lower())
        if not item:
            continue
        if item["status"] == "Not recommended" and item["exercise_id"] not in overridden:
            raise ValueError(
                f"Cannot approve '{item['name']}' while policy status is Not recommended without an override"
            )
    return overrides


def approved_names_from_actions(approvals: list[dict], suggestions: list[dict]) -> list[str]:
    """Map approve/override actions to activity names for approved_activities.

    Not recommended items never populate patient-facing activities, even with an
    audited override (override documents clinician awareness; retinal hard-guard
    and activity_clearance still gate publication).
    """
    by_id = {item["exercise_id"]: item for item in suggestions}
    names = []
    for raw in approvals or []:
        if not isinstance(raw, dict):
            continue
        if raw.get("action") not in ("approve", "override"):
            continue
        item = by_id.get(raw.get("exercise_id"))
        if not item:
            continue
        if item["status"] == "Not recommended":
            continue
        names.append(item["name"])
    return names


PRESCRIPTION_FIELDS = ("sets", "reps", "minutes", "frequency", "heart_rate", "hr_target", "duration_minutes")


def assert_no_prescription_fields(suggestions: list[dict]) -> None:
    for item in suggestions:
        for key in PRESCRIPTION_FIELDS:
            if key in item:
                raise AssertionError(f"Suggestion must not include prescription field '{key}'")
