/**
 * One answer of the chat: its text with citation chips, then the sources it cites.
 *
 * A refusal is written by the backend (ADR-030) and looks different from an answer, so
 * "I can't answer this" is never mistaken for advice.
 */
import { CitationChip } from "@/components/chat/CitationChip";
import { ChevronRightIcon, QuestionIcon } from "@/components/common/icons";
import { RestoredText } from "@/components/common/RestoredText";
import { FOCUS_STYLE, LINK_STYLE, NOTICE_STYLE } from "@/components/common/styles";
import type { ShowInLetter } from "@/components/letter/ShowInLetterButton";
import type { ChatAnswer, Citation, OutputLanguage, Redaction } from "@/lib/api-client";
import { formatDate } from "@/lib/dates";

// The marker forms the backend accepts (chat/citation_check.py): [L3] and [2]. The
// capturing group makes split() return the IDs between the pieces of text.
const CITATION_MARKER = /\[(L\d+|\d+)\]/;

type AnswerViewProps = {
  answer: ChatAnswer;
  redactions: Redaction[];
  outputLanguage: OutputLanguage;
  onShowInLetter: ShowInLetter;
};

export function AnswerView({
  answer,
  redactions,
  outputLanguage,
  onShowInLetter,
}: AnswerViewProps) {
  if (answer.refused) {
    return <Refusal text={answer.answer} redactions={redactions} outputLanguage={outputLanguage} />;
  }

  // Odd positions are citation IDs, even positions the text between them.
  const parts = answer.answer.split(CITATION_MARKER);
  return (
    <div className="flex flex-col gap-3 rounded-2xl rounded-tl-md bg-slate-50 px-4 py-3 ring-1 ring-slate-200/80 ring-inset dark:bg-slate-800/50 dark:ring-slate-700/60">
      <p lang={outputLanguage} dir="auto" className="leading-relaxed whitespace-pre-wrap">
        {parts.map((part, index) => {
          const citation = index % 2 === 1 && answer.citations.find(({ id }) => id === part);
          return citation ? (
            <CitationChip key={index} citation={citation} onShowInLetter={onShowInLetter} />
          ) : (
            <RestoredText key={index} text={part} redactions={redactions} />
          );
        })}
      </p>
      <SourceList citations={answer.citations} redactions={redactions} />
    </div>
  );
}

type RefusalProps = {
  text: string;
  redactions: Redaction[];
  outputLanguage: OutputLanguage;
};

/** The backend's message that the sources do not answer the question. */
function Refusal({ text, redactions, outputLanguage }: RefusalProps) {
  return (
    <div className={NOTICE_STYLE}>
      <p className="flex items-center gap-1.5 font-semibold">
        <QuestionIcon className="size-4.5" />
        No answer found
      </p>
      <p lang={outputLanguage} dir="auto">
        <RestoredText text={text} redactions={redactions} />
      </p>
    </div>
  );
}

type SourceListProps = {
  citations: Citation[];
  redactions: Redaction[];
};

/**
 * Where each claim comes from. The organisation, link, licence and the word "excerpt" are
 * required by the licences of the guidance pages (ADR-023).
 */
function SourceList({ citations, redactions }: SourceListProps) {
  return (
    <details className="group text-sm">
      {/* The browser's own triangle is replaced by a chevron that turns when open. */}
      <summary
        className={`inline-flex cursor-pointer list-none items-center gap-1 rounded font-medium text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100 [&::-webkit-details-marker]:hidden ${FOCUS_STYLE}`}
      >
        <ChevronRightIcon className="size-4 transition-transform group-open:rotate-90" />
        Sources ({citations.length})
      </summary>
      <ul className="mt-3 flex flex-col gap-3">
        {citations.map((citation) => (
          <li key={citation.id}>
            {citation.source_type === "letter" ? (
              <p>
                <SourceId id={citation.id} /> Your letter:{" "}
                <q lang="fi">
                  <RestoredText text={citation.text} redactions={redactions} />
                </q>
              </p>
            ) : (
              <>
                <p>
                  <SourceId id={citation.id} /> {citation.organisation}:{" "}
                  <a href={citation.url} target="_blank" rel="noreferrer" className={LINK_STYLE}>
                    {citation.heading_path}
                  </a>
                </p>
                <blockquote className="my-1.5 border-l-2 border-brand-300 pl-3 whitespace-pre-wrap text-slate-700 dark:border-brand-700 dark:text-slate-300">
                  {citation.text}
                </blockquote>
                <p className="text-slate-600 dark:text-slate-400">
                  Excerpt, read on {formatDate(citation.fetched_at)}. Licence:{" "}
                  {citation.licence ?? "not stated"}
                </p>
              </>
            )}
          </li>
        ))}
      </ul>
    </details>
  );
}

/** The marker a source is cited with in the answer, as the chip there shows it. */
function SourceId({ id }: { id: string }) {
  return (
    <strong className="rounded bg-slate-200/70 px-1.5 py-0.5 text-xs dark:bg-slate-700">
      {id}
    </strong>
  );
}
