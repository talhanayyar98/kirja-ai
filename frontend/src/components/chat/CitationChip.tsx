/**
 * A citation marker that opens its source: an external URL or the highlighted letter text.
 */
import type { ShowInLetter } from "@/components/letter/ShowInLetterButton";
import type { Citation } from "@/lib/api-client";

const CHIP_STYLE =
  "mx-0.5 inline-block rounded border border-blue-700 px-1.5 text-sm font-medium text-blue-700 hover:bg-blue-50 dark:border-blue-400 dark:text-blue-400 dark:hover:bg-blue-950";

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
