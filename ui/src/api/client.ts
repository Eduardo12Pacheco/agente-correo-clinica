import type { LoginResponse, Me, Problem } from "@/api/types";

export const API_BASE = "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly problem: Problem | null;

  constructor(status: number, problem: Problem | null, message?: string) {
    super(message ?? problem?.detail ?? `HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.problem = problem;
  }
}

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

export function getCsrfToken(): string | null {
  return csrfToken;
}

function emitAuthExpired(): void {
  window.dispatchEvent(new CustomEvent("auth:expired"));
}

async function parseProblem(response: Response): Promise<Problem | null> {
  try {
    const data: unknown = await response.json();
    if (typeof data === "object" && data !== null && "title" in data) {
      return data as Problem;
    }
    return null;
  } catch {
    return null;
  }
}

export interface FetchOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  skipAuthEvent?: boolean;
}

export async function fetchJson<T>(path: string, options: FetchOptions = {}): Promise<T> {
  const { body, skipAuthEvent, headers, ...rest } = options;
  const method = (rest.method ?? "GET").toUpperCase();
  const requestHeaders = new Headers(headers);
  requestHeaders.set("Accept", "application/json");
  if (body !== undefined) {
    requestHeaders.set("Content-Type", "application/json");
  }
  if (method !== "GET" && csrfToken) {
    requestHeaders.set("X-CSRF-Token", csrfToken);
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...rest,
    method,
    headers: requestHeaders,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 401) {
    if (!skipAuthEvent) {
      emitAuthExpired();
    }
    throw new ApiError(401, await parseProblem(response));
  }
  if (!response.ok) {
    throw new ApiError(response.status, await parseProblem(response));
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  const result = await fetchJson<LoginResponse>("/auth/login", {
    method: "POST",
    body: { username, password },
    skipAuthEvent: true,
  });
  setCsrfToken(result.csrf_token);
  return result;
}

export async function logout(): Promise<void> {
  await fetchJson<void>("/auth/logout", { method: "POST" });
  setCsrfToken(null);
}

export async function me(): Promise<Me> {
  const result = await fetchJson<Me>("/auth/me");
  setCsrfToken(result.csrf_token);
  return result;
}

/** Fetch a plain-text endpoint (message source) with the session cookie. */
export async function fetchText(path: string): Promise<string> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "GET",
    headers: { Accept: "text/plain" },
    credentials: "same-origin",
  });
  if (response.status === 401) {
    emitAuthExpired();
    throw new ApiError(401, await parseProblem(response));
  }
  if (!response.ok) {
    throw new ApiError(response.status, await parseProblem(response));
  }
  return response.text();
}
