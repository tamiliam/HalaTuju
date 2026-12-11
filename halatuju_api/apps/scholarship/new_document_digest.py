"""The "New on your cases" daily digest (request #74, 2026-12-10): what students sent since that holder's last
digest, one email per case holder, at 08:00 Malaysia time. It replaced the instant per-case email.

WHEN: `send_daily` sends only when the Malaysian time is 08:00 or later AND today's (Malaysian date) digest
has not run. Before 08:00 it sends nothing and says so (`{'skipped': 'before_08_00'}`; the command turns that
into a failed run on the System health light: the host job is daily at 08:00, so an earlier run means a
wrong schedule). The marker is ONE `SystemHealthStatus` row, ``DIGEST_KEY``, CLAIMED for the day under the
store's row lock BEFORE any send (`system_health_store.claim_day`). So a Scheduler retry or a second run the
same day sends nothing. ``seen_at`` is never the marker.

THE MARKER: ``{day, last_run_end, holder_end: {admin id: iso}}``.
  * ``day``: the Malaysian date last claimed.
  * ``last_run_end``: the end of the last run that went all the way through (filled with the first window's
    start at the first claim, never moved by a claim).
  * ``holder_end``: a holder whose window differs from ``last_run_end``: after a good send their window end
    (written at once, its own small locked write, so a crash later never resends it); after a run that
    missed them (the cap, a failed send, no email address) the start they would have used, so they catch
    up the next day. Pruned when a run completes: an entry at or after ``last_run_end`` means the same as
    none, and a holder with nothing in their window has nothing to catch up.

WINDOW, per holder: rows created in ``(start, end]``. ``start`` = ``holder_end[id]``, else
``last_run_end``, else 24 h ago, and never more than 7 days back. ``end`` = now less 2 minutes, so a row
still being committed is read the next day, not lost. One email covers the whole window.

WHAT: per holder, the UNSEEN `new_document` rows in their window, on cases they hold now (active, signed in:
`staff_notifications.case_holder`), not at a drop-off status (`staff_notifications.DIGEST_DROP_STATUSES`,
catch-up rows included), grouped by case. An item is an UPLOAD when it is a document request (kind 'doc')
the student did not decline (no ``params.declined_reason``); everything else (a decline, a typed answer, a
confirm) is an EXPLANATION. To = that holder only. Nothing new: no email.

CAP: at most ``NEW_DOCUMENT_EMAIL_DAILY_CAP`` digests a Malaysian day (setting, else env, else 40), counted
from the email meter (`usage_events`, source ``DIGEST_SOURCE``) AND from this run's own good sends (the meter
can fail quietly). Past it: the rest are held (one log line) and catch up the next day. Holders whose window
starts earliest go first, so the same people are not always the ones held.

ONE FAILED SEND never stops the others: it is logged (ids only) and that holder catches up the next day.

⚠ IDS AND COUNTS ONLY, in the email and in every log line.
"""
import logging
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

from . import staff_notifications, system_health_store, usage

logger = logging.getLogger(__name__)

#: The once-a-day marker's `SystemHealthStatus` key.
DIGEST_KEY = 'digest:new-document'
#: The email meter tags each send with the nearest `send_*` caller; the cap counts this tag.
DIGEST_SOURCE = 'send_new_document_digest'
#: The digest's day and its 08:00 are Malaysian, whatever the server's clock zone.
MYT = ZoneInfo('Asia/Kuala_Lumpur')
SEND_FROM_HOUR = 8
#: Digests a Malaysian day when `NEW_DOCUMENT_EMAIL_DAILY_CAP` is not set (`daily_cap`).
DEFAULT_DAILY_CAP = 40
#: The first run ever looks back this far.
FIRST_LOOK_BACK = timedelta(hours=24)
#: No window starts further back than this, however long a holder has been missed.
MAX_LOOK_BACK = timedelta(days=7)
#: The window ends this long before the run, so a row still being committed is read the next day.
END_LAG = timedelta(minutes=2)
#: A window that starts within this of the run reads "Since yesterday"; a longer one names its first day.
YESTERDAY_SPAN = timedelta(hours=30)


def _myt_day_start(now):
    local = timezone.localtime(now, MYT)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def digests_sent_today(now=None):
    """How many digests went today (Malaysian day), from the email meter."""
    from .models import UsageEvent
    return UsageEvent.objects.filter(service=usage.EMAIL, source=DIGEST_SOURCE,
                                     created_at__gte=_myt_day_start(now or timezone.now())).count()


def daily_cap():
    """``NEW_DOCUMENT_EMAIL_DAILY_CAP``: a Django setting if one is set (tests use `override_settings`), else
    the environment variable of that name (Cloud Run), else 40. Not in `settings/base.py`: that file is at
    its size allowance (`test_code_standards.py`). A value that is not a whole number reads as 40."""
    value = getattr(settings, 'NEW_DOCUMENT_EMAIL_DAILY_CAP', None)
    if value is None:
        value = os.environ.get('NEW_DOCUMENT_EMAIL_DAILY_CAP', '')
    try:
        return int(value)
    except (TypeError, ValueError):
        return DEFAULT_DAILY_CAP


def is_upload(kind, params):
    """An upload: a document request (kind 'doc') the student did not decline. Anything else is an
    explanation (a decline, a typed answer, a confirm)."""
    return kind == 'doc' and not (params or {}).get('declined_reason')


def collect(start, end, starts=None):
    """``{holder: [(application_id, uploads, explanations), ...]}`` for the window ``(start, end]``, cases in
    id order. ``starts`` (``{holder id: start}``) gives a holder their own window ``(starts[id], end]``. A
    row counts only when its recipient is the case's holder by `case_holder` (active, signed in). An item
    that no longer exists counts as an explanation."""
    from .models import ResolutionItem, ScholarshipApplication
    starts = starts or {}
    rows = [r for r in staff_notifications.new_document_digest_rows(min([start, *starts.values()]), end)
            if r[3] > starts.get(r[0], start)]
    if not rows:
        return {}
    cases = {a.pk: a for a in ScholarshipApplication.objects.select_related('assigned_to')
             .filter(pk__in={app_id for _, app_id, _, _ in rows})}
    kinds = {pk: (kind, params) for pk, kind, params in ResolutionItem.objects
             .filter(pk__in={source_id for _, _, source_id, _ in rows}).values_list('pk', 'kind', 'params')}
    holders, counts = {}, {}
    for recipient_id, app_id, source_id, _ in rows:
        case = cases.get(app_id)
        holder = staff_notifications.case_holder(case) if case is not None else None
        if holder is None or holder.id != recipient_id:
            continue
        holders[holder.id] = holder
        up_ex = counts.setdefault(holder.id, {}).setdefault(app_id, [0, 0])
        up_ex[0 if is_upload(*kinds.get(source_id, ('', {}))) else 1] += 1
    return {holders[hid]: [(app_id, up, ex) for app_id, (up, ex) in sorted(per_case.items())]
            for hid, per_case in counts.items()}


def _billing_org(holder, cases):
    """The organisation billed for one digest: the cases' one organisation, else the holder's, else none."""
    from .models import ScholarshipApplication
    orgs = set(ScholarshipApplication.objects.filter(pk__in=[c[0] for c in cases])
               .values_list('owning_organisation_id', flat=True))
    if len(orgs) == 1:
        return orgs.pop()
    return getattr(holder, 'owning_organisation_id', None)


def _iso_time(value):
    """A stored ISO time, else None (a missing or unreadable value)."""
    try:
        return datetime.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def _window_starts(marker, now):
    """``(default start, {holder id: start})`` from the claimed marker, each clamped to `MAX_LOOK_BACK`."""
    floor = now - MAX_LOOK_BACK
    default = max(_iso_time(marker.get('last_run_end')) or now - FIRST_LOOK_BACK, floor)
    per_holder = {}
    for key, value in (marker.get('holder_end') or {}).items():
        when = _iso_time(value)
        if when is not None and str(key).isdigit():
            per_holder[int(key)] = max(when, floor)
    return default, per_holder


def _sent_to(holder_id, end_iso):
    """A good send: that holder's window is done, recorded at once (a crash later never resends it)."""
    def mutate(d):
        d['holder_end'] = {**(d.get('holder_end') or {}), str(holder_id): end_iso}
    system_health_store.update_now(DIGEST_KEY, mutate)


def _complete(end, missed):
    """The run went all the way through: ``last_run_end`` = ``end``; a missed holder (``{id: start}``) keeps
    an existing entry, else gets the start they used; everything else in ``holder_end`` goes (a good send
    ends at ``end``, the same as no entry; a holder with nothing in their window has nothing to catch up)."""
    def mutate(d):
        old = d.get('holder_end') or {}
        kept = {}
        for hid, start in missed.items():
            value = old.get(str(hid)) or start.isoformat()
            when = _iso_time(value)
            if when is not None and when < end:
                kept[str(hid)] = value
        d['holder_end'] = kept
        d['last_run_end'] = end.isoformat()
    system_health_store.update_now(DIGEST_KEY, mutate)


def send_daily(now=None):
    """The daily digest. Returns a short summary dict (counts only). See the module docstring."""
    now = now or timezone.now()
    local = timezone.localtime(now, MYT)
    if local.hour < SEND_FROM_HOUR:
        return {'skipped': 'before_08_00'}
    claimed, marker = system_health_store.claim_day(
        DIGEST_KEY, local.date().isoformat(), (now - FIRST_LOOK_BACK).isoformat())
    if not claimed:
        return {'skipped': 'already_ran_today'}
    end = now - END_LAG
    default, per_holder = _window_starts(marker, now)
    digests = collect(default, end, starts=per_holder)
    from .emails import send_new_document_digest
    cap, sent, held, failed, no_email = daily_cap(), 0, 0, 0, 0
    start_of = {h.id: per_holder.get(h.id, default) for h in digests}
    missed = {}   # {holder id: the start they used}: they catch up the next day
    for holder in sorted(digests, key=lambda h: (start_of[h.id], h.id)):   # the longest wait first
        if not holder.email:
            no_email += 1
            missed[holder.id] = start_of[holder.id]
            continue
        if held or max(digests_sent_today(now), sent) >= cap:   # the meter, or this run's own count
            held += 1
            missed[holder.id] = start_of[holder.id]
            continue
        cases, since = digests[holder], start_of[holder.id]
        since_day = timezone.localtime(since, MYT).date() if now - since > YESTERDAY_SPAN else None
        try:   # one failed holder never stops the others
            with usage.usage_context(organisation_id=_billing_org(holder, cases)):
                ok = send_new_document_digest(holder.email, cases=cases, day=local.date(), since=since_day)
        except Exception as exc:
            logger.warning('new-document digest send failed: admin id=%s (%s)', holder.id, type(exc).__name__)
            ok = False
        if ok:
            sent += 1
            try:   # sent: never resend this window; a failed note is pruned by _complete, not retried
                _sent_to(holder.id, end.isoformat())
            except Exception as exc:
                logger.warning('new-document digest sent-note failed: admin id=%s (%s)', holder.id, type(exc).__name__)
        else:
            failed += 1
            missed[holder.id] = since
    if held:
        logger.info('new-document digest held: daily cap %s reached, %s holder(s) skipped', cap, held)
    _complete(end, missed)
    return {'holders': len(digests), 'sent': sent, 'held': held, 'failed': failed, 'no_email': no_email}
