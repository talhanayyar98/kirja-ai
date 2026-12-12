"use client";

/**
 * Follow-up questions about the letter, with cited answers and distinct refusals.
 *
 * The backend keeps nothing between questions (ADR-029), so the conversation lives here
 * and is sent along with each new question.
 */
import { useRef, useState, type FormEvent } from "react";

import { AnswerView } from "@/components/chat/AnswerView";
import { Button } from "@/components/common/Button";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { ChatIcon, SendIcon, SpinnerIcon } from "@/components/common/icons";
import { LogoMark } from "@/components/common/Logo";
import { Section } from "@/components/common/Section";
import { INPUT_STYLE } from "@/components/common/styles";
import type { ShowInLetter } from "@/components/letter/ShowInLetterButton";
import {
  askAboutLetter,
  errorMessage,
  type ChatAnswer,
  type ChatMessage,
  type Redaction,
} from "@/lib/api-client";
import type { CurrentLetter } from "@/lib/letter-store";
import { useCancelOnUnmount } from "@/lib/use-cancel-on-unmount";

// Limits of the backend's request model (schemas/chat.py), which the generated types
// do not carry. The backend itself uses only the last few messages.
const MAX_QUESTION_CHARS = 2000;
const MAX_HISTORY_MESSAGES = 50;

// Offered before the first question, for someone who does not know where to start. They
// only fill in the field: the user can still change the question before sending it.
const SUGGESTED_QUESTIONS = [
  "What do I need to do?",
  "What happens if I miss the deadline?",
  "Who can I contact about this letter?",
];

type Exchange = {
  question: string;
  answer: ChatAnswer;
  // What this answer's placeholders stand for: those of the letter, of the earlier
  // answers it may repeat, and of this question, newest last (ADR-036).
  redactions: Redaction[];
};

type ChatState = { kind: "idle" } | { kind: "asking" } | { kind: "failed"; message: string };

type ChatPanelProps = {
  letter: CurrentLetter;
  onShowInLetter: ShowInLetter;
};

export function ChatPanel({ letter, onShowInLetter }: ChatPanelProps) {
  const { response, outputLanguage } = letter;
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [question, setQuestion] = useState("");
  const [state, setState] = useState<ChatState>({ kind: "idle" });
  const startRequest = useCancelOnUnmount();
  const inputRef = useRef<HTMLInputElement>(null);

  function handleSuggestion(suggestion: string) {
    setQuestion(suggestion);
    // To the field, so Enter sends the question and the keyboard user is where they type.
    inputRef.current?.focus();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // Only one question at a time: each one needs the answers before it.
    if (question.trim() === "" || state.kind === "asking") {
      return;
    }
    const controller = startRequest();
    setState({ kind: "asking" });
    try {
      const answer = await askAboutLetter(
        {
          letter: { redacted_text: response.redacted_text, analysis: response.analysis },
          history: toHistory(exchanges),
          question,
          output_language: outputLanguage,
        },
        controller.signal,
      );
      const known = exchanges.at(-1)?.redactions ?? response.redactions;
      const redactions = [...known, ...answer.redactions];
      setExchanges([...exchanges, { question, answer, redactions }]);
      setQuestion("");
      setState({ kind: "idle" });
    } catch (error: unknown) {
      if (!controller.signal.aborted) {
        setState({ kind: "failed", message: errorMessage(error) });
      }
    }
  }

  const isAsking = state.kind === "asking";
  return (
    <Section title="Ask about this letter" icon={<ChatIcon />} tone="brand">
      <p className="text-slate-700 dark:text-slate-300">
        Answers come only from your letter and public guidance pages, with a source for each claim.
      </p>
      {/* role="log" makes screen readers announce each new answer. */}
      <div role="log" aria-label="Questions and answers">
        <ol className="flex flex-col gap-6">
          {exchanges.map((exchange, index) => (
            <li key={index} className="flex flex-col gap-3 motion-safe:animate-fade-up">
              <p
                dir="auto"
                className="max-w-[85%] self-end rounded-2xl rounded-br-md bg-brand-600 px-4 py-2.5 text-white shadow-sm"
              >
                {exchange.question}
              </p>
              <div className="flex items-start gap-3">
                <LogoMark className="mt-0.5 size-8" />
                <div className="min-w-0 flex-1">
                  <AnswerView
                    answer={exchange.answer}
                    redactions={exchange.redactions}
                    outputLanguage={outputLanguage}
                    onShowInLetter={onShowInLetter}
                  />
                </div>
              </div>
            </li>
          ))}
        </ol>
      </div>
      {isAsking && <TypingIndicator />}
      {exchanges.length === 0 && !isAsking && (
        <div className="flex flex-col gap-2">
          <p
            id="chat-suggestions"
            className="text-sm font-medium text-slate-600 dark:text-slate-400"
          >
            Try asking
          </p>
          <ul aria-labelledby="chat-suggestions" className="flex flex-wrap gap-2">
            {SUGGESTED_QUESTIONS.map((suggestion) => (
              <li key={suggestion}>
                <button
                  type="button"
                  onClick={() => handleSuggestion(suggestion)}
                  className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-sm text-slate-700 shadow-xs transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-brand-500/50 dark:hover:bg-brand-500/10 dark:hover:text-brand-200"
                >
                  {suggestion}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <form onSubmit={handleSubmit} className="flex flex-col gap-2" aria-busy={isAsking}>
        <label htmlFor="chat-question" className="text-sm font-medium">
          Your question
        </label>
        <div className="flex gap-2">
          <input
            ref={inputRef}
            id="chat-question"
            type="text"
            dir="auto"
            autoComplete="off"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            // Not disabled while waiting: that would drop the keyboard focus.
            readOnly={isAsking}
            maxLength={MAX_QUESTION_CHARS}
            className={`min-w-0 flex-1 ${INPUT_STYLE}`}
          />
          <Button type="submit" disabled={isAsking}>
            {isAsking ? <SpinnerIcon className="size-4.5" /> : <SendIcon className="size-4.5" />}
            {/* On a phone the spinner alone shows the wait, leaving room for the field;
                screen readers still hear the words. */}
            <span className={isAsking ? "max-sm:sr-only" : ""}>
              {isAsking ? "Looking for an answer…" : "Ask"}
            </span>
          </Button>
        </div>
        {state.kind === "failed" && <ErrorAlert message={state.message} />}
      </form>
    </Section>
  );
}

/** Three dots while the answer is on its way. Hidden from screen readers: the button says it. */
function TypingIndicator() {
  return (
    <div aria-hidden="true" className="flex items-center gap-3">
      <LogoMark className="size-8" />
      <span className="flex gap-1.5 rounded-2xl rounded-tl-md bg-slate-100 px-4 py-3.5 dark:bg-slate-800">
        <span className="size-1.5 rounded-full bg-slate-500 motion-safe:animate-typing" />
        <span className="size-1.5 rounded-full bg-slate-500 motion-safe:animate-typing motion-safe:[animation-delay:150ms]" />
        <span className="size-1.5 rounded-full bg-slate-500 motion-safe:animate-typing motion-safe:[animation-delay:300ms]" />
      </span>
    </div>
  );
}

/** The conversation as the backend expects it: answers exactly as returned, placeholders included. */
function toHistory(exchanges: Exchange[]): ChatMessage[] {
  return exchanges
    .flatMap((exchange): ChatMessage[] => [
      { role: "user", text: exchange.question },
      { role: "assistant", text: exchange.answer.answer },
    ])
    .slice(-MAX_HISTORY_MESSAGES);
}
