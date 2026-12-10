"""The "New on your cases" daily digest (request #74, 2026-12-10): what students sent since yesterday, one
email per case holder, at 08:00 Malaysia time. It replaced the instant per-case email.

WHEN: `run` sends only when the Malaysian time is 08:00 or later AND today's (Malaysian date) digest has not
run. The marker is ONE `SystemHealthStatus` row, ``DIGEST_KEY``, data ``{day, window_end}``, CLAIMED under
the store's row lock BEFORE any send (`system_health_store.claim_day`). So a Scheduler retry or a second run
the same day sends nothing. ``seen_at`` is never the marker.

WINDOW: the rows created after the previous run's ``window_end``, up to now (first run ever: the last 24 h).

WHAT: per holder, the UNSEEN `new_document` rows in the window, on cases they hold now (active, signed in:
`staff_notifications.case_holder`), not at a drop-off status (`staff_notifications.DIGEST_DROP_STATUSES`),
grouped by case. An item is an UPLOAD when it is a document request (kind 'doc') the student did not
decline (no ``params.declined_reason``); everything else (a decline, a typed answer, a confirm) is an
EXPLANATION. To = that holder only. Nothing new: no email.

CAP: at most ``NEW_DOCUMENT_EMAIL_DAILY_CAP`` digests a Malaysian day (setting, else env, else 40), counted
from the email meter (`usage_events`, source ``DIGEST_SOURCE``). Past it: the rest are skipped, one log line.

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


def collect(start, end):
    """``{holder: [(application_id, uploads, explanations), ...]}`` for the window ``(start, end]``, cases in
    id order. A row counts only when its recipient is the case's holder by `case_holder` (active, signed
    in). An item that no longer exists counts as an explanation."""
    from .models import ResolutionItem, ScholarshipApplication
    rows = staff_notifications.new_document_digest_rows(start, end)
    if not rows:
        return {}
    cases = {a.pk: a for a in ScholarshipApplication.objects.select_related('assigned_to')
             .filter(pk__in={app_id for _, app_id, _ in rows})}
    kinds = {pk: (kind, params) for pk, kind, params in ResolutionItem.objects
             .filter(pk__in={source_id for _, _, source_id in rows}).values_list('pk', 'kind', 'params')}
    holders, counts = {}, {}
    for recipient_id, app_id, source_id in rows:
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


def send_daily(now=None):
    """The daily digest. Returns a short summary dict (counts only). See the module docstring."""
    now = now or timezone.now()
    local = timezone.localtime(now, MYT)
    if local.hour < SEND_FROM_HOUR:
        return {'skipped': 'before_08_00'}
    claimed, previous_end = system_health_store.claim_day(DIGEST_KEY, local.date().isoformat(), now.isoformat())
    if not claimed:
        return {'skipped': 'already_ran_today'}
    start = None
    if previous_end:
        try:
            start = datetime.fromisoformat(previous_end)
        except (TypeError, ValueError):
            start = None
    if start is None:
        start = now - FIRST_LOOK_BACK
    digests = collect(start, now)
    from .emails import send_new_document_digest
    cap, sent, held = daily_cap(), 0, 0
    order = sorted(digests, key=lambda h: h.id)
    for i, holder in enumerate(order):
        cases = digests[holder]
        if not holder.email:
            continue
        if digests_sent_today(now) >= cap:
            held = len(order) - i
            logger.info('new-document digest held: daily cap %s reached, %s holder(s) skipped', cap, held)
            break
        with usage.usage_context(organisation_id=_billing_org(holder, cases)):
            if send_new_document_digest(holder.email, cases=cases, day=local.date()):
                sent += 1
    return {'holders': len(digests), 'sent': sent, 'held': held}
