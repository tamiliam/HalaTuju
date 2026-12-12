"""Verdict-completion SLA nudges (TD-131).

Run frequently (e.g. daily) via the internal cron endpoint job 'review-nudges'. For every
assigned application with no recorded verdict yet, OR one reopened and sent back (TD-783: its
clock starts at ``decision_reopened_at``; ``reopen`` clears the stamps below), the verdict is due at
``review_sla.clock_start + review_sla_days`` (``assigned_at``, or the later reopen) — per the application's OWNING ORGANISATION via
``org_config`` (Org Config Sprint C; blank org config = the platform's REVIEW_* settings). We:

  • nudge the assigned reviewer review_nudge_soon_days before the due date (approaching),
  • nudge them again once it's overdue (at/after the due date),
  • escalate review_escalate_grace_days after the due date to the application's OWNING
    ORGANISATION admin(s) + the assigned reviewer — NOT platform super-admins. A super is the
    platform owner, not an operator inside a tenant org; escalating a tenant's review SLA to the
    org's own org_admin(s) keeps the operation inside the organisation. If an org has no active
    org_admin on record, fall back to ADMIN_NOTIFY_EMAIL (a monitored platform mailbox), never a
    super fan-out.

Idempotent: each of the three fires at most once, gated on per-application stamps
(review_nudged_soon_at / review_nudged_overdue_at / review_escalated_at), which assign_reviewer
resets on every (re)assignment. A recorded verdict (verdict_decided_at) drops the application
from the population, unless it was reopened and is the reviewer's turn again (``NUDGEABLE``).

A holder who can no longer review (archived, suspended, out of Reviewers: ``holder_can_review``,
TD-613) gets NO reminder and is not in the escalation list, but the stamps are still set, so the
case is not re-tried daily; the escalation to the org's admin(s) still goes out, as the signal
that the case needs a new holder. Inert unless REVIEW_NUDGES_ENABLED. Best-effort emails.
"""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.scholarship import emails, review_sla, usage
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.pool import pool_ref
from apps.scholarship.services.assignment import holder_can_review

# Statuses where a verdict is no longer expected (terminal / already-decided).
# ⚠ THE LIST ITSELF NOW LIVES IN `review_sla`, and this is a re-export, not a copy. The
# Programme Overview bands the very cases this sweep emails about, so the two must read one
# definition — a second literal here is how the screen and the inbox start disagreeing.
_TERMINAL = review_sla.TERMINAL


def due_stamps(app, org_clocks, now):
    """Which of the three reminders this sweep owes ``app`` right now: a subset of
    ('soon', 'overdue', 'escalated'), plus the due instant. Pure (no writes, no email), so the
    ops probe can count what a sweep WOULD send with the sweep's own rule."""
    _sla_days, soon_days, grace_days = org_clocks
    due = review_sla.review_due(app.assigned_at, clocks=org_clocks,
                                reopened_at=app.decision_reopened_at)
    owed = []
    if app.review_nudged_soon_at is None and (due - timedelta(days=soon_days)) <= now < due:
        owed.append('soon')
    if app.review_nudged_overdue_at is None and now >= due:
        owed.append('overdue')
    if app.review_escalated_at is None and now >= due + timedelta(days=grace_days):
        owed.append('escalated')
    return owed, due


class Command(BaseCommand):
    help = 'Nudge reviewers on verdicts due/overdue and escalate to super-admins (idempotent).'

    def handle(self, *args, **options):
        if not getattr(settings, 'REVIEW_NUDGES_ENABLED', False):
            self.stdout.write('REVIEW_NUDGES_ENABLED is off — no review nudges sent.')
            return
        now = timezone.now()

        qs = (ScholarshipApplication.objects
              .filter(review_sla.NUDGEABLE)
              .select_related('profile', 'assigned_to', 'owning_organisation'))

        org_admin_cache = {}  # org_id -> [email, ...] (org_admins are stable across the sweep)

        # The three clocks are per-ORGANISATION now (Org Config Sprint C): every date below is
        # computed per application from its owning organisation. Cached per org id, like
        # org_admin_cache — the config rows are stable across one sweep.
        org_days_cache = {}   # org_id (None ok) -> (sla_days, soon_days, grace_days)

        def review_days_for(app):
            org = app.owning_organisation
            org_id = app.owning_organisation_id
            if org_id not in org_days_cache:
                org_days_cache[org_id] = review_sla.clocks(org)
            return org_days_cache[org_id]

        def escalation_recipients(app, reviewer_email):
            """The org's own admin(s) + the assigned reviewer — never platform super-admins."""
            org_id = app.owning_organisation_id
            if org_id not in org_admin_cache:
                org_admin_cache[org_id] = [
                    e for e in PartnerAdmin.objects
                    .filter(owning_organisation_id=org_id, role='org_admin', is_active=True)
                    .values_list('email', flat=True) if e] if org_id else []
            recipients = list(org_admin_cache[org_id])
            if reviewer_email and reviewer_email not in recipients:
                recipients.append(reviewer_email)
            if not org_admin_cache[org_id]:
                # No org_admin on record → a monitored platform mailbox, never a super fan-out.
                fallback = getattr(settings, 'ADMIN_NOTIFY_EMAIL', '')
                if fallback and fallback not in recipients:
                    recipients.append(fallback)
            return recipients

        can_review_cache = {}   # assigned_to_id -> holder_can_review (one lookup per holder per sweep)

        def holder_email(reviewer):
            """The reviewer's address, or '' when they cannot work the case (TD-613)."""
            if not reviewer:
                return ''
            if reviewer.pk not in can_review_cache:
                can_review_cache[reviewer.pk] = holder_can_review(reviewer)
            return getattr(reviewer, 'email', '') if can_review_cache[reviewer.pk] else ''

        soon, overdue, escalated = [], [], []
        for app in qs:
            # Bill every email this iteration sends to the application's OWNING ORGANISATION.
            # A cron has no request context, so without this the meter records org-NULL and the
            # tenant is under-charged. usage_context never raises and is display-free.
            with usage.usage_context(application=app):
                org_clocks = review_days_for(app)
                # ⚠ ONE arithmetic, in `due_stamps` / `review_sla` — the cached per-org clocks ride
                # along so this sweep still reads `org_config` once per organisation, not per row.
                owed, due = due_stamps(app, org_clocks, now)
                ref = pool_ref(app.id)
                applicant_name = getattr(app.profile, 'name', '') if app.profile else ''
                # TD-249: `due` is an aware UTC instant — the reviewer reads a MALAYSIAN date,
                # the same one the Programme Overview shows (`programme_overview._local_date`).
                due_by = timezone.localtime(due).date().strftime('%d %b %Y')
                reviewer = app.assigned_to
                # TD-613: a holder who cannot work the case is never mailed (stamps still set below).
                reviewer_name = getattr(reviewer, 'name', '') if reviewer else ''
                updates = []

                # Approaching — only before the due date.
                if 'soon' in owed:
                    if holder_email(reviewer):
                        emails.send_reviewer_verdict_due_email(
                            holder_email(reviewer), reviewer_name=reviewer_name,
                            applicant_name=applicant_name,
                            ref=ref, due_by=due_by, overdue=False,
                            org=app.owning_organisation_id)
                    app.review_nudged_soon_at = now
                    updates.append('review_nudged_soon_at')
                    soon.append(app.id)

                # Overdue — at/after the due date.
                if 'overdue' in owed:
                    if holder_email(reviewer):
                        emails.send_reviewer_verdict_due_email(
                            holder_email(reviewer), reviewer_name=reviewer_name,
                            applicant_name=applicant_name,
                            ref=ref, due_by=due_by, overdue=True,
                            org=app.owning_organisation_id)
                    app.review_nudged_overdue_at = now
                    updates.append('review_nudged_overdue_at')
                    overdue.append(app.id)

                # Escalation — grace days after the due date, to the org's own admin(s) + reviewer.
                if 'escalated' in owed:
                    for to_email in escalation_recipients(app, holder_email(reviewer)):
                        emails.send_verdict_escalation_email(
                            to_email, applicant_name=applicant_name, ref=ref,
                            reviewer_name=reviewer_name, due_by=due_by)
                    app.review_escalated_at = now
                    updates.append('review_escalated_at')
                    escalated.append(app.id)

                if updates:
                    app.save(update_fields=updates)

        self.stdout.write(
            f'Review nudges sent. soon={soon} overdue={overdue} escalated={escalated} '
            f'(escalations go to each application\'s org_admin(s) + reviewer)')
