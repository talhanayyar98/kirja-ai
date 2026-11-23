"use client";

/**
 * The upload form: file, output language, and the wait while the backend analyses it.
 *
 * On success the analysis goes into the in-memory letter store and the browser moves to
 * /letter. A failure shows the backend's message and keeps the chosen file, so the user
 * can try again or pick another one.
 */
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { UploadDropzone } from "@/components/upload/UploadDropzone";
import { analyzeLetter, type OutputLanguage } from "@/lib/api-client";
import { setCurrentLetter } from "@/lib/letter-store";

// Typed as a Record so that a language added to the backend's OutputLanguage breaks the
// type check here until it has a name. Each name is written in its own language, with
// the English name for everyone else.
const LANGUAGE_NAMES: Record<OutputLanguage, string> = {
  en: "English",
  fi: "Suomi (Finnish)",
  sv: "Svenska (Swedish)",
  uk: "Українська (Ukrainian)",
  ru: "Русский (Russian)",
  et: "Eesti (Estonian)",
  ar: "العربية (Arabic)",
};

// What app/pipeline.py does, in order. The backend answers in one response, so the page
// cannot know which step is running; it lists them all instead of faking a progress bar.
const PROCESSING_STEPS = [
  "Reading the text: the PDF's own text, or OCR on the server",
  "Replacing personal data with placeholders",
  "Analysing the redacted text with AI",
  "Checking every date, amount and quote against the letter",
];

type FormState =
  { kind: "idle" } | { kind: "analysing"; startedAt: number } | { kind: "failed"; message: string };

export function UploadForm() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState<OutputLanguage>("en");
  const [state, setState] = useState<FormState>({ kind: "idle" });
  const requestRef = useRef<AbortController | null>(null);

  // If the user leaves the page mid-request, cancel it: otherwise its answer would
  // still arrive and send them to /letter.
  useEffect(() => () => requestRef.current?.abort(), []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (file === null) {
      setState({ kind: "failed", message: "Choose a letter to analyse first." });
      return;
    }
    const controller = new AbortController();
    requestRef.current = controller;
    setState({ kind: "analysing", startedAt: Date.now() });
    try {
      const response = await analyzeLetter(file, language, controller.signal);
      setCurrentLetter({ response, outputLanguage: language });
      router.push("/letter");
    } catch (error: unknown) {
      if (controller.signal.aborted) {
        return;
      }
      setState({ kind: "failed", message: describeError(error) });
    }
  }

  function handleFileChange(chosen: File) {
    setFile(chosen);
    // A message about the previous file no longer applies.
    setState({ kind: "idle" });
  }

  function handleLanguageChange(value: string) {
    if (isOutputLanguage(value)) {
      setLanguage(value);
    }
  }

  const isAnalysing = state.kind === "analysing";

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-6" aria-busy={isAnalysing}>
      <UploadDropzone file={file} onFileChange={handleFileChange} disabled={isAnalysing} />

      <div className="flex flex-col gap-1">
        <label htmlFor="output-language" className="font-medium">
          Explain the letter in
        </label>
        <select
          id="output-language"
          value={language}
          onChange={(event) => handleLanguageChange(event.target.value)}
          disabled={isAnalysing}
          className="w-full max-w-xs rounded border border-neutral-400 bg-background px-3 py-2 dark:border-neutral-600"
        >
          {Object.entries(LANGUAGE_NAMES).map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
      </div>

      <button
        type="submit"
        disabled={isAnalysing}
        className="self-start rounded bg-blue-700 px-5 py-2 font-medium text-white hover:bg-blue-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 disabled:cursor-not-allowed disabled:bg-neutral-500"
      >
        {isAnalysing ? "Analysing…" : "Analyse letter"}
      </button>

      {/* Always in the page, so screen readers announce it when the text appears; a live
          region inserted together with its text is often not announced. */}
      <p role="status" className="sr-only">
        {isAnalysing ? "Analysing your letter. This can take a while." : ""}
      </p>
      {state.kind === "analysing" && <ProcessingSteps startedAt={state.startedAt} />}
      {state.kind === "failed" && (
        <p role="alert" className="text-red-700 dark:text-red-400">
          {state.message}
        </p>
      )}
    </form>
  );
}

function ProcessingSteps({ startedAt }: { startedAt: number }) {
  const elapsedSeconds = useElapsedSeconds(startedAt);
  return (
    <section
      aria-labelledby="processing-heading"
      className="rounded-lg border border-neutral-300 p-4 dark:border-neutral-700"
    >
      {/* Not a live region: the counter would interrupt a screen reader every second. */}
      <h2 id="processing-heading" className="font-medium">
        Analysing your letter
      </h2>
      <p className="text-sm text-neutral-700 dark:text-neutral-300">
        {elapsedSeconds} s so far. The server works through these steps:
      </p>
      <ol className="mt-3 list-decimal space-y-1 pl-6">
        {PROCESSING_STEPS.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
    </section>
  );
}

function useElapsedSeconds(startedAt: number): number {
  const [now, setNow] = useState(startedAt);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return Math.floor((now - startedAt) / 1000);
}

function isOutputLanguage(value: string): value is OutputLanguage {
  return Object.hasOwn(LANGUAGE_NAMES, value);
}

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : "Unknown error.";
}
