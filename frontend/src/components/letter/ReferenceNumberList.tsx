/**
 * Verified reference numbers, each shown where the letter states it.
 */
import { HashIcon } from "@/components/common/icons";
import { Section } from "@/components/common/Section";
import type { LetterSectionProps } from "@/components/letter/section-props";
import { ShowInLetterButton } from "@/components/letter/ShowInLetterButton";

export function ReferenceNumberList({ analysis, redactions, onShowInLetter }: LetterSectionProps) {
  return (
    <Section title="Reference numbers" icon={<HashIcon />} tone="slate">
      {analysis.reference_numbers.length === 0 && (
        <p>No confirmed reference numbers in this letter.</p>
      )}
      <ul className="flex flex-col gap-4">
        {analysis.reference_numbers.map((reference, index) => (
          <li key={index} className="flex flex-col gap-1">
            <p className="self-start rounded-lg bg-slate-100 px-3 py-1.5 font-mono text-lg tracking-wide ring-1 ring-slate-200 ring-inset dark:bg-slate-800 dark:ring-slate-700">
              {reference.text}
            </p>
            <ShowInLetterButton
              quote={reference.text}
              redactions={redactions}
              onShow={onShowInLetter}
            />
          </li>
        ))}
      </ul>
    </Section>
  );
}
