"""Runs the full analysis, with the real LLM, on the fictional fixture letters.

Run from backend/ (needs ANTHROPIC_API_KEY and LLM_MODEL in backend/.env):
    uv run python -m eval.analyze_fixtures [--variant png] [--language fi]

Each letter costs one LLM call (two if the first answer fails validation). For every
letter it prints the analysis as JSON, then a one-line summary of what was verified and
what was moved to uncertainties. This is the manual check for Phase 3; the measured
evaluation with gold answers is Phase 8's eval/run_eval.py.
"""

import argparse
from pathlib import Path
from typing import get_args

from app import pipeline
from app.config import get_settings
from app.llm.anthropic_provider import AnthropicProvider
from app.logging_setup import configure_logging
from app.privacy.redactor import Redactor
from app.schemas.letter import LetterAnalysis, OutputLanguage

LETTERS_DIR = Path(__file__).parent / "fixtures" / "letters"
VARIANTS = {
    "text_layer": "_text_layer.pdf",
    "png": ".png",
    "scanned": "_scanned.pdf",
    "photo": "_photo.jpg",
    "low_quality": "_low_quality.jpg",
}


def fixture_files(variant: str) -> list[Path]:
    """One file per fixture letter, in the chosen variant."""
    suffix = VARIANTS[variant]
    letter_names = sorted(path.stem for path in LETTERS_DIR.glob("*.txt"))
    return [LETTERS_DIR / f"{name}{suffix}" for name in letter_names]


def summary_line(analysis: LetterAnalysis) -> str:
    """Counts of what the analysis contains."""
    return (
        f"deadlines={len(analysis.deadlines)} amounts={len(analysis.amounts)} "
        f"references={len(analysis.reference_numbers)} actions={len(analysis.required_actions)} "
        f"uncertainties={len(analysis.uncertainties)}"
    )


def main() -> None:
    """Analyse each fixture letter and print the results."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--variant", choices=sorted(VARIANTS), default="text_layer")
    parser.add_argument("--language", choices=get_args(OutputLanguage), default="en")
    arguments = parser.parse_args()

    settings = get_settings()
    # Warnings and errors only, so the analyses are readable. Validation retries and
    # date mismatches are warnings, so they still show.
    configure_logging("WARNING")
    redactor = Redactor.with_spacy_names()
    llm = AnthropicProvider.from_settings(settings)

    for path in fixture_files(arguments.variant):
        response = pipeline.analyze_letter(
            path.read_bytes(),
            settings=settings,
            redactor=redactor,
            llm=llm,
            output_language=arguments.language,
        )
        print(f"\n=== {path.name} (model {settings.llm_model})")
        if response.analysis is None:
            print("No text found; nothing was analysed.")
            continue
        print(response.analysis.model_dump_json(indent=2))
        print(f"--> {summary_line(response.analysis)}")


if __name__ == "__main__":
    main()
