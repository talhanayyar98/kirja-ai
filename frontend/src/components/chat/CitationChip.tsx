/**
 * A citation marker that opens its source: an external URL or the highlighted letter text.
 */
import type { ShowInLetter } from "@/components/letter/ShowInLetterButton";
import type { Citation } from "@/lib/api-client";

const CHIP_STYLE =
  "mx-0.5 inline-block rounded-md bg-brand-50 px-1.5 align-[0.1em] text-xs leading-5 font-semibold text-brand-700 ring-1 ring-brand-200 transition-colors ring-inset hover:bg-brand-100 hover:ring-brand-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 dark:bg-brand-500/15 dark:text-brand-200 dark:ring-brand-500/40 dark:hover:bg-brand-500/25";

type CitationChipProps = {
  citation: Citation;
  onShowInLetter: ShowInLetter;
};

export function CitationChip({ citation, onShowInLetter }: CitationChipProps) {
  if (citation.source_type === "letter") {
    const { line_number: lineNumber } = citation;
    return (
      <button
        type="button"
        onClick={(event) => onShowInLetter({ kind: "line", lineNumber }, event.currentTarget)}
        aria-label={`${citation.id}, show this line of the letter`}
        className={CHIP_STYLE}
      >
        {citation.id}
      </button>
    );
  }
  return (
    <a
      href={citation.url}
      target="_blank"
      rel="noreferrer"
      aria-label={`${citation.id}, ${citation.organisation}: ${citation.title} (opens in a new tab)`}
      className={CHIP_STYLE}
    >
      {citation.id}
    </a>
  );
}
