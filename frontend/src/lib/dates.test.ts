import assert from "node:assert/strict";
import { test } from "node:test";

import { calendarPage, daysUntil, describeDaysLeft, formatDate } from "./dates.ts";

test("formats a date without moving it to another day", () => {
  assert.equal(formatDate("2027-03-01"), "1 March 2027");
});

test("splits a date into a calendar page without moving it to another day", () => {
  assert.deepEqual(calendarPage("2027-03-01"), { month: "Mar", day: 1 });
  assert.deepEqual(calendarPage("2027-12-31"), { month: "Dec", day: 31 });
});

test("counts calendar days, whatever the time of day", () => {
  assert.equal(daysUntil("2027-03-15", new Date(2027, 2, 12, 23, 59)), 3);
  assert.equal(daysUntil("2027-03-15", new Date(2027, 2, 15, 0, 1)), 0);
  assert.equal(daysUntil("2027-03-15", new Date(2027, 2, 16, 12, 0)), -1);
});

test("a change to summer time does not lose a day", () => {
  assert.equal(daysUntil("2027-03-29", new Date(2027, 2, 27, 12, 0)), 2);
});

test("describes the days left in words", () => {
  assert.deepEqual([3, 1, 0, -1].map(describeDaysLeft), [
    "3 days left",
    "1 day left",
    "today",
    "1 day ago",
  ]);
});
