/**
 * Required actions as a checklist, linked to their deadlines and source quotes.
 *
 * The ticks are the browser's own checkbox state: a help while reading, gone with the page.
 */
import { useId } from "react";

import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import { ShowInLetterButton, type ShowInLetter } from "@/components/letter/ShowInLetterButton";
import type { LetterAnalysis, OutputLanguage, Redaction } from "@/lib/api-client";
import { formatDate } from "@/lib/dates";

type ActionChecklistProps = {
  analysis: LetterAnalysis;
  redactions: Redaction[];
  outputLanguage: OutputLanguage;
  onShowInLetter: ShowInLetter;
};

export function ActionChecklist({
  analysis,
  redactions,
  outputLanguage,
  onShowInLetter,
}: ActionChecklistProps) {
  const idPrefix = useId();
  return (
    <Section title="What to do">
      {analysis.required_actions.length === 0 && (
        <p>No confirmed actions: the letter does not seem to ask you to do anything.</p>
      )}
      <ul className="flex flex-col gap-4">
        {analysis.required_actions.map((action, index) => {
          const deadline =
            action.deadline_ref === null ? null : analysis.deadlines[action.deadline_ref];
          const id = `${idPrefix}-${index}`;
          return (
            <li key={index} className="flex gap-3">
              <input id={id} type="checkbox" className="mt-1 size-5 shrink-0" />
              <div className="flex flex-col gap-1">
                <label htmlFor={id} lang={outputLanguage} dir="auto">
                  <RestoredText text={action.action} redactions={redactions} />
                </label>
                {deadline && <p className="text-sm font-medium">By {formatDate(deadline.date)}</p>}
                <ShowInLetterButton
                  quote={action.source.text}
                  redactions={redactions}
                  onShow={onShowInLetter}
                />
              </div>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}
