/** Questions to start the chat with, shown until the first one is asked. */
import { FOCUS_STYLE } from "@/components/common/styles";

// Offered before the first question, for someone who does not know where to start. They
// only fill in the field: the user can still change the question before sending it.
const SUGGESTED_QUESTIONS = [
  "What do I need to do?",
  "What happens if I miss the deadline?",
  "Who can I contact about this letter?",
];

type SuggestedQuestionsProps = {
  onChoose: (question: string) => void;
};

export function SuggestedQuestions({ onChoose }: SuggestedQuestionsProps) {
  return (
    <div className="flex flex-col gap-2">
      <p id="chat-suggestions" className="text-sm font-medium text-slate-600 dark:text-slate-400">
        Try asking
      </p>
      <ul aria-labelledby="chat-suggestions" className="flex flex-wrap gap-2">
        {SUGGESTED_QUESTIONS.map((suggestion) => (
          <li key={suggestion}>
            <button
              type="button"
              onClick={() => onChoose(suggestion)}
              className={`rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-sm text-slate-700 shadow-xs transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-brand-500/50 dark:hover:bg-brand-500/10 dark:hover:text-brand-200 ${FOCUS_STYLE}`}
            >
              {suggestion}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
