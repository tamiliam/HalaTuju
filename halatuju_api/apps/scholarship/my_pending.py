"""The work PENDING for one person — the stat cards on top of the merged Organisation Overview
(T5c P5b S1, owner rulings 2026-11-05, `docs/decisions.md`).

`pending_for(admin, b40_scope=...)` -> `[{'key', 'count', optional 'due_soon', optional 'oldest_days'}]`.

A CARD THE CALLER MAY NOT SEE IS ABSENT, never sent as zero (owner). The cards follow the person's
roles as a UNION, like `my_programmes`; every count is read through the service that already owns
that rule, so the card and the page it opens can never disagree:

  Admins table (`staff_tables.in_admins`) with an Applications scope of 'all':
      `unassigned`, `overdue` (+ `due_soon`), `awaiting_qc`        <- `programme_overview.attention`
  `surface_gates.may_read_sponsors`:  `sponsors_to_vet`             <- `pending_sponsor_count`
  `surface_gates.may_read_invitations`: `invitations`                 <- `invitations.waiting_counts`
                                      (the Invitations page's own door, TD-504; was `org_read`)
  `payments_chain.may_read`:          `payment_runs` waiting for THIS person's step <- `next_step_for`
  the credit CHECKER seat:            `wallet_credits` waiting for THEIR signature  <- `credit_steps`
  holds `award_withdraw_approve` (never a super): `award_withdrawals` waiting for THEIR decision
                                      <- `award_withdrawal_chain.waiting_for` (A1.13b)
  Requests live + `requests_role`:    `requests`                  <- `org_requests_queue.needs_action_q`
  Reviewers table holding `review`:   `my_open`, `my_due_soon`, `my_overdue`        <- `programme_overview.mine`
  Reviewers table holding `qc`:       `qc_awaiting` (+ `oldest_days`) <- `qc_queue`, minus the cases
                                      `qc_separation` bars them from (`barred_ids`)
  mentoring now (`mentor_desk.mentor_of`) with a current scholar (S6e part 1a-C, plan 3a: these cards
                                      only): `meeting_due`, `first_meeting`, `asked_help`
                                      (+ `filter`, the Scholars list query each opens) <- `scholars_filters`

THE FENCE: a super reads the pooled platform (`spend_report.ALL_ORGS`, as on the Overview); everybody
else their own organisation; a non-super with no organisation gets no application, review or QC card
(the Overview answers them `no_org`). Payment runs, credits, invitations and requests are fenced on
their own organisation column below. Sponsors are platform accounts (the nav badge's own rule).
"""
from django.utils import timezone

from apps.courses import staff_tables

from . import award_withdrawal_chain, credit_steps, mentor_desk, payments_chain, surface_gates


def pending_sponsor_count():
    """Sponsor accounts awaiting vetting — cross-organisation by design (a sponsor is a platform
    account). The ONE home of the rule: the nav badge (`AdminSponsorPendingCountView`) reads it too."""
    from .models import Sponsor
    return Sponsor.objects.filter(status='pending').count()


def _org(admin):
    from . import spend_report
    return spend_report.ALL_ORGS if admin.is_super else admin.owning_organisation


def _application_cards(cards, scope, now, clocks, org):
    from . import spend_report
    from .programme_overview import attention
    a = attention(scope, now=now, clocks=clocks, organisation=None if org is spend_report.ALL_ORGS else org)
    cards['unassigned'] = {'count': a['unassigned']}
    cards['overdue'] = {'count': a['overdue'], 'due_soon': a['due_soon']}
    cards['awaiting_qc'] = {'count': a['awaiting_qc']}


def _review_cards(cards, scope, admin, now, clocks, org):
    from . import spend_report
    from .programme_overview import mine
    m = mine(scope, admin, now=now, clocks=clocks,
             organisation_id=None if org is spend_report.ALL_ORGS else getattr(org, 'id', None))
    cards['my_open'] = {'count': m['open']}
    cards['my_due_soon'] = {'count': m['due_soon']}
    cards['my_overdue'] = {'count': m['overdue']}


def _qc_card(cards, scope, admin, now):
    from . import qc_separation
    from .programme_overview import qc_queue
    waiting = scope.filter(status='interviewed')
    q = qc_queue(waiting.exclude(pk__in=qc_separation.barred_ids(admin, waiting)), admin, now=now)
    cards['qc_awaiting'] = {'count': q['awaiting'], 'oldest_days': q['oldest_waiting_days']}


def _invitations(admin):
    from . import invitations, mentor_invite
    from .models import Invitation
    # org-fence: an invitation belongs to the organisation that sent it; a super sees all (the
    # Invitations page's own fence, `AdminInvitationsView.get`).
    qs = Invitation.objects.select_related('partner_admin').all()
    qs = qs if admin.is_super else qs.filter(organisation_id=admin.owning_organisation_id)
    counts = invitations.waiting_counts(qs)
    if not mentor_invite.may_read(admin):       # the page's rule: no Mentor kind outside the roster
        counts[invitations.KIND_MENTOR] = 0
    return sum(counts.values())


def _payment_runs(admin, cache):
    from .models import PaymentRun
    # org-fence: the Payments list's own fence — a super is global, everybody else their organisation.
    runs = PaymentRun.objects.filter(status__in=payments_chain._IN_FLIGHT)
    runs = runs if admin.is_super else runs.filter(organisation_id=admin.owning_organisation_id)
    return sum(1 for r in runs if payments_chain.next_step_for(r, admin, cache) is not None)


def _wallet_credits(admin, cache):
    from .models import Donation
    # org-fence: the Credits page's own fence (`_credit_qs`, on the gift's organisation).
    credits = Donation.objects.filter(status__in=credit_steps.SIGNING).select_related('programme__organisation')
    credits = credits if admin.is_super else credits.filter(
        programme__organisation_id=admin.owning_organisation_id)
    return credit_steps.waiting_for(admin, credits, cache)


def _requests(admin):
    from . import org_requests_queue as queue
    from .models import OrgRequest
    if admin.is_super:
        # org-fence: super is global by design for the triage badge (`AdminOrgRequestCountView`).
        return OrgRequest.objects.filter(queue.needs_action_q(True)).count()
    # org-fence: own org only (org_admin), as on the badge.
    qs = OrgRequest.objects.filter(organisation_id=admin.owning_organisation_id)
    return qs.filter(queue.needs_action_q(False)).count()


#: S6e part 1a-C (plan 3a "mentoring details", owner 11 Dec 2026): the mentor's to-do cards, each with the
#: Scholars list filter it opens (the list's own query keys, `views_admin/scholars.py`), so card and page agree.
MENTOR_CARDS = {'meeting_due': {'rhythm': 'meeting_due'}, 'first_meeting': {'rhythm': 'first_meeting'},
                'asked_help': {'mentoring': 'asked_for_help'}, 'results_overdue': {'standing': 'results_overdue'}}
#: "Results overdue" (S6e part 1a-C2): `scholars.overdue_q` with the organisation's lines read off the rows
#: `current_assignments` already loaded (`scholars.lines_of`), so no extra read (`pending-mentor` budget 7).


def _mentor_cards(cards, admin):
    """The mentor's to-do cards (S6e part 1a-C), counted on THEIR current scholars only, through the
    Scholars list's own rules (`scholars.annotate` with their mentor id, so `last_met` is their own meetings;
    `scholars_filters.rhythm_q`; `scholars.ASKED_FOR_HELP_Q`; `scholars.overdue_q`) in ONE aggregate. The
    rhythms are their scholars' cohorts', already loaded by `current_assignments`. No current scholar (every
    assignment ended): no card at all."""
    from django.db.models import Count
    from . import scholars, scholars_filters
    from .models import ScholarshipApplication
    rows = mentor_desk.current_assignments(admin)
    if not rows:
        return
    every = scholars_filters.rhythms_of(a.application for a in rows)
    # Every current scholar is the mentor's own organisation's (`current_assignments`): its lines, loaded.
    lines = scholars.lines_of(rows[0].application.owning_organisation)
    # org-fence: `current_assignments` is the mentor's own organisation's files only.
    qs = scholars_filters.with_anchor(scholars.annotate(
        ScholarshipApplication.objects.filter(pk__in=[a.application_id for a in rows]),
        with_internal=False, concern_mentor_id=admin.mentor_id))
    counted = qs.aggregate(
        meeting_due=Count('id', filter=scholars_filters.rhythm_q('meeting_due', every)),
        first_meeting=Count('id', filter=scholars_filters.rhythm_q('first_meeting', every)),
        asked_help=Count('id', filter=scholars.ASKED_FOR_HELP_Q),
        results_overdue=Count('id', filter=scholars.overdue_q(lines)))
    for key, params in MENTOR_CARDS.items():
        # `mentor`: an admin who also mentors opens the WHOLE organisation's list, so it names them; a
        # mentor-only reader's `?mentor=` is ignored (their list is their own scholars already).
        cards[key] = {'count': counted[key] or 0, 'filter': {**params, 'mentor': admin.mentor_id}}


def pending_for(admin, *, b40_scope, now=None):
    """The caller's pending cards (see the module docstring). `b40_scope` is `_AdminBase._b40_scope`."""
    from .programme_overview import application_scope
    from .review_sla import clocks as review_clocks
    from . import spend_report
    now = now or timezone.now()
    cards = {}
    staff_cache = {}        # one staff read per organisation, shared by the payment-run and credit cards
    org = _org(admin)
    reviews = staff_tables.in_reviewers(admin)
    if org is not None:
        scope = application_scope(org)
        clocks = review_clocks(None if org is spend_report.ALL_ORGS else org)
        if staff_tables.in_admins(admin) and b40_scope == 'all':
            _application_cards(cards, scope, now, clocks, org)
        if reviews and admin.has_perm('review'):
            _review_cards(cards, scope, admin, now, clocks, org)
        if reviews and admin.has_perm('qc'):
            _qc_card(cards, scope, admin, now)
    if surface_gates.may_read_sponsors(admin):
        cards['sponsors_to_vet'] = {'count': pending_sponsor_count()}
    if surface_gates.may_read_invitations(admin):     # TD-504 (A1.10a): the Invitations page's own door
        cards['invitations'] = {'count': _invitations(admin)}
    if payments_chain.may_read(admin):
        cards['payment_runs'] = {'count': _payment_runs(admin, staff_cache)}
    if credit_steps.checks_credits(admin):
        cards['wallet_credits'] = {'count': _wallet_credits(admin, staff_cache)}
    if award_withdrawal_chain.holds_decide_seat(admin):     # the seat incl. read scope 'all'
        # A1.13b: the award withdrawals waiting for THIS checker (web link /admin/scholarship?withdrawal=pending).
        cards['award_withdrawals'] = {'count': award_withdrawal_chain.waiting_for(admin, now)}
    if surface_gates.requests_live() and surface_gates.requests_role(admin):
        cards['requests'] = {'count': _requests(admin)}
    if mentor_desk.mentor_of(admin) is not None:
        _mentor_cards(cards, admin)
    return [{'key': key, **card} for key, card in cards.items()]
