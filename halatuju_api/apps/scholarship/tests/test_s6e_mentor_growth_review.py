"""S6e part 1a-D (owner, 11 Dec 2026; plan `docs/plans/2026-12-11-s6e-s6f-mentoring-plan.md` section 3a, decisions.md):
a mentor marks their own scholar's Growth task reviewed, with a comment the scholar sees. A NEW mentor write door,
`POST admin/scholarship/scholars/<pk>/development/<mid>/review/` (`AdminScholarGrowthReviewView`); admins keep
theirs (`.../development/<mid>/progress/<app>/review/`, unchanged).

Pinned through the real endpoints:
  * the CURRENT mentor reviews; the comment reaches the scholar's own Growth page; the stored actor is the
    mentor, set on the server;
  * the answer is the Growth tab's payload (what the file shows for Growth), never who reviewed;
  * ONE 404 for an ended assignment, another mentor's scholar, another organisation's (even with a forged
    assignment), an unknown scholar or module, and an admin who is not her mentor; a reviewer-only or
    partner account is refused;
  * the body is read for `comment` only: a spoofed reviewer, time, email, status or module field changes
    nothing, and a mentor still cannot edit a module or use the admins' review door;
  * the assignment is re-checked under the lock (an End that commits first writes nothing).
"""
from datetime import datetime, timezone as dt_timezone
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import mentor_desk, mentoring
from apps.scholarship.mentoring import MentoringError
from apps.scholarship.models import DevelopmentModule, Mentor, MentorAssignment, ModuleProgress
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_cohort, make_org, make_programme, make_student,
)
from apps.scholarship.tests.test_development import _module
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor

API = '/api/v1/admin/scholarship/scholars/'
STAFF = '/api/v1/admin/scholarship/development/'
MINE = '/api/v1/scholarship/bursary/growth/'
NO_ROW = 999999
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
#: What the Growth tab shows per module (`development_progress._work_rows`): never who reviewed.
GROWTH_KEYS = {'id', 'title', 'status', 'due_on', 'task_kind', 'lessons', 'read', 'done', 'late', 'task_sent_at',
               'task_text', 'task_file', 'reviewed_at', 'review_comment'}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.student = make_student(name='NUR AISYAH', contact_email='aisyah@example.invalid')
        self.app = _scholar(student=self.student)
        self.org = self.app.owning_organisation
        self.lead = make_admin('org_admin', owning_org=self.org)
        self.kavitha = make_mentor(self.org, email='kavitha@example.invalid')
        self.faizal = make_mentor(self.org, 'Faizal Hamid', email='faizal@example.invalid')
        self.login = mentoring._login(self.kavitha)
        mentoring.assign(self.lead, self.app, self.kavitha, email_student=False)
        self.theirs = _scholar(cohort=self.app.cohort)
        mentoring.assign(self.lead, self.theirs, self.faizal, email_student=False)
        self.m = _module(self.org)
        self.sent = ModuleProgress.objects.create(module=self.m, application=self.app, task_text='My budget plan.',
                                                  task_sent_at=timezone.now())
        ModuleProgress.objects.create(module=self.m, application=self.theirs, task_text='Theirs.',
                                      task_sent_at=timezone.now())
        mail.outbox.clear()

    def url(self, pk=None, mid=None):
        return f'{API}{pk or self.app.id}/development/{mid or self.m.id}/review/'

    def post(self, who=None, body=None, **kw):
        return authed_client(who or self.login).post(self.url(**kw), body if body is not None else
                                                     {'comment': 'Well done.'}, format='json')

    def row(self, app=None):
        return ModuleProgress.objects.get(module=self.m, application=app or self.app)

    def assert_untouched(self, app=None):
        p = self.row(app)
        self.assertEqual((p.reviewed_at, p.reviewed_by_email, p.review_comment), (None, '', ''))


class TestTheCurrentMentorReviews(_Base):
    def test_the_happy_path(self):
        r = self.post()
        self.assertEqual(r.status_code, 200, r.content)
        p = self.row()
        self.assertEqual((p.review_comment, p.reviewed_by_email), ('Well done.', self.login.email))
        self.assertIsNotNone(p.reviewed_at)
        body = r.json()
        self.assertEqual(set(body), {'modules'})
        one = next(x for x in body['modules'] if x['id'] == self.m.id)
        self.assertEqual(set(one), GROWTH_KEYS)
        self.assertEqual(one['review_comment'], 'Well done.')
        self.assertNotIn(self.login.email, r.content.decode())     # who reviewed is never served
        self.assertEqual(mail.outbox, [])

    def test_the_comment_reaches_the_scholars_view(self):
        self.assertEqual(self.post(body={'comment': '  Good plan. Keep going.  '}).status_code, 200)
        item = authed_client(self.student.supabase_user_id).get(f'{MINE}{self.m.id}/')
        self.assertEqual(item.status_code, 200, item.content)
        self.assertEqual(item.json()['task']['comment'], 'Good plan. Keep going.')

    def test_a_second_review_replaces_the_comment(self):
        self.post()
        self.post(body={'comment': 'Second thoughts.'})
        self.assertEqual(self.row().review_comment, 'Second thoughts.')

    def test_nothing_sent_a_long_comment_and_an_unknown_module(self):
        fresh = _module(self.org, title='Study habits')
        r = self.post(mid=fresh.id)
        self.assertEqual((r.status_code, r.json()['code']), (409, 'nothing_to_review'))
        r = self.post(body={'comment': 'y' * 1001})
        self.assertEqual((r.status_code, r.json()['code']), (400, 'comment_too_long'))
        self.assertEqual(self.post(mid=NO_ROW).status_code, 404)
        self.assert_untouched()

    def test_a_draft_module_or_another_organisations_module_is_404(self):
        draft = _module(self.org, title='Draft', status='draft')
        ModuleProgress.objects.create(module=draft, application=self.app, task_sent_at=timezone.now())
        self.assertEqual(self.post(mid=draft.id).status_code, 404)
        elsewhere = _module(make_org(), title='Elsewhere')
        ModuleProgress.objects.create(module=elsewhere, application=self.app, task_sent_at=timezone.now())
        self.assertEqual(self.post(mid=elsewhere.id).status_code, 404)
        self.assertIsNone(ModuleProgress.objects.get(module=elsewhere).reviewed_at)

    def test_staff_who_mentor_her_review_as_themselves(self):
        person = make_admin('admin', owning_org=self.org, first_seen_at=timezone.now())
        person.mentor = Mentor.objects.create(organisation=self.org)
        person.save(update_fields=['mentor'])
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, person.mentor, email_student=False)
        r = self.post(who=person)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.row().reviewed_by_email, person.email)
        self.assertEqual(self.post().status_code, 404)    # Kavitha's assignment ended


class TestOneNotFound(_Base):
    def test_an_ended_assignment_is_404(self):
        mentoring.end(self.lead, self.app)
        self.assertEqual(self.post().status_code, 404)
        self.assert_untouched()

    def test_another_mentors_scholar_is_404_like_a_missing_one(self):
        r = self.post(pk=self.theirs.id)
        missing = self.post(pk=NO_ROW)
        self.assertEqual((r.status_code, r.json()), (missing.status_code, missing.json()))
        self.assertEqual(r.status_code, 404)
        self.assert_untouched(self.theirs)
        self.assertEqual(self.post(who=mentoring._login(self.faizal)).status_code, 404)
        self.assert_untouched()

    def test_another_organisations_scholar_is_404_even_with_a_forged_assignment(self):
        other_org = make_org()
        away = _scholar(cohort=make_cohort(programme=make_programme(organisation=other_org)))
        self.assertNotEqual(away.owning_organisation_id, self.org.id)
        far = _module(away.owning_organisation, title='Far')
        ModuleProgress.objects.create(module=far, application=away, task_sent_at=timezone.now())
        MentorAssignment.objects.create(application=away, mentor=self.kavitha)      # never possible by `assign`
        self.assertEqual(self.post(pk=away.id, mid=far.id).status_code, 404)
        other_admin = make_admin('org_admin', owning_org=other_org)
        self.assertEqual(self.post(who=other_admin).status_code, 404)
        self.assertIsNone(ModuleProgress.objects.get(module=far).reviewed_at)
        self.assert_untouched()

    def test_staff_who_mentor_are_held_to_their_own_scholars(self):
        """An admin-scope login passes `_file_for` on any file in her organisation: only the desk stops her."""
        person = make_admin('admin', owning_org=self.org, first_seen_at=timezone.now())
        person.mentor = Mentor.objects.create(organisation=self.org)
        person.save(update_fields=['mentor'])
        mentoring.end(self.lead, self.theirs)
        mentoring.assign(self.lead, self.theirs, person.mentor, email_student=False)
        self.assertEqual(self.post(who=person).status_code, 404)        # Kavitha's scholar, not hers
        self.assert_untouched()
        mentoring.end(self.lead, self.theirs)
        self.assertEqual(self.post(who=person, pk=self.theirs.id).status_code, 404)    # hers once; ended
        self.assert_untouched(self.theirs)

    def test_an_end_that_commits_first_writes_nothing(self):
        """The re-check under the lock: the assignment found before the lock has ended by the time it is held."""
        stale = mentor_desk.assignment_for(self.login, self.app.id)
        mentoring.end(self.lead, self.app)
        with patch.object(mentor_desk, 'assignment_for', return_value=stale):
            with self.assertRaises(MentoringError) as e:
                mentor_desk.review_own_task(self.login, self.app.id, self.m.id, 'Late.')
        self.assertEqual(e.exception.code, 'not_found')
        self.assert_untouched()


class TestNobodyElse(_Base):
    def test_an_admin_who_is_not_her_mentor_uses_their_own_door(self):
        self.assertEqual(self.post(who=self.lead).status_code, 404)
        self.assert_untouched()

    def test_a_reviewer_only_or_partner_account_is_refused(self):
        for who in (make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now()),
                    make_admin('partner', owning_org=self.org, first_seen_at=timezone.now())):
            self.assertEqual(self.post(who=who).status_code, 403, who.role)
        self.assertEqual(authed_client(self.student.supabase_user_id).post(
            self.url(), {'comment': 'x'}, format='json').status_code, 403)
        self.assert_untouched()

    def test_a_mentor_switched_off_is_refused(self):
        with patch('apps.scholarship.mentor_desk.mentor_of', return_value=None):
            self.assertIn(self.post().status_code, (403, 404))
        self.assert_untouched()

    def test_the_admins_door_is_unchanged(self):
        r = authed_client(self.lead).post(f'{STAFF}{self.m.id}/progress/{self.app.id}/review/',
                                          {'comment': 'Good plan.'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(set(r.json()), {'rows', 'counts', 'can_remind'})
        p = self.row()
        self.assertEqual((p.review_comment, p.reviewed_by_email), ('Good plan.', self.lead.email))

    def test_a_mentor_cannot_use_the_admins_door(self):
        r = authed_client(self.login).post(f'{STAFF}{self.m.id}/progress/{self.app.id}/review/',
                                           {'comment': 'x'}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assert_untouched()


class TestTheBodyIsTheCommentOnly(_Base):
    def test_spoofed_reviewer_time_and_email_are_ignored(self):
        before = timezone.now()
        r = self.post(body={'comment': 'Fine.', 'reviewed_by': 'boss@example.invalid',
                            'reviewed_by_email': 'boss@example.invalid', 'by_email': 'boss@example.invalid',
                            'reviewed_at': '2020-01-01T00:00:00Z', 'status': 'archived', 'points': 99,
                            'application_id': self.theirs.id, 'module_id': NO_ROW})
        self.assertEqual(r.status_code, 200, r.content)
        p = self.row()
        self.assertEqual((p.reviewed_by_email, p.review_comment), (self.login.email, 'Fine.'))
        self.assertGreaterEqual(p.reviewed_at, before)
        self.assertGreater(p.reviewed_at, datetime(2021, 1, 1, tzinfo=dt_timezone.utc))
        self.assert_untouched(self.theirs)
        self.assertEqual(DevelopmentModule.objects.get(pk=self.m.pk).status, 'published')

    def test_a_module_edit_is_refused_and_never_rides_on_the_review(self):
        title, prompt = self.m.title, self.m.task_prompt
        r = self.post(body={'comment': 'Ok.', 'title': 'Changed', 'task_prompt': 'Changed', 'task_text': 'Changed',
                            'lessons': [], 'due_on': '2020-01-01'})
        self.assertEqual(r.status_code, 200, r.content)
        m = DevelopmentModule.objects.get(pk=self.m.pk)
        self.assertEqual((m.title, m.task_prompt, m.due_on, m.lessons.count()),
                         (title, prompt, None, self.m.lessons.count()))
        self.assertEqual(self.row().task_text, 'My budget plan.')
        client = authed_client(self.login)
        for method in ('put', 'patch', 'delete'):
            self.assertIn(getattr(client, method)(self.url(), {'title': 'x'}, format='json').status_code,
                          (403, 405), method)
        self.assertEqual(client.patch(f'{STAFF}{self.m.id}/', {'title': 'x'}, format='json').status_code, 403)
        self.assertEqual(DevelopmentModule.objects.get(pk=self.m.pk).title, title)
