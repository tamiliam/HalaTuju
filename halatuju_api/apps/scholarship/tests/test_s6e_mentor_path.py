"""S6e sprint part 1c-server (the lead's brief, 12 Dec 2026; docs/decisions.md the same day): THE MENTOR PATH IN
BOTH SCOPES, and the matrix pins of owner condition 4.

  * A seat with the `scholars` key (scope 'all') that holds a CURRENT mentor assignment gets, for THAT scholar only,
    what a mentor-scope seat gets: the Mentoring tab's read, the Growth tab (its file and its review), logging a
    meeting — and the scholar's phone and email on the file. Its keys' answer stands where it gives more. The path
    never reaches another mentor's scholar or an ended mentee (`_ScholarsBase._mentor_path`).
  * A meeting with one's OWN current scholar is a MENTOR entry (`logged_by_mentor`), in either scope; with anyone
    else's it is a staff entry (`mentoring.log_session`, for `mentoring.edit` holders only).
  * The Scholars sessions POST does everything My students' did (its sessions door, removed in 1c): the same
    fields, the same current-mentor rule, the same activity lines — pinned here as direct expectations.
  * THE MATRIX (`SEATS`, `PINS`): admin_mentor, org_admin_mentor, reviewer_mentor and a custom Scholars-only seat that
    mentors, each against a CURRENT mentee, an ENDED mentee and SOMEONE ELSE'S scholar, door by door — the Growth
    review POST among them (review follow-up, 12 Dec 2026), each scholar having SENT a task so there is one to review.
  * THE READ-RULE PIN (`TestTheApplicationsReadRuleHasOneAnswer`): `reads_application` and `_scoped_application`
    give the same answer for every seat and case (TD-975).
No personal data: every name, address and phone here is an obvious placeholder.
"""
from unittest import mock

from django.utils import timezone

from apps.scholarship import mentoring, my_pending, scholars
from apps.scholarship.models import Mentor, MentoringSession, ModuleProgress, ScholarshipApplication, StudentActivity
from apps.scholarship.tests.factories import authed_client, make_admin, make_org, make_student
from apps.scholarship.tests.test_development import _module
from apps.scholarship.tests.test_mentoring import _scholar
from apps.scholarship.tests.test_s6e_mentor_scholars import API, _Base, meeting
from apps.scholarship.views_admin.base import _AdminBase, org_allows, reads_application, scholars_scope

FAKE_PHONE = '+60 00-000 0000'
FAKE_EMAIL = 'scholar-a@example.test'
PENDING = '/api/v1/admin/scholarship/my-pending/'

#: A custom seat: a signed-in team member holding the `scholars` key ALONE ("View scholars"), seated in no table
#: (an Admins seat would bring that table's page keys) and with no data step adding keys.
SCHOLARS_ONLY = {'permissions': ['scholars'], 'pre_m2b': True, 'joined': False}
#: The seats of condition 4: `(role, make_admin extras)`.
SEATS = {
    'admin_mentor': ('admin', {}),
    'org_admin_mentor': ('org_admin', {}),
    'reviewer_mentor': ('reviewer', {}),
    'scholars_only_mentor': ('admin', SCHOLARS_ONLY),
}
#: What each seat holds besides mentoring (pinned, so the table below reads against known keys).
KEYS = {
    'admin_mentor': {'scope': 'all', 'tab': True, 'act': True, 'growth': True, 'case': True},
    'org_admin_mentor': {'scope': 'all', 'tab': True, 'act': True, 'growth': True, 'case': True},
    'reviewer_mentor': {'scope': 'mentor', 'tab': False, 'act': False, 'growth': False, 'case': False},
    'scholars_only_mentor': {'scope': 'all', 'tab': False, 'act': False, 'growth': False, 'case': False},
}
DOORS = ('file', 'mentoring', 'growth', 'growth file', 'sessions', 'growth review')
#: `{seat: {whose: {door: status}}}`. `growth file` with no upload is 404 once past the door. A meeting with
#: an ENDED mentee (no mentor now) is a staff entry for an edit holder, refused 409 `no_mentor` as today.
#: `growth review` (`AdminScholarGrowthReviewView`): every scholar has SENT the task, so a refusal is the door's.
#: An admin who reads Growth but is not her CURRENT mentor is the door's one 404 (they have their own door); the
#: Scholars-only seat, which reads Growth only on the mentor path, is 403 at `_growth_reader`.
PINS = {
    'admin_mentor': {
        'current': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201,
                    'growth review': 200},
        'ended': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 409,
                  'growth review': 404},
        'theirs': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201,
                   'growth review': 404},
    },
    'org_admin_mentor': {
        'current': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201,
                    'growth review': 200},
        'ended': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 409,
                  'growth review': 404},
        'theirs': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201,
                   'growth review': 404},
    },
    'reviewer_mentor': {
        'current': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201,
                    'growth review': 200},
        'ended': {'file': 404, 'mentoring': 404, 'growth': 404, 'growth file': 404, 'sessions': 404,
                  'growth review': 404},
        'theirs': {'file': 404, 'mentoring': 404, 'growth': 404, 'growth file': 404, 'sessions': 404,
                   'growth review': 404},
    },
    'scholars_only_mentor': {
        'current': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201,
                    'growth review': 200},
        'ended': {'file': 200, 'mentoring': 403, 'growth': 403, 'growth file': 403, 'sessions': 403,
                  'growth review': 403},
        'theirs': {'file': 200, 'mentoring': 403, 'growth': 403, 'growth file': 403, 'sessions': 403,
                   'growth review': 403},
    },
}


class _PathBase(_Base):
    def setUp(self):
        super().setUp()
        self.ended = _scholar(cohort=self.app.cohort, student=make_student(
            name='SCHOLAR ENDED', contact_email='scholar-ended@example.test', contact_phone=FAKE_PHONE))
        type(self.app.profile).objects.filter(pk=self.app.profile_id).update(
            contact_email=FAKE_EMAIL, contact_phone=FAKE_PHONE)
        # Every scholar has SENT the Growth task, so the review door's refusals are its fence, never 409.
        self.m = _module(self.org)
        for app in (self.app, self.ended, self.theirs):
            ModuleProgress.objects.create(module=self.m, application=app, task_text='Placeholder task.',
                                          task_sent_at=timezone.now())

    def seat(self, name):
        """The seat `name` (`SEATS`), mentoring `self.app` NOW and `self.ended` no more; `self.theirs` is Mentor B's."""
        role, extra = SEATS[name]
        person = make_admin(role, owning_org=self.org, first_seen_at=timezone.now(),
                            email=f'{name.replace("_", "-")}@example.test', **extra)
        person.mentor = Mentor.objects.create(organisation=self.org)
        person.save(update_fields=['mentor'])
        mentoring.assign(self.lead, self.ended, person.mentor, email_student=False)
        mentoring.end(self.lead, self.ended)
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, person.mentor, email_student=False)
        return person

    def whose(self, key):
        return {'current': self.app, 'ended': self.ended, 'theirs': self.theirs}[key]

    def door(self, client, name, pk):
        if name == 'file':
            return client.get(f'{API}{pk}/')
        if name == 'mentoring':
            return client.get(f'{API}{pk}/mentoring/')
        if name == 'growth':
            return client.get(f'{API}{pk}/development/')
        if name == 'growth file':
            return client.get(f'{API}{pk}/development/999999/file/')
        if name == 'growth review':
            return client.post(f'{API}{pk}/development/{self.m.pk}/review/', {'comment': 'Placeholder.'},
                               format='json')
        return client.post(f'{API}{pk}/mentoring/sessions/', meeting(), format='json')


class TestTheMatrix(_PathBase):
    def test_each_seat_holds_the_keys_the_table_reads(self):
        for name, keys in KEYS.items():
            with self.subTest(seat=name):
                person = self.seat(name)
                self.assertEqual({'scope': scholars_scope(person), 'tab': mentoring.may_read_mentoring(person),
                                  'act': mentoring.may_act(person),
                                  'growth': self._growth(person), 'case': reads_application(person, self.app)},
                                 keys)

    @staticmethod
    def _growth(person):
        from apps.scholarship import development as svc
        return svc.may_read_development(person)

    def test_the_pins(self):
        for name, table in PINS.items():
            person = self.seat(name)
            client = authed_client(person)
            for whose, doors in table.items():
                self.assertEqual(tuple(doors), DOORS)
                for door, code in doors.items():
                    with self.subTest(seat=name, whose=whose, door=door):
                        r = self.door(client, door, self.whose(whose).pk)
                        self.assertEqual(r.status_code, code, r.content[:200])

    def test_a_refused_review_writes_nothing(self):
        for name in SEATS:
            client = authed_client(self.seat(name))
            for whose in ('ended', 'theirs'):
                with self.subTest(seat=name, whose=whose):
                    self.door(client, 'growth review', self.whose(whose).pk)
                    row = ModuleProgress.objects.get(module=self.m, application=self.whose(whose))
                    self.assertEqual((row.reviewed_at, row.reviewed_by_email, row.review_comment), (None, '', ''))


class TestTheGrowthTaskFileOnTheMentorPath(_PathBase):
    """The Growth module file door (`scholars/<pk>/development/<mid>/file/`) opens for the Scholars-only seat on
    its CURRENT mentee: the signed link comes back (storage mocked as `test_mentor_scholars` mocks it)."""
    SIGN = 'apps.scholarship.storage.create_signed_download_url'
    PATH = '1/2/growth-3/' + 'e' * 32

    def test_the_scholars_only_mentor_opens_their_current_mentees_upload(self):
        person = self.seat('scholars_only_mentor')
        upload = _module(self.org, title='Placeholder upload', task_kind='upload', task_prompt='Upload a file')
        ModuleProgress.objects.create(module=upload, application=self.app, task_file_path=self.PATH,
                                      task_file_name='placeholder.pdf', task_sent_at=timezone.now())
        with mock.patch(self.SIGN, return_value='https://storage.test/m') as sign:
            r = authed_client(person).get(f'{API}{self.app.pk}/development/{upload.pk}/file/')
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertEqual(r.json()['url'], 'https://storage.test/m')
        sign.assert_called_once_with(self.PATH, expires_in=300)


class TestTheApplicationsReadRuleHasOneAnswer(_PathBase):
    """Two homes for the Applications read rule; one-home refactor is TD-975. Until then this pin keeps them
    equal, because the Scholars file serves phone/email on reads_application.

    Called as the views call them: `_scoped_application(request, pk)` with the caller as `get_admin`'s answer
    (any error means "not found for this seat"); `reads_application(admin, app)` behind the org fence the Scholars
    file applies first (`_file_for` -> `org_allows`; its docstring leaves the fence to the caller)."""

    def seats(self):
        out = {name: self.seat(name) for name in SEATS}
        out['reviewer_assigned'] = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(),
                                              email='reviewer-assigned@example.test')
        out['reviewer_unassigned'] = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(),
                                                email='reviewer-unassigned@example.test')
        out['org_admin'] = self.lead
        # Review round 2 (L3): the super (every organisation) and a QC seat (`qc` implies `see_all`).
        out['super'] = make_admin('super', super_admin=True, first_seen_at=timezone.now(),
                                  email='super-seat@example.test')
        out['qc'] = make_admin('qc', owning_org=self.org, first_seen_at=timezone.now(),
                               permissions=['see_all', 'qc'], email='qc-seat@example.test')
        out['admin_other_org'] = make_admin('admin', owning_org=make_org(), first_seen_at=timezone.now(),
                                            email='admin-other-org@example.test')
        ScholarshipApplication.objects.filter(pk__in=[self.app.pk, self.theirs.pk]).update(
            assigned_to=out['reviewer_assigned'])
        return out

    def answers(self):
        """`{(seat, whose): (reads_application behind the fence, _scoped_application found it)}`."""
        out = {}
        for name, admin in self.seats().items():
            for whose in ('current', 'ended', 'theirs'):
                app = ScholarshipApplication.objects.get(pk=self.whose(whose).pk)
                view = _AdminBase()
                with mock.patch.object(view, 'get_admin', return_value=admin):
                    found, err = view._scoped_application(None, app.pk)
                out[(name, whose)] = (org_allows(admin, app) and reads_application(admin, app),
                                      found is not None and err is None)
        return out

    def test_reads_application_equals_scoped_application(self):
        answers = self.answers()
        for (name, whose), (read, scoped) in answers.items():
            with self.subTest(seat=name, whose=whose):
                self.assertEqual(read, scoped)
        # Not vacuous: the seats give both a yes and a no, and the assigned reviewer's yes is the case's.
        self.assertEqual({read for read, _ in answers.values()}, {True, False})
        self.assertEqual([answers[('reviewer_assigned', w)][0] for w in ('current', 'ended', 'theirs')],
                         [True, False, True])
        for name in ('super', 'qc'):        # L3: both read every case of the organisation on Applications
            self.assertEqual([answers[(name, w)] for w in ('current', 'ended', 'theirs')], [(True, True)] * 3, name)


class TestTheMeetingEntry(_PathBase):
    def entries(self, pk):
        return list(MentoringSession.objects.filter(application_id=pk).values_list('logged_by_mentor', flat=True))

    def test_own_current_scholar_is_a_mentor_entry_in_either_scope(self):
        for name in SEATS:
            with self.subTest(seat=name):
                person = self.seat(name)
                MentoringSession.objects.filter(application=self.app).delete()
                r = authed_client(person).post(f'{API}{self.app.pk}/mentoring/sessions/', meeting(concern=True),
                                               format='json')
                self.assertEqual(r.status_code, 201, r.content[:200])
                row = MentoringSession.objects.get(application=self.app)
                self.assertEqual((row.logged_by_mentor, row.mentor_id, row.concern), (True, person.mentor_id, True))

    def test_anyone_elses_scholar_is_a_staff_entry_for_an_edit_holder(self):
        person = self.seat('org_admin_mentor')
        r = authed_client(person).post(f'{API}{self.theirs.pk}/mentoring/sessions/', meeting(concern=True),
                                       format='json')
        self.assertEqual(r.status_code, 201, r.content[:200])
        row = MentoringSession.objects.get(application=self.theirs)
        self.assertEqual((row.logged_by_mentor, row.mentor_id, row.concern), (False, self.other.pk, False))

    def test_the_answer_is_the_keys_tab_where_they_give_more(self):
        full = authed_client(self.seat('org_admin_mentor')).post(
            f'{API}{self.app.pk}/mentoring/sessions/', meeting(), format='json').json()
        self.assertTrue(full['can_act'])
        mine = authed_client(self.seat('scholars_only_mentor')).post(
            f'{API}{self.app.pk}/mentoring/sessions/', meeting(), format='json').json()
        self.assertEqual((mine['can_act'], mine['assignable'], mine['can_log_meeting']), (False, [], True))


class TestSessionsParityWithMyStudents(_PathBase):
    """The Scholars sessions POST stores the meeting exactly as My students' sessions door did (removed in 1c):
    the mentor's entry, the concern tick, forged body fields ignored, the same activity lines."""
    FIELDS = ('met_on', 'mode', 'minutes', 'notes', 'next_step', 'concern', 'logged_by_mentor', 'mentor_id',
              'assignment_id', 'logged_by_email')

    def logged(self, url):
        MentoringSession.objects.filter(application=self.app).delete()
        StudentActivity.objects.filter(application=self.app).delete()
        body = meeting(next_step='Placeholder step.', concern=True, logged_by_mentor=False, mentor_id=999,
                       logged_by_email='forged@example.test')
        r = authed_client(self.login).post(url, body, format='json')
        self.assertEqual(r.status_code, 201, r.content[:200])
        row = MentoringSession.objects.values(*self.FIELDS).get(application=self.app)
        events = sorted(StudentActivity.objects.filter(application=self.app).values_list('event', flat=True))
        return row, events

    def test_the_same_fields_and_the_same_activity_lines(self):
        row, events = self.logged(f'{API}{self.app.pk}/mentoring/sessions/')
        current = self.app.mentor_assignments.get(ended_at__isnull=True)
        self.assertEqual(row, {
            'met_on': timezone.localdate(), 'mode': 'video', 'minutes': 30, 'notes': 'Placeholder note.',
            'next_step': 'Placeholder step.', 'concern': True, 'logged_by_mentor': True, 'mentor_id': self.mine.pk,
            'assignment_id': current.pk, 'logged_by_email': self.login.email})
        self.assertEqual(events, ['mentor_concern_raised', 'session_logged'])

    def test_a_mentor_not_assigned_is_refused(self):
        url = f'{API}{self.theirs.pk}/mentoring/sessions/'
        self.assertEqual(authed_client(self.login).post(url, meeting(), format='json').status_code, 404)
        self.assertFalse(MentoringSession.objects.filter(application=self.theirs).exists())

    def test_an_ended_mentor_is_refused(self):
        mentoring.end(self.lead, self.app)
        url = f'{API}{self.app.pk}/mentoring/sessions/'
        self.assertEqual(authed_client(self.login).post(url, meeting(), format='json').status_code, 404)


class TestTheContactOnTheFile(_PathBase):
    def contact(self, person, app):
        body = authed_client(person).get(f'{API}{app.pk}/').json()
        return body.get('phone'), body.get('email')

    def test_the_assigned_mentor_gets_it_in_either_scope(self):
        for name in ('scholars_only_mentor', 'reviewer_mentor'):
            with self.subTest(seat=name):
                self.assertEqual(self.contact(self.seat(name), self.app), (FAKE_PHONE, FAKE_EMAIL))

    def test_a_mentor_of_a_different_scholar_gets_none(self):
        person = self.seat('scholars_only_mentor')
        self.assertEqual(self.contact(person, self.theirs), (None, None))

    def test_an_ended_mentor_gets_none(self):
        person = self.seat('scholars_only_mentor')
        self.assertEqual(self.contact(person, self.ended), (None, None))

    def test_the_applications_read_sees_it_as_on_the_case_today(self):
        person = self.seat('org_admin_mentor')
        self.assertTrue(reads_application(person, self.theirs))
        self.assertEqual(self.contact(person, self.ended)[1], 'scholar-ended@example.test')

    def test_the_scholars_key_alone_adds_no_contact(self):
        person = make_admin('admin', owning_org=self.org, **SCHOLARS_ONLY,
                            first_seen_at=timezone.now())
        self.assertEqual(self.contact(person, self.app), (None, None))


class TestTheFileRhythm(_PathBase):
    def test_the_tab_reader_and_the_mentor_get_the_rhythm_others_the_intake_only(self):
        person = self.seat('scholars_only_mentor')
        own = authed_client(person).get(f'{API}{self.app.pk}/').json()
        self.assertEqual(own['intake'], self.app.cohort.year)
        self.assertEqual(own['next_meeting_due'], (timezone.localdate()
                                                   + timezone.timedelta(days=self.app.cohort.mentor_meet_every_days)
                                                   ).isoformat())
        self.assertIs(own['mentor_concerned'], False)
        other = authed_client(person).get(f'{API}{self.theirs.pk}/').json()
        self.assertEqual(other['intake'], self.theirs.cohort.year)
        self.assertNotIn('next_meeting_due', other)
        self.assertNotIn('mentor_concerned', other)
        self.assertNotIn('mentor', other)
        lead = authed_client(self.lead).get(f'{API}{self.theirs.pk}/').json()
        self.assertIn('next_meeting_due', lead)

    def test_the_mentor_sees_only_their_own_concern(self):
        person = self.seat('scholars_only_mentor')
        MentoringSession.objects.create(application=self.app, mentor=self.mine, mode='video', minutes=30,
                                        met_on=timezone.localdate(), notes='Placeholder.', concern=True,
                                        logged_by_mentor=True, logged_by_email='mentor-a@example.test')
        self.assertIs(authed_client(person).get(f'{API}{self.app.pk}/').json()['mentor_concerned'], False)
        self.assertIs(authed_client(self.lead).get(f'{API}{self.app.pk}/').json()['mentor_concerned'], True)


class TestTheList(_PathBase):
    def test_scope_intakes_and_the_rows_this_seat_mentors(self):
        person = self.seat('scholars_only_mentor')
        body = authed_client(person).get(API).json()
        self.assertEqual(body['scope'], 'all')
        self.assertEqual(body['intakes'], [self.app.cohort.year])
        self.assertTrue(body['acts_as_mentor'])
        self.assertEqual(body['mentee_ids'], [self.app.pk])
        lead = authed_client(self.lead).get(API).json()
        self.assertEqual((lead['scope'], lead['acts_as_mentor'], lead['mentee_ids']), ('all', False, []))
        mentor = authed_client(self.login).get(API).json()
        self.assertEqual((mentor['scope'], mentor['mentee_ids']), ('mentor', []))   # Mentor A has none now

    def test_acts_as_mentor_is_the_seat_not_the_page(self):
        """Review follow-up (12 Dec 2026): in scope 'all' a seat that mentors anyone now acts as a mentor, even
        when its mentee is filtered off the page; a seat that mentors no one does not."""
        person = self.seat('scholars_only_mentor')
        client = authed_client(person)
        searched = client.get(API, {'search': 'NO SUCH SCHOLAR'}).json()
        self.assertEqual((searched['scope'], searched['count'], searched['mentee_ids'], searched['acts_as_mentor']),
                         ('all', 0, [], True))
        other_page = client.get(API, {'page_size': 1, 'page': 1}).json()
        if self.app.pk in other_page['mentee_ids']:
            other_page = client.get(API, {'page_size': 1, 'page': 2}).json()
        self.assertEqual((other_page['mentee_ids'], other_page['acts_as_mentor']), ([], True))
        nobody = make_admin('admin', owning_org=self.org, **SCHOLARS_ONLY, first_seen_at=timezone.now(),
                            email='not-a-mentor@example.test')
        for seat in (self.lead, nobody):
            with self.subTest(seat=seat.email):
                body = authed_client(seat).get(API, {'search': 'NO SUCH SCHOLAR'}).json()
                self.assertEqual((body['scope'], body['acts_as_mentor']), ('all', False))

    def test_the_mentor_path_honours_its_own_mentor_and_rhythm_filters(self):
        person = self.seat('scholars_only_mentor')
        client = authed_client(person)
        own = client.get(API, {'mentor': person.mentor_id, 'rhythm': 'first_meeting'}).json()
        self.assertEqual([r['id'] for r in own['results']], [self.app.pk])
        self.assertIn('last_met', own['results'][0])
        self.assertFalse(set(scholars.MENTORING_KEYS) & set(own['summary']))     # the tiles count everyone
        # Another mentor's id is ignored, as before: the whole list, without the mentoring columns.
        every = client.get(API, {'mentor': self.other.pk}).json()
        self.assertEqual(every['count'], 3)
        self.assertNotIn('last_met', every['results'][0])

    def test_the_status_sort_is_for_admins_only(self):
        from apps.scholarship.models import ScholarshipApplication
        ScholarshipApplication.objects.filter(pk=self.theirs.pk).update(maintenance_substate='probation')
        ids = [r['id'] for r in authed_client(self.lead).get(API, {'sort': '-status'}).json()['results']]
        self.assertEqual(ids[0], self.theirs.pk)
        self.assertIn('status', scholars.SORTS)

    def test_the_card_and_the_list_count_the_current_stint_only(self):
        MentoringSession.objects.create(application=self.app, mentor=self.mine, mode='video', minutes=30,
                                        assignment=self.app.mentor_assignments.get(ended_at__isnull=True),
                                        met_on=timezone.localdate(), notes='Placeholder.',
                                        logged_by_mentor=True, logged_by_email='mentor-a@example.test')
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, self.mine, email_student=False)
        cards = {c['key']: c for c in authed_client(self.login).get(PENDING).json()['cards']
                 if c['key'] in my_pending.MENTOR_CARDS}
        self.assertEqual(cards['first_meeting']['count'], 1)
        listed = authed_client(self.login).get(API, cards['first_meeting']['filter']).json()
        self.assertEqual([r['id'] for r in listed['results']], [self.app.pk])
        self.assertIsNone(listed['results'][0]['last_met'])


class TestTheServedYourMenteeFlag(_PathBase):
    """S6e 1c round 2 (M1): the file serves `is_your_mentee` — this seat is the scholar's CURRENT mentor, the
    list's `mentee_ids` meaning — so the web draws Log a meeting, Mark reviewed, the note box and the rhythm from
    it instead of guessing from the served rhythm and its own door mirror."""

    def flag(self, person, app):
        r = authed_client(person).get(f'{API}{app.pk}/')
        self.assertEqual(r.status_code, 200, r.content[:200])
        return r.json()['is_your_mentee']

    def test_true_for_the_current_mentor_in_either_scope(self):
        for name in ('admin_mentor', 'scholars_only_mentor', 'reviewer_mentor'):
            with self.subTest(seat=name):
                person = self.seat(name)
                self.assertIs(self.flag(person, self.app), True)
                # The list's meaning, the same answer for the same seat.
                self.assertEqual(authed_client(person).get(API).json()['mentee_ids'], [self.app.pk])

    def test_a_mentor_login_reads_it_true(self):
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, self.mine, email_student=False)
        self.assertIs(self.flag(self.login, self.app), True)

    def test_false_for_an_ended_mentor_and_another_mentors_scholar(self):
        for name in ('admin_mentor', 'scholars_only_mentor'):
            with self.subTest(seat=name):
                person = self.seat(name)
                self.assertIs(self.flag(person, self.ended), False)
                self.assertIs(self.flag(person, self.theirs), False)

    def test_false_for_the_lead_and_a_plain_mentoring_reader(self):
        reader = make_admin('admin', owning_org=self.org, first_seen_at=timezone.now(),
                            email='mentoring-reader@example.test')
        self.assertTrue(mentoring.may_read_mentoring(reader))       # not vacuous: they read the Mentoring tab
        self.assertIsNone(reader.mentor_id)
        for seat in (self.lead, reader):
            with self.subTest(seat=seat.email):
                body = authed_client(seat).get(f'{API}{self.app.pk}/').json()
                self.assertIn('next_meeting_due', body)               # the rhythm alone no longer means "yours"
                self.assertIs(body['is_your_mentee'], False)
