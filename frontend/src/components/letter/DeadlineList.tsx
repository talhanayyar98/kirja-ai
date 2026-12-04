/**
 * Verified deadlines, sorted, with days remaining, a "show in letter" link and the
 * calendar download.
 */
import { useState } from "react";

import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import { CalendarDownload } from "@/components/letter/CalendarDownload";
import { ShowInLetterButton, type ShowInLetter } from "@/components/letter/ShowInLetterButton";
import type { LetterAnalysis, OutputLanguage, Redaction } from "@/lib/api-client";
import { daysUntil, describeDaysLeft, formatDate } from "@/lib/dates";

type DeadlineListProps = {
  analysis: LetterAnalysis;
  redactions: Redaction[];
  outputLanguage: OutputLanguage;
  onShowInLetter: ShowInLetter;
};

export function DeadlineList({
  analysis,
  redactions,
  outputLanguage,
  onShowInLetter,
}: DeadlineListProps) {
  // Read once per visit: a component must give the same result every time it renders.
  const [now] = useState(() => new Date());
  // ISO dates sort correctly as text. toSorted leaves the analysis itself in the order
  // that required_actions refer to.
  const sorted = analysis.deadlines.toSorted((a, b) => a.date.localeCompare(b.date));

  return (
    <Section title="Deadlines">
      {sorted.length === 0 && <p>No confirmed deadlines in this letter.</p>}
      <ul className="flex flex-col gap-4">
        {sorted.map((deadline, index) => (
          <li key={index} className="flex flex-col gap-1">
            <p>
              <time dateTime={deadline.date} className="text-lg font-semibold">
                {formatDate(deadline.date)}
              </time>{" "}
              <DaysLeft days={daysUntil(deadline.date, now)} />
            </p>
            <p lang={outputLanguage} dir="auto">
              <RestoredText text={deadline.description} redactions={redactions} />
            </p>
            <ShowInLetterButton
              quote={deadline.source.text}
              redactions={redactions}
              onShow={onShowInLetter}
            />
          </li>
        ))}
      </ul>
      {sorted.length > 0 && <CalendarDownload analysis={analysis} redactions={redactions} />}
    </Section>
  );
}

/** Red marks what is close or past; the words say the same, so colour is never needed. */
function DaysLeft({ days }: { days: number }) {
  const colour = days <= 7 ? "text-red-700 dark:text-red-400" : "";
  return <span className={`font-medium ${colour}`}>({describeDaysLeft(days)})</span>;
}
