"""ACCESS-BY-SWITCHES S6a (6 Dec 2026): the STORED role membership equals the DERIVED tables, for every row.

S6a is a dual write: nothing reads `team_role_memberships` yet, and S6b turns the readers to it. So for every
fixture person (`test_s6a_d1_seed.make_d1_people`) the open rows (`staff_membership.open_roles`) must equal
today's derived rule (`staff_membership.derived_roles`) after D1, and again after each writer that can move a
table: Team -> Admins / Reviewers Add and Remove, the permission editor, a role change, a revoke and its
restore, an archive, a re-invite that restores an archived person, and a first sign-in.
"""
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses.models import PartnerAdmin
from apps.courses.tests.test_m1a_archive_restore import ARCHIVE, SUPABASE, ArchiveCase, no_group, reviewed
from apps.scholarship import staff_lifecycle, staff_permissions_admin, staff_tables_admin
from apps.scholarship.tests.factories import authed_client, make_admin
from apps.scholarship.tests.test_s6a_d1_seed import make_d1_people, run_d1


@override_settings(**SUPABASE)
class MembershipDriftTest(ArchiveCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.people = make_d1_people(cls.org)

    def setUp(self):
        run_d1()

    def assertNoDrift(self):
        for a in PartnerAdmin.objects.all():
            with self.subTest(pk=a.pk, role=a.role):
                self.assertEqual(sm.open_roles(a), sm.derived_roles(a))

    def person(self, name):
        return PartnerAdmin.objects.get(pk=self.people[name].pk)

    def test_after_d1(self):
        self.assertNoDrift()

    def test_after_the_table_add_and_remove(self):
        t = self.person('reviewer_null')
        for table, action in (('admins', 'add'), ('reviewers', 'remove'), ('reviewers', 'add'),
                              ('admins', 'remove')):
            with self.subTest(table=table, action=action):
                staff_tables_admin.change(t.pk, table, action, by=self.lead)
                self.assertNoDrift()
        for action in ('add', 'remove'):                 # the lead tier: Reviewers only, by a super
            with self.subTest(lead_tier=action):
                staff_tables_admin.change(self.people['org_admin_stored'].pk, 'reviewers', action, by=self.super)
                self.assertNoDrift()

    def test_after_the_permission_editor(self):
        t = self.person('admin_stored')
        staff_permissions_admin.change_permissions(t.pk, [*staff_permissions_admin.held_set(t), 'review'],
                                                   by=self.lead)
        self.assertNoDrift()

    def test_after_a_role_change(self):
        # Only the switches OUT of the retired labels are still open (T2: `label_retired`).
        for name, new_role in (('qc_null', 'reviewer'), ('finance_null', 'admin'), ('finance_stored', 'admin')):
            with self.subTest(name=name, to=new_role):
                staff_lifecycle.change_role(self.person(name).pk, new_role, by=self.lead)
                self.assertNoDrift()

    def test_after_a_revoke_and_a_restore(self):
        t = self.person('reviewer_null')
        client = authed_client(self.lead)
        for action in ('revoke', 'restore'):
            r = client.patch(f'/api/v1/admin/admins/{t.pk}/revoke/', {'action': action}, format='json')
            self.assertEqual(r.status_code, 200, r.content[:200])
            self.assertNoDrift()

    def test_after_an_archive_and_the_re_invite_that_restores(self):
        t = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(), permissions=['review'])
        run_d1()
        reviewed(no_group(t))
        self.assertEqual(self.delete(self.lead, t, ARCHIVE).status_code, 200)
        self.assertNoDrift()
        r = self.invite(self.lead, PartnerAdmin.objects.get(pk=t.pk).email)
        self.assertEqual(r.status_code, 201, r.content[:200])
        self.assertNoDrift()

    def test_after_a_first_sign_in(self):
        t = self.person('reviewer_null_never_signed_in')
        with patch('apps.courses.supabase_admin.read_auth_user', return_value=None):
            r = authed_client(t).get('/api/v1/admin/role/')
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertEqual(sm.open_roles(self.person('reviewer_null_never_signed_in')), {sm.REVIEWER})
        self.assertNoDrift()
