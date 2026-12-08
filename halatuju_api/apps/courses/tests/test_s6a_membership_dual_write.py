"""ACCESS-BY-SWITCHES S6a-2, rewritten for S6b (6 Dec 2026): the stored role membership and its writers.

Brief `docs/plans/2026-12-06-s6-membership-brief.md`. S6a wrote the rows BESIDE the derived tables (every
writer called `sync`). S6b (owner, 6 Dec: Invite > Sign-in > Membership > Role) makes the tables READ them,
so the writers JOIN and LEAVE explicitly: Add joins, Remove leaves, the permission editor moves no
membership (owner Q8), the first sign-in joins the invited role. `derived_roles` / `sync` stay for the D1
seed only. An archive closes every row, an erase deletes them (the member FK is PROTECT), and a revoke
(suspend) closes nothing.
"""
import datetime
from unittest.mock import patch

from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses.models import PartnerAdmin
from apps.courses.models_staff import TeamRoleMembership
from apps.courses.tests.test_m1a_archive_restore import ARCHIVE, SUPABASE, _Base, _reviewed, no_group
from apps.scholarship import invitations, staff_permissions_admin, staff_tables_admin
from apps.scholarship.tests.factories import authed_client, make_admin, unjoined


def _signed(role, org, **kw):
    return make_admin(role, owning_org=org, first_seen_at=timezone.now(), **kw)


def _rows(admin):
    return TeamRoleMembership.objects.filter(partner_admin=admin)


def _unseeded(role, org, **kw):
    """A signed-in row with NO membership yet: the shape the D1 seed (`sync`) starts from."""
    with unjoined():
        return _signed(role, org, **kw)


class DerivedRolesTest(_Base):
    def test_nobody_outside_the_team_has_a_role(self):
        self.assertEqual(sm.derived_roles(None), set())
        self.assertEqual(sm.derived_roles(self.super), set())
        never = make_admin('reviewer', owning_org=self.org, first_seen_at=None)          # an invitee is not a member
        self.assertEqual(sm.derived_roles(never), set())
        gone = _signed('reviewer', self.org, archived_at=timezone.now())
        self.assertEqual(sm.derived_roles(gone), set())

    def test_the_tables_as_derived_today(self):
        self.assertEqual(sm.derived_roles(_signed('reviewer', self.org)), {sm.REVIEWER})
        self.assertEqual(sm.derived_roles(_signed('admin', self.org)), {sm.ADMIN})
        lead = _signed('org_admin', self.org)
        self.assertIn(sm.ORG_ADMIN, sm.derived_roles(lead))
        self.assertNotIn(sm.ADMIN, sm.derived_roles(lead))           # the lead tier is not on Admins

    def test_a_suspended_person_keeps_their_roles(self):
        """`seated` reads a suspended person as a Restore gives them back: a revoke never leaves a role."""
        self.assertEqual(sm.derived_roles(_signed('reviewer', self.org, is_active=False)), {sm.REVIEWER})


class SyncTest(_Base):
    """`sync` is the D1 seed's writer since S6b (no product writer calls it)."""

    def test_sync_opens_then_closes_with_who(self):
        t = _unseeded('reviewer', self.org)
        self.assertEqual(sm.sync(t, by=self.lead), ([sm.REVIEWER], []))
        row = _rows(t).get()
        self.assertEqual((row.role, row.joined_by_id, row.left_at), (sm.REVIEWER, self.lead.pk, None))
        self.assertEqual(sm.sync(t, by=self.lead), ([], []))          # idempotent
        PartnerAdmin.objects.filter(pk=t.pk).update(role=PartnerAdmin.MEMBER_ROLE, permissions=None)
        t.refresh_from_db()
        self.assertEqual(sm.sync(t, by=self.lead), ([], [sm.REVIEWER]))
        row.refresh_from_db()
        self.assertIsNotNone(row.left_at)
        self.assertEqual(row.left_by_id, self.lead.pk)
        self.assertEqual(sm.open_roles(t), set())

    def test_a_stand_in_actor_is_stored_as_nobody(self):
        t = _unseeded('admin', self.org)
        sm.sync(t, by=object())
        self.assertIsNone(_rows(t).get().joined_by_id)

    def test_close_all_and_erase_history(self):
        t = _unseeded('reviewer', self.org)
        sm.sync(t)
        self.assertEqual(sm.close_all(t, self.lead), 1)
        self.assertEqual(_rows(t).get().left_by_id, self.lead.pk)
        with self.assertRaises(ProtectedError):                        # PROTECT: only an erase removes rows
            PartnerAdmin.objects.get(pk=t.pk).delete()
        self.assertEqual(sm.erase_history(t), 1)
        PartnerAdmin.objects.get(pk=t.pk).delete()


class WritersJoinLeaveTest(_Base):
    """S6b: each writer JOINS or LEAVES explicitly (was: each writer synced stored to derived)."""

    def test_add_joins_and_remove_leaves_with_who(self):
        t = _signed('reviewer', self.org)
        self.assertEqual(sm.open_roles(t), {sm.REVIEWER})
        staff_tables_admin.change(t.pk, 'admins', 'add', by=self.lead)
        self.assertEqual(sm.open_roles(t), {sm.ADMIN, sm.REVIEWER})
        self.assertEqual(_rows(t).get(role=sm.ADMIN).joined_by_id, self.lead.pk)
        staff_tables_admin.change(t.pk, 'reviewers', 'remove', by=self.lead)
        self.assertEqual(sm.open_roles(t), {sm.ADMIN})
        left = _rows(t).get(role=sm.REVIEWER)                         # kept as history
        self.assertEqual((left.left_by_id, left.left_at is not None), (self.lead.pk, True))

    def test_the_permission_editor_moves_no_membership(self):
        """S6b (owner Q8): a switch never places anyone in a role (was: giving `review` opened the
        Reviewer row). To make an Admin a Reviewer, someone adds them to Reviewers."""
        t = _signed('admin', self.org)
        keys = [*staff_permissions_admin.held_set(t), 'review']
        staff_permissions_admin.change_permissions(t.pk, keys, by=self.lead)
        t.refresh_from_db()
        self.assertIn('review', t.permissions)
        self.assertEqual(sm.open_roles(t), {sm.ADMIN})
        self.assertEqual(_rows(t).count(), 1)


@override_settings(**SUPABASE)
class DoorsTest(_Base):
    def test_revoke_and_restore_close_nothing(self):
        t = _signed('reviewer', self.org)
        client = authed_client(self.lead)
        for action in ('revoke', 'restore'):
            r = client.patch(f'/api/v1/admin/admins/{t.pk}/revoke/', {'action': action}, format='json')
            self.assertEqual(r.status_code, 200, r.content[:200])
            self.assertEqual(sm.open_roles(t), {sm.REVIEWER})

    def test_an_archive_closes_every_row(self):
        """S6b: Delete is allowed only from "No group", so the rows an archive still finds open are the ones
        no Remove can close: an organisation admin's own (their Admins seat is theirs by role)."""
        _signed('org_admin', self.org)                 # another counted org admin (`is_sole_org_admin`)
        t = _signed('org_admin', self.org)
        self.assertEqual(sm.open_roles(t), {sm.ORG_ADMIN})
        _reviewed(t)
        r = self.delete(self.super, t, ARCHIVE)
        self.assertEqual(r.status_code, 200, r.content[:200])
        row = _rows(t).get()
        self.assertIsNotNone(row.left_at)
        self.assertEqual(row.left_by_id, self.super.pk)

    def test_an_erase_takes_the_rows_and_the_person(self):
        t = _signed('reviewer', self.org)
        no_group(t)                                    # S6b: the Removes LEAVE; the closed row is history
        self.assertTrue(_rows(t).exists())
        r = self.delete(self.lead, t)
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertFalse(PartnerAdmin.objects.filter(pk=t.pk).exists())
        self.assertFalse(_rows(t).exists())

    def _bare_invitee(self):
        """S6b: an invite writes a BARE account (`member`, no key, no row); the Invitation holds the role."""
        t = make_admin(PartnerAdmin.MEMBER_ROLE, owning_org=self.org, permissions=[], first_seen_at=None)
        inv = invitations.create_or_refresh(audience='staff', email=t.email, name=t.name, role='reviewer',
                                            organisation=self.org, invited_by=self.lead, partner_admin=t,
                                            credential_issued=True)
        self.assertEqual(sm.open_roles(t), set())
        return t, inv

    def test_the_first_sign_in_opens_the_rows(self):
        t, inv = self._bare_invitee()
        r = authed_client(t).get('/api/v1/admin/role/')
        self.assertEqual(r.status_code, 200, r.content[:200])
        row = _rows(t).get()
        # S6b: the join names the inviter and the invitation (`staff_membership.join_invited`)
        self.assertEqual((row.role, row.joined_by_id, row.invitation_id), (sm.REVIEWER, self.lead.pk, inv.pk))
        self.assertEqual(PartnerAdmin.objects.get(pk=t.pk).role, 'reviewer')

    def test_a_failed_join_refuses_the_sign_in_and_writes_nothing(self):
        """S6b reverses S6a's best-effort join: a failure is a retryable 503 (`sign_in_retry`); the
        first-seen stamp, the acceptance and the role label roll back with it."""
        t, inv = self._bare_invitee()
        from django.db import DatabaseError
        with patch('apps.courses.staff_membership.join', side_effect=DatabaseError('down')):
            r = authed_client(t).get('/api/v1/admin/role/')
        self.assertEqual((r.status_code, r.json()['code']), (503, 'sign_in_retry'))
        self.assertEqual(sm.open_roles(t), set())
        fresh = PartnerAdmin.objects.get(pk=t.pk)
        self.assertEqual((fresh.first_seen_at, fresh.role), (None, PartnerAdmin.MEMBER_ROLE))
        inv.refresh_from_db()
        self.assertIsNone(inv.accepted_at)


def _invited(test):
    """S6b: a bare invitee (`member`, no key, no row) whose open staff Invitation intends Reviewer."""
    t = make_admin(PartnerAdmin.MEMBER_ROLE, owning_org=test.org, permissions=[], first_seen_at=None)
    inv = invitations.create_or_refresh(audience='staff', email=t.email, name=t.name, role='reviewer',
                                        organisation=test.org, invited_by=test.lead, partner_admin=t,
                                        credential_issued=True)
    return t, inv


class BookkeepingFailsTheWholeArrivalTest(_Base):
    """S6a review F3 (a failure in the invitation bookkeeping must never leave a signed-in person with no
    role row), rewritten for S6b: S6a answered it with a ``finally`` around the join; S6b's `arrive` runs
    the first-seen stamp, the acceptance (``strict``) and the join in ONE transaction, so the failure rolls
    the stamp back too, the sign-in is refused with a retryable 503 and the next try joins."""

    def _refused_then_joined(self, t, inv, fault):
        with fault:
            r = authed_client(t).get('/api/v1/admin/role/')
        self.assertEqual((r.status_code, r.json()['code']), (503, 'sign_in_retry'))
        fresh = PartnerAdmin.objects.get(pk=t.pk)
        self.assertEqual((fresh.first_seen_at, fresh.role, sm.open_roles(t)), (None, PartnerAdmin.MEMBER_ROLE, set()))
        r = authed_client(t).get('/api/v1/admin/role/')   # the retry
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertEqual(sm.open_roles(t), {sm.REVIEWER})
        inv.refresh_from_db()
        self.assertIsNotNone(inv.accepted_at)

    def test_closing_the_invitation_fails_so_nothing_is_written_and_the_retry_joins(self):
        t, inv = _invited(self)
        real = invitations.Invitation.objects.filter
        calls = {'n': 0}

        def flaky(*a, **kw):
            if kw.get('audience__in') is not None and not calls['n']:
                calls['n'] += 1
                raise RuntimeError('bookkeeping down')
            return real(*a, **kw)
        self._refused_then_joined(t, inv, patch.object(invitations.Invitation.objects, 'filter', side_effect=flaky))

    def test_the_activity_record_raises_so_nothing_is_written_and_the_retry_joins(self):
        t, inv = _invited(self)
        self._refused_then_joined(
            t, inv, patch.object(invitations.staff_activity, 'record', side_effect=RuntimeError('activity down')))


@override_settings(SUPABASE_URL='https://supabase.example.test', SUPABASE_SERVICE_ROLE_KEY='k')
class BackfillSeenArrivesTest(_Base):
    """S6a review F3 had `backfill_admin_seen` open the rows with its stamp (`sync`). S6b, owner Q3 (any
    sign of use counts as signed in): its stamp IS a first sign-in, so it goes through `invitations.arrive`
    at the stamp, like `AdminRoleView`: stamp, accept, join the intended role, in one transaction."""

    def _backfill(self, t, fail=None):
        from io import StringIO

        from django.core.management import call_command
        made = datetime.datetime(2025, 12, 1, tzinfo=datetime.timezone.utc)   # A-fix: before the stamp
        PartnerAdmin.objects.filter(pk=t.pk).update(supabase_user_id='00000000-0000-0000-0000-0000000000f3',
                                                    created_at=made)
        t.invitations.update(created_at=made)
        resp = patch('requests.get').start()
        self.addCleanup(patch.stopall)
        resp.return_value.status_code = 200
        resp.return_value.json.return_value = {'last_sign_in_at': '2026-01-02T03:04:05+00:00'}
        out = StringIO()
        if fail is not None:
            patch('apps.courses.staff_membership.join', side_effect=fail).start()
        call_command('backfill_admin_seen', '--apply', stdout=out)
        return out.getvalue(), PartnerAdmin.objects.get(pk=t.pk)

    def test_a_bare_invitee_joins_the_invited_role_at_the_stamp(self):
        t, inv = _invited(self)
        _, fresh = self._backfill(t)
        self.assertEqual((fresh.role, fresh.first_seen_at.isoformat(), fresh.last_seen_at.isoformat()),
                         ('reviewer', '2026-01-02T03:04:05+00:00', '2026-01-02T03:04:05+00:00'))
        row = _rows(t).get()
        self.assertEqual((row.role, row.joined_by_id, row.invitation_id), (sm.REVIEWER, self.lead.pk, inv.pk))
        inv.refresh_from_db()
        self.assertIsNotNone(inv.accepted_at)

    def test_a_pre_s6b_labelled_row_keeps_its_place(self):
        """Q3: a labelled row from before S6b, never stamped, joins the role its label gave it (D1's rule)."""
        t = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        self._backfill(t)
        self.assertEqual(sm.open_roles(t), {sm.REVIEWER})

    def test_a_failed_join_writes_nothing_and_is_counted_unreadable(self):
        from django.db import DatabaseError
        t, inv = _invited(self)
        out, fresh = self._backfill(t, fail=DatabaseError('down'))
        self.assertEqual((fresh.first_seen_at, fresh.last_seen_at, fresh.role), (None, None, PartnerAdmin.MEMBER_ROLE))
        self.assertEqual(sm.open_roles(t), set())
        self.assertIn('unreadable 1', out)
