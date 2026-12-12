"""Sprint S6d part 1 (owner Q6, TD-919), part 3b (owner 10 Dec 2026): the ONE Mentor switch.

- "Mentor assigned students" (`mentor.assigned`), on by default, the reviewer's "Review assigned students". Off,
  every mentor door refuses (`mentor_desk.mentor_of`; each door: `test_s6d3b_mentor_assigned`).
- A switch acts only on top of an assignment; keys on a row with no assignment grant nothing.
- Nobody changes: an unstored row (no `mentor.stored` marker) reads as on.
- An off switch stays off through a relabel, an editor save and a D4 re-run.
- The ONE write (`change_mentor_switches`, behind the Mentors door) accepts the keys for a person on Mentors and
  refuses them for anyone else. S6d part 3: the Team editor serves and accepts none.
- D4 (`store_mentor_switches`): a dry run by default; --apply needs the counts; a second run writes nothing.
"""
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin
from apps.scholarship import mentor_switches_admin as msa, mentoring, staff_permissions_admin as spa
from apps.scholarship.management.commands import store_mentor_switches as d4
from apps.scholarship.models import MentorAssignment
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor

DESK = '/api/v1/admin/scholarship/scholars/'   # S6e 1c: My students removed; the mentor's Scholars doors
ACTIVITY = '/api/v1/admin/scholarship/scholars/{}/activity/'
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


def editor(target):
    return f'/api/v1/admin/admins/{target.pk}/permissions/'


def door(target):
    """The ONE Mentors door for ``target``'s switches (S6d part 3)."""
    return f'/api/v1/admin/mentors/{target.mentor_id}/switches/'


class TestTheSwitchesOnARecord(TestCase):
    """The leaf rules, without a database row's history."""

    def test_unstored_reads_as_on(self):
        for stored in (None, [], ['scholars.view']):
            row = PartnerAdmin(role='mentor', permissions=stored)
            self.assertEqual(sp.mentor_switches_on_record(row), sp.MENTOR_DEFAULT_ON)

    def test_with_the_marker_a_missing_key_is_off(self):
        self.assertEqual(sp.MENTOR_DEFAULT_ON, ('mentor.assigned',))
        self.assertTrue(sp.mentor_assigned_on(PartnerAdmin(role='mentor', permissions=None)))
        self.assertTrue(sp.mentor_assigned_on(PartnerAdmin(role='mentor', permissions=[sp.MENTOR_STORED,
                                                                                       sp.MENTOR_ASSIGNED])))
        self.assertFalse(sp.mentor_assigned_on(PartnerAdmin(role='mentor', permissions=[sp.MENTOR_STORED])))

    def test_a_null_row_all_on_stays_null_and_never_loses_its_preset(self):
        self.assertIsNone(sp.with_mentor_switches(None, sp.MENTOR_DEFAULT_ON, may_be_null=True))
        with self.assertRaises(ValueError):
            sp.with_mentor_switches(None, (), may_be_null=True)

    def test_a_rebuilt_list_keeps_the_mentor_part(self):
        old = ['scholars.view', sp.MENTOR_STORED, sp.MENTOR_ASSIGNED]
        self.assertEqual(sp.keep_mentor_part(old, ['team.view']), ['team.view', sp.MENTOR_STORED, sp.MENTOR_ASSIGNED])
        self.assertEqual(sp.keep_mentor_part(['scholars.view'], ['team.view']), ['team.view'])
        self.assertIsNone(sp.keep_mentor_part(None, None))

    def test_the_keys_are_outside_the_page_catalogue(self):
        for key in (*sp.MENTOR_KEYS, sp.MENTOR_STORED):
            self.assertNotIn(key, v2.V2_KEYS)
            self.assertFalse(key.startswith('mentoring.'))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.app = _scholar()
        self.org = self.app.owning_organisation
        self.org_admin = make_admin('org_admin', owning_org=self.org)
        self.mentor = make_mentor(self.org, 'Test Mentor', email='mentor@example.test')
        self.login = mentoring._login(self.mentor)
        mentoring.assign(self.org_admin, self.app, self.mentor, email_student=False)
        mail.outbox.clear()

    def switch(self, keys, target=None, by=None):
        """Through the ONE write (`change_mentor_switches`); its HTTP door is the Mentors door
        (`test_s6d_mentor_switches_door`)."""
        keys = keys if isinstance(keys, str) else list(keys)
        return msa.change_mentor_switches((target or self.login).pk, keys, by=by or self.org_admin)

    def free(self):
        """End the mentor's current assignments (a direct write), so the switch may go off (`has_scholars`)."""
        MentorAssignment.objects.filter(mentor=self.mentor, ended_at=None).update(ended_at=timezone.now())

    def log(self):
        return authed_client(self.login).post(f'{DESK}{self.app.id}/mentoring/sessions/', {
            'met_on': timezone.localdate().isoformat(), 'mode': 'video', 'minutes': 30, 'notes': 'Met.'},
            format='json')

    def note(self):
        return authed_client(self.login).post(ACTIVITY.format(self.app.id), {'kind': 'note', 'body': 'S6d'},
                                              format='json')

    def reload(self):
        return PartnerAdmin.objects.get(pk=self.login.pk)


class TestNobodyChanges(_Base):
    def test_an_unstored_mentor_logs_notes_and_reads(self):
        """A mentor with NO marker can do everything (3b point 7)."""
        self.assertIsNone(self.reload().permissions)
        self.assertEqual(self.log().status_code, 201)
        self.assertEqual(self.note().status_code, 201)
        self.assertEqual(authed_client(self.login).get(f'{DESK}{self.app.id}/').status_code, 200)
        self.assertEqual(msa.mentor_editor(self.reload())['held'], list(sp.MENTOR_DEFAULT_ON))


class TestTheSwitchGates(_Base):
    def test_off_is_refused_while_scholars_are_held(self):
        with self.assertRaises(spa.PermissionChangeRefused) as caught:
            self.switch([])
        self.assertEqual((caught.exception.code, caught.exception.extra), ('has_scholars', {'affected_scholars': 1, 'scholars_now': 1}))
        self.assertEqual(self.log().status_code, 201)

    def test_off_with_none_held(self):
        self.free()
        _, plan = self.switch([])
        self.assertEqual(plan, {'before': list(sp.MENTOR_DEFAULT_ON), 'after': [], 'changed': True,
                                'affected_scholars': 0})
        self.assertEqual(authed_client(self.login).get(DESK).status_code, 403)

    def test_keys_without_an_assignment_grant_nothing(self):
        other = make_mentor(self.org, 'Other Mentor', email='other@example.test')
        login = mentoring._login(other)
        self.assertEqual(authed_client(login).post(ACTIVITY.format(self.app.id), {'kind': 'note', 'body': 'x'},
                                                   format='json').status_code, 404)

    def test_the_editor_serves_the_box(self):
        self.free()
        self.switch([])
        self.assertEqual(msa.mentor_editor(self.reload()), {'keys': list(sp.MENTOR_KEYS), 'held': [],
                                                       'inactive': list(sp.MENTOR_INACTIVE)})


class TestAnOffSwitchStaysOff(_Base):
    def test_an_editor_resave_and_a_d4_rerun_keep_it_off(self):
        self.free()
        self.switch([])
        self.switch([])
        d4.store(apply=False, out=lambda *_: None)
        self.assertEqual(sp.mentor_switches_on_record(self.reload()), ())

    def test_a_page_permissions_save_never_touches_the_mentor_part(self):
        """A mentor login's page permissions are not editable (`not_editable`); the Mentor part stays."""
        self.free()
        self.switch([])
        before = list(self.reload().permissions)
        with self.assertRaises(spa.PermissionChangeRefused):
            spa.change_permissions(self.login.pk, [], by=self.org_admin)
        self.assertEqual(self.reload().permissions, before)
        self.assertEqual(sp.mentor_switches_on_record(self.reload()), ())


class TestTheEditorRefuses(_Base):
    def refused(self, keys, **kw):
        with self.assertRaises(spa.PermissionChangeRefused) as caught:
            self.switch(keys, **kw)
        return caught.exception.code

    def test_unknown_keys_and_bad_bodies(self):
        self.assertEqual(self.refused(['mentor.everything']), 'unknown_permission')
        self.assertEqual(self.refused('mentor.assigned'), 'bad_request')

    def test_someone_not_on_mentors(self):
        reviewer = make_admin('reviewer', owning_org=self.org)
        self.assertEqual(self.refused([], target=reviewer), 'not_a_mentor')
        self.assertEqual(self.refused(['mentor.everything'], target=reviewer), 'unknown_permission')
        self.assertIsNone(PartnerAdmin.objects.get(pk=reviewer.pk).permissions)

    def test_a_mentor_cannot_switch_themselves(self):
        self.assertEqual(self.refused([], by=self.login), 'own_permissions')
        r = authed_client(self.login).patch(door(self.login), {'mentor_switches': []}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(sp.mentor_switches_on_record(self.reload()), sp.MENTOR_DEFAULT_ON)


class TestWithoutTheMentorPart(_Base):
    def test_without_mentor_part_drops_the_marker_and_the_keys(self):
        """The leaf rule a leave uses; the real leave and rejoin paths are `TestLeaveThenJoinAgain`."""
        stored = sp.without_mentor_part(['review', sp.MENTOR_STORED, sp.MENTOR_ASSIGNED])
        self.assertEqual(stored, ['review'])


class TestD4(_Base):
    def test_dry_run_writes_nothing_and_counts(self):
        totals = d4.store(apply=False, out=lambda *_: None)
        self.assertGreaterEqual(totals['mentor_logins'], 1)
        self.assertIsNone(self.reload().permissions)

    def test_apply_needs_the_counts(self):
        with self.assertRaises(CommandError):
            call_command('store_mentor_switches', '--apply')

    def test_a_count_mismatch_refuses(self):
        totals = d4.store(apply=False, out=lambda *_: None)
        wrong = {k: n + 1 for k, n in totals.items() if k in d4.EXPECT}
        with self.assertRaises(CommandError):
            d4.store(apply=True, expect=wrong, out=lambda *_: None)

    def test_apply_then_a_second_run_changes_nothing(self):
        totals = d4.store(apply=False, out=lambda *_: None)
        expect = {k: totals[k] for k in d4.EXPECT}
        d4.store(apply=True, expect=expect, out=lambda *_: None)
        once = self.reload().permissions
        self.assertEqual(sp.mentor_switches_on_record(self.reload()), sp.MENTOR_DEFAULT_ON)
        self.assertEqual(self.log().status_code, 201)
        again = d4.store(apply=False, out=lambda *_: None)
        d4.store(apply=True, expect={k: again[k] for k in d4.EXPECT}, out=lambda *_: None)
        self.assertEqual(self.reload().permissions, once)


# ── S6d part 1b: staff mentors through other tables, leave and rejoin, the editor's query budget ─────────────
def _staff(role, org, keys):
    """A signed-in staff row in its S6a shape (an explicit list), added to Mentors."""
    from apps.scholarship import staff_mentor
    row = make_admin(role, owning_org=org, first_seen_at=timezone.now(), permissions=list(keys))
    mentor, err = staff_mentor.add(None, row)
    assert err is None, err
    return PartnerAdmin.objects.get(pk=row.pk), mentor


class TestAStaffMentorsOffSwitchSurvives(_Base):
    """An off switch on a STAFF mentor survives every writer that rebuilds the list: an Add or Remove on
    Admins and on Reviewers, and a relabel. Only joining or leaving Mentors moves the Mentor part."""

    def switched_off(self, row):
        self.switch([], target=row)
        row = PartnerAdmin.objects.get(pk=row.pk)
        self.assertEqual(sp.mentor_switches_on_record(row), ())
        return row

    def assertStillOff(self, pk):
        row = PartnerAdmin.objects.get(pk=pk)
        self.assertIn(sp.MENTOR_STORED, row.permissions)
        self.assertEqual(sp.mentor_switches_on_record(row), ())
        self.assertEqual(msa.mentor_editor(row), {'keys': list(sp.MENTOR_KEYS), 'held': [],
                                                       'inactive': list(sp.MENTOR_INACTIVE)})
        self.assertFalse(set(sp.MENTOR_ENTRIES) & set(sp.resolve(row)))     # never a page or old key

    def test_add_and_remove_on_admins_and_reviewers(self):
        from apps.scholarship import staff_tables_admin
        row, _ = _staff('reviewer', self.org, ['review'])
        row = self.switched_off(row)
        for table, action in (('admins', 'add'), ('reviewers', 'remove'), ('reviewers', 'add'),
                              ('admins', 'remove')):
            with self.subTest(table=table, action=action):
                staff_tables_admin.change(row.pk, table, action, by=self.org_admin)
                self.assertStillOff(row.pk)

    def test_a_relabel_keeps_it_off(self):
        from apps.scholarship import staff_lifecycle
        for label, successor in sp.LEGACY_LABELS.items():
            with self.subTest(label=label):
                row, _ = _staff(label, self.org, list(sp.LEGACY_PRESETS[label]))
                row = self.switched_off(row)
                staff_lifecycle.change_role(row.pk, successor, by=self.org_admin)
                self.assertEqual(PartnerAdmin.objects.get(pk=row.pk).role, successor)
                self.assertStillOff(row.pk)

    def test_an_add_on_a_table_never_adds_a_mentor_part(self):
        """No gain: a staff mentor whose switches were never stored stays unstored (on) through a table
        change; a non-mentor never gets one."""
        from apps.scholarship import staff_tables_admin
        row, _ = _staff('reviewer', self.org, ['review'])
        plain = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(), permissions=['review'])
        for person in (row, plain):
            staff_tables_admin.change(person.pk, 'admins', 'add', by=self.org_admin)
            stored = PartnerAdmin.objects.get(pk=person.pk).permissions
            self.assertFalse(set(sp.MENTOR_ENTRIES) & set(stored or []), stored)


class TestLeaveThenJoinAgain(_Base):
    """Leaving Mentors clears the stored Mentor part; joining again reads the switch on."""

    def test_a_staff_mentor_stops_then_resumes(self):
        from apps.scholarship import staff_mentor
        row, mentor = _staff('reviewer', self.org, ['review'])
        self.switch([], target=row)
        self.assertEqual(sp.mentor_switches_on_record(PartnerAdmin.objects.get(pk=row.pk)), ())
        self.assertEqual(staff_mentor.stop(self.org_admin, mentor, row), (0, None))
        left = PartnerAdmin.objects.get(pk=row.pk)
        self.assertFalse(set(sp.MENTOR_ENTRIES) & set(left.permissions), left.permissions)
        self.assertEqual(left.permissions, ['review'])
        mentor.refresh_from_db()
        self.assertIsNone(staff_mentor.resume(self.org_admin, mentor, left))
        back = PartnerAdmin.objects.get(pk=row.pk)
        self.assertEqual(sp.mentor_switches_on_record(back), sp.MENTOR_DEFAULT_ON)
        self.assertEqual(msa.mentor_editor(back)['held'], list(sp.MENTOR_DEFAULT_ON))

    def test_a_staff_mentor_who_leaves_through_a_door_then_is_added(self):
        from apps.scholarship import staff_mentor
        row, mentor = _staff('reviewer', self.org, ['review'])
        self.switch([], target=row)
        staff_mentor.leave(row, by='')
        self.assertEqual(PartnerAdmin.objects.get(pk=row.pk).permissions, ['review'])
        self.assertEqual(sp.mentor_switches_on_record(PartnerAdmin.objects.get(pk=row.pk)), sp.MENTOR_DEFAULT_ON)

    def test_a_mentor_login_leaves_to_no_group_then_joins_again(self):
        from apps.scholarship import staff_mentor
        other = make_mentor(self.org, 'Second Mentor', email='second@example.test')
        login = mentoring._login(other)
        self.switch([], target=login)
        self.assertEqual(staff_mentor.remove_mentor_login(self.org_admin, other, login), (0, None))
        member = PartnerAdmin.objects.get(pk=login.pk)
        self.assertEqual((member.role, member.permissions), ('member', None))
        _, err = staff_mentor.add_member(self.org_admin, member)
        self.assertIsNone(err)
        back = PartnerAdmin.objects.get(pk=login.pk)
        self.assertEqual((back.role, back.permissions), ('mentor', None))
        self.assertEqual(sp.mentor_switches_on_record(back), sp.MENTOR_DEFAULT_ON)
        self.assertEqual(msa.mentor_editor(back)['held'], list(sp.MENTOR_DEFAULT_ON))


class TestTheTeamEditorHasNoMentorBox(_Base):
    """S6d part 3: GET /api/v1/admin/admins/<id>/permissions/ serves no Mentor box (the Mentors door does), and a
    staff mentor's GET costs what a non-mentor's of the same shape costs."""

    #: Measured 9 Dec 2026 (S6d part 1b), unchanged by part 3. Never raise it to make a change pass.
    STAFF_MENTOR_GET = 5

    def get(self, target):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        client = authed_client(self.org_admin)
        client.get(editor(target))                   # warm any per-process cache
        with CaptureQueriesContext(connection) as ctx:
            r = client.get(editor(target))
        self.assertEqual(r.status_code, 200, r.content[:200])
        return len(ctx.captured_queries), r.json()

    def test_no_box_and_no_extra_query(self):
        mentor_row, _ = _staff('reviewer', self.org, ['review'])
        plain = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(), permissions=['review'])
        n_mentor, body = self.get(mentor_row)
        n_plain, plain_body = self.get(plain)
        self.assertNotIn('mentor', body)
        self.assertNotIn('mentor', plain_body)
        self.assertEqual(n_mentor, self.STAFF_MENTOR_GET)
        self.assertEqual(n_mentor, n_plain)
