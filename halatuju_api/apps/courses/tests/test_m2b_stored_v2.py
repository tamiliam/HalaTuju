"""Sprint M2b (decisions D2-D6, 2026-11-12): v2 page keys are STORED in `PartnerAdmin.permissions`.

Pinned here: the admin preset is derived (no money, no lead-only key); exactly the preset is grantable;
`stored_v2` reads only grantable keys; the OLD readers (`clean`, `resolve`, `holders`, `team_holding`,
the payment chain) never see a v2 key, so the old image is safe on rows 0097 has written; the label
seats nobody by itself, so an `admin` row the data step has not reached LOSES Admins (the step is
required).
"""
from importlib import import_module

from django.test import TestCase
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses import staff_tables as st
from apps.courses.models import PartnerAdmin
from apps.scholarship.tests.factories import make_admin, make_org
_M0097 = import_module('apps.courses.migrations.0097_store_admin_v2_keys')   # M2b: same app


class AdminPreset(TestCase):
    def test_it_is_the_two_door_sets_in_catalogue_order(self):
        self.assertEqual(set(v2.ADMIN_PRESET_V2), {*v2.ORG_READ_V2, *v2.ADMIN_WORK_V2})
        self.assertEqual(v2.ADMIN_PRESET_V2, v2.v2_order(v2.ADMIN_PRESET_V2))
        self.assertEqual(len(v2.ADMIN_PRESET_V2), len(set(v2.ADMIN_PRESET_V2)))

    def test_it_holds_no_money_no_lead_only_and_no_never_grantable_key(self):
        for key in v2.ADMIN_PRESET_V2:
            with self.subTest(key=key):
                group, _page, _tier, lead_only = v2.CATALOGUE_V2[key]
                self.assertNotEqual(group, v2.MONEY)
                self.assertFalse(lead_only)
                self.assertNotIn(key, v2.NEVER_GRANTABLE)
                self.assertNotIn(key, v2.ALIAS_V2)

    def test_the_preset_is_grantable(self):
        # M3c (A9): the lead-only keys are grantable too, so the preset is now a part of the set.
        self.assertTrue(set(v2.ADMIN_PRESET_V2) < set(v2.GRANTABLE_V2))

    def test_the_label_presets(self):
        # S6c (TD-663): `finance` left the presets; a leftover finance row is weighed against the Admin's (its
        # Custom badge and chips only: `V2_PRESETS` opens no door). Before: + 'finance': ORG_READ_V2.
        self.assertEqual(v2.V2_PRESETS, {'admin': v2.ADMIN_PRESET_V2})

    def test_the_label_grant_and_the_label_seat_are_gone(self):
        self.assertFalse(hasattr(v2, 'LABEL_GRANTS'))
        self.assertFalse(hasattr(st, 'ADMIN_ROLES'))

    def test_an_invited_admin_starts_with_it(self):
        self.assertEqual(st.invite_permissions('admin'), ['see_all', 'scholars', *v2.ADMIN_PRESET_V2])
        self.assertEqual(st.invite_permissions('reviewer'), ['review'])   # S6a: the preset as a list


class Refusals(TestCase):
    def test_never_grantable_keys_are_catalogue_keys_and_lead_only(self):
        # TD-965 (owner 12 Dec): every power can be given; nothing is never-grantable any more
        self.assertEqual(set(v2.NEVER_GRANTABLE), set())
        for key in v2.NEVER_GRANTABLE:
            self.assertTrue(v2.CATALOGUE_V2[key][3], key)

    def test_every_catalogue_key_has_one_answer(self):
        # M3c (A9): 'lead_only' is no longer an answer; a lead-only key is grantable.
        for key in v2.CATALOGUE_V2:
            with self.subTest(key=key):
                reason = v2.refusal_reason(key)
                if key in v2.NEVER_GRANTABLE:
                    self.assertEqual(reason, 'never_grantable')
                elif key in v2.EDIT_ALIAS_OLD:
                    self.assertIsNone(reason)             # TD-965 A3: offered, stored as its old key
                    self.assertNotIn(key, v2.GRANTABLE_V2)
                elif key in v2.ALIAS_V2 and key not in v2.VIEW_ALONE:
                    self.assertEqual(reason, 'alias')     # M4a, A3: the View switches alone are stored
                else:
                    self.assertIsNone(reason)
                    self.assertIn(key, v2.GRANTABLE_V2)

    def test_the_aliases_are_what_an_old_key_already_means(self):
        meant = {k for keys in v2.ALIASES.values() for k in keys}
        self.assertEqual(set(v2.ALIAS_V2), meant & set(v2.CATALOGUE_V2))
        self.assertIn('students.view', v2.ALIAS_V2)
        self.assertIn('payments.approve', v2.ALIAS_V2)


class StoredV2(TestCase):
    def _row(self, role, permissions):
        return PartnerAdmin(role=role, permissions=permissions, is_active=True, first_seen_at=timezone.now())

    def test_null_and_non_list_store_none(self):
        self.assertEqual(v2.stored_v2(self._row('admin', None)), ())
        self.assertEqual(v2.stored_v2(self._row('admin', {'team.view': True})), ())
        self.assertEqual(v2.stored_v2(None), ())

    def test_only_grantable_keys_in_catalogue_order(self):
        # TD-965: `billing.edit` is storable now (a givable power); `payments.prepare` (an alias) still is not.
        row = self._row('reviewer', ['mentoring.edit', 'review', 'team.view', 'billing.edit', 'payments.prepare',
                                     'students.view', 'manage_team', 'nonsense', 7])
        self.assertEqual(v2.stored_v2(row), ('team.view', 'billing.edit', 'mentoring.edit'))

    def test_a_stored_page_key_opens_its_page_view_and_counts(self):
        row = self._row('reviewer', ['review', 'surveys.edit'])
        held = set(v2.effective_v2(row))
        self.assertTrue({'surveys.edit', 'surveys.view'} <= held)


class OrgAdminVocabulary(TestCase):
    """Sprint M3a (A1, A2, A3): the organisation admin's stored set and what the role still gives."""

    def test_the_stored_v2_set_is_every_catalogue_key_less_never_grantable_and_aliases(self):
        # TD-965: less the powers' keys too (held through the powers, never stored on the row)
        expected = tuple(k for k in v2.CATALOGUE_V2 if k not in v2.NEVER_GRANTABLE and k not in v2.ALIAS_V2
                         and k not in v2.POWER_KEYS_V2)
        self.assertEqual(v2.ORG_ADMIN_V2, expected)
        # M3c (D5): + scholars.approve; TD-921: + students.manage; TD-965: + settings.view, programmes.view
        self.assertEqual(len(v2.ORG_ADMIN_V2), 29)
        self.assertEqual(v2.ORG_ADMIN_SET, (*sp.ORG_ADMIN_KEYS, *v2.ORG_ADMIN_V2))

    def test_what_the_role_gives(self):
        self.assertEqual(sp.LEAD_BY_ROLE, ('manage_team',))
        # TD-965: the powers' keys (was the two never-grantable keys, now among them)
        self.assertEqual(v2.LEAD_BY_ROLE_V2, v2.POWER_KEYS_V2)
        self.assertEqual(v2.POWER_KEYS_V2, ('team.edit', 'billing.edit', 'billing.approve', 'requests.approve',
                                            'sponsors.platform_approve'))
        for key in v2.LEAD_BY_ROLE_V2:
            self.assertIn(key, v2.CATALOGUE_V2)
            self.assertNotIn(key, v2.ORG_ADMIN_V2)
        # M4a (TD-620): the five money keys by role are gone; the Payments reach comes with the key.
        self.assertFalse(hasattr(v2, 'LEAD_MONEY_UNTIL_M4'))
        self.assertEqual(v2.ORG_ADMIN_KEY, sp.ORG_ADMIN_KEY)
        self.assertNotIn(v2.ORG_ADMIN_KEY, v2.CATALOGUE_V2)

    def test_the_grantable_set_is_the_org_admin_set_plus_payments_view(self):
        # M3c (A9): an org admin may give every key they store (A12 asks that they hold it). M4a: plus the
        # team View switch `payments.view` (an org admin stores no Payments switch; Q3).
        # TD-965: + the powers' keys (`POWER_KEYS_V2`), which an org admin holds through the powers, never stored.
        # TD-965 A3: + `spending.view`, the Spending page's View stored alone (`VIEW_ALONE`).
        self.assertEqual(set(v2.GRANTABLE_V2), {*v2.ORG_ADMIN_V2, *v2.VIEW_ALONE, *v2.POWER_KEYS_V2})
        self.assertEqual(len(v2.GRANTABLE_V2), 36)      # TD-921: + students.manage; TD-965: + 7; A3: + 1
        self.assertEqual(tuple(k for k in v2.GRANTABLE_V2 if k not in v2.VIEW_ALONE and k not in v2.POWER_KEYS_V2),
                         tuple(v2.ORG_ADMIN_V2))

    def test_stored_v2_reads_nothing_for_an_org_admin(self):
        # S6c (TD-632): the lead tier is the open Organisation admin membership, so a saved, joined row.
        row = make_admin('org_admin', first_seen_at=timezone.now())   # S6b A2: a member
        row.permissions = list(v2.ORG_ADMIN_SET)
        self.assertEqual(v2.stored_v2(row), ())
        self.assertTrue(set(v2.ORG_ADMIN_V2) <= set(v2.effective_v2(row)))

    def test_org_admin_list_puts_review_first_and_keeps_every_other_key(self):
        row = PartnerAdmin(role='org_admin', permissions=['see_all', 'review', 'team.view'])
        self.assertEqual(v2.org_admin_list(row, review=True), ['review', 'see_all', 'team.view'])
        self.assertEqual(v2.org_admin_list(row, review=False), ['see_all', 'team.view'])
        null = PartnerAdmin(role='org_admin', permissions=None)
        # M4a: a NULL row reads as holding Organisation admin powers, so its written list keeps the key.
        self.assertEqual(v2.org_admin_list(null, review=True), ['review', *v2.ORG_ADMIN_FULL])
        self.assertEqual(v2.org_admin_list(null, review=False), list(v2.ORG_ADMIN_FULL))


class OldReadersIgnoreV2(TestCase):
    """The old image's compat (migrate-first, the 0095 precedent): v2 keys in a list change nothing it reads."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()

    def test_clean_drops_every_v2_key(self):
        self.assertEqual(sp.clean([*v2.CATALOGUE_V2, 'see_all']), ('see_all',))
        self.assertEqual(sp.clean(list(v2.ADMIN_PRESET_V2)), ())

    def test_resolve_reads_the_old_part_only(self):
        a = make_admin('admin', owning_org=self.org)          # the post-0097 shape
        self.assertEqual(sp.resolve(a), sp.preset_for('admin'))
        self.assertTrue(set(v2.ADMIN_PRESET_V2) <= set(a.permissions))

    def test_holders_and_team_holding_ignore_v2(self):
        only_v2 = make_admin('reviewer', owning_org=self.org, permissions=['review', *v2.ADMIN_PRESET_V2])
        for key in sp.CATALOGUE:
            if key == 'review':
                continue
            with self.subTest(key=key):
                self.assertNotIn(only_v2, sp.holders(self.org, key))
        self.assertFalse(PartnerAdmin.objects.filter(sp.team_holding(['see_all', 'spending']),
                                                     pk=only_v2.pk).exists())
        self.assertTrue(PartnerAdmin.objects.filter(sp.team_holding(['review']), pk=only_v2.pk).exists())

    def test_the_payment_chain_ignores_v2(self):
        fin = make_admin('finance', owning_org=self.org, permissions=['payments_approve'])
        self.assertTrue(set(v2.ORG_READ_V2) <= set(fin.permissions))   # 0097's finance shape
        self.assertEqual([a.pk for a in sp.holders(self.org, 'payments_approve')], [fin.pk])
        self.assertFalse(any(fin.has_perm(k) for k in ('payments_prepare', 'payments_check', 'spending')))


class TheLabelSeatsNobody(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()

    def test_an_unmigrated_admin_with_no_admin_key_loses_admins(self):
        # PINNED: the data step is required. Before M2b this row sat at Admins by its label alone.
        a = make_admin('admin', owning_org=self.org, permissions=['review'], pre_m2b=True)
        self.assertEqual(st.tables(a), ('reviewers',))
        self.assertFalse(st.may_read_org(a))
        self.assertFalse(st.may_do_admin_work(a))
        before, after = _M0097.plan_row(a.pk, a.role, a.is_active, a.permissions, row_id=None)
        PartnerAdmin.objects.filter(pk=a.pk).update(permissions=after)
        a.refresh_from_db()
        # S6b, owner Q8: the keys open the pages but seat nobody; the D1 seed (run after 0097) records the
        # row JOINED to Admins. Before S6b the stored keys seated it here.
        self.assertEqual(st.tables(a), ('reviewers',))
        self.assertTrue(st.may_read_org(a) and st.may_do_admin_work(a))

    def test_a_stored_v2_key_seats_at_admins_and_an_unstorable_one_does_not(self):
        rev = make_admin('reviewer', owning_org=self.org, permissions=['review', 'sponsors.view'])
        self.assertTrue(st.in_admins(rev))
        # TD-965: `billing.edit` is storable now; an alias spelling (`payments.prepare`) still is not
        bad = make_admin('reviewer', owning_org=self.org, permissions=['review', 'payments.prepare'])
        self.assertFalse(st.in_admins(bad))
        self.assertNotIn('payments.prepare', v2.effective_v2(bad))

    def test_an_inactive_row_sits_nowhere(self):
        a = make_admin('admin', owning_org=self.org, is_active=False,
                       permissions=['see_all', *v2.ADMIN_PRESET_V2])
        self.assertEqual(st.tables(a), ())
