/**
 * Calendar dates (YYYY-MM-DD) as the backend sends them, without a time or a time zone.
 *
 * They are handled as UTC midnights throughout, so a deadline never moves to the day
 * before or after because of the user's time zone or daylight saving.
 */
const MS_PER_DAY = 24 * 60 * 60 * 1000;

const DATE_FORMAT = new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "UTC" });
const MONTH_FORMAT = new Intl.DateTimeFormat("en-GB", { month: "short", timeZone: "UTC" });

/** "2027-03-15" -> "15 March 2027" */
export function formatDate(isoDate: string): string {
  return DATE_FORMAT.format(new Date(isoDate));
}

/** "2027-03-15" -> { month: "Mar", day: 15 }: what a tear-off calendar page shows. */
export function calendarPage(isoDate: string): { month: string; day: number } {
  const date = new Date(isoDate);
  return { month: MONTH_FORMAT.format(date), day: date.getUTCDate() };
}

/** Whole calendar days from `now` (the user's local date) to the deadline; negative if past. */
export function daysUntil(isoDate: string, now: Date): number {
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((Date.parse(isoDate) - today) / MS_PER_DAY);
}

/** 3 -> "3 days left", 0 -> "today", -1 -> "1 day ago" */
export function describeDaysLeft(days: number): string {
  if (days === 0) {
    return "today";
  }
  const count = Math.abs(days);
  const unit = count === 1 ? "day" : "days";
  return days > 0 ? `${count} ${unit} left` : `${count} ${unit} ago`;
}
