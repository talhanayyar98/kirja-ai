"""Tests for each detector, including the look-alikes it must leave alone."""

from collections.abc import Iterator

import pytest

from app.privacy.detectors import (
    Detection,
    SpacyNameDetector,
    detect_emails,
    detect_hetus,
    detect_ibans,
    detect_phone_numbers,
    detect_postal_addresses,
)

# A fictional code: individual number 925 is outside the 002-899 range DVV says is used.
FAKE_HETU = "150385-925V"
FAKE_IBAN = "FI21 1234 5600 0007 85"


def _found(detections: list[Detection]) -> list[str]:
    return [detection.text for detection in detections]


# --- HETU -----------------------------------------------------------------------------


def test_hetu_is_found_in_a_sentence() -> None:
    assert _found(detect_hetus(f"Henkilötunnus {FAKE_HETU}, hakija")) == [FAKE_HETU]


@pytest.mark.parametrize(
    "text",
    [
        "Asianumero 150385-925X",  # right shape, wrong check character
        "Tunnus X150385-925V",  # part of a longer token
        "Laskun numero 150385-925V7",  # continues into a longer token
        "310285-925K",  # 31 February
    ],
)
def test_hetu_look_alikes_are_ignored(text: str) -> None:
    assert detect_hetus(text) == []


# --- IBAN -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"Maksa tilille {FAKE_IBAN}.", FAKE_IBAN),
        ("Tili FI2112345600000785", "FI2112345600000785"),
        (f"Tilille {FAKE_IBAN} EUR 250,00", FAKE_IBAN),  # trailing capitalised word
    ],
)
def test_iban_is_found(text: str, expected: str) -> None:
    assert _found(detect_ibans(text)) == [expected]


@pytest.mark.parametrize(
    "text",
    [
        # A valid RF creditor reference: same mod-97 check, but a payment reference.
        "Viite RF18 1234 5678 9",
        "Tili FI21 1234 5600 0007 86",  # checksum fails
        "Viitenumero 1234 5678 9012 3",  # Finnish reference number
    ],
)
def test_iban_look_alikes_are_ignored(text: str) -> None:
    assert detect_ibans(text) == []


def test_iban_is_found_when_ocr_reads_fi_as_fl() -> None:
    assert _found(detect_ibans("Tilinumero Fl49 5000 9420 0287 30")) == ["Fl49 5000 9420 0287 30"]


def test_the_fl_misreading_still_needs_a_valid_checksum() -> None:
    assert detect_ibans("Tilinumero Fl49 5000 9420 0287 31") == []


# --- Email ----------------------------------------------------------------------------


def test_email_is_found_without_trailing_punctuation() -> None:
    text = "Kysy: riikka.laaksonen@example.com."

    assert _found(detect_emails(text)) == ["riikka.laaksonen@example.com"]


def test_text_without_an_email_has_none() -> None:
    assert detect_emails("Sähköposti @ toimisto tai www.example.com") == []


# --- Phone ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "number",
    [
        "+358 40 123 4567",
        "+358401234567",
        "00358 50 765 4321",
        "+358 (0)9 1234 5678",
        "040 123 4567",
        "040-1234567",
        "09 1234 5678",
        "029 000 1234",
    ],
)
def test_finnish_phone_numbers_are_found(number: str) -> None:
    assert _found(detect_phone_numbers(f"Puhelin {number}, arkisin")) == [number]


@pytest.mark.parametrize(
    "text",
    [
        "00100 Helsinki",  # postal code
        "viimeistään 15.3.2027",  # date with dots
        "eräpäivä 01-02-2027",  # date with dashes
        "412,50 euroa",  # amount
        "viitenumero 1234 0567 8901 2",  # reference number with a 0-group inside
        "Y-tunnus 0245458-3",  # business ID
        "avoinna klo 08-16",  # opening hours
        "040 123",  # too short to be a number
    ],
)
def test_phone_look_alikes_are_ignored(text: str) -> None:
    assert detect_phone_numbers(text) == []


# --- Postal address -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "address",
    [
        "Esimerkkikatu 1 A 1\n00100 Helsinki",
        "Testitie 5 B 12\n33100 TAMPERE",
        "Esimerkkitie 10 as. 4\n00500 Helsinki",
        "Kuja 3-5\nFI-02100 Espoo",
    ],
)
def test_two_line_address_is_found(address: str) -> None:
    text = f"Matti Meikäläinen\n{address}\n\nHyvä vastaanottaja,"

    assert _found(detect_postal_addresses(text)) == [address]


def test_address_is_found_when_ocr_joins_staircase_and_apartment() -> None:
    text = "Mallikatu 2 A1\n00100 Helsinki"

    assert _found(detect_postal_addresses(text)) == [text]


def test_address_split_by_a_blank_line_is_found() -> None:
    # Tesseract sometimes starts a new paragraph between the two lines.
    text = "Esimerkkitie 10 as. 4\n\n00500 Helsinki"

    assert _found(detect_postal_addresses(text)) == [text]


@pytest.mark.parametrize(
    "text",
    [
        "Toimipiste: 00100 Helsinki",  # postal code and town only
        "Esimerkkikatu 1 A 1\nHyvä vastaanottaja,",  # street line without a postal line
        "Lisätietoja saat osoitteesta Mannerheimintie 12.",  # inline street name
        "Maksa 412,50 euroa\n00100 Helsinki",  # amount line is not a street line
    ],
)
def test_partial_addresses_are_ignored(text: str) -> None:
    assert detect_postal_addresses(text) == []


# --- Names (real spaCy model) -------------------------------------------------------------


@pytest.fixture(scope="module")
def name_detector() -> Iterator[SpacyNameDetector]:
    yield SpacyNameDetector.load()


def test_spacy_finds_a_name_in_a_salutation(name_detector: SpacyNameDetector) -> None:
    assert _found(name_detector("Hyvä Matti Meikäläinen,")) == ["Matti Meikäläinen"]


def test_spacy_leaves_an_agency_name_alone(name_detector: SpacyNameDetector) -> None:
    assert name_detector("Verohallinto lähettää päätöksen postitse.") == []
