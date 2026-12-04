/**
 * Typed fetch wrapper: the only place in the frontend that calls the backend.
 *
 * Response types come from api-types.ts, which is generated from FastAPI's OpenAPI schema
 * (`make gen-types`). A change to a backend contract therefore breaks the frontend's type
 * check instead of failing at runtime.
 */
import type { components } from "./api-types";

export type HealthResponse = components["schemas"]["HealthResponse"];
export type AnalyzeLetterResponse = components["schemas"]["AnalyzeLetterResponse"];
export type LetterAnalysis = components["schemas"]["LetterAnalysis"];
export type OutputLanguage = components["schemas"]["Body_analyzeLetter"]["output_language"];
export type Redaction = components["schemas"]["Redaction"];
export type PiiType = Redaction["type"];
export type ChatRequest = components["schemas"]["ChatRequest"];
export type ChatMessage = components["schemas"]["ChatMessage"];
export type ChatAnswer = components["schemas"]["ChatAnswer"];
export type Citation = ChatAnswer["citations"][number];
export type ReplyDraft = components["schemas"]["ReplyDraft"];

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

async function request(path: string, init: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch (error) {
    // A cancelled request is not a failure; let the caller recognise and ignore it.
    if (isAbortError(error)) {
      throw error;
    }
    throw new ApiError(`Could not reach the backend at ${API_URL}.`, null, { cause: error });
  }

  if (!response.ok) {
    throw new ApiError(await readErrorMessage(path, response), response.status);
  }
  return response;
}

async function requestJson<T>(path: string, init: RequestInit): Promise<T> {
  const response = await request(path, init);
  // Trusted cast: the backend validates every response against the same Pydantic model
  // these types are generated from.
  return (await response.json()) as T;
}

function jsonPost(body: unknown, signal?: AbortSignal): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  };
}

/** What to tell the user about a failed call. */
export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Unknown error.";
}

/**
 * The backend's own message for a failed request, or a generic one.
 *
 * The endpoints and the upload size limit answer errors with {"detail": "<message>"},
 * and those messages are written for the user ("The file is not a PDF, PNG or JPEG").
 * FastAPI's request validation errors carry a list in `detail` instead; they mean this
 * client sent a malformed request, so the generic message is the honest one.
 */
async function readErrorMessage(path: string, response: Response): Promise<string> {
  const generic = `The backend answered ${path} with HTTP ${response.status}.`;
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    // Not JSON (a proxy's HTML error page, for example): nothing more specific to show.
    return generic;
  }
  return detailMessage(body) ?? generic;
}

function detailMessage(body: unknown): string | null {
  if (typeof body === "object" && body !== null && "detail" in body) {
    return typeof body.detail === "string" ? body.detail : null;
  }
  return null;
}

/** GET /health: whether the API is up and can reach its database. */
export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", { signal });
}

/**
 * POST /letters/analyze: read the letter, hide personal data, and analyse it.
 *
 * `outputLanguage` is the language the summary and descriptions are written in.
 */
export function analyzeLetter(
  file: File,
  outputLanguage: OutputLanguage,
  signal?: AbortSignal,
): Promise<AnalyzeLetterResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("output_language", outputLanguage);
  // No Content-Type header: for a FormData body the browser sets it, with the multipart
  // boundary that the server needs to split the parts.
  return requestJson<AnalyzeLetterResponse>("/letters/analyze", {
    method: "POST",
    body: form,
    signal,
  });
}

/** POST /chat: an answer with citations, or a refusal. */
export function askAboutLetter(request: ChatRequest, signal?: AbortSignal): Promise<ChatAnswer> {
  return requestJson<ChatAnswer>("/chat", jsonPost(request, signal));
}

/** POST /actions/ics: the verified deadlines as a calendar file. */
export async function createCalendar(
  analysis: LetterAnalysis,
  signal?: AbortSignal,
): Promise<Blob> {
  const response = await request("/actions/ics", jsonPost({ analysis }, signal));
  return response.blob();
}

/** POST /actions/reply-draft: a draft reply or a checklist, in Finnish and the user's language. */
export function draftReply(
  redactedText: string,
  analysis: LetterAnalysis,
  outputLanguage: OutputLanguage,
  signal?: AbortSignal,
): Promise<ReplyDraft> {
  const body: components["schemas"]["ReplyDraftRequest"] = {
    letter: { redacted_text: redactedText, analysis },
    output_language: outputLanguage,
  };
  return requestJson<ReplyDraft>("/actions/reply-draft", jsonPost(body, signal));
}
