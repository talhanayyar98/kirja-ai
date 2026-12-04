"use client";

/**
 * Follow-up questions about the letter, with cited answers and distinct refusals.
 *
 * The backend keeps nothing between questions (ADR-029), so the conversation lives here
 * and is sent along with each new question.
 */
import { useEffect, useRef, useState, type FormEvent } from "react";

import { AnswerView } from "@/components/chat/AnswerView";
import { Button } from "@/components/common/Button";
import { Section } from "@/components/common/Section";
import type { ShowInLetter } from "@/components/letter/ShowInLetterButton";
import {
  askAboutLetter,
  errorMessage,
  type ChatAnswer,
  type ChatMessage,
  type Redaction,
} from "@/lib/api-client";
import type { CurrentLetter } from "@/lib/letter-store";

// Limits of the backend's request model (schemas/chat.py), which the generated types
// do not carry. The backend itself uses only the last few messages.
const MAX_QUESTION_CHARS = 2000;
const MAX_HISTORY_MESSAGES = 50;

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
  const requestRef = useRef<AbortController | null>(null);

  // Leaving the page cancels the request, as on the upload page.
  useEffect(() => () => requestRef.current?.abort(), []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // Only one question at a time: each one needs the answers before it.
    if (question.trim() === "" || state.kind === "asking") {
      return;
    }
    const controller = new AbortController();
    requestRef.current = controller;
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
    <Section title="Ask about this letter">
      <p>
        Answers come only from your letter and public guidance pages, with a source for each claim.
      </p>
      {/* role="log" makes screen readers announce each new answer. */}
      <div role="log" aria-label="Questions and answers">
        <ol className="flex flex-col gap-6">
          {exchanges.map((exchange, index) => (
            <li key={index} className="flex flex-col gap-2">
              <p dir="auto" className="font-semibold">
                {exchange.question}
              </p>
              <AnswerView
                answer={exchange.answer}
                redactions={exchange.redactions}
                outputLanguage={outputLanguage}
                onShowInLetter={onShowInLetter}
              />
            </li>
          ))}
        </ol>
      </div>
      <form onSubmit={handleSubmit} className="flex flex-col gap-3" aria-busy={isAsking}>
        <label htmlFor="chat-question" className="font-medium">
          Your question
        </label>
        <input
          id="chat-question"
          type="text"
          dir="auto"
          autoComplete="off"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          // Not disabled while waiting: that would drop the keyboard focus.
          readOnly={isAsking}
          maxLength={MAX_QUESTION_CHARS}
          className="rounded border border-neutral-400 bg-background px-3 py-2 dark:border-neutral-600"
        />
        <Button type="submit" disabled={isAsking}>
          {isAsking ? "Looking for an answer…" : "Ask"}
        </Button>
        {state.kind === "failed" && (
          <p role="alert" className="text-red-700 dark:text-red-400">
            {state.message}
          </p>
        )}
      </form>
    </Section>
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
