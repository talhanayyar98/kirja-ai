/**
 * Verified amounts and reference numbers, each linked to its source quote.
 */
import { EuroIcon, HashIcon } from "@/components/common/icons";
import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import type { LetterSectionProps } from "@/components/letter/section-props";
import { ShowInLetterButton } from "@/components/letter/ShowInLetterButton";

export function AmountList({
  analysis,
  redactions,
  outputLanguage,
  onShowInLetter,
}: LetterSectionProps) {
  return (
    <>
      <Section title="Amounts" icon={<EuroIcon />} tone="cyan">
        {analysis.amounts.length === 0 && <p>No confirmed amounts in this letter.</p>}
        <ul className="flex flex-col gap-4">
          {analysis.amounts.map((amount, index) => (
            <li key={index} className="flex flex-col gap-1">
              {/* Shown as the backend sent it: an exact decimal string, never rounded. */}
              <p className="flex items-baseline gap-1.5">
                <span className="text-2xl font-bold tracking-tight tabular-nums">
                  {amount.value}
                </span>{" "}
                <span className="text-sm font-semibold text-slate-500 dark:text-slate-400">
                  {amount.currency}
                </span>
              </p>
              <p lang={outputLanguage} dir="auto">
                <RestoredText text={amount.description} redactions={redactions} />
              </p>
              <ShowInLetterButton
                quote={amount.source.text}
                redactions={redactions}
                onShow={onShowInLetter}
              />
            </li>
          ))}
        </ul>
      </Section>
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
    </>
  );
}
