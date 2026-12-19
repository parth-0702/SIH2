# Doctor care-plan drafts

The doctor review form exposes **Draft with Clinical RAG**. It retrieves six to ten passages with mandatory retinal-safety, nutrition, movement, and Indian-food coverage. A modal shows two or three options, the retinal-strain audit, missing information, source links, section locators, and the actual passages used. Applying an option replaces editable plan fields and clears previous inferred targets. No generation call approves or publishes a plan.

## Run locally

From the repository root:

```powershell
npm run setup:rag
npm run verify:rag  # optional: two synthetic profiles, uses Gemini quota
npm run backend
npm run dev
```

The index uses CPU MiniLM (`sentence-transformers/all-MiniLM-L6-v2`) and persistent Chroma storage in `services/backend/guideline_db`. The first run downloads the model. The corpus contains twelve Markdown files. The original six cover ADA 2026 Section 5, ADA Plate education, WHO 2020, ICMR 2018, ADA's 2016 exercise position statement, and a separately labelled Netra-Screen safety policy. They are summaries of official sources, not copies of full clinical publications or signed clinical validation.

Original NEI/HHS educational PDFs and their source links are in `services/backend/guidelines/reference_pdfs/`. That folder's README explains provenance, scope, and the clinician-review process for adding new sources. These PDFs are not automatically indexed, and are not proof of product accuracy. The mobile app uses everyday headings and limited display-only explanations for common technical terms; original doctor wording remains available and prescriptions/doses are not rewritten.

Each chunk is approximately 550 characters with 100-character overlap. Metadata includes source filename, title, URL, section locator, source date, checking date, content-derived chunk ID, and source kind. A content fingerprint selects the active collection so old chunks cannot silently enter new retrievals. The vector database contains guideline content only, never patient records.

Backend startup builds/loads the index in a background thread. While it loads, or if dependencies/storage/model download are unavailable, the endpoint uses lexical retrieval over the same curated documents and explicitly reports `curated_lexical_fallback`. Missing required evidence produces a 503; it never silently substitutes invented clinical guidance. Set `RAG_DB_DIR` for persistent hosting storage. Set `RAG_ENABLED=false` to disable automatic background indexing.

## Personalized draft provider

The personalized draft endpoint requires a backend-only `GEMINI_API_KEY`. The default `GEMINI_CARE_MODEL` is `gemini-3.5-flash-lite`. If you explicitly select Hydrogen, transient HTTP errors can trigger a Flash Lite retry. The live check reports the model that returned each accepted draft. Windows setup uses uv and a separate Python 3.12 backend. npm run backend selects it after setup passes. Never expose the key through a client environment variable. Gemini drafts nutrition guidance, activity restrictions, glucose instructions and precautions. The server retains clinical authorization fields. The request includes selected patient context, evidence and candidate options. Check free-text fields for identifiers before using an external provider.

The server checks option IDs, required fields, evidence references, patient-context explanations and selected safety conditions. A matching citation ID does not prove that the passage supports every claim. A validation error can trigger one regeneration. If generation is unavailable or cannot be validated, retry or use a doctor-authored plan. Keyword retrieval can replace vector search, but it cannot replace Gemini generation.

## Evidence revision of 18 December 2026

The four core sections are one of `ada-assessment` (unknown or grades 0–1), `ada-moderate-retina` (grade 2) or `ada-retinopathy` (grades 3–4), plus `ada-plate`, `who-movement` and `icmr-food`. The exercise evidence search is separate. Review prompts in the summaries are local implementation guidance. The original Reviewed date records an earlier source check. Edited records this revision. Neither establishes clinician sign-off.

### Patient-specific source selection

All personalized drafts add RSSDI meal assessment and ICMR-NIN dietary diversity. The remaining sources are selected independently. Their inclusion is a prompt for review, never proof of a diagnosis.

| Recorded context | Additional evidence |
| --- | --- |
| Dietary pattern other than unknown, food preference or allergy | IFCT limitations on interpreting raw foods |
| Kidney specialist review requested | KDIGO nutrition and activity considerations |
| Neuropathy or active foot ulcer | IWGDF pressure relief and wound review |
| Grade 1–4, recent eye procedure or active eye symptoms | AAO limits of lifestyle measures |

The exercise table retains a separate source filter and unchanged policy. Draft retrieval requires every selected section. The evidence panel lists available passages. Use field citations to see which were cited.

### Original publications

The local archive is in `services/backend/guidelines/reference_pdfs/uploads/` and is excluded from Git. The sibling `uploads.json` records hashes, pages and duplicate filenames. Only curated Markdown is needed at runtime. New summaries identify PDF page numbers and link to the publisher or corresponding publication. The RSSDI upload is a training summary. IFCT is used for interpretation limits only, without a nutrient calculator.

The ADA 2016 statement (PDF p. 10), WHO guidelines (pp. 62–69) and ICMR 2018 guidelines (p. 27) support existing summaries. The ADA 2027 introduction, revisions and population health chapter are reference only. They do not replace Section 5. The one-page diabetes treatment workflow remains outside the draft corpus to avoid importing treatment algorithms.

After updating the files, restart every backend worker to discard cached indexes. Verify the collection fingerprint and retrieval engine on a fresh draft. Regenerate outstanding drafts against the new corpus before approval. Changing a document does not change the exercise rules or automatically revise an approved plan.

## Safety and approval

The review form also includes a patient-specific exercise picker. The backend uses the case's recorded age and higher retinal grade, plus nine explicit clinician assessments: baseline activity, mobility, falls, foot health, cardiovascular status, renal status, blood pressure, hypoglycemia risk and retinal activity status. No free-text note is interpreted as a normal finding. Missing factors keep candidates visible but disable selection. For older adults, supported/functional movement is prioritized; reduced mobility, neuropathy, high falls risk and unstable conditions filter or withhold candidates. Grade 3-4 matching is deliberately more conservative than the lower-grade catalog. These matching rules are a local product policy, not a validated exercise prescription or an assertion that every withheld activity is guideline-contraindicated.

`POST /api/doc/cases/<case_id>/exercise-options` is restricted to the assigned doctor and never writes a plan. Selection only fills the editable activities field; it does not change activity clearance. Changing clinical factors clears previous exercise selections and clearance and invalidates an applied RAG draft. On save, eligible selections are validated again, and the structured assessment is stored with the approved care-plan version and case. Only the final approved activities reach patient configuration. Older doctor-authored plans without structured assessments retain their existing review path and retinal safety guard; once an assessment is recorded it is enforced on subsequent reviews.

- The task's purported ADA 2026 "Section 12.3" quotation was not used. Actual ADA 2026 Section 5 distinguishes severe NPDR/PDR; the 2016 ADA exercise statement distinguishes moderate NPDR (e.g. avoiding powerlifting). The broader Grade 2-4 ban is expressly a **Netra-Screen conservative product policy**, not an ADA quotation.
- The higher recorded AI or doctor grade controls the conservative draft guard; disagreement is displayed. An absent grade is unknown, not low risk. A low retinal risk label never grants exercise clearance.
- Drafts do not assign step targets, monitoring frequencies, follow-up intervals, exercise clearance, or medication doses. Missing HbA1c, blood pressure, renal status, medicines, baseline activity, and cardiovascular/foot assessment are flagged rather than inferred. The existing database enum `none | limited | approved` is preserved (`limited` corresponds to restricted activity).
- For Grade 2-4 or unknown grade, structured approved activities are limited to explicit low-impact activities. Unsafe structured clearance is rejected on final review, including for manual or edited plans. The Grade 2-4 restriction remains in the patient-visible plan. These are conservative software checks, not clinical certification or semantic validation of every clinician-authored sentence.
- Generation stores a private, expiring snapshot in `care_plan_drafts`, never `care_plans`. The existing authenticated `/api/doc/cases/<case_id>/review` remains the only publication step. The draft and option must belong to the assigned doctor and case, be unexpired, match current evidence and clinical context, and carry explicit approval.
- Editing the form resets the approval checkbox. Changing the grade/notes or intervening clinical observations requires a new draft. The saved audit records original evidence, missing information, safety audit, generation mode, collection version, and the exact clinician edits.
- Patient APIs, including `/api/v1/patient/config`, continue to read only finalized doctor plans. Draft creation leaves patient configuration and records unchanged.

Clinical governance review of curated summaries and local policy is still required before clinical deployment. Updating a guideline changes the corpus fingerprint; restart/re-index after editing. Generated storage is ignored by Git. No deployment or live patient mutation is part of local verification.

## Verification

Reviewed cases include a read-only **Saved review & care plan** section for the assigned doctor. It loads approved versions (never drafts) through `/api/doc/cases/<case_id>/care-plan-history` and shows the plan, author, save time, exercise assessments, saved configuration, cited evidence, and clinician edits. The save response includes the latest plan so the record appears immediately. New versions capture the grade, clinical note, referral note and decision at review time, including note-only changes. Older versions without these snapshots explicitly show when historical notes/grades cannot be reconstructed. Selecting an older version is read-only and never changes the patient's active plan.

```powershell
npm test
npm run build
.\services\backend\.rag\.venv\Scripts\python.exe -m unittest discover -s tests -p clinical_rag_test.py
.\services\backend\.rag\.venv\Scripts\python.exe -m unittest discover -s tests -p patient_handoff_test.py
.\services\backend\.rag\.venv\Scripts\python.exe -m unittest discover -s tests -p config_api_test.py
```

`tests/clinical-rag-browser.cjs` runs the built doctor UI (`npm run build` first) against a synthetic in-memory backend, verifies draft selection, editable fields, approval reset, saved evidence audit, responsive layout, and Escape dismissal. It requires Playwright exposed via `NODE_PATH` and Microsoft Edge. It starts only loopback servers, uses no real database or API key, and closes its child processes when finished.

The broad `unittest discover -s tests -p '*_test.py'` also runs the ML contracts. Install `tests/patient_requirements.txt` into the interpreter used for discovery. ML modules use the distinct `ml_config` namespace, and profile tests now exercise isolated MongoDB storage rather than the removed SQLite API. Real MongoDB/GridFS checks require an explicit `TEST_MONGODB_URI` and a running compatible ML service. Never point tests at a production database. See `docs/QUALITY_GATES.md` for prerequisites and isolation details.
