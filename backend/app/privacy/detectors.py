"""Detectors for personal data in letter text: HETU, IBAN, email, phone, address, names.

Each detector returns the spans it found; redactor.py decides what to replace. The
pattern detectors are deterministic and unit-tested, including the look-alikes they
must leave alone. Person names come from spaCy's Finnish named-entity model, which is
statistical: its measured quality is reported in docs/PRIVACY.md.

Deliberately NOT detected: payment reference numbers (viitenumero, RF references) and
amounts. They identify a payment, not a person, and the user needs them to pay.
"""

import itertools
import re
import threading
from dataclasses import dataclass

import spacy
from spacy.language import Language

from app.privacy.validators import is_valid_hetu, is_valid_iban
from app.schemas.letter import PiiType

# The spaCy Finnish pipeline used for names (licence CC BY-SA 4.0, credited in README).
# The large model was chosen over sm/md after measuring all three: it missed fewer
# non-Finnish names, which matters for an app aimed at international residents.
# Results are in docs/PRIVACY.md.
SPACY_MODEL = "fi_core_news_lg"


@dataclass(frozen=True)
class Detection:
    """A span of `text` that holds personal data of type `pii_type`."""

    start: int
    end: int
    pii_type: PiiType
    text: str


# --- Personal identity code (HETU) ------------------------------------------------

# DDMMYY + century sign + three digits + check character, not inside a longer token.
# Every candidate is confirmed with the checksum in validators.py.
_HETU_CANDIDATE = re.compile(
    r"(?<![0-9A-Za-z])\d{6}[+\-YXWVUABCDEF]\d{3}[0-9A-Y](?![0-9A-Za-z])", re.ASCII
)


def detect_hetus(text: str) -> list[Detection]:
    """Finnish personal identity codes with a valid date and check character."""
    return [
        Detection(match.start(), match.end(), "HETU", match.group())
        for match in _HETU_CANDIDATE.finditer(text)
        if is_valid_hetu(match.group())
    ]


# --- IBAN --------------------------------------------------------------------------

# IBANs are usually printed in groups of four ("FI21 1234 5600 0007 85"). The pattern
# allows that, so it can also swallow a following capitalised word such as "EUR";
# detect_ibans() trims trailing groups until the checksum passes. "Fl" is a common OCR
# misreading of "FI" (found on a clean scan, Phase 8).
_IBAN_CANDIDATE = re.compile(
    r"(?<![0-9A-Za-z])(?:[A-Z]{2}|Fl)\d{2}(?:[ ]?[0-9A-Z]{1,4}){3,8}(?![0-9A-Za-z])", re.ASCII
)

# RF creditor references (ISO 11649) look like IBANs and use the same mod-97 check, but
# they are payment references the user needs, so they are never redacted.
_CREDITOR_REFERENCE_PREFIX = "RF"


def detect_ibans(text: str) -> list[Detection]:
    """IBANs (any country) that pass the mod-97 check; RF payment references excluded."""
    detections: list[Detection] = []
    for match in _IBAN_CANDIDATE.finditer(text):
        if match.group().startswith(_CREDITOR_REFERENCE_PREFIX):
            continue
        valid_part = _longest_valid_iban_prefix(match.group())
        if valid_part is not None:
            detections.append(
                Detection(match.start(), match.start() + len(valid_part), "IBAN", valid_part)
            )
    return detections


def _longest_valid_iban_prefix(candidate: str) -> str | None:
    """Drop trailing space-separated groups until what remains is a valid IBAN."""
    groups = candidate.split(" ")
    for group_count in range(len(groups), 0, -1):
        prefix = " ".join(groups[:group_count])
        if is_valid_iban(re.sub("^Fl", "FI", prefix)):
            return prefix
    return None


# --- Email -------------------------------------------------------------------------

_EMAIL = re.compile(
    r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])"
)


def detect_emails(text: str) -> list[Detection]:
    """Email addresses, including an agency's own (we cannot tell whose an address is)."""
    return [Detection(m.start(), m.end(), "EMAIL", m.group()) for m in _EMAIL.finditer(text)]


# --- Phone numbers ---------------------------------------------------------------------

_PHONE_CANDIDATE = re.compile(
    r"""
    (?<![\d+])          # not the middle of a longer number
    (?<!\d[ ])          # not the continuation of a digit-group sequence,
    (?<!\d-)            #   e.g. the "0567 8901" in a reference number "1234 0567 8901"
    (?:
        (?:\+|00)358[ -]?(?:\(0\)[ -]?)?[1-9]\d{0,2}   # +358 40 / 00358 9 / +358 (0)9
      |
        0\d{1,3}                                     # domestic: 040, 050, 09, 029
    )
    (?:[ -]?\d{2,4}){1,4}   # subscriber number, in groups
    (?![ -]?\d)             # the whole digit sequence was consumed
    """,
    re.VERBOSE | re.ASCII,
)

# A Finnish number written nationally (leading 0) has 7-12 digits. Postal codes have 5.
_PHONE_MIN_DIGITS = 7
_PHONE_MAX_DIGITS = 12

# A date written with dashes (01-02-2027) has the shape of a phone number; deadlines
# must never be hidden from the analysis.
_DASHED_DATE = re.compile(r"\d{1,2}-\d{1,2}-\d{4}", re.ASCII)


def detect_phone_numbers(text: str) -> list[Detection]:
    """Finnish phone numbers: +358 / 00358 international, or 0-prefixed national."""
    return [
        Detection(m.start(), m.end(), "PHONE", m.group())
        for m in _PHONE_CANDIDATE.finditer(text)
        if _looks_like_finnish_phone_number(m.group())
    ]


def _looks_like_finnish_phone_number(candidate: str) -> bool:
    """Check the digit count in national form, and rule out dashed dates."""
    if _DASHED_DATE.fullmatch(candidate):
        return False
    digits = re.sub(r"\D", "", candidate)
    if candidate.startswith(("+358", "00358")):
        national_digits = "0" + digits.removeprefix("00").removeprefix("358").removeprefix("0")
    else:
        national_digits = digits
    return _PHONE_MIN_DIGITS <= len(national_digits) <= _PHONE_MAX_DIGITS


# --- Postal addresses ------------------------------------------------------------------

# A full address is two lines: a street line ending in a house number (optionally a
# staircase letter and apartment number), then a line with a 5-digit postal code and a
# town. Requiring both lines keeps false positives rare; a town or postal code on its
# own identifies no one. Blank lines between the two are allowed: Tesseract sometimes
# puts the postal line in a new paragraph (seen on the Migri fixture scan).
_STREET_LINE = re.compile(
    r"""
    [A-ZÅÄÖ][^\d\n]*?              # street name (or "PL" for a PO box)
    [ \t]\d+[a-zA-Z]?              # house number: 5, 12b
    (?:[ \t]*[-\u2013][ \t]*\d+)?  # number range: 3-5 (hyphen or en dash)
    (?:[ \t]+[A-ZÅÄÖ](?![^\s\d]))?   # staircase letter: A
    (?:[ \t]*(?:as\.?[ \t]*)?\d+[a-zA-Z]?)?   # apartment: 12, as. 3; OCR can join "A 1" to "A1"
    """,
    re.VERBOSE,
)
_POSTAL_LINE = re.compile(
    r"(?:FI-)?\d{5}[ \t]+[A-ZÅÄÖ][A-Za-zÅÄÖåäö-]*(?:[ \t]+[A-ZÅÄÖ][A-Za-zÅÄÖåäö-]*)?"
)


def detect_postal_addresses(text: str) -> list[Detection]:
    """Street line + postal code line pairs, as one detection spanning both lines."""
    lines = [(offset, line) for offset, line in _lines_with_offsets(text) if line.strip()]
    detections: list[Detection] = []
    # Pairs of consecutive non-blank lines, so blank lines in between are skipped.
    for (street_start, street_line), (postal_start, postal_line) in itertools.pairwise(lines):
        street = _STREET_LINE.fullmatch(street_line.strip())
        postal = _POSTAL_LINE.fullmatch(postal_line.strip())
        if street is None or postal is None:
            continue
        start = street_start + _leading_space(street_line)
        end = postal_start + _leading_space(postal_line) + len(postal_line.strip())
        detections.append(Detection(start, end, "ADDRESS", text[start:end]))
    return detections


def _lines_with_offsets(text: str) -> list[tuple[int, str]]:
    """Each line of `text` with the offset where it starts."""
    lines: list[tuple[int, str]] = []
    offset = 0
    for line in text.split("\n"):
        lines.append((offset, line))
        offset += len(line) + 1
    return lines


def _leading_space(line: str) -> int:
    """Number of whitespace characters before the line's content."""
    return len(line) - len(line.lstrip())


# --- Person names (spaCy) ----------------------------------------------------------------


class SpacyNameDetector:
    """Person names found by spaCy's Finnish named-entity recogniser (label PERSON)."""

    def __init__(self, nlp: Language) -> None:
        """Wrap an already loaded spaCy pipeline."""
        self._nlp = nlp
        # Requests are served from several worker threads, and spaCy does not promise
        # that one pipeline is safe to call from many threads at once.
        self._lock = threading.Lock()

    @classmethod
    def load(cls, model_name: str = SPACY_MODEL) -> "SpacyNameDetector":
        """Load the model with only the components named-entity recognition needs."""
        # The tagger, parser and lemmatizer are not used for names; leaving them out
        # makes loading and every call faster. NER only depends on tok2vec.
        nlp = spacy.load(model_name, enable=["tok2vec", "ner"])
        return cls(nlp)

    def __call__(self, text: str) -> list[Detection]:
        """Return a detection for every PERSON entity in `text`."""
        with self._lock:
            document = self._nlp(text)
        return [
            Detection(entity.start_char, entity.end_char, "NAME", entity.text)
            for entity in document.ents
            if entity.label_ == "PERSON"
        ]
