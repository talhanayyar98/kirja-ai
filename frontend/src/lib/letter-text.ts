/**
 * Finds the place in the letter that an extracted item or a chat citation points at.
 *
 * Both are looked up in redacted_text, exactly as the backend returned it: source quotes
 * and line numbers refer to that text, not to the one with the real values put back.
 */

/** What to show in the letter: an item's source quote, or a line cited by the chat. */
export type LetterTarget = { kind: "quote"; text: string } | { kind: "line"; lineNumber: number };

/** letterText.slice(start, end) is the place. */
export type TextRange = { start: number; end: number };

// Where Python's splitlines() breaks lines, because the backend numbers them with it.
const LINE = /[^\n\r\v\f\u0085\u2028\u2029]+/g;

export function findInLetter(letterText: string, target: LetterTarget): TextRange | null {
  return target.kind === "quote"
    ? findQuote(letterText, target.text)
    : findLine(letterText, target.lineNumber);
}

/**
 * The first place where the quote's words stand in this order.
 *
 * The backend collapses whitespace in a quote, so a quote can span lines of the letter:
 * any whitespace may separate its words.
 */
function findQuote(letterText: string, quote: string): TextRange | null {
  const words = quote.split(/\s+/).filter((word) => word !== "");
  if (words.length === 0) {
    return null;
  }
  const match = new RegExp(words.map(escapeForRegExp).join("\\s+")).exec(letterText);
  return match === null ? null : { start: match.index, end: match.index + match[0].length };
}

/** Counts only non-empty lines, from 1, as the backend does (chat/sources.py). */
function findLine(letterText: string, lineNumber: number): TextRange | null {
  const lines = [...letterText.matchAll(LINE)].filter((line) => line[0].trim() !== "");
  const line = lines.at(lineNumber - 1);
  if (lineNumber < 1 || line === undefined) {
    return null;
  }
  return { start: line.index, end: line.index + line[0].length };
}

function escapeForRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
