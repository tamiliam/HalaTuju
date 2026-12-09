"""Sprint S6d review round 2: three fixes, each pinned.

1. A STAFF row whose keys are NULL (its full preset; an org admin's brings Organisation admin powers and every v2
   page key) or not a list stores no Mentor switch: 409 `not_stored`, a dry run too, and the row is unchanged.
   A mentor login's NULL is the normal case and still stores the Mentor part alone. The one write value
   (`staff_permissions.stored_with_switches`, both doors and D4) fails closed when the keys outside the Mentor
   part would move.
2. A MENTOR-ONLY login leaving Mentors (Deactivate, Revoke) clears its switches; rejoining (Reactivate, a
   re-invite) reads both on, as the staff path does.
3. The staff editor's combined save logs its AUDIT lines only after its transaction commits: a refused switch
   step rolls the permission save back and logs nothing.
"""
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin
from apps.scholarship import mentor_invite, mentoring, staff_mentor, staff_permissions_admin as spa
from apps.scholarship.management.commands import store_mentor_switches as d4
from apps.scholarship.models import StaffPermissionChange
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor
from apps.scholarship.views_admin import staff as staff_views

LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


def editor(target):
    return f'/api/v1/admin/admins/{target.pk}/permissions/'


def reload(row):
    return PartnerAdmin.objects.get(pk=row.pk)


def holds(row):
    row = reload(row)
    return (tuple(sp.resolve(row)), tuple(v2.effective_v2(row)), sp.holds_org_admin_powers(row), row.permissions)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.app = _scholar()
        self.org = self.app.owning_organisation
        self.super = make_admin('super')
        self.org_admin = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now())
        mail.outbox.clear()

    def null_staff_mentor(self, role):
        row = make_admin(role, owning_org=self.org, first_seen_at=timezone.now(), permissions=None)
        _, err = staff_mentor.add(None, row)
        self.assertIsNone(err)
        PartnerAdmin.objects.filter(pk=row.pk).update(permissions=None)
        return reload(row)


class TestANullStaffRowIsRefused(_Base):
    def assertRefused(self, row, by):
        before, history = holds(row), StaffPermissionChange.objects.filter(target_id=row.pk).count()
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                r = authed_client(by).patch(editor(row), {'mentor_switches': [sp.MENTOR_LOG], 'dry_run': dry_run},
                                            format='json')
                self.assertEqual((r.status_code, r.json()['code']), (409, spa.MENTOR_NOT_STORED), r.content)
                self.assertEqual(holds(row), before)
        self.assertEqual(StaffPermissionChange.objects.filter(target_id=row.pk).count(), history)

    def test_an_org_admin_staff_mentor_on_a_null_row(self):
        row = self.null_staff_mentor('org_admin')
        self.assertTrue(sp.holds_org_admin_powers(row))
        self.assertRefused(row, self.super)
        self.assertTrue(sp.holds_org_admin_powers(reload(row)))
        self.assertEqual(sp.mentor_switches_on_record(reload(row)), sp.MENTOR_KEYS)

    def test_an_admin_label_staff_mentor_on_a_null_row(self):
        self.assertRefused(self.null_staff_mentor('admin'), self.org_admin)

    def test_saving_both_on_changes_nothing_and_is_not_refused(self):
        row = self.null_staff_mentor('admin')
        _, plan = spa.change_mentor_switches(row.pk, list(sp.MENTOR_KEYS), by=self.org_admin)
        self.assertFalse(plan['changed'])
        self.assertIsNone(reload(row).permissions)

    def test_a_mentor_login_null_row_still_stores_the_mentor_part_alone(self):
        login = mentoring._login(make_mentor(self.org, 'Test Mentor', email='r2-mentor@example.test'))
        self.assertIsNone(reload(login).permissions)
        spa.change_mentor_switches(login.pk, [sp.MENTOR_LOG], by=self.org_admin)
        self.assertEqual(reload(login).permissions, [sp.MENTOR_STORED, sp.MENTOR_LOG])

    def test_d4_refuses_the_same_rows(self):
        self.null_staff_mentor('org_admin')
        with self.assertRaises(d4.Refused):
            d4.store(apply=False, out=lambda *_: None)


class TestTheInvariant(_Base):
    def test_the_leaf_refuses_a_null_staff_row_and_a_non_list(self):
        for role, stored in (('admin', None), ('org_admin', None), ('admin', 'review'), ('mentor', 'x')):
            with self.subTest(role=role, stored=stored), self.assertRaises(ValueError):
                sp.stored_with_switches(PartnerAdmin(pk=1, role=role, permissions=stored), sp.MENTOR_KEYS)

    def test_the_leaf_keeps_every_other_key(self):
        row = PartnerAdmin(pk=1, role='reviewer', permissions=['review', sp.MENTOR_STORED, sp.MENTOR_LOG])
        self.assertEqual(sp.stored_with_switches(row, [sp.MENTOR_NOTES]), ['review', sp.MENTOR_STORED,
                                                                            sp.MENTOR_NOTES])

    def test_a_result_that_moves_another_key_fails_closed(self):
        login = mentoring._login(make_mentor(self.org, 'Test Mentor', email='r2-inv@example.test'))
        bad = [sp.MENTOR_STORED, sp.MENTOR_LOG, 'review']
        with patch('apps.courses.staff_permissions.with_mentor_switches', return_value=bad):
            with self.assertRaises(ValueError):
                sp.stored_with_switches(reload(login), [sp.MENTOR_LOG])
            with self.assertRaises(spa.PermissionChangeRefused) as caught:
                spa.change_mentor_switches(login.pk, [sp.MENTOR_LOG], by=self.org_admin)
        self.assertEqual(caught.exception.code, spa.MENTOR_NOT_STORED)
        self.assertIsNone(reload(login).permissions)


class TestAMentorOnlyLoginRejoinsWithBothOn(_Base):
    def setUp(self):
        super().setUp()
        self.mentor = make_mentor(self.org, 'Test Mentor', email='r2-rejoin@example.test')
        self.login = mentoring._login(self.mentor)

    def assertBothOn(self):
        row = reload(self.login)
        self.assertFalse(set(sp.MENTOR_ENTRIES) & set(row.permissions or []), row.permissions)
        self.assertEqual(sp.mentor_switches_on_record(row), sp.MENTOR_KEYS)

    def test_off_then_deactivate_then_reactivate(self):
        spa.change_mentor_switches(self.login.pk, [], by=self.org_admin)
        self.assertEqual(sp.mentor_switches_on_record(reload(self.login)), ())
        self.assertEqual(mentor_invite.deactivate(self.org_admin, self.mentor, reload(self.login)), (True, None))
        self.assertBothOn()
        self.mentor.refresh_from_db()
        self.assertEqual(mentor_invite.reactivate(self.org_admin, self.mentor, reload(self.login)),
                         (True, False, None))
        self.assertBothOn()

    def test_a_reactivate_clears_switches_left_on_a_deactivated_row(self):
        mentor_invite.deactivate(self.org_admin, self.mentor, reload(self.login))
        PartnerAdmin.objects.filter(pk=self.login.pk).update(permissions=[sp.MENTOR_STORED])
        self.mentor.refresh_from_db()
        mentor_invite.reactivate(self.org_admin, self.mentor, reload(self.login))
        self.assertBothOn()

    def test_off_then_revoke_then_reinvite(self):
        PartnerAdmin.objects.filter(pk=self.login.pk).update(
            first_seen_at=None, supabase_user_id=None, permissions=[sp.MENTOR_STORED])   # invited, both off
        self.assertEqual(mentor_invite.revoke_invite(self.org_admin, self.mentor, reload(self.login)), (True, None))
        self.assertBothOn()
        PartnerAdmin.objects.filter(pk=self.login.pk).update(permissions=[sp.MENTOR_STORED])
        login = reload(self.login)
        with patch('apps.courses.staff_reinvite.reissue_credential', return_value=(None, None)), \
                patch('apps.scholarship.mentor_invite.send', return_value=True):
            out = mentor_invite._reinvite(self.org_admin, login, organisation=self.org, email=login.email,
                                          name=login.name)
        self.assertIsNone(out.error)
        self.assertBothOn()


class TestTheAuditLinesWaitForTheCommit(_Base):
    def setUp(self):
        super().setUp()
        row = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(), permissions=['review'])
        _, err = staff_mentor.add(None, row)
        self.assertIsNone(err)
        self.row = reload(row)

    def send(self, body):
        with patch.object(staff_views.logger, 'info') as info:
            r = authed_client(self.org_admin).patch(editor(self.row), body, format='json')
        return r, [c.args[0] for c in info.call_args_list if c.args and 'AUDIT' in str(c.args[0])]

    def test_a_refused_switch_step_logs_nothing_and_changes_nothing(self):
        before = reload(self.row).permissions
        r, lines = self.send({'permissions': [], 'mentor_switches': ['bogus']})
        self.assertEqual((r.status_code, r.json()['code']), (400, 'unknown_permission'), r.content)
        self.assertEqual(lines, [])
        self.assertEqual(reload(self.row).permissions, before)

    def test_a_committed_combined_save_logs_both_lines(self):
        r, lines = self.send({'permissions': [], 'mentor_switches': [sp.MENTOR_LOG]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(lines), 2, lines)
        self.assertIn('staff_permissions_changed', lines[0])
        self.assertIn('staff_mentor_switches_changed', lines[1])
