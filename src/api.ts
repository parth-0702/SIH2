/** api.ts — Typed fetch wrapper for the Netra-Screen backend. */

const BASE = "/api";

export type Role = "health_worker" | "doctor";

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

export interface Case {
  id: string;
  health_worker_id: number;
  health_worker_name?: string;
  assigned_doctor_id: number;
  doctor_name?: string;
  doctor_place?: string;
  routing_note?: string;
  patient_name: string;
  patient_mobile: string;
  patient_place: string;
  patient_age: number;
  diabetes_duration?: number;
  image_path?: string;
  heatmap_path?: string;
  qc_blur?: number;
  qc_brightness?: number;
  qc_circle?: number;
  qc_passed?: number;
  qc_message?: string;
  ai_grade?: number;
  ai_confidence?: number;
  doctor_grade?: number;
  doctor_note?: string;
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
}

export interface CaseEvent {
  id: number;
  case_id: string;
  actor_id?: number;
  event_type: string;
  detail?: string;
  created_at: string;
}

export interface SimulationResult {
  total: number;
  distribution: { doctor_id: number; doctor_name: string; place_name: string; assigned: number }[];
  overflow_count: number;
  overflow_threshold: number;
  results: {case_id: string; grade: number; doctor_name: string; routing_note: string}[];
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const token = localStorage.getItem("netra_jwt");
  const headers: HeadersInit = { "Content-Type": "application/json", ...(init?.headers || {}) };
  if (token) (headers as Record<string, string>)["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${BASE}${path}`, { ...init, headers, signal: init?.signal ?? AbortSignal.timeout(30000) });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const message = body.error || (res.status >= 500 ? "Backend service is unavailable. Please verify the server is running." : "Request failed");
    throw new ApiError(res.status, message, body);
  }
  return res.json();
}

async function reqForm<T>(path: string, form: FormData): Promise<T> {
  const token = localStorage.getItem("netra_jwt");
  const headers: HeadersInit = {};
  if (token) (headers as Record<string, string>)["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${BASE}${path}`, { method: "POST", body: form, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const message = body.error || (res.status >= 500 ? "Backend service is unavailable. Please verify the server is running." : "Request failed");
    throw new ApiError(res.status, message, body);
  }
  return res.json();
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public body?: unknown) {
    super(message);
  }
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
    cases: () => req<Case[]>("/hw/cases"),
    caseDetail: (id: string) => req<Case>(`/hw/cases/${id}`),
    submit: (form: FormData) => reqForm<Case>("/hw/submit", form),
    pdfUrl: (id: string) => `${BASE}/hw/cases/${id}/pdf`,
    imageUrl: (id: string, type: "photo" | "heatmap") =>
      `${BASE}/hw/cases/${id}/image?type=${type}`,
  },

  doc: {
    profile: () => req<User>("/doc/profile"),
    saveProfile: (profile: Pick<User, 'name' | 'place_name' | 'city' | 'region' | 'specialty' | 'contact_phone' | 'latitude' | 'longitude'>) =>
      req<User>("/doc/profile", { method: "PUT", body: JSON.stringify(profile) }),
    cases: () => req<{ cases: Case[]; pending_count: number }>("/doc/cases"),
    caseDetail: (id: string) => req<Case>(`/doc/cases/${id}`),
    review: (id: string, body: {
      action: "review" | "refer";
      doctor_grade?: number;
      doctor_note?: string;
      referral_note?: string;
    }) => req<Case>(`/doc/cases/${id}/review`, { method: "POST", body: JSON.stringify(body) }),
    pdfUrl: (id: string) => `${BASE}/doc/cases/${id}/pdf`,
    imageUrl: (id: string, type: "photo" | "heatmap") =>
      `${BASE}/doc/cases/${id}/image?type=${type}`,
  },

  simulate: () => req<SimulationResult>("/simulate", { method: "POST" }),
  simulateClear: () => req<{ ok: boolean }>("/simulate/clear", { method: "DELETE" }),
};
