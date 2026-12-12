"""TD-965 Phase A2 (owner rulings 12 Dec 2026): Team Change (`team.edit`) gives the Team-page actions; the bill-to
goes back to Billing Change.

- Door `team_edit`: every Organisation-admin `manage_team` gate is now "powers OR team.edit"
  (`staff_tables.may_manage_team`); the same-organisation fence is unchanged.
  Both ways: given + same organisation allowed; Team View only refused; another organisation refused (404);
  org admin allowed; super allowed.
- The ceiling for a Team Change holder who is not an org admin: never their own row, never an org admin or a
  super, and an Add to a table gives only keys they hold (`not_held`, the same rule as the permission editor).
- Mentor management and Team > Emails read on Team View and write on Team Change.
- Billing: the bill-to (`billing_details`) asks `billing.edit`; declaring a payment (`billing_write`) stays on
  `billing.approve`.
"""
from django.test import TestCase, override_settings

from apps.courses import staff_tables as st
from apps.courses.models import PartnerAdmin
from apps.scholarship import surface_gates
from apps.scholarship.models import OrgBillingDetails
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org

BILL_TO = '/api/v1/admin/scholarship/billing/bill-to/'


def _perms_url(target):
    return f'/api/v1/admin/admins/{target.pk}/permissions/'


def _patch(who, target, keys):
    return authed_client(who).patch(_perms_url(target), {'permissions': list(keys), 'v2': True}, format='json')


def _stored(a):
    return list(PartnerAdmin.objects.get(pk=a.pk).permissions or [])


def _fresh(a):
    return PartnerAdmin.objects.get(pk=a.pk)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TeamChange(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other_org = make_org(), make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.other_lead = make_admin('org_admin', owning_org=cls.other_org)
        cls.boss = make_admin('super', super_admin=True)
        cls.editor = make_admin('admin', owning_org=cls.org)
        cls.viewer = make_admin('admin', owning_org=cls.org)
        cls.other_editor = make_admin('admin', owning_org=cls.other_org)
        cls.colleague = make_admin('admin', owning_org=cls.org)
        cls.reviewer = make_admin('reviewer', owning_org=cls.org)

    def setUp(self):
        for lead, who, key in ((self.lead, self.editor, 'team.edit'), (self.lead, self.viewer, 'team.view'),
                               (self.other_lead, self.other_editor, 'team.edit')):
            r = _patch(lead, who, [*_stored(who), key])
            self.assertEqual(r.status_code, 200, r.content[:300])

    def test_the_door(self):
        self.assertEqual(st.DOOR_KEYS['team_edit'], ('team.edit',))
        self.assertEqual(st.DOOR_KEYS['team_view'], ('team.view',))
        for who, may in ((self.editor, True), (self.viewer, False), (self.colleague, False), (self.lead, True),
                         (self.boss, True), (self.other_editor, True)):
            with self.subTest(who=who.pk):
                self.assertEqual(st.may_manage_team(_fresh(who)), may)
        self.assertTrue(st.team_edit_only(_fresh(self.editor)))
        for who in (self.lead, self.boss, self.viewer):
            self.assertFalse(st.team_edit_only(_fresh(who)))

    def test_the_permission_editor_both_ways(self):
        for who, code in ((self.editor, 200), (self.viewer, 403), (self.other_editor, 404), (self.lead, 200),
                          (self.boss, 200)):
            with self.subTest(who=who.pk):
                self.assertEqual(authed_client(who).get(_perms_url(self.colleague)).status_code, code)

    def test_never_their_own_row_nor_an_org_admin(self):
        self.assertIn(authed_client(self.editor).get(_perms_url(self.editor)).status_code, (403, 404))
        self.assertEqual(authed_client(self.editor).get(_perms_url(self.lead)).status_code, 404)
        self.assertEqual(authed_client(self.editor).get(_perms_url(self.boss)).status_code, 404)

    def test_the_editor_cannot_give_a_key_they_do_not_hold(self):
        self.assertNotIn('billing.approve', _stored(self.editor))
        r = _patch(self.editor, self.colleague, [*_stored(self.colleague), 'billing.approve'])
        self.assertEqual(r.status_code, 403, r.content[:300])
        self.assertEqual(r.json()['code'], 'not_held')
        self.assertNotIn('billing.approve', _stored(self.colleague))

    def test_the_editor_cannot_give_team_edit_to_themselves(self):
        r = _patch(self.editor, self.editor, [*_stored(self.editor), 'billing.approve'])
        self.assertIn(r.status_code, (403, 404))
        self.assertNotIn('billing.approve', _stored(self.editor))

    def test_pause_both_ways(self):
        url = f'/api/v1/admin/reviewers/{self.reviewer.pk}/pause/'
        self.assertEqual(authed_client(self.viewer).post(url, {'paused': True}, format='json').status_code, 403)
        self.assertEqual(authed_client(self.other_editor).post(url, {'paused': True}, format='json').status_code,
                         404)
        self.assertNotIn(authed_client(self.editor).post(url, {'paused': True}, format='json').status_code,
                         (403, 404))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TeamTableAdd(TestCase):
    """An Add seats keys (Admins: `see_all`, `scholars` and the Admin preset); a Team Change holder who is not an
    org admin may give only what they hold."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.editor = make_admin('reviewer', owning_org=cls.org)
        cls.friend = make_admin('reviewer', owning_org=cls.org)

    def setUp(self):
        r = _patch(self.lead, self.editor, [*_stored(self.editor), 'team.edit'])
        self.assertEqual(r.status_code, 200, r.content[:300])

    def add(self, who):
        return authed_client(who).post('/api/v1/admin/team/admins/',
                                       {'admin_id': self.friend.pk, 'action': 'add', 'dry_run': True}, format='json')

    def test_a_reviewer_with_team_change_cannot_seat_a_friend_in_admins(self):
        self.assertNotIn('see_all', _stored(self.editor))
        r = self.add(self.editor)
        self.assertEqual(r.status_code, 403, r.content[:300])
        self.assertEqual(r.json()['code'], 'not_held')

    def test_the_org_admin_still_adds(self):
        self.assertEqual(self.add(self.lead).status_code, 200)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TeamViewReads(TestCase):
    """Team > Emails reads on Team View; the Add-a-mentor sheet needs Team Change."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.viewer = make_admin('admin', owning_org=cls.org)
        cls.plain = make_admin('reviewer', owning_org=cls.org)

    def setUp(self):
        r = _patch(self.lead, self.viewer, [*_stored(self.viewer), 'team.view'])
        self.assertEqual(r.status_code, 200, r.content[:300])

    def test_the_add_a_mentor_sheet_is_a_team_change_action(self):
        # The staff-mentors list is the Add sheet (like the Team candidates): Team View alone does not open it.
        self.assertEqual(authed_client(self.lead).get('/api/v1/admin/mentors/staff/').status_code, 200)
        self.assertEqual(authed_client(self.viewer).get('/api/v1/admin/mentors/staff/').status_code, 403)
        self.assertIn(authed_client(self.plain).get('/api/v1/admin/mentors/staff/').status_code, (403, 404))

    def test_system_emails(self):
        url = '/api/v1/admin/reviewers/system-emails/'
        self.assertEqual(authed_client(self.viewer).get(url).status_code, 200)
        self.assertEqual(authed_client(self.lead).get(url).status_code, 200)
        self.assertIn(authed_client(self.plain).get(url).status_code, (403, 404))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, BILLING_USAGE_ENABLED=True)
class BillToOnBillingChange(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other_org = make_org(), make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.other_lead = make_admin('org_admin', owning_org=cls.other_org)
        cls.boss = make_admin('super', super_admin=True)
        cls.clerk = make_admin('admin', owning_org=cls.org)
        cls.payer = make_admin('admin', owning_org=cls.org)
        cls.other_clerk = make_admin('admin', owning_org=cls.other_org)

    def setUp(self):
        for lead, who, key in ((self.lead, self.clerk, 'billing.edit'), (self.lead, self.payer, 'billing.approve'),
                               (self.other_lead, self.other_clerk, 'billing.edit')):
            r = _patch(lead, who, [*_stored(who), key])
            self.assertEqual(r.status_code, 200, r.content[:300])

    def post(self, who, name):
        return authed_client(who).post(f'{BILL_TO}?organisation={self.org.code}',
                                       {'bill_to_name': name, 'address': '1 Test Road', 'emails': []}, format='json')

    def test_the_gates_split(self):
        self.assertEqual(st.DOOR_KEYS['billing_details'], ('billing.edit',))
        self.assertEqual(st.DOOR_KEYS['billing_write'], ('billing.approve',))
        for who, details, pay in ((self.clerk, True, False), (self.payer, False, True), (self.lead, True, True),
                                  (self.boss, True, True)):
            with self.subTest(who=who.pk):
                self.assertEqual(surface_gates.may_edit_billing_details(_fresh(who)), details)
                self.assertEqual(surface_gates.may_write_billing(_fresh(who)), pay)

    def test_billing_change_writes_the_bill_to(self):
        self.assertEqual(self.post(self.clerk, 'Clerk').status_code, 200)
        self.assertEqual(OrgBillingDetails.objects.get(organisation=self.org).bill_to_name, 'Clerk')

    def test_billing_approve_alone_is_refused(self):
        self.assertEqual(self.post(self.payer, 'Payer').status_code, 403)
        self.assertFalse(OrgBillingDetails.objects.filter(organisation=self.org).exists())

    def test_another_organisation_is_refused(self):
        self.assertEqual(self.post(self.other_clerk, 'Other').status_code, 404)

    def test_the_org_admin_and_the_super_still_write(self):
        self.assertEqual(self.post(self.lead, 'Lead').status_code, 200)
        self.assertEqual(self.post(self.boss, 'Boss').status_code, 200)
