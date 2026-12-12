"use client";

/**
 * The upload form: file, output language, and the wait while the backend analyses it.
 *
 * On success the analysis goes into the in-memory letter store and the browser moves to
 * /letter. A failure shows the backend's message and keeps the chosen file, so the user
 * can try again or pick another one.
 */
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/common/Button";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import {
  ArrowRightIcon,
  ChevronDownIcon,
  FileIcon,
  GlobeIcon,
  LockIcon,
  ShieldIcon,
  SparklesIcon,
  SpinnerIcon,
} from "@/components/common/icons";
import { IconTile } from "@/components/common/IconTile";
import { INPUT_STYLE } from "@/components/common/styles";
import { UploadDropzone } from "@/components/upload/UploadDropzone";
import { analyzeLetter, errorMessage, type OutputLanguage } from "@/lib/api-client";
import { describeLanguage, isOutputLanguage, OUTPUT_LANGUAGES } from "@/lib/languages";
import { setCurrentLetter } from "@/lib/letter-store";
import { useCancelOnUnmount } from "@/lib/use-cancel-on-unmount";

// What app/pipeline.py does, in order. The backend answers in one response, so the page
// cannot know which step is running; it lists them all instead of faking a progress bar.
const PROCESSING_STEPS: { text: string; icon: ReactNode }[] = [
  {
    text: "Reading the text: the PDF's own text, or OCR on the server",
    icon: <FileIcon />,
  },
  { text: "Replacing personal data with placeholders", icon: <LockIcon /> },
  { text: "Analysing the redacted text with AI", icon: <SparklesIcon /> },
  { text: "Checking every date, amount and quote against the letter", icon: <ShieldIcon /> },
];

type FormState =
  { kind: "idle" } | { kind: "analysing"; startedAt: number } | { kind: "failed"; message: string };

export function UploadForm() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState<OutputLanguage>("en");
  const [state, setState] = useState<FormState>({ kind: "idle" });
  const startRequest = useCancelOnUnmount();

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (file === null) {
      setState({ kind: "failed", message: "Choose a letter to analyse first." });
      return;
    }
    const controller = startRequest();
    setState({ kind: "analysing", startedAt: Date.now() });
    try {
      const response = await analyzeLetter(file, language, controller.signal);
      setCurrentLetter({ response, outputLanguage: language });
      router.push("/letter");
    } catch (error: unknown) {
      if (controller.signal.aborted) {
        return;
      }
      setState({ kind: "failed", message: errorMessage(error) });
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

      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex flex-col gap-1.5 sm:w-72">
          <label htmlFor="output-language" className="text-sm font-medium">
            Explain the letter in
          </label>
          {/* A native select, so every browser and assistive technology knows how to use
              it; the globe and the arrow are drawn over it and let clicks pass through. */}
          <div className="relative">
            <GlobeIcon className="pointer-events-none absolute top-1/2 left-3.5 size-4.5 -translate-y-1/2 text-slate-500" />
            <select
              id="output-language"
              value={language}
              onChange={(event) => handleLanguageChange(event.target.value)}
              disabled={isAnalysing}
              className={`w-full appearance-none pr-10 pl-10 ${INPUT_STYLE}`}
            >
              {OUTPUT_LANGUAGES.map((code) => (
                <option key={code} value={code}>
                  {describeLanguage(code)}
                </option>
              ))}
            </select>
            <ChevronDownIcon className="pointer-events-none absolute top-1/2 right-3.5 size-4.5 -translate-y-1/2 text-slate-500" />
          </div>
        </div>

        {/* The wrapper lines the button up with the select; the button itself keeps its width. */}
        <div>
          <Button type="submit" disabled={isAnalysing}>
            {isAnalysing ? (
              <>
                <SpinnerIcon className="size-4.5" />
                Analysing…
              </>
            ) : (
              <>
                Analyse letter
                <ArrowRightIcon className="size-4.5" />
              </>
            )}
          </Button>
        </div>
      </div>

      {/* Always in the page, so screen readers announce it when the text appears; a live
          region inserted together with its text is often not announced. */}
      <p role="status" className="sr-only">
        {isAnalysing ? "Analysing your letter. This can take a while." : ""}
      </p>
      {state.kind === "analysing" && <ProcessingSteps startedAt={state.startedAt} />}
      {state.kind === "failed" && <ErrorAlert message={state.message} />}
    </form>
  );
}

function ProcessingSteps({ startedAt }: { startedAt: number }) {
  const elapsedSeconds = useElapsedSeconds(startedAt);
  return (
    <section
      aria-labelledby="processing-heading"
      className="rounded-2xl border border-brand-200 bg-brand-50/70 p-5 motion-safe:animate-fade-up dark:border-brand-500/30 dark:bg-brand-500/10"
    >
      {/* Not a live region: the counter would interrupt a screen reader every second. */}
      <div className="flex items-center gap-2.5">
        <SpinnerIcon className="size-5 text-brand-600 dark:text-brand-400" />
        <h2 id="processing-heading" className="font-semibold">
          Analysing your letter
        </h2>
      </div>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
        <span className="tabular-nums">{elapsedSeconds}</span> s so far. The server works through
        these steps:
      </p>
      {/* An <ol>: the order is still announced, though the numbers are not drawn. */}
      <ol className="mt-4 grid gap-3 sm:grid-cols-2">
        {PROCESSING_STEPS.map(({ text, icon }) => (
          <li key={text} className="flex items-center gap-3 text-sm">
            <IconTile tone="brand">{icon}</IconTile>
            {text}
          </li>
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
