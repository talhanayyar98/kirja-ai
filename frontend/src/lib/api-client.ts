/**
 * Typed fetch wrapper: the only place in the frontend that calls the backend.
 *
 * Response types come from api-types.ts, which is generated from FastAPI's OpenAPI schema
 * (`make gen-types`). A change to a backend contract therefore breaks the frontend's type
 * check instead of failing at runtime.
 */
import type { components } from "./api-types";

export type HealthResponse = components["schemas"]["HealthResponse"];

/** A failed backend call. `status` is null when no HTTP response arrived at all. */
export class ApiError extends Error {
  readonly status: number | null;

  constructor(message: string, status: number | null, options?: ErrorOptions) {
    super(message, options);
    this.name = "ApiError";
    this.status = status;
  }
}

const API_URL = readApiUrl();

function readApiUrl(): string {
  // Must be a direct `process.env.NEXT_PUBLIC_...` access: Next.js inlines the value at
  // build time and cannot inline dynamic lookups.
  const url = process.env.NEXT_PUBLIC_API_URL;
  if (!url) {
    throw new Error(
      "NEXT_PUBLIC_API_URL is not set. Copy frontend/.env.example to frontend/.env.local.",
    );
  }
  return url.replace(/\/+$/, "");
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      signal,
      headers: { Accept: "application/json" },
    });
  } catch (error) {
    // A cancelled request is not a failure; let the caller recognise and ignore it.
    if (isAbortError(error)) {
      throw error;
    }
    throw new ApiError(`Could not reach the backend at ${API_URL}.`, null, { cause: error });
  }

  if (!response.ok) {
    throw new ApiError(
      `The backend answered ${path} with HTTP ${response.status}.`,
      response.status,
    );
  }
  // Trusted cast: the backend validates every response against the same Pydantic model
  // these types are generated from.
  return (await response.json()) as T;
}

/** GET /health: whether the API is up and can reach its database. */
export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return getJson<HealthResponse>("/health", signal);
}
