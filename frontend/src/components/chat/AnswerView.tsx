/**
 * One answer of the chat: its text with citation chips, then the sources it cites.
 *
 * A refusal is written by the backend (ADR-030) and looks different from an answer, so
 * "I can't answer this" is never mistaken for advice.
 */
import { CitationChip } from "@/components/chat/CitationChip";
import { RestoredText } from "@/components/common/RestoredText";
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
    return (
      <div className="rounded border border-amber-700 bg-amber-50 px-3 py-2 text-amber-950 dark:bg-amber-950 dark:text-amber-100">
        <p className="font-semibold">No answer found</p>
        <p lang={outputLanguage} dir="auto">
          <RestoredText text={answer.answer} redactions={redactions} />
        </p>
      </div>
    );
  }

  // Odd positions are citation IDs, even positions the text between them.
  const parts = answer.answer.split(CITATION_MARKER);
  return (
    <div className="flex flex-col gap-3">
      <p lang={outputLanguage} dir="auto" className="whitespace-pre-wrap">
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
    <details className="text-sm">
      <summary className="cursor-pointer">Sources ({citations.length})</summary>
      <ul className="mt-2 flex flex-col gap-3">
        {citations.map((citation) => (
          <li key={citation.id}>
            {citation.source_type === "letter" ? (
              <p>
                <strong>{citation.id}</strong> Your letter:{" "}
                <q lang="fi">
                  <RestoredText text={citation.text} redactions={redactions} />
                </q>
              </p>
            ) : (
              <>
                <p>
                  <strong>{citation.id}</strong> {citation.organisation}:{" "}
                  <a
                    href={citation.url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-blue-700 underline dark:text-blue-400"
                  >
                    {citation.heading_path}
                  </a>
                </p>
                <blockquote className="my-1 border-l-2 border-neutral-400 pl-3 whitespace-pre-wrap">
                  {citation.text}
                </blockquote>
                <p className="text-neutral-700 dark:text-neutral-300">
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
