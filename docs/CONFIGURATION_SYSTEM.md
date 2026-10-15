# Patient configuration system

## Scope and clinical boundary

The server resolves a versioned configuration for each signed-in patient. Doctor grade is read from the most recently submitted **finalized** case (`Reviewed` or `Referred`); the AI grade is never used for template selection. A template supplies suggestions to the doctor form. The doctor reviews and saves the final care plan. Template clinical fields do not reach the patient directly. Active, validated templates may change navigation and deny features; clinical monitoring, alerts, content, and exercise clearance require a doctor-confirmed plan.

Seeded templates are **NOT clinically validated**. Their `source` is empty, their status is `draft`, and their configuration contains only `schema_version`. No clinical interval, threshold, or activity list is supplied by the seed.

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
| Admin | `GET /admin/templates` and `POST /admin/templates` | List versions and create draft |
| Admin | `PUT /admin/templates/{key}` | Create a new draft version from submitted config |
| Admin | `POST /admin/templates/{key}/{version}/validate` | Record required source and reviewer |
| Admin | `POST /admin/templates/{key}/{version}/activate` | Retire previous active version and activate draft |
| Admin | `GET /admin/templates/preview-resolved` | Preview a sample grade and treatment profile |
| Admin | `GET /admin/config-audit` | Paginated configuration write audit |
| Admin | `GET /admin/catalog` and `PUT /admin/catalog/{language}/{key}` | List and version localized text |

Invalid template writes return 422 with `fields` keyed by the offending path. Patient attempts to set treatment type return 403. Patient and clinician summary reads are recorded in `patient_audit`; configuration writes are recorded in `config_audit`. The server rejects entries whose resolved feature flag is disabled, including exercise.

## Admin runbook

1. Deploy the backend with the updated [requirements.txt](../services/backend/requirements.txt). Run its existing `init_db` startup path to create indexes. The new feature needs no new environment variable; existing MongoDB, JWT, secret, CORS, and mail settings still apply.
2. Provision an admin account through the controlled user management process. Assign `role: admin` to an authenticated account with an existing secure password hash. No default admin credential is created.
3. From `services/backend`, run `python seed_templates.py --actor-id <admin-user-id> --confirm` against the intended MongoDB. This is an explicit, repeatable import; startup never seeds templates.
4. In `/admin`, create or revise a draft, inspect backend field errors, obtain a clinician review record/source, mark the version validated, then activate it. The doctor still reviews every patient plan. Use Preview to inspect provenance before activation.
5. Edit localized text through the admin catalog. Mark unreviewed translations `needs_review`; only reviewed text with a recorded source reaches the patient. The patient app retains the last good catalog for offline use.

## Patient app behavior and offline operation

The Flutter repository refreshes config on sign-in, app resume, and case refresh. It sends `If-None-Match` and stores the last valid config and version under the signed-in patient's key in encrypted device storage. Corrupt or incomplete server data is discarded; offline startup uses the last valid cache, then the restrictive fallback. Navigation order/visibility, record forms, assistant and reminder access, exercise unlock, text size, language catalog, simplified screens, and configured alerts read the resolved keys. When the version changes, the app shows “Your plan was updated” and reschedules only configuration-derived follow-up notifications (IDs 100–110). User medication reminder IDs are left intact.

## Limitations

- The seed has no validated clinical values. An authorized review and doctor confirmation are required before clinical suggestions can affect a patient.
- Hindi and Gujarati medical wording has no seed translation; the catalog falls back to reviewed English until translated and reviewed.
- The app currently applies catalog keys to configurable banners, warning signs, and content; much of its existing navigation and form wording remains English. Literacy support adds icon-led summaries but does not yet provide platform read-aloud because no TTS dependency exists.
- Existing clinic follow-up still depends on patient polling; there is no server push. Invitation onboarding still depends on email, and old cases are not retroactively linked.
- The separate demo server uses synthetic data. It does not demonstrate live MongoDB template editing or real case delivery.
- MongoDB multi-document transactions require a replica set. The activation route uses a transaction when available; its local mongomock fallback is serialized by a process lock and rollback, but is not a cross-process transaction.
