"""Measures how well the spaCy name detector finds person names in letter-like text.

Run from backend/:
    uv run python -m eval.measure_name_detection [--model fi_core_news_md]

Two labelled sources, both fictional:
- eval/fixtures/name_sentences.json: short sentences in the style of official letters,
  including inflected names and sentences with no names at all;
- the NAME entries of eval/fixtures/letters/*.gold.json, run on the letters' .txt text.

For every labelled name occurrence, the result is one of:
- fully covered: one detection spans the whole name, so redaction hides all of it;
- partly covered: a detection overlaps the name but leaves part of it visible;
- missed.
Precision is the share of detections that overlap a labelled name. The results are
recorded by hand in docs/PRIVACY.md.
"""

import argparse
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from app.privacy.detectors import SPACY_MODEL, Detection, SpacyNameDetector

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@dataclass(frozen=True)
class Sample:
    """A text and the person names it contains."""

    text: str
    names: list[str]


@dataclass
class Score:
    """Counts for one source of samples."""

    names: int = 0
    fully_covered: int = 0
    partly_covered: int = 0
    detections: int = 0
    correct_detections: int = 0
    seconds: float = 0.0
    calls: int = 0
    missed: list[str] = field(default_factory=list)
    wrong_detections: list[str] = field(default_factory=list)


def load_sentence_samples() -> list[Sample]:
    """The labelled sentences."""
    data = json.loads((FIXTURES_DIR / "name_sentences.json").read_text(encoding="utf-8"))
    return [Sample(item["text"], item["names"]) for item in data["sentences"]]


def load_letter_samples() -> list[Sample]:
    """Each fixture letter's text with the names from its gold file."""
    samples: list[Sample] = []
    for gold_path in sorted((FIXTURES_DIR / "letters").glob("*.gold.json")):
        gold = json.loads(gold_path.read_text(encoding="utf-8"))
        letter_path = gold_path.with_name(gold_path.name.replace(".gold.json", ".txt"))
        samples.append(Sample(letter_path.read_text(encoding="utf-8"), gold["pii"].get("NAME", [])))
    return samples


def score_samples(detector: SpacyNameDetector, samples: list[Sample]) -> Score:
    """Run the detector on every sample and count the outcomes."""
    score = Score()
    for sample in samples:
        started = time.perf_counter()
        detections = detector(sample.text)
        score.seconds += time.perf_counter() - started
        score.calls += 1
        _score_one(sample, detections, score)
    return score


def _score_one(sample: Sample, detections: list[Detection], score: Score) -> None:
    """Add one sample's outcomes to `score`."""
    name_spans = [
        (match.start(), match.end(), name)
        for name in sample.names
        for match in re.finditer(re.escape(name), sample.text)
    ]
    for start, end, name in name_spans:
        score.names += 1
        if any(d.start <= start and d.end >= end for d in detections):
            score.fully_covered += 1
        elif any(d.start < end and d.end > start for d in detections):
            score.partly_covered += 1
            score.missed.append(f"{name} (partly)")
        else:
            score.missed.append(name)

    for detection in detections:
        score.detections += 1
        if any(detection.start < end and detection.end > start for start, end, _ in name_spans):
            score.correct_detections += 1
        else:
            score.wrong_detections.append(detection.text)


def _percent(part: int, whole: int) -> str:
    return "n/a" if whole == 0 else f"{100 * part / whole:.0f}%"


def print_report(model_name: str, scores: dict[str, Score]) -> None:
    """Print the results as a markdown table plus the misses and wrong detections."""
    print(f"Model: {model_name}\n")
    print("| Source | Names | Fully covered | Partly | Missed | Precision | ms per call |")
    print("| ------ | ----- | ------------- | ------ | ------ | --------- | ----------- |")
    for source, score in scores.items():
        missed = score.names - score.fully_covered - score.partly_covered
        milliseconds = 1000 * score.seconds / score.calls if score.calls else 0.0
        print(
            f"| {source} | {score.names} | {score.fully_covered} "
            f"({_percent(score.fully_covered, score.names)}) | {score.partly_covered} | "
            f"{missed} | {_percent(score.correct_detections, score.detections)} "
            f"({score.correct_detections}/{score.detections}) | {milliseconds:.0f} |"
        )
    for source, score in scores.items():
        print(f"\n{source}: missed or partial: {score.missed or 'none'}")
        print(f"{source}: detections that are not names: {score.wrong_detections or 'none'}")


def main() -> None:
    """Measure the chosen model on both labelled sources."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=SPACY_MODEL, help="installed spaCy model name")
    arguments = parser.parse_args()

    detector = SpacyNameDetector.load(arguments.model)
    scores = {
        "Sentences": score_samples(detector, load_sentence_samples()),
        "Fixture letters": score_samples(detector, load_letter_samples()),
    }
    print_report(arguments.model, scores)


if __name__ == "__main__":
    main()
