"""A manual demo of the actions on the fictional letters, with the REAL LLM.

Run from backend/:
    uv run python -m eval.actions_demo <output-directory>

For each fictional fixture letter it runs the same pipeline as POST /letters/analyze,
writes the letter's deadlines to <output-directory>/<letter>.ics (the file
POST /actions/ics returns), and prints the reply draft that POST /actions/reply-draft
returns, in the language listed below. The .ics files are for trying the import into
a calendar app by hand.

It costs at least eight paid LLM calls: one analysis and one draft per letter, plus one
more for each draft that is regenerated. Drafts vary from run to run; nothing here is a
test.
"""

import datetime
import sys
from pathlib import Path

from app import pipeline
from app.actions.ics import NoDeadlinesError, build_calendar
from app.actions.reply_draft import write_reply_draft
from app.config import get_settings
from app.llm.anthropic_provider import AnthropicProvider
from app.logging_setup import configure_logging
from app.privacy.redactor import Redactor
from app.schemas.actions import DraftLetter, ReplyDraft, ReplyDraftRequest
from app.schemas.letter import OutputLanguage
from eval.gold import LETTERS_DIR

# (fixture letter, the user's language). Finnish once, to show a draft without translation.
LETTERS: list[tuple[str, OutputLanguage]] = [
    ("vero_payment_reminder", "en"),
    ("migri_additional_information", "en"),
    ("kela_information_request", "uk"),
    ("housing_company_notice", "fi"),
]


def print_draft(draft: ReplyDraft) -> None:
    """The draft as the user would see it, notice first."""
    print(f"[{draft.kind}] {draft.review_notice}")
    print_text(draft.finnish.title, draft.finnish.body)
    if draft.translation is not None:
        print_text(f"-- translation: {draft.translation.title}", draft.translation.body)
    if draft.redactions:
        types = ", ".join(redaction.type for redaction in draft.redactions)
        print(f"\n  New placeholders created when the analysis was redacted again: {types}")


def print_text(title: str, body: str) -> None:
    """One language version of the draft, indented."""
    print(f"\n  {title}\n")
    print("\n".join(f"  {line}" for line in body.splitlines()))


def main() -> None:
    """Analyse each letter, write its calendar file, and print its draft."""
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m eval.actions_demo <output-directory>")
    output_dir = Path(sys.argv[1])
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = get_settings()
    # WARNING, so a regenerated draft shows up as a log line.
    configure_logging("WARNING")
    redactor = Redactor.with_spacy_names()
    llm = AnthropicProvider.from_settings(settings)

    for name, language in LETTERS:
        analysed = pipeline.analyze_letter(
            (LETTERS_DIR / f"{name}.png").read_bytes(),
            settings=settings,
            redactor=redactor,
            llm=llm,
            output_language=language,
        )
        print(f"\n===== {name}.png (fictional), language {language}")
        if analysed.analysis is None:
            print("No text found.")
            continue

        try:
            ical = build_calendar(
                analysed.analysis,
                reminder_days_before=settings.ics_reminder_days_before,
                created_at=datetime.datetime.now(datetime.UTC),
            )
        except NoDeadlinesError as error:
            print(f"Calendar: {error.user_message}")
        else:
            ics_path = output_dir / f"{name}.ics"
            ics_path.write_bytes(ical)
            dates = ", ".join(d.date.isoformat() for d in analysed.analysis.deadlines)
            print(f"Calendar: {ics_path} ({dates})")

        request = ReplyDraftRequest(
            letter=DraftLetter(redacted_text=analysed.redacted_text, analysis=analysed.analysis),
            output_language=language,
        )
        print_draft(write_reply_draft(request, llm=llm, redactor=redactor))


if __name__ == "__main__":
    main()
