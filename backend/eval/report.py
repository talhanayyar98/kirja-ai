"""Writes the evaluation results as a markdown report.

Parts that were not run say so, instead of being left out: a report without a chat section
could be read as a report of everything.
"""

import datetime
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from eval.chat_eval import AskedQuestion, ChatResults
from eval.extraction_eval import AnalysedLetter
from eval.measurement import Measurement
from eval.metrics import FieldCounts, mean_reciprocal_rank, percentile, recall_at, share
from eval.retrieval_eval import HYBRID, SEARCHES, RetrievalResults, SearchedQuestion

NOT_RUN = "**Not run.** This part needs the LLM, and the run was started with `--skip-llm`."
RECALL_K = 5


@dataclass(frozen=True)
class EvalRun:
    """Everything one run measured. None means that part was not run."""

    date: datetime.date
    # Setting name -> value, for the settings that decide the results.
    settings: dict[str, str]
    # Seconds to read and redact each letter, without the LLM.
    reading_seconds: list[float]
    retrieval: RetrievalResults
    letters: list[AnalysedLetter] | None
    chat: ChatResults | None


def render_report(run: EvalRun) -> str:
    """The whole report."""
    sections = [
        f"# Evaluation report, {run.date.isoformat()}",
        "Written by `make eval` (`backend/eval/run_eval.py`). All letters and people in it are "
        "fictional. How each number is measured, and its limits: ADR-038 in "
        "`docs/ARCHITECTURE.md`.",
        _table(["Setting", "Value"], run.settings.items()),
        _retrieval_section(run.retrieval),
        "## Letter analysis",
        NOT_RUN if run.letters is None else _extraction_section(run.letters),
        "## Chat",
        NOT_RUN if run.chat is None else _chat_section(run.chat),
        _latency_section(run),
    ]
    return "\n\n".join(sections) + "\n"


# --- Retrieval -----------------------------------------------------------------------


def _retrieval_section(results: RetrievalResults) -> str:
    """Recall and MRR per search and language, the relevance gate, and what was not found."""
    languages = {
        "all": results.guidance,
        "English": [item for item in results.guidance if item.question.language == "en"],
        "Finnish": [item for item in results.guidance if item.question.language == "fi"],
    }
    headers = ["Search"]
    for name, group in languages.items():
        headers += [f"Recall@{RECALL_K}, {name} ({len(group)})", f"MRR, {name}"]
    rows = [
        [search, *(cell for group in languages.values() for cell in _search_cells(group, search))]
        for search in SEARCHES
    ]
    missed = [
        f"- {item.question.question} (expected page: {_rank_text(item.rank(HYBRID))})"
        for item in results.guidance
        if recall_at([item.rank(HYBRID)], RECALL_K) == 0
    ]
    return "\n\n".join(
        [
            "## Retrieval",
            f"Recall@{RECALL_K} is the share of questions with a page that answers them among "
            f"the first {RECALL_K} passages found. MRR is the mean of 1 / the position of the "
            "first such passage. The number of questions is in brackets.",
            _table(headers, rows),
            "**Relevance gate:** the chat's LLM is given guidance for "
            f"{_count(item.passes_gate for item in results.guidance)} questions that guidance "
            f"answers, and for {_count(item.passes_gate for item in results.refuse)} questions "
            "that nothing answers.",
            f"**Not in the hybrid search's first {RECALL_K}:**\n\n{_list_or_none(missed)}",
        ]
    )


def _search_cells(group: Sequence[SearchedQuestion], search: str) -> list[str]:
    """Recall and MRR of one search on one group of questions."""
    ranks = [item.rank(search) for item in group]
    return [_decimal(recall_at(ranks, RECALL_K)), _decimal(mean_reciprocal_rank(ranks))]


def _rank_text(rank: int | None) -> str:
    """A rank in words."""
    return "not found" if rank is None else f"position {rank}"


# --- Letter analysis -----------------------------------------------------------------


def _extraction_section(letters: Sequence[AnalysedLetter]) -> str:
    """Precision and recall per field, date accuracy, grounding rate, and the mistakes."""
    fields = {
        "Deadlines": [letter.score.deadlines for letter in letters],
        "Amounts": [letter.score.amounts for letter in letters],
        "Reference numbers": [letter.score.reference_numbers for letter in letters],
        "Actions": [letter.score.actions for letter in letters],
    }
    totals = {name: sum(counts, FieldCounts()) for name, counts in fields.items()}
    exact_dates = sum(letter.score.exact_dates for letter in letters)
    verified = sum(letter.quote_count("verified") for letter in letters)
    unverified = sum(letter.quote_count("unverified") for letter in letters)
    mistakes = [
        f"- `{letter.name}`: {name.lower()}: {counts.found} of {counts.expected} found, "
        f"{counts.extracted - counts.correct} wrong"
        for position, letter in enumerate(letters)
        for name, all_counts in fields.items()
        if _has_mistake(counts := all_counts[position])
    ]
    return "\n\n".join(
        [
            f"{len(letters)} letters, {sum(letter.request.failed for letter in letters)} of them "
            "failed (everything in a failed letter counts as not found).",
            _table(
                ["Field", "Precision", "Recall"],
                [
                    [
                        name,
                        _fraction(total.correct, total.extracted),
                        _fraction(total.found, total.expected),
                    ]
                    for name, total in totals.items()
                ],
            ),
            "**Deadline dates exactly right:** "
            f"{_fraction(exact_dates, totals['Deadlines'].found)} of the deadlines found.",
            "**Grounding rate:** "
            f"{_fraction(verified, verified + unverified)} of the items the LLM extracted were "
            "verified in the letter. The others were shown as uncertain, not as facts.",
            f"**Mistakes:**\n\n{_list_or_none(mistakes)}",
        ]
    )


def _has_mistake(counts: FieldCounts) -> bool:
    """Something was missed, or something wrong was extracted."""
    return counts.found < counts.expected or counts.correct < counts.extracted


# --- Chat ----------------------------------------------------------------------------


def _chat_section(results: ChatResults) -> str:
    """Refusals, citations and faithfulness, and every question that went wrong."""
    answerable = [*results.guidance, *results.letter]
    questions = results.every_question()
    # A first answer was written if the user got one, or if its citations were rejected.
    written = [item for item in questions if item.answered or item.wrote_invalid_citations]
    claims = [claim for item in questions for claim in item.claims]
    rows = [
        ["Correct refusals", _count(item.refused for item in results.refuse)],
        ["Wrong refusals", _count(item.refused for item in answerable)],
        ["Valid citations at the first attempt", _count(_valid_citations(written))],
        ["Cites a page that answers it", _count(i.cites_expected_page for i in results.guidance)],
        ["Cites the letter that answers it", _count(i.cites_letter for i in results.letter)],
        ["Faithfulness: claims the judge found supported", _count(c.supported for c in claims)],
        ["Failed requests", _count(item.request.failed for item in questions)],
    ]
    wrong = [
        *(f"- Not refused: {i.question.question}" for i in results.refuse if not i.refused),
        *(f"- Not answered: {i.question.question}" for i in answerable if not i.answered),
    ]
    rejected = [
        f"- {item.question.question} Claim: {claim.claim} Judge: {claim.reason}"
        for item in questions
        for claim in item.claims
        if not claim.supported
    ]
    judged = sum(item.judgement is not None for item in questions)
    return "\n\n".join(
        [
            _table(["Measure", "Result"], rows),
            f"The judge scored {judged} of {sum(item.answered for item in questions)} answers. "
            "It is an LLM, so faithfulness is an estimate; `backend/eval/judge.py` lists its "
            "limits.",
            f"**Wrong outcomes:**\n\n{_list_or_none(wrong)}",
            f"**Claims the judge rejected:**\n\n{_list_or_none(rejected)}",
        ]
    )


def _valid_citations(written: Iterable[AskedQuestion]) -> Iterable[bool]:
    """For each answer the LLM wrote, whether its first attempt cited only real sources."""
    return (not item.wrote_invalid_citations for item in written)


# --- Latency and tokens --------------------------------------------------------------


def _latency_section(run: EvalRun) -> str:
    """Time and tokens per request, for the steps with and without the LLM."""
    searches = [item.seconds for item in [*run.retrieval.guidance, *run.retrieval.refuse]]
    rows = [
        ["Read and redact a letter (no LLM)", *_time_cells(run.reading_seconds), "0", "0"],
        ["Search the knowledge base (no LLM)", *_time_cells(searches), "0", "0"],
        ["Analyse a letter", *_request_cells([item.request for item in run.letters or []])],
        [
            "Answer a question",
            *_request_cells([i.request for i in run.chat.every_question()] if run.chat else []),
        ],
    ]
    return "\n\n".join(
        [
            "## Latency and tokens per request",
            "Wall-clock time on the machine that ran the evaluation. Tokens are means over the "
            "requests, retries included.",
            _table(
                ["Request", "Requests", "p50", "p95", "Input tokens", "Output tokens"],
                rows,
            ),
        ]
    )


def _time_cells(seconds: Sequence[float]) -> list[str]:
    """Number of requests, p50 and p95."""
    if not seconds:
        return ["not run", "-", "-"]
    return [
        str(len(seconds)),
        f"{percentile(seconds, 50):.2f} s",
        f"{percentile(seconds, 95):.2f} s",
    ]


def _request_cells(requests: Sequence[Measurement]) -> list[str]:
    """Number of requests, p50, p95, and mean input and output tokens."""
    times = _time_cells([request.seconds for request in requests])
    if not requests:
        return [*times, "-", "-"]
    return [
        *times,
        f"{statistics.mean(request.input_tokens for request in requests):.0f}",
        f"{statistics.mean(request.output_tokens for request in requests):.0f}",
    ]


# --- Formatting ----------------------------------------------------------------------


def _table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    """A markdown table."""
    lines = [headers, ["---"] * len(headers), *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)


def _list_or_none(items: Sequence[str]) -> str:
    """A markdown list, or "None."."""
    return "\n".join(items) if items else "None."


def _count(outcomes: Iterable[bool]) -> str:
    """How many of the outcomes are true, such as "11 of 12 (92%)"."""
    values = list(outcomes)
    return _fraction(sum(values), len(values))


def _fraction(part: int, whole: int) -> str:
    """ "11 of 12 (92%)". The counts are shown because the samples are small."""
    value = share(part, whole)
    return f"{part} of {whole}" if value is None else f"{part} of {whole} ({value:.0%})"


def _decimal(value: float | None) -> str:
    """Two decimals, or "-" if there is nothing to measure."""
    return "-" if value is None else f"{value:.2f}"
