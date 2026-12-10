"""Family list P2 (review round 1, quiet): the asks that hang on the family details or the earner
list, and the ONE rule for when raising one is silent.

When the family list goes live, an OLD case (submitted before ``FAMILY_EARNERS_LIVE_AT``) gets a new
set of family asks at its next ordinary sync. The student did nothing to cause them, so they must not
send her an email of their own. "Silent" means only this: the raise does not clear
``query_raised_notified_at``, so the hourly sweep does not announce it. The ask is still raised and
still shows in the Action Centre, but no email of its own goes in the 7 days after go-live
(``FAMILY_QUIET_DAYS``). On or after day 7 the catch-up (``family_quiet_sync --catch-up``; the rule is
in ``family_catch_up.py``) lets the normal email go once for each old case whose family ask is still open.

``family_raise_is_silent`` is used by both sync doors (``check2_queries.sync_check2_queries`` and
``resolution.sync_resolution_items``) and covers the quiet pass (``quiet_sync``) too. A sync that also
raised any NON-family ask is never silent: that ask is news the student should hear about.

Review round 2 (ruling Q2=A): the set holds only the asks whose raise truly changes when the family
list goes live, and an old case is silent only for ``FAMILY_QUIET_DAYS`` after go-live. Then every
ask emails as before; nothing stays silent for good.

Pure: no database. Reads only the clock and, for the go-live guard, the environment.
"""
import os
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone as _tz

from django.utils import timezone

#: The placeholder go-live moment (23:59:59 MYT on the planned train day). Production refuses to
#: start while ``FAMILY_EARNERS_LIVE_AT`` is still equal to this (``refuse_placeholder_in_production``).
FAMILY_EARNERS_LIVE_AT_PLACEHOLDER = datetime(2026, 12, 7, 15, 59, 59, tzinfo=_tz.utc)

#: ⚠ Set to the end of the train day at the final rebase, as a NEW timezone-aware ``datetime(...)``
#: literal (the guard refuses a value equal to the placeholder, or naive); if the train slips past it, move it in the same
#: commit before deploy (docs/deployment.md, "Family list go-live", step 0). A case whose FIRST
#: submit date (``family_raise_is_silent``) is BEFORE this moment is an OLD case: for ``FAMILY_QUIET_DAYS`` after it,
#: a newly raised family ask does not clear its notify stamp. (Pattern: ``offer_sync.PICKER_COMPLETE_AT``.)
#: Deploy step 0, 11:00 train (10 Dec 2026): 23:59:59 MYT on the train day.
FAMILY_EARNERS_LIVE_AT = datetime(2026, 12, 10, 15, 59, 59, tzinfo=_tz.utc)

#: The placeholder cut-off for owner ruling "old b" (8 Dec 2026). Not later than the
#: ``FAMILY_EARNERS_LIVE_AT`` placeholder. Production refuses to start while
#: ``FAMILY_TICKS_KEPT_BEFORE`` is still equal to this (``refuse_placeholder_in_production``).
FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER = datetime(2026, 12, 7, 0, 0, 0, tzinfo=_tz.utc)

#: ⚠ Owner ruling "old b" (8 Dec 2026): a case whose ``profile_completed_at`` is BEFORE this moment
#: keeps its stored ticks for a retired or unable member (``family_earners.kept_as_live``).
#: Set at deploy step 0 (docs/deployment.md, "Family list go-live") to the moment the release is CUT,
#: before the API goes live, as a NEW ``datetime(...)`` literal; never to the end of the day (that is
#: ``FAMILY_EARNERS_LIVE_AT``), or a case submitted on the new site after the deploy would count as
#: old. Read at call time through this module, so a test can patch it.
#: Deploy step 0, 11:00 train (10 Dec 2026): 11:00 MYT, the release cut.
FAMILY_TICKS_KEPT_BEFORE = datetime(2026, 12, 10, 3, 0, 0, tzinfo=_tz.utc)

#: How long after go-live an old case stays silent. From go-live + this, every ask emails as today.
FAMILY_QUIET_DAYS = timedelta(days=7)

#: The asks whose raise truly changes when the family list goes live: only the one Check 2 ask that
#: reads the worked-out earner list itself (salary route, ``income_declared_gaps``). Every other code
#: of round 1 is out: it reads the roster or the papers rather than the earner list, is raised by the
#: STR or the verdict for a reason of its own, or is unclear (the reasons are in the tests).
FAMILY_ASK_CODES = frozenset({'declared_income_evidence_missing'})

_QUIET = ContextVar('check2_quiet_sync', default=False)


@contextmanager
def quiet_sync():
    """Family list P2 (owner D5, "a quiet sync with no student notices"), narrowed at review round 1:
    inside this block a sync raises, re-opens and resolves asks exactly as usual, and a newly raised
    FAMILY ask does not clear the notify stamp. A newly raised non-family ask clears it as an ordinary
    sync does. For the first sync after the family list goes live. Safe across threads."""
    token = _QUIET.set(True)
    try:
        yield
    finally:
        _QUIET.reset(token)


def family_raise_is_silent(application, codes):
    """True when a sync that newly raised exactly ``codes`` (student-visible) must NOT clear the
    notify stamp: every code is a family ask, AND either the quiet pass is on or the case is old
    (its FIRST submit date, ``first_submitted_at`` else ``profile_completed_at``, set and before
    ``FAMILY_EARNERS_LIVE_AT``; the same date ``family_earners.submitted_before_cut_off`` reads, so
    an old case sent back and re-submitted after go-live stays old here too) and it is still before
    ``FAMILY_EARNERS_LIVE_AT + FAMILY_QUIET_DAYS``. Nothing raised → False."""
    codes = set(codes)
    if not codes or not codes <= FAMILY_ASK_CODES:
        return False
    if _QUIET.get():
        return True
    submitted = (getattr(application, 'first_submitted_at', None)
                 or getattr(application, 'profile_completed_at', None))
    return (submitted is not None and submitted < FAMILY_EARNERS_LIVE_AT
            and timezone.now() < FAMILY_EARNERS_LIVE_AT + FAMILY_QUIET_DAYS)


def _is_production(environ, settings_module):
    """The project's production signal, never ``not DEBUG``: the production settings module AND a
    managed database (``DATABASE_URL`` or ``DB_HOST``, as ``settings/base.py`` reads it). The image
    build's throw-away SQLite URL, local dev and CI (development settings) are not production."""
    url = environ.get('DATABASE_URL') or ''
    managed = bool(environ.get('DB_HOST')) or (bool(url) and not url.startswith('sqlite'))
    return managed and (settings_module or '').endswith('settings.production')


def refuse_placeholder_in_production(environ=None, settings_module=None, live_at=None,
                                     kept_before=None):
    """Review round 2 (fix 3): called from ``ScholarshipConfig.ready()``, so a production process
    (the web service; the release-decisions job only when it carries the same two settings, which
    deployment.md step 0 has the operator check by name) fails to start while either date is still
    its placeholder: ``FAMILY_EARNERS_LIVE_AT`` or (owner ruling "old b", 8 Dec 2026)
    ``FAMILY_TICKS_KEPT_BEFORE``, or while the cut-off is later than the go-live date (review round 2
    of "old b": ``FAMILY_TICKS_KEPT_BEFORE <= FAMILY_EARNERS_LIVE_AT``). Review round 3: a date EQUAL to
    its placeholder is refused too (a new literal of the same moment), and a date with no timezone is
    refused. Checks run in this order: placeholder, timezone, order (so a naive date never reaches the
    ``>`` comparison). Silent everywhere else. The message names the constant and the doc step; it holds
    no secret."""
    from django.core.exceptions import ImproperlyConfigured
    environ = os.environ if environ is None else environ
    if settings_module is None:
        from django.conf import settings
        settings_module = getattr(settings, 'SETTINGS_MODULE', '') or ''
    live_at = FAMILY_EARNERS_LIVE_AT if live_at is None else live_at
    kept_before = FAMILY_TICKS_KEPT_BEFORE if kept_before is None else kept_before
    if not _is_production(environ, settings_module):
        return
    if live_at == FAMILY_EARNERS_LIVE_AT_PLACEHOLDER:
        raise ImproperlyConfigured(
            'family_asks.FAMILY_EARNERS_LIVE_AT is still the placeholder date. Set it to the end of '
            'the train day before deploying: see docs/deployment.md, "Family list go-live", step 0.')
    if kept_before == FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER:
        raise ImproperlyConfigured(
            'family_asks.FAMILY_TICKS_KEPT_BEFORE is still the placeholder date. Set it to the moment '
            'the release is cut, before the API goes live (never the end of the day): see '
            'docs/deployment.md, "Family list go-live", step 0.')
    for name, value in (('FAMILY_EARNERS_LIVE_AT', live_at), ('FAMILY_TICKS_KEPT_BEFORE', kept_before)):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ImproperlyConfigured(
                f'family_asks.{name} must be a timezone-aware (UTC) datetime, for example with '
                f'tzinfo=timezone.utc: see docs/deployment.md, "Family list go-live", step 0.')
    if kept_before > live_at:
        raise ImproperlyConfigured(
            'family_asks.FAMILY_TICKS_KEPT_BEFORE is later than family_asks.FAMILY_EARNERS_LIVE_AT. '
            'The cut-off must be on or before the go-live date: see docs/deployment.md, '
            '"Family list go-live", step 0.')
