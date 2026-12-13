"""Sprint S1, owner ruling A (2026-11-10): a MENTOR reading a student's file sees staff by NAME, never by
email address — on every tab, after staff have done real work on the file (a note, a reviewed result, a
letter issued and withdrawn with no name kept, mentoring assigned / ended / logged, a handled concern,
and a row by a writer nobody knows any more). Staff still see the addresses (their tab is unchanged).

S6e part 1a review round 1: the sweep also covers every OTHER body a mentor reaches: the Scholars list
(its rows carry a mentor field and a phone), the Overview's mentor cards (`my-pending`), the Growth tab
after a STAFF member reviewed a task, the Growth review POST's reply and the meeting POST's reply; and
the handover note left on the assignment reaches no mentor who is not the current one.
"""
from unittest.mock import patch

from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.scholarship import activity, mentoring, results_review
from apps.scholarship.models import Letter, MentoringSession, ModuleProgress
from apps.scholarship.models.activity import EVENT_RESULT_REVIEWED
from apps.scholarship.tests.factories import authed_client, record_result
from apps.scholarship.tests.test_development import _module
from apps.scholarship.tests.test_mentor_scholars import API, _Base, shown, tabs

UPLOAD = 'apps.scholarship.storage.upload_object'
GONE = 'gone.officer@example.invalid'
PENDING = '/api/v1/admin/scholarship/my-pending/'
HANDOVER = 'Placeholder handover note for the next mentor.'


class TestMentorsSeeNamesNotAddresses(_Base):
    def setUp(self):
        super().setUp()
        lead = self.lead
        PartnerAdmin.objects.filter(pk=lead.pk).update(name='Lead Officer')
        lead.refresh_from_db()
        activity.add_entry(self.app, 'note', 'Called about the slip.', actor_email=lead.email)
        activity.log_event(self.app, EVENT_RESULT_REVIEWED, actor_email=GONE,
                           meta={'by': GONE, 'semester': '2026 S1'})
        result = record_result(self.app, semester='2026 S1', cgpa='3.4')
        results_review.review(result, decision='accepted', by_email=lead.email)
        with patch(UPLOAD, return_value=True), self.captureOnCommitCallbacks(execute=True):
            r = authed_client(lead).post(f'{API}{self.app.id}/letters/', {
                'kind': 'general', 'language': 'en', 'note': 'Your payment date moves.'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        Letter.objects.filter(application=self.app).update(
            issued_by_name='', withdrawn_at=timezone.now(), withdrawn_by_email=lead.email, withdrawn_by_name='')
        mentoring.end(lead, self.app, reason='swap', handover_note=HANDOVER)
        mentoring.assign(lead, self.app, self.kavitha, email_student=False)
        mentoring.log_session(lead, self.app, met_on=timezone.localdate(),
                              mode='video', minutes=30, notes='Planned the term.')
        MentoringSession.objects.filter(application=self.app).update(
            concern=True, concern_handled_at=timezone.now(), concern_handled_by_email=lead.email)
        # S6e review round 1: a Growth task a STAFF member has reviewed (the reviewer's address is stored).
        self.module = _module(self.org)
        ModuleProgress.objects.create(module=self.module, application=self.app, task_text='My budget plan.',
                                      task_sent_at=timezone.now(), reviewed_at=timezone.now(),
                                      reviewed_by_email=lead.email, review_comment='Seen by staff.')

    def addresses(self):
        return [e for e in PartnerAdmin.objects.values_list('email', flat=True) if e] + [GONE]

    def test_no_staff_address_on_any_tab_a_mentor_reads(self):
        # S6e part 1 (owner Q1, 11 Dec 2026): a mentor reads only the shown() tabs; the rest answer
        # 404. Every tab is still swept, so an address can leak through neither kind of answer.
        client = self.client_for()
        for url in tabs(self.app.id):
            r = client.get(url)
            self.assertEqual(r.status_code, 200 if url in shown(self.app.id) else 404, url)
            body = r.content.decode().lower()
            for address in self.addresses():
                with self.subTest(url=url, address=address):
                    self.assertNotIn(address.lower(), body)

    def assert_no_address(self, label, r, status=200):
        self.assertEqual(r.status_code, status, (label, r.content[:300]))
        body = r.content.decode().lower()
        for address in self.addresses():
            with self.subTest(body=label, address=address):
                self.assertNotIn(address.lower(), body)
        return body

    def test_no_staff_address_in_any_other_body_a_mentor_reads_or_is_answered(self):
        # S6e review round 1: the list, the cards, the Growth tab after a staff review, and the replies of
        # the two mentor writes (Growth review, meeting log), each checked for every staff address.
        client = self.client_for()
        pk = self.app.id
        listed = client.get(API)
        self.assert_no_address('scholars list', listed)
        self.assertEqual([r['id'] for r in listed.json()['results']], [pk])
        self.assert_no_address('my-pending', client.get(PENDING))
        growth = self.assert_no_address('growth after a staff review', client.get(f'{API}{pk}/development/'))
        self.assertIn('seen by staff.', growth)
        self.assert_no_address('growth review reply', client.post(
            f'{API}{pk}/development/{self.module.id}/review/', {'comment': 'Well done.'}, format='json'))
        self.assert_no_address('meeting reply', client.post(f'{API}{pk}/mentoring/sessions/', {
            'met_on': str(timezone.localdate()), 'mode': 'video', 'minutes': 30, 'notes': 'Placeholder.'},
            format='json'), status=201)
        # The current mentor reads the handover note left for them (the fixture is live).
        self.assertIn(HANDOVER.lower(), client.get(f'{API}{pk}/mentoring/').content.decode().lower())

    def test_the_handover_note_reaches_no_mentor_but_the_current_one(self):
        other = self.client_for(mentoring._login(self.faizal))
        bodies = {'scholars list': other.get(API), 'my-pending': other.get(PENDING),
                  **{url: other.get(url) for url in tabs(self.app.id) + tabs(self.theirs.id)}}
        for label, r in bodies.items():
            body = r.content.decode().lower()
            with self.subTest(body=label):
                self.assertIn(r.status_code, (200, 404), label)
                self.assertNotIn(HANDOVER.lower(), body)
                for address in self.addresses():
                    self.assertNotIn(address.lower(), body)

    def test_their_names_still_show(self):
        client = self.client_for()
        tab = client.get(f'{API}{self.app.id}/mentoring/').json()
        # S6e part 1 (narrow read): a mentor's history entries carry no ended_by at all.
        self.assertNotIn('ended_by', tab['history'][0])
        # A meeting someone else logged reads as date + how only (mentor_desk.meeting_dict).
        self.assertNotIn('logged_by', tab['meetings'][0])
        self.assertEqual(tab['current']['email'], '')
        results = client.get(f'{API}{self.app.id}/results/').json()['results']
        self.assertEqual(results[0]['reviewed_by'], 'Lead Officer')

    def test_staff_still_see_the_addresses(self):
        client = authed_client(self.lead)
        tab = client.get(f'{API}{self.app.id}/mentoring/').json()
        self.assertEqual(tab['meetings'][0]['logged_by']['email'], self.lead.email)
        self.assertEqual(client.get(f'{API}{self.app.id}/results/').json()['results'][0]['reviewed_by'],
                         self.lead.email)
        log = client.get(f'{API}{self.app.id}/activity/').content.decode()
        self.assertIn(GONE, log)
        letters = client.get(f'{API}{self.app.id}/letters/').json()['letters']
        self.assertEqual(letters[0]['issued_by_name'], self.lead.email)

    def test_a_staff_mentor_sees_names_only_too(self):
        person = self.staff_mentor()
        body = authed_client(person).get(f'{API}{self.app.id}/mentoring/').content.decode().lower()
        for address in self.addresses():
            with self.subTest(address=address):
                self.assertNotIn(address.lower(), body)
