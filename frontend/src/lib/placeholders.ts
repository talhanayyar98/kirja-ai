/**
 * Puts the user's real values back where the backend wrote placeholders such as [NAME_1].
 *
 * The backend replaces personal data before any text reaches the AI, and returns the
 * mapping to this browser tab only (ADR-013). Everything that comes back from the AI
 * therefore contains placeholders, and this module is the one place that resolves them.
 */
import type { LetterAnalysis, Redaction } from "./api-client";

// The capturing group makes split() keep the placeholders in its result.
const PLACEHOLDER = /(\[[A-Z]+_\d+\])/;

/** `text` in order, as plain strings and, where a placeholder was, its redaction. */
export function splitAtPlaceholders(text: string, redactions: Redaction[]): (string | Redaction)[] {
  return text
    .split(PLACEHOLDER)
    .filter((part) => part !== "")
    .map((part) => findRedaction(part, redactions) ?? part);
}

/** `text` with every known placeholder replaced by its original value. */
export function restoreText(text: string, redactions: Redaction[]): string {
  return splitAtPlaceholders(text, redactions)
    .map((part) => (typeof part === "string" ? part : part.original))
    .join("");
}

/**
 * The analysis with the original values in every text the calendar file uses: the
 * sender, the deadlines and the actions (backend: actions/ics.py).
 */
export function restoreCalendarTexts(
  analysis: LetterAnalysis,
  redactions: Redaction[],
): LetterAnalysis {
  const restore = (text: string) => restoreText(text, redactions);
  return {
    ...analysis,
    sender: analysis.sender === null ? null : restore(analysis.sender),
    deadlines: analysis.deadlines.map((deadline) => ({
      ...deadline,
      description: restore(deadline.description),
      source: { ...deadline.source, text: restore(deadline.source.text) },
    })),
    required_actions: analysis.required_actions.map((action) => ({
      ...action,
      action: restore(action.action),
    })),
  };
}

function findRedaction(placeholder: string, redactions: Redaction[]): Redaction | undefined {
  // The last match, because the chat appends each answer's placeholders to the letter's,
  // and a number that an old message used can be given out again later (ADR-036).
  return redactions.findLast((redaction) => redaction.placeholder === placeholder);
}
