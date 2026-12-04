"use client";

/**
 * Writes a draft reply or next-step checklist, in Finnish and the user's language.
 *
 * Always shown with the backend's review notice: the text is an AI draft to check.
 */
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/common/Button";
import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import {
  draftReply,
  errorMessage,
  type LetterAnalysis,
  type OutputLanguage,
  type Redaction,
  type ReplyDraft,
} from "@/lib/api-client";

type DraftState =
  | { kind: "idle" }
  | { kind: "writing" }
  | { kind: "written"; draft: ReplyDraft }
  | { kind: "failed"; message: string };

type ReplyDraftPanelProps = {
  redactedText: string;
  analysis: LetterAnalysis;
  redactions: Redaction[];
  outputLanguage: OutputLanguage;
};

export function ReplyDraftPanel({
  redactedText,
  analysis,
  redactions,
  outputLanguage,
}: ReplyDraftPanelProps) {
  const [state, setState] = useState<DraftState>({ kind: "idle" });
  const requestRef = useRef<AbortController | null>(null);

  // Leaving the page cancels the request, as on the upload page.
  useEffect(() => () => requestRef.current?.abort(), []);

  async function handleClick() {
    const controller = new AbortController();
    requestRef.current = controller;
    setState({ kind: "writing" });
    try {
      const draft = await draftReply(redactedText, analysis, outputLanguage, controller.signal);
      setState({ kind: "written", draft });
    } catch (error: unknown) {
      if (!controller.signal.aborted) {
        setState({ kind: "failed", message: errorMessage(error) });
      }
    }
  }

  const isWriting = state.kind === "writing";
  return (
    <Section title="Reply or next steps">
      <p>
        Kirje can draft a reply to the sender, or a checklist if the letter needs no reply. The AI
        gets the analysis above, with the values marked as hidden left out.
      </p>
      <Button onClick={handleClick} disabled={isWriting}>
        {isWriting ? "Writing…" : "Write a draft"}
      </Button>
      <div role="status" className="flex flex-col gap-4">
        {state.kind === "written" && (
          <DraftView
            draft={state.draft}
            redactions={[...redactions, ...state.draft.redactions]}
            outputLanguage={outputLanguage}
          />
        )}
      </div>
      {state.kind === "failed" && (
        <p role="alert" className="text-red-700 dark:text-red-400">
          {state.message}
        </p>
      )}
    </Section>
  );
}

type DraftViewProps = {
  draft: ReplyDraft;
  redactions: Redaction[];
  outputLanguage: OutputLanguage;
};

function DraftView({ draft, redactions, outputLanguage }: DraftViewProps) {
  return (
    <>
      <p
        lang={outputLanguage}
        dir="auto"
        className="rounded border border-amber-700 bg-amber-50 px-3 py-2 text-amber-950 dark:bg-amber-950 dark:text-amber-100"
      >
        {draft.review_notice}
      </p>
      <DraftText text={draft.finnish} lang="fi" redactions={redactions} />
      {draft.translation !== null && (
        <DraftText text={draft.translation} lang={outputLanguage} redactions={redactions} />
      )}
    </>
  );
}

type DraftTextProps = {
  text: ReplyDraft["finnish"];
  lang: OutputLanguage;
  redactions: Redaction[];
};

function DraftText({ text, lang, redactions }: DraftTextProps) {
  return (
    <article lang={lang} dir="auto" className="flex flex-col gap-2">
      <h3 className="font-semibold">
        <RestoredText text={text.title} redactions={redactions} />
      </h3>
      <p className="whitespace-pre-wrap">
        <RestoredText text={text.body} redactions={redactions} />
      </p>
    </article>
  );
}
