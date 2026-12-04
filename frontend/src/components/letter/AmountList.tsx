/**
 * Verified amounts and reference numbers, each linked to its source quote.
 */
import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import { ShowInLetterButton, type ShowInLetter } from "@/components/letter/ShowInLetterButton";
import type { LetterAnalysis, OutputLanguage, Redaction } from "@/lib/api-client";

type AmountListProps = {
  analysis: LetterAnalysis;
  redactions: Redaction[];
  outputLanguage: OutputLanguage;
  onShowInLetter: ShowInLetter;
};

export function AmountList({
  analysis,
  redactions,
  outputLanguage,
  onShowInLetter,
}: AmountListProps) {
  return (
    <>
      <Section title="Amounts">
        {analysis.amounts.length === 0 && <p>No confirmed amounts in this letter.</p>}
        <ul className="flex flex-col gap-4">
          {analysis.amounts.map((amount, index) => (
            <li key={index} className="flex flex-col gap-1">
              {/* Shown as the backend sent it: an exact decimal string, never rounded. */}
              <p className="text-lg font-semibold">
                {amount.value} {amount.currency}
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
      <Section title="Reference numbers">
        {analysis.reference_numbers.length === 0 && (
          <p>No confirmed reference numbers in this letter.</p>
        )}
        <ul className="flex flex-col gap-4">
          {analysis.reference_numbers.map((reference, index) => (
            <li key={index} className="flex flex-col gap-1">
              <p className="font-mono text-lg">{reference.text}</p>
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
