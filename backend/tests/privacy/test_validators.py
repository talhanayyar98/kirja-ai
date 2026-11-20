"""Tests for the HETU check character and the IBAN mod-97 check."""

import pytest

from app.privacy.validators import (
    CENTURY_BY_SIGN,
    hetu_check_character,
    is_valid_hetu,
    is_valid_iban,
)

# DVV's own worked example (https://dvv.fi/en/personal-identity-code).
DVV_EXAMPLE = "131052-308T"


def test_dvv_worked_example_is_valid() -> None:
    assert hetu_check_character("131052", "308") == "T"
    assert is_valid_hetu(DVV_EXAMPLE)


@pytest.mark.parametrize("sign", sorted(CENTURY_BY_SIGN))
def test_every_century_sign_is_accepted(sign: str) -> None:
    # The sign is not part of the checksum, so only it changes; 13.10.1852, 1952 and
    # 2052 are all real dates.
    assert is_valid_hetu(f"131052{sign}308T")


def test_the_century_sign_list_matches_dvv() -> None:
    assert {sign for sign, year in CENTURY_BY_SIGN.items() if year == 1800} == {"+"}
    assert {sign for sign, year in CENTURY_BY_SIGN.items() if year == 1900} == set("-YXWVU")
    assert {sign for sign, year in CENTURY_BY_SIGN.items() if year == 2000} == set("ABCDEF")


@pytest.mark.parametrize(
    "code",
    [
        "131052-308U",  # wrong check character
        "131052G308T",  # G is not a century sign
        "131052-308G",  # G is never a check character
        "131052-30T",  # individual number too short
        "131052 308T",  # space instead of a century sign
        "131052-308t",  # lower-case check character
    ],
)
def test_malformed_codes_are_rejected(code: str) -> None:
    assert not is_valid_hetu(code)


def test_impossible_date_is_rejected_even_with_a_correct_check_character() -> None:
    # 31 February does not exist; the check character is computed to be right anyway.
    check = hetu_check_character("310252", "308")

    assert not is_valid_hetu(f"310252-308{check}")


def test_leap_day_depends_on_the_century_sign() -> None:
    check = hetu_check_character("290200", "308")

    assert is_valid_hetu(f"290200A308{check}")  # 29.2.2000: a leap year
    assert not is_valid_hetu(f"290200-308{check}")  # 29.2.1900: not a leap year


@pytest.mark.parametrize("iban", ["FI21 1234 5600 0007 85", "FI2112345600000785"])
def test_valid_iban_passes_with_or_without_spaces(iban: str) -> None:
    assert is_valid_iban(iban)


@pytest.mark.parametrize(
    "iban",
    [
        "FI21 1234 5600 0007 86",  # one digit changed
        "FI21 1234",  # too short to be an IBAN
        "fi21 1234 5600 0007 85",  # IBANs are printed in capitals
    ],
)
def test_invalid_iban_fails(iban: str) -> None:
    assert not is_valid_iban(iban)
