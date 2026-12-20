import type {
  FactCatalog,
  FactName,
  FactValue,
  HealthResponse,
  InputMode,
  ObservationInput,
  SessionView,
  SpeechStatus,
  TurnResponse,
  VoiceTurnResponse,
} from "./types";

export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");

const REQUEST_TIMEOUT_MS = 15000;
const VOICE_TIMEOUT_MS = 45000;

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

export function sendMessage(id: string, text: string, inputMode: InputMode): Promise<TurnResponse> {
  return request<TurnResponse>(`/sessions/${encodeURIComponent(id)}/messages`, {
    method: "POST",
    body: JSON.stringify({ text, input_mode: inputMode }),
  });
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

function audioFilename(type: string): string {
  if (type.includes("mp4") || type.includes("m4a") || type.includes("aac")) return "speech.m4a";
  if (type.includes("ogg")) return "speech.ogg";
  if (type.includes("wav")) return "speech.wav";
  return "speech.webm";
}

export function sendVoice(id: string, audio: Blob, language: string): Promise<VoiceTurnResponse> {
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
