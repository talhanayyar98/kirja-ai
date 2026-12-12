/**
 * Required actions as a checklist, linked to their deadlines and source quotes.
 *
 * The ticks are the browser's own checkbox state: a help while reading, gone with the page.
 * A ticked action is struck through and greyed, so what is left stands out.
 */
import { useId } from "react";

import { CalendarIcon, ChecklistIcon } from "@/components/common/icons";
import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import type { LetterSectionProps } from "@/components/letter/section-props";
import { ShowInLetterButton } from "@/components/letter/ShowInLetterButton";
import { formatDate } from "@/lib/dates";

export function ActionChecklist({
  analysis,
  redactions,
  outputLanguage,
  onShowInLetter,
}: LetterSectionProps) {
  const idPrefix = useId();
  return (
    <Section title="What to do" icon={<ChecklistIcon />} tone="emerald">
      {analysis.required_actions.length === 0 && (
        <p>No confirmed actions: the letter does not seem to ask you to do anything.</p>
      )}
      <ul className="flex flex-col gap-2">
        {analysis.required_actions.map((action, index) => {
          const deadline =
            action.deadline_ref === null ? null : analysis.deadlines[action.deadline_ref];
          const id = `${idPrefix}-${index}`;
          return (
            <li
              key={index}
              className="-mx-2 flex gap-3 rounded-xl p-2 transition-colors has-checked:bg-emerald-50/70 dark:has-checked:bg-emerald-500/10"
            >
              <input
                id={id}
                type="checkbox"
                className="peer mt-0.5 size-5 shrink-0 cursor-pointer accent-emerald-600"
              />
              <div className="flex flex-col gap-1.5 peer-checked:[&>label]:text-slate-500 peer-checked:[&>label]:line-through">
                <label htmlFor={id} lang={outputLanguage} dir="auto" className="cursor-pointer">
                  <RestoredText text={action.action} redactions={redactions} />
                </label>
                {deadline && (
                  <p className="inline-flex items-center gap-1.5 self-start text-sm font-medium text-rose-700 dark:text-rose-300">
                    <CalendarIcon className="size-4" />
                    By {formatDate(deadline.date)}
                  </p>
                )}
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
