"""TD-965 Phase A (owner rulings 12 Dec 2026, decisions.md "TD-965"): the organisation admin's powers become givable.

- Each power maps to the switch that gives it (`POWER_GIVEN_AS`); `payment_fallback` stays with the org admin.
- The power keys (`POWER_KEYS_V2`) are held by an organisation admin through the powers and never stored on
  their row; a team member holds one only when given it. Giving never takes it from the org admin.
- The ceiling (`not_held`): an organisation admin may give the power keys; anybody else gives only what they hold.
- Two doors moved: paying the bill (`billing_write`, was `billing.edit`) now asks `billing.approve`; approving
  the platform's sponsors also opens for `sponsors.platform_approve` (door `sponsors_platform`).
  Both ways: given + same organisation allowed; not given refused; another organisation refused; org admin
  allowed; super unchanged.
- Migration 0107 stores `settings.view` / `programmes.view` beside their Change: frozen constants equal the live
  ones; forward, idempotence, reverse; the Mentor part stays last.
"""
from importlib import import_module

from django.test import TestCase, override_settings

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses import staff_tables as st
from apps.courses.models import PartnerAdmin
from apps.scholarship import staff_permissions_admin as spa
from apps.scholarship import surface_gates
from apps.scholarship.models import OrgBillingDetails, Sponsor, StaffPermissionChange
from apps.scholarship.tests.factories import (
    ORG_ADMIN_MIGRATED, ORG_ADMIN_PRE_TD965, TEST_JWT_SECRET, authed_client, make_admin, make_org,
)

M = import_module('apps.courses.migrations.0107_store_settings_views')
BILL_TO = '/api/v1/admin/scholarship/billing/bill-to/'


def _url(target):
    return f'/api/v1/admin/admins/{target.pk}/permissions/'


def _patch(who, target, keys):
    return authed_client(who).patch(_url(target), {'permissions': list(keys), 'v2': True}, format='json')


def _stored(a):
    return PartnerAdmin.objects.get(pk=a.pk).permissions


def _fresh(a):
    return PartnerAdmin.objects.get(pk=a.pk)


class TheMap(TestCase):
    def test_each_power_is_named_once_and_maps_to_grantable_keys(self):
        self.assertEqual(list(v2.POWER_GIVEN_AS), [code for code, _gates in v2.ORG_ADMIN_POWERS])
        for code, keys in v2.POWER_GIVEN_AS.items():
            with self.subTest(code=code):
                for key in keys:     # a v2 page key, or an old Payments switch (`payments_*`)
                    self.assertTrue(key in v2.GRANTABLE_V2 or key in sp.CATALOGUE, key)
        self.assertEqual(v2.POWER_GIVEN_AS['payment_fallback'], ())        # stays with the org admin

    def test_the_power_keys(self):
        self.assertEqual(v2.POWER_KEYS_V2, ('team.edit', 'billing.edit', 'billing.approve', 'requests.approve',
                                            'sponsors.platform_approve'))
        self.assertEqual(tuple(v2.NEVER_GRANTABLE), ())
        for key in v2.POWER_KEYS_V2:
            with self.subTest(key=key):
                self.assertIn(key, v2.GRANTABLE_V2)
                self.assertNotIn(key, v2.ORG_ADMIN_V2)                       # never stored on an org admin row
                self.assertIsNone(v2.refusal_reason(key))
        for key in ('settings.view', 'programmes.view'):
            self.assertIn(key, v2.ORG_ADMIN_V2)

    def test_the_org_admin_holds_every_power_key_and_a_bare_team_member_none(self):
        org = make_org()
        lead = make_admin('org_admin', owning_org=org)
        member = make_admin('admin', owning_org=org)
        for key in v2.POWER_KEYS_V2:
            with self.subTest(key=key):
                self.assertIn(key, v2.effective_v2(lead))
                self.assertNotIn(key, v2.effective_v2(member))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TheCeiling(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.member = make_admin('admin', owning_org=cls.org)

    def test_an_org_admin_gives_each_power_key_and_keeps_it(self):
        for key in v2.POWER_KEYS_V2:
            with self.subTest(key=key):
                rev = make_admin('reviewer', owning_org=self.org)
                r = _patch(self.lead, rev, ['review', key])
                self.assertEqual(r.status_code, 200, r.content[:300])
                self.assertIn(key, _stored(rev))
                self.assertIn(key, v2.effective_v2(_fresh(rev)))
                self.assertIn(key, v2.effective_v2(_fresh(self.lead)))       # giving never takes it away
        self.assertNotIn('team.edit', _stored(self.lead))

    def test_a_giver_without_the_powers_gives_only_what_they_hold(self):
        giver = make_admin('admin', owning_org=self.org)
        PartnerAdmin.objects.filter(pk=giver.pk).update(permissions=[*_stored(giver), 'billing.approve'])
        giver = _fresh(giver)
        self.assertEqual(spa.not_held(['billing.approve', 'billing.view'], giver), [])
        self.assertEqual(spa.not_held(['team.edit', 'requests.approve', 'review'], giver),
                         ['team.edit', 'requests.approve', 'review'])
        self.assertEqual(spa.not_held(list(v2.POWER_KEYS_V2), self.lead), [])
        self.assertEqual(spa.not_held(list(v2.POWER_KEYS_V2), make_admin('super', super_admin=True)), [])

    def test_the_old_manage_team_spelling_is_still_refused(self):
        r = _patch(self.lead, self.member, [*_stored(self.member), 'manage_team'])
        self.assertEqual((r.status_code, r.json()['code']), (400, 'lead_tier'))

    def test_the_org_admin_card_saves_back_without_storing_the_power_keys(self):
        boss = make_admin('super', super_admin=True)
        body = authed_client(boss).get(_url(self.lead)).json()
        for key in v2.POWER_KEYS_V2:
            self.assertIn(key, body['v2_held'] + list(v2.effective_v2(self.lead)))
        served = [*body['permissions'], *body['v2_held'], v2.ORG_ADMIN_KEY, *v2.POWER_KEYS_V2]
        r = _patch(boss, self.lead, served)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertFalse(r.json()['changed'])
        for key in v2.POWER_KEYS_V2:
            self.assertNotIn(key, _stored(self.lead))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, BILLING_USAGE_ENABLED=True)
class PayingTheBill(TestCase):
    """`billing_write` (`may_write_billing`): declare a payment. Was `billing.edit`. A2: the bill-to went back to
    `billing.edit` (`billing_details`), so the payers here hold both; the split is pinned in test_td965_a2_team_edit."""

    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other_org = make_org(), make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.other_lead = make_admin('org_admin', owning_org=cls.other_org)
        cls.boss = make_admin('super', super_admin=True)
        cls.payer = make_admin('admin', owning_org=cls.org)
        cls.viewer = make_admin('admin', owning_org=cls.org)
        cls.other_payer = make_admin('admin', owning_org=cls.other_org)

    def setUp(self):
        for lead, who, keys in ((self.lead, self.payer, ('billing.approve', 'billing.edit')),
                                (self.lead, self.viewer, ('billing.view',)),
                                (self.other_lead, self.other_payer, ('billing.approve', 'billing.edit'))):
            r = _patch(lead, who, [*_stored(who), *keys])
            self.assertEqual(r.status_code, 200, r.content[:300])

    def post(self, who, org, name):
        return authed_client(who).post(f'{BILL_TO}?organisation={org.code}',
                                       {'bill_to_name': name, 'address': '1 Test Road', 'emails': []}, format='json')

    def test_the_gate(self):
        for who, may in ((self.payer, True), (self.viewer, False), (self.lead, True), (self.boss, True),
                         (self.other_payer, True)):
            with self.subTest(who=who.pk):
                self.assertEqual(surface_gates.may_write_billing(_fresh(who)), may)
        self.assertTrue(surface_gates.may_read_billing(_fresh(self.payer)))     # approve implies view

    def test_given_the_switch_in_the_same_organisation_writes(self):
        self.assertEqual(self.post(self.payer, self.org, 'Given').status_code, 200)
        self.assertEqual(OrgBillingDetails.objects.get(organisation=self.org).bill_to_name, 'Given')

    def test_without_the_switch_is_refused(self):
        self.assertEqual(self.post(self.viewer, self.org, 'Viewer').status_code, 403)
        self.assertFalse(OrgBillingDetails.objects.filter(organisation=self.org).exists())

    def test_another_organisation_is_refused(self):
        self.assertEqual(self.post(self.other_payer, self.org, 'Other').status_code, 404)
        self.assertFalse(OrgBillingDetails.objects.filter(organisation=self.org).exists())

    def test_the_org_admin_and_the_super_still_write(self):
        self.assertEqual(self.post(self.lead, self.org, 'Lead').status_code, 200)
        self.assertEqual(self.post(self.boss, self.org, 'Boss').status_code, 200)
        self.assertEqual(OrgBillingDetails.objects.get(organisation=self.org).bill_to_name, 'Boss')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class PlatformSponsors(TestCase):
    """`may_approve_platform_sponsors`: vet a sponsor ACCOUNT, publish the sponsor terms. A `Sponsor` belongs to
    no organisation (D6), so there is no other-organisation case: the switch is the platform power itself."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.boss = make_admin('super', super_admin=True)
        cls.given = make_admin('admin', owning_org=cls.org)
        cls.approver = make_admin('admin', owning_org=cls.org)
        cls.pending = Sponsor.objects.create(supabase_user_id='td965-sp', name='New', email='new@example.test',
                                             status='pending')

    def setUp(self):
        for who, keys in ((self.given, ('sponsors.approve', 'sponsors.platform_approve')),
                          (self.approver, ('sponsors.approve',))):
            r = _patch(self.lead, who, [*_stored(who), *keys])
            self.assertEqual(r.status_code, 200, r.content[:300])

    def review(self, who):
        return authed_client(who).post(f'/api/v1/admin/sponsors/{self.pending.pk}/review/', {'action': 'approve'},
                                       format='json')

    def test_the_gate(self):
        for who, may in ((self.given, True), (self.approver, False), (self.lead, True), (self.boss, True)):
            with self.subTest(who=who.pk):
                self.assertEqual(surface_gates.may_approve_platform_sponsors(_fresh(who)), may)
        self.assertTrue(st.opens_door(_fresh(self.given), 'sponsors_platform'))

    def test_without_the_switch_is_refused(self):
        self.assertEqual(self.review(self.approver).status_code, 403)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, 'pending')

    def test_given_the_switch_vets(self):
        self.assertEqual(self.review(self.given).status_code, 200)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, 'approved')

    def test_the_org_admin_still_vets(self):
        self.assertEqual(self.review(self.lead).status_code, 200)


class Migration0107(TestCase):
    def test_the_frozen_constants_equal_the_live_ones(self):
        self.assertEqual(M.MENTOR_ENTRIES, tuple(sp.MENTOR_ENTRIES))
        for change, view in M.PAIRS:
            with self.subTest(change=change):
                self.assertIn(change, v2.CATALOGUE_V2)
                self.assertIn(view, v2.with_implied_views([change]))
                self.assertIn(view, v2.ORG_ADMIN_V2)
                self.assertIn(view, v2.GRANTABLE_V2)

    def test_plan_row(self):
        self.assertIsNone(M.plan_row('super', ['settings.edit']))
        self.assertIsNone(M.plan_row('org_admin', None))
        self.assertIsNone(M.plan_row('admin', ['settings.view', 'settings.edit']))
        self.assertEqual(M.plan_row('admin', ['programmes.edit', 'settings.edit', 'mentor.stored', 'mentor.assigned']),
                         ('edit', ['programmes.edit', 'settings.edit', 'mentor.stored', 'mentor.assigned'],
                          ['programmes.edit', 'settings.edit', 'settings.view', 'programmes.view', 'mentor.stored',
                           'mentor.assigned']))
        self.assertEqual(list(ORG_ADMIN_MIGRATED), M.with_views(list(ORG_ADMIN_PRE_TD965)))

    def test_forward_is_idempotent_and_reverse_puts_back_only_untouched_rows(self):
        from django.apps import apps
        org = make_org()
        lead = make_admin('org_admin', owning_org=org, pre_td965=True)
        member = make_admin('admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=member.pk).update(permissions=['settings.edit', 'mentor.stored'])
        moved = make_admin('admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=moved.pk).update(permissions=['programmes.edit'])
        done = make_admin('admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=done.pk).update(permissions=['settings.edit', 'settings.view'])
        null = make_admin('org_admin', owning_org=org, pre_td965=True)
        PartnerAdmin.objects.filter(pk=null.pk).update(permissions=None)
        StaffPermissionChange.objects.all().delete()

        changed = M.store_settings_views(apps, None)
        self.assertEqual(sorted(changed), sorted([lead.pk, member.pk, moved.pk]))
        self.assertEqual(_stored(lead), list(ORG_ADMIN_MIGRATED))
        self.assertEqual(_stored(member), ['settings.edit', 'settings.view', 'mentor.stored'])
        self.assertEqual(_stored(done), ['settings.edit', 'settings.view'])
        self.assertIsNone(_stored(null))
        self.assertEqual(StaffPermissionChange.objects.filter(changed_by_role='migration').count(), 3)
        self.assertEqual(M.store_settings_views(apps, None), [])

        PartnerAdmin.objects.filter(pk=moved.pk).update(permissions=['programmes.edit', 'programmes.view', 'x'])
        back = M.take_back_settings_views(apps, None)
        self.assertEqual(sorted(back), sorted([lead.pk, member.pk]))
        self.assertEqual(_stored(lead), list(ORG_ADMIN_PRE_TD965))
        self.assertEqual(_stored(member), ['settings.edit', 'mentor.stored'])
        self.assertEqual(_stored(moved), ['programmes.edit', 'programmes.view', 'x'])
        self.assertEqual(list(StaffPermissionChange.objects.values_list('target_id', flat=True)), [moved.pk])
