"""A verified analysis of the fictional Vero payment reminder, for the action tests.

It is what POST /letters/analyze returns for that letter (with a fake LLM answer), so the
tests of the calendar file and the reply draft start from a realistic analysis. All
people and numbers are invented.
"""

import datetime
from decimal import Decimal
from typing import Any

from app.schemas.letter import Amount, Deadline, LetterAnalysis, RequiredAction, SourceQuote

# The fictional letter after redaction, as POST /letters/analyze returns it.
VERO_REDACTED_TEXT = (
    "KUVITTEELLINEN TESTIKIRJE - FICTIONAL TEST LETTER\n"
    "Verohallinto\n"
    "MAKSUMUISTUTUS\n"
    "[NAME_1]\n"
    "[ADDRESS_1]\n"
    "Maksamatta on 412,50 euroa.\n"
    "Maksa summa viimeistään 15.3.2027.\n"
    "Lähetä maksusuunnitelma viimeistään 1.4.2027.\n"
    "Käytä maksaessasi viitenumeroa 1234 5678 9012 3.\n"
    "Maksa tilille [IBAN_1]."
)


def verified(text: str) -> SourceQuote:
    return SourceQuote(text=text, verified=True)


def vero_analysis(**fields: object) -> LetterAnalysis:
    """The analysis, with `fields` replaced."""
    values: dict[str, Any] = {
        "sender": "Verohallinto",
        "letter_type": "payment reminder",
        "summary": "You have unpaid tax. Pay 412.50 euros by 15 March 2027.",
        "deadlines": [
            Deadline(
                date=datetime.date(2027, 3, 15),
                description="Pay the unpaid tax",
                source=verified("Maksa summa viimeistään 15.3.2027."),
            ),
            Deadline(
                date=datetime.date(2027, 4, 1),
                description="Send a payment plan",
                source=verified("Lähetä maksusuunnitelma viimeistään 1.4.2027."),
            ),
        ],
        "amounts": [
            Amount(
                value=Decimal("412.50"),
                currency="EUR",
                description="Unpaid tax",
                source=verified("Maksamatta on 412,50 euroa."),
            )
        ],
        "reference_numbers": [verified("1234 5678 9012 3")],
        "required_actions": [
            RequiredAction(
                action="Pay 412.50 euros to [IBAN_1] with reference 1234 5678 9012 3",
                deadline_ref=0,
                source=verified("Käytä maksaessasi viitenumeroa 1234 5678 9012 3."),
            ),
            RequiredAction(
                action="Check the account number",
                deadline_ref=0,
                source=verified("Maksa tilille [IBAN_1]."),
            ),
        ],
        "uncertainties": [],
    }
    return LetterAnalysis(**{**values, **fields})
