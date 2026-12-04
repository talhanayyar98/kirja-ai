/**
 * "Show in letter": scrolls to an item's source quote in LetterTextViewer and highlights it.
 *
 * A button, because it changes what the page shows instead of opening another page.
 */
import type { Redaction } from "@/lib/api-client";
import type { LetterTarget } from "@/lib/letter-text";
import { restoreText } from "@/lib/placeholders";

/** `trigger` is the element that was pressed, so the letter viewer can send focus back to it. */
export type ShowInLetter = (target: LetterTarget, trigger: HTMLElement) => void;

type ShowInLetterButtonProps = {
  quote: string;
  redactions: Redaction[];
  onShow: ShowInLetter;
};

export function ShowInLetterButton({ quote, redactions, onShow }: ShowInLetterButtonProps) {
  return (
    <button
      type="button"
      onClick={(event) => onShow({ kind: "quote", text: quote }, event.currentTarget)}
      className="self-start text-sm text-blue-700 underline dark:text-blue-400"
    >
      Show in letter
      {/* Without the quote, a screen reader's list of buttons would repeat one name. */}
      <span lang="fi" className="sr-only">
        {restoreText(quote, redactions)}
      </span>
    </button>
  );
}
