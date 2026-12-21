import type {
  ApplicationUpdateResponse,
  ApplicationValue,
  ApplicationView,
  AssessmentSummary,
  AuthResponse,
  DocumentReadStatus,
  DocumentType,
  DocumentUploadResponse,
  FactCatalog,
  FactName,
  FactValue,
  HealthResponse,
  InputMode,
  NotificationList,
  ObservationInput,
  ScenarioView,
  SessionView,
  SimulationResult,
  SpeechStatus,
  SpokenFieldValue,
  TurnResponse,
  UnderstandingStatus,
  UserView,
  VoiceTurnResponse,
} from "./types";
import { prepareVoice } from "./wav";

export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");

const REQUEST_TIMEOUT_MS = 15000;
const VOICE_TIMEOUT_MS = 45000;

let authToken: string | null = null;

export function setAuthToken(token: string | null): void {
  authToken = token;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

interface ErrorBody {
  error?: { code?: string; message?: string };
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  signal?: AbortSignal,
  timeoutMs = REQUEST_TIMEOUT_MS,
): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  const onAbort = () => controller.abort();
  signal?.addEventListener("abort", onAbort);
  try {
    const response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        ...(typeof init.body === "string" ? { "Content-Type": "application/json" } : {}),
        Accept: "application/json",
        ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
        ...init.headers,
      },
    });
    if (response.status === 204) {
      return undefined as T;
    }
    const body: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      const error = (body as ErrorBody | null)?.error;
      throw new ApiError(response.status, error?.code ?? "http_error", error?.message ?? response.statusText);
    }
    return body as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (controller.signal.aborted && !signal?.aborted) {
      throw new ApiError(0, "timeout", "The assessment service took too long to respond.");
    }
    if (signal?.aborted) throw error;
    throw new ApiError(0, "network_error", "The assessment service is not reachable.");
  } finally {
    window.clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return request<HealthResponse>("/health", {}, signal);
}

export function fetchCatalog(signal?: AbortSignal): Promise<FactCatalog> {
  return request<FactCatalog>("/sessions/catalog", {}, signal);
}

export function createSession(): Promise<SessionView> {
  return request<SessionView>("/sessions", { method: "POST" });
}

export function getSession(id: string): Promise<SessionView> {
  return request<SessionView>(`/sessions/${encodeURIComponent(id)}`);
}

export function deleteSession(id: string): Promise<void> {
  return request<void>(`/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export function sendMessage(id: string, text: string, inputMode: InputMode, language?: string): Promise<TurnResponse> {
  return request<TurnResponse>(`/sessions/${encodeURIComponent(id)}/messages`, {
    method: "POST",
    body: JSON.stringify({ text, input_mode: inputMode, language }),
  });
}

export function fetchUnderstandingStatus(signal?: AbortSignal): Promise<UnderstandingStatus> {
  return request<UnderstandingStatus>("/understanding/status", {}, signal);
}

export function sendAnswer(
  id: string,
  fact: FactName,
  value: FactValue,
  declaredUnknown = false,
): Promise<TurnResponse> {
  return request<TurnResponse>(`/sessions/${encodeURIComponent(id)}/answers`, {
    method: "POST",
    body: JSON.stringify({ fact, value, declared_unknown: declaredUnknown }),
  });
}

export function editFact(id: string, fact: FactName, value: FactValue): Promise<TurnResponse> {
  return request<TurnResponse>(`/sessions/${encodeURIComponent(id)}/facts/${fact}`, {
    method: "PATCH",
    body: JSON.stringify({ value }),
  });
}

export function sendObservation(id: string, observation: ObservationInput): Promise<TurnResponse> {
  return request<TurnResponse>(`/sessions/${encodeURIComponent(id)}/observations`, {
    method: "POST",
    body: JSON.stringify(observation),
  });
}

export function fetchSpeechStatus(signal?: AbortSignal): Promise<SpeechStatus> {
  return request<SpeechStatus>("/speech/status", {}, signal);
}

export async function fetchSpokenAudio(text: string, language: string, signal?: AbortSignal): Promise<Blob> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 25000);
  const onAbort = () => controller.abort();
  signal?.addEventListener("abort", onAbort);
  try {
    const response = await fetch(`${apiBaseUrl}/speech/speak`, {
      method: "POST",
      signal: controller.signal,
      headers: { "Content-Type": "application/json", Accept: "audio/wav" },
      body: JSON.stringify({ text, language }),
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as ErrorBody | null;
      throw new ApiError(response.status, body?.error?.code ?? "http_error", body?.error?.message ?? response.statusText);
    }
    return await response.blob();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (signal?.aborted) throw error;
    throw new ApiError(0, controller.signal.aborted ? "timeout" : "network_error", "Read-aloud is not reachable.");
  } finally {
    window.clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

function audioFilename(type: string): string {
  if (type.includes("mp4") || type.includes("m4a") || type.includes("aac")) return "speech.m4a";
  if (type.includes("ogg")) return "speech.ogg";
  if (type.includes("wav")) return "speech.wav";
  return "speech.webm";
}

export async function sendVoice(id: string, recording: Blob, language: string): Promise<VoiceTurnResponse> {
  const audio = await prepareVoice(recording);
  const form = new FormData();
  form.append("audio", audio, audioFilename(audio.type));
  form.append("language", language);
  return request<VoiceTurnResponse>(
    `/sessions/${encodeURIComponent(id)}/voice`,
    { method: "POST", body: form },
    undefined,
    VOICE_TIMEOUT_MS,
  );
}

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) });

export function register(phone: string, pin: string, name: string, language: string): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/register", { method: "POST", ...json({ phone, pin, name, language, consent: true }) });
}

export function login(phone: string, pin: string): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/login", { method: "POST", ...json({ phone, pin }) });
}

export function fetchMe(): Promise<UserView> {
  return request<UserView>("/me");
}

export function updateMe(changes: { name?: string; language?: string }): Promise<UserView> {
  return request<UserView>("/me", { method: "PATCH", ...json(changes) });
}

export function deleteMe(): Promise<void> {
  return request<void>("/me", { method: "DELETE" });
}

export function exportMe(): Promise<unknown> {
  return request<unknown>("/me/export");
}

export function listAssessments(): Promise<AssessmentSummary[]> {
  return request<AssessmentSummary[]>("/me/assessments");
}

export function saveAssessment(sessionId: string, title?: string): Promise<AssessmentSummary> {
  return request<AssessmentSummary>("/me/assessments", { method: "POST", ...json({ session_id: sessionId, title }) });
}

export function deleteAssessment(id: string): Promise<void> {
  return request<void>(`/me/assessments/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export function resumeAssessment(id: string): Promise<SessionView> {
  return request<SessionView>(`/me/assessments/${encodeURIComponent(id)}/resume`, { method: "POST" });
}

export function fetchNotifications(): Promise<NotificationList> {
  return request<NotificationList>("/me/notifications");
}

export function markNotificationsRead(ids?: string[]): Promise<{ updated: number }> {
  return request<{ updated: number }>("/me/notifications/read", { method: "POST", ...json({ ids: ids ?? null }) });
}

export function fetchScenarios(): Promise<ScenarioView[]> {
  return request<ScenarioView[]>("/policy/scenarios");
}

export function simulatePolicy(scenario: string): Promise<SimulationResult> {
  return request<SimulationResult>("/me/policy-simulations", { method: "POST", ...json({ scenario }) });
}

const UPLOAD_TIMEOUT_MS = 90000;

export function uploadDocument(id: string, file: File, documentType?: DocumentType): Promise<DocumentUploadResponse> {
  const form = new FormData();
  form.append("file", file, file.name || "document");
  if (documentType) form.append("document_type", documentType);
  return request<DocumentUploadResponse>(
    `/sessions/${encodeURIComponent(id)}/documents`,
    { method: "POST", body: form },
    undefined,
    UPLOAD_TIMEOUT_MS,
  );
}

export function applyDocument(id: string, documentId: string, facts?: FactName[]): Promise<TurnResponse> {
  return request<TurnResponse>(`/sessions/${encodeURIComponent(id)}/documents/${encodeURIComponent(documentId)}/apply`, {
    method: "POST",
    body: JSON.stringify(facts ? { facts } : {}),
  });
}

export function removeDocument(id: string, documentId: string): Promise<SessionView> {
  return request<SessionView>(`/sessions/${encodeURIComponent(id)}/documents/${encodeURIComponent(documentId)}`, {
    method: "DELETE",
  });
}

export function fetchDocumentStatus(signal?: AbortSignal): Promise<DocumentReadStatus> {
  return request<DocumentReadStatus>("/documents/status", {}, signal);
}

export async function downloadReadinessPack(id: string): Promise<{ blob: Blob; fileName: string }> {
  const response = await fetch(`${apiBaseUrl}/sessions/${encodeURIComponent(id)}/report.pdf`, {
    headers: { Accept: "application/pdf" },
  });
  if (!response.ok) {
    throw new ApiError(response.status, "report_failed", response.statusText);
  }
  const disposition = response.headers.get("content-disposition") ?? "";
  const match = /filename="([^"]+)"/.exec(disposition);
  return { blob: await response.blob(), fileName: match?.[1] ?? "karigar-saathi-draft.pdf" };
}

export function fetchApplication(id: string, signal?: AbortSignal): Promise<ApplicationView> {
  return request<ApplicationView>(`/sessions/${encodeURIComponent(id)}/application`, {}, signal);
}

export function saveApplication(
  id: string,
  values: Record<string, ApplicationValue>,
  spoken: string[],
): Promise<ApplicationUpdateResponse> {
  return request<ApplicationUpdateResponse>(`/sessions/${encodeURIComponent(id)}/application`, {
    method: "PUT",
    body: JSON.stringify({ values, spoken }),
  });
}

export async function speakApplicationField(
  id: string,
  field: string,
  recording: Blob,
  language: string,
): Promise<SpokenFieldValue> {
  const audio = await prepareVoice(recording);
  const form = new FormData();
  form.append("audio", audio, audioFilename(audio.type));
  form.append("language", language);
  return request<SpokenFieldValue>(
    `/sessions/${encodeURIComponent(id)}/application/${encodeURIComponent(field)}/voice`,
    { method: "POST", body: form },
    undefined,
    VOICE_TIMEOUT_MS,
  );
}

export function heardApplicationField(id: string, field: string, transcript: string): Promise<SpokenFieldValue> {
  return request<SpokenFieldValue>(
    `/sessions/${encodeURIComponent(id)}/application/${encodeURIComponent(field)}/heard`,
    { method: "POST", body: JSON.stringify({ transcript }) },
  );
}

export async function downloadApplication(id: string): Promise<{ blob: Blob; fileName: string }> {
  const response = await fetch(`${apiBaseUrl}/sessions/${encodeURIComponent(id)}/application.pdf`, {
    headers: { Accept: "application/pdf" },
  });
  if (!response.ok) {
    throw new ApiError(response.status, "application_failed", response.statusText);
  }
  const disposition = response.headers.get("content-disposition") ?? "";
  const match = /filename="([^"]+)"/.exec(disposition);
  return { blob: await response.blob(), fileName: match?.[1] ?? "karigar-saathi-reg01-draft.pdf" };
}
