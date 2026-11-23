/**
 * Plain-language summary of the letter, shown at the top of the results.
 *
 * Besides the summary it says how the text was read and how much personal data was
 * hidden from the AI, and repeats the backend's warnings (such as low OCR confidence),
 * because they tell the user how far to trust everything below.
 */
import type { AnalyzeLetterResponse, OutputLanguage, PiiType } from "@/lib/api-client";

// Singular and plural, for "1 name" and "2 names". A Record, so a new PiiType in the
// backend breaks the type check here until it has a label.
const PII_LABELS: Record<PiiType, [string, string]> = {
  HETU: ["identity code", "identity codes"],
  IBAN: ["IBAN", "IBANs"],
  EMAIL: ["email address", "email addresses"],
  PHONE: ["phone number", "phone numbers"],
  ADDRESS: ["address", "addresses"],
  NAME: ["name", "names"],
};

type SummaryCardProps = {
  response: AnalyzeLetterResponse;
  outputLanguage: OutputLanguage;
};

export function SummaryCard({ response, outputLanguage }: SummaryCardProps) {
  const { analysis } = response;
  return (
    <section
      aria-labelledby="summary-heading"
      className="flex flex-col gap-4 rounded-lg border border-neutral-300 p-5 dark:border-neutral-700"
    >
      <h2 id="summary-heading" className="text-xl font-semibold">
        Summary
      </h2>
      {analysis === null ? (
        <p>There is no summary, because no text was found in the file.</p>
      ) : (
        <>
          <SenderLine sender={analysis.sender} letterType={analysis.letter_type} />
          {/* The summary is written in the chosen language. lang lets screen readers
              pronounce it correctly; dir="auto" lays out Arabic right to left. */}
          <p lang={outputLanguage} dir="auto" className="text-lg">
            {analysis.summary}
          </p>
        </>
      )}
      <WarningList warnings={response.warnings} />
      <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
        <dt className="font-medium">Text read from</dt>
        <dd>{describeTextSource(response)}</dd>
        <dt className="font-medium">Hidden from the AI</dt>
        <dd>{describeRedactions(response.redaction_counts)}</dd>
      </dl>
    </section>
  );
}

function SenderLine({ sender, letterType }: { sender: string | null; letterType: string | null }) {
  // Each part is shown only if the letter stated it; nothing is guessed.
  const parts = [sender, letterType].filter((part): part is string => part !== null);
  if (parts.length === 0) {
    return null;
  }
  return (
    <p dir="auto" className="text-neutral-700 dark:text-neutral-300">
      {parts.join(" · ")}
    </p>
  );
}

function WarningList({ warnings }: { warnings: AnalyzeLetterResponse["warnings"] }) {
  if (warnings.length === 0) {
    return null;
  }
  return (
    <ul className="flex flex-col gap-2">
      {warnings.map((warning) => (
        <li
          key={warning.code}
          className="rounded border border-amber-700 bg-amber-50 px-3 py-2 text-amber-950 dark:bg-amber-950 dark:text-amber-100"
        >
          {/* The word "Warning" carries the meaning, so it never depends on colour. */}
          <span className="font-semibold">Warning: </span>
          {warning.message}
        </li>
      ))}
    </ul>
  );
}

function describeTextSource(response: AnalyzeLetterResponse): string {
  const usedOcr = response.pages.some((page) => page.source === "ocr");
  if (!usedOcr) {
    return "the PDF's own text (no OCR needed)";
  }
  if (response.ocr_confidence === null) {
    return "OCR (no words recognised)";
  }
  return `OCR, mean confidence ${Math.round(response.ocr_confidence)} out of 100`;
}

function describeRedactions(counts: AnalyzeLetterResponse["redaction_counts"]): string {
  const parts: string[] = [];
  for (const [type, count] of Object.entries(counts)) {
    if (count > 0) {
      parts.push(`${count} ${labelFor(type, count)}`);
    }
  }
  return parts.length === 0 ? "no personal data was detected" : parts.join(", ");
}

function labelFor(type: string, count: number): string {
  // The generated type types the keys as plain strings, so check before indexing.
  if (!isPiiType(type)) {
    return type;
  }
  const [singular, plural] = PII_LABELS[type];
  return count === 1 ? singular : plural;
}

function isPiiType(value: string): value is PiiType {
  return Object.hasOwn(PII_LABELS, value);
}
