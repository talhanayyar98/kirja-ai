/** The props shared by the results page's lists of verified items. */
import type { ShowInLetter } from "@/components/letter/ShowInLetterButton";
import type { LetterAnalysis, OutputLanguage, Redaction } from "@/lib/api-client";

export type LetterSectionProps = {
  analysis: LetterAnalysis;
  redactions: Redaction[];
  outputLanguage: OutputLanguage;
  onShowInLetter: ShowInLetter;
};
