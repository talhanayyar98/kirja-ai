"""Tests for the redactor: placeholders, overlaps, consistency and the mapping.

Names come from a fake detector here, so these tests check the redactor's own logic
deterministically; the real spaCy model is tested in test_detectors.py and measured in
eval/measure_name_detection.py.
"""

import pytest
from pydantic import ValidationError

from app.privacy.detectors import Detection
from app.privacy.redactor import Redactor, resolve_overlaps
from app.schemas.letter import Redaction
from tests.redaction_helpers import load_gold_letter, restore

LETTERS_WITH_GOLD = [
    "vero_payment_reminder",
    "kela_information_request",
    "housing_company_notice",
    "migri_additional_information",
]


def _detector_for(names: list[str]) -> Redactor:
    """A redactor whose name detector finds exactly `names` wherever they occur."""

    def find_names(text: str) -> list[Detection]:
        detections: list[Detection] = []
        for name in names:
            start = text.find(name)
            while start != -1:
                detections.append(Detection(start, start + len(name), "NAME", name))
                start = text.find(name, start + 1)
        return detections

    return Redactor(name_detector=find_names)


def _no_names() -> Redactor:
    return _detector_for([])


# --- On the fixture letters ----------------------------------------------------------------


@pytest.mark.parametrize("letter_name", LETTERS_WITH_GOLD)
def test_every_gold_value_is_removed(letter_name: str) -> None:
    letter = load_gold_letter(letter_name)
    redactor = _detector_for(letter.pii.get("NAME", []))

    [redacted] = redactor.redact_pages([letter.text]).pages

    for value in letter.all_pii_values():
        assert value not in redacted


@pytest.mark.parametrize("letter_name", LETTERS_WITH_GOLD)
def test_references_amounts_dates_and_senders_are_kept(letter_name: str) -> None:
    letter = load_gold_letter(letter_name)
    redactor = _detector_for(letter.pii.get("NAME", []))

    [redacted] = redactor.redact_pages([letter.text]).pages

    for value in letter.must_keep:
        assert value in redacted


@pytest.mark.parametrize("letter_name", LETTERS_WITH_GOLD)
def test_mapping_restores_the_original_text_exactly(letter_name: str) -> None:
    letter = load_gold_letter(letter_name)
    redactor = _detector_for(letter.pii.get("NAME", []))

    document = redactor.redact_pages([letter.text])

    assert restore(document.pages[0], document.redactions) == letter.text


@pytest.mark.parametrize("letter_name", LETTERS_WITH_GOLD)
def test_detected_types_match_the_gold_file(letter_name: str) -> None:
    letter = load_gold_letter(letter_name)
    redactor = _detector_for(letter.pii.get("NAME", []))

    document = redactor.redact_pages([letter.text])

    expected = {pii_type: len(values) for pii_type, values in letter.pii.items()}
    assert document.counts() == expected


# --- Placeholders ------------------------------------------------------------------------------


def test_placeholders_are_typed_and_numbered_per_type() -> None:
    text = "Soita 040 123 4567 tai 050 765 4321, tai kirjoita info@example.com."

    [redacted] = _no_names().redact_pages([text]).pages

    assert redacted == "Soita [PHONE_1] tai [PHONE_2], tai kirjoita [EMAIL_1]."


def test_the_same_value_gets_the_same_placeholder_across_pages() -> None:
    pages = ["Puhelin 040 123 4567.", "Soita numeroon 040-1234567 arkisin."]

    document = _no_names().redact_pages(pages)

    assert document.pages == ["Puhelin [PHONE_1].", "Soita numeroon [PHONE_1] arkisin."]
    assert len(document.redactions) == 1
    assert document.redactions[0].original == "040 123 4567"


def test_new_placeholders_are_numbered_after_those_already_in_the_text() -> None:
    # The chat redacts the redacted letter again together with the question: the
    # question's name must not become a second, different [NAME_1].
    letter = "Hyvä [NAME_1], soita [PHONE_2]."
    question = "Is Liisa Testinen allowed to call 040 123 4567?"

    document = _detector_for(["Liisa Testinen"]).redact_pages([letter, question])

    assert document.pages == [letter, "Is [NAME_2] allowed to call [PHONE_3]?"]
    assert [redaction.placeholder for redaction in document.redactions] == ["[NAME_2]", "[PHONE_3]"]


def test_existing_placeholders_are_never_redacted_again() -> None:
    # A name detector that would tag the placeholder's text as a name.
    document = _detector_for(["NAME_1"]).redact_pages(["Hyvä [NAME_1], tervetuloa."])

    assert document.pages == ["Hyvä [NAME_1], tervetuloa."]
    assert document.redactions == []


def test_redacting_redacted_text_again_changes_nothing() -> None:
    letter = load_gold_letter("migri_additional_information")
    redactor = _detector_for(letter.pii.get("NAME", []))
    [redacted] = redactor.redact_pages([letter.text]).pages

    again = redactor.redact_pages([redacted])

    assert again.pages == [redacted]
    assert again.redactions == []


def test_text_without_personal_data_is_unchanged() -> None:
    text = "Maksa 412,50 euroa viimeistään 15.3.2027 viitenumerolla 1234 5678 9012 3."

    document = _no_names().redact_pages([text])

    assert document.pages == [text]
    assert document.redactions == []
    assert document.counts() == {}


# --- Overlaps -------------------------------------------------------------------------------------


def test_hetu_wins_over_the_phone_number_inside_it() -> None:
    # "010170-988" alone has the shape of a phone number; the full code is a HETU.
    [redacted] = _no_names().redact_pages(["Henkilötunnus 010170-988C"]).pages

    assert redacted == "Henkilötunnus [HETU_1]"


def test_email_wins_over_a_name_found_inside_it() -> None:
    redactor = _detector_for(["riikka.laaksonen"])

    [redacted] = redactor.redact_pages(["Kysy: riikka.laaksonen@example.com"]).pages

    assert redacted == "Kysy: [EMAIL_1]"


def test_overlap_resolution_prefers_priority_then_length() -> None:
    name = Detection(0, 17, "NAME", "Matti Meikäläinen")
    shorter_name = Detection(0, 5, "NAME", "Matti")
    address = Detection(10, 30, "ADDRESS", "x" * 20)

    kept = resolve_overlaps([shorter_name, name, address])

    # ADDRESS outranks NAME, so the overlapping long name is dropped; "Matti" survives.
    assert kept == [shorter_name, address]


# --- The mapping never leaks through errors -----------------------------------------------------


def test_validation_errors_do_not_echo_the_original_value() -> None:
    with pytest.raises(ValidationError) as error:
        Redaction(placeholder="[HETU_1]", type="PASSPORT", original="150385-925V")

    assert "150385-925V" not in str(error.value)
