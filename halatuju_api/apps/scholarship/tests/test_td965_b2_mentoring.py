"""TD-965 Phase B2 (owner ruling 13 Dec 2026): Mentoring becomes ONE switch under Scholars.

- The switch stores `mentoring.edit`, which implies the read door's `mentoring.view`: every gate keeps its meaning.
- The Mentors list (`mentors_read`) reads on Team View (the page rule).
- Migration 0108 gives `mentoring.edit` to every staff row holding `mentoring.view` without it: frozen constants
  equal the live ones, the dry run counts, forward, twice, reverse.
"""
from importlib import import_module

from django.apps import apps
from django.test import TestCase

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses import staff_tables as st
from apps.courses.models import PartnerAdmin
from apps.scholarship import mentor_invite
from apps.scholarship.models import StaffPermissionChange
from apps.scholarship.tests.factories import make_admin, make_org

M = import_module('apps.courses.migrations.0108_grant_mentoring_edit')


def _stored(a):
    return PartnerAdmin.objects.get(pk=a.pk).permissions


def _fresh(a):
    return PartnerAdmin.objects.get(pk=a.pk)


class TheSwitch(TestCase):
    def test_mentoring_edit_brings_the_read_door(self):
        self.assertIn(M.VIEW, v2.with_implied_views([M.EDIT]))
        self.assertEqual(st.DOOR_KEYS['mentoring_read'], (M.VIEW,))
        self.assertEqual(st.DOOR_KEYS['mentoring'], (M.EDIT,))

    def test_a_member_with_the_switch_reads_and_writes_mentoring(self):
        org = make_org()
        member = make_admin('admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=member.pk).update(permissions=['scholars', M.EDIT])
        member = _fresh(member)
        self.assertTrue(st.opens_door(member, 'mentoring_read'))
        self.assertTrue(st.opens_door(member, 'mentoring'))

    def test_the_mentors_list_reads_on_team_view(self):
        org = make_org()
        team = make_admin('admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=team.pk).update(permissions=['team.view'])
        reviewer = make_admin('reviewer', owning_org=org)
        PartnerAdmin.objects.filter(pk=reviewer.pk).update(permissions=['review'])
        self.assertEqual(st.DOOR_KEYS['mentors_read'], ('team.view',))
        self.assertTrue(mentor_invite.may_read(_fresh(team)))
        # A seat at Admins brings Team View (`TABLE_GRANTS`); a Reviewer outside Admins does not.
        self.assertFalse(mentor_invite.may_read(_fresh(reviewer)))


class Migration0108(TestCase):
    def test_the_frozen_constants_equal_the_live_ones(self):
        self.assertEqual(M.MENTOR_ENTRIES, tuple(sp.MENTOR_ENTRIES))
        self.assertIn(M.VIEW, v2.CATALOGUE_V2)
        self.assertIn(M.EDIT, v2.CATALOGUE_V2)
        self.assertIn(M.EDIT, v2.GRANTABLE_V2)
        self.assertIn(M.EDIT, v2.ORG_ADMIN_V2)

    def test_plan_row(self):
        self.assertIsNone(M.plan_row('super', [M.VIEW]))
        self.assertIsNone(M.plan_row('org_admin', None))
        self.assertIsNone(M.plan_row('admin', [M.VIEW, M.EDIT]))
        self.assertIsNone(M.plan_row('admin', ['team.view']))
        self.assertEqual(M.plan_row('admin', ['team.view', M.VIEW, 'mentor.stored', 'mentor.assigned']),
                         ('edit', ['team.view', M.VIEW, 'mentor.stored', 'mentor.assigned'],
                          ['team.view', M.VIEW, M.EDIT, 'mentor.stored', 'mentor.assigned']))

    def test_dry_run_forward_twice_and_reverse(self):
        org = make_org()
        viewer = make_admin('admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=viewer.pk).update(permissions=['scholars', M.VIEW, 'mentor.stored'])
        moved = make_admin('reviewer', owning_org=org)
        PartnerAdmin.objects.filter(pk=moved.pk).update(permissions=[M.VIEW])
        both = make_admin('admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=both.pk).update(permissions=[M.VIEW, M.EDIT])
        null = make_admin('org_admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=null.pk).update(permissions=None)
        StaffPermissionChange.objects.all().delete()

        self.assertEqual(M.would_change(apps), 2)
        changed = M.grant_mentoring_edit(apps, None)
        self.assertEqual(sorted(changed), sorted([viewer.pk, moved.pk]))
        self.assertEqual(_stored(viewer), ['scholars', M.VIEW, M.EDIT, 'mentor.stored'])
        self.assertEqual(_stored(moved), [M.VIEW, M.EDIT])
        self.assertEqual(_stored(both), [M.VIEW, M.EDIT])
        self.assertIsNone(_stored(null))
        self.assertEqual(StaffPermissionChange.objects.filter(changed_by_role='migration').count(), 2)
        # Twice: nothing more to write.
        self.assertEqual(M.would_change(apps), 0)
        self.assertEqual(M.grant_mentoring_edit(apps, None), [])
        self.assertEqual(StaffPermissionChange.objects.count(), 2)

        # A row changed since is left alone by the reverse, and keeps its audit row.
        PartnerAdmin.objects.filter(pk=moved.pk).update(permissions=[M.VIEW, M.EDIT, 'x'])
        back = M.take_back_mentoring_edit(apps, None)
        self.assertEqual(back, [viewer.pk])
        self.assertEqual(_stored(viewer), ['scholars', M.VIEW, 'mentor.stored'])
        self.assertEqual(_stored(moved), [M.VIEW, M.EDIT, 'x'])
        self.assertEqual(list(StaffPermissionChange.objects.values_list('target_id', flat=True)), [moved.pk])
