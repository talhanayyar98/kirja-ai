/**
 * Text from the AI or the redacted letter, with the user's real values put back.
 *
 * Each restored value carries a "hidden from AI" badge: the user sees the letter as it
 * was written, and also which parts of it the AI never received.
 */
import { splitAtPlaceholders } from "@/lib/placeholders";
import type { Redaction } from "@/lib/api-client";

type RestoredTextProps = {
  text: string;
  redactions: Redaction[];
};

export function RestoredText({ text, redactions }: RestoredTextProps) {
  return splitAtPlaceholders(text, redactions).map((part, index) =>
    typeof part === "string" ? part : <HiddenValue key={index} value={part.original} />,
  );
}

function HiddenValue({ value }: { value: string }) {
  return (
    <>
      {/* bdi keeps a Finnish name or number in order inside a right-to-left sentence. */}
      <bdi className="underline decoration-dotted underline-offset-4">{value}</bdi>{" "}
      {/* select-none: copying the text (a reply draft, for example) leaves the badge out. */}
      <span
        lang="en"
        className="rounded bg-neutral-200 px-1.5 py-0.5 text-xs whitespace-nowrap text-neutral-800 select-none dark:bg-neutral-700 dark:text-neutral-100"
      >
        hidden from AI
      </span>
    </>
  );
}
