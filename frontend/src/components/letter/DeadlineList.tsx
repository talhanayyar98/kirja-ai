/**
 * Verified deadlines, sorted, with days remaining, a "show in letter" link and the
 * calendar download.
 */
import { useState } from "react";

import { CalendarIcon } from "@/components/common/icons";
import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import { CalendarDownload } from "@/components/letter/CalendarDownload";
import type { LetterSectionProps } from "@/components/letter/section-props";
import { ShowInLetterButton } from "@/components/letter/ShowInLetterButton";
import { calendarPage, daysUntil, describeDaysLeft, formatDate } from "@/lib/dates";

// A deadline this close, or already past, is shown in red.
const URGENT_DAYS = 7;

export function DeadlineList({
  analysis,
  redactions,
  outputLanguage,
  onShowInLetter,
}: LetterSectionProps) {
  // Read once per visit: a component must give the same result every time it renders.
  const [now] = useState(() => new Date());
  // ISO dates sort correctly as text. toSorted leaves the analysis itself in the order
  // that required_actions refer to.
  const sorted = analysis.deadlines.toSorted((a, b) => a.date.localeCompare(b.date));

  return (
    <Section title="Deadlines" icon={<CalendarIcon />} tone="rose">
      {sorted.length === 0 && <p>No confirmed deadlines in this letter.</p>}
      <ul className="flex flex-col gap-2">
        {sorted.map((deadline, index) => {
          const days = daysUntil(deadline.date, now);
          const isUrgent = days <= URGENT_DAYS;
          return (
            <li key={index} className="-mx-2 flex gap-4 rounded-xl p-2">
              <CalendarPage isoDate={deadline.date} isUrgent={isUrgent} />
              <div className="flex min-w-0 flex-col gap-1">
                <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <time dateTime={deadline.date} className="text-lg font-semibold">
                    {formatDate(deadline.date)}
                  </time>
                  <DaysLeft days={days} isUrgent={isUrgent} />
                </p>
                <p lang={outputLanguage} dir="auto">
                  <RestoredText text={deadline.description} redactions={redactions} />
                </p>
                <ShowInLetterButton
                  quote={deadline.source.text}
                  redactions={redactions}
                  onShow={onShowInLetter}
                />
              </div>
            </li>
          );
        })}
      </ul>
      {sorted.length > 0 && <CalendarDownload analysis={analysis} redactions={redactions} />}
    </Section>
  );
}

/** The date as a tear-off calendar page. A picture only: the <time> beside it says the date. */
function CalendarPage({ isoDate, isUrgent }: { isoDate: string; isUrgent: boolean }) {
  const { month, day } = calendarPage(isoDate);
  const band = isUrgent ? "bg-rose-600" : "bg-brand-600";
  return (
    <span
      aria-hidden="true"
      className="flex w-14 shrink-0 flex-col self-start overflow-hidden rounded-xl bg-white text-center shadow-sm ring-1 ring-slate-200 dark:bg-slate-800 dark:ring-slate-700"
    >
      <span
        className={`py-0.5 text-[0.7rem] font-semibold tracking-wider text-white uppercase ${band}`}
      >
        {month}
      </span>
      <span className="py-1 text-xl font-bold tabular-nums">{day}</span>
    </span>
  );
}

/** Red marks what is close or past; the words say the same, so colour is never needed. */
function DaysLeft({ days, isUrgent }: { days: number; isUrgent: boolean }) {
  const colour = isUrgent
    ? "bg-rose-100 text-rose-800 ring-rose-200 dark:bg-rose-500/15 dark:text-rose-200 dark:ring-rose-500/30"
    : "bg-slate-100 text-slate-700 ring-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700";
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-sm font-medium ring-1 ring-inset ${colour}`}>
      {/* Heard as "15 March 2027, 93 days left" rather than as one run of numbers. */}
      <span className="sr-only">, </span>
      {describeDaysLeft(days)}
    </span>
  );
}
