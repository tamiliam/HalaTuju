"""TD-921 (owner "921 ok"): the "Manage applications" switch, `students.manage`, a FIFTH tier (`manage`) on the
Applications page. It is lead-only, grantable, in the organisation admin's set, not in the Admin preset, implies
`students.view`, and opens the door `manage_applications`. The editor's checks (`asked_set`, `not_held`,
`dependency_gaps`) and the served editor catalogue (`v2_editor`) carry the new tier without a special case.
"""
from django.test import TestCase

from apps.courses import staff_permissions_v2 as v2
from apps.courses import staff_tables as st
from apps.courses.models import PartnerAdmin
from apps.scholarship import staff_permissions_admin as spa
from apps.scholarship.tests.factories import make_admin, make_org

KEY = 'students.manage'


class TheCatalogueRow(TestCase):
    def test_the_row(self):
        self.assertEqual(v2.CATALOGUE_V2[KEY], (v2.PROGRAMME, 'students', v2.MANAGE, v2.LEAD_ONLY))
        self.assertEqual(v2.MANAGE, 'manage')
        # TD-965 appended `platform_approve` after it.
        self.assertEqual(v2.TIERS[-2:], (v2.MANAGE, v2.PLATFORM_APPROVE))
        keys = list(v2.CATALOGUE_V2)
        self.assertEqual(keys.index(KEY), keys.index('students.approve') + 1)   # straight after approve

    def test_where_it_sits_in_the_derived_sets(self):
        for name in ('GRANTABLE_V2', 'ORG_ADMIN_V2', 'ORG_ADMIN_SET', 'ORG_ADMIN_FULL', 'V2_KEYS'):
            with self.subTest(set=name):
                self.assertIn(KEY, getattr(v2, name))
        self.assertNotIn(KEY, v2.ADMIN_PRESET_V2)             # a new Admin starts with Manage off
        self.assertNotIn(KEY, v2.ALIAS_V2)
        self.assertIsNone(v2.refusal_reason(KEY))
        self.assertIn('students.approve', v2.GRANTABLE_V2)    # the two switches stand apart

    def test_it_implies_the_view_and_needs_nothing_else(self):
        self.assertEqual(v2.IMPLIES[KEY], ('students.view',))
        self.assertEqual(v2.dependency_gaps({KEY}), {})

    def test_the_door(self):
        self.assertEqual(st.DOOR_KEYS['manage_applications'], (KEY,))
        self.assertEqual(st.DOOR_KEYS['decide'], ('students.approve',))   # reject only, unchanged


class TheFifthTierInTheEditor(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)                       # after 0106: holds it
        cls.lead_before = make_admin('org_admin', owning_org=cls.org, pre_td921=True)
        PartnerAdmin.objects.filter(pk=cls.lead_before.pk).update(
            permissions=[k for k in v2.ORG_ADMIN_V2 if k != KEY])                     # switched off
        cls.lead_before.refresh_from_db()
        cls.member = make_admin('admin', owning_org=cls.org)

    def test_asked_set_stores_it_with_its_view(self):
        self.assertEqual(spa.asked_set([KEY]), ('see_all', KEY))

    def test_not_held_refuses_it_from_an_editor_without_it(self):
        self.assertEqual(spa.not_held([KEY, 'students.approve'], self.lead), [])
        self.assertEqual(spa.not_held([KEY, 'students.approve'], self.lead_before), [KEY])

    def test_scholars_gaps_reads_it_as_an_applications_key(self):
        self.assertEqual(spa.scholars_gaps(['see_all', KEY]), [])

    def test_the_served_catalogue_carries_the_manage_level(self):
        row = next(k for g in spa.v2_editor(self.member, by=self.lead)['v2_keys'] for k in g['keys']
                   if k['key'] == KEY)
        self.assertEqual((row['page'], row['level'], row['grantable'], row['reason'], row['held']),
                         ('students', 'manage', True, None, False))
        row = next(k for g in spa.v2_editor(self.member, by=self.lead_before)['v2_keys'] for k in g['keys']
                   if k['key'] == KEY)
        self.assertEqual((row['grantable'], row['reason']), (False, 'not_held'))

    def test_the_lead_card_serves_it_in_the_org_admin_preset(self):
        card = spa.v2_editor(self.lead, by=make_admin('super', super_admin=True))
        self.assertIn(KEY, card['v2_preset'])
        self.assertIn(KEY, card['v2_held'])
