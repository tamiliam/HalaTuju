"""ACCESS-BY-SWITCHES S6a-2 (6 Dec 2026): the stored role membership is written BESIDE the derived tables.

Brief `docs/plans/2026-12-06-s6-membership-brief.md` (S6a). `staff_membership.derived_roles` is today's
derived rule; every writer that can move a derived table calls `sync` inside its own transaction, so the
open `TeamRoleMembership` rows say what the rule says. An archive closes every row, an erase deletes them
(the member FK is PROTECT), and a revoke (suspend) closes nothing. Nothing READS these rows yet.
"""
from unittest.mock import patch

from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses.models import PartnerAdmin
from apps.courses.models_staff import TeamRoleMembership
from apps.courses.tests.test_m1a_archive_restore import ARCHIVE, SUPABASE, _Base, _reviewed, no_group
from apps.scholarship import invitations, staff_permissions_admin, staff_tables_admin
from apps.scholarship.tests.factories import authed_client, make_admin


def _signed(role, org, **kw):
    return make_admin(role, owning_org=org, first_seen_at=timezone.now(), **kw)


def _rows(admin):
    return TeamRoleMembership.objects.filter(partner_admin=admin)


class DerivedRolesTest(_Base):
    def test_nobody_outside_the_team_has_a_role(self):
        self.assertEqual(sm.derived_roles(None), set())
        self.assertEqual(sm.derived_roles(self.super), set())
        never = make_admin('reviewer', owning_org=self.org)          # an invitee is not a member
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
    def test_sync_opens_then_closes_with_who(self):
        t = _signed('reviewer', self.org)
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
        t = _signed('admin', self.org)
        sm.sync(t, by=object())
        self.assertIsNone(_rows(t).get().joined_by_id)

    def test_close_all_and_erase_history(self):
        t = _signed('reviewer', self.org)
        sm.sync(t)
        self.assertEqual(sm.close_all(t, self.lead), 1)
        self.assertEqual(_rows(t).get().left_by_id, self.lead.pk)
        with self.assertRaises(ProtectedError):                        # PROTECT: only an erase removes rows
            PartnerAdmin.objects.get(pk=t.pk).delete()
        self.assertEqual(sm.erase_history(t), 1)
        PartnerAdmin.objects.get(pk=t.pk).delete()


class WritersSyncTest(_Base):
    """Each writer leaves stored == derived."""

    def assertInStep(self, t):
        t.refresh_from_db()
        self.assertEqual(sm.open_roles(t), sm.derived_roles(t))

    def test_add_to_admins_opens_the_admin_row(self):
        t = _signed('reviewer', self.org)
        sm.sync(t)
        staff_tables_admin.change(t.pk, 'admins', 'add', by=self.lead)
        self.assertInStep(t)
        self.assertEqual(_rows(t).get(role=sm.ADMIN).joined_by_id, self.lead.pk)

    def test_the_permission_editor_opens_the_reviewer_row(self):
        t = _signed('admin', self.org)
        sm.sync(t)
        keys = [*staff_permissions_admin.held_set(t), 'review']
        staff_permissions_admin.change_permissions(t.pk, keys, by=self.lead)
        self.assertInStep(t)
        self.assertIn(sm.REVIEWER, sm.open_roles(t))


@override_settings(**SUPABASE)
class DoorsTest(_Base):
    def test_revoke_and_restore_close_nothing(self):
        t = _signed('reviewer', self.org)
        sm.sync(t)
        client = authed_client(self.lead)
        for action in ('revoke', 'restore'):
            r = client.patch(f'/api/v1/admin/admins/{t.pk}/revoke/', {'action': action}, format='json')
            self.assertEqual(r.status_code, 200, r.content[:200])
            self.assertEqual(sm.open_roles(t), {sm.REVIEWER})

    def test_an_archive_closes_every_row(self):
        t = _signed('reviewer', self.org)
        sm.sync(t)
        _reviewed(no_group(t))                         # a direct update, so the row is still open here
        self.assertEqual(self.delete(self.lead, t, ARCHIVE).status_code, 200)
        row = _rows(t).get()
        self.assertIsNotNone(row.left_at)
        self.assertEqual(row.left_by_id, self.lead.pk)

    def test_an_erase_takes_the_rows_and_the_person(self):
        t = _signed('reviewer', self.org)
        sm.sync(t)
        no_group(t)
        r = self.delete(self.lead, t)
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertFalse(PartnerAdmin.objects.filter(pk=t.pk).exists())
        self.assertFalse(_rows(t).exists())

    def test_the_first_sign_in_opens_the_rows(self):
        t = make_admin('reviewer', owning_org=self.org)
        inv = invitations.create_or_refresh(audience='staff', email=t.email, name=t.name, role='reviewer',
                                            organisation=self.org, invited_by=self.lead, partner_admin=t,
                                            credential_issued=True)
        self.assertEqual(sm.open_roles(t), set())
        r = authed_client(t).get('/api/v1/admin/role/')
        self.assertEqual(r.status_code, 200, r.content[:200])
        row = _rows(t).get()
        # S6b: the join names the inviter (`staff_membership.join_invited`)
        self.assertEqual((row.role, row.joined_by_id, row.invitation_id), (sm.REVIEWER, self.lead.pk, inv.pk))

    def test_a_failed_join_refuses_the_sign_in_and_writes_nothing(self):
        """S6b reverses S6a's best-effort join: a failure is a retryable 503, first_seen_at stays NULL."""
        t = make_admin('reviewer', owning_org=self.org)
        from django.db import DatabaseError
        with patch('apps.courses.staff_membership.sync', side_effect=DatabaseError('down')):
            r = authed_client(t).get('/api/v1/admin/role/')
        self.assertEqual(r.status_code, 503, r.content[:200])
        self.assertEqual(sm.open_roles(t), set())
        self.assertIsNone(PartnerAdmin.objects.get(pk=t.pk).first_seen_at)
