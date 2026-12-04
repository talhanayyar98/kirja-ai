import assert from "node:assert/strict";
import { test } from "node:test";

import { findInLetter, type LetterTarget } from "./letter-text.ts";

const LETTER =
  "Verohallinto\n\nMaksa summa\r\nviimeistään 15.3.2027.\n  \nSumma (412,50 €) [NAME_1]";

function found(target: LetterTarget): string | null {
  const range = findInLetter(LETTER, target);
  return range === null ? null : LETTER.slice(range.start, range.end);
}

test("finds a quote that spans lines", () => {
  assert.equal(
    found({ kind: "quote", text: "Maksa summa viimeistään 15.3.2027." }),
    "Maksa summa\r\nviimeistään 15.3.2027.",
  );
});

test("treats punctuation in a quote literally", () => {
  assert.equal(found({ kind: "quote", text: "(412,50 €) [NAME_1]" }), "(412,50 €) [NAME_1]");
  assert.equal(found({ kind: "quote", text: "15x3x2027" }), null);
});

test("an empty quote is nowhere", () => {
  assert.equal(found({ kind: "quote", text: " " }), null);
});

test("counts non-empty lines from 1", () => {
  assert.equal(found({ kind: "line", lineNumber: 1 }), "Verohallinto");
  assert.equal(found({ kind: "line", lineNumber: 3 }), "viimeistään 15.3.2027.");
  assert.equal(found({ kind: "line", lineNumber: 4 }), "Summa (412,50 €) [NAME_1]");
});

test("a line that does not exist is not found", () => {
  assert.equal(found({ kind: "line", lineNumber: 0 }), null);
  assert.equal(found({ kind: "line", lineNumber: 5 }), null);
});
