"""S6e part 1a items 6 and 8 (owner, 11 Dec 2026): the handover note and the cohort's meeting rhythm.

* The note is written at a mentor Change (`mentoring.assign`) or End (`mentoring.end`) on the ENDED row.
* It is read by the mentor who NOW holds the assignment (the note the previous assignment left) and by
  admins (history); a former mentor loses it; never in the student payload, never in the activity meta.
* `ScholarshipCohort.mentor_meet_every_days` defaults to 60.
Placeholders only — no real person's details.
"""
from django.test import TestCase, override_settings

from apps.scholarship import mentoring, mentoring_read
from apps.scholarship.models import MentorAssignment, StudentActivity
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor

API = '/api/v1/admin/scholarship/scholars/'
NOTE = 'Placeholder handover note.'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class HandoverNoteTests(TestCase):
    def setUp(self):
        self.app = _scholar()
        self.org = self.app.owning_organisation
        self.lead = make_admin('org_admin', owning_org=self.org)
        self.first = make_mentor(self.org, 'Mentor A', email='mentor.a@example.invalid')
        self.second = make_mentor(self.org, 'Mentor B', email='mentor.b@example.invalid')
        mentoring.assign(self.lead, self.app, self.first, email_student=False)

    def tab(self, who):
        return authed_client(who).get(f'{API}{self.app.id}/mentoring/')

    def test_the_change_door_takes_the_note(self):
        res = authed_client(self.lead).post(f'{API}{self.app.id}/mentoring/assign/', {
            'mentor_id': self.second.pk, 'reason': 'Placeholder reason.', 'handover_note': NOTE,
            'email_student': False}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['handover_note'], NOTE)

    def test_the_end_door_takes_the_note(self):
        res = authed_client(self.lead).post(f'{API}{self.app.id}/mentoring/end/', {
            'handover_note': NOTE}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(MentorAssignment.objects.get(application=self.app).handover_note, NOTE)

    def test_change_writes_the_note_on_the_ended_row(self):
        mentoring.assign(self.lead, self.app, self.second, email_student=False, handover_note=NOTE)
        ended = MentorAssignment.objects.get(application=self.app, mentor=self.first)
        self.assertEqual(ended.handover_note, NOTE)
        self.assertEqual(MentorAssignment.objects.get(application=self.app, mentor=self.second).handover_note, '')

    def test_end_writes_the_note(self):
        row = mentoring.end(self.lead, self.app, reason='Placeholder.', handover_note=NOTE)
        self.assertEqual(row.handover_note, NOTE)

    def test_the_new_mentor_reads_it_and_the_former_mentor_does_not(self):
        mentoring.assign(self.lead, self.app, self.second, email_student=False, handover_note=NOTE)
        now = self.tab(mentoring._login(self.second))
        self.assertEqual(now.status_code, 200)
        self.assertEqual(now.json()['handover_note'], NOTE)
        for h in now.json().get('history', []):
            self.assertNotIn('handover_note', h)
        self.assertEqual(self.tab(mentoring._login(self.first)).status_code, 404)

    def test_admin_reads_it_in_history_and_body(self):
        mentoring.assign(self.lead, self.app, self.second, email_student=False, handover_note=NOTE)
        body = self.tab(self.lead).json()
        self.assertEqual(body['handover_note'], NOTE)
        self.assertIn(NOTE, [h.get('handover_note') for h in body['history']])

    def test_no_note_before_the_first_mentor(self):
        body = mentoring_read.file_payload(self.lead, self.app)
        self.assertEqual(body['handover_note'], '')

    def test_never_in_the_student_payload_nor_the_activity_meta(self):
        mentoring.assign(self.lead, self.app, self.second, email_student=False, handover_note=NOTE)
        mentoring.end(self.lead, self.app, handover_note=NOTE)
        self.assertNotIn(NOTE, str(mentoring_read.student_payload(self.app)))
        metas = [str(a.meta) + a.body for a in StudentActivity.objects.filter(application=self.app)]
        self.assertTrue(metas)
        self.assertFalse(any(NOTE in m for m in metas))

    def test_the_cohort_rhythm_defaults_to_sixty_days(self):
        self.assertEqual(self.app.cohort.mentor_meet_every_days, 60)
