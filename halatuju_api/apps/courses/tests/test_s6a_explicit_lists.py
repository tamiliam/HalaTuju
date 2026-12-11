"""ACCESS-BY-SWITCHES S6a-3 (6 Dec 2026): every writer stores an explicit list; NULL keeps its meaning.

Lead's design change (6 Dec): in S6a a team role's keys are WRITTEN as a list, the preset too, but NULL
still READS as the role's preset (`resolve`, `team_holding`'s NULL half). D1 fills the old NULLs on the
owner's yes; only the later "S6a-flip" makes NULL mean no switches (`docs/plans/s6a-deploy-order.md`).
`is_custom` compares the list, so the preset written out is not "custom".
"""
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses import staff_tables
from apps.courses.models import PartnerAdmin
from apps.courses.tests.test_m1a_archive_restore import _Base, no_group
from apps.scholarship import staff_lifecycle, staff_permissions_admin, staff_tables_admin
from apps.scholarship.tests.factories import make_admin


def _signed(role, org, **kw):
    return make_admin(role, owning_org=org, first_seen_at=timezone.now(), **kw)


def _stored(admin):
    return PartnerAdmin.objects.values_list('permissions', flat=True).get(pk=admin.pk)


class NullStillMeansThePresetTest(_Base):
    """THE PIN: S6a does not change what NULL means. Removed only by S6a-flip, after D1 and the 0-NULL check."""

    def test_a_null_team_row_resolves_to_its_label_preset(self):
        for role in sp.TEAM_ROLES:
            row = make_admin(role, owning_org=self.org, pre_m2b=True, permissions=None)
            self.assertIsNone(_stored(row), role)
            self.assertEqual(sp.resolve(row), sp.preset_for(role), role)
            self.assertFalse(sp.is_custom(row), role)

    def test_team_holding_still_counts_a_null_row(self):
        row = make_admin('reviewer', owning_org=self.org, permissions=None)
        self.assertTrue(PartnerAdmin.objects.filter(sp.team_holding(['review']), pk=row.pk).exists())

    def test_the_written_preset_reads_exactly_as_null(self):
        for role in sp.TEAM_ROLES:
            null = make_admin(role, owning_org=self.org, pre_m2b=True, permissions=None)
            listed = make_admin(role, owning_org=self.org, pre_m2b=True, permissions=list(sp.preset_for(role)))
            self.assertEqual(sp.resolve(listed), sp.resolve(null), role)
            self.assertEqual(v2.stored_v2(listed), v2.stored_v2(null), role)
            self.assertFalse(sp.is_custom(listed), role)


class IsCustomTest(_Base):
    def test_the_preset_in_any_order_is_not_custom(self):
        # S6c (TD-663): `qc` has no preset of its own now (a leftover qc row is weighed as the Reviewer it reads
        # as), so the multi-key preset in reverse order is the Admin's.
        row = make_admin('admin', owning_org=self.org, pre_m2b=True,
                         permissions=list(reversed(sp.preset_for('admin'))))
        self.assertFalse(sp.is_custom(row))

    def test_a_different_list_is_custom(self):
        self.assertTrue(sp.is_custom(make_admin('qc', owning_org=self.org, permissions=['qc'])))
        self.assertTrue(sp.is_custom(make_admin('reviewer', owning_org=self.org, permissions=['review', 'qc'])))

    def test_a_stored_list_equal_to_its_preset_loses_the_custom_badge(self):
        """S6a review N5, a KNOWN DISPLAY CHANGE (CHANGELOG, `s6a-deploy-order.md`, owner's phone check): a row
        whose stored list is exactly its role's preset (e.g. finance `['payments_approve']`) read as "Custom"
        before S6a, because any non-NULL list did. It does not now. Its keys do not change; only the badge
        goes. (`pre_m2b`: the stored list exactly as given, with no data-step key added by the factory.)"""
        # S6c (TD-663): `qc` and `finance` have no preset of their own now (before: in this loop); a leftover row
        # is weighed against its successor's, so `finance` `['payments_approve']` shows "Custom" again, exactly
        # as the Admin D3 makes of it. Its keys do not change (below); only the badge.
        for role in ('reviewer', 'admin'):
            with self.subTest(role=role):
                row = make_admin(role, owning_org=self.org, permissions=list(sp.preset_for(role)), pre_m2b=True)
                self.assertEqual(row.permissions, list(sp.preset_for(role)))
                self.assertFalse(sp.is_custom(row))
                self.assertEqual(sp.resolve(row), sp.preset_for(role))
                self.assertEqual(sp.preset_diff(row), sp.preset_diff(make_admin(role, owning_org=self.org,
                                                                                pre_m2b=True)))
        for role, keys in sp.LEGACY_PRESETS.items():
            with self.subTest(leftover=role):
                row = make_admin(role, owning_org=self.org, permissions=list(keys), pre_m2b=True)
                self.assertEqual(sp.resolve(row), tuple(keys))   # its own keys, read as they were


class WritersStoreAListTest(_Base):
    def test_an_invitation_writes_the_preset_for_every_team_role(self):
        for role in sp.TEAM_ROLES:
            keys = staff_tables.invite_permissions(role)
            self.assertIsInstance(keys, list, role)
        self.assertEqual(staff_tables.invite_permissions('reviewer'), ['review'])
        self.assertIsNone(staff_tables.invite_permissions('finance'))   # S6c: a retired label, no new invitation
        self.assertIsNone(staff_tables.invite_permissions(PartnerAdmin.MENTOR_ROLE))   # not a team role

    def test_no_group_joins_reviewers_with_a_list(self):
        t = no_group(_signed('reviewer', self.org))
        staff_tables_admin.change(t.pk, 'reviewers', 'add', by=self.lead)
        self.assertEqual(_stored(t), ['review'])

    def test_an_add_and_a_remove_store_lists(self):
        t = _signed('reviewer', self.org)
        staff_tables_admin.change(t.pk, 'admins', 'add', by=self.lead)
        self.assertIsInstance(_stored(t), list)
        staff_tables_admin.change(t.pk, 'admins', 'remove', by=self.lead)
        self.assertEqual(_stored(t), ['review'])
        t.refresh_from_db()
        self.assertFalse(sp.is_custom(t))

    def test_the_editor_saving_the_preset_stores_it(self):
        """Back to the preset from a custom set: the preset is written out, not NULL. (An UNCHANGED save writes
        nothing at all, by #39 S4 fix 10, so an old NULL row stays NULL until D1.)"""
        # S6c: on a Reviewer (before: a `qc` row, whose label has no preset of its own now).
        t = _signed('reviewer', self.org, permissions=['review', 'qc', 'scholars'])
        _target, plan = staff_permissions_admin.change_permissions(t.pk, list(sp.preset_for('reviewer')),
                                                                   by=self.lead)
        self.assertEqual(plan['stored'], list(sp.preset_for('reviewer')))
        self.assertFalse(plan['custom'])
        self.assertEqual(_stored(t), list(sp.preset_for('reviewer')))

    def test_a_role_switch_stores_a_list(self):
        t = _signed('qc', self.org)
        staff_lifecycle.change_role(t.pk, 'reviewer', by=self.lead)
        self.assertIsInstance(_stored(t), list)
