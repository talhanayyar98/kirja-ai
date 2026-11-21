"""Tests for turning verified deadlines into a .ics file.

The file is read back with icalendar's parser, so the tests check what a calendar app
will see (dates, reminder, text), not the exact bytes.
"""

import datetime

import pytest
from icalendar import Calendar, Event

from app.actions.ics import (
    NoDeadlinesError,
    build_calendar,
    event_uid,
    reminder_trigger,
)
from app.schemas.letter import Deadline, LetterAnalysis, SourceQuote
from tests.analysis_builders import vero_analysis

CREATED_AT = datetime.datetime(2026, 11, 21, 12, 0, tzinfo=datetime.UTC)


def events_of(analysis: LetterAnalysis, reminder_days_before: int = 3) -> list[Event]:
    ical = build_calendar(
        analysis, reminder_days_before=reminder_days_before, created_at=CREATED_AT
    )
    calendar = Calendar.from_ical(ical)
    events: list[Event] = calendar.events
    return events


def test_each_deadline_becomes_an_all_day_event_on_its_date() -> None:
    first, second = events_of(vero_analysis())

    assert first.start == datetime.date(2027, 3, 15)
    # DTEND is exclusive, so the event covers 15 March only.
    assert first.end == datetime.date(2027, 3, 16)
    assert second.start == datetime.date(2027, 4, 1)


def test_the_summary_names_the_sender_and_the_deadline() -> None:
    first, _ = events_of(vero_analysis())

    assert first["SUMMARY"] == "Verohallinto: Pay the unpaid tax"


def test_without_a_sender_the_summary_is_the_description() -> None:
    first, _ = events_of(vero_analysis(sender=None))

    assert first["SUMMARY"] == "Pay the unpaid tax"


def test_the_notes_list_the_linked_actions_then_the_letters_sentence() -> None:
    first, second = events_of(vero_analysis())

    assert first["DESCRIPTION"] == (
        "- Pay 412.50 euros to [IBAN_1] with reference 1234 5678 9012 3\n"
        "- Check the account number\n"
        "\n"
        '"Maksa summa viimeistään 15.3.2027."'
    )
    # No action points at the second deadline.
    assert second["DESCRIPTION"] == '"Lähetä maksusuunnitelma viimeistään 1.4.2027."'


@pytest.mark.parametrize(
    ("days_before", "expected"),
    [
        # 09:00 three days before: midnight of the deadline day minus 2 days and 15 hours.
        (3, datetime.timedelta(days=-3, hours=9)),
        (1, datetime.timedelta(hours=-15)),
        (0, datetime.timedelta(hours=9)),
    ],
)
def test_the_reminder_fires_at_nine_the_configured_number_of_days_before(
    days_before: int, expected: datetime.timedelta
) -> None:
    first, _ = events_of(vero_analysis(), reminder_days_before=days_before)

    (alarm,) = first.subcomponents
    assert alarm["ACTION"] == "DISPLAY"
    assert alarm["DESCRIPTION"] == "Verohallinto: Pay the unpaid tax"
    assert alarm.decoded("TRIGGER") == expected
    assert reminder_trigger(days_before) == expected


def test_three_days_is_written_as_the_standard_duration() -> None:
    ical = build_calendar(vero_analysis(), reminder_days_before=3, created_at=CREATED_AT)

    assert b"TRIGGER:-P2DT15H" in ical


def test_the_reminder_fires_on_the_right_day_in_a_calendar() -> None:
    first, _ = events_of(vero_analysis())

    (alarm_time,) = first.alarms.times
    # A floating time: 09:00 local time, wherever the user's calendar is.
    assert alarm_time.trigger == datetime.datetime(2027, 3, 12, 9, 0)


def test_the_file_is_a_publishable_icalendar_file() -> None:
    ical = build_calendar(vero_analysis(), reminder_days_before=3, created_at=CREATED_AT)
    calendar = Calendar.from_ical(ical)

    assert ical.startswith(b"BEGIN:VCALENDAR\r\n")
    assert calendar["VERSION"] == "2.0"
    assert calendar["PRODID"] == "-//Kirje//Letter deadlines//EN"
    assert calendar["METHOD"] == "PUBLISH"
    first = calendar.events[0]
    assert first.decoded("DTSTAMP") == CREATED_AT
    assert first["TRANSP"] == "TRANSPARENT"


def test_unverified_deadlines_are_left_out() -> None:
    analysis = vero_analysis()
    unverified = analysis.deadlines[1].model_copy(
        update={"source": SourceQuote(text=analysis.deadlines[1].source.text, verified=False)}
    )
    analysis = vero_analysis(deadlines=[analysis.deadlines[0], unverified])

    (event,) = events_of(analysis)

    assert event.start == datetime.date(2027, 3, 15)


@pytest.mark.parametrize("make_unverified", [False, True])
def test_no_verified_deadline_is_an_error(make_unverified: bool) -> None:
    deadlines = (
        [
            Deadline(
                date=datetime.date(2027, 3, 15),
                description="Pay",
                source=SourceQuote(text="Maksa 15.3.2027.", verified=False),
            )
        ]
        if make_unverified
        else []
    )

    with pytest.raises(NoDeadlinesError):
        build_calendar(
            vero_analysis(deadlines=deadlines, required_actions=[]),
            reminder_days_before=3,
            created_at=CREATED_AT,
        )


def test_the_uid_is_the_same_every_time_the_deadline_is_exported() -> None:
    first_export = events_of(vero_analysis())
    second_export = events_of(vero_analysis(summary="Another wording of the summary."))

    assert [event["UID"] for event in first_export] == [event["UID"] for event in second_export]
    assert first_export[0]["UID"] != first_export[1]["UID"]
    assert str(first_export[0]["UID"]).endswith("@kirje.invalid")


def test_two_deadlines_from_one_sentence_get_different_uids() -> None:
    quote = SourceQuote(text="Maksa ja lähetä selvitys viimeistään 15.3.2027.", verified=True)
    pay = Deadline(date=datetime.date(2027, 3, 15), description="Pay", source=quote)
    send = Deadline(date=datetime.date(2027, 3, 15), description="Send", source=quote)

    assert event_uid(pay) != event_uid(send)


def test_a_deadline_listed_twice_becomes_one_event() -> None:
    analysis = vero_analysis()
    twice = vero_analysis(deadlines=[analysis.deadlines[0], analysis.deadlines[0]])

    assert len(events_of(twice)) == 1


def test_special_characters_survive_the_round_trip() -> None:
    deadline = Deadline(
        date=datetime.date(2027, 3, 15),
        description="Pay; then, send the form",
        source=SourceQuote(text="Maksa; sitten, lähetä lomake 15.3.2027.", verified=True),
    )

    (event,) = events_of(vero_analysis(deadlines=[deadline], required_actions=[]))

    assert event["SUMMARY"] == "Verohallinto: Pay; then, send the form"
    assert event["DESCRIPTION"] == '"Maksa; sitten, lähetä lomake 15.3.2027."'
