"""Turns a letter's verified deadlines into a .ics calendar file (icalendar library).

Each deadline becomes one all-day event on its date, with a reminder a configurable
number of days before (ICS_REMINDER_DAYS_BEFORE, 3 by default). The design choices
(ADR-033):

- All-day, without a time zone. A letter's "viimeistään 15.3.2027" names a calendar day,
  not a moment; a floating all-day date shows on 15 March wherever the user's calendar is.
- The reminder fires at 09:00 on its day. A relative trigger on an all-day event counts
  from the start of the day, so a plain "3 days before" would fire at midnight.
- Every word in the file comes from the analysis: the summary is the sender and the
  deadline's description, the notes are the actions linked to the deadline and the
  letter's own sentence. There is no fixed text to translate.
- Each event's UID is derived from the deadline, so importing the file a second time
  updates the events instead of adding copies.
- Events are transparent: a deadline does not block the user's day as busy.

Nothing is sent anywhere and nothing is stored; the file is built in memory for one
response. Placeholders such as [IBAN_1] stay as they are sent (see CalendarRequest).
"""

import datetime
import hashlib
import logging

from icalendar import Alarm, Calendar, Event
from icalendar.enums import TRANSP

from app.errors import UserFacingError
from app.schemas.letter import Deadline, LetterAnalysis

logger = logging.getLogger(__name__)

PRODUCT_ID = "-//Kirje//Letter deadlines//EN"
REMINDER_HOUR = 9
UID_DOMAIN = "kirje.invalid"


class NoDeadlinesError(UserFacingError):
    """The analysis has no verified deadline, so there is nothing to put in a calendar."""

    def __init__(self) -> None:
        """Use the one message this error ever has."""
        super().__init__("The letter has no confirmed deadlines to add to a calendar.")


def build_calendar(
    analysis: LetterAnalysis, *, reminder_days_before: int, created_at: datetime.datetime
) -> bytes:
    """The analysis's verified deadlines as an iCalendar file (RFC 5545), ready to download.

    `created_at` is written as each event's DTSTAMP; the caller passes the current time.
    Raises NoDeadlinesError if no deadline is verified.
    """
    # With their indexes in analysis.deadlines, which required_actions refer to.
    verified = [
        (index, deadline)
        for index, deadline in enumerate(analysis.deadlines)
        if deadline.source.verified
    ]
    if not verified:
        raise NoDeadlinesError

    events: dict[str, Event] = {}
    for index, deadline in verified:
        uid = event_uid(deadline)
        # The same deadline listed twice would give two events with one UID, which a
        # calendar treats as one event anyway.
        if uid not in events:
            events[uid] = _event(
                deadline,
                uid=uid,
                summary=event_summary(analysis.sender, deadline),
                notes=event_notes(analysis, index),
                reminder_days_before=reminder_days_before,
                created_at=created_at,
            )

    calendar = Calendar()
    calendar.prodid = PRODUCT_ID
    calendar.version = "2.0"
    # PUBLISH: a calendar to import, not a meeting invitation that expects an answer.
    calendar.method = "PUBLISH"
    for event in events.values():
        calendar.add_component(event)

    # Counts only: the summaries and notes are text from the letter.
    logger.info(
        "Calendar built",
        extra={
            "calendar_events": len(events),
            "unverified_deadlines_skipped": len(analysis.deadlines) - len(verified),
            "reminder_days_before": reminder_days_before,
        },
    )
    # to_ical() has no return annotation in icalendar 7.3.2; it returns the file's bytes.
    ical: bytes = calendar.to_ical()
    return ical


def event_summary(sender: str | None, deadline: Deadline) -> str:
    """The event's title: "Verohallinto: Pay the unpaid tax", or the description alone."""
    description = deadline.description.strip() or deadline.source.text
    if sender is None or not sender.strip():
        return description
    return f"{sender.strip()}: {description}"


def event_notes(analysis: LetterAnalysis, deadline_index: int) -> str:
    """The event's notes: the actions due by this deadline, then the letter's own sentence."""
    actions = [
        f"- {action.action.strip()}"
        for action in analysis.required_actions
        if action.deadline_ref == deadline_index
    ]
    quote = f'"{analysis.deadlines[deadline_index].source.text}"'
    if not actions:
        return quote
    return "\n".join(actions) + "\n\n" + quote


def event_uid(deadline: Deadline) -> str:
    """A UID that is the same every time the same deadline is exported.

    Built from the date, the description and the quote, so two deadlines on one day
    from one sentence still differ. A hash, not a secret: it only has to be stable and
    unique. The domain is .invalid (RFC 2606), as nothing is served under it.
    """
    key = "\n".join([deadline.date.isoformat(), deadline.description, deadline.source.text])
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
    return f"{digest}@{UID_DOMAIN}"


def reminder_trigger(days_before: int) -> datetime.timedelta:
    """When the reminder fires, relative to the start (midnight) of the deadline's day.

    3 days before at 09:00 is -3 days + 9 hours, which iCalendar writes as -P2DT15H.
    """
    return datetime.timedelta(days=-days_before, hours=REMINDER_HOUR)


def _event(
    deadline: Deadline,
    *,
    uid: str,
    summary: str,
    notes: str,
    reminder_days_before: int,
    created_at: datetime.datetime,
) -> Event:
    """One all-day event with its reminder."""
    event = Event.new(
        uid=uid,
        stamp=created_at,
        summary=summary,
        description=notes,
        start=deadline.date,
        # DTEND of an all-day event is exclusive: the event covers the deadline day only.
        end=deadline.date + datetime.timedelta(days=1),
        transparency=TRANSP.TRANSPARENT,
    )
    event.add_component(
        Alarm.new_display(description=summary, trigger=reminder_trigger(reminder_days_before))
    )
    return event
