"""Runs the evaluation, prints the report and writes it to eval/reports/<date>.md.

Run from backend/, with the database running and the knowledge base ingested:
    uv run python -m eval.run_eval [--skip-llm] [--judge-model MODEL]

It costs about 100 paid LLM calls: one per letter, one per question and one per answer for
the judge. --skip-llm runs only what needs no LLM (the searches, and reading the letters),
and writes to eval/reports/<date>-no-llm.md so it never replaces a full report.

The numbers are written as they come out. If one looks bad, the fix belongs in the app, not
in the gold data or the questions.
"""

import argparse
import datetime
import logging
from pathlib import Path

from app.api.dependencies import get_knowledge_search
from app.config import Settings, get_settings
from app.knowledge.embedder import SentenceTransformerEmbedder
from app.knowledge.sources import load_sources
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.errors import LlmUnavailableError
from app.logging_setup import configure_logging
from app.privacy.redactor import Redactor
from eval.chat_eval import ChatResults, ChatTools, evaluate_chat
from eval.extraction_eval import AnalysedLetter, evaluate_extraction
from eval.gold import LETTERS_DIR, letter_names
from eval.measure_grounding_threshold import read_redacted
from eval.measurement import measure
from eval.questions import load_questions
from eval.report import EvalRun, render_report
from eval.retrieval_eval import evaluate_retrieval

REPORTS_DIR = Path(__file__).parent / "reports"


def read_letters(redactor: Redactor) -> tuple[dict[str, str], list[float]]:
    """Every letter's redacted text, and how many seconds each took to read and redact."""
    texts: dict[str, str] = {}
    seconds: list[float] = []
    for name in letter_names():
        with measure() as reading:
            texts[name] = read_redacted(LETTERS_DIR / f"{name}.png", redactor)
        seconds.append(reading.seconds)
    return texts, seconds


def run_evaluation(settings: Settings, *, skip_llm: bool, judge_model: str) -> EvalRun:
    """Run every part, the free ones first, so a broken setup fails before it costs money."""
    questions = load_questions()
    redactor = Redactor.with_spacy_names()
    embedder = SentenceTransformerEmbedder.from_settings(settings)

    print("Reading the letters ...")
    letter_texts, reading_seconds = read_letters(redactor)
    print("Searching the knowledge base ...")
    retrieval = evaluate_retrieval(questions, embedder, settings)

    letters: list[AnalysedLetter] | None = None
    chat: ChatResults | None = None
    if not skip_llm:
        llm = AnthropicProvider.from_settings(settings)
        judge_settings = settings.model_copy(update={"llm_model": judge_model})
        print("Analysing the letters (paid LLM calls) ...")
        letters = evaluate_extraction(settings, redactor, llm)
        print("Asking the chat and judging its answers (paid LLM calls) ...")
        chat = evaluate_chat(
            questions,
            ChatTools(
                search=get_knowledge_search(settings, embedder),
                llm=llm,
                judge=AnthropicProvider.from_settings(judge_settings),
                redactor=redactor,
                licences=load_sources().licences_by_name(),
                settings=settings,
                letters=letter_texts,
            ),
        )

    return EvalRun(
        date=datetime.date.today(),
        settings={
            "LLM": "not used" if skip_llm else settings.llm_model,
            "Judge": "not used" if skip_llm else judge_model,
            "Embedding model": settings.embedding_model,
            "Relevance threshold": str(settings.retrieval_min_similarity),
            "Grounding threshold": str(settings.grounding_min_similarity),
        },
        reading_seconds=reading_seconds,
        retrieval=retrieval,
        letters=letters,
        chat=chat,
    )


def main() -> None:
    """Run the evaluation and write the report."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip-llm", action="store_true", help="run only what needs no LLM")
    parser.add_argument("--judge-model", help="model that judges the answers (default: LLM_MODEL)")
    arguments = parser.parse_args()

    settings = get_settings()
    configure_logging("WARNING")
    # measure() makes the app log at INFO. Those lines are for measuring, not for reading.
    for handler in logging.getLogger().handlers:
        handler.setLevel(logging.WARNING)

    try:
        run = run_evaluation(
            settings,
            skip_llm=arguments.skip_llm,
            judge_model=arguments.judge_model or settings.llm_model,
        )
    except LlmUnavailableError as error:
        raise SystemExit(
            f"The LLM could not be reached, so no report was written: {error.user_message}\n"
            "Check ANTHROPIC_API_KEY and LLM_MODEL in backend/.env, or use --skip-llm."
        ) from error

    report = render_report(run)
    suffix = "-no-llm" if arguments.skip_llm else ""
    report_file = REPORTS_DIR / f"{run.date.isoformat()}{suffix}.md"
    report_file.write_text(report, encoding="utf-8")
    print(f"\n{report}\nWritten to {report_file}")


if __name__ == "__main__":
    main()
