/** api.ts — Typed fetch wrapper for the Netra-Screen backend with Vercel/Render compatibility. */

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").trim().replace(/\/+$/, "");
export const BASE = API_BASE ? `${API_BASE}/api` : "/api";

// Render can spend close to a minute waking a free instance before the upload,
// MongoDB routing and GridFS writes even begin. Keep this below Gunicorn's
// 120-second request limit, but well above the previous premature 45 seconds.
const configuredSubmissionTimeout = Number(import.meta.env.VITE_SUBMISSION_TIMEOUT_MS);
const SUBMISSION_TIMEOUT_MS = Number.isFinite(configuredSubmissionTimeout) && configuredSubmissionTimeout >= 60_000
  ? configuredSubmissionTimeout
  : 110_000;

function handleExpiredSession(status: number, path = ''): void {
  if (status !== 401 || path === '/login' || !localStorage.getItem('netra_jwt')) return;
  localStorage.removeItem('netra_jwt');
  window.dispatchEvent(new CustomEvent('netra:session-expired'));
}

export type Role = "health_worker" | "doctor" | "admin";

export interface CareTemplate {
  id: string; key: string; scope: string; grade: number | null; profile_tag: string | null;
  version: number; status: 'draft' | 'active' | 'retired'; clinically_validated: boolean;
  source: string; config: Record<string, unknown>;
  created_at?: string;
  created_by?: number | null;
  validated_at?: string | null;
  validated_by?: number | null;
  updated_at?: string;
  updated_by?: number | null;
}

export interface ClinicalEvidence {
  id: string; source_id: string; title: string; url: string; version_date: string;
  reviewed_at: string; section: string; excerpt: string; kind: string;
}

export type ExerciseAssessment = Record<string, string>;
export interface SavedCarePlan {
  version: number; plan: Record<string, unknown>; author_id: number; author_name?: string;
  created_at: string; approved_at?: string; exercise_assessment?: ExerciseAssessment;
  review_snapshot?: {doctor_grade?: number; doctor_note?: string; referral_note?: string; decision?: string; reviewed_at?: string};
  suggestion?: {option_id?: string; collection_version?: string;
    sources?: Array<{id: string; title: string; url: string; excerpt?: string}>;
    edits?: Record<string, {suggested: unknown; approved: unknown}>} | null;
}
export interface ExerciseRecommendations {
  age: number | null; effective_grade: number | null; assessment: ExerciseAssessment;
  options: Array<{id: string; name: string; title: string; category: string;
    status: 'candidate' | 'needs_assessment' | 'withheld'; selectable: boolean;
    reasons: string[]; barriers: string[]; missing_assessments: string[]; source_ids: string[]}>;
  missing_information: string[]; hold_reasons: string[]; warnings: string[];
  sources: Array<{id: string; title: string; url: string}>; notice: string; draft_only: true;
}

export interface AiDraftOption {
  id: string; option_id: string; title: string; emphasis: string;
  plan: Record<string, unknown>; sources: ClinicalEvidence[];
  citation_ids: string[]; field_citations: Record<string, string[]>;
  available_context: Record<string, unknown>; missing_information: string[]; safety_status: string;
  personalization?: Record<string, string>;
}

export interface ExerciseSuggestionItem {
  exercise_id: string; name: string; title: string; category: string; intensity: string;
  app_trackable: boolean;
  status: 'Suggested' | 'Use caution' | 'Not recommended' | 'Needs clinician decision';
  reasons: string[]; gating_flags: string[]; citations: string[];
  citation_excerpts?: Array<{id: string; excerpt: string}>;
  evidence_label: string; evidence_backed: boolean; evidence_specific?: boolean;
  rationale: string; policy_version: string;
}

export interface ExerciseSuggestionsPayload {
  suggestions: ExerciseSuggestionItem[];
  restricted_activities?: ExerciseSuggestionItem[];
  shared_gating_flags?: string[];
  policy_version: string;
  reviewed_by: string | null;
  header: string;
  unsigned: boolean;
  generated_at: string;
  draft_only: boolean;
  max_primary?: number;
}

export interface AiDraftResponse {
  draft_id: string; draft_only: true; options: AiDraftOption[];
  safety_audit: {
    contraindications_flagged: string[]; missing_vital_information: string[];
    retinal_strain_risk_level: 'LOW' | 'MODERATE' | 'CRITICAL' | 'UNKNOWN';
    effective_grade: number | null; grade_disagreement: boolean; notice: string;
  };
  collection_version: string; review_due: string; generation_mode: string;
  retrieval_engine: string; notice: string;
  policy: {id: string; title: string; kind: string; text: string};
  exercise_recommendations: ExerciseRecommendations;
  exercise_suggestions?: ExerciseSuggestionsPayload;
}

export interface PatientAdherence {
  patient_id: string; case_id: string; activation_state: string; last_sync_at: string | null;
  doctor_decision: {final_grade: number | null; reviewed_at: string | null; plan_version: number | null; follow_up_date: string | null};
  patient_entered_observations: Record<string, Array<Record<string, unknown>>>;
}

export type TransferReasonType =
  | "second_opinion"
  | "specialist_needed"
  | "overloaded"
  | "unavailable";

export type TransferRequestStatus =
  | "pending"
  | "accepted"
  | "declined"
  | "cancelled"
  | "expired";

export interface TransferRequestSummary {
  id: string;
  case_id: string;
  from_doctor_id: number;
  to_doctor_id: number;
  from_doctor_name: string;
  to_doctor_name: string;
  patient_name: string;
  patient_id?: string | null;
  ai_grade?: number;
  is_urgent: boolean;
  reason_type: TransferReasonType;
  note: string;
  status: TransferRequestStatus;
  decline_reason?: string;
  created_at: string;
  responded_at?: string | null;
  expires_at: string;
}

export interface User {
  id: number;
  name: string;
  username: string;
  role: Role;
  place_name: string;
  latitude: number;
  longitude: number;
  city: string;
  region: string;
  specialty: string;
  contact_phone: string;
}

export interface PatientCareContext {
  dietary_pattern?: 'unknown' | 'vegetarian' | 'vegan' | 'mixed';
  food_allergies?: string[];
  food_preferences?: string[];
  current_medications?: string[];
  clinician_confirmed_diagnosis?: string;
  recent_vitals?: Record<string, number>;
}

export interface Case {
  id: string;
  patient_id?: string;
  health_worker_id: number;
  health_worker_name?: string;
  assigned_doctor_id: number;
  doctor_name?: string;
  doctor_place?: string;
  routing_note?: string;
  routing_distance_km?: number;
  patient_name: string;
  patient_email?: string | null;
  email_consent?: boolean;
  email_consent_at?: string | null;
  email_opt_out?: boolean;
  patient_email_consent?: boolean;
  patient_mobile: string;
  patient_place: string;
  patient_latitude?: number;
  patient_longitude?: number;
  coordinate_source?: "geocoded" | "device" | "manual";
  geocoding_display_name?: string;
  patient_age: number;
  exercise_context?: ExerciseAssessment;
  care_context?: PatientCareContext;
  diabetes_duration?: number;
  image_path?: string;
  heatmap_path?: string;
  image_file_id?: string;
  original_image_file_id?: string;
  image_variant?: "original" | "enhanced";
  image_enhanced?: boolean;
  enhancement_version?: string;
  heatmap_file_id?: string;
  qc_blur?: number;
  qc_brightness?: number;
  qc_circle?: number;
  qc_passed?: number;
  qc_message?: string;
  ai_grade?: number;
  ai_confidence?: number;
  model_mode?: "trained" | "placeholder";
  model_version?: string;
  explanation_type?: "gradcam" | "retina_bounded_gradcam" | "retina_bounded_gradcam_v2" | "placeholder";
  model_calibrated?: boolean;
  class_probabilities?: Record<string, number>;
  lesion_aware_grading?: boolean;
  lesion_model_version?: string;
  doctor_grade?: number;
  doctor_note?: string;
  invitation_status?: 'no_email_consent' | 'delivery_not_configured' | 'failed' | 'sent' | 'activated';
  care_plan?: SavedCarePlan | null;
  referral_note?: string;
  status: "Pending" | "Reviewed" | "Referred";
  urgent: number;
  simulated: number;
  submitted_at: string;
  updated_at: string;
  notification?: string;
  grade_label?: string;
  doctor_grade_label?: string;
  events?: CaseEvent[];
  forwarded_from_doctor_id?: number;
  forwarded_to_doctor_id?: number;
  forwarded_by?: number;
  forwarded_by_name?: string;
  forward_reason?: string;
  forwarded_at?: string;
  forwarded_recommended?: boolean;
  forward_count?: number;
  warning?: string;
  transferred_from_doctor_id?: number;
  transferred_from_doctor_name?: string;
  transferred_at?: string;
  transfer_reason_type?: TransferReasonType;
  transfer_note?: string;
  open_transfer_request?: TransferRequestSummary | null;
}

export interface CaseEvent {
  id?: number;
  case_id: string;
  actor_id?: number;
  event_type: string;
  detail?: string;
  created_at: string;
  from_doctor_id?: number;
  to_doctor_id?: number;
  forwarded_by?: number;
  reason?: string;
  was_recommended?: boolean;
}

export interface ForwardDoctorOption {
  doctor_id: number;
  name: string;
  hospital: string;
  place_name: string;
  distance_km: number | null;
  pending_cases: number;
  is_at_capacity: boolean;
  is_current: boolean;
  is_recommended: boolean;
}

export interface ForwardOptionsResponse {
  case_id: string;
  current_doctor_id: number;
  location_missing: boolean;
  overflow_threshold: number;
  doctors: ForwardDoctorOption[];
}

export interface TransferOptionsResponse extends ForwardOptionsResponse {
  reason_types: TransferReasonType[];
  open_transfer_request: TransferRequestSummary | null;
}

export interface TransferRequestsResponse {
  incoming: TransferRequestSummary[];
  outgoing: TransferRequestSummary[];
}

export interface SimulationResult {
  total: number;
  distribution: { doctor_id: number; doctor_name: string; place_name: string; assigned: number }[];
  overflow_count: number;
  overflow_threshold: number;
  results: {case_id: string; grade: number; doctor_name: string; routing_note: string}[];
}

export interface EnhancementResult {
  image: string;
  originalQc: { passed: boolean; message: string; issue_codes: string[]; brightness: number; blur: number; circle: number };
  enhancedQc: { passed: boolean; message: string; issue_codes: string[]; brightness: number; blur: number; circle: number };
  eligibleForInference: boolean;
  blockingIssues: string[];
  metadata: { version: string; width: number; height: number; originalSha256: string; enhancedSha256: string };
  warning: string;
}

export interface PublicReport {
  verified: boolean;
  awaiting_doctor_review?: boolean;
  message?: string;
  report_id: string;
  patient_name: string;
  patient_mobile_masked: string;
  patient_age: number;
  patient_place: string;
  diabetes_duration?: number;
  submitted_at: string;
  updated_at: string;
  status: "Pending" | "Reviewed" | "Referred";
  urgent?: boolean;
  ai_grade?: number;
  ai_confidence?: number;
  grade_label?: string;
  doctor_grade?: number;
  doctor_grade_label?: string;
  doctor_name?: string;
  doctor_place?: string;
  doctor_note?: string;
  referral_note?: string;
  routing_note?: string;
  qc_blur?: number;
  qc_brightness?: number;
  qc_circle?: number;
  qc_message?: string;
  model_version?: string;
  model_mode?: "trained" | "placeholder";
  model_calibrated?: boolean;
  explanation_type?: string;
  class_probabilities?: Record<string, number>;
  simulated?: boolean;
  has_photo: boolean;
  has_heatmap: boolean;
}

/** Map an HTTP error response. Never invent "unavailable" for a received status. */
export function httpErrorMessage(status: number, body: Record<string, unknown>, requestUrl: string): string {
  const server = typeof body.error === "string" ? body.error
    : typeof body.message === "string" ? body.message
    : "";
  if (server) return `HTTP ${status}: ${server}`;
  return `HTTP ${status}: Request failed (${requestUrl})`;
}

/** Map a transport failure (no HTTP response). Only path that may say "unavailable". */
export function networkFailureMessage(err: unknown, requestUrl: string): string {
  const detail = err instanceof Error ? err.message : "Network error";
  return `Backend server is unavailable (no response from ${requestUrl}). ${detail}`;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const token = localStorage.getItem("netra_jwt");
  const headers: HeadersInit = { "Content-Type": "application/json", ...(init?.headers || {}) };
  if (token) (headers as Record<string, string>)["Authorization"] = `Bearer ${token}`;
  const requestUrl = `${BASE}${path}`;

  // Draft/RAG can exceed a short timeout; allow callers to override via init.signal.
  const signal = init?.signal ?? AbortSignal.timeout(35000);

  try {
    const res = await fetch(requestUrl, { ...init, headers, signal });
    if (!res.ok) {
      handleExpiredSession(res.status, path);
      const body = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      throw new ApiError(res.status, httpErrorMessage(res.status, body, requestUrl), body);
    }
    return res.json();
  } catch (err: unknown) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "TimeoutError") {
      throw new ApiError(504, `Connection timed out waiting for ${requestUrl}.`);
    }
    throw new ApiError(0, networkFailureMessage(err, requestUrl));
  }
}

async function reqForm<T>(path: string, form: FormData): Promise<T> {
  const token = localStorage.getItem("netra_jwt");
  const headers: HeadersInit = {};
  if (token) (headers as Record<string, string>)["Authorization"] = `Bearer ${token}`;
  const requestUrl = `${BASE}${path}`;

  const signal = AbortSignal.timeout(SUBMISSION_TIMEOUT_MS);
  try {
    const res = await fetch(requestUrl, { method: "POST", body: form, headers, signal });
    if (!res.ok) {
      handleExpiredSession(res.status, path);
      const body = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      throw new ApiError(res.status, httpErrorMessage(res.status, body, requestUrl), body);
    }
    return res.json();
  } catch (err: unknown) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "TimeoutError") {
      throw new ApiError(
        504,
        `Submission timed out waiting for ${requestUrl}. It may still finish in the background. Check My Cases before retrying to avoid a duplicate.`,
      );
    }
    throw new ApiError(0, networkFailureMessage(err, requestUrl));
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public body?: unknown) {
    super(message);
  }
}

/** Authenticated binary blob downloader with automatic Object URL cleanup. */
export async function downloadAuthenticatedBlob(url: string, filename: string): Promise<void> {
  const token = localStorage.getItem("netra_jwt");
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(url, { headers });
  if (!res.ok) {
    throw new ApiError(res.status, `Failed to download file (HTTP ${res.status}).`);
  }
  const blob = await res.blob();
  const blobUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = blobUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
}

/** Fetch an authenticated image as a Blob Object URL with Bearer token. */
export async function fetchAuthenticatedImageBlob(url: string, signal?: AbortSignal): Promise<string> {
  const token = localStorage.getItem("netra_jwt");
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(url, { headers, signal });
  if (!res.ok) {
    throw new ApiError(res.status, `Image could not be retrieved (HTTP ${res.status}).`);
  }
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export const api = {
  login: (username: string, password: string, role: Role) =>
    req<{ token: string; role: Role; name: string; id: number }>("/login", {
      method: "POST",
      body: JSON.stringify({ username, password, role }),
    }),

  logout: () => req<{ ok: boolean }>("/logout", { method: "POST" }),

  me: () => req<User>("/me"),

  hw: {
    profile: () => req<User>("/hw/profile"),
    saveProfile: (profile: Pick<User, 'name' | 'place_name' | 'city' | 'region' | 'specialty' | 'contact_phone' | 'latitude' | 'longitude'>) =>
      req<User>("/hw/profile", { method: "PUT", body: JSON.stringify(profile) }),
    cases: () => req<Case[]>("/hw/cases"),
    patientSummary: (patientId: string) => req<PatientAdherence>(`/v1/health-worker/patients/${encodeURIComponent(patientId)}/summary`),
    caseDetail: (id: string) => req<Case>(`/hw/cases/${id}`),
    geocode: (query: string) => req<{ results: { display_name: string; token: string }[]; attribution: string; usage: string }>(`/hw/geocode?q=${encodeURIComponent(query)}`),
    reverseGeocode: (lat: number, lon: number) =>
      req<{ display_name: string; token: string; provider: string }>(
        `/hw/reverse-geocode?lat=${lat}&lon=${lon}`
      ),
    doctors: () =>
      req<Array<{ id: number; name: string; place_name: string; city: string; region: string; specialty: string; latitude: number; longitude: number; pending_count: number }>>(
        "/hw/doctors"
      ),
    submit: (form: FormData) => reqForm<Case>("/hw/submit", form),
    enhance: (form: FormData) => reqForm<EnhancementResult>("/hw/enhance", form),
    pdfUrl: (id: string) => `${BASE}/hw/cases/${id}/pdf`,
    imageUrl: (id: string, type: "photo" | "original_photo" | "heatmap") =>
      `${BASE}/hw/cases/${id}/image?type=${type}`,
    downloadPdf: (id: string) => downloadAuthenticatedBlob(`${BASE}/hw/cases/${id}/pdf`, `netra_report_${id.slice(0, 8)}.pdf`),
    forwardOptions: (id: string) => req<ForwardOptionsResponse>(`/cases/${id}/forward-options`),
    forward: (id: string, body: { doctor_id: number; reason?: string }) =>
      req<Case>(`/cases/${id}/forward`, { method: "POST", body: JSON.stringify(body) }),
    updatePatientContact: (id: string, body: { patient_email?: string | null; email_consent?: boolean }) =>
      req<Case>(`/cases/${id}/patient-contact`, { method: "PATCH", body: JSON.stringify(body) }),
  },

  doc: {
    profile: () => req<User>("/doc/profile"),
    saveProfile: (profile: Pick<User, 'name' | 'place_name' | 'city' | 'region' | 'specialty' | 'contact_phone' | 'latitude' | 'longitude'>) =>
      req<User>("/doc/profile", { method: "PUT", body: JSON.stringify(profile) }),
    cases: () => req<{ cases: Case[]; pending_count: number }>("/doc/cases"),
    caseDetail: (id: string) => req<Case>(`/doc/cases/${id}`),
    carePlanHistory: (id: string) => req<{plans: SavedCarePlan[]}>(`/doc/cases/${encodeURIComponent(id)}/care-plan-history`),
    review: (id: string, body: {
      action: "review" | "refer";
      doctor_grade?: number;
      doctor_note?: string;
      referral_note?: string;
      care_plan?: Record<string, unknown>;
      suggestion_option_id?: string;
      suggestion_draft_id?: string;
      approve_care_plan?: boolean;
      exercise_context?: ExerciseAssessment;
      care_context?: PatientCareContext;
      exercise_approvals?: Array<{
        exercise_id: string;
        action: 'approve' | 'exclude' | 'override';
        reason?: string;
        confirmed?: boolean;
      }>;
    }) => req<Case>(`/doc/cases/${id}/review`, { method: "POST", body: JSON.stringify(body) }),
    carePlanOptions: (id: string) => req<{options: Array<{id: string; title: string; plan: Record<string, unknown>; sources: Array<{id: string; title: string; url: string; version_date: string}>; available_context: Record<string, unknown>; missing_information: string[]; safety_status: string}>; collection_version: string; review_due: string}>(`/doc/cases/${id}/care-plan-options`),
    generateAiDraft: (id: string, context: {doctor_grade?: number; doctor_note?: string; exercise_context?: ExerciseAssessment; care_context?: PatientCareContext} = {}) => req<AiDraftResponse>(
      `/doc/cases/${encodeURIComponent(id)}/generate-ai-draft`, {
        method: 'POST',
        body: JSON.stringify(context),
        // RAG + exercise policy can exceed the default 35s client timeout.
        signal: AbortSignal.timeout(120_000),
      }),
    exerciseOptions: (id: string, context: {doctor_grade?: number; exercise_context: ExerciseAssessment}) => req<ExerciseRecommendations>(
      `/doc/cases/${encodeURIComponent(id)}/exercise-options`, {method: 'POST', body: JSON.stringify(context)}),
    retryInvitation: (id: string) => req<{ delivery_status: string }>(`/v1/doctor/cases/${id}/retry-invitation`, { method: 'POST' }),
    templatePreview: (grade: number) => req<{template: CareTemplate | null; clinically_validated: boolean; notice: string | null}>(`/v1/doctor/templates/preview?grade=${grade}`),
    setPatientProfile: (patientId: string, values: {treatment_type?: string; literacy_support?: boolean}) => req(`/v1/doctor/patients/${encodeURIComponent(patientId)}/profile`, {method: 'PUT', body: JSON.stringify(values)}),
    patientSummary: (patientId: string) => req<PatientAdherence>(`/v1/doctor/patients/${encodeURIComponent(patientId)}/summary`),
    pdfUrl: (id: string) => `${BASE}/doc/cases/${id}/pdf`,
    imageUrl: (id: string, type: "photo" | "original_photo" | "heatmap") =>
      `${BASE}/doc/cases/${id}/image?type=${type}`,
    downloadPdf: (id: string) => downloadAuthenticatedBlob(`${BASE}/doc/cases/${id}/pdf`, `netra_report_${id.slice(0, 8)}.pdf`),
    transferOptions: (id: string) => req<TransferOptionsResponse>(`/cases/${id}/transfer-options`),
    createTransferRequest: (id: string, body: { doctor_id: number; reason_type: TransferReasonType; note?: string }) =>
      req<TransferRequestSummary>(`/cases/${id}/transfer-request`, { method: "POST", body: JSON.stringify(body) }),
    transferRequests: () => req<TransferRequestsResponse>("/doctor/transfer-requests"),
    acceptTransfer: (id: string) => req<Case>(`/transfer-requests/${id}/accept`, { method: "POST", body: "{}" }),
    declineTransfer: (id: string, body?: { decline_reason?: string }) =>
      req<TransferRequestSummary>(`/transfer-requests/${id}/decline`, { method: "POST", body: JSON.stringify(body || {}) }),
    cancelTransfer: (id: string) =>
      req<TransferRequestSummary>(`/transfer-requests/${id}/cancel`, { method: "POST", body: "{}" }),
  },

  admin: {
    templates: () => req<{templates: CareTemplate[]}>("/v1/admin/templates?limit=100"),
    create: (body: {key: string; scope: string; grade: number | null; profile_tag: string | null; config: Record<string, unknown>}) => req<CareTemplate>("/v1/admin/templates", {method: 'POST', body: JSON.stringify(body)}),
    validateDraft: (body: {key: string; scope: string; grade: number | null; profile_tag: string | null; config: Record<string, unknown>}) => req<{valid: boolean; fields: Record<string, string[]>}>("/v1/admin/templates/validate-draft", {method: 'POST', body: JSON.stringify(body)}),
    revise: (key: string, config: Record<string, unknown>) => req<CareTemplate>(`/v1/admin/templates/${encodeURIComponent(key)}`, {method: 'PUT', body: JSON.stringify({config})}),
    validate: (key: string, version: number, source: string) => req<CareTemplate>(`/v1/admin/templates/${encodeURIComponent(key)}/${version}/validate`, {method: 'POST', body: JSON.stringify({source})}),
    activate: (key: string, version: number) => req<CareTemplate>(`/v1/admin/templates/${encodeURIComponent(key)}/${version}/activate`, {method: 'POST'}),
    audit: () => req<{events: Record<string, unknown>[]}>("/v1/admin/config-audit"),
    preview: (grade: number, treatment: string) => req<Record<string, unknown>>(`/v1/admin/templates/preview-resolved?grade=${grade}&treatment_type=${encodeURIComponent(treatment)}`),
    catalog: () => req<{messages: Array<{language: string; key: string; version: number; text: string; needs_review: boolean}>}>("/v1/admin/catalog"),
    saveMessage: (language: string, key: string, body: {text: string; needs_review: boolean; source: string}) => req(`/v1/admin/catalog/${language}/${encodeURIComponent(key)}`, {method: 'PUT', body: JSON.stringify(body)}),
  },

  simulate: () => req<SimulationResult>("/simulate", { method: "POST" }),
  simulateClear: () => req<{ ok: boolean }>("/simulate/clear", { method: "DELETE" }),
  public: {
    report: (token: string) => req<PublicReport>(`/public/report/${encodeURIComponent(token)}`),
    imageUrl: (token: string, type: "photo" | "heatmap") =>
      `${BASE}/public/report/${encodeURIComponent(token)}/image?type=${type}`,
    pdfUrl: (token: string) => `${BASE}/public/report/${encodeURIComponent(token)}/pdf`,
  },
};
