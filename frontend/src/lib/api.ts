const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(
  /\/$/,
  "",
);
const API_ORIGIN = (() => {
  try {
    return new URL(API_BASE, globalThis.location?.origin || "http://localhost")
      .origin;
  } catch {
    return "";
  }
})();
export class ApiError extends Error {
  status: number;
  constructor(message: string, status = 0) {
    super(message);
    this.status = status;
  }
}
/** Fetch the anonymous token. The API also sets/rotates the readable signai_csrf cookie. */
export async function csrfToken(): Promise<string | undefined> {
  try {
    const response = await fetch(`${API_BASE}/auth/csrf`, {
      credentials: "include",
    });
    if (!response.ok) return undefined;
    const data = (await response.json()) as { csrf_token?: string };
    return data.csrf_token;
  } catch {
    return undefined;
  }
}
async function request(path: string, init: RequestInit): Promise<Response> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type"))
    headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const token = await csrfToken();
    if (token) headers.set("X-CSRF-Token", token);
  }
  try {
    const url = path.startsWith("http") ? path : `${API_BASE}${path}`;
    return await fetch(url, {
      ...init,
      method,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError(
      "The SignAI service is unavailable. Check your connection or try again.",
    );
  }
}
async function parseResponse(response: Response): Promise<unknown> {
  const text = await response.text();
  try {
    return text ? JSON.parse(text) : undefined;
  } catch {
    return undefined;
  }
}
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await request(path, init);
  const data = await parseResponse(response);
  if (!response.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? String((data as { detail?: unknown }).detail)
        : "";
    throw new ApiError(
      detail ||
        (response.status === 401
          ? "Your session has expired. Please sign in again."
          : "We could not complete that request safely."),
      response.status,
    );
  }
  return data as T;
}
export async function rootApiResult<T>(
  path: string,
): Promise<{ status: number; data?: T }> {
  const response = await request(`${API_ORIGIN}${path}`, {});
  return {
    status: response.status,
    data: (await parseResponse(response)) as T | undefined,
  };
}
export async function apiBlob(
  path: string,
  init: RequestInit = {},
): Promise<Blob> {
  const response = await request(path, init);
  if (!response.ok) {
    let detail = "";
    try {
      const data = (await response.json()) as { detail?: unknown };
      detail = data.detail ? String(data.detail) : "";
    } catch {
      /* non-JSON error */
    }
    throw new ApiError(
      detail || "Speech is unavailable right now. Try again later.",
      response.status,
    );
  }
  return response.blob();
}
export const apiBase = API_BASE;
export type User = { id: string; email: string; display_name?: string | null };
export type Session = {
  id: string;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  labels: string[];
  confidences?: (number | null)[];
  corrections?: string[];
  generated_text?: string | null;
  language?: string;
  model_version?: string | null;
};
export type SessionsPage = {
  items: Session[];
  total: number;
  page: number;
  page_size: number;
  has_next: boolean;
};
export type DependencyStatus = {
  configured: boolean;
  available: boolean;
  reason: string | null;
};
export type ReadyOut = {
  ready: boolean;
  database: DependencyStatus;
  recognition: DependencyStatus;
  llm: DependencyStatus;
  tts: DependencyStatus;
};
export type RecognitionStatus = {
  available: boolean;
  model_loaded: boolean;
  model_version?: string | null;
  reason?: string | null;
  vocabulary: string[];
};
export type RecognitionConfig = {
  language: string;
  vocabulary: string[];
  confidence_threshold: number;
  feature_dimensions: number;
  architecture: string;
  model_available: boolean;
  detail: string;
};
export type RecognitionPrediction = {
  label: string | null;
  confidence: number | null;
  status: "recognized" | "unknown" | "unavailable";
  stable: boolean;
  stable_label: string | null;
  stable_confidence: number | null;
  recognition_latency_ms?: number;
};
export type RefineResponse = {
  original_labels: string[];
  proposed_text: string;
  uncertainty: number | null;
  explanation: string;
};
export type UserSettings = {
  display_name: string;
  recognition_language: string;
  preferred_voice: string | null;
  speech_language: string | null;
  speech_enabled: boolean;
  theme: string;
  session_history_enabled: boolean;
};
