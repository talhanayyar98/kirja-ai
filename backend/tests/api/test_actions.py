"""Tests for POST /actions/ics and POST /actions/reply-draft: the HTTP contract and the logs.

The app is the real one with a fake LLM (see tests/llm_fakes.build_app); the redactor is
the real one, spaCy model included. The analysis is sent as JSON exactly as
POST /letters/analyze would return it.
"""

import datetime
import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from icalendar import Calendar

from app.config import get_settings
from app.llm.errors import LlmUnavailableError
from app.logging_setup import configure_logging
from tests.analysis_builders import VERO_REDACTED_TEXT, vero_analysis
from tests.llm_fakes import FakeLlmProvider

# Fictional: a test identity code with a valid check character, and an example.com email.
FAKE_HETU = "010170-988C"
FAKE_EMAIL = "testi.testinen@example.com"

DRAFT_ANSWER = json.dumps(
    {
        "kind": "checklist",
        "finnish": {
            "title": "Seuraavat vaiheet",
            "body": "- Maksa 412,50 euroa viimeistään 15.3.2027 tilille [IBAN_1].",
        },
        "translation": {
            "title": "Next steps",
            "body": "- Pay 412.50 euros by 15 March 2027 to [IBAN_1].",
        },
    }
)


def analysis_json(**fields: object) -> dict[str, Any]:
    return vero_analysis(**fields).model_dump(mode="json")


def draft_body(language: str = "en", **analysis_fields: object) -> dict[str, Any]:
    return {
        "letter": {
            "redacted_text": VERO_REDACTED_TEXT,
            "analysis": analysis_json(**analysis_fields),
        },
        "output_language": language,
    }


def test_the_calendar_is_a_downloadable_ics_file(client: TestClient) -> None:
    response = client.post("/actions/ics", json={"analysis": analysis_json()})

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    assert response.headers["content-disposition"] == ('attachment; filename="kirje-deadlines.ics"')
    calendar = Calendar.from_ical(response.content)
    assert [event.start for event in calendar.events] == [
        datetime.date(2027, 3, 15),
        datetime.date(2027, 4, 1),
    ]


def test_the_reminder_uses_the_configured_number_of_days(app: FastAPI, client: TestClient) -> None:
    settings = get_settings().model_copy(update={"ics_reminder_days_before": 7})
    app.dependency_overrides[get_settings] = lambda: settings

    response = client.post("/actions/ics", json={"analysis": analysis_json()})

    first_event = Calendar.from_ical(response.content).events[0]
    (alarm_time,) = first_event.alarms.times
    assert alarm_time.trigger == datetime.datetime(2027, 3, 8, 9, 0)


def test_a_letter_without_deadlines_is_a_422(client: TestClient) -> None:
    response = client.post(
        "/actions/ics", json={"analysis": analysis_json(deadlines=[], required_actions=[])}
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "The letter has no confirmed deadlines to add to a calendar."
    )


def test_the_calendar_text_does_not_reach_the_logs(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging("DEBUG")

    response = client.post("/actions/ics", json={"analysis": analysis_json()})

    assert response.status_code == 200
    log_output = capsys.readouterr().out
    messages = {json.loads(line)["message"] for line in log_output.splitlines() if line}
    assert "Calendar built" in messages
    for content in ("Pay the unpaid tax", "Maksa summa", "1234 5678 9012 3"):
        assert content not in log_output


def test_a_reply_draft_comes_back_marked_for_review(
    client: TestClient, fake_llm: FakeLlmProvider
) -> None:
    fake_llm.answers = [DRAFT_ANSWER]

    response = client.post("/actions/reply-draft", json=draft_body())

    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "checklist"
    assert body["finnish"]["title"] == "Seuraavat vaiheet"
    assert body["translation"]["body"] == "- Pay 412.50 euros by 15 March 2027 to [IBAN_1]."
    assert body["review_notice"].startswith("This is a draft written by AI")
    assert body["redactions"] == []


def test_the_analysis_from_letters_analyze_is_accepted_unchanged(
    client: TestClient, fake_llm: FakeLlmProvider
) -> None:
    # Every field, including the defaults the response always carries (verified, currency).
    fake_llm.answers = [DRAFT_ANSWER]
    body = draft_body()
    assert body["letter"]["analysis"]["amounts"][0]["currency"] == "EUR"
    assert body["letter"]["analysis"]["deadlines"][0]["source"]["verified"] is True

    assert client.post("/actions/reply-draft", json=body).status_code == 200
    assert client.post(
        "/actions/ics", json={"analysis": body["letter"]["analysis"]}
    ).status_code == (200)


@pytest.mark.parametrize(
    "change",
    [
        {"output_language": "de"},
        {"letter": {"redacted_text": VERO_REDACTED_TEXT, "analysis": None}},
        {"letter": {"redacted_text": "x" * 100_001, "analysis": analysis_json()}},
    ],
)
def test_invalid_draft_requests_are_rejected(client: TestClient, change: dict[str, Any]) -> None:
    response = client.post("/actions/reply-draft", json={**draft_body(), **change})

    assert response.status_code == 422


def test_an_llm_failure_is_a_502_with_a_readable_message(
    client: TestClient, fake_llm: FakeLlmProvider
) -> None:
    def fail() -> str:
        raise LlmUnavailableError("The AI service is not available right now. Try again later.")

    fake_llm.answers = [fail]

    response = client.post("/actions/reply-draft", json=draft_body())

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "The AI service is not available right now. Try again later."
    )


def test_a_draft_with_invented_numbers_twice_is_a_502(
    client: TestClient, fake_llm: FakeLlmProvider
) -> None:
    invented = json.loads(DRAFT_ANSWER)
    invented["finnish"]["body"] = "- Soita numeroon 029 497 000."
    fake_llm.answers = [json.dumps(invented)]

    response = client.post("/actions/reply-draft", json=draft_body())

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "The AI service wrote a draft with details that are not in your letter. Try again."
    )
    assert len(fake_llm.calls) == 2


def test_no_draft_text_or_personal_data_reaches_the_logs_or_the_llm(
    client: TestClient, fake_llm: FakeLlmProvider, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_llm.answers = [DRAFT_ANSWER]
    # The app fixture configured logging before capsys started capturing.
    configure_logging("DEBUG")
    # As if the browser had put original values back into the analysis.
    summary = f"A reminder for the holder of {FAKE_HETU}. Questions to {FAKE_EMAIL}."

    response = client.post("/actions/reply-draft", json=draft_body(summary=summary))

    assert response.status_code == 200
    log_output = capsys.readouterr().out
    messages = {json.loads(line)["message"] for line in log_output.splitlines() if line}
    assert {"Reply draft input redacted", "Reply draft written"} <= messages
    for content in (FAKE_HETU, FAKE_EMAIL, "A reminder for", "Seuraavat vaiheet", "Maksa 412"):
        assert content not in log_output
    sent = fake_llm.calls[0].all_text()
    assert FAKE_HETU not in sent and FAKE_EMAIL not in sent
    assert {r["original"] for r in response.json()["redactions"]} == {FAKE_HETU, FAKE_EMAIL}
