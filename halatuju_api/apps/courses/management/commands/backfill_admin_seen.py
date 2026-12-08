"""Seed `first_seen_at` / `last_seen_at` from Supabase's own `last_sign_in_at`, once.

Staff sign-in has only been recorded since 2026-08-03. Without this, the day the Invitations page
ships every colleague of a year reads "never signed in" beside the genuine cases — and a screen
that cries wolf on its first day is never trusted again.

⚠ **A COMMAND, NEVER A MIGRATION.** It makes one HTTP call per admin against Supabase; a migration
that reaches the network cannot be re-run, cannot be rolled back, and fails a deploy for a reason
that has nothing to do with schema.

⚠ **IT SEEDS BOTH COLUMNS FROM ONE FACT, AND THAT IS AN APPROXIMATION.** Supabase records
`last_sign_in_at` only — there is no first. So `first_seen_at` is seeded to the same instant, which
is right for the question being asked ("did they ever arrive?") and wrong as a date ("when did they
first arrive?"). It is a floor: the true first sign-in is that date or earlier. Never presented as
precise, and never overwritten once the live stamp starts recording real visits.

⚠ **SILENCE IS NOT ABSENCE.** An admin with no Supabase user (a Google or already-registered
invitee who has never signed in, so `supabase_user_id` is NULL) is skipped and stays NULL, which
reads as "not recorded" — the honest answer. Do not let a later change turn that into "never".

⚠ **A SIGN-IN BEFORE THE INVITATION IS NOT A STAFF SIGN-IN** (S6b A-fix, owner 8 Dec 2026). The login pool
is shared with students and sponsors, so a stamp earlier than the row or its newest open staff invitation
is skipped and counted ("sign-in before invitation"): see `signed_in_before_invitation`.

    python manage.py backfill_admin_seen              # report only
    python manage.py backfill_admin_seen --apply
"""
import datetime

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.courses.models import PartnerAdmin


def signed_in_before_invitation(admin, stamp, invitation):
    """True when ``stamp`` is earlier than the row's own ``created_at`` or than ``invitation``'s (the row's
    newest open staff invitation, or None). Pure: reads only what it is given.

    S6b A-fix (owner, 8 Dec 2026): students, sponsors and staff share ONE Supabase login pool by email, and an
    invite to an address that already has a login reuses it (`staff_reinvite`). So `last_sign_in_at` may be a
    sign-in to ANOTHER app made before this person was ever invited; it is no staff sign-in, and passing it to
    `arrive` would stamp them signed in at that old date, accept the invitation and JOIN its role (expiry judged
    at the old date too, so even a run-out invitation would join). Such a row is skipped: it stays an invitee,
    and its real first staff sign-in goes through the live `arrive` (`AdminRoleView`) and joins then."""
    if timezone.is_naive(stamp):
        stamp = timezone.make_aware(stamp, datetime.timezone.utc)
    marks = [admin.created_at, invitation.created_at if invitation is not None else None]
    return any(mark is not None and stamp < mark for mark in marks)


def _newest_open_staff_invitation(admin):
    """The row's newest open staff invitation, read directly: `joinable_invitation`'s row WITHOUT its expiry
    test, which judges at the stamp and so would hide an invitation that had run out by then (the A-fix pin).
    Through the reverse relation, not the scholarship model (the courses -> scholarship import budget)."""
    return admin.invitations.filter(audience='staff', accepted_at__isnull=True,
                                    revoked_at__isnull=True).order_by('-created_at').first()


def _plan(admin, now):
    """``(invitation id or None, roles)`` that `invitations.arrive` would accept and join for ``admin`` at
    ``now`` — the STAMP --apply passes it (S6b review R2), asked through `arrive`'s own choice
    (`staff_activity_hook.joinable`: the newest open staff invitation; an expired one joins nothing)."""
    from apps.courses import staff_activity_hook, staff_membership, staff_tables
    inv = staff_activity_hook.joinable(admin, now=now)
    if inv is None:
        return None, []
    if admin.is_member:                              # a bare invitee (`staff_tables.BARE_ROLE`)
        role = staff_membership.OF_LABEL.get(inv.role) if staff_tables.joins_at_sign_in(inv.role) else None
        return inv.pk, [role] if role else []
    return inv.pk, sorted(staff_membership.seat_roles(staff_tables.seated(admin)))


class Command(BaseCommand):
    help = "Seed staff first/last-seen from Supabase's last_sign_in_at (one-off)."

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')

    def handle(self, *args, **o):
        url = (getattr(settings, 'SUPABASE_URL', '') or '').rstrip('/')
        key = getattr(settings, 'SUPABASE_SERVICE_ROLE_KEY', '') or ''
        if not (url and key):
            self.stdout.write('Supabase is not configured here — nothing to read. No changes.')
            return

        import requests as http
        from django.utils.dateparse import parse_datetime

        from apps.courses.staff_activity_hook import arrive   # the first sign-in's one door (S6b)

        headers = {'apikey': key, 'Authorization': f'Bearer {key}'}
        waiting = PartnerAdmin.objects.filter(
            supabase_user_id__isnull=False, first_seen_at__isnull=True, archived_at__isnull=True)
        rows = waiting.filter(is_active=True).order_by('id')   # S6b fix A6: a revoked row never arrives
        revoked = list(waiting.filter(is_active=False).order_by('id').values_list('id', flat=True))

        seeded = skipped_no_signin = before_invitation = failed = 0
        for a in rows:
            try:
                r = http.get(f'{url}/auth/v1/admin/users/{a.supabase_user_id}',
                             headers=headers, timeout=30)
            except Exception as e:                      # noqa: BLE001
                self.stdout.write(f'  ! partner admin #{a.id}: {type(e).__name__}')
                failed += 1
                continue
            if r.status_code != 200:
                self.stdout.write(f'  ! partner admin #{a.id}: HTTP {r.status_code}')
                failed += 1
                continue
            stamp = parse_datetime(((r.json() or {}).get('last_sign_in_at') or '') or '')
            if not stamp:
                # Provisioned but never signed in — genuinely nothing to record.
                skipped_no_signin += 1
                continue
            # S6b A-fix: ONE rule for the report and --apply, so they never disagree. Not stamped, nothing
            # accepted or joined; not a failure (ids only, as TD-842 asks).
            if signed_in_before_invitation(a, stamp, _newest_open_staff_invitation(a)):
                self.stdout.write(f'  partner admin #{a.id}: sign-in before invitation')
                before_invitation += 1
                continue
            if not o['apply']:
                # S6b fix A6: what `arrive` would accept and join (ids and roles only, never a name).
                inv_id, roles = _plan(a, stamp)   # R2: at the stamp, the `now` --apply's `arrive` uses
                self.stdout.write(f'  partner admin #{a.id}: {stamp.isoformat()} · invitation '
                                  f'{inv_id or "none"} · joins {", ".join(roles) or "nothing"}')
                seeded += 1
                continue
            # S6b, owner Q3 (any sign of use counts as signed in): the stamp IS a first sign-in, so it goes
            # through `invitations.arrive` at the stamp, as `AdminRoleView` does (first-seen conditional on
            # still being NULL, the open invitation accepted, its role joined), in one transaction. A failure
            # writes nothing and is counted unreadable; only a True arrival counts as seeded (fix A6).
            try:
                with transaction.atomic():
                    first = arrive(a, now=stamp)
                    if first:
                        PartnerAdmin.objects.filter(pk=a.pk).update(last_seen_at=stamp)
                        a.last_seen_at = stamp
            except Exception as e:                      # counted unreadable; `arrive` wrote nothing
                self.stdout.write(f'  ! partner admin #{a.id}: {type(e).__name__}')
                failed += 1
                continue
            if first:
                seeded += 1
                self.stdout.write(f'  partner admin #{a.id}: {stamp.isoformat()}')

        never = PartnerAdmin.objects.filter(supabase_user_id__isnull=True).count()
        self.stdout.write('')
        self.stdout.write(f'seeded {seeded} · provisioned but never signed in {skipped_no_signin} '
                          f'· unreadable {failed} · no Supabase account at all {never}')
        self.stdout.write(f'sign-in before invitation: {before_invitation} (left as invitees; they join on '
                          f'their own first staff sign-in)')
        self.stdout.write('revoked, never stamped (Restore first): ' + (', '.join(f'#{i}' for i in revoked) or 'none'))
        if not o['apply']:
            self.stdout.write('Report only — re-run with --apply to write.')
