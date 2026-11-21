"""End-to-end tests for the structured analysis in POST /letters/analyze.

The real pipeline runs (intake, OCR, redaction, grounding) on the fictional fixture
letters; only the LLM is replaced by FakeLlmProvider, whose answers are written here.
"""

import io
import json
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.llm.errors import LlmUnavailableError
from app.logging_setup import configure_logging
from tests.constants import FIXTURE_LETTERS_DIR
from tests.llm_fakes import FakeLlmProvider, extraction_json
from tests.redaction_helpers import load_gold_letter

# What a correct model answer for the fictional Vero payment reminder looks like, plus
# one invented deadline that grounding must reject.
VERO_ANSWER = extraction_json(
    sender="Verohallinto",
    letter_type="payment reminder",
    summary="You have unpaid tax for 2025. Pay it by 15 March 2027.",
    deadlines=[
        {
            "date": "2027-03-15",
            "description": "Pay the unpaid tax",
            "source_quote": "Maksa summa viimeistään 15.3.2027.",
        },
        {
            "date": "2027-04-01",
            "description": "Send a payment plan",
            "source_quote": "Lähetä maksusuunnitelma viimeistään 1.4.2027.",
        },
    ],
    amounts=[
        {
            "value": 412.5,
            "currency": "EUR",
            "description": "Unpaid residual tax",
            "source_quote": "Maksamatta on 412,50 euroa.",
        }
    ],
    reference_numbers=["1234 5678 9012 3"],
    required_actions=[
        {
            "action": "Pay 412.50 euros using the reference number",
            "deadline_index": 0,
            "source_quote": "Käytä maksaessasi viitenumeroa 1234 5678 9012 3.",
        }
    ],
)


def _fixture(file_name: str) -> bytes:
    return (FIXTURE_LETTERS_DIR / file_name).read_bytes()


def _upload(client: TestClient, file_name: str, **form: str) -> httpx2.Response:
    return client.post(
        "/letters/analyze",
        files={"file": (file_name, _fixture(file_name), "application/octet-stream")},
        data=form,
    )


def _analysis(response: httpx2.Response) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]
    assert isinstance(analysis, dict)
    return analysis


@pytest.mark.parametrize(
    "file_name",
    [
        "vero_payment_reminder_text_layer.pdf",  # exact text
        "vero_payment_reminder.png",  # OCR of a clean scan
        "vero_payment_reminder_photo.jpg",  # OCR of a tilted phone photo
    ],
)
def test_verified_items_are_returned(
    client: TestClient, fake_llm: FakeLlmProvider, file_name: str
) -> None:
    fake_llm.answers = [VERO_ANSWER]

    analysis = _analysis(_upload(client, file_name))

    assert analysis["sender"] == "Verohallinto"
    [deadline] = analysis["deadlines"]
    assert deadline["date"] == "2027-03-15"
    assert deadline["source"] == {"text": "Maksa summa viimeistään 15.3.2027.", "verified": True}
    [amount] = analysis["amounts"]
    # Decimal is sent as a string, so no rounding can happen in the browser either.
    assert amount["value"] == "412.50"
    assert [quote["text"] for quote in analysis["reference_numbers"]] == ["1234 5678 9012 3"]
    [action] = analysis["required_actions"]
    assert action["deadline_ref"] == 0


def test_invented_items_are_listed_as_uncertainties(
    client: TestClient, fake_llm: FakeLlmProvider
) -> None:
    fake_llm.answers = [VERO_ANSWER]

    analysis = _analysis(_upload(client, "vero_payment_reminder_text_layer.pdf"))

    [uncertainty] = analysis["uncertainties"]
    assert "Send a payment plan" in uncertainty
    assert all(item["date"] != "2027-04-01" for item in analysis["deadlines"])


def test_english_is_the_default_output_language(
    client: TestClient, fake_llm: FakeLlmProvider
) -> None:
    _upload(client, "kela_information_request_text_layer.pdf")

    user_message = fake_llm.calls[0].conversation[0].text
    assert "<output_language>English</output_language>" in user_message


def test_output_language_is_passed_to_the_model(
    client: TestClient, fake_llm: FakeLlmProvider
) -> None:
    _upload(client, "kela_information_request_text_layer.pdf", output_language="uk")

    user_message = fake_llm.calls[0].conversation[0].text
    assert "<output_language>Ukrainian (українська)</output_language>" in user_message


def test_unsupported_output_language_is_422(client: TestClient, fake_llm: FakeLlmProvider) -> None:
    response = _upload(client, "kela_information_request_text_layer.pdf", output_language="xx")

    assert response.status_code == 422
    assert fake_llm.calls == []


def test_letter_without_text_is_not_sent_to_the_llm(
    client: TestClient, fake_llm: FakeLlmProvider
) -> None:
    buffer = io.BytesIO()
    Image.new("L", (1240, 1754), 255).save(buffer, format="PNG")

    response = client.post("/letters/analyze", files={"file": ("blank.png", buffer.getvalue())})

    assert response.status_code == 200
    assert response.json()["analysis"] is None
    assert fake_llm.calls == []


def test_llm_failure_is_502_with_a_readable_message(
    client: TestClient, fake_llm: FakeLlmProvider
) -> None:
    def fail() -> str:
        raise LlmUnavailableError("The AI service is busy. Wait a minute and try again.")

    fake_llm.answers = [fail]

    response = _upload(client, "kela_information_request_text_layer.pdf")

    assert response.status_code == 502
    assert response.json()["detail"] == "The AI service is busy. Wait a minute and try again."


def test_answer_invalid_twice_is_502(client: TestClient, fake_llm: FakeLlmProvider) -> None:
    fake_llm.answers = ["not json", "still not json"]

    response = _upload(client, "kela_information_request_text_layer.pdf")

    assert response.status_code == 502
    assert len(fake_llm.calls) == 2


# --- Privacy -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "file_name",
    ["migri_additional_information_text_layer.pdf", "migri_additional_information.png"],
)
def test_only_redacted_text_reaches_the_llm(
    client: TestClient, fake_llm: FakeLlmProvider, file_name: str
) -> None:
    # The Migri letter holds every kind of personal data: name, HETU, address, phone
    # and email.
    letter = load_gold_letter("migri_additional_information")

    _upload(client, file_name)

    [call] = fake_llm.calls
    sent = call.all_text()
    for value in letter.all_pii_values():
        assert value not in sent
    for street_or_town in ("Esimerkkitie", "00500"):
        assert street_or_town not in sent
    assert "[HETU_1]" in sent
    assert "Toimita kopio passistasi viimeistään 30.6.2027." in sent


def test_llm_answer_content_is_not_logged(
    client: TestClient, fake_llm: FakeLlmProvider, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_llm.answers = [VERO_ANSWER]
    # The app fixture configured logging before capsys started capturing.
    configure_logging("DEBUG")

    _upload(client, "vero_payment_reminder_text_layer.pdf")

    log_output = capsys.readouterr().out
    messages = {json.loads(line)["message"] for line in log_output.splitlines() if line}
    assert "Extraction grounded" in messages
    for content in (
        "You have unpaid tax",
        "Maksa summa",
        "1234 5678 9012 3",
        "Send a payment plan",
        "412,50",
    ):
        assert content not in log_output
