"""ACCESS-BY-SWITCHES S6c, D3 (TD-663): NOBODY's access changes when the retired labels are relabelled.

`retire_legacy_labels` turns a leftover `finance` row into `admin` and a `qc` row into `reviewer`, and does
nothing else: the keys are not touched, and no table is joined or left (lead's correction, S6c part 2b: since
S6b a person's tables ARE their open memberships, so a finance member with no open Admins membership was taken
off it by an organisation admin, and stays off it). For every row of `test_s6_nobody_changes.make_world` (every
team label, the lead tier, a super, a mentor, the invitees) plus the leftover shapes D3 meets (a finance member
off Admins, one never in it, a qc member off Reviewers, an archived finance row), what the doors read
(`effective_v2`, `page_keys`, the served tables, the tables a Restore gives back, and the old keys) is read
before D3 and after it, and must be equal. D3 changes no reader, so there is no declared difference.
"""
import io

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses import staff_permissions as sp
from apps.courses import staff_tables as st
from apps.courses.models import PartnerAdmin
from apps.scholarship.tests.factories import make_admin, make_org
from apps.scholarship.tests.test_s6_nobody_changes import make_world, served


def read(pk):
    a = PartnerAdmin.objects.get(pk=pk)
    return {**served(a), 'resolve': list(sp.resolve(a)), 'tables_on_restore': list(st.tables(st.seated(a)))}


def seats():
    return list(sm._model().objects.order_by('pk').values_list('pk', 'partner_admin_id', 'role', 'left_at'))


class D3NobodyChangesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.people = make_world(cls.org)
        org, keys = cls.org, {r: list(held) for r, held in sp.LEGACY_PRESETS.items()}
        # An organisation admin took this finance member off Admins: the membership row is closed, not gone.
        cls.people['finance_left_admins'] = make_admin('finance', owning_org=org, permissions=keys['finance'])
        sm.join(cls.people['finance_left_admins'], sm.ADMIN)
        sm.leave(cls.people['finance_left_admins'], sm.ADMIN)
        # A finance member nobody ever seated (owner Q8: holding keys is not a seat).
        cls.people['finance_never_admins'] = make_admin('finance', owning_org=org, permissions=keys['finance'],
                                                        joined=False)
        cls.people['finance_custom_off'] = make_admin('finance', owning_org=org, joined=False,
                                                      permissions=['payments_approve', 'payments_prepare'])
        cls.people['qc_left_reviewers'] = make_admin('qc', owning_org=org, permissions=keys['qc'])
        for role in sm.open_roles(cls.people['qc_left_reviewers']):
            sm.leave(cls.people['qc_left_reviewers'], role)
        cls.people['finance_archived'] = make_admin('finance', owning_org=org, permissions=keys['finance'],
                                                    joined=False, is_active=False, archived_at=timezone.now())
        cls.people['qc_invitee'] = make_admin('qc', owning_org=org, permissions=keys['qc'], first_seen_at=None,
                                              joined=False)
        # D1 wrote every team row out as a list, so production holds no NULL retired row (D3 refuses one).
        for name, a in cls.people.items():
            if a.role in sp.LEGACY_LABELS and a.permissions is None:
                PartnerAdmin.objects.filter(pk=a.pk).update(permissions=keys[a.role])

    def legacy(self):
        return sorted(n for n, a in self.people.items()
                      if PartnerAdmin.objects.get(pk=a.pk).role in sp.LEGACY_LABELS)

    def run_d3(self):
        rows = PartnerAdmin.objects.filter(role__in=tuple(sp.LEGACY_LABELS))
        call_command('retire_legacy_labels', '--apply',
                     '--expect-finance', str(rows.filter(role='finance').count()),
                     '--expect-qc', str(rows.filter(role='qc').count()),
                     '--expect-invitations', '0', stdout=io.StringIO())

    def test_every_row_reads_the_same_after_d3(self):
        self.assertEqual(self.legacy(), sorted(
            ('finance', 'finance_custom', 'qc', 'finance_left_admins', 'finance_never_admins',
             'finance_custom_off', 'qc_left_reviewers', 'finance_archived', 'qc_invitee')))
        before = {name: read(a.pk) for name, a in self.people.items()}
        seated = seats()
        self.run_d3()
        self.assertEqual(self.legacy(), [])
        for name, a in self.people.items():
            with self.subTest(name=name):
                self.assertEqual(read(a.pk), before[name])
        self.assertEqual(seats(), seated)                # no membership row opened, closed or moved

    def test_a_finance_member_off_admins_stays_off_admins(self):
        off = ('finance_left_admins', 'finance_never_admins', 'finance_custom_off')
        for name in off:
            self.assertNotIn(sm.ADMIN, sm.open_roles(self.people[name]), name)
        self.assertNotIn(sm.REVIEWER, sm.open_roles(self.people['qc_left_reviewers']))
        self.run_d3()
        for name in off:
            with self.subTest(name=name):
                a = PartnerAdmin.objects.get(pk=self.people[name].pk)
                self.assertEqual(a.role, 'admin')
                self.assertNotIn(sm.ADMIN, sm.open_roles(a))
                self.assertNotIn(sm.ADMIN, st.tables(a))
        a = PartnerAdmin.objects.get(pk=self.people['qc_left_reviewers'].pk)
        self.assertEqual(a.role, 'reviewer')
        self.assertNotIn(sm.REVIEWER, sm.open_roles(a))     # a qc member off Reviewers stays off it
