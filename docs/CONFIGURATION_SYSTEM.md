# Patient configuration system

## Scope and clinical boundary

The server resolves a versioned configuration for each signed-in patient. Doctor grade is read from the most recently submitted **finalized** case (`Reviewed` or `Referred`); the AI grade is never used for template selection. A template supplies suggestions to the doctor form. The doctor reviews and saves the final care plan. Template clinical fields do not reach the patient directly. Active, validated templates may change navigation and deny features; clinical monitoring, alerts, content, and exercise clearance require a doctor-confirmed plan.

The five grade seeds contain demo follow-up intervals and reminder offsets. The seed importer promotes missing defaults to active and sets the database validation flag automatically. This flag does not establish clinical approval. Have the site review its configuration before use. Seeding preserves existing versions, so older databases can still lack intervals.

Only a finalized plan with a follow-up date and matching doctor grade receives grade-based reminder offsets. Explicit denials override automatic scheduling. Flutter computes reminders on first sync and subsequent configuration changes. Delivery requires notification permission.

## Data and schema

`care_templates` stores `{id, key, scope, grade, profile_tag, version, status, clinically_validated, validated_by, validated_at, source, config, created_by, created_at}`. Version `(key, version)` is unique; only one version per key can be active. Editing creates a new draft. `patient_profiles` stores the patient's language, text size, simplified mode, and doctor-set treatment type and literacy support with history. `config_audit` records writes. `message_catalog` stores localized text by key, language, and version. Hindi and Gujarati seed bundles are marked for review and contain no fabricated translations.

The strict schema is [care_template_schema.json](../services/backend/seed/care_template_schema.json). It rejects unknown keys and invalid enums/ranges. Sections are `features`, `exercise`, `monitoring`, `follow_up`, `alerts`, `content`, and `ui`, with `schema_version: 1`. These keys describe behavior; there are no grade-specific values in application code. User-facing banner and warning text is referenced by catalog key. Unknown catalog keys should be treated as unavailable content.

## Resolution

```mermaid
flowchart TD
  F[Restrictive fallback] --> G[Active validated global template]
  G --> R[Active validated doctor-grade template]
  R --> T[Active validated treatment-profile template]
  T --> P[Patient display profile]
  P --> D[Doctor-confirmed care plan]
  D --> S[Safety denials and clearance check]
  S --> O[Resolved config, provenance, stable config_version]
```

Doctor-confirmed fields have highest precedence. Profile fields apply next; the treatment-profile template adds reusable defaults before the grade and global layers. An explicit `features.* = false` in any validated template or doctor plan vetoes a more permissive layer. Exercise is enabled only when the latest plan records `activity_clearance: approved` and at least one doctor-approved activity remains allowed. A template can narrow this list. Missing, invalid, unvalidated, or retired templates are ignored. Clinical template sections are used only as doctor form suggestions; they are not merged into patient output. The fallback is a default, so its locked exercise flag does not veto a later explicit doctor approval. The stable hash excludes `generated_at`, supporting ETag polling.

The fallback locks exercise, assistant, and configuration-derived reminders, and leaves clinical dates, targets, warning text, and activities empty. Basic patient-entered observations remain available to preserve existing data entry; they are not interpreted as treatment. Existing doctor-authored medication reminders are not cancelled by configuration changes.

## API

All paths below are relative to `/api/v1`. Bearer authentication and role checks apply.

| Role | Method and path | Purpose |
| --- | --- | --- |
| Patient | `GET /patient/config` | Resolved config, provenance, `config_version`; ETag and 304; `private, no-store` |
| Patient | `PUT /patient/profile` | `preferred_language`, `text_scale`, `simplified_mode` only |
| Patient | `GET /patient/catalog?language=en` | Reviewed text, English fallback, catalog version |
| Doctor | `GET /doctor/templates/preview?grade=2` | Current grade template and validation notice |
| Doctor | `PUT /doctor/patients/{id}/profile` | Assigned doctor sets `treatment_type` and `literacy_support` |
| Doctor | `GET /doctor/patients/{id}/summary` | Assigned patient, last seven days of observations, activation and sync state |
| Health worker | `GET /health-worker/patients/{id}/summary` | Own reviewed case, same read-only summary |

Patient attempts to set treatment type return 403. Patient and clinician summary reads are recorded in `patient_audit`; profile writes are recorded in `config_audit`. The server rejects entries whose resolved feature flag is disabled, including exercise. There is no `/admin` HTTP surface; templates and catalog text are managed via seed files.

## Seed runbook (templates and messages)

1. Deploy the backend with the updated [requirements.txt](../services/backend/requirements.txt). Run its existing `init_db` startup path to create indexes. Existing MongoDB, JWT, secret, CORS, and mail settings still apply.
2. From `services/backend`, run `python seed_templates.py --confirm` (also invoked from `seed.py` and backend startup when Mongo is available). Atlas SRV URIs are refused unless `ALLOW_ATLAS_SEED=1`.
3. Edit `seed/care_templates.json` and `seed/message_catalog.json`, then re-run seed. Inserts never overwrite existing `(key, version)` template documents; catalog rows for the seeded version are upserted. Each seed key is promoted to **active + clinically_validated** only when no usable active template already exists for that key.
4. Only catalog rows with `needs_review: false` reach the patient API. The patient app retains the last good catalog for offline use. Doctors still review every patient plan.

## Patient app behavior and offline operation

The Flutter repository refreshes config on sign-in, app resume, and case refresh. It sends `If-None-Match` and stores the last valid config and version under the signed-in patient's key in encrypted device storage. Corrupt or incomplete server data is discarded; offline startup uses the last valid cache, then the restrictive fallback. Navigation order/visibility, record forms, assistant and reminder access, exercise unlock, text size, language catalog, simplified screens, and configured alerts read the resolved keys. When the version changes, the app shows “Your plan was updated” and reschedules only configuration-derived follow-up notifications (IDs 100–110). User medication reminder IDs are left intact.

## Limitations

- The seed has no validated clinical values. An authorized review and doctor confirmation are required before clinical suggestions can affect a patient.
- Hindi and Gujarati medical wording has no seed translation; the catalog falls back to reviewed English until translated and reviewed.
- The app currently applies catalog keys to configurable banners, warning signs, and content; much of its existing navigation and form wording remains English. Literacy support adds icon-led summaries but does not yet provide platform read-aloud because no TTS dependency exists.
- Existing clinic follow-up still depends on patient polling; there is no server push. Invitation onboarding still depends on email, and old cases are not retroactively linked.
- The separate demo server uses synthetic data. It does not demonstrate live MongoDB template editing or real case delivery.
- There is no runtime admin UI for templates or messages; change seed JSON and re-seed.
