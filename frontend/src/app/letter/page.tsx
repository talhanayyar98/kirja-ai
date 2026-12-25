"use client";

/**
 * Results page: summary, deadlines, amounts, actions, letter text and chat.
 *
 * A client component because the analysis exists only in this tab's memory
 * (lib/letter-store.ts, ADR-035): the server has nothing to render. Opening or reloading
 * the page without a letter therefore shows a way back to the upload page.
 */
import Link from "next/link";
import { useState } from "react";

import { ChatPanel } from "@/components/chat/ChatPanel";
import { ArrowLeftIcon, MailIcon } from "@/components/common/icons";
import { IconTile } from "@/components/common/IconTile";
import { FOCUS_STYLE, LINK_STYLE, SURFACE_STYLE } from "@/components/common/styles";
import { ActionChecklist } from "@/components/letter/ActionChecklist";
import { AmountList } from "@/components/letter/AmountList";
import { DeadlineList } from "@/components/letter/DeadlineList";
import { LetterTextViewer, type LetterHighlight } from "@/components/letter/LetterTextViewer";
import { ReferenceNumberList } from "@/components/letter/ReferenceNumberList";
import { ReplyDraftPanel } from "@/components/letter/ReplyDraftPanel";
import type { LetterSectionProps } from "@/components/letter/section-props";
import type { ShowInLetter } from "@/components/letter/ShowInLetterButton";
import { SummaryCard } from "@/components/letter/SummaryCard";
import { UncertaintyList } from "@/components/letter/UncertaintyList";
import { useCurrentLetter, type CurrentLetter } from "@/lib/letter-store";

export default function LetterPage() {
  const letter = useCurrentLetter();

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-6 pt-10 pb-12">
      <header className="flex flex-wrap items-center justify-between gap-4 motion-safe:animate-fade-up">
        <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">Your letter</h1>
        <Link
          href="/"
          className={`inline-flex items-center gap-1.5 rounded ${FOCUS_STYLE} ${LINK_STYLE}`}
        >
          <ArrowLeftIcon className="size-4" />
          Analyse another letter
        </Link>
      </header>
      {letter === null ? <NoLetter /> : <LetterResults letter={letter} />}
    </main>
  );
}

function NoLetter() {
  return (
    <section
      className={`flex flex-col items-center gap-4 px-6 py-14 text-center motion-safe:animate-fade-up ${SURFACE_STYLE}`}
    >
      <IconTile tone="slate">
        <MailIcon />
      </IconTile>
      <h2 className="text-xl font-semibold">No letter to show</h2>
      <p className="max-w-lg text-slate-600 dark:text-slate-400">
        Kirje keeps the analysis only in this browser tab&apos;s memory, so reloading the page or
        opening it in a new tab clears it. Upload the letter again to see its analysis.
      </p>
    </section>
  );
}

function LetterResults({ letter }: { letter: CurrentLetter }) {
  const { response, outputLanguage } = letter;
  const { analysis, redactions, redacted_text: letterText } = response;
  const [highlight, setHighlight] = useState<LetterHighlight | null>(null);

  const showInLetter: ShowInLetter = (target, trigger) => setHighlight({ target, trigger });

  return (
    // One column on a phone. On a wide screen the letter stays in view in a second column,
    // so a highlighted quote can be read next to the item it belongs to.
    <div className="grid items-start gap-6 lg:grid-cols-2">
      {/* stagger: the cards fade in one after another, top to bottom. */}
      <div className="stagger flex min-w-0 flex-col gap-6">
        <SummaryCard response={response} outputLanguage={outputLanguage} />
        {analysis !== null && (
          <AnalysisSections
            letterText={letterText}
            analysis={analysis}
            redactions={redactions}
            outputLanguage={outputLanguage}
            onShowInLetter={showInLetter}
          />
        )}
        <ChatPanel letter={letter} onShowInLetter={showInLetter} />
      </div>
      {letterText !== "" && (
        // tabIndex makes the column scrollable with the keyboard when the letter is long.
        <div tabIndex={0} className="min-w-0 lg:sticky lg:top-6 lg:max-h-[95vh] lg:overflow-y-auto">
          <LetterTextViewer text={letterText} redactions={redactions} highlight={highlight} />
        </div>
      )}
    </div>
  );
}

/** Everything that exists only when the letter had text to analyse. */
function AnalysisSections({ letterText, ...props }: LetterSectionProps & { letterText: string }) {
  const { analysis, redactions, outputLanguage } = props;
  return (
    <>
      <DeadlineList {...props} />
      <ActionChecklist {...props} />
      <AmountList {...props} />
      <ReferenceNumberList {...props} />
      <UncertaintyList uncertainties={analysis.uncertainties} redactions={redactions} />
      <ReplyDraftPanel
        redactedText={letterText}
        analysis={analysis}
        redactions={redactions}
        outputLanguage={outputLanguage}
      />
    </>
  );
}
