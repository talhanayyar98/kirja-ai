/**
 * What the AI could not determine, and what it claimed but the letter does not confirm.
 *
 * Kept apart from the verified items (ADR-019), so nothing here can be mistaken for a fact.
 * The backend writes its own entries in English; the AI writes in the output language.
 */
import { QuestionIcon } from "@/components/common/icons";
import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import type { Redaction } from "@/lib/api-client";

type UncertaintyListProps = {
  uncertainties: string[];
  redactions: Redaction[];
};

export function UncertaintyList({ uncertainties, redactions }: UncertaintyListProps) {
  if (uncertainties.length === 0) {
    return null;
  }
  return (
    <Section title="Couldn't confirm" icon={<QuestionIcon />} tone="amber">
      <p className="text-slate-600 dark:text-slate-400">
        Check these in the letter yourself, or ask the sender.
      </p>
      <ul className="list-disc space-y-2 pl-6 marker:text-amber-500">
        {uncertainties.map((uncertainty, index) => (
          <li key={index} dir="auto">
            <RestoredText text={uncertainty} redactions={redactions} />
          </li>
        ))}
      </ul>
    </Section>
  );
}
