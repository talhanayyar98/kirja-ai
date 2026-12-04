"""Measures how similar true and false quotes are to the letter text, to choose the
grounding threshold (GROUNDING_MIN_SIMILARITY), and how confident OCR is in each kind of
image, to choose the low-confidence threshold (OCR_LOW_CONFIDENCE_THRESHOLD).

Run from backend/:
    uv run python -m eval.measure_grounding_threshold

A quote copied exactly from the text the LLM saw always matches exactly, whatever the
OCR quality. The fuzzy tolerance exists for quotes the model copies *almost* exactly,
typically by silently correcting OCR errors. The two cases measured, on the fictional
fixture letters:

- True quotes, worst case: every line of a letter's exact text (its text-layer PDF,
  redacted) is scored against the OCR text of the same letter's scan, scanned PDF, phone
  photo and deliberately degraded photo (also redacted). This is what a quote looks like
  when the model fixes every OCR error in it.
- False quotes: every line of one letter is scored against the other letters' texts.
  Lines the two letters share (such as "Ystävällisin terveisin") are left out.

Scores are rapidfuzz partial_ratio (0-100) on whitespace-normalised text, the same as
grounding.find_in_letter, and 100 for an exact match. Only lines of three or more words
count: a quote is a sentence or a line, not a single word. Results are recorded by hand
in docs/ARCHITECTURE.md (ADR-009, ADR-019).

The scans and photos of every letter are rendered into a temporary folder first.
"""

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from rapidfuzz import fuzz

from app.config import Settings
from app.extraction.grounding import normalise_whitespace
from app.intake.text_extraction import extract_text
from app.privacy.redactor import Redactor
from app.schemas.letter import ExtractedText
from eval.fixtures.generate_letters import render_letter
from eval.gold import LETTERS_DIR, letter_names

OCR_VARIANTS = {
    "clean scan (PNG)": ".png",
    "scanned PDF": "_scanned.pdf",
    "phone photo": "_photo.jpg",
    "low-quality photo": "_low_quality.jpg",
}
MIN_QUOTE_WORDS = 3
THRESHOLDS = (95.0, 90.0, 85.0, 80.0)


@dataclass(frozen=True)
class ScoredQuote:
    """One quote, where it was looked for, and how similar the best passage was."""

    quote: str
    searched_in: str
    score: float


def extract(file_path: Path) -> ExtractedText:
    """The text of one fixture file, with the app's default settings."""
    defaults = Settings.model_fields
    return extract_text(
        file_path.read_bytes(),
        max_upload_bytes=defaults["max_upload_bytes"].default,
        max_pdf_pages=defaults["max_pdf_pages"].default,
        ocr_timeout_seconds=defaults["ocr_timeout_seconds"].default,
        low_confidence_threshold=defaults["ocr_low_confidence_threshold"].default,
    )


def redact(extracted: ExtractedText, redactor: Redactor) -> str:
    """The redacted text of all pages, joined as the pipeline joins them."""
    redacted = redactor.redact_pages([page.text for page in extracted.pages])
    return "\n\n".join(redacted.pages)


def read_redacted(file_path: Path, redactor: Redactor) -> str:
    """The redacted text of one fixture file, as the pipeline makes it."""
    return redact(extract(file_path), redactor)


def quote_lines(exact_text: str) -> list[str]:
    """The lines of a letter long enough to be quoted, whitespace-normalised."""
    lines = [normalise_whitespace(line) for line in exact_text.splitlines()]
    return [line for line in lines if len(line.split()) >= MIN_QUOTE_WORDS]


def similarity(quote: str, text: str) -> float:
    """100 for an exact match, otherwise the partial_ratio of the best passage."""
    if quote in text:
        return 100.0
    return fuzz.partial_ratio(quote, text)


def score_true_quotes(
    exact: dict[str, str], ocr: dict[tuple[str, str], str]
) -> dict[str, list[ScoredQuote]]:
    """Per OCR variant: each letter's exact lines scored against that letter's OCR text."""
    by_variant: dict[str, list[ScoredQuote]] = {variant: [] for variant in OCR_VARIANTS}
    for (letter, variant), text in ocr.items():
        for quote in quote_lines(exact[letter]):
            by_variant[variant].append(
                ScoredQuote(quote, f"{letter} ({variant})", similarity(quote, text))
            )
    return by_variant


def score_false_quotes(exact: dict[str, str], ocr: dict[tuple[str, str], str]) -> list[ScoredQuote]:
    """Each letter's lines scored against every other letter's exact and OCR texts."""
    texts = {(letter, "exact text"): text for letter, text in exact.items()}
    texts.update(ocr)
    scored: list[ScoredQuote] = []
    for source, source_text in exact.items():
        for (target, variant), target_text in texts.items():
            if target == source:
                continue
            target_exact = normalise_whitespace(exact[target])
            for quote in quote_lines(source_text):
                if quote in target_exact:
                    continue  # a line both letters really contain
                scored.append(
                    ScoredQuote(quote, f"{target} ({variant})", similarity(quote, target_text))
                )
    return scored


def print_true_report(by_variant: dict[str, list[ScoredQuote]]) -> None:
    """A table of true-quote scores per variant, then the lowest-scoring quotes."""
    header = ["Variant", "Quotes", "Exact", "Lowest"] + [f"< {t:.0f}" for t in THRESHOLDS]
    print("True quotes (exact lines scored against OCR text of the same letter)")
    print(" | ".join(header))
    for variant, scored in by_variant.items():
        scores = [item.score for item in scored]
        row = [
            variant,
            str(len(scores)),
            str(sum(score == 100.0 for score in scores)),
            f"{min(scores):.1f}",
            *(str(sum(score < threshold for score in scores)) for threshold in THRESHOLDS),
        ]
        print(" | ".join(row))
    every = [item for scored in by_variant.values() for item in scored]
    print("\nLowest-scoring true quotes:")
    for item in sorted(every, key=lambda item: item.score)[:8]:
        print(f"  {item.score:5.1f}  {item.searched_in}: {item.quote}")


def print_false_report(scored: list[ScoredQuote]) -> None:
    """How high false quotes score, then the highest-scoring ones."""
    scores = [item.score for item in scored]
    print(f"\nFalse quotes (lines from other letters): {len(scores)} comparisons")
    print(f"  Highest score: {max(scores):.1f}")
    for threshold in THRESHOLDS:
        print(f"  At or above {threshold:.0f}: {sum(score >= threshold for score in scores)}")
    print("Highest-scoring false quotes:")
    for item in sorted(scored, key=lambda item: -item.score)[:8]:
        print(f"  {item.score:5.1f}  in {item.searched_in}: {item.quote}")


def print_confidence_report(confidences: dict[str, list[float]]) -> None:
    """The lowest and highest mean OCR confidence per variant."""
    print("OCR confidence per letter (0-100)")
    print("Variant | Letters | Lowest | Highest")
    for variant, values in confidences.items():
        print(f"{variant} | {len(values)} | {min(values):.1f} | {max(values):.1f}")
    print()


def main() -> None:
    """Render and read every letter, score the quotes, print the report."""
    redactor = Redactor.with_spacy_names()
    exact: dict[str, str] = {}
    ocr: dict[tuple[str, str], str] = {}
    confidences: dict[str, list[float]] = {variant: [] for variant in OCR_VARIANTS}
    with TemporaryDirectory() as folder:
        for letter in letter_names():
            render_letter(LETTERS_DIR / f"{letter}.txt", Path(folder), with_photos=True)
            exact[letter] = read_redacted(Path(folder) / f"{letter}_text_layer.pdf", redactor)
            for variant, suffix in OCR_VARIANTS.items():
                extracted = extract(Path(folder) / f"{letter}{suffix}")
                ocr[letter, variant] = normalise_whitespace(redact(extracted, redactor))
                # 0 when nothing was recognised at all, the worst case of low confidence.
                confidences[variant].append(extracted.ocr_confidence or 0.0)
    print_confidence_report(confidences)
    print_true_report(score_true_quotes(exact, ocr))
    print_false_report(score_false_quotes(exact, ocr))


if __name__ == "__main__":
    main()
