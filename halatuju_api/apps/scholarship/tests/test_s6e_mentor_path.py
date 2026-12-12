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
    mentors, each against a CURRENT mentee, an ENDED mentee and SOMEONE ELSE'S scholar, door by door.
No personal data: every name, address and phone here is an obvious placeholder.
"""
from django.utils import timezone

from apps.scholarship import mentoring, my_pending, scholars
from apps.scholarship.models import Mentor, MentoringSession, StudentActivity
from apps.scholarship.tests.factories import authed_client, make_admin, make_student
from apps.scholarship.tests.test_mentoring import _scholar
from apps.scholarship.tests.test_s6e_mentor_scholars import API, _Base, meeting
from apps.scholarship.views_admin.base import reads_application, scholars_scope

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
DOORS = ('file', 'mentoring', 'growth', 'growth file', 'sessions')
#: `{seat: {whose: {door: status}}}`. `growth file` with no upload is 404 once past the door. A meeting with
#: an ENDED mentee (no mentor now) is a staff entry for an edit holder, refused 409 `no_mentor` as today.
PINS = {
    'admin_mentor': {
        'current': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201},
        'ended': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 409},
        'theirs': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201},
    },
    'org_admin_mentor': {
        'current': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201},
        'ended': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 409},
        'theirs': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201},
    },
    'reviewer_mentor': {
        'current': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201},
        'ended': {'file': 404, 'mentoring': 404, 'growth': 404, 'growth file': 404, 'sessions': 404},
        'theirs': {'file': 404, 'mentoring': 404, 'growth': 404, 'growth file': 404, 'sessions': 404},
    },
    'scholars_only_mentor': {
        'current': {'file': 200, 'mentoring': 200, 'growth': 200, 'growth file': 404, 'sessions': 201},
        'ended': {'file': 200, 'mentoring': 403, 'growth': 403, 'growth file': 403, 'sessions': 403},
        'theirs': {'file': 200, 'mentoring': 403, 'growth': 403, 'growth file': 403, 'sessions': 403},
    },
}


class _PathBase(_Base):
    def setUp(self):
        super().setUp()
        self.ended = _scholar(cohort=self.app.cohort, student=make_student(
            name='SCHOLAR ENDED', contact_email='scholar-ended@example.test', contact_phone=FAKE_PHONE))
        type(self.app.profile).objects.filter(pk=self.app.profile_id).update(
            contact_email=FAKE_EMAIL, contact_phone=FAKE_PHONE)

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
                for door, code in doors.items():
                    with self.subTest(seat=name, whose=whose, door=door):
                        r = self.door(client, door, self.whose(whose).pk)
                        self.assertEqual(r.status_code, code, r.content[:200])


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
