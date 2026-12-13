"""Sprint S6d part 1c, and part 3 (owner 10 Dec 2026: "Mentor is a role ... only one category: mentors"): EVERY
mentor's ONE switch (part 3b, owner 10 Dec 2026: "Mentor assigned students", `mentor.assigned`) on the ONE
Mentors door — a mentor login, or staff on Admins / Reviewers too.

- READ: `GET admin/mentors/<id>/` serves `switches` `{keys, held, may_change}` for any login on Mentors;
  `may_change` only where `_MentorsBase._target` passes. Beside it `history`, the Team editor's own "Changes" rows
  (`staff._permission_history`), only where `may_change`, and only rows that moved a Mentor switch (round 3).
- WRITE: `PATCH admin/mentors/<id>/switches/` `{mentor_switches: [the keys ON], dry_run?}` behind `_target`
  (`invitations.edit`: a super, or the mentor's own organisation's admin; another organisation's 404; no power
  403), through the ONE write helper (`mentor_switches_admin.change_mentor_switches`). The answer carries
  `affected_scholars`; switching off a mentor who holds current scholars is refused 409 `has_scholars` (the
  reviewer's `has_open_cases`, a dry run too). Staff on other tables also pass the Team editor's rule (3b).
- Every mentor door refuses a switched-off mentor: `test_s6d3b_mentor_assigned`.
- The Team editor (`admin/admins/<id>/permissions/`) serves and accepts no Mentor switch (part 3).
- The staff fence (`apps/courses/staff_fence.py`) is untouched.
"""
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin
from apps.scholarship import mentoring, staff_mentor
from apps.scholarship.management.commands import store_mentor_switches as d4
from apps.scholarship.models import MentorAssignment, MentoringSession, StaffPermissionChange
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor

DESK = '/api/v1/admin/scholarship/scholars/'   # S6e 1c: My students removed; the mentor's Scholars doors
ACTIVITY = '/api/v1/admin/scholarship/scholars/{}/activity/'
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Door(TestCase):
    def setUp(self):
        self.app = _scholar()
        self.org = self.app.owning_organisation
        self.org_admin = make_admin('org_admin', owning_org=self.org)
        self.mentor = make_mentor(self.org, 'Test Mentor', email='door-mentor@example.test')
        self.login = mentoring._login(self.mentor)
        mentoring.assign(self.org_admin, self.app, self.mentor, email_student=False)
        mail.outbox.clear()

    def url(self, mentor=None):
        return f'/api/v1/admin/mentors/{(mentor or self.mentor).pk}/switches/'

    def detail(self, mentor=None):
        return f'/api/v1/admin/mentors/{(mentor or self.mentor).pk}/'

    def put(self, keys, by=None, mentor=None, **extra):
        return authed_client(by or self.org_admin).patch(self.url(mentor), {'mentor_switches': keys, **extra},
                                                         format='json')

    def free(self, mentor=None):
        """End ``mentor``'s current assignments (a direct write), so the switch may go off (`has_scholars`)."""
        MentorAssignment.objects.filter(mentor=mentor or self.mentor, ended_at=None).update(ended_at=timezone.now())

    def held(self, row=None):
        return sp.mentor_switches_on_record(PartnerAdmin.objects.get(pk=(row or self.login).pk))

    def log(self):
        return authed_client(self.login).post(f'{DESK}{self.app.id}/mentoring/sessions/', {
            'met_on': timezone.localdate().isoformat(), 'mode': 'video', 'minutes': 30, 'notes': 'Met.'},
            format='json')

    def note(self):
        return authed_client(self.login).post(ACTIVITY.format(self.app.id), {'kind': 'note', 'body': 'S6d door'},
                                              format='json')


class TestWhoMayChange(_Door):
    def test_own_org_admin_changes_them(self):
        self.free()
        r = self.put([])
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json(), {'id': self.mentor.pk, 'admin_id': self.login.pk, 'dry_run': False,
                                    'changed': True, 'mentor_switches': [], 'affected_scholars': 0})
        self.assertEqual(self.held(), ())

    def test_a_super_changes_them(self):
        self.free()
        r = self.put([], by=make_admin('super', super_admin=True))
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.held(), ())

    def test_another_organisations_admin_is_404(self):
        other = make_admin('org_admin', owning_org=make_org())
        r = self.put([], by=other)
        self.assertEqual((r.status_code, r.json()['code']), (404, 'not_found'))
        self.assertEqual(self.held(), sp.MENTOR_DEFAULT_ON)

    def test_an_admin_label_without_invitations_edit_is_403(self):
        admin = make_admin('admin', owning_org=self.org)
        self.assertEqual(self.put([], by=admin).status_code, 403)
        self.assertEqual(self.held(), sp.MENTOR_DEFAULT_ON)

    def test_a_reviewer_is_403(self):
        self.assertEqual(self.put([], by=make_admin('reviewer', owning_org=self.org)).status_code, 403)
        self.assertEqual(self.held(), sp.MENTOR_DEFAULT_ON)

    def test_a_mentor_holds_no_door_even_for_themselves(self):
        r = self.put([], by=self.login)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.held(), sp.MENTOR_DEFAULT_ON)
        self.assertEqual(authed_client(self.login).get(self.detail()).status_code, 403)


class TestRefusals(_Door):
    def test_bad_bodies_and_unknown_keys(self):
        for body in ({}, {'mentor_switches': [sp.MENTOR_ASSIGNED], 'permissions': []}):
            with self.subTest(body=body):
                r = authed_client(self.org_admin).patch(self.url(), body, format='json')
                self.assertEqual((r.status_code, r.json()['code']), (400, 'bad_request'))
        self.assertEqual(self.put('mentor.assigned').json()['code'], 'bad_request')
        r = self.put(['mentor.everything'])
        self.assertEqual((r.status_code, r.json()['code']), (400, 'unknown_permission'))
        self.assertEqual(self.held(), sp.MENTOR_DEFAULT_ON)

    def test_a_revoked_login_is_not_active(self):
        PartnerAdmin.objects.filter(pk=self.login.pk).update(is_active=False)
        r = self.put([])
        self.assertEqual((r.status_code, r.json()['code']), (400, 'not_active'))
        self.assertEqual(self.held(), sp.MENTOR_DEFAULT_ON)

    def test_an_archived_login_is_out_of_reach(self):
        PartnerAdmin.objects.filter(pk=self.login.pk).update(is_active=False, archived_at=timezone.now())
        self.assertEqual(self.put([]).status_code, 404)

    def test_a_stopped_mentor_is_not_on_mentors(self):
        type(self.mentor).objects.filter(pk=self.mentor.pk).update(deactivated_at=timezone.now())
        r = self.put([])
        self.assertEqual((r.status_code, r.json()['code']), (400, 'not_a_mentor'))

    def test_a_dry_run_writes_nothing(self):
        self.free()
        r = self.put([], dry_run=True)
        self.assertEqual((r.status_code, r.json()['changed'], r.json()['dry_run']), (200, True, True))
        self.assertEqual(self.held(), sp.MENTOR_DEFAULT_ON)
        self.assertIsNone(PartnerAdmin.objects.get(pk=self.login.pk).permissions)


class TestTheReviewerMirror(_Door):
    """Switching off a mentor who holds current scholars is refused, as taking `review` from a reviewer who holds
    open cases is (409 `has_open_cases`, `open_cases=n`): 409 `has_scholars`, `affected_scholars=n`, a count only."""

    def refused(self, dry_run):
        r = self.put([], dry_run=dry_run)
        self.assertEqual((r.status_code, r.json()['code']), (409, 'has_scholars'), r.content)
        self.assertEqual(self.held(), sp.MENTOR_DEFAULT_ON)
        self.assertIsNone(PartnerAdmin.objects.get(pk=self.login.pk).permissions)
        self.assertNotIn('@', r.content.decode())                # a count only: no scholar is named
        self.assertEqual(set(r.json()), {'error', 'code', 'affected_scholars', 'scholars_now'})
        return r.json()['affected_scholars']

    def test_one_scholar_dry_run_and_save(self):
        self.assertEqual((self.refused(True), self.refused(False)), (1, 1))
        self.assertEqual(MentorAssignment.objects.filter(mentor=self.mentor, ended_at=None).count(), 1)
        self.assertEqual(self.log().status_code, 201)            # nothing moved: the mentor still works

    def test_several_scholars(self):
        for _ in range(2):
            mentoring.assign(self.org_admin, _scholar(cohort=self.app.cohort), self.mentor, email_student=False)
        self.assertEqual(self.refused(True), 3)

    def test_allowed_once_the_scholars_are_handed_to_another_mentor(self):
        self.refused(False)
        other = make_mentor(self.org, 'Other Mentor', email='door-other@example.test')
        mentoring.end(self.org_admin, self.app)
        mentoring.assign(self.org_admin, self.app, other, email_student=False)
        r = self.put([])
        self.assertEqual((r.status_code, r.json()['affected_scholars']), (200, 0), r.content)
        self.assertEqual(self.held(), ())
        r = self.put(list(sp.MENTOR_DEFAULT_ON))                       # switching ON is never blocked
        self.assertEqual((r.status_code, r.json()['changed']), (200, True))

    def test_none_held_is_zero_and_back_on_restores(self):
        self.free()
        for keys, n in (([], 0), (list(sp.MENTOR_DEFAULT_ON), 0), (list(sp.MENTOR_DEFAULT_ON), 0)):
            r = self.put(keys, dry_run=True)
            self.assertEqual((r.status_code, r.json()['affected_scholars']), (200, n))
            r = self.put(keys)
            self.assertEqual((r.status_code, r.json()['affected_scholars']), (200, n))
        self.assertEqual(self.held(), sp.MENTOR_DEFAULT_ON)
        self.assertFalse(self.put(list(sp.MENTOR_DEFAULT_ON)).json()['changed'])

    def test_the_audit_line_carries_ids_only(self):
        self.free()
        with self.assertLogs('apps.scholarship.views_admin', level='INFO') as logs:
            self.put([])
        line = next(m for m in logs.output if 'mentor_switches_changed' in m)
        self.assertIn(f'mentor={self.mentor.pk} target={self.login.pk}', line)
        self.assertIn(f'by={self.org_admin.pk}', line)
        self.assertNotIn('@', line)
        self.assertNotIn('Test Mentor', line)


class TestTheDetailRead(_Door):
    def switches(self, by):
        r = authed_client(by).get(self.detail())
        self.assertEqual(r.status_code, 200, r.content[:200])
        return r.json()['switches']

    def test_the_lead_may_change(self):
        self.free()
        self.put([])
        self.assertEqual(self.switches(self.org_admin),
                         {'keys': list(sp.MENTOR_KEYS), 'held': [], 'inactive': list(sp.MENTOR_INACTIVE),
                          'locked': [], 'may_change': True})
        self.assertTrue(self.switches(make_admin('super', super_admin=True))['may_change'])

    def test_a_reader_without_the_door_gets_no_box(self):
        """Round 3 Fix 4 (mentoring mirrors reviewing): a view-only admin label reads the mentor but gets NO box,
        as the reviewer's Permissions tab answers them 403."""
        self.assertIsNone(self.switches(make_admin('admin', owning_org=self.org)))

    def test_an_editor_on_their_own_row_sees_it_read_only(self):
        """An editor who may not change THIS person still sees the box, read-only (the reviewer's tab shows it)."""
        row = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now(), permissions=['review'])
        mentor, err = staff_mentor.add(None, row)
        self.assertIsNone(err)
        # Round 4 LOW 1: a real Mentor-switch row exists, so an empty history proves the `may_change` gate.
        StaffPermissionChange.objects.create(
            target=row, target_email=row.email, organisation_id=row.owning_organisation_id, kind='edit',
            role=row.role, before=['review', sp.MENTOR_ASSIGNED], after=['review'],
            changed_by_email='super@example.test', changed_by_role='super')
        fellow = make_admin('org_admin', owning_org=self.org)
        for by in (PartnerAdmin.objects.get(pk=row.pk), fellow):
            with self.subTest(by='self' if by.pk == row.pk else 'fellow'):
                r = authed_client(by).get(self.detail(mentor))
                self.assertEqual(r.status_code, 200, r.content[:200])
                self.assertFalse(r.json()['switches']['may_change'])
                self.assertEqual(r.json()['history'], [])
        # The same row IS served to a super, who may change it: the gate, not an empty log, hid it.
        r = authed_client(make_admin('super', super_admin=True)).get(self.detail(mentor))
        box, rows = r.json()['switches'], r.json()['history']
        self.assertTrue(box['may_change'])
        self.assertEqual(len(rows), 1)

    def test_a_revoked_login_shows_no_box(self):
        PartnerAdmin.objects.filter(pk=self.login.pk).update(is_active=False)
        self.assertIsNone(self.switches(self.org_admin))   # off Mentors while revoked (`mentors_now`)


# ── S6d part 3: ONE door for every mentor ───────────────────────────────────────────────────────────────────────
def editor(target):
    return f'/api/v1/admin/admins/{target.pk}/permissions/'


class _Staff(_Door):
    def staff_mentor(self, role, keys=('review',), assign=False):
        """A signed-in staff row (an explicit list, S6a's shape) added to Mentors; ``assign``: with a scholar."""
        row = make_admin(role, owning_org=self.org, first_seen_at=timezone.now(), permissions=list(keys))
        mentor, err = staff_mentor.add(None, row)
        self.assertIsNone(err)
        if assign:
            self.app2 = _scholar(cohort=self.app.cohort)
            mentoring.assign(self.org_admin, self.app2, mentor, email_student=False)
            mail.outbox.clear()
        return PartnerAdmin.objects.get(pk=row.pk), mentor


class TestEveryMentorOnTheOneDoor(_Staff):
    def test_a_staff_mentor_gets_the_box_and_is_changed(self):
        sup = make_admin('super', super_admin=True)
        for role, keys in (('reviewer', ['review']), ('admin', ['scholars.view']), ('org_admin', ['review'])):
            with self.subTest(role=role):
                by = sup if role == 'org_admin' else self.org_admin     # 3b: a fellow org admin's is not_editable
                row, mentor = self.staff_mentor(role, keys)
                keys = list(row.permissions)          # as stored (a lead row is written out in full)
                box = authed_client(by).get(self.detail(mentor)).json()['switches']
                self.assertEqual(box, {'keys': list(sp.MENTOR_KEYS), 'held': list(sp.MENTOR_DEFAULT_ON),
                                       'inactive': list(sp.MENTOR_INACTIVE), 'locked': [], 'may_change': True})
                r = self.put([], dry_run=True, mentor=mentor, by=by)
                self.assertEqual((r.status_code, r.json()['changed'], r.json()['dry_run']), (200, True, True))
                self.assertEqual(PartnerAdmin.objects.get(pk=row.pk).permissions, keys)
                r = self.put([], mentor=mentor, by=by)
                self.assertEqual(r.status_code, 200, r.content)
                self.assertEqual(r.json(), {'id': mentor.pk, 'admin_id': row.pk, 'dry_run': False, 'changed': True,
                                            'mentor_switches': [], 'affected_scholars': 0})
                self.assertEqual(self.held(row), ())
                # Nothing else moved: the staff keys stay, the Mentor part (the marker alone) is appended.
                self.assertEqual(PartnerAdmin.objects.get(pk=row.pk).permissions, [*keys, sp.MENTOR_STORED])

    def test_a_mentor_also_on_reviewers_holding_a_scholar_is_refused_too(self):
        row, mentor = self.staff_mentor('reviewer', assign=True)
        r = self.put([], mentor=mentor)
        self.assertEqual((r.status_code, r.json()['code'], r.json()['affected_scholars']), (409, 'has_scholars', 1))
        self.assertEqual(self.held(row), sp.MENTOR_DEFAULT_ON)

    def test_an_org_admin_may_not_change_a_fellow_org_admins_switch(self):
        """3b point 8, the reviewer mirror: the same code as for their `review` key (`not_editable`); a super may."""
        row, mentor = self.staff_mentor('org_admin')
        r = self.put([], mentor=mentor)
        self.assertEqual((r.status_code, r.json()['code']), (400, 'not_editable'))
        from apps.scholarship import staff_permissions_admin as spa
        with self.assertRaises(spa.PermissionChangeRefused) as review:      # the Team editor's rule for `review`
            spa.change_permissions(row.pk, [], by=self.org_admin)
        self.assertEqual(review.exception.code, r.json()['code'])
        self.assertFalse(authed_client(self.org_admin).get(self.detail(mentor)).json()['switches']['may_change'])
        self.assertEqual(self.held(row), sp.MENTOR_DEFAULT_ON)
        self.assertEqual(self.put([], mentor=mentor, by=make_admin('super', super_admin=True)).status_code, 200)
        self.assertEqual(self.held(row), ())

    def test_own_permissions_still_refused(self):
        row, mentor = self.staff_mentor('org_admin')
        r = self.put([], by=row, mentor=mentor)
        self.assertEqual((r.status_code, r.json()['code']), (403, 'own_permissions'))
        self.assertEqual(self.held(row), sp.MENTOR_DEFAULT_ON)
        box = authed_client(row).get(self.detail(mentor)).json()['switches']
        self.assertFalse(box['may_change'])

    def test_not_stored_still_refused(self):
        row, mentor = self.staff_mentor('admin')
        PartnerAdmin.objects.filter(pk=row.pk).update(permissions=None)
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                r = self.put([], dry_run=dry_run, mentor=mentor)
                self.assertEqual((r.status_code, r.json()['code']), (409, 'not_stored'))
                self.assertIsNone(PartnerAdmin.objects.get(pk=row.pk).permissions)

    def test_d4_covers_every_row_the_door_changes(self):
        """D4 reads the same people the door reaches (`mentors_now`): a staff mentor and a mentor login alike."""
        row, _ = self.staff_mentor('reviewer')
        ids = {a.pk for a in d4._current_mentors()}
        self.assertTrue({row.pk, self.login.pk} <= ids)
        totals = d4.store(apply=False, out=lambda *_: None)
        d4.store(apply=True, expect={k: totals[k] for k in d4.EXPECT}, out=lambda *_: None)
        self.assertEqual(PartnerAdmin.objects.get(pk=row.pk).permissions, ['review', sp.MENTOR_STORED,
                                                                           *sp.MENTOR_DEFAULT_ON])
        self.assertEqual(self.held(row), sp.MENTOR_DEFAULT_ON)


class TestTheTeamEditorHasNoMentorSwitches(_Staff):
    def test_no_box_and_the_field_is_not_taken(self):
        row, _ = self.staff_mentor('reviewer')
        client = authed_client(self.org_admin)
        self.assertNotIn('mentor', client.get(editor(row)).json())
        r = client.patch(editor(row), {'mentor_switches': []}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'bad_request'))
        r = client.patch(editor(row), {'permissions': ['review'], 'mentor_switches': []}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertNotIn('mentor_switches', r.json())
        self.assertEqual(self.held(row), sp.MENTOR_DEFAULT_ON)
        self.assertEqual(PartnerAdmin.objects.get(pk=row.pk).permissions, ['review'])


class TestTheChangesCard(_Staff):
    def history(self, by, mentor=None):
        r = authed_client(by).get(self.detail(mentor))
        self.assertEqual(r.status_code, 200, r.content[:200])
        return r.json()['switches'], r.json()['history']

    def test_a_switch_change_is_a_row_shaped_as_on_the_team_editor(self):
        row, mentor = self.staff_mentor('reviewer')
        self.assertEqual(self.history(self.org_admin, mentor)[1], [])
        r = self.put([], mentor=mentor)
        box, rows = self.history(self.org_admin, mentor)
        self.assertEqual(box['held'], r.json()['mentor_switches'])        # the PATCH answer matches the read
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['kind'], rows[0]['before'], rows[0]['after'], rows[0]['removed']),
                         ('edit', [sp.MENTOR_ASSIGNED], [], [sp.MENTOR_ASSIGNED]))
        team = authed_client(self.org_admin).get(editor(row)).json()['history']
        self.assertEqual(rows, team)

    def test_a_mentor_login_row(self):
        self.free()
        self.put([])
        _, rows = self.history(self.org_admin)
        self.assertEqual([(h['before'], h['after'], h['by_super']) for h in rows],
                         [(list(sp.MENTOR_DEFAULT_ON), [], False)])

    def test_a_supers_address_never_reaches_an_organisation(self):
        sup = make_admin('super', super_admin=True, email='hq@example.test')
        self.free()
        self.put([], by=sup)
        _, rows = self.history(self.org_admin)
        self.assertEqual((rows[0]['by'], rows[0]['by_super']), ('', True))
        _, rows = self.history(sup)
        self.assertEqual(rows[0]['by'], 'hq@example.test')

    def test_a_view_only_reader_gets_no_history(self):
        """Round 3: an admin-label reader (`mentoring.view`, no `invitations.edit`) gets no box and NO history, as
        the Team editor answers them 403; the Mentors page never leaks a person's permission log."""
        row, mentor = self.staff_mentor('reviewer')
        self.put([], mentor=mentor)
        self.seed_other_change(row)
        reader = make_admin('admin', owning_org=self.org)
        for target in (mentor, None):
            with self.subTest(mentor_login=target is None):
                if target is None:
                    self.free()
                    self.put([])
                self.assertEqual(self.history(reader, target), (None, []))
        self.assertEqual(authed_client(reader).get(editor(row)).status_code, 403)

    def seed_other_change(self, row):
        """A Team-editor change that moved NO Mentor switch (an Admins / Reviewers key only)."""
        StaffPermissionChange.objects.create(
            target=row, target_email=row.email, organisation_id=row.owning_organisation_id, kind='edit',
            role=row.role, before=['review'], after=['review', 'qc'], changed_by_email=self.org_admin.email,
            changed_by_role='org_admin')

    def test_an_editor_sees_mentoring_rows_only(self):
        """Round 3: a person on Reviewers who also mentors: their Team-editor change (a non-Mentor key) is not on
        the Mentors card; the switch change is. The Team editor still shows both."""
        row, mentor = self.staff_mentor('reviewer')
        self.seed_other_change(row)
        self.put([], mentor=mentor)
        _, rows = self.history(self.org_admin, mentor)
        self.assertEqual([(h['before'], h['after']) for h in rows], [([sp.MENTOR_ASSIGNED], [])])
        team = authed_client(self.org_admin).get(editor(row)).json()['history']
        self.assertEqual(len(team), 2)

    def test_a_mentor_login_row_still_shows_to_an_editor(self):
        sup = make_admin('super', super_admin=True)
        self.free()
        self.put([], by=sup)
        for by in (self.org_admin, sup):
            with self.subTest(by=by.role):
                box, rows = self.history(by)
                self.assertTrue(box['may_change'])
                self.assertEqual([(h['before'], h['after']) for h in rows], [(list(sp.MENTOR_DEFAULT_ON), [])])

    def test_no_box_no_history(self):
        self.free()
        self.put([])
        # Another organisation: 404, nothing served.
        r = authed_client(make_admin('org_admin', owning_org=make_org())).get(self.detail())
        self.assertEqual(r.status_code, 404)
        self.assertNotIn('history', r.json())
        # A caller who opens the mentor but is shown no box (a revoked login, a stopped mentor): no history.
        PartnerAdmin.objects.filter(pk=self.login.pk).update(is_active=False)
        self.assertEqual(self.history(self.org_admin), (None, []))
        PartnerAdmin.objects.filter(pk=self.login.pk).update(is_active=True)
        type(self.mentor).objects.filter(pk=self.mentor.pk).update(deactivated_at=timezone.now())
        self.assertEqual(self.history(self.org_admin), (None, []))
        # No Mentors reader at all (a reviewer): 403, nothing served.
        r = authed_client(make_admin('reviewer', owning_org=self.org)).get(self.detail())
        self.assertEqual(r.status_code, 403)
        self.assertNotIn('history', r.json())
