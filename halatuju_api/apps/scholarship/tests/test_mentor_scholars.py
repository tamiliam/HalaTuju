"""Sprint S1 (owner 2026-11-09, decision S1-h): a MENTOR reads the Scholars page and the full file of their
CURRENT students, read-only.

Brief `docs/plans/2026-11-09-s1-scholars-access.md`; decisions.md "S1". Pinned through the real endpoints:
  * the list is their current students only (another mentor's, an ended assignment: absent);
  * every tab of their student's file answers 200, with every control off and nothing to assign or issue;
    S6e part 1 (owner Q1, 11 Dec), a DECLARED flip: only Overview, Results, Mentoring, Growth and Surveys
    now; Money, Contract, Letters and Activity answer 404 (`_file_for(mentor_hidden=True)`),
    and the meeting log opens to staff who mentor (`test_s6e_mentor_scholars.py`);
  * ONE 404 for an ended assignment, another mentor's student, another organisation's file, their own
    application and an unknown id;
  * every write is refused — for a mentor login (`get_admin`) and for staff who mentor (`_file_for`) — BUT
    ONE (S5, owner 3 Dec): a plain activity note on their current student (`base.note_rights`);
  * no "Staff only" activity row reaches them, and the counts leave those rows out;
  * a mentor who also holds `scholars` reads the whole organisation (`scholars_scope` 'all' wins).
The sweep of every other admin route is `test_mentor_denied_everywhere.py`.
"""
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models_claim import ProfileLoginAlias
from apps.scholarship import activity, mentoring
from apps.courses.models import PartnerAdmin
from apps.scholarship.models import (
    Mentor, MentorAssignment, ModuleProgress, ScholarshipApplication, StudentActivity,
)
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_student
from apps.scholarship.tests.test_development import _module
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor
from apps.scholarship.views_admin.base import scholars_scope

API = '/api/v1/admin/scholarship/scholars/'
NO_ROW = 999999
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


def tabs(pk):
    return (f'{API}{pk}/', f'{API}{pk}/activity/', f'{API}{pk}/results/', f'{API}{pk}/money/',
            f'{API}{pk}/contract/', f'{API}{pk}/letters/', f'{API}{pk}/development/', f'{API}{pk}/surveys/',
            f'{API}{pk}/mentoring/')


def shown(pk):
    """S6e part 1 (owner Q1, 11 Dec): the doors a mentor still reads — Overview, Results, Mentoring,
    Growth and Surveys."""
    return (f'{API}{pk}/', f'{API}{pk}/results/', f'{API}{pk}/mentoring/', f'{API}{pk}/development/',
            f'{API}{pk}/surveys/')


def hidden(pk):
    """S6e part 1: the doors a mentor-only caller is answered 404 on, as for a scholar not theirs."""
    return (f'{API}{pk}/activity/', f'{API}{pk}/money/', f'{API}{pk}/contract/', f'{API}{pk}/letters/')


def writes(pk):
    return ((f'{API}{pk}/activity/', {'kind': 'note', 'body': 'x'}),
            (f'{API}{pk}/results/{NO_ROW}/review/', {'decision': 'accepted'}),
            (f'{API}{pk}/letters/', {'kind': 'general', 'language': 'en'}),
            (f'{API}{pk}/letters/preview/', {'kind': 'general', 'language': 'en'}),
            (f'{API}{pk}/letters/{NO_ROW}/resend/', {}),
            (f'{API}{pk}/mentoring/assign/', {'mentor_id': NO_ROW}),
            (f'{API}{pk}/mentoring/end/', {'reason': 'x'}),
            (f'{API}{pk}/mentoring/handle-concern/', {}),
            (f'{API}{pk}/mentoring/sessions/', {'met_on': '2026-11-01', 'mode': 'video', 'notes': 'x'}))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.app = _scholar(student=make_student(name='NUR AISYAH', contact_email='aisyah@example.invalid'))
        self.org = self.app.owning_organisation
        self.lead = make_admin('org_admin', owning_org=self.org)
        self.kavitha = make_mentor(self.org, email='kavitha@example.invalid')
        self.faizal = make_mentor(self.org, 'Faizal Hamid', email='faizal@example.invalid')
        self.login = mentoring._login(self.kavitha)
        mentoring.assign(self.lead, self.app, self.kavitha, email_student=False)
        self.theirs = _scholar(cohort=self.app.cohort)
        mentoring.assign(self.lead, self.theirs, self.faizal, email_student=False)
        mail.outbox.clear()

    def client_for(self, who=None):
        return authed_client(who or self.login)

    def staff_mentor(self, role='reviewer', **kw):
        """A STAFF member who also mentors this scholar (S7d), without the `scholars` key by default."""
        person = make_admin(role, owning_org=self.org, **{'first_seen_at': timezone.now(), **kw})   # S6b: a member
        person.mentor = Mentor.objects.create(organisation=self.org)
        person.save(update_fields=['mentor'])
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, person.mentor, email_student=False)
        mail.outbox.clear()
        return person


class TestTheMentorReadsTheirStudents(_Base):
    def test_the_list_is_their_current_students_only(self):
        ended = _scholar(cohort=self.app.cohort)
        mentoring.assign(self.lead, ended, self.kavitha, email_student=False)
        mentoring.end(self.lead, ended)
        self.assertEqual(scholars_scope(self.login), 'mentor')
        r = self.client_for().get(API)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual([row['id'] for row in r.json()['results']], [self.app.id])

    def test_every_tab_of_their_student_reads(self):
        """S6e part 1, a DECLARED flip: the mentoring tabs read; the rest is 404."""
        client = self.client_for()
        for url in shown(self.app.id):
            with self.subTest(url=url):
                self.assertEqual(client.get(url).status_code, 200, url)
        for url in hidden(self.app.id):
            with self.subTest(hidden=url):
                self.assertEqual(client.get(url).status_code, 404, url)

    def test_the_file_is_read_only_to_them(self):
        client = self.client_for()
        body = client.get(f'{API}{self.app.id}/').json()
        controls = body['controls']
        self.assertIs(body['mentor_view'], True)
        self.assertIs(authed_client(self.lead).get(f'{API}{self.app.id}/').json()['mentor_view'], False)
        self.assertFalse(controls['can_review_results'])
        self.assertFalse(controls['can_set_substate'])
        self.assertFalse(controls['can_hold'])
        tab = client.get(f'{API}{self.app.id}/mentoring/').json()
        self.assertEqual((tab['can_act'], tab['assignable']), (False, []))

    def test_every_write_is_refused_but_a_plain_note(self):
        """S5 (owner 3 Dec), a DECLARED flip: the activity note (the first of `writes`) now opens to their
        current student; every other write stays refused (S6e part 1: the meeting log opens too)."""
        client = self.client_for()
        (note_url, note), *others = writes(self.app.id)
        self.assertEqual(client.post(note_url, note, format='json').status_code, 201)
        for url, body in others:
            with self.subTest(url=url):
                # A mentor LOGIN is refused every write but the note at `get_admin` (403). The meeting
                # log is S6e's own file (`test_s6e_mentor_scholars`).
                if not url.endswith('/sessions/'):
                    self.assertEqual(client.post(url, body, format='json').status_code, 403)


class TestOneAnswerForEveryoneElse(_Base):
    def test_ended_another_mentors_foreign_own_and_unknown_are_404(self):
        foreign = _scholar()
        mentoring.assign(make_admin('org_admin', owning_org=foreign.owning_organisation), foreign,
                         make_mentor(foreign.owning_organisation, 'Stranger', email='stranger@example.invalid'),
                         email_student=False)
        client = self.client_for()
        for pk in (self.theirs.id, foreign.id, NO_ROW):
            for url in tabs(pk):
                with self.subTest(pk=pk, url=url):
                    self.assertEqual(client.get(url).status_code, 404)
        ProfileLoginAlias.objects.create(alias_uid=self.login.supabase_user_id, profile=self.app.profile)
        self.assertEqual(client.get(f'{API}{self.app.id}/').status_code, 404)        # their own application
        self.assertEqual(client.get(API).json()['results'], [])

    def test_access_ends_when_the_mentoring_ends(self):
        mentoring.end(self.lead, self.app)
        client = self.client_for()
        self.assertEqual(client.get(API).json()['results'], [])
        for url in tabs(self.app.id):
            with self.subTest(url=url):
                self.assertEqual(client.get(url).status_code, 404)


class TestStaffOnlyRowsStayWithStaff(_Base):
    def test_no_staff_only_row_or_count(self):
        """S6e part 1, a DECLARED flip: the mentor no longer reads the log at all (404, counts or not)."""
        activity.add_entry(self.app, 'note', 'For the team only.', actor_email=self.lead.email, internal=True)
        activity.add_entry(self.app, 'note', 'Called the student.', actor_email=self.lead.email)
        staff = authed_client(self.lead).get(f'{API}{self.app.id}/activity/').json()
        self.assertIn('For the team only.', [r['body'] for r in staff['results']])
        for query in ({}, {'counts': '0'}, {'show': 'notes'}):
            with self.subTest(query=query):
                r = self.client_for().get(f'{API}{self.app.id}/activity/', query)
                self.assertEqual(r.status_code, 404)
                self.assertNotIn(b'For the team only.', r.content)

    def test_a_staff_only_row_never_moves_their_last_activity(self):
        StudentActivity.objects.filter(application=self.app).delete()
        seen = activity.add_entry(self.app, 'note', 'Called the student.', actor_email=self.lead.email)
        hidden = activity.add_entry(self.app, 'note', 'For the team only.', actor_email=self.lead.email,
                                    internal=True)
        StudentActivity.objects.filter(pk=seen.pk).update(created_at=timezone.now() - timedelta(days=3))
        seen.refresh_from_db()

        def dates(client):
            listed = {r['id']: r.get('last_activity_at') for r in client.get(API).json()['results']}
            return listed[self.app.id], client.get(f'{API}{self.app.id}/').json().get('last_activity_at')
        mine, staff = dates(self.client_for()), dates(authed_client(self.lead))
        # S6e part 1, a DECLARED flip: the mentor is served no last activity at all (the Activity tab's fact).
        self.assertEqual(mine, (None, None))
        self.assertEqual({d[:19] for d in staff}, {hidden.created_at.isoformat()[:19]})


class TestStaffWhoMentor(_Base):
    def test_a_reviewer_who_mentors_reads_their_student_and_writes_a_note_and_nothing_else(self):
        """S5, a DECLARED flip (was "... and writes nothing"): the note opens; every other write is 403."""
        person = self.staff_mentor()
        self.assertEqual(scholars_scope(person), 'mentor')
        client = authed_client(person)
        self.assertEqual([r['id'] for r in client.get(API).json()['results']], [self.app.id])
        for url in shown(self.app.id):
            with self.subTest(url=url):
                self.assertEqual(client.get(url).status_code, 200)
        for url in hidden(self.app.id):
            with self.subTest(hidden=url):
                self.assertEqual(client.get(url).status_code, 404)
        (note_url, note), *others = writes(self.app.id)
        self.assertEqual(client.post(note_url, note, format='json').status_code, 201)
        for url, body in others:
            with self.subTest(url=url):
                # S6e part 1: a hidden door is 404 (Letters); the meeting log opens (its own file,
                # `test_s6e_mentor_scholars`); the result review and the mentoring actions stay 403.
                expected = (404 if '/letters/' in url else None if url.endswith('/sessions/') else 403)
                if expected is not None:
                    self.assertEqual(client.post(url, body, format='json').status_code, expected)
        for url, body in writes(self.theirs.id):
            with self.subTest(other=url):
                self.assertEqual(client.post(url, body, format='json').status_code, 404)

    def test_a_mentor_holding_scholars_reads_the_whole_organisation(self):
        person = self.staff_mentor('admin', permissions=['scholars'])
        self.assertEqual(scholars_scope(person), 'all')
        ids = {r['id'] for r in authed_client(person).get(API).json()['results']}
        self.assertTrue({self.app.id, self.theirs.id} <= ids)
        self.assertEqual(authed_client(person).get(f'{API}{self.theirs.id}/').status_code, 200)


class TestTheMentorAddsANote(_Base):
    """S5 (owner 3 Dec: Q1 = B, Q2, Q3, Q4, Q5): the mentor of this scholar NOW adds a plain note, never
    "Staff only", never another kind; it stops when the mentoring ends. One rule, `base.note_rights`."""

    def note(self, client=None, pk=None, **body):
        return (client or self.client_for()).post(f'{API}{pk or self.app.id}/activity/',
                                                  {'kind': 'note', 'body': 'Met at the library.', **body},
                                                  format='json')

    def notes(self):
        return StudentActivity.objects.filter(application=self.app).exclude(kind='system').count()

    def viewer_without_mentoring(self):
        # `test_activity_people`'s reader outside the Mentoring tab: a QC given View scholars.
        viewer = make_admin('qc', owning_org=self.org, permissions=['see_all', 'qc', 'scholars'],
                            pre_s4=True)   # View only: no Manage
        self.assertFalse(mentoring.may_read_mentoring(viewer))
        return viewer

    def find(self, client, row_id):
        rows = client.get(f'{API}{self.app.id}/activity/').json()['results']
        return next(r for r in rows if r['id'] == row_id)

    def test_a_plain_note_is_theirs_and_served_by_the_name_rule(self):
        r = self.note()
        self.assertEqual(r.status_code, 201, r.content)
        reply = r.json()
        # the reply fix: their own note comes back with their name, no address
        self.assertEqual((reply['actor']['name'], reply['actor']['kind'], reply['actor_email'], reply['internal']),
                         (self.login.name, 'mentor', '', False))
        row = StudentActivity.objects.get(pk=reply['id'])
        self.assertEqual((row.kind, row.internal, row.actor_email), ('note', False, self.login.email))
        self.assertTrue(mentoring.may_read_mentoring(self.lead))
        lead = self.find(authed_client(self.lead), row.pk)
        self.assertEqual((lead['actor']['name'], lead['actor']['kind']), (self.login.name, 'mentor'))
        # Q4: a reader without the Mentoring tab sees "A mentor" (a nameless mentor), never the address
        other = self.find(authed_client(self.viewer_without_mentoring()), row.pk)
        self.assertEqual((other['actor']['name'], other['actor']['kind'], other['actor_email']), ('', 'mentor', ''))

    def test_a_team_member_who_mentors_is_named_to_all(self):
        person = self.staff_mentor()
        r = self.note(authed_client(person))
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['actor']['name'], person.name)
        other = self.find(authed_client(self.viewer_without_mentoring()), r.json()['id'])
        self.assertEqual((other['actor']['name'], other['actor']['kind']), (person.name, 'staff'))

    def test_only_a_plain_note(self):
        before = self.notes()
        for kind in ('call', 'meeting', 'email', 'system', 'bogus'):
            with self.subTest(kind=kind):
                r = self.note(kind=kind)
                self.assertEqual((r.status_code, r.json().get('code')), (400, 'bad_kind'))
        r = self.note(internal=True)        # Q3: refused, never silently dropped
        self.assertEqual((r.status_code, r.json().get('code')), (400, 'staff_only_not_allowed'))
        for body, code in (('   ', 'empty_body'), ('x' * 5001, 'too_long')):
            with self.subTest(code=code):
                self.assertEqual(self.note(body=body).json().get('code'), code)
        self.assertEqual(self.notes(), before)

    def test_the_file_serves_the_door(self):
        def flags(who):
            c = authed_client(who).get(f'{API}{self.app.id}/').json()['controls']
            return c['can_write_activity'], c['can_mark_staff_only']
        self.assertEqual(flags(self.login), (True, False))
        self.assertEqual(flags(self.lead), (True, True))
        self.assertEqual(flags(self.viewer_without_mentoring()), (False, False))
        self.assertEqual(self.note(authed_client(self.lead), internal=True).status_code, 201)

    def test_after_the_mentoring_ends_a_note_is_refused(self):
        mentoring.end(self.lead, self.app)
        before = self.notes()
        self.assertEqual(self.note().status_code, 404)
        self.assertEqual(self.notes(), before)

    def test_another_mentors_student_or_a_closed_file_is_404(self):
        self.assertEqual(self.note(pk=self.theirs.id).status_code, 404)
        self.assertEqual(self.note(pk=NO_ROW).status_code, 404)
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(status='closed')
        self.assertEqual(self.note().status_code, 404)
        self.assertEqual(StudentActivity.objects.filter(application__in=[self.app, self.theirs],
                                                        body='Met at the library.').count(), 0)

    def test_another_organisations_file_is_refused_and_nothing_is_written(self):
        foreign = _scholar()
        mentoring.assign(make_admin('org_admin', owning_org=foreign.owning_organisation), foreign,
                         make_mentor(foreign.owning_organisation, 'Stranger', email='stranger@example.invalid'),
                         email_student=False)
        before = StudentActivity.objects.count()
        self.assertEqual(self.note(pk=foreign.id).status_code, 404)
        self.assertEqual(StudentActivity.objects.count(), before)

    def test_their_own_application_is_refused_and_nothing_is_written(self):
        ProfileLoginAlias.objects.create(alias_uid=self.login.supabase_user_id, profile=self.app.profile)
        before = StudentActivity.objects.count()
        self.assertEqual(self.note().status_code, 404)
        self.assertEqual(StudentActivity.objects.count(), before)

    def test_a_mentor_deactivated_before_the_request_is_refused_and_nothing_is_written(self):
        Mentor.objects.filter(pk=self.kavitha.pk).update(deactivated_at=timezone.now())
        before = StudentActivity.objects.count()
        self.assertEqual(self.note().status_code, 403)
        self.assertEqual(StudentActivity.objects.count(), before)

    def test_an_inactive_login_is_refused_and_nothing_is_written(self):
        PartnerAdmin.objects.filter(pk=self.login.pk).update(is_active=False)
        before = StudentActivity.objects.count()
        self.assertIn(self.note().status_code, (401, 403))
        self.assertEqual(StudentActivity.objects.count(), before)

    def test_an_end_racing_the_note_wins_and_nothing_is_written(self):
        real = mentoring._locked_open

        def ended_meanwhile(app):
            MentorAssignment.objects.filter(application=app, ended_at__isnull=True).update(ended_at=timezone.now())
            return real(app)

        def closed_meanwhile(app):
            row, current = real(app)
            row.status = 'closed'
            return row, current
        def deactivated_meanwhile(app):
            Mentor.objects.filter(pk=self.kavitha.pk).update(deactivated_at=timezone.now())
            return real(app)
        before = self.notes()
        for race in (closed_meanwhile, ended_meanwhile, deactivated_meanwhile):
            with self.subTest(race=race.__name__), patch.object(mentoring, '_locked_open', race):
                self.assertEqual(self.note().status_code, 404)
        self.assertEqual(self.notes(), before)

    def test_a_view_scholars_holder_who_mentors_notes_that_scholar_only(self):
        """Q5: View scholars without Manage scholar files, mentoring this scholar: a plain note here only."""
        person = self.staff_mentor('admin', permissions=['scholars'], pre_s4=True)   # View only: no Manage
        self.assertEqual(scholars_scope(person), 'all')
        client = authed_client(person)
        self.assertEqual(self.note(client).status_code, 201)
        self.assertEqual(self.note(client, internal=True).json().get('code'), 'staff_only_not_allowed')
        self.assertEqual(self.note(client, kind='call').json().get('code'), 'bad_kind')
        self.assertEqual(self.note(client, pk=self.theirs.id).status_code, 403)
        controls = client.get(f'{API}{self.theirs.id}/').json()['controls']
        self.assertEqual((controls['can_write_activity'], controls['can_mark_staff_only']), (False, False))
        controls = client.get(f'{API}{self.app.id}/').json()['controls']
        self.assertEqual((controls['can_write_activity'], controls['can_mark_staff_only']), (True, False))

    def test_manage_scholar_files_who_also_mentors_keeps_every_kind(self):
        person = self.staff_mentor('admin', permissions=['scholars'])
        PartnerAdmin.objects.filter(pk=person.pk).update(permissions=['scholars', 'scholars.approve'])
        client = authed_client(person)
        self.assertEqual(self.note(client, kind='call', internal=True).status_code, 201)


class TestTheGrowthTaskFile(_Base):
    """S1 review should-fix 1: the Growth tab's "open the task" goes through the FILE's door
    (`scholars/<pk>/development/<module>/file/`), so a mentor reaches their current student's upload — and
    only theirs — instead of the module makers' door, which refused them."""
    SIGN = 'apps.scholarship.storage.create_signed_download_url'

    def setUp(self):
        super().setUp()
        self.m = _module(self.org, task_kind='upload', task_prompt='Upload your CV')
        ModuleProgress.objects.create(module=self.m, application=self.app, task_file_path='1/2/growth-3/' + 'e' * 32,
                                      task_file_name='cv.pdf', task_sent_at=timezone.now())

    def url(self, mid=None, pk=None):
        return f'{API}{pk or self.app.id}/development/{mid or self.m.id}/file/'

    def test_their_current_student_opens_and_staff_still_do(self):
        with patch(self.SIGN, return_value='https://storage.test/m') as sign:
            r = self.client_for().get(self.url())
            self.assertEqual((r.status_code, r.json()['url']), (200, 'https://storage.test/m'))
            sign.assert_called_once_with('1/2/growth-3/' + 'e' * 32, expires_in=300)
            self.assertEqual(authed_client(self.lead).get(self.url()).status_code, 200)

    def test_another_mentors_student_an_ended_assignment_or_no_upload_is_404(self):
        with patch(self.SIGN, return_value='https://storage.test/m'):
            self.assertEqual(self.client_for(mentoring._login(self.faizal)).get(self.url()).status_code, 404)
            self.assertEqual(self.client_for().get(self.url(pk=self.theirs.id)).status_code, 404)
            self.assertEqual(self.client_for().get(self.url(mid=NO_ROW)).status_code, 404)
            MentorAssignment.objects.filter(application=self.app, ended_at__isnull=True).update(
                ended_at=timezone.now())
            self.assertEqual(self.client_for().get(self.url()).status_code, 404)
