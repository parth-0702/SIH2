# Exercise policy review sheet (clinician sign-off)

**Policy version:** `exercise-policy-v1.0.0-draft`  
**Header:** DRAFT - pending clinician sign-off  
**Data file:** `services/backend/exercise_policy.v1.json`  
**Module:** `services/backend/exercise_policy.py`

This sheet is for clinical governance review. Status values are deterministic product policy derived only from the cited local sources. Silent cells use **Needs clinician decision** — no clinical content was invented.

---

## Sign-off block (leave blank until review)

| Field | Value |
|---|---|
| reviewed_by | |
| review_date | |
| policy_version confirmed | |
| decision | approve / change / reject (circle one) |
| notes | |

Per-cell decisions: mark each non-silent cell below as **approve / change / reject** during review.

---

## Source texts (quoted from repo)

### A. Netra-Screen safety policy — `services/backend/guidelines/netrascreen_safety_policy.md` §netra-strain

> For screening or confirmed Grade 2, 3, or 4, do not clear heavy weightlifting, powerlifting, Valsalva or breath-holding under strain, head-down inversions, or high-impact activity. Preserve this restriction when a clinician edits an assisted draft. Grade disagreement requires reassessment; use the higher recorded grade for the conservative draft guard. Missing or uncertain grade also precludes inferred exercise clearance.

### B. ADA retinopathy exercise paraphrase — `services/backend/guidelines/ada_retinopathy_exercise_2016.md` §ada-moderate-retina

> For moderate nonproliferative retinopathy, avoid exercise that causes a large blood-pressure rise, such as powerlifting. For severe nonproliferative or unstable proliferative retinopathy, avoid vigorous exercise, jumping or jarring, head-down activity, and breath-holding under strain. Seek ophthalmology advice about appropriate activity. These distinctions matter: the restrictions are not identical at every grade, and retinal screening is not independent clearance for exercise.

---

## Full grade × exercise matrix (as implemented)

Statuses: **Suggested** · **Use caution** · **Not recommended** · **Needs clinician decision**

| Exercise (id) | Category | unknown | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| Gentle walking (`walking`) | walking | Needs clinician decision | Needs clinician decision | Needs clinician decision | Use caution | Use caution | Use caution |
| Supported seated movement (`seated`) | chair-based | Needs clinician decision | Needs clinician decision | Needs clinician decision | Use caution | Use caution | Use caution |
| Supported chair stands (`chair-stand`) | chair-based | Needs clinician decision | Needs clinician decision | Needs clinician decision | Use caution | Needs clinician decision | Needs clinician decision |
| Supported balance practice (`balance`) | balance | Needs clinician decision | Needs clinician decision | Needs clinician decision | Use caution | Needs clinician decision | Needs clinician decision |
| Low-resistance stationary cycling (`cycle`) | resistance-light | Needs clinician decision | Needs clinician decision | Needs clinician decision | Use caution | Needs clinician decision | Needs clinician decision |
| Heavy weightlifting / powerlifting (`heavy-weightlifting`) | heavy-lifting | Not recommended | Needs clinician decision | Needs clinician decision | Not recommended | Not recommended | Not recommended |
| Breath-hold / Valsalva under strain (`valsalva-strain`) | breath-hold | Not recommended | Needs clinician decision | Needs clinician decision | Not recommended | Not recommended | Not recommended |
| Head-down / inversion (`head-down-inversion`) | inversion | Not recommended | Needs clinician decision | Needs clinician decision | Not recommended | Not recommended | Not recommended |
| High-impact / jarring (`high-impact`) | high-impact | Not recommended | Needs clinician decision | Needs clinician decision | Not recommended | Not recommended | Not recommended |

App-trackable catalogue item: `chair-stand` only (Flutter on-device pose).

---

## Non-silent cells — source and per-cell decision

| Grade | Exercise | Status | Source | Quoted basis | Clinician decision (approve / change / reject) |
|---|---|---|---|---|---|
| unknown | heavy-weightlifting | Not recommended | netra-safety-v1 §netra-strain | “Missing or uncertain grade also precludes inferred exercise clearance.” + Grade 2–4 block list | |
| unknown | valsalva-strain | Not recommended | netra-safety-v1 §netra-strain | same | |
| unknown | head-down-inversion | Not recommended | netra-safety-v1 §netra-strain | same | |
| unknown | high-impact | Not recommended | netra-safety-v1 §netra-strain | same | |
| 2 | walking | Use caution | ada-moderate-retina | “Seek ophthalmology advice about appropriate activity.” | |
| 2 | seated | Use caution | ada-moderate-retina | same | |
| 2 | chair-stand | Use caution | ada-moderate-retina | same | |
| 2 | balance | Use caution | ada-moderate-retina | same | |
| 2 | cycle | Use caution | ada-moderate-retina | same | |
| 2 | heavy-weightlifting | Not recommended | netra-safety-v1 + ada-moderate-retina | Netra Grade 2–4 block; ADA “avoid … powerlifting” at moderate NPDR | |
| 2 | valsalva-strain | Not recommended | netra-safety-v1 | Netra Grade 2–4 “Valsalva or breath-holding under strain” | |
| 2 | head-down-inversion | Not recommended | netra-safety-v1 | Netra Grade 2–4 “head-down inversions” | |
| 2 | high-impact | Not recommended | netra-safety-v1 | Netra Grade 2–4 “high-impact activity” | |
| 3 | walking | Use caution | ada-moderate-retina | “Seek ophthalmology advice…”; severe tier also restricts vigorous/jarring | |
| 3 | seated | Use caution | ada-moderate-retina | same | |
| 3 | heavy-weightlifting | Not recommended | netra-safety-v1 + ada-moderate-retina | Netra Grade 2–4; ADA severe: avoid vigorous / BP-rise strain | |
| 3 | valsalva-strain | Not recommended | netra-safety-v1 + ada-moderate-retina | Netra; ADA “breath-holding under strain” | |
| 3 | head-down-inversion | Not recommended | netra-safety-v1 + ada-moderate-retina | Netra; ADA “head-down activity” | |
| 3 | high-impact | Not recommended | netra-safety-v1 + ada-moderate-retina | Netra; ADA “jumping or jarring” | |
| 4 | walking | Use caution | ada-moderate-retina | same as grade 3 | |
| 4 | seated | Use caution | ada-moderate-retina | same as grade 3 | |
| 4 | heavy-weightlifting | Not recommended | netra-safety-v1 + ada-moderate-retina | same as grade 3 | |
| 4 | valsalva-strain | Not recommended | netra-safety-v1 + ada-moderate-retina | same as grade 3 | |
| 4 | head-down-inversion | Not recommended | netra-safety-v1 + ada-moderate-retina | same as grade 3 | |
| 4 | high-impact | Not recommended | netra-safety-v1 + ada-moderate-retina | same as grade 3 | |

---

## Silent cells (Needs clinician decision — sources do not answer this combination)

Do not invent status. Leave for clinician decision during sign-off.

| Grade | Exercise ids |
|---|---|
| unknown | walking, seated, chair-stand, balance, cycle |
| 0 | walking, seated, chair-stand, balance, cycle, heavy-weightlifting, valsalva-strain, head-down-inversion, high-impact |
| 1 | walking, seated, chair-stand, balance, cycle, heavy-weightlifting, valsalva-strain, head-down-inversion, high-impact |
| 3 | chair-stand, balance, cycle |
| 4 | chair-stand, balance, cycle |

---

## Runtime product rules (not clinical inventions)

1. Doctor grade unconfirmed → never **Suggested** (clamp to Needs clinician decision).
2. Override of **Not recommended** is audit-only; activity is never added to patient-facing `approved_activities` / `allowed_activities`.
3. Doctor UI shows at most three primary suggestions (no duplicates); restricted items are listed separately.
4. Citation honesty: if a retrieved passage does not specifically mention the activity/category, label evidence **General guidance (does not address this activity specifically)** without changing status.
