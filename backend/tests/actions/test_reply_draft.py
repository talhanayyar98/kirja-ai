"""Tests for writing a reply draft: what the LLM is sent, the number check, the notice.

The LLM is a fake, so each test decides what the model answers and can inspect what it
was sent. The redactor is the real one with a name detector that finds one fake name.
"""

import json

import pytest

from app.actions.reply_draft import redact_analysis, write_reply_draft
from app.actions.review_notices import REVIEW_NOTICES
from app.llm.errors import InvalidLlmOutputError
from app.privacy.detectors import Detection
from app.privacy.redactor import Redactor
from app.schemas.actions import DraftLetter, ReplyDraftRequest
from app.schemas.letter import LetterAnalysis, OutputLanguage
from tests.analysis_builders import VERO_REDACTED_TEXT, vero_analysis
from tests.llm_fakes import FakeLlmProvider

# Fictional: an obviously fake name and a test identity code with a valid check character.
FAKE_NAME = "Liisa Testinen"
FAKE_HETU = "010170-988C"

FINNISH_CHECKLIST = {
    "title": "Seuraavat vaiheet",
    "body": "- Maksa 412,50 euroa viimeistään 15.3.2027 viitenumerolla 1234 5678 9012 3.",
}
ENGLISH_CHECKLIST = {
    "title": "Next steps",
    "body": "- Pay 412.50 euros by 15 March 2027 with reference 1234 5678 9012 3.",
}


def draft_json(
    finnish: dict[str, str] = FINNISH_CHECKLIST,
    translation: dict[str, str] | None = ENGLISH_CHECKLIST,
    kind: str = "checklist",
) -> str:
    """A draft as the LLM would return it."""
    answer: dict[str, object] = {"kind": kind, "finnish": finnish}
    if translation is not None:
        answer["translation"] = translation
    return json.dumps(answer)


@pytest.fixture
def redactor() -> Redactor:
    """The real redactor, with a name detector that finds only FAKE_NAME."""

    def find_names(text: str) -> list[Detection]:
        start = text.find(FAKE_NAME)
        if start == -1:
            return []
        return [Detection(start, start + len(FAKE_NAME), "NAME", FAKE_NAME)]

    return Redactor(name_detector=find_names)


def request(
    analysis: LetterAnalysis | None = None, language: OutputLanguage = "en"
) -> ReplyDraftRequest:
    return ReplyDraftRequest(
        letter=DraftLetter(
            redacted_text=VERO_REDACTED_TEXT,
            analysis=analysis if analysis is not None else vero_analysis(),
        ),
        output_language=language,
    )


def test_the_draft_comes_back_in_finnish_and_the_users_language(redactor: Redactor) -> None:
    llm = FakeLlmProvider(answers=[draft_json()])

    draft = write_reply_draft(request(), llm=llm, redactor=redactor)

    assert draft.kind == "checklist"
    assert draft.finnish.model_dump() == FINNISH_CHECKLIST
    assert draft.translation is not None
    assert draft.translation.model_dump() == ENGLISH_CHECKLIST
    assert draft.review_notice == REVIEW_NOTICES["en"]
    assert draft.redactions == []
    assert len(llm.calls) == 1


def test_for_a_finnish_user_there_is_no_translation(redactor: Redactor) -> None:
    llm = FakeLlmProvider(answers=[draft_json(translation=None, kind="reply")])

    draft = write_reply_draft(request(language="fi"), llm=llm, redactor=redactor)

    assert draft.kind == "reply"
    assert draft.translation is None
    assert draft.review_notice == REVIEW_NOTICES["fi"]


def test_a_missing_translation_gets_the_one_validation_retry(redactor: Redactor) -> None:
    # The English schema requires a translation, so the provider asks once more.
    llm = FakeLlmProvider(answers=[draft_json(translation=None), draft_json()])

    draft = write_reply_draft(request(language="en"), llm=llm, redactor=redactor)

    assert draft.translation is not None
    assert len(llm.calls) == 2


def test_the_llm_gets_the_analysis_and_not_the_rest_of_the_letter(redactor: Redactor) -> None:
    llm = FakeLlmProvider(answers=[draft_json()])

    write_reply_draft(request(language="uk"), llm=llm, redactor=redactor)

    (call,) = llm.calls
    user_message = call.conversation[0].text
    assert "<output_language>Ukrainian (українська)</output_language>" in user_message
    assert '"summary": "You have unpaid tax. Pay 412.50 euros by 15 March 2027."' in user_message
    assert '"date": "2027-03-15"' in user_message
    # Lines of the letter that are not in the analysis are not sent.
    assert "KUVITTEELLINEN TESTIKIRJE" not in call.all_text()
    assert "[ADDRESS_1]" not in user_message


def test_a_draft_with_an_invented_number_is_regenerated_once(redactor: Redactor) -> None:
    invented = {"title": "Seuraavat vaiheet", "body": "- Soita numeroon 029 497 000."}
    llm = FakeLlmProvider(answers=[draft_json(finnish=invented), draft_json()])

    draft = write_reply_draft(request(), llm=llm, redactor=redactor)

    assert draft.finnish.model_dump() == FINNISH_CHECKLIST
    assert len(llm.calls) == 2
    second_request = llm.calls[1].conversation[0].text
    assert "<draft_problems>" in second_request
    assert "It contains the number 029, which is not in the analysis." in second_request
    # The first request had no problems section.
    assert "<draft_problems>" not in llm.calls[0].conversation[0].text


def test_a_second_draft_with_an_invented_number_is_an_error(redactor: Redactor) -> None:
    invented = {"title": "Seuraavat vaiheet", "body": "- Maksa 99 euroa."}
    llm = FakeLlmProvider(answers=[draft_json(finnish=invented)])

    with pytest.raises(InvalidLlmOutputError, match="details that are not in your letter"):
        write_reply_draft(request(), llm=llm, redactor=redactor)
    assert len(llm.calls) == 2


def test_an_invented_number_in_the_translation_counts_too(redactor: Redactor) -> None:
    translation = {"title": "Next steps", "body": "- Pay within 30 days."}
    llm = FakeLlmProvider(answers=[draft_json(translation=translation), draft_json()])

    write_reply_draft(request(), llm=llm, redactor=redactor)

    assert len(llm.calls) == 2


def test_personal_data_sent_back_in_the_analysis_is_redacted_before_the_llm(
    redactor: Redactor,
) -> None:
    # As if the browser had put the original values back before sending the analysis.
    analysis = vero_analysis(
        summary=f"A reminder for {FAKE_NAME}, identity code {FAKE_HETU}.",
    )
    llm = FakeLlmProvider(answers=[draft_json()])

    draft = write_reply_draft(request(analysis), llm=llm, redactor=redactor)

    sent = llm.calls[0].all_text()
    assert FAKE_NAME not in sent and FAKE_HETU not in sent
    # The letter already has [NAME_1], so the new name continues the numbering.
    assert "A reminder for [NAME_2], identity code [HETU_1]." in sent
    assert {(r.placeholder, r.original) for r in draft.redactions} == {
        ("[NAME_2]", FAKE_NAME),
        ("[HETU_1]", FAKE_HETU),
    }


def test_redacting_an_already_redacted_analysis_changes_nothing(redactor: Redactor) -> None:
    analysis = vero_analysis()

    redacted, redactions = redact_analysis(
        DraftLetter(redacted_text=VERO_REDACTED_TEXT, analysis=analysis), redactor
    )

    assert redacted == analysis
    assert redactions == []


def test_a_placeholder_from_a_new_redaction_may_be_used_in_the_draft(redactor: Redactor) -> None:
    analysis = vero_analysis(summary=f"A reminder for {FAKE_NAME}.")
    finnish = {"title": "Vastaus", "body": "Hyvä vastaanottaja,\n...\n[NAME_2]"}
    llm = FakeLlmProvider(answers=[draft_json(finnish=finnish, kind="reply")])

    draft = write_reply_draft(request(analysis), llm=llm, redactor=redactor)

    assert draft.finnish.body.endswith("[NAME_2]")
    assert len(llm.calls) == 1
