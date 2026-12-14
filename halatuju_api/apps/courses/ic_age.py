"""How old is the person this IC number (MyKad) belongs to, and may they open an account?

Owner ruling Q2, 14 Dec 2026 (`docs/decisions.md`): the OLDEST age is 25, counted by the
birthday, so an account may be opened until the day before the 26th birthday. The lower limit
was NOT ruled on: it stays at 15 by CALENDAR YEAR, as it always was, so a student who turns 15
later this year is still let in.

The browser keeps the same rule in `halatuju-web/src/lib/ic-utils.ts`. Both sides are held to one
table of cases, `tests/fixtures/ic_age_cases.json`.

For APPLICANTS only. A parent's IC is read in `scholarship/vision/parent_ic_checks.py`, which
picks the century against the student's own birth date.
"""
from datetime import date

from django.utils import timezone

#: Counted by calendar year (this year minus the birth year). Not part of the ruling.
MIN_AGE_BY_YEAR = 15
#: Counted by the birthday. Refused from the 26th birthday.
MAX_AGE_BY_BIRTHDAY = 25

BAD_DATE, TOO_YOUNG, TOO_OLD = 'bad_date', 'too_young', 'too_old'


def birth_date(yymmdd, today):
    """The birth date in the first six digits of an IC, or None when there is no such day.

    The century comes from `today`, never from a fixed cut-off: the 2000s unless that year has
    not started yet. A fixed cut-off (00-11) read a person born in 2012 as born in 1912."""
    yy, mm, dd = int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6])
    year = 2000 + yy if 2000 + yy <= today.year else 1900 + yy
    try:
        return date(year, mm, dd)
    except ValueError:
        return None


def age_refusal(yymmdd, today=None):
    """Why this birth date may not open an account (one of the codes above), or '' when it may.

    `today` is the MALAYSIAN date (TD-209), so the rule turns at midnight in Malaysia and not at
    08:00. A person born on 29 February turns a year older on 1 March in a common year."""
    today = today or timezone.localdate()
    born = birth_date(yymmdd, today)
    if born is None:
        return BAD_DATE
    if today.year - born.year < MIN_AGE_BY_YEAR:
        return TOO_YOUNG
    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return TOO_OLD if age > MAX_AGE_BY_BIRTHDAY else ''
