"use client";

/**
 * Writes a draft reply or next-step checklist, in Finnish and the user's language.
 *
 * Always shown with the backend's review notice: the text is an AI draft to check.
 */
import { useState } from "react";

import { Button } from "@/components/common/Button";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { PenIcon, SpinnerIcon } from "@/components/common/icons";
import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import { NOTICE_STYLE } from "@/components/common/styles";
import {
  draftReply,
  errorMessage,
  type LetterAnalysis,
  type OutputLanguage,
  type Redaction,
  type ReplyDraft,
} from "@/lib/api-client";
import { useCancelOnUnmount } from "@/lib/use-cancel-on-unmount";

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
  const startRequest = useCancelOnUnmount();

  async function handleClick() {
    const controller = startRequest();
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
    <Section title="Reply or next steps" icon={<PenIcon />} tone="violet">
      <p className="text-slate-700 dark:text-slate-300">
        Kirje can draft a reply to the sender, or a checklist if the letter needs no reply. The AI
        gets the analysis above, with the values marked as hidden left out.
      </p>
      <Button onClick={handleClick} disabled={isWriting}>
        {isWriting ? <SpinnerIcon className="size-4.5" /> : <PenIcon className="size-4.5" />}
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
      {state.kind === "failed" && <ErrorAlert message={state.message} />}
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
      <p lang={outputLanguage} dir="auto" className={NOTICE_STYLE}>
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
    <article
      lang={lang}
      dir="auto"
      className="flex flex-col gap-2 rounded-xl bg-white px-5 py-4 shadow-inner ring-1 ring-slate-200 motion-safe:animate-fade-up dark:bg-slate-950/60 dark:ring-slate-800"
    >
      <h3 className="font-semibold">
        <RestoredText text={text.title} redactions={redactions} />
      </h3>
      <p className="whitespace-pre-wrap">
        <RestoredText text={text.body} redactions={redactions} />
      </p>
    </article>
  );
}
