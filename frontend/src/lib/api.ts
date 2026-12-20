import axios from "axios";

export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");

export const api = axios.create({
  baseURL: apiBaseUrl,
  timeout: 15000,
  headers: { "Content-Type": "application/json" },
});

export interface HealthResponse {
  status: "ok" | "degraded";
  version: string;
  environment: string;
  ruleset_version: string;
  rules_loaded: number;
  database: "ok" | "unavailable";
  integrations: Record<string, boolean>;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await api.get<HealthResponse>("/health", { signal });
  return response.data;
}
