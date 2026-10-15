# Admin panel guide (Netra-Screen)

Source of truth for this document: `src/pages/Admin.tsx`, `src/components/admin/*`, `src/api.ts`, `src/main.tsx`, `src/auth-context.tsx`, `services/backend/config_api.py`, `services/backend/config_schema.py`, `services/backend/config_resolver.py`, `services/backend/auth.py`, `services/backend/seed.py`, `services/backend/seed_templates.py`, `services/backend/patient_api.py`, `services/backend/db.py`.

Verification against a local stack was run on **15 Oct 2026** (see [Verification results](#verification-results)). Application code was **not** changed for this document task.

---

## 1. Purpose and access

### What it is for

The Admin panel is the **platform configuration workspace**. It lets an administrator:

1. Version **care-plan templates** (global / grade / profile scopes) that shape patient UI feature flags and tab layout, and that seed doctor review suggestions.
2. Review and approve **localized patient message catalog** strings (en / hi / gu).
3. Read a **config audit log** of who changed templates, catalog entries, and related profile updates.

It does **not** replace doctor clinical judgment. Sidebar disclaimer (from `Admin.tsx`): *Configuration changes affect patient guidance after activation. Clinical decisions remain with doctors.*

### Who can use it

| Gate | Where | Behaviour |
|---|---|---|
| Frontend route | `src/main.tsx` `RequireRole role="admin"` on `/admin` | Non-admins with a session are redirected to their role home (`/doctor` or `/health-worker`). Unauthenticated users go to `/login`. |
| Backend decorator | `auth.role_required("admin")` on every `/api/v1/admin/*` route in `config_api.py` | Missing/invalid token → **401**; wrong role → **403** `{"error":"Forbidden"}`. |

### Login (username, password, role, token)

1. UI: `/login`, role **Administrator**, username **`admin`** (fixed in seed; id **99**).
2. Password source:
   - Env: `ADMIN_PASSWORD` or alias `SEED_ADMIN_PASSWORD` (`.env.example`).
   - Explicit `seed.py` default when env unset: `Netra@Admin1` (`seed.DEFAULT_ADMIN_PASSWORD`).
   - Startup `ensure_admin_from_env()` only creates the admin when the env password is set and the user is missing.
3. Login API: `POST /api/login` with JSON `{ username, password, role: "admin" }` (`app.py` `login()`). Role on the user document must match the selected role.
4. Response includes JWT; frontend stores it as `localStorage.netra_jwt` (`auth-context.tsx`). Backend also sets cookie `netra_token`.
5. Admin API calls attach `Authorization: Bearer <token>` (`api.ts` `req()`).

Demo account on the login page hard-codes password `Netra@Admin1` for local demos (`Login.tsx`); production must set env and not rely on that demo string.

---

## 2. Sidebar map

Only three sections exist in `Admin.tsx` (plus shared chrome: Refresh, Sign out, draft count).

| Sidebar item | What it is for (plain language) | Who is affected by changes | Frontend component | API calls (method + path) | Backend handler | Mongo collection(s) |
|---|---|---|---|---|---|---|
| **Care templates** | Draft, clinically validate, and activate versioned care configs by key/scope | Patients (via resolved config features/UI); doctors (template suggestions on review) | `AdminTemplatesPanel` | `GET /api/v1/admin/templates?limit=100`; `POST /api/v1/admin/templates`; `POST /api/v1/admin/templates/validate-draft`; `PUT /api/v1/admin/templates/<key>`; `POST /api/v1/admin/templates/<key>/<version>/validate`; `POST /api/v1/admin/templates/<key>/<version>/activate`; `GET /api/v1/admin/templates/preview-resolved?grade=&treatment_type=` | `list_templates`, `create_template`, `validate_draft_preview`, `revise_template`, `validate_template_route`, `activate_template`, `admin_preview` | `care_templates`; writes also `config_audit` |
| **Message catalog** | Approve / revise patient-facing strings per language + key | Patients (Flutter / patient API catalog); not shown in doctor portal UI | `AdminCatalogPanel` | `GET /api/v1/admin/catalog`; `PUT /api/v1/admin/catalog/<language>/<key>` | `admin_catalog`, `revise_catalog` | `message_catalog`; writes also `config_audit` |
| **Audit log** | Read-only history of config actions | Nobody (observability only) | `AdminAuditPanel` | `GET /api/v1/admin/config-audit` (loaded with the other two on Refresh) | `config_audit` | `config_audit` (read) |

Shared shell (`Admin.tsx`):

| Control | Purpose | API |
|---|---|---|
| **Refresh data** | Reloads templates + catalog + audit | Same three GETs as initial load |
| **Sign out** | Clears session | `POST /api/logout` via `logout()` |
| Draft count badge | Counts `templates` with `status === 'draft'` | Client-side filter of loaded list |

---

## 3. Data lifecycle

### a. Care templates

#### States (as stored and labelled)

Mongo `status` values used in code: **`draft`**, **`active`**, **`retired`**. There is **no** `archived` status.

UI labels in `AdminTemplatesPanel`:

| UI label | Real condition |
|---|---|
| Draft | `status === 'draft'` and not `clinically_validated` |
| Validated | `status === 'draft'` and `clinically_validated === true` |
| Active | `status === 'active'` |
| Retired | `status === 'retired'` |

Lifecycle stepper: Draft → Validated → Active (retired versions remain in the table).

#### What “validate-draft” checks

`POST .../validate-draft` and create/revise call `validate_template()` (`config_schema.py`), which:

1. Validates `config` against JSON Schema `services/backend/seed/care_template_schema.json` via `jsonschema` (strict: `additionalProperties: false`, `schema_version` const `1`, typed features/exercise/monitoring/follow_up/alerts/content/ui).
2. Requires `key` string length 1–100.
3. `scope` ∈ `{global, grade, profile}`.
4. Grade templates: `grade` integer 0–4; other scopes must have `grade: null`.
5. Profile templates: non-empty `profile_tag`; other scopes must have `profile_tag: null`.
6. `clinically_validated` must be boolean; `source` must be string ≤ 2000 chars.

Returns `{ valid: boolean, fields: { <path>: [messages] } }` with HTTP **200** even when invalid (does not create a document).

#### Clinical “Mark validated”

`POST .../<key>/<version>/validate` with body `{ "source": "<non-empty ≤2000>" }`:

- Re-runs `validate_template` on the stored document; invalid → **422**.
- Sets `clinically_validated: true`, `validated_by`, `validated_at`, `source`.
- Leaves `status` as **`draft`** until activation.
- Audits action `validate`.

#### What “Activate version” does

`POST .../<key>/<version>/activate`:

- Target must exist; if already `active`, returns it unchanged.
- Only documents with `status == "draft"` can be activated (**409** otherwise).
- Under a process lock (and Mongo transaction when available): all other `active` rows for that **key** → `retired`; this draft → `active`.
- Audits action `activate` with before/after active version.
- **Does not rewrite existing `care_plans` documents.** Patients and gating pick up the new active template on the next resolve (see below).

#### What “Preview resolved” shows

`GET .../preview-resolved?grade=&treatment_type=` loads active global + matching grade + optional profile templates and runs `resolve_documents(...)` **without a care plan**. Response includes merged `config`, `provenance`, `config_version`, `generated_at`.

Important (from `config_resolver.resolve_documents`): template layers only merge **`schema_version`, `features`, and `ui`** into patient-facing config. Other template blocks (exercise/monitoring/follow_up/alerts/content) are **not** applied from templates here; clinical detail comes from the doctor care plan when present.

#### Effect on existing patient care plans when a new version is activated

- Stored `care_plans` rows are **unchanged**.
- `resolve_patient_config` loads the **current** `status: "active"` templates for the patient’s grade/treatment and merges with the latest care plan.
- Unvalidated or schema-invalid templates are **ignored** (`_usable` requires `active` + `clinically_validated` + valid config). Safe fallback features are used instead.
- Patient entry writes consult the same resolved `features` / exercise rules (`patient_api.entry_write_allowed`).

#### Doctor portal pickup

`GET /api/v1/doctor/templates/preview?grade=` (`doctor_template_preview`): prefers active grade template; if none, falls back to latest version for that grade (any status). Used by `DoctorReviewPanel` via `api.doc.templatePreview` for form suggestions.

#### When validation fails

- Draft preview: `valid: false` + field errors (UI shows field errors / status).
- Create/revise: **422** `Invalid template` + `fields`.
- Clinical validate: **422** with field errors or missing source.

---

### b. Message catalog

#### What an entry is

Document in `message_catalog`: **`language`** (`en`|`hi`|`gu`) + **`key`** (string ≤100) + **`version`** (monotonic) + **`text`** + **`needs_review`** + **`source`** + actor timestamps.

Admin UI groups by key and keeps the **latest version per language**.

#### Who sees these messages

- Patient API: `GET /api/v1/patient/catalog?language=` (`config_api.patient_catalog`) returns only rows with **`needs_review: false`**, English fallback then localization. Flutter patient app consumes this endpoint (see `docs/PATIENT_APP_HANDOFF.md`).
- Doctor / health-worker portals: **no** catalog UI consumer in `src/` (search shows admin + API only).

#### Edit / Save & approve / Approve

| Control | Label in UI | Behaviour |
|---|---|---|
| Edit | **Edit** | Opens modal; fields **Message text**, **Review source**. |
| Save & approve | **Save & approve** | Disabled until text and source are non-empty. `PUT` with `needs_review: false` and the entered source. Creates a **new version**. |
| Approve | **Approve** (only if latest version `needs_review`) | Opens `AdminConfirmDialog` title `Approve <lang>/<key>?`, confirm label **Approve message**. On confirm, `PUT` with same text, `needs_review: false`, source `"Admin catalog review"`. |
| Cancel (dialog) | **Cancel** | Closes confirm; no API call. |

There is **no** separate “save as still needs review” button in the UI. To create a pending row you must call the API with `needs_review: true` (or seed).

#### Are unapproved texts shown to patients?

**No.** Patient catalog query filters `needs_review: False`. Pending versions remain in Mongo for admin review only.

---

### c. Audit log

Written by `_audit()` in `config_api.py` into `config_audit`:

| Field | Meaning |
|---|---|
| `actor_id` | User id (admin = 99) |
| `role` | Role string (`admin`, etc.) |
| `action` | e.g. `create_draft`, `create_revision`, `validate`, `activate`, `revise_catalog`, `update_profile`, `seed_draft` (seed path) |
| `target_type` | `care_template`, `message_catalog`, `patient_profile`, … |
| `target_id` | Template id or `en:key` for catalog |
| `before` / `after` | Compact before/after snapshots |
| `created_at` | UTC ISO stamp |

Admin UI: client-side filters (search, actor id, action). Empty state shows **No audit events match** and **Clear filters**. Loading uses skeleton while parent `loading` is true. Errors surface as the parent **Retry** alert (`loadError`), not a separate audit panel error.

---

## 4. End-to-end flow diagram

```mermaid
flowchart TD
  A[Admin UI /admin] -->|JWT role=admin| B[Flask /api/v1/admin/*]
  B --> C[(care_templates)]
  B --> D[(message_catalog)]
  B --> E[(config_audit)]

  A1[Save draft / revise] --> B
  A2[Mark validated + source] --> B
  A3[Activate version] --> C
  A3 --> E
  A4[Approve / Save and approve message] --> D
  A4 --> E

  C -->|status=active and clinically_validated| F[resolve_patient_config]
  F --> G[GET /api/v1/patient/config]
  G --> H[Patient app features / UI / entry gating]

  D -->|needs_review=false| I[GET /api/v1/patient/catalog]
  I --> J[Patient app localized strings]

  C -->|active preferred| K[GET /api/v1/doctor/templates/preview]
  K --> L[DoctorReviewPanel suggestions]
```

---

## 5. Roles and permissions

Based on `@role_required(...)` and frontend `RequireRole`.

| Action | admin | doctor | health_worker | patient |
|---|---|---|---|---|
| Open `/admin` UI | yes | redirected | redirected | no session path |
| `GET/POST/PUT` `/api/v1/admin/*` | yes | 403 | 403 | 401/403 |
| `GET /api/v1/doctor/templates/preview` | 403 | yes | 403 | 403 |
| `GET /api/v1/patient/config` | 403 | 403 | 403 | yes |
| `GET /api/v1/patient/catalog` | 403 | 403 | 403 | yes |
| Doctor / HW patient adherence summary | no | own patients | own patients | no |

---

## Part 2 — Flow-wise verification checklist

Use base URL `http://127.0.0.1:5001` for API and `http://localhost:5174` for UI unless overridden by `VITE_API_TARGET`.

### Flow 0: Setup and login

1. **Env:** Set `MONGODB_URI` (or local default). For startup admin create: `ADMIN_PASSWORD` or `SEED_ADMIN_PASSWORD`. Optional: `ADMIN_EMAIL`.
2. **Seed admin (if missing):**  
   `services\backend\.venv\Scripts\python.exe services/backend/seed.py`  
   or restart backend with env password set so `ensure_admin_from_env()` runs.
3. **Start:** `npm run backend` then `npm run dev` (Vite **5174**, Flask **5001**).
4. **UI login:** Role Administrator → demo **Netra Admin** or username `admin` / password from env (demo default `Netra@Admin1`) → **Sign in →**. Expect navigate to `/admin`, heading **Care templates**.
5. **Non-admin rejection:** Login as doctor → open `/admin`. Expect redirect to `/doctor` (no admin chrome). API: doctor token on `/api/v1/admin/templates` → **403**.

### Flow 1: Care template lifecycle

1. Open **Care templates**; table lists keys (or **New template**).
2. **New template** → set **Key** → **Save draft**. Expect toast like `Created draft <key>.`; `POST /api/v1/admin/templates` **201**.
3. Deliberate invalid draft check: `POST /api/v1/admin/templates/validate-draft` with `config.features.exercise: "yes"`. Expect **200** `{ "valid": false, "fields": { "features.exercise": ["'yes' is not of type 'boolean'"] } }`.
4. Fix config → **Save draft** / create again as needed.
5. Fill **Clinical validation source** → **Mark validated** → confirm dialog **Mark validated**. Expect `POST .../validate` **200**; toast clinically validated; audit `validate`.
6. **Activate version** → confirm **Activate version**. Expect `POST .../activate` **200**; prior active for same key retired; audit `activate`.
7. **Preview** under **Preview resolved configuration**. Expect `GET .../preview-resolved?...` **200** with `config` object.
8. Open **Audit log**; confirm `create_draft` / `validate` / `activate` for the template id.

### Flow 2: Message catalog

1. Open **Message catalog** (badge shows pending count when latest versions need review).
2. If empty pending: seed via API `PUT .../catalog/en/<key>` with `needs_review: true`, then **Refresh data**.
3. **Approve** → dialog **Approve en/…?** → **Cancel** (no change) → **Approve** again → **Approve message**. Expect `PUT` **201**, toast `Approved …`, pending empty.
4. Or **Edit** → fill **Review source** → **Save & approve**. Expect `PUT` **201**.
5. Audit: `revise_catalog` on `en:<key>`.
6. Patient visibility: approved text is what `GET /api/v1/patient/catalog` returns for that key (needs patient JWT). Unapproved versions must not appear.

### Flow 3: Audit log

1. After Flows 1–2, open **Audit log**.
2. Filter **Action** = `activate` / `revise_catalog`; confirm actor `99`, recent time, target ids.
3. Search nonsense → **No audit events match** → **Clear filters**.
4. Loading: click **Refresh data** and observe skeleton/Refreshing label.
5. Error: stop backend, Refresh → parent alert + **Retry** (do not leave backend stopped).

### Flow 4: Negative and security checks

Replace `BASE`, `ADMIN_TOKEN`, `DOC_TOKEN`, `HW_TOKEN`.

```bash
# No token → 401
curl -s -o - -w "%{http_code}" "$BASE/api/v1/admin/templates?limit=1"

# Doctor → 403
curl -s -o - -w "%{http_code}" -H "Authorization: Bearer $DOC_TOKEN" "$BASE/api/v1/admin/catalog"

# Health worker → 403
curl -s -o - -w "%{http_code}" -H "Authorization: Bearer $HW_TOKEN" "$BASE/api/v1/admin/config-audit"

# Admin → 200
curl -s -o - -w "%{http_code}" -H "Authorization: Bearer $ADMIN_TOKEN" "$BASE/api/v1/admin/templates/preview-resolved?grade=0&treatment_type=unspecified"
```

Obtain tokens:

```bash
curl -s -X POST "$BASE/api/login" -H "Content-Type: application/json" \
  -d "{\"username\":\"admin\",\"password\":\"$ADMIN_PASSWORD\",\"role\":\"admin\"}"
```

### Flow 5: Cross-portal effect

1. After activating a **grade** template for grade `N` that is clinically validated:  
   `GET /api/v1/doctor/templates/preview?grade=N` with doctor token → `template.key` should be that active key (verified for grade 1 → `guide_flow1_202728` in the run below).
2. Patient config: `GET /api/v1/patient/config` with patient token → `config.features` / `config.ui` reflect usable active templates (plus care plan). **UNVERIFIED in this run** without a patient password; resolver behaviour is code-confirmed.
3. Patient catalog: `GET /api/v1/patient/catalog?language=en` → messages only with `needs_review: false`. Mongo query in this run showed approved text would be returned; live patient JWT call **UNVERIFIED**.

---

## Verification results

Local stack: Flask `:5001`, Vite `:5174`, Mongo via running backend. Browser: Cursor IDE browser. API: PowerShell `Invoke-WebRequest` / `Invoke-RestMethod`.

| Flow | Step | Expected | Actual | Pass/Fail | Evidence |
|---|---|---|---|---|---|
| 0 | Admin login API | 200 + role admin | role=admin id=99 | Pass | `POST /api/login` |
| 0 | Doctor opens `/admin` | Redirect away from admin | Landed on `/doctor` Case Queue | Pass | Browser URL `http://localhost:5174/doctor` |
| 0 | Admin UI loads | Care templates heading | Heading **Care templates**, list includes seeded + guide keys | Pass | Browser snapshot |
| 1 | validate-draft invalid | valid:false field error | `features.exercise`: `'yes' is not of type 'boolean'` status 200 | Pass | Response body |
| 1 | Create draft | 201 | 201 `guide_flow1_202728` | Pass | `POST /api/v1/admin/templates` |
| 1 | Validate | 200 clinically_validated | 200 | Pass | `POST .../validate` |
| 1 | Activate | 200 status active | 200 | Pass | `POST .../activate` |
| 1 | Preview-resolved | 200 config | 200 with features/ui | Pass | GET preview-resolved |
| 1 | Audit create/validate/activate | Present | Top events include all three for template id | Pass | `GET config-audit` |
| 2 | PUT pending | 201 needs_review true | version 5/8 pending | Pass | PUT catalog |
| 2 | PUT approve (API) | 201 needs_review false | version 6 approved text | Pass | PUT catalog |
| 2 | UI Approve Cancel | Dialog closes, still pending | Cancel → still **Needs review** / Approve visible | Pass | Browser |
| 2 | UI Approve confirm | PUT + empty pending | Toast path; **No messages waiting for review**; badge cleared | Pass | Browser after **Approve message** |
| 3 | Audit filter/list | Shows revise_catalog / activate | actor=99 entries present | Pass | API + UI filters earlier |
| 3 | Empty + Clear filters | Empty state then restore | Verified prior session; this run used API list | Pass (API) / prior UI | See earlier admin session |
| 4 | No token all admin GETs | 401 | 401 on templates, catalog, audit, preview | Pass | curl-equivalent |
| 4 | Doctor / HW catalog | 403 | doc 403, hw 403 | Pass | Bearer tokens |
| 4 | Admin endpoints | 200 | templates, validate-draft, audit, preview 200 | Pass | Admin token |
| 5 | Doctor preview grade 1 | Active validated template | `guide_flow1_202728` | Pass | `GET /api/v1/doctor/templates/preview?grade=1` |
| 5 | Patient catalog live JWT | Approved string returned | Code + Mongo confirm eligible text; **no patient JWT exercised** | UNVERIFIED (live JWT) | Mongo `PATIENT_WOULD_SEE` text |
| 5 | Patient config live JWT | Features from active validated templates | Resolver code path only | UNVERIFIED (live JWT) | — |

---

## Bugs found

Ordered by severity.

### 1. High — Backend activates drafts that are not clinically validated

- **Symptom:** `POST /api/v1/admin/templates/<key>/<version>/activate` returns **200** and sets `status: "active"` even when `clinically_validated` is **false**. Observed for `guide_unvalidated_202809` (Mongo: `status=active`, `clinically_validated=False`). Frontend **Activate version** is disabled until validated, but the API is not.
- **File / lines:** `services/backend/config_api.py` `activate_template` ~321–359 (checks `status == "draft"` only; no `clinically_validated` check).
- **Suggested fix:** Reject activation unless `target.get("clinically_validated") is True` (and optionally re-run `validate_template`), return **409/422**. Keep frontend gate as defense in depth.
- **Mitigation today:** `config_resolver._usable` ignores unvalidated actives for patient resolve, so patient config still falls back — but doctor preview fallback and ops confusion remain.

### 2. Medium — Doctor template preview can fall back to non-active templates

- **Symptom:** If no active grade template exists, `doctor_template_preview` returns the latest version regardless of status/validation (`config_api.py` ~150–156).
- **Suggested fix:** Only return `status: "active"` and `clinically_validated` templates, or surface a stronger notice and omit config defaults.

### 3. Low — Admin UI form fields beyond `features`/`ui` do not reach patients via resolve

- **Symptom:** Template editor exposes exercise/monitoring/follow_up/alerts/content, but `resolve_documents` only merges `features` and `ui` from templates (`config_resolver.py` ~69–70). Operators may believe those fields affect patients after activate.
- **Suggested fix:** Document in UI, or widen merge rules deliberately if product intent differs. Treat as product/limitation unless the UI claims otherwise.

---

## Known limitations

- Catalog UI has no “save as needs_review” path; pending rows require API/seed.
- Activate does not mutate historical `care_plans`; patients see new template layers on next resolve only.
- Audit panel has no server-side filter query params; filtering is client-side on the loaded page (`limit` default 30).
- Patient JWT flows for catalog/config were not completed in this verification run (no demo patient password in repo).
- Flutter patient app is out of scope for UI clicks; consumption is via documented patient API.
- Demo login password in `Login.tsx` may diverge from a custom `ADMIN_PASSWORD` if someone rotated the hash without updating the demo entry.

---

## Commands to repeat the checks

```powershell
# Terminals
npm run backend
npm run dev

# Tokens
$BASE='http://127.0.0.1:5001'
$admin = Invoke-RestMethod -Uri "$BASE/api/login" -Method POST -ContentType 'application/json' `
  -Body '{"username":"admin","password":"Netra@Admin1","role":"admin"}'
$doc = Invoke-RestMethod -Uri "$BASE/api/login" -Method POST -ContentType 'application/json' `
  -Body '{"username":"bhavik.doc","password":"Netra@DocGuj3","role":"doctor"}'
$hw = Invoke-RestMethod -Uri "$BASE/api/login" -Method POST -ContentType 'application/json' `
  -Body '{"username":"kishan.hw","password":"Netra@HWGuj1","role":"health_worker"}'
$AH = @{ Authorization = "Bearer $($admin.token)" }

# Flow 4
Invoke-WebRequest "$BASE/api/v1/admin/templates?limit=1" -UseBasicParsing   # expect 401
Invoke-WebRequest "$BASE/api/v1/admin/catalog" -Headers @{Authorization="Bearer $($doc.token)"} -UseBasicParsing  # 403
Invoke-WebRequest "$BASE/api/v1/admin/catalog" -Headers @{Authorization="Bearer $($hw.token)"} -UseBasicParsing   # 403
Invoke-WebRequest "$BASE/api/v1/admin/catalog" -Headers $AH -UseBasicParsing  # 200

# Flow 1 invalid draft
Invoke-RestMethod -Uri "$BASE/api/v1/admin/templates/validate-draft" -Method POST -Headers $AH -ContentType 'application/json' `
  -Body '{"key":"x","scope":"grade","grade":0,"profile_tag":null,"config":{"schema_version":1,"features":{"exercise":"yes"}}}'

# Flow 5 doctor
Invoke-RestMethod -Uri "$BASE/api/v1/doctor/templates/preview?grade=1" -Headers @{Authorization="Bearer $($doc.token)"}

# UI
# http://localhost:5174/login → Administrator → admin
# http://localhost:5174/admin → Care templates / Message catalog / Audit log
```
