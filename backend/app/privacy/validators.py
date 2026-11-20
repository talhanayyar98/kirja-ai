"""Checksum validators: the HETU check character and the IBAN mod-97 check.

Why checksums: a pattern alone matches many harmless numbers (case numbers, invoice
numbers). A valid checksum makes it very likely the string really is an identity code or
an account number: a random 11-character string has a 1 in 31 chance of passing the HETU
check, and a random IBAN-shaped string a 1 in 97 chance of passing mod-97.

Sources for the Finnish personal identity code (henkilötunnus, HETU):
- Structure and check character, with the worked example 131052-308T:
  https://dvv.fi/en/personal-identity-code
- Century signs, including those added on 1 January 2023:
  https://dvv.fi/en/reform-of-personal-identity-code
"""

import re
from datetime import date

# Remainders 0-30 map to these characters. G, I, O, Q and Z are left out (DVV).
HETU_CHECK_CHARACTERS = "0123456789ABCDEFHJKLMNPRSTUVWXY"

# The century sign sits between the date and the individual number (DVV, 2023 reform).
CENTURY_BY_SIGN = {
    "+": 1800,
    "-": 1900,
    "Y": 1900,
    "X": 1900,
    "W": 1900,
    "V": 1900,
    "U": 1900,
    "A": 2000,
    "B": 2000,
    "C": 2000,
    "D": 2000,
    "E": 2000,
    "F": 2000,
}

_HETU_SHAPE = re.compile(
    r"(?P<day>\d{2})(?P<month>\d{2})(?P<year>\d{2})"
    r"(?P<sign>[+\-YXWVUABCDEF])"
    r"(?P<individual>\d{3})"
    r"(?P<check>[0-9A-Y])",
    re.ASCII,
)

# Two letters (country), two check digits, then 11-30 letters or digits: 15-34 in total.
_IBAN_SHAPE = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", re.ASCII)


def hetu_check_character(date_digits: str, individual_number: str) -> str:
    """The check character for a HETU: the 9-digit number DDMMYYNNN modulo 31.

    The century sign is not part of the calculation (DVV, 2023 reform).
    """
    return HETU_CHECK_CHARACTERS[int(date_digits + individual_number) % 31]


def is_valid_hetu(code: str) -> bool:
    """True if `code` has the HETU structure, a real date and a correct check character.

    The individual number is not range-checked: DVV says issued numbers in practice fall
    between 002 and 899, but for redaction a structurally valid code outside that range
    must still be hidden.
    """
    match = _HETU_SHAPE.fullmatch(code)
    if match is None:
        return False
    century = CENTURY_BY_SIGN[match["sign"]]
    if not _is_real_date(century + int(match["year"]), int(match["month"]), int(match["day"])):
        return False
    date_digits = match["day"] + match["month"] + match["year"]
    return hetu_check_character(date_digits, match["individual"]) == match["check"]


def _is_real_date(year: int, month: int, day: int) -> bool:
    """True if the date exists in the calendar (so 30.2. and 31.4. are rejected)."""
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def is_valid_iban(iban: str) -> bool:
    """True if `iban` (spaces allowed) passes the ISO 13616 mod-97 check.

    Moving the first four characters to the end and reading every letter as a number
    (A=10 ... Z=35) gives an integer whose remainder modulo 97 is 1 for a valid IBAN.
    """
    compact = iban.replace(" ", "")
    if _IBAN_SHAPE.fullmatch(compact) is None:
        return False
    rearranged = compact[4:] + compact[:4]
    # int(character, 36) maps "0"-"9" to 0-9 and "A"-"Z" to 10-35, as IBAN requires.
    as_digits = "".join(str(int(character, 36)) for character in rearranged)
    return int(as_digits) % 97 == 1
