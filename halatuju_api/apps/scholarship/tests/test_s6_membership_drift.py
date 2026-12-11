"""ACCESS-BY-SWITCHES S6a (6 Dec 2026), ruled again for S6b: the stored role membership never DRIFTS.

S6a was a dual write, so its oracle was "the open rows equal the derived tables after every writer". S6b
(owner, 6 Dec: Invite > Sign-in > Membership > Role) turns the readers to the rows and ends that oracle on
purpose: a switch never seats anyone (Q8) and every switch off never removes anyone (Q5); only an explicit
join / leave moves a row. So here: right after D1 the open rows equal the derived rule for every D1 person
(`test_s6a_d1_seed.make_d1_people`); after each writer exactly the rows it should move move, and NOBODY
else's: Team -> Admins / Reviewers Add and Remove, the permission editor (Q8: none), a role change inside one
role (none), a revoke and its restore (R3: none), an archive (the person's rows close), the re-invite that
restores them (none: they join at sign-in), and a first sign-in (the invited role, D1's rule for a pre-S6b row).
"""
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses.models import PartnerAdmin
from apps.courses.tests.test_m1a_archive_restore import ARCHIVE, SUPABASE, ArchiveCase, no_group, reviewed
from apps.scholarship import staff_lifecycle, staff_permissions_admin, staff_tables_admin
from apps.scholarship.tests.factories import authed_client, make_admin
from apps.scholarship.tests.test_s6a_d1_seed import make_d1_people, run_d1_on_the_s6a_table as run_d1


@override_settings(**SUPABASE)
class MembershipDriftTest(ArchiveCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.people = make_d1_people(cls.org)

    def setUp(self):
        run_d1()

    def snapshot(self):
        return {a.pk: sm.open_roles(a) for a in PartnerAdmin.objects.all()}

    def assertMoved(self, before, **expected):
        """Every row's open roles are as ``before``, except the pks in ``expected`` (pk as 'p<pk>')."""
        want = {**before, **{int(k[1:]): v for k, v in expected.items()}}
        for a in PartnerAdmin.objects.all():
            with self.subTest(pk=a.pk, role=a.role):
                self.assertEqual(sm.open_roles(a), want.get(a.pk, set()))

    def person(self, name):
        return PartnerAdmin.objects.get(pk=self.people[name].pk)

    def test_after_d1(self):
        for name, p in self.people.items():
            with self.subTest(name=name):
                self.assertEqual(sm.open_roles(p), sm.derived_roles(p))

    def test_after_the_table_add_and_remove(self):
        t = self.person('reviewer_null')
        for table, action, role in (('admins', 'add', sm.ADMIN), ('reviewers', 'remove', sm.REVIEWER),
                                    ('reviewers', 'add', sm.REVIEWER), ('admins', 'remove', sm.ADMIN)):
            with self.subTest(table=table, action=action):
                before = self.snapshot()
                staff_tables_admin.change(t.pk, table, action, by=self.lead)
                mine = before[t.pk] | {role} if action == 'add' else before[t.pk] - {role}
                self.assertMoved(before, **{f'p{t.pk}': mine})
        lead_tier = self.people['org_admin_stored']
        for action in ('add', 'remove'):                 # the lead tier: Reviewers only, by a super
            with self.subTest(lead_tier=action):
                before = self.snapshot()
                staff_tables_admin.change(lead_tier.pk, 'reviewers', action, by=self.super)
                mine = (before[lead_tier.pk] | {sm.REVIEWER} if action == 'add'
                        else before[lead_tier.pk] - {sm.REVIEWER})
                self.assertMoved(before, **{f'p{lead_tier.pk}': mine})

    def test_after_the_permission_editor(self):
        """Q8: a switch never seats or unseats anyone."""
        t = self.person('admin_stored')
        before = self.snapshot()
        staff_permissions_admin.change_permissions(t.pk, [*staff_permissions_admin.held_set(t), 'review'],
                                                   by=self.lead)
        self.assertMoved(before)

    def test_after_a_role_change(self):
        """A switch OUT of a retired label stays inside one role (qc -> reviewer, finance -> admin): no row moves."""
        for name, new_role in (('qc_null', 'reviewer'), ('finance_null', 'admin'), ('finance_stored', 'admin')):
            with self.subTest(name=name, to=new_role):
                before = self.snapshot()
                staff_lifecycle.change_role(self.person(name).pk, new_role, by=self.lead)
                self.assertMoved(before)

    def test_after_a_revoke_and_a_restore(self):
        """R3: a suspended person keeps their roles."""
        t = self.person('reviewer_null')
        client = authed_client(self.lead)
        before = self.snapshot()
        for action in ('revoke', 'restore'):
            r = client.patch(f'/api/v1/admin/admins/{t.pk}/revoke/', {'action': action}, format='json')
            self.assertEqual(r.status_code, 200, r.content[:200])
            self.assertMoved(before)

    def test_after_an_archive_and_the_re_invite_that_restores(self):
        t = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(), permissions=['review'])
        run_d1()
        reviewed(no_group(t))
        before = self.snapshot()
        self.assertEqual(self.delete(self.lead, t, ARCHIVE).status_code, 200)
        self.assertMoved(before, **{f'p{t.pk}': set()})
        before = self.snapshot()
        r = self.invite(self.lead, PartnerAdmin.objects.get(pk=t.pk).email)
        self.assertEqual(r.status_code, 201, r.content[:200])
        self.assertMoved(before)                         # S6b: a restore joins nothing; they join at sign-in

    def test_after_a_first_sign_in(self):
        t = self.person('reviewer_null_never_signed_in')
        before = self.snapshot()
        with patch('apps.courses.supabase_admin.read_auth_user', return_value=None):
            r = authed_client(t).get('/api/v1/admin/role/')
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertMoved(before)                         # fix A3c: no open invitation joins nothing, labelled or bare
