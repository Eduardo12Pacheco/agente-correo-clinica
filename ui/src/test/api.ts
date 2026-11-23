import { vi } from "vitest";

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export function problem(status: number, code: string, detail = ""): Response {
  return new Response(
    JSON.stringify({ type: "about:blank", title: code, status, detail, code }),
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
}

export interface ApiCall {
  url: string;
  method: string;
  body: unknown;
}

export type ApiHandler = (call: ApiCall) => Response | undefined;

/**
 * Install a fetch stub that dispatches requests to one handler.  Unmatched
 * requests throw so a feature can never silently pass against missing data.
 */
export function installApi(handler: ApiHandler): ApiCall[] {
  const calls: ApiCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      let body: unknown;
      if (typeof init?.body === "string") {
        try {
          body = JSON.parse(init.body);
        } catch {
          body = init.body;
        }
      }
      const call: ApiCall = { url, method, body };
      calls.push(call);
      const response = handler(call);
      if (!response) {
        throw new Error(`unmatched request: ${method} ${url}`);
      }
      return response;
    }),
  );
  return calls;
}

export function urlPath(url: string): string {
  return new URL(url, "http://localhost").pathname;
}

export function queryOf(url: string): URLSearchParams {
  return new URL(url, "http://localhost").searchParams;
}
