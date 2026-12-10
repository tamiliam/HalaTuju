"""ACCESS-BY-SWITCHES S6c review round 1 (TD-663): retiring the finance and qc labels moves NOBODY's access.

F1: a leftover `finance` row taken out of Reviewers already reads as `admin`, so becoming `admin` is a relabel:
    it gains no key (no `ADMIN_PRESET_V2`), and the confirm never says the admin pages open. A plain admin row
    is the control; a leftover `qc` row answers as a reviewer does.
F2: an old open `finance` / `qc` invitation joins at the first sign-in under its successor (admin, reviewer)
    holding the RETIRED label's own starting keys, exactly what S6b gave (the values below were read off the
    S6b tree, 0bf77f181) — before D3 and after it (D3 leaves the invitation as it is).
Also: the person page's `preset` for a leftover row is its S6b preset, and every role switch is a relabel.
"""
import io

from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.courses import staff_membership as sm
from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses import staff_tables
from apps.courses.models import PartnerAdmin
from apps.scholarship import invitations, staff_lifecycle
from apps.scholarship import staff_tables_admin as sta
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org

API = dict(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)

#: What a bare invitee held after its first sign-in at S6b (0bf77f181), by the invitation's label.
S6B_JOIN = {
    'finance': {'resolve': ('payments_approve',),
                'pages': ('invitations.view', 'team.view', 'sponsors.view', 'sponsors.check', 'payments.view',
                          'payments.approve'),
                'tables': ('admins',)},
    'qc': {'resolve': ('see_all', 'qc'), 'pages': ('students.view', 'qc'), 'tables': ('reviewers',)},
}


def _fresh(admin):
    return PartnerAdmin.objects.get(pk=admin.pk)


def _holds(admin):
    admin = _fresh(admin)
    return {'resolve': tuple(sp.resolve(admin)), 'effective_v2': tuple(v2.effective_v2(admin)),
            'pages': tuple(staff_tables.page_keys(admin)), 'tables': tuple(staff_tables.tables(admin))}


class F1RemoveFromReviewers(TestCase):
    """F1: a Remove from Reviewers gives a leftover row nothing its successor would not get."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)

    def _both_tables(self, role, keys):
        row = make_admin(role, owning_org=self.org, permissions=list(keys), joined=False)
        PartnerAdmin.objects.filter(pk=row.pk).update(permissions=list(keys))
        sm.join(_fresh(row), sm.ADMIN)
        sm.join(_fresh(row), sm.REVIEWER)
        return _fresh(row)

    def _remove(self, row, table):
        _, dry = sta.change(row.pk, table, 'remove', by=self.lead, dry_run=True)
        before = _holds(row)
        _, plan = sta.change(row.pk, table, 'remove', by=self.lead)
        return dry, plan, before, _holds(row)

    KEYS = ('resolve', 'effective_v2', 'pages')

    def test_finance_row_removed_from_reviewers_gains_nothing(self):
        keys = ['payments_approve', 'review', *v2.ORG_READ_V2]
        row, control = self._both_tables('finance', keys), self._both_tables('admin', keys)
        dry, plan, before, after = self._remove(row, sta.REVIEWERS)
        _, control_plan, _, control_after = self._remove(control, sta.REVIEWERS)
        self.assertFalse(dry['opens_admin_pages'])
        self.assertFalse(plan['opens_admin_pages'])
        gained = {k: sorted(set(after[k]) - set(before[k])) for k in self.KEYS}
        self.assertEqual(gained, {k: [] for k in self.KEYS})
        # it ends EXACTLY as the plain admin row holding the same keys does (only Reviewers' keys leave)
        self.assertEqual({k: after[k] for k in self.KEYS}, {k: control_after[k] for k in self.KEYS})
        self.assertEqual(plan['after'], control_plan['after'])
        self.assertEqual(set(v2.stored_v2(_fresh(row))), set(v2.ORG_READ_V2))   # no ADMIN_PRESET_V2 stored
        self.assertEqual(_fresh(row).role, 'admin')   # the label written is its successor's (a relabel)

    def test_admin_control_row_is_unchanged_by_round_1(self):
        keys = ['payments_approve', 'review', *v2.ORG_READ_V2]
        row = self._both_tables('admin', keys)
        dry, plan, before, after = self._remove(row, sta.REVIEWERS)
        # An `admin` row stays `admin`: no role change, so no ADMIN_PRESET_V2 (as before round 1). Only the
        # Reviewers table's own key (`review`) leaves with the table.
        self.assertFalse(plan['opens_admin_pages'])
        self.assertEqual({k: sorted(set(after[k]) - set(before[k])) for k in self.KEYS}, {k: [] for k in self.KEYS})
        self.assertEqual(sorted(set(before['resolve']) - set(after['resolve'])), ['review'])
        self.assertEqual(after['effective_v2'], after['pages'])
        self.assertEqual(_fresh(row).role, 'admin')
        self.assertFalse(plan['role_changed'])

    def test_qc_row_removed_from_reviewers_answers_as_a_reviewer(self):
        """A qc row reads as a reviewer: taken out of Reviewers it becomes admin with ADMIN_PRESET_V2, exactly
        as a reviewer row does (and as S6b did, owner Q2b): the same plan, the same keys after."""
        keys = ['see_all', 'qc', 'review']
        qc, reviewer = self._both_tables('qc', keys), self._both_tables('reviewer', keys)
        qc_dry, qc_plan, _, qc_after = self._remove(qc, sta.REVIEWERS)
        rv_dry, rv_plan, _, rv_after = self._remove(reviewer, sta.REVIEWERS)
        self.assertEqual(qc_plan['opens_admin_pages'], rv_plan['opens_admin_pages'])
        self.assertEqual(qc_plan['after'], rv_plan['after'])
        self.assertEqual(qc_after, rv_after)
        self.assertEqual(_fresh(qc).role, _fresh(reviewer).role)

    def test_qc_row_removed_from_admins_answers_as_a_reviewer(self):
        keys = ['see_all', 'qc', 'review']
        qc, reviewer = self._both_tables('qc', keys), self._both_tables('reviewer', keys)
        _, qc_plan, _, qc_after = self._remove(qc, sta.ADMINS)
        _, rv_plan, _, rv_after = self._remove(reviewer, sta.ADMINS)
        self.assertFalse(qc_plan['opens_admin_pages'])
        self.assertEqual(qc_plan['after'], rv_plan['after'])
        self.assertEqual(qc_after, rv_after)
        self.assertEqual(_fresh(qc).role, 'reviewer')


class F2OldInvitationJoinsWithItsOwnKeys(TestCase):
    """F2: a never-signed-in account with an open finance / qc invitation arrives holding the S6b keys."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()

    def _invitee(self, label):
        acc = make_admin('member', owning_org=self.org, first_seen_at=None, permissions=[], joined=False)
        PartnerAdmin.objects.filter(pk=acc.pk).update(role=staff_tables.BARE_ROLE, permissions=[])
        acc = _fresh(acc)
        invitations.create_or_refresh(audience='staff', email=acc.email, role=label, organisation=self.org,
                                      partner_admin=acc, credential_issued=False, ttl_days=7)
        return acc

    def _arrive(self, acc):
        self.assertTrue(invitations.arrive(acc))
        return _fresh(acc)

    def _check(self, label, acc):
        held = _holds(acc)
        want = S6B_JOIN[label]
        self.assertEqual(acc.role, sp.label_of(label))   # the successor's label, never the retired one
        self.assertEqual(held['resolve'], want['resolve'])
        self.assertEqual(held['effective_v2'], want['pages'])
        self.assertEqual(held['pages'], want['pages'])
        self.assertEqual(held['tables'], want['tables'])

    def test_before_d3(self):
        for label in ('finance', 'qc'):
            with self.subTest(label=label):
                self._check(label, self._arrive(self._invitee(label)))

    def test_after_d3_the_invitation_is_left_and_joins_the_same(self):
        accs = {label: self._invitee(label) for label in ('finance', 'qc')}
        call_command('retire_legacy_labels', '--apply', '--expect-finance', '0', '--expect-qc', '0',
                     '--expect-invitations', '2', stdout=io.StringIO())
        self.assertEqual(sorted(Invitation.objects.filter(partner_admin__in=accs.values())
                                .values_list('role', flat=True)), ['finance', 'qc'])
        for label, acc in accs.items():
            with self.subTest(label=label):
                self._check(label, self._arrive(acc))

    def test_join_permissions_is_the_retired_labels_own_preset(self):
        self.assertEqual(staff_tables.join_permissions('finance'), ['payments_approve', *v2.ORG_READ_V2])
        self.assertEqual(staff_tables.join_permissions('qc'), ['see_all', 'qc'])
        for label in ('admin', 'reviewer'):
            self.assertEqual(staff_tables.join_permissions(label), staff_tables.invite_permissions(label))


@override_settings(**API)
class PersonPagePreset(TestCase):
    """The person page's `preset` for a leftover row is the preset it held at S6b."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)

    def test_leftover_rows_show_their_old_preset(self):
        for label, preset in (('finance', ['payments_approve']), ('qc', ['see_all', 'qc'])):
            with self.subTest(label=label):
                row = make_admin(label, owning_org=self.org, permissions=list(sp.LEGACY_PRESETS[label]))
                r = authed_client(self.lead).get(f'/api/v1/admin/admins/{row.pk}/permissions/')
                self.assertEqual(r.status_code, 200, r.content[:300])
                self.assertEqual(r.json()['preset'], preset)


class EverySwitchIsARelabel(TestCase):
    """`change_role`'s ordinary-switch branches went in round 1: only finance -> admin and qc -> reviewer are
    accepted, so every switch is a relabel; a switch INTO a retired label is refused 400 `role_not_switchable`."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()

    def test_every_switch_is_a_relabel(self):
        roles = ('org_admin', 'admin', 'reviewer', 'finance', 'qc', 'partner')
        for old in roles:
            row = make_admin(old, owning_org=self.org)
            for new in roles:
                if new == old:
                    continue
                with self.subTest(old=old, new=new):
                    if staff_lifecycle.ROLE_PAIRS.get(old) == new:
                        self.assertEqual(sp.label_of(old), new)
                        staff_lifecycle.plan_role_change(row, new)
                        continue
                    with self.assertRaises(staff_lifecycle.RoleChangeRefused) as caught:
                        staff_lifecycle.change_role(row.pk, new)
                    self.assertEqual((caught.exception.code, caught.exception.status),
                                     ('role_not_switchable', 400))
        self.assertEqual(dict(staff_lifecycle.ROLE_PAIRS), dict(sp.LEGACY_LABELS))
