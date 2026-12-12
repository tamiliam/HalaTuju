"""S6e part 1 (owner Q1, 11 Dec 2026): a MENTOR-ONLY caller on the Scholars page.

Pinned through the real endpoints:
  * the door rows — own current scholar, another mentor's scholar, the switch "Mentor assigned students"
    off, an ended assignment, an admin who also mentors, an admin — on every Scholars door: Overview,
    Results, Mentoring, Growth and Surveys read; Money, Contract, Letters, Activity and the thank-yous answer
    404 (as for a scholar not theirs);
  * the payload strip: the file is `scholars.MENTOR_FILE_KEYS` + the contact, the list drops
    `MENTOR_ROW_DROP` / `MENTOR_SUMMARY_DROP` and gains the phone for the row's Call button; the file's
    controls are all off but the note (review L1);
  * the list for a mentor: search never reads the IC (M2), "Mentor concerned" counts their own concerns
    only (L2), sort only by name / CGPA / #id (L3), the sub-state and hold filters ignored;
  * the Mentoring tab narrowed (TD-NEW-s6e-mentor-scholars-read-narrow): their own meetings in full, every
    other meeting as date + how (`mentor_desk.meeting_dict`), the concern banner counts their own only;
  * the tab's controls (assign, change mentor, end, mark handled) are refused by the server;
  * writes: a meeting with the concern tick and an activity note, allowed and refused — a mentor LOGIN
    included (review M1), reading only My students' form fields;
  * `/admin/role/` `mentor_scholars`, true and false.
Placeholders only — no real person's details.
"""
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin
from apps.scholarship import mentor_desk, mentoring, scholars
from apps.scholarship.models import Mentor, MentorAssignment, MentoringSession
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_student
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor
from apps.scholarship.views_admin.base import scholars_scope
from apps.scholarship.views_admin.scholars import MENTOR_ROW_DROP, MENTOR_SUMMARY_DROP

API = '/api/v1/admin/scholarship/scholars/'
ROLE = '/api/v1/admin/role/'
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
PHONE = '012-000 0000'                                   # an obviously fake phone


def shown(pk):
    """Overview, Results, Mentoring, Growth, Surveys (owner Q1 + the Results answer, 11 Dec)."""
    return {'file': f'{API}{pk}/', 'results': f'{API}{pk}/results/', 'mentoring': f'{API}{pk}/mentoring/',
            'growth': f'{API}{pk}/development/', 'surveys': f'{API}{pk}/surveys/'}


def hidden(pk):
    """Money, Contract, Letters, Activity and the thank-yous (review L4, owner 11 Dec: hidden like the other
    doors — the thank-yous name the sponsor and the decision, which a mentor does not need)."""
    return {'money': f'{API}{pk}/money/', 'contract': f'{API}{pk}/contract/', 'letters': f'{API}{pk}/letters/',
            'letter pdf': f'{API}{pk}/letters/999999/pdf/', 'activity': f'{API}{pk}/activity/',
            'thanks': f'{API}{pk}/graduation-messages/'}


def today():
    return timezone.localdate().isoformat()


def meeting(**over):
    return {'met_on': today(), 'mode': 'video', 'minutes': 30, 'notes': 'Placeholder note.', **over}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.app = _scholar(student=make_student(name='SCHOLAR ONE', contact_email='scholar.one@example.invalid',
                                                 contact_phone=PHONE))
        self.org = self.app.owning_organisation
        self.lead = make_admin('org_admin', owning_org=self.org)
        self.mine = make_mentor(self.org, 'Mentor A', email='mentor.a@example.invalid')
        self.other = make_mentor(self.org, 'Mentor B', email='mentor.b@example.invalid')
        self.login = mentoring._login(self.mine)
        self.other_login = mentoring._login(self.other)
        mentoring.assign(self.lead, self.app, self.mine, email_student=False)
        self.theirs = _scholar(cohort=self.app.cohort)
        mentoring.assign(self.lead, self.theirs, self.other, email_student=False)
        mail.outbox.clear()

    def set_switch(self, login, on):
        row = PartnerAdmin.objects.get(pk=login.pk)
        PartnerAdmin.objects.filter(pk=row.pk).update(
            permissions=sp.stored_with_switches(row, sp.MENTOR_DEFAULT_ON if on else ()))
        return PartnerAdmin.objects.get(pk=row.pk)

    def staff_mentor(self, role='reviewer', **kw):
        """A team member who mentors this scholar now, WITHOUT the `scholars` key (the mentor scope)."""
        person = make_admin(role, owning_org=self.org, first_seen_at=timezone.now(), **kw)
        person.mentor = Mentor.objects.create(organisation=self.org)
        person.save(update_fields=['mentor'])
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, person.mentor, email_student=False)
        mail.outbox.clear()
        return person

    def admin_mentor(self):
        """An org admin (the `scholars` key) who also mentors this scholar now: admins are unchanged."""
        return self.staff_mentor('org_admin')

    def second(self, name='SCHOLAR TWO'):
        """A second current scholar of Mentor A, who shared no phone."""
        app = _scholar(cohort=self.app.cohort, student=make_student(name=name))
        mentoring.assign(self.lead, app, self.mine, email_student=False)
        mail.outbox.clear()
        return app

    def ids(self, client, **params):
        return [r['id'] for r in client.get(API, params).json()['results']]


class TestDoorRows(_Base):
    def assert_doors(self, client, pk, shown_code, hidden_code):
        for name, url in shown(pk).items():
            with self.subTest(door=name, pk=pk):
                self.assertEqual(client.get(url).status_code, shown_code, url)
        for name, url in hidden(pk).items():
            if name == 'letter pdf':
                continue                       # no letter seeded: checked on its own below
            with self.subTest(door=name, pk=pk):
                self.assertEqual(client.get(url).status_code, hidden_code, url)

    def test_own_current_scholar(self):
        client = authed_client(self.login)
        self.assert_doors(client, self.app.id, 200, 404)
        self.assertEqual(client.get(hidden(self.app.id)['letter pdf']).status_code, 404)
        self.assertEqual([r['id'] for r in client.get(API).json()['results']], [self.app.id])

    def test_another_mentors_scholar(self):
        self.assert_doors(authed_client(self.login), self.theirs.id, 404, 404)

    def test_switch_off(self):
        login = self.set_switch(self.login, False)
        client = authed_client(login)
        self.assert_doors(client, self.app.id, 403, 403)
        self.assertEqual(client.get(API).status_code, 403)

    def test_ended_assignment(self):
        mentoring.end(self.lead, self.app)
        self.assert_doors(authed_client(self.login), self.app.id, 404, 404)

    def test_admin_who_also_mentors_is_unchanged(self):
        person = self.admin_mentor()
        client = authed_client(person)
        self.assert_doors(client, self.app.id, 200, 200)
        body = client.get(shown(self.app.id)['file']).json()
        self.assertIs(body['mentor_view'], False)
        self.assertIn('status', body)

    def test_admin_is_unchanged(self):
        client = authed_client(self.lead)
        self.assert_doors(client, self.app.id, 200, 200)
        self.assert_doors(client, self.theirs.id, 200, 200)


class TestPayloadStrip(_Base):
    def test_the_file_is_the_allowlist_and_the_contact(self):
        body = authed_client(self.login).get(f'{API}{self.app.id}/').json()
        self.assertEqual(set(body), set(scholars.MENTOR_FILE_KEYS) | {'email', 'phone', 'mentor_view', 'controls'})
        self.assertEqual((body['email'], body['phone']), ('scholar.one@example.invalid', PHONE))
        full = authed_client(self.lead).get(f'{API}{self.app.id}/').json()
        stripped = set(full) - set(body)
        self.assertTrue({'status', 'maintenance_substate'} <= stripped, stripped)
        self.assertFalse(any(k in body for k in ('money', 'contract', 'letters', 'last_activity_at')))

    def test_the_list_rows_drop_and_gain_the_phone(self):
        body = authed_client(self.login).get(API).json()
        row = body['results'][0]
        self.assertFalse(set(MENTOR_ROW_DROP) & set(row), row)
        self.assertEqual(row['phone'], PHONE)
        self.assertFalse(set(MENTOR_SUMMARY_DROP) & set(body['summary']))
        admin_row = authed_client(self.lead).get(API).json()['results'][0]
        self.assertNotIn('phone', admin_row)
        self.assertIn('status', admin_row)

    def test_a_scholar_who_shared_no_phone_is_blank(self):
        two = self.second()
        client = authed_client(self.login)
        phones = {r['id']: r['phone'] for r in client.get(API).json()['results']}
        self.assertEqual(phones, {self.app.id: PHONE, two.id: ''})
        self.assertEqual(client.get(f'{API}{two.id}/').json()['phone'], '')

    def test_the_hold_filters_are_ignored_for_a_mentor(self):
        client = authed_client(self.login)
        self.assertEqual(self.ids(client, on_hold='1'), [self.app.id])

    def test_the_substate_filter_is_ignored_for_a_mentor(self):
        other = next(s for s in scholars.SUBSTATES if s != self.app.maintenance_substate)
        self.assertEqual(self.ids(authed_client(self.login), substate=other), [self.app.id])
        self.assertNotIn(self.app.id, self.ids(authed_client(self.lead), substate=other))

    def test_the_controls_are_all_off_but_the_note_with_no_money_read(self):
        """Review L1: no close refusal and no `has_live_money` read for a mentor — the note door alone."""
        with mock.patch('apps.scholarship.closure.has_live_money', return_value=True) as money:
            body = authed_client(self.login).get(f'{API}{self.app.id}/').json()
        money.assert_not_called()
        self.assertEqual(body['controls'], {
            'can_review_results': False, 'can_write_activity': True, 'can_mark_staff_only': False,
            'can_set_substate': False, 'can_hold': False, 'close_reasons': [], 'close_refusal': ''})
        self.assertIs(body['mentor_view'], True)


class TestMentorList(_Base):
    def test_search_never_reads_the_ic(self):
        """Review M2: a mentor finds their scholar by name or #id, never by an IC they were never shown."""
        nric = self.app.profile.nric
        mentor, admin = authed_client(self.login), authed_client(self.lead)
        for text in (nric, nric.replace('-', ''), nric.replace('-', '')[:6]):
            with self.subTest(search=text):
                self.assertEqual(self.ids(mentor, search=text), [])
                self.assertIn(self.app.id, self.ids(admin, search=text))
        for text in ('SCHOLAR ONE', f'#{self.app.id}', PHONE):
            with self.subTest(search=text):
                self.assertEqual(self.ids(mentor, search=text), [self.app.id])

    def test_search_never_reads_the_notify_email_for_a_mentor(self):
        """Review round 1: the notify email is never served to a mentor, so their search cannot confirm a
        guess at it; staff search still finds it."""
        type(self.app).objects.filter(pk=self.app.pk).update(notify_email='notify.only@example.invalid')
        for text in ('notify.only@example.invalid', 'notify.only'):
            with self.subTest(search=text):
                self.assertEqual(self.ids(authed_client(self.login), search=text), [])
                self.assertEqual(self.ids(authed_client(self.lead), search=text), [self.app.id])

    def test_mentor_concerned_counts_their_own_concerns_only(self):
        """Review L2: a previous mentor's open concern is not this mentor's row, tile or filter."""
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, self.other, email_student=False)
        mentor_desk.log_own_session(self.other_login, self.app.id, met_on=today(), mode='phone',
                                    notes='Other mentor note.', concern=True)
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, self.mine, email_student=False)
        client = authed_client(self.login)

        def reading():
            body = client.get(API).json()
            return body['results'][0]['mentor_concerned'], body['summary']['mentor_concerned']

        self.assertEqual(reading(), (False, 0))
        # S6e part 1a-A (plan 3a): a mentor's Mentoring filter is "Asked for help" only; this one is ignored.
        self.assertEqual(self.ids(client, mentoring='mentor_concerned'), [self.app.id])
        admin = authed_client(self.lead).get(API, {'mentoring': 'mentor_concerned'}).json()
        self.assertEqual([r['id'] for r in admin['results']], [self.app.id])          # admins unchanged
        mentor_desk.log_own_session(self.login, self.app.id, met_on=today(), mode='video', notes='x',
                                    concern=True)
        self.assertEqual(reading(), (True, 1))

    def test_sort_only_by_name_cgpa_or_id(self):
        """Review L3: any other `?sort=` falls back to the default (name) for a mentor. (S6e part 1a-A adds
        due, year and last met to theirs: `test_s6e_scholars_filters`.)"""
        two = self.second(name='ZZZ SCHOLAR')                 # last by name, first by -id
        mentor = authed_client(self.login)
        by_name, by_newest = [self.app.id, two.id], [two.id, self.app.id]
        self.assertEqual(self.ids(mentor), by_name)
        self.assertEqual(self.ids(mentor, sort='-id'), by_newest)               # an allowed key still works
        # Every other key made to order by newest first: the mentor still gets the name order.
        with mock.patch.dict(scholars.SORTS, {'activity': ('-id',), '-activity': ('-id',), 'due': ('-id',)}):
            for key in ('activity', '-activity', 'nonsense'):
                with self.subTest(sort=key):
                    self.assertEqual(self.ids(mentor, sort=key), by_name)
            admin = self.ids(authed_client(self.lead), sort='activity')
            self.assertEqual([i for i in admin if i in by_name], by_newest)      # admins unchanged


class TestNarrowMeetings(_Base):
    def setUp(self):
        super().setUp()
        # Mentor B mentored this scholar first (a meeting with a concern), then Mentor A took over.
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, self.other, email_student=False)
        mentor_desk.log_own_session(self.other_login, self.app.id, met_on=today(), mode='phone',
                                    notes='Other mentor note.', next_step='Other step.', concern=True)
        mentoring.end(self.lead, self.app, reason='Placeholder reason.')
        mentoring.assign(self.lead, self.app, self.mine, email_student=False)
        mentor_desk.log_own_session(self.login, self.app.id, met_on=today(), mode='video',
                                    notes='Own note.', next_step='Own step.', concern=True)
        r = authed_client(self.lead).post(f'{API}{self.app.id}/mentoring/sessions/', meeting(notes='Staff note.'),
                                          format='json')
        self.assertEqual(r.status_code, 201, r.content)
        mail.outbox.clear()

    def test_own_in_full_others_date_and_how(self):
        tab = authed_client(self.login).get(f'{API}{self.app.id}/mentoring/').json()
        own = [m for m in tab['meetings'] if m['by_you']]
        others = [m for m in tab['meetings'] if not m['by_you']]
        self.assertEqual(len(own), 1)
        self.assertEqual((own[0]['notes'], own[0]['next_step'], own[0]['concern']), ('Own note.', 'Own step.', True))
        self.assertEqual(len(others), 2)
        for m in others:
            self.assertEqual(set(m), {'id', 'met_on', 'mode', 'by_you'})
        self.assertNotIn('Other mentor note.', str(tab))
        self.assertNotIn('Staff note.', str(tab))
        self.assertEqual(tab['concern']['count'], 1)                # their own only
        self.assertEqual((tab['can_act'], tab['assignable'], tab['can_log_meeting']), (False, [], True))
        for h in tab['history']:
            self.assertNotIn('end_reason', h)
            self.assertNotIn('ended_by', h)

    def test_the_admin_still_reads_every_note(self):
        tab = authed_client(self.lead).get(f'{API}{self.app.id}/mentoring/').json()
        text = str(tab)
        for note in ('Own note.', 'Other mentor note.', 'Staff note.'):
            self.assertIn(note, text)
        self.assertEqual(tab['concern']['count'], 2)

    def test_an_admin_who_mentors_still_reads_every_note_and_the_full_history(self):
        """Review L5: an admin who mentors works through `mentoring.edit`, not the mentor scope."""
        tab = authed_client(self.admin_mentor()).get(f'{API}{self.app.id}/mentoring/').json()
        text = str(tab)
        for note in ('Own note.', 'Other mentor note.', 'Staff note.'):
            self.assertIn(note, text)
        self.assertIs(tab['can_act'], True)
        self.assertIn('Placeholder reason.', [h.get('end_reason') for h in tab['history']])


    NARROW = {'id', 'met_on', 'mode', 'by_you'}
    HANDOVER = 'Placeholder handover note.'

    def scholars_only_mentor(self):
        """Review round 2 (M2): a seat holding the `scholars` key ALONE (no Mentoring read), made the CURRENT
        mentor (Mentor A's spell ends with a handover note for them); it logs one meeting of its own."""
        person = make_admin('admin', owning_org=self.org, permissions=['scholars'], pre_m2b=True, joined=False,
                            first_seen_at=timezone.now(), email='scholars-only-mentor@example.invalid')
        person.mentor = Mentor.objects.create(organisation=self.org)
        person.save(update_fields=['mentor'])
        mentoring.end(self.lead, self.app, reason='Placeholder reason two.', handover_note=self.HANDOVER)
        mentoring.assign(self.lead, self.app, person.mentor, email_student=False)
        r = authed_client(person).post(f'{API}{self.app.id}/mentoring/sessions/',
                                       meeting(notes='Seat note.', next_step='Seat step.'), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        mail.outbox.clear()
        return person

    def test_a_scholars_only_mentor_seat_reads_the_mentors_narrow_body(self):
        person = self.scholars_only_mentor()
        self.assertEqual((scholars_scope(person), mentoring.may_read_mentoring(person)), ('all', False))
        tab = authed_client(person).get(f'{API}{self.app.id}/mentoring/').json()
        own = [m for m in tab['meetings'] if m['by_you']]
        others = [m for m in tab['meetings'] if not m['by_you']]
        self.assertEqual([(m['notes'], m['next_step']) for m in own], [('Seat note.', 'Seat step.')])
        self.assertEqual(len(others), 3)                # Mentor B's, Mentor A's and the staff meeting
        for m in others:
            self.assertEqual(set(m), self.NARROW)
        for text in ('Other mentor note.', 'Own note.', 'Staff note.', 'Other step.', 'Own step.',
                     'Placeholder reason.', 'Placeholder reason two.'):
            self.assertNotIn(text, str(tab))
        self.assertIsNone(tab['concern'])               # neither earlier mentor's open concern is theirs
        # The handover note as the mentor login reads it (`test_s6e_handover_note`): the one left for THEM at the
        # top, never in a history row; a history row never names the reason or who ended it.
        self.assertEqual(tab['handover_note'], self.HANDOVER)
        self.assertEqual(len(tab['history']), 3)       # A's first (empty) spell, B's, A's second
        for h in tab['history']:
            for key in ('end_reason', 'ended_by', 'handover_note'):
                self.assertNotIn(key, h)

    def test_a_returning_mentor_reads_their_own_earlier_spell_in_full(self):
        """M3 (owner, 12 Dec 2026): Mentor A logged a meeting (setUp), was ended; Mentor B took over and logged
        one, was ended; A is back. A reads THEIR OWN first-spell meeting in full; B's meetings and the staff
        meeting stay date and how only. A's own earlier open concern still counts; B's never does."""
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, self.other, email_student=False)
        mentor_desk.log_own_session(self.other_login, self.app.id, met_on=today(), mode='phone',
                                    notes='Other mentor second note.', next_step='Other second step.', concern=True)
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, self.mine, email_student=False)
        mail.outbox.clear()
        tab = authed_client(self.login).get(f'{API}{self.app.id}/mentoring/').json()
        own = [m for m in tab['meetings'] if m['by_you']]
        others = [m for m in tab['meetings'] if not m['by_you']]
        self.assertEqual([(m['notes'], m['next_step'], m['concern']) for m in own], [('Own note.', 'Own step.', True)])
        self.assertEqual(len(others), 3)                # Mentor B's two and the staff meeting
        for m in others:
            self.assertEqual(set(m), self.NARROW)
        for text in ('Other mentor note.', 'Other mentor second note.', 'Other second step.', 'Staff note.'):
            self.assertNotIn(text, str(tab))
        self.assertEqual(tab['concern']['count'], 1)    # their own earlier concern; B's two never


class TestControlsRefused(_Base):
    """The Mentoring tab's controls, each refused for a mentor-only caller — a mentor login (`get_admin`)
    and a team member who mentors without the `scholars` key (`_file_for`) — with nothing changed."""

    def controls(self):
        return {
            'assign': (f'{API}{self.app.id}/mentoring/assign/', {'mentor_id': self.other.pk}),
            'change mentor': (f'{API}{self.app.id}/mentoring/assign/', {'mentor_id': self.other.pk,
                                                                        'reason': 'Placeholder.'}),
            'end': (f'{API}{self.app.id}/mentoring/end/', {'reason': 'Placeholder.'}),
            'mark handled': (f'{API}{self.app.id}/mentoring/handle-concern/', {}),
        }

    def check(self, client, mentor_id):
        for name, (url, body) in self.controls().items():
            with self.subTest(control=name):
                self.assertEqual(client.post(url, body, format='json').status_code, 403, url)
        open_ = MentorAssignment.objects.filter(application_id=self.app.id, ended_at__isnull=True)
        self.assertEqual(list(open_.values_list('mentor_id', flat=True)), [mentor_id])   # nothing changed

    def test_a_mentor_login(self):
        mentor_desk.log_own_session(self.login, self.app.id, met_on=today(), mode='video', notes='x', concern=True)
        self.check(authed_client(self.login), self.mine.pk)
        tab = authed_client(self.lead).get(f'{API}{self.app.id}/mentoring/').json()
        self.assertEqual(tab['concern']['count'], 1)               # not marked handled

    def test_a_team_member_who_mentors(self):
        person = self.staff_mentor()
        self.check(authed_client(person), person.mentor.pk)


class TestWrites(_Base):
    def test_a_team_member_who_mentors_logs_a_meeting_with_the_concern_and_a_note(self):
        person = self.staff_mentor()
        client = authed_client(person)
        r = client.post(f'{API}{self.app.id}/mentoring/sessions/', meeting(concern=True), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        own = [m for m in r.json()['meetings'] if m['by_you']]
        self.assertEqual((len(own), own[0]['concern']), (1, True))
        self.assertEqual(r.json()['concern']['count'], 1)
        r = client.post(f'{API}{self.app.id}/activity/', {'kind': 'note', 'body': 'Placeholder.'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)

    def test_a_mentor_login_adds_a_note_and_logs_a_meeting(self):
        """Review M1 (owner): the meeting door is opted in for a mentor login, as My students'."""
        client = authed_client(self.login)
        r = client.post(f'{API}{self.app.id}/activity/', {'kind': 'note', 'body': 'Placeholder.'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        r = client.post(f'{API}{self.app.id}/mentoring/sessions/', meeting(concern=True), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        own = [m for m in r.json()['meetings'] if m['by_you']]
        self.assertEqual((len(own), own[0]['concern']), (1, True))

    def test_a_mentor_login_sets_no_field_beyond_my_students_form(self):
        """Who logged it, the mentor and the assignment come from the lock; `concern` only a literal true."""
        current = MentorAssignment.objects.get(application_id=self.app.id, ended_at__isnull=True)
        extra = {'mentor': self.other.pk, 'mentor_id': self.other.pk, 'logged_by_mentor': False,
                 'logged_by_email': 'someone.else@example.invalid', 'assignment': 999999,
                 'assignment_id': 999999, 'application': self.theirs.id, 'application_id': self.theirs.id,
                 'concern': 'yes', 'concern_handled_at': today(),
                 'concern_handled_by_email': 'someone.else@example.invalid'}
        r = authed_client(self.login).post(f'{API}{self.app.id}/mentoring/sessions/',
                                           meeting(notes='Form note.', **extra), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        row = MentoringSession.objects.get(notes='Form note.')
        self.assertEqual((row.application_id, row.mentor_id, row.assignment_id, row.logged_by_mentor,
                          row.logged_by_email, row.concern, row.concern_handled_at, row.concern_handled_by_email),
                         (self.app.id, self.mine.pk, current.pk, True, self.login.email, False, None, ''))
        self.assertFalse(MentoringSession.objects.filter(application_id=self.theirs.id).exists())

    def test_a_mentor_login_is_refused_the_meeting_elsewhere(self):
        client = authed_client(self.login)
        url = f'{API}{{}}/mentoring/sessions/'
        self.assertEqual(client.post(url.format(self.theirs.id), meeting(), format='json').status_code, 404)
        login = self.set_switch(self.login, False)
        self.assertEqual(authed_client(login).post(url.format(self.app.id), meeting(), format='json')
                         .status_code, 403)
        self.set_switch(self.login, True)
        mentoring.end(self.lead, self.app)
        self.assertEqual(client.post(url.format(self.app.id), meeting(), format='json').status_code, 404)
        self.assertFalse(MentoringSession.objects.filter(logged_by_mentor=True).exists())

    def test_refused_on_another_mentors_scholar(self):
        person = self.staff_mentor()
        client = authed_client(person)
        self.assertEqual(client.post(f'{API}{self.theirs.id}/mentoring/sessions/', meeting(), format='json')
                         .status_code, 404)
        self.assertEqual(client.post(f'{API}{self.theirs.id}/activity/', {'kind': 'note', 'body': 'x'},
                                     format='json').status_code, 404)

    def test_refused_when_switched_off(self):
        person = self.staff_mentor(permissions=['review'])               # a stored list to switch
        self.assertEqual(scholars_scope(person), 'mentor')
        person = self.set_switch(person, False)
        self.assertEqual(scholars_scope(person), 'none')
        client = authed_client(person)
        self.assertEqual(client.post(f'{API}{self.app.id}/mentoring/sessions/', meeting(), format='json')
                         .status_code, 403)
        self.assertEqual(client.post(f'{API}{self.app.id}/activity/', {'kind': 'note', 'body': 'x'},
                                     format='json').status_code, 403)
        login = self.set_switch(self.login, False)
        self.assertEqual(authed_client(login).post(f'{API}{self.app.id}/activity/', {'kind': 'note', 'body': 'x'},
                                                   format='json').status_code, 403)

    def test_refused_after_the_end(self):
        person = self.staff_mentor()
        mentoring.end(self.lead, self.app)
        self.assertEqual(authed_client(person).post(f'{API}{self.app.id}/mentoring/sessions/', meeting(),
                                                    format='json').status_code, 404)


class TestRoleFlag(_Base):
    def test_true_for_a_mentor_and_false_when_off(self):
        self.assertIs(authed_client(self.login).get(ROLE).json()['mentor_scholars'], True)
        login = self.set_switch(self.login, False)
        self.assertIs(authed_client(login).get(ROLE).json()['mentor_scholars'], False)

    def test_false_for_an_admin_who_does_not_mentor(self):
        self.assertIs(authed_client(self.lead).get(ROLE).json()['mentor_scholars'], False)

    def test_the_flag_is_the_gate(self):
        """The flag repeats `mentor_desk.mentor_of`'s two tests; pinned equal for every caller here — an admin
        who mentors included (review N1: the flag true, yet their file is the admin's, `mentor_view` false)."""
        person = self.admin_mentor()
        self.assertIs(authed_client(person).get(ROLE).json()['mentor_scholars'], True)
        self.assertIs(authed_client(person).get(f'{API}{self.app.id}/').json()['mentor_view'], False)
        for who in (self.login, self.other_login, self.lead, person, self.set_switch(self.login, False)):
            with self.subTest(who=who.pk):
                self.assertIs(authed_client(who).get(ROLE).json()['mentor_scholars'],
                              mentor_desk.mentor_of(PartnerAdmin.objects.get(pk=who.pk)) is not None)
