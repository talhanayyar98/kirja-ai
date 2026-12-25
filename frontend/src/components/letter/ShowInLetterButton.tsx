/**
 * "Show in letter": scrolls to an item's source quote in LetterTextViewer and highlights it.
 *
 * A button, because it changes what the page shows instead of opening another page.
 */
import { EyeIcon } from "@/components/common/icons";
import { LinkButton } from "@/components/common/LinkButton";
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
    <LinkButton onClick={(event) => onShow({ kind: "quote", text: quote }, event.currentTarget)}>
      <EyeIcon className="size-4" />
      Show in letter
      {/* Without the quote, a screen reader's list of buttons would repeat one name. */}
      <span lang="fi" className="sr-only">
        {restoreText(quote, redactions)}
      </span>
    </LinkButton>
  );
}
