"use client";

/**
 * The upload form: file, output language, and the wait while the backend analyses it.
 *
 * On success the analysis goes into the in-memory letter store and the browser moves to
 * /letter. A failure shows the backend's message and keeps the chosen file, so the user
 * can try again or pick another one.
 */
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/common/Button";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { ArrowRightIcon, SpinnerIcon } from "@/components/common/icons";
import { LanguageSelect } from "@/components/upload/LanguageSelect";
import { ProcessingSteps } from "@/components/upload/ProcessingSteps";
import { UploadDropzone } from "@/components/upload/UploadDropzone";
import { analyzeLetter, errorMessage, type OutputLanguage } from "@/lib/api-client";
import { setCurrentLetter } from "@/lib/letter-store";
import { useCancelOnUnmount } from "@/lib/use-cancel-on-unmount";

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

  const isAnalysing = state.kind === "analysing";

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-6" aria-busy={isAnalysing}>
      <UploadDropzone file={file} onFileChange={handleFileChange} disabled={isAnalysing} />

      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <LanguageSelect value={language} onChange={setLanguage} disabled={isAnalysing} />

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
