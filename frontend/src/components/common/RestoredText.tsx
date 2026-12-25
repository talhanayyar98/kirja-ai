/**
 * Text from the AI or the redacted letter, with the user's real values put back.
 *
 * Each restored value carries a "hidden from AI" badge: the user sees the letter as it
 * was written, and also which parts of it the AI never received.
 */
import { LockIcon } from "@/components/common/icons";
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
        className="inline-flex items-center gap-1 rounded-full bg-brand-50 font-sans px-2 py-0.5 align-[0.1em] text-xs leading-none font-medium whitespace-nowrap text-brand-800 ring-1 ring-brand-200 select-none ring-inset dark:bg-brand-500/15 dark:text-brand-200 dark:ring-brand-500/30"
      >
        <LockIcon className="size-3" />
        hidden from AI
      </span>
    </>
  );
}
