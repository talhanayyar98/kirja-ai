/** Run with `npm test` (Node's built-in test runner, which strips the types itself). */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { LetterAnalysis, Redaction } from "./api-client";
import { restoreCalendarTexts, restoreText, splitAtPlaceholders } from "./placeholders.ts";

const NAME: Redaction = { placeholder: "[NAME_1]", type: "NAME", original: "Testi Testinen" };
const IBAN: Redaction = {
  placeholder: "[IBAN_1]",
  type: "IBAN",
  original: "FI49 5000 9420 0287 30",
};

test("splits a text at its placeholders and keeps the order", () => {
  assert.deepEqual(splitAtPlaceholders("Pay [NAME_1] to [IBAN_1].", [NAME, IBAN]), [
    "Pay ",
    NAME,
    " to ",
    IBAN,
    ".",
  ]);
});

test("leaves unknown placeholders and citation markers as they are", () => {
  assert.equal(restoreText("[HETU_1] is due [L3][2].", [NAME]), "[HETU_1] is due [L3][2].");
});

test("the newest meaning of a placeholder wins", () => {
  const newer: Redaction = { ...NAME, original: "Maija Esimerkki" };
  assert.equal(restoreText("[NAME_1]", [NAME, newer]), "Maija Esimerkki");
});

test("an original value that looks like a replacement pattern is inserted literally", () => {
  assert.equal(restoreText("[NAME_1]", [{ ...NAME, original: "$& $1" }]), "$& $1");
});

test("restores the texts that the calendar uses, without changing the analysis", () => {
  const analysis: LetterAnalysis = {
    sender: "[NAME_1]",
    letter_type: null,
    summary: "",
    deadlines: [
      {
        date: "2027-06-15",
        description: "Pay to [IBAN_1]",
        source: { text: "Maksa tilille [IBAN_1]", verified: true },
      },
    ],
    amounts: [],
    reference_numbers: [],
    required_actions: [
      { action: "Use [IBAN_1]", deadline_ref: 0, source: { text: "[IBAN_1]", verified: true } },
    ],
    uncertainties: [],
  };
  const restored = restoreCalendarTexts(analysis, [NAME, IBAN]);
  assert.equal(restored.sender, NAME.original);
  assert.equal(restored.deadlines[0].description, `Pay to ${IBAN.original}`);
  assert.equal(restored.deadlines[0].source.text, `Maksa tilille ${IBAN.original}`);
  assert.equal(restored.required_actions[0].action, `Use ${IBAN.original}`);
  assert.equal(analysis.sender, "[NAME_1]");
});
