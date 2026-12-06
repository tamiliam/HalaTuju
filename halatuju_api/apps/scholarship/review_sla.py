"""The verdict clock — ONE home for "when is this review due, and how late is it?".

⚠⚠ **THIS MODULE EXISTS BECAUSE THE SAME ARITHMETIC WAS WRITTEN THREE TIMES.** `assigned_at +
review_sla_days` lived inline in the nudge sweep, in the assignment email and in the interview
reminder's verdict-due line. Three copies of one rule is three places for it to drift, and the
Programme Overview's attention panel would have been a FOURTH — a helper added beside three
surviving copies is not a consolidation, it is one more copy (the "count the callers" lesson,
`docs/lessons.md`). All three callers were migrated in the same commit that created this file,
and each is held there by a test that patches `review_due` to raise and asserts the caller
raises.

⚠ **THE BANDS ARE THE SWEEP'S OWN BOUNDARIES, COPIED EXACTLY.** `send_review_nudges` fires the
overdue nudge at `now >= due` and the approaching nudge over `due - soon_days <= now < due`.
`review_band` says `overdue` and `due_soon` on exactly those conditions, so a case the Overview
calls overdue is a case the sweep would have emailed about. If the two ever disagree, a reviewer
reads one story on screen and another in their inbox.

⚠ **THE CLOCKS ARE PER-ORGANISATION** (Org Config Sprint C). A caller sweeping many applications
should read them ONCE per organisation and pass them in as `clocks=` — the sweep keeps its own
per-org cache and this module must not force it to give that up.
"""
from datetime import timedelta

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from apps.courses import org_config

from .models import DecisionReopen, StaffActivity, StaffActivitySubject, StaffActivityVerb

#: Statuses where a verdict is no longer expected (terminal / already-decided).
#:
#: ⚠ MOVED HERE FROM `send_review_nudges._TERMINAL`, which now imports it. The nudge population
#: and the Overview's attention panel are the same population by definition; two literals would
#: let them part company the first time a status was added.
TERMINAL = {'recommended', 'awarded', 'active', 'maintenance', 'closed', 'rejected',
            'withdrawn', 'expired'}

#: Assigned, not yet decided, and not terminal — **the population with a verdict clock running**.
#: The same three conditions `send_review_nudges` builds its queryset from.
AWAITING_VERDICT = (
    Q(assigned_to__isnull=False)
    & Q(assigned_at__isnull=False)
    & Q(verdict_decided_at__isnull=True)
    & ~Q(status__in=TERMINAL)
)

#: The QC stage: a reviewer has submitted and the case waits for a checker. Never the reviewer's turn.
QC_STAGE = {'interviewed'}

#: ⚠ **A REOPENED DECLINE (TD-784).** `reopen_decision` leaves a `rejected` case AT `rejected` with
#: `decision_reopened_at` set (the student already has the decline email and must not see her status
#: move), and `review_writes_closed` keeps the verdict door open for it. It is the reviewer's to
#: re-decide, so it is admitted to `REVIEWERS_TURN`; the re-decision clears the stamp
#: (`close_reopen_with_change`) and the case leaves again. ONLY `rejected`: every other terminal
#: status stays out. A `rejected` case with no reopen stamp is a closed decline and stays out.
#:
#: ⚠ THE OPEN ROW MUST BE A REOPEN *OF THE DECLINE* (`reopened_from='rejected'`), not just the stamp.
#: A QC send-back whose resubmitted decline QC then accepted leaves the case `rejected` with the
#: send-back's stamp and row still open (the TD-486 note in `reopen.py`); that case is re-decided and
#: closed, and must not sit on My open for ever. Its row says `interviewed`, so it stays out.
REOPENED_DECLINE = Q(status='rejected', decision_reopened_at__isnull=False) & Q(Exists(
    DecisionReopen.objects.filter(application=OuterRef('pk'), closed_at__isnull=True,
                                  reopened_from='rejected')))

#: ⚠ **THE REVIEWER'S TURN — the "My open" population (requests #81 + #86, 27 Nov 2026).** Assigned,
#: not terminal, not at QC, and EITHER no verdict saved, OR reopened by QC and not yet re-decided
#: (`decision_reopened_at` is cleared by the re-decision, `reopen.close_reopen_with_change`), OR a
#: verdict saved that never moved the case to QC (case 513: the Approve's submit was refused).
#: `AWAITING_VERDICT` missed the last two because both keep their `verdict_decided_at` stamp, so
#: both cases dropped off the reviewer's list while still theirs to finish.
#:
#: ⚠ The `open` count and the "Returned by QC" flag read this whole population. The nudges and the
#: due-soon / overdue bands read `NUDGEABLE` below — the part of it with a verdict clock (TD-783).
#:
#: ⚠ NO VERDICT TEST, ON PURPOSE. The three arms are, between them, every verdict state a case
#: before QC can be in (none saved / saved and reopened / saved and stuck), so their union is just
#: "before QC": a verdict test here could only drop one of them again, which is the bug.
REVIEWERS_TURN = (
    Q(assigned_to__isnull=False)
    & Q(assigned_at__isnull=False)
    & (~Q(status__in=TERMINAL | QC_STAGE) | REOPENED_DECLINE)
)


#: ⚠ **THE POPULATION WITH A VERDICT CLOCK (TD-783).** Never decided (`AWAITING_VERDICT`) OR a case
#: QC reopened and sent back (`decision_reopened_at` set, and it is the reviewer's turn). Both are
#: the reviewer's to finish, so both get reminders and sit in the bands.
#:
#: ⚠ **CASE 513 IS LEFT OUT ON PURPOSE.** A verdict saved that never reached QC (not reopened) is on
#: "My open" but has NO clock: its only start would be the old `assigned_at`, which would mail
#: "overdue" at once for work that is not late. Excluded, not given a made-up clock. A reopened
#: `rejected` decline (TD-784) is in, via `REVIEWERS_TURN`: it gets reminders on its reopen clock.
NUDGEABLE = AWAITING_VERDICT | (REVIEWERS_TURN & Q(decision_reopened_at__isnull=False))


def has_clock():
    """`NUDGEABLE` as a boolean column, for the Overview's one-read loops (one rule, one home)."""
    from django.db.models import BooleanField, Case, Value, When
    return Case(When(NUDGEABLE, then=Value(True)), default=Value(False), output_field=BooleanField())


def clock_start(assigned_at, reopened_at=None):
    """When the reviewer's CURRENT round began: the later of `assigned_at` and `decision_reopened_at`.

    ⚠ ONE RULE, TWO SPELLINGS (this and `_clock_start_expr`). A reopened case is on a fresh clock
    from the moment QC sent it back, else it would read "overdue" at once; the later-of keeps a
    case reassigned AFTER its reopen on the new reviewer's own clock."""
    if assigned_at is None:
        return None
    return max(assigned_at, reopened_at) if reopened_at else assigned_at


def _clock_start_expr():
    """`clock_start` as a database expression, so the bands stay plain ranges (TD-505)."""
    from django.db.models.functions import Coalesce, Greatest
    return Greatest('assigned_at', Coalesce('decision_reopened_at', 'assigned_at'))


def returned_by_qc(queryset):
    """``queryset`` with ``returned_by_qc``: the case is the REVIEWER'S TURN (`REVIEWERS_TURN`) AND
    QC's send-back is still open (`reopened_from='interviewed'`, not closed, and NOT made by a
    super-admin). Served for the "Returned by QC" mark on My open and the admin list (#86); one
    column, no query per row.

    ⚠ THE TURN TEST IS PART OF THE FLAG (review round 1). A reopen can stay open while the case
    moves on (`reopen.py` TD-486 note; a submit-decline does not close it), so the reopen alone
    would mark a resubmitted (`interviewed`) or `rejected` case "Returned by QC" for ever.

    ⚠ QC, NOT A SUPER-ADMIN (TD-784, owner approved). Both reopen an awaiting-QC case, and the row
    stores only the reopener's email. The super path (`AdminReopenDecisionView`) writes a
    `decision_reopened` staff-activity row on the case; QC's path passes `activity=False` and
    writes `qc_decision` instead. So the send-back is QC's when NO `decision_reopened` row on the
    case is at or after the reopen row's own `created_at` (written after it, same transaction).
    DB-side `Exists`: no extra query. ⚠ ONLY LIVE ROWS COUNT (`backfilled=False`): the activity
    backfill wrote a `decision_reopened` row for EVERY old reopen, QC send-backs included, at the
    reopen's own instant, so counting those would strip the mark from genuine old QC send-backs.
    A pre-activity reopen therefore has no live row and reads as QC's, as before."""
    from django.db.models import BooleanField, Case, Value, When

    # Postgres plans a correlated EXISTS as a semi-join (one scan per query, not one per row), so
    # the missing (subject_type, subject_id) index on staff_activity is a TD, not a blocker.
    # Accepted: the activity `record()` is best-effort (D9); if it fails, a super reopen reads
    # as QC's and shows the mark.
    super_made = StaffActivity.objects.filter(
        backfilled=False, verb=StaffActivityVerb.DECISION_REOPENED, subject_type=StaffActivitySubject.APPLICATION,
        subject_id=OuterRef('application_id'), created_at__gte=OuterRef('created_at'))
    open_send_back = Exists(DecisionReopen.objects.filter(
        application=OuterRef('pk'), closed_at__isnull=True, reopened_from='interviewed'
    ).exclude(Exists(super_made)))
    return queryset.annotate(returned_by_qc=Case(
        When(REVIEWERS_TURN, then=open_send_back), default=Value(False), output_field=BooleanField()))


def clocks(org):
    """`(sla_days, soon_days, grace_days)` for one organisation.

    A blank org config means the platform's own REVIEW_* settings — `org_config.value`
    already delegates, so `None` is a valid argument and yields the platform clocks.
    """
    return (
        org_config.value(org, 'review_sla_days'),
        org_config.value(org, 'review_nudge_soon_days'),
        org_config.value(org, 'review_escalate_grace_days'),
    )


#: ⚠ A MODULE-PRIVATE ALIAS, not a duplicate. The public spelling of the keyword argument is
#: `clocks=` (that is what the callers read best), and a parameter of that name shadows the
#: function inside the body — so the functions below reach the resolver through this alias.
_resolve_clocks = clocks


def review_due(assigned_at, org=None, *, clocks=None, reopened_at=None):
    """When the verdict is due: the round's `clock_start` + `review_sla_days` for the owning
    organisation (`reopened_at` = `decision_reopened_at`, so a returned case has its own clock).

    Returns `None` for an unassigned application — "never assigned" and "due right now" must
    not render the same. Pass `clocks=` (the tuple from `clocks()`) to reuse a cached read
    rather than hitting `org_config` once per row.
    """
    if assigned_at is None:
        return None
    sla_days = (clocks or _resolve_clocks(org))[0]
    return clock_start(assigned_at, reopened_at) + timedelta(days=sla_days)


def review_band(assigned_at, org=None, *, now=None, clocks=None, reopened_at=None):
    """`'open' | 'due_soon' | 'overdue'` for one case's clock — or `None` if it has none.

    ⚠ **`now == due` IS OVERDUE, NOT DUE-SOON.** The sweep sends the overdue email at
    `now >= due`, so the boundary belongs to the later band. A `>` here would leave a case
    reading "due soon" on screen in the same minute its reviewer was emailed "overdue".

    ⚠ This bands the CASE'S CLOCK, never the person. Nothing here is a score, and the
    reviewer surface must not render it as one (`reviewerDetail.ts`).
    """
    if clocks is None:
        clocks = _resolve_clocks(org)
    due = review_due(assigned_at, org, clocks=clocks, reopened_at=reopened_at)
    if due is None:
        return None
    if now is None:
        now = timezone.now()
    if now >= due:
        return 'overdue'
    if due - timedelta(days=clocks[1]) <= now:
        return 'due_soon'
    return 'open'


def in_band(queryset, band, *, now, clocks):
    """The cases of `queryset` whose verdict clock is in `band` (`'overdue'`, `'due_soon'` or `'open'`).

    ⚠ THE SAME POPULATION AND THE SAME `review_band` AS `programme_overview.attention` / `mine`,
    so an Overview card's count equals the list it opens. The clock is one organisation's
    `(sla, soon)` pair, so each band is a plain range on the round's clock start (`clock_start`:
    `assigned_at`, or `decision_reopened_at` for a returned case; TD-505: no id list, no Python
    pass): overdue is `clock_start + sla <= now`, due-soon is `clock_start + sla - soon <= now`
    but not overdue. The boundaries are `review_band`'s own, `now == due` being overdue.

    `band='open'` is the WHOLE awaiting-verdict population (the `my_open` card's count: every band
    is a subset of it), so it is the `REVIEWERS_TURN` filter itself, not a copy of it (#81 + #86: a
    case QC returned, or one whose verdict saved without reaching QC, is still the reviewer's)."""
    if band == 'open':
        return queryset.filter(REVIEWERS_TURN)
    qs = queryset.filter(NUDGEABLE).annotate(verdict_clock_start=_clock_start_expr())
    sla, soon = clocks[0], clocks[1]
    overdue_at = now - timedelta(days=sla)
    if band == 'overdue':
        return qs.filter(verdict_clock_start__lte=overdue_at)
    if band == 'due_soon':
        return qs.filter(verdict_clock_start__gt=overdue_at,
                         verdict_clock_start__lte=now - timedelta(days=sla - soon))
    return qs.none()
