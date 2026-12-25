/**
 * Plain-language summary of the letter, shown at the top of the results.
 *
 * Besides the summary it says how the text was read and how much personal data was
 * hidden from the AI, and repeats the backend's warnings (such as low OCR confidence),
 * because they tell the user how far to trust everything below.
 */
import type { ReactNode } from "react";

import { FileIcon, LockIcon, SparklesIcon } from "@/components/common/icons";
import { RestoredText } from "@/components/common/RestoredText";
import { Section } from "@/components/common/Section";
import { NOTICE_STYLE } from "@/components/common/styles";
import type {
  AnalyzeLetterResponse,
  LetterAnalysis,
  OutputLanguage,
  PiiType,
  Redaction,
} from "@/lib/api-client";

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
  const { analysis, redactions } = response;
  return (
    <Section title="Summary" icon={<SparklesIcon />} tone="brand">
      {analysis === null ? (
        <p>There is no summary, because no text was found in the file.</p>
      ) : (
        <>
          <SenderLine analysis={analysis} redactions={redactions} />
          {/* The summary is written in the chosen language. lang lets screen readers
              pronounce it correctly; dir="auto" lays out Arabic right to left. */}
          <p lang={outputLanguage} dir="auto" className="text-lg leading-relaxed">
            <RestoredText text={analysis.summary} redactions={redactions} />
          </p>
        </>
      )}
      <WarningList warnings={response.warnings} />
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        <Fact icon={<FileIcon className="size-4" />} term="Text read from">
          {describeTextSource(response)}
        </Fact>
        <Fact icon={<LockIcon className="size-4" />} term="Hidden from the AI">
          {describeRedactions(response.redaction_counts)}
        </Fact>
      </dl>
    </Section>
  );
}

type SenderLineProps = {
  analysis: LetterAnalysis;
  redactions: Redaction[];
};

function SenderLine({ analysis, redactions }: SenderLineProps) {
  // Each part is shown only if the letter stated it; nothing is guessed.
  const parts = [analysis.sender, analysis.letter_type].filter((part) => part !== null);
  if (parts.length === 0) {
    return null;
  }
  return (
    <ul className="flex flex-wrap gap-2">
      {parts.map((part, index) => (
        <li
          key={index}
          dir="auto"
          className="rounded-full bg-brand-50 px-3 py-1 text-sm font-medium text-brand-800 ring-1 ring-brand-200 ring-inset dark:bg-brand-500/15 dark:text-brand-200 dark:ring-brand-500/30"
        >
          <RestoredText text={part} redactions={redactions} />
        </li>
      ))}
    </ul>
  );
}

type FactProps = {
  icon: ReactNode;
  term: string;
  children: ReactNode;
};

/** One term and its value in the summary's facts. A <div> may group them inside a <dl>. */
function Fact({ icon, term, children }: FactProps) {
  return (
    <div className="flex flex-col gap-1 rounded-xl bg-slate-50 px-3.5 py-3 ring-1 ring-slate-200/80 ring-inset dark:bg-slate-800/50 dark:ring-slate-700/60">
      <dt className="flex items-center gap-1.5 font-medium text-slate-600 dark:text-slate-400">
        {icon}
        {term}
      </dt>
      <dd className="text-slate-900 dark:text-slate-100">{children}</dd>
    </div>
  );
}

function WarningList({ warnings }: { warnings: AnalyzeLetterResponse["warnings"] }) {
  if (warnings.length === 0) {
    return null;
  }
  return (
    <ul className="flex flex-col gap-2">
      {warnings.map((warning) => (
        <li key={warning.code} className={NOTICE_STYLE}>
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
  const parts = Object.entries(counts)
    .filter(([, count]) => count > 0)
    .map(([type, count]) => `${count} ${labelFor(type, count)}`);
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
