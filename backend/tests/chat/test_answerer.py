"""Tests for answering a question: refusals, the relevance gate, citations and redaction.

The LLM and the knowledge-base search are fakes, so each test decides exactly what the
model answers and what the search finds, and can inspect everything the model was sent.
"""

import pytest

from app.chat.answerer import answer_question
from app.chat.refusals import refusal_message
from app.config import Settings, get_settings
from app.privacy.detectors import Detection
from app.privacy.redactor import Redactor
from app.schemas.chat import ChatAnswer, ChatLetter, ChatMessage, ChatRequest, LetterCitation
from app.schemas.letter import LetterAnalysis
from tests.chat_fakes import (
    FAKE_LICENCES,
    NOT_FOUND_JSON,
    FakeSearch,
    guidance_hit,
    model_answer_json,
)
from tests.llm_fakes import FakeLlmProvider

# The fictional Vero reminder after redaction, as POST /letters/analyze returns it.
LETTER = (
    "KUVITTEELLINEN TESTIKIRJE - FICTIONAL TEST LETTER\n"
    "Verohallinto\n"
    "MAKSUMUISTUTUS\n"
    "[NAME_1]\n"
    "[ADDRESS_1]\n"
    "Maksamatta on 412,50 euroa.\n"
    "Maksa summa viimeistään 15.3.2027."
)
# A fictional personal identity code with a valid check character.
FAKE_HETU = "010170-988C"
FAKE_NAME = "Liisa Testinen"


@pytest.fixture
def settings(test_environment: None) -> Settings:
    return get_settings()


@pytest.fixture
def redactor() -> Redactor:
    """The real redactor, with a name detector that finds only FAKE_NAME."""

    def find_names(text: str) -> list[Detection]:
        start = text.find(FAKE_NAME)
        if start == -1:
            return []
        return [Detection(start, start + len(FAKE_NAME), "NAME", FAKE_NAME)]

    return Redactor(name_detector=find_names)


def analysis(sender: str | None = "Verohallinto") -> LetterAnalysis:
    return LetterAnalysis(
        sender=sender,
        letter_type="payment reminder",
        summary="You owe back tax.",
        deadlines=[],
        amounts=[],
        reference_numbers=[],
        required_actions=[],
        uncertainties=[],
    )


def request(
    question: str = "When do I have to pay?",
    *,
    letter_text: str = LETTER,
    history: list[ChatMessage] | None = None,
    sender: str | None = "Verohallinto",
) -> ChatRequest:
    return ChatRequest(
        letter=ChatLetter(redacted_text=letter_text, analysis=analysis(sender)),
        history=history or [],
        question=question,
        output_language="en",
    )


def ask(
    chat_request: ChatRequest,
    *,
    search: FakeSearch,
    llm: FakeLlmProvider,
    redactor: Redactor,
    settings: Settings,
) -> ChatAnswer:
    return answer_question(
        chat_request,
        search=search,
        llm=llm,
        redactor=redactor,
        licences=FAKE_LICENCES,
        settings=settings,
    )


# --- Refusals decided in code ---------------------------------------------------------------


def test_no_letter_text_and_no_relevant_guidance_is_refused_without_asking_the_llm(
    settings: Settings, redactor: Redactor
) -> None:
    search = FakeSearch(hits=[guidance_hit(1, 0.79), guidance_hit(2, None)])
    llm = FakeLlmProvider()

    answer = ask(
        request(letter_text=""), search=search, llm=llm, redactor=redactor, settings=settings
    )

    assert answer.refused
    assert answer.refusal_reason == "no_sources"
    assert answer.answer == refusal_message("en", "Verohallinto")
    assert answer.citations == []
    assert llm.calls == []


def test_the_llm_saying_the_sources_do_not_answer_is_refused_with_the_backend_message(
    settings: Settings, redactor: Redactor
) -> None:
    llm = FakeLlmProvider(answers=[NOT_FOUND_JSON])

    answer = ask(
        request("Recipe for karjalanpiirakka?", sender=None),
        search=FakeSearch(),
        llm=llm,
        redactor=redactor,
        settings=settings,
    )

    assert answer.refused
    assert answer.refusal_reason == "not_in_sources"
    assert answer.answer == refusal_message("en", None)
    assert len(llm.calls) == 1


def test_a_refusal_never_contains_the_models_own_text(
    settings: Settings, redactor: Redactor
) -> None:
    llm = FakeLlmProvider(answers=[model_answer_json("Probably 30 days [L7].", answer_found=False)])

    answer = ask(request(), search=FakeSearch(), llm=llm, redactor=redactor, settings=settings)

    assert answer.refused
    assert "Probably" not in answer.answer


# --- The relevance gate ---------------------------------------------------------------------


def test_guidance_below_the_threshold_never_reaches_the_llm(
    settings: Settings, redactor: Redactor
) -> None:
    search = FakeSearch(
        hits=[
            guidance_hit(1, 0.90, "Relevant passage about due dates."),
            guidance_hit(2, 0.80, "Irrelevant passage just below the threshold."),
            guidance_hit(3, None, "Keyword-only passage.", keyword_rank=1),
        ]
    )
    llm = FakeLlmProvider(answers=[model_answer_json("Due dates are in MyTax [1].")])

    ask(request(), search=search, llm=llm, redactor=redactor, settings=settings)

    sent = llm.calls[0].all_text()
    assert "Relevant passage about due dates." in sent
    assert "Irrelevant passage" not in sent
    assert "Keyword-only passage." not in sent


def test_at_most_the_configured_number_of_guidance_chunks_is_used(
    settings: Settings, redactor: Redactor
) -> None:
    hits = [guidance_hit(number, 0.9, f"Passage number {number}.") for number in range(1, 8)]
    llm = FakeLlmProvider(answers=[model_answer_json("See [5].")])

    ask(request(), search=FakeSearch(hits=hits), llm=llm, redactor=redactor, settings=settings)

    sent = llm.calls[0].all_text()
    assert settings.chat_max_guidance_chunks == 5
    assert "Passage number 5." in sent
    assert "Passage number 6." not in sent


def test_a_citation_of_a_chunk_that_was_filtered_out_is_invalid(
    settings: Settings, redactor: Redactor
) -> None:
    # Only one chunk passes the gate, so [2] does not exist for this answer.
    search = FakeSearch(hits=[guidance_hit(1, 0.9), guidance_hit(2, 0.5)])
    llm = FakeLlmProvider(answers=[model_answer_json("Pay in MyTax [2].")] * 2)

    answer = ask(request(), search=search, llm=llm, redactor=redactor, settings=settings)

    assert answer.refused
    assert answer.refusal_reason == "invalid_citations"


# --- Answers and citation validation ----------------------------------------------------------


def test_a_valid_answer_returns_its_citations_in_order(
    settings: Settings, redactor: Redactor
) -> None:
    search = FakeSearch(hits=[guidance_hit(1, 0.9, "Pay in MyTax.")])
    llm = FakeLlmProvider(
        answers=[model_answer_json("Pay 412,50 euros [L6] by 15.3.2027 [L7]. Use MyTax [1].")]
    )

    answer = ask(request(), search=search, llm=llm, redactor=redactor, settings=settings)

    assert not answer.refused
    assert answer.refusal_reason is None
    assert answer.answer == "Pay 412,50 euros [L6] by 15.3.2027 [L7]. Use MyTax [1]."
    assert [citation.id for citation in answer.citations] == ["L6", "L7", "1"]
    assert answer.citations[0] == LetterCitation(
        id="L6", line_number=6, text="Maksamatta on 412,50 euroa."
    )
    assert len(llm.calls) == 1


def test_an_invalid_citation_gets_one_regeneration_that_is_told_the_problem(
    settings: Settings, redactor: Redactor
) -> None:
    llm = FakeLlmProvider(
        answers=[
            model_answer_json("Pay by 15.3.2027 [L7]. Interest applies [3]."),
            model_answer_json("Pay by 15.3.2027 [L7]."),
        ]
    )

    answer = ask(request(), search=FakeSearch(), llm=llm, redactor=redactor, settings=settings)

    assert not answer.refused
    assert answer.answer == "Pay by 15.3.2027 [L7]."
    assert len(llm.calls) == 2
    retry_message = llm.calls[1].conversation[0].text
    assert "<citation_problems>" in retry_message
    assert "[3] is not one of the sources you were given." in retry_message
    assert "[L1], [L2], [L3], [L4], [L5], [L6], [L7]" in retry_message
    # The first request had no correction in it.
    assert "<citation_problems>" not in llm.calls[0].conversation[0].text


def test_an_answer_without_citations_is_regenerated(settings: Settings, redactor: Redactor) -> None:
    llm = FakeLlmProvider(
        answers=[model_answer_json("Pay soon."), model_answer_json("Pay by 15.3.2027 [L7].")]
    )

    answer = ask(request(), search=FakeSearch(), llm=llm, redactor=redactor, settings=settings)

    assert not answer.refused
    assert len(llm.calls) == 2


def test_invalid_citations_twice_are_refused_after_exactly_one_regeneration(
    settings: Settings, redactor: Redactor
) -> None:
    llm = FakeLlmProvider(answers=[model_answer_json("Pay [9]."), model_answer_json("Pay [1, 2].")])

    answer = ask(request(), search=FakeSearch(), llm=llm, redactor=redactor, settings=settings)

    assert answer.refused
    assert answer.refusal_reason == "invalid_citations"
    assert answer.answer == refusal_message("en", "Verohallinto")
    assert answer.citations == []
    assert len(llm.calls) == 2


def test_not_found_on_the_regeneration_is_refused_as_not_in_sources(
    settings: Settings, redactor: Redactor
) -> None:
    llm = FakeLlmProvider(answers=[model_answer_json("Pay [9]."), NOT_FOUND_JSON])

    answer = ask(request(), search=FakeSearch(), llm=llm, redactor=redactor, settings=settings)

    assert answer.refusal_reason == "not_in_sources"


# --- Redaction and the conversation -------------------------------------------------------------


def test_personal_data_in_the_question_is_redacted_before_search_and_llm(
    settings: Settings, redactor: Redactor
) -> None:
    search = FakeSearch()
    llm = FakeLlmProvider(answers=[model_answer_json("The letter is for [NAME_1] [L4].")])
    question = f"I am {FAKE_NAME}, my code is {FAKE_HETU}. Is this letter for me?"

    answer = ask(request(question), search=search, llm=llm, redactor=redactor, settings=settings)

    sent = llm.calls[0].all_text()
    assert FAKE_HETU not in sent and FAKE_NAME not in sent
    assert search.questions == ["I am [NAME_2], my code is [HETU_1]. Is this letter for me?"]
    # [NAME_1] is the letter's own placeholder; the question's name gets the next number.
    assert {(r.placeholder, r.original) for r in answer.redactions} == {
        ("[NAME_2]", FAKE_NAME),
        ("[HETU_1]", FAKE_HETU),
    }


def test_personal_data_in_the_conversation_is_redacted(
    settings: Settings, redactor: Redactor
) -> None:
    history = [ChatMessage(role="user", text=f"My number is {FAKE_HETU}.")]
    llm = FakeLlmProvider(answers=[model_answer_json("Pay by 15.3.2027 [L7].")])

    ask(
        request(history=history), search=FakeSearch(), llm=llm, redactor=redactor, settings=settings
    )

    assert FAKE_HETU not in llm.calls[0].all_text()


def test_only_recent_messages_are_sent_and_without_their_citation_markers(
    settings: Settings, redactor: Redactor
) -> None:
    history = [ChatMessage(role="user", text=f"Old question {number}?") for number in range(4)]
    history += [
        ChatMessage(role="user", text="How much do I owe?"),
        ChatMessage(role="assistant", text="You owe 412,50 euros [L6][2]."),
        ChatMessage(role="user", text="Thanks."),
        ChatMessage(role="assistant", text="You are welcome."),
    ]
    llm = FakeLlmProvider(answers=[model_answer_json("By 15.3.2027 [L7].")])

    ask(
        request("And by when?", history=history),
        search=FakeSearch(),
        llm=llm,
        redactor=redactor,
        settings=settings,
    )

    sent = llm.calls[0].conversation[0].text
    assert settings.chat_max_history_messages == 6
    assert "Old question 0?" not in sent and "Old question 1?" not in sent
    assert "Old question 2?" in sent
    assert '<message role="assistant">You owe 412,50 euros.</message>' in sent


def test_a_follow_up_is_searched_together_with_the_users_previous_message(
    settings: Settings, redactor: Redactor
) -> None:
    history = [
        ChatMessage(role="user", text="Can I pay in instalments?"),
        ChatMessage(role="assistant", text="Yes, in as many as you like [1]."),
    ]
    search = FakeSearch()
    llm = FakeLlmProvider(answers=[model_answer_json("By 15.3.2027 [L7].")])

    ask(
        request("What if I miss one?", history=history),
        search=search,
        llm=llm,
        redactor=redactor,
        settings=settings,
    )

    assert search.questions == ["Can I pay in instalments?\nWhat if I miss one?"]
    # The prompt still asks only the new question.
    assert "<question>\nWhat if I miss one?\n</question>" in llm.calls[0].conversation[0].text


def test_the_letter_is_shown_to_the_llm_with_numbered_lines(
    settings: Settings, redactor: Redactor
) -> None:
    llm = FakeLlmProvider(answers=[model_answer_json("By 15.3.2027 [L7].")])

    ask(request(), search=FakeSearch(), llm=llm, redactor=redactor, settings=settings)

    sent = llm.calls[0].conversation[0].text
    assert "[L4] [NAME_1]\n" in sent
    assert "[L7] Maksa summa viimeistään 15.3.2027.\n</letter>" in sent
    assert "<question>\nWhen do I have to pay?\n</question>" in sent
