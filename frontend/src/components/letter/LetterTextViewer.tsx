/**
 * Shows the OCR text and highlights the source quote of the item being inspected.
 *
 * Highlighting happens when the user asks for it (a click or a key press), not on hover,
 * so it works the same with a keyboard and on a touch screen. Focus moves to the
 * highlighted text, which makes a screen reader read it out, and one button brings the
 * user back to where they were.
 */
import { useEffect, useRef } from "react";

import { ArrowLeftIcon, MailIcon } from "@/components/common/icons";
import { LinkButton } from "@/components/common/LinkButton";
import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import type { Redaction } from "@/lib/api-client";
import { findInLetter, type LetterTarget } from "@/lib/letter-text";

/** What to highlight, and the element that asked for it. */
export type LetterHighlight = { target: LetterTarget; trigger: HTMLElement };

type LetterTextViewerProps = {
  text: string;
  redactions: Redaction[];
  highlight: LetterHighlight | null;
};

export function LetterTextViewer({ text, redactions, highlight }: LetterTextViewerProps) {
  const highlightRef = useRef<HTMLElement>(null);

  // Runs for every request, even for a place that is already highlighted, because each
  // request is a new object.
  useEffect(() => {
    if (highlight !== null) {
      // "nearest" scrolls only as far as needed, so on a wide screen, where the letter is
      // beside the item, the item stays in view.
      highlightRef.current?.scrollIntoView({ block: "nearest" });
      highlightRef.current?.focus({ preventScroll: true });
    }
  }, [highlight]);

  const range = highlight === null ? null : findInLetter(text, highlight.target);
  return (
    <Section title="Letter text" icon={<MailIcon />} tone="slate">
      <p className="text-sm text-slate-600 dark:text-slate-400">
        As Kirje read it. If something looks wrong here, trust the original letter.
      </p>
      {/* Finnish, whatever the output language is. Set like a sheet of paper, so the
          letter is told apart from Kirje's own words at a glance. Sans-serif on purpose:
          the system serif (Georgia) has old-style digits, which make IBANs and dates
          harder to read. */}
      <div
        lang="fi"
        className="rounded-xl bg-white px-5 py-4 leading-7 whitespace-pre-wrap text-slate-800 shadow-inner ring-1 ring-slate-200 dark:bg-slate-950/60 dark:text-slate-200 dark:ring-slate-800"
      >
        {range === null ? (
          <RestoredText text={text} redactions={redactions} />
        ) : (
          <>
            <RestoredText text={text.slice(0, range.start)} redactions={redactions} />
            {/* Keyed by the range, so the pulse plays again when another quote is shown. */}
            <mark
              key={`${range.start}-${range.end}`}
              ref={highlightRef}
              tabIndex={-1}
              className="scroll-my-24 rounded bg-yellow-200 px-0.5 text-black outline-2 outline-yellow-600 motion-safe:animate-highlight"
            >
              <RestoredText text={text.slice(range.start, range.end)} redactions={redactions} />
            </mark>
            <RestoredText text={text.slice(range.end)} redactions={redactions} />
          </>
        )}
      </div>
      {highlight !== null && (
        <LinkButton onClick={() => highlight.trigger.focus()}>
          <ArrowLeftIcon className="size-4" />
          Back to where you were
        </LinkButton>
      )}
    </Section>
  );
}
