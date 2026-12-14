"""Audit fix sprint 1: the whole life of an IC our PDF renderer was too busy to open, through the real doors.

The officer asks at the cockpit's door, the student sends at the upload door, and the hourly command reads again. Only
the outside calls are mocked: Storage, the page renderer, Google and the model. Made-up files and people only.
"""
from contextlib import ExitStack
from datetime import timedelta
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.genuineness import sample_stamp
from apps.scholarship.models import ApplicantDocument, FundingNeed
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_RENDER_BUSY
from apps.scholarship.services.completeness import application_completeness
from apps.scholarship.tests.doc_keys import issued_key
from apps.scholarship.tests.doc_upload import post_doc
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, clean_card_documents, make_admin, make_application, make_cohort, make_org,
    make_student,
)
from apps.scholarship.tests.test_ic_busy_questions import _card
from apps.scholarship.tests.test_ic_render_codes import V, _render
from apps.scholarship.tests.test_ocr15_parent_ic_text import _vision

STUDENT, STUDENT_NRIC = 'ANIS A/P RAMAN', '030303-14-0211'
FATHER, FATHER_NRIC = 'RAMAN A/L SIVA', '000101-14-1111'
MOTHER, MOTHER_NRIC = 'KAMALA A/P SUPPIAH', '000101-14-5002'
BUSY = {'code': PDF_RENDER_BUSY}
CONSENT = '/api/v1/scholarship/consent/'
NOT_YET = 'ic_service_down'


def _reads(name, nric):
    return {'page': b'PNG', 'text': _card(name, nric)}


HERS, HIS, THE_STUDENTS = _reads(MOTHER, MOTHER_NRIC), _reads(FATHER, FATHER_NRIC), _reads(STUDENT, STUDENT_NRIC)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, DOC_GENUINENESS_CHECK_ENABLED=True,
                   IC_GEMINI_FALLBACK_ENABLED=False, CHECK2_STUDENT_QUERIES_ENABLED=True)
class _Walk(TestCase):
    stage = 'assigned'

    def setUp(self):
        self.org = make_org()
        self.officer = make_admin('reviewer', owning_org=self.org, email='officer@example.test',
                                  first_seen_at=timezone.now())
        self.student = make_student(name=STUDENT, nric=STUDENT_NRIC, household_size=4)
        kw = {'reviewer': self.officer} if self.stage == 'assigned' else {}
        self.app = make_application(
            self.stage, cohort=make_cohort(owning_organisation=self.org), student=self.student, income_route='salary',
            income_earner='mother', income_working_members=['mother'], father_name=FATHER, mother_name=MOTHER,
            father_occupation='homemaker', mother_occupation='clerk', **kw)
        self.sample = False                     # what the model says of the next page it is shown
        for patcher in (
                mock.patch.object(sample_stamp, '_ask_model', side_effect=lambda *a, **k: self.sample),
                mock.patch(V + 'ic_genuineness', side_effect=lambda *a, **k: {'status': 'genuine', 'reason': 'ok'}),
                mock.patch('apps.scholarship.storage.object_exists', return_value=True),
                mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.sent = 0

    def _outside(self, code=None, page=None, **vision):
        """Storage has the PDF; the renderer gives this page, or this reason for none; Google reads this text."""
        stack = ExitStack()
        stack.enter_context(mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'))
        stack.enter_context(mock.patch(V + '_pdf_first_page_png', return_value=page) if page else _render(code))
        stack.enter_context(_vision(**vision))
        return stack

    def _send(self, how, kind='parent_ic', member='mother', request_code=''):
        self.sent += 1
        with self._outside(**how):
            answer = post_doc(authed_client(self.student.supabase_user_id), {
                'doc_type': kind, 'household_member': member, 'request_code': request_code,
                'storage_path': issued_key(self.app, kind, self.sent), 'original_filename': 'card.pdf',
                'content_type': 'application/pdf', 'size': 1000})
        self.assertEqual(answer.status_code, 201, answer.content)
        return ApplicantDocument.objects.filter(application=self.app).latest('id')

    def _sweep(self, how):
        with self._outside(**how):
            call_command('reprocess_unread_ic', verbosity=0)

    def _hours_pass(self, hours):
        """Everything in the case happened this much earlier."""
        back = timedelta(hours=hours)
        for doc in ApplicantDocument.objects.filter(application=self.app):
            ApplicantDocument.objects.filter(pk=doc.pk).update(uploaded_at=doc.uploaded_at - back)
        for item in self.app.resolution_items.all():
            self.app.resolution_items.filter(pk=item.pk).update(created_at=item.created_at - back)

    def _live(self, kind='parent_ic', member='mother'):
        return list(ApplicantDocument.objects.filter(
            application=self.app, doc_type=kind, household_member=member, superseded_at__isnull=True)
            .values_list('pk', flat=True))


class ANewCopyTheOfficerAskedFor(_Walk):
    def _asks(self):
        answer = authed_client(self.officer).post(
            f'/api/v1/admin/scholarship/applications/{self.app.pk}/resolution-items/',
            {'kind': 'doc', 'doc_type': 'parent_ic', 'household_member': 'mother', 'prompt': 'A new copy, please'},
            format='json')
        self.assertEqual(answer.status_code, 200, answer.content)
        return self.app.resolution_items.filter(source='officer').latest('id')

    def _asked_and_busy(self):
        """Her good card, the officer's question, and a busy new copy sent to answer it."""
        good = self._send(HERS)
        self.assertEqual((self._live(), good.vision_name), ([good.pk], MOTHER))
        ask = self._asks()
        busy = self._send(BUSY, request_code=ask.code)
        self.assertEqual(busy.vision_error, PDF_RENDER_BUSY)
        self._still_asked(good, ask, busy)
        return good, ask, busy

    def _still_asked(self, good, ask, busy):
        for row in (good, ask, busy):
            row.refresh_from_db()
        self.assertEqual(self._live(), [good.pk])
        self.assertEqual((ask.status, ask.resolution_doc_id), ('open', None))
        self.assertEqual((busy.superseded_at is None, busy.superseded_by_id), (False, good.pk))

    def _closed_by(self, ask, doc):
        ask.refresh_from_db()
        self.assertEqual((ask.status, ask.resolved_by, ask.resolution_doc_id), ('resolved', 'student', doc.pk))

    def test_a_good_late_read_takes_the_place_and_closes_the_question(self):
        good, ask, busy = self._asked_and_busy()
        self._sweep(BUSY)                                       # still busy an hour later: nothing moves
        self._still_asked(good, ask, busy)
        self._sweep(HERS)
        good.refresh_from_db()
        busy.refresh_from_db()
        self.assertEqual((self._live(), busy.vision_name, busy.vision_error), ([busy.pk], MOTHER, ''))
        self.assertEqual((good.superseded_at is None, good.superseded_by_id), (False, busy.pk))
        self._closed_by(ask, busy)

    def test_a_sample_card_stays_out_and_is_flagged(self):
        good, ask, busy = self._asked_and_busy()
        self.sample = True
        self._sweep(HERS)
        self._still_asked(good, ask, busy)
        self.assertEqual(busy.vision_name, MOTHER)              # it was read
        self.assertTrue(sample_stamp.is_sample_flagged(busy))
        self.assertEqual(busy.vision_fields['authenticity']['status'], 'not_parent_ic')
        self.assertFalse(sample_stamp.is_sample_flagged(good))
        self.sample = False
        self._sweep(HERS)                                       # and no later run lets it in
        self._still_asked(good, ask, busy)

    def test_never_opened_it_settles_and_her_next_file_closes_the_question(self):
        good, ask, busy = self._asked_and_busy()
        self._hours_pass(71)
        self._sweep(BUSY)
        self._still_asked(good, ask, busy)
        self.assertEqual(busy.vision_error, PDF_RENDER_BUSY)
        self._hours_pass(2)
        self._sweep(BUSY)
        self._still_asked(good, ask, busy)
        self.assertEqual(busy.vision_error, PDF_GATE_REFUSED)
        self._sweep(HERS)                                       # settled: it is not read again
        self._still_asked(good, ask, busy)
        self.assertEqual((busy.vision_error, busy.vision_name), (PDF_GATE_REFUSED, ''))
        another = self._send(HERS, request_code=ask.code)
        self.assertEqual(self._live(), [another.pk])
        self._closed_by(ask, another)

    def test_a_question_asked_after_the_busy_copy_stays_open(self):
        """The late read is good and takes the place, but the officer has asked for yet another file since."""
        good = self._send(HERS)
        busy = self._send(BUSY)
        self.assertEqual(self._live(), [good.pk])
        ask = self._asks()
        self._sweep(HERS)
        ask.refresh_from_db()
        self.assertEqual((self._live(), ask.status, ask.resolution_doc_id), ([busy.pk], 'open', None))
        another = self._send(HERS, request_code=ask.code)
        self._closed_by(ask, another)


class AFirstUploadBeforeSigning(_Walk):
    """Everything else is right, so the busy card is the one thing that holds the student."""
    stage = 'shortlisted'

    def setUp(self):
        super().setUp()
        student, app = self.student, self.app
        student.student_signals = {'aptitude': 'science'}
        student.address, student.postal_code, student.city = '1 Jalan Made Up', '50000', 'KL'
        student.save()
        app.aspirations, app.plans = 'Become an engineer.', 'Study hard and apply.'
        app.daily_life, app.fears = 'I help at home each evening.', 'I worry about textbook costs.'
        app.income_route, app.income_earner = 'str', 'father'
        app.father_occupation, app.mother_occupation = 'driver', 'homemaker'
        app.siblings_in_school, app.siblings_in_tertiary = 1, 0
        app.save()
        FundingNeed.objects.create(application=app, categories=['tuition'], programme_months=24)
        clean_card_documents(app, only=('results_slip', 'offer_letter'))
        ApplicantDocument.objects.create(
            application=app, doc_type='str', household_member='father', storage_path='x/str', vision_run_at=timezone.now(),
            vision_fields={'student_verdict': 'ok', 'error': '', 'fields': {
                'recipient_name': FATHER, 'recipient_nric': FATHER_NRIC, 'status': 'Lulus',
                'year': str(timezone.localdate().year)}})

    def _sign_step(self):
        answer = authed_client(self.student.supabase_user_id).get(CONSENT)
        self.assertEqual(answer.status_code, 200, answer.content)
        return answer.json()['blockers']

    def _sign(self):
        return authed_client(self.student.supabase_user_id).post(CONSENT, {'locale': 'en'}, format='json')

    def _submit_step(self):
        return application_completeness(type(self.app).objects.get(pk=self.app.pk))['documents_done']

    def test_both_steps_wait_and_open_after_a_good_late_read(self):
        cards = {'ic': ('', THE_STUDENTS), 'parent_ic': ('father', HIS)}
        for kind, (member, good) in cards.items():
            with self.subTest(kind):
                for other, (whose, read) in cards.items():
                    if other != kind:
                        self._send(read, other, whose)
                self.assertNotIn(NOT_YET, self._sign_step())    # nothing sent yet: missing, not "not yet read"
                busy = self._send(BUSY, kind, member)
                self.assertEqual((self._live(kind, member), busy.vision_error), ([busy.pk], PDF_RENDER_BUSY))
                self.assertEqual((self._sign_step(), self._submit_step()), ([NOT_YET], False))
                refused = self._sign()
                self.assertEqual((refused.status_code, refused.json()['blockers']), (400, [NOT_YET]))
                self._sweep(good)
                busy.refresh_from_db()
                self.assertEqual((self._live(kind, member), busy.vision_error), ([busy.pk], ''))
                self.assertEqual((self._sign_step(), self._submit_step()), ([], True))
                self.assertEqual(self._sign().status_code, 201)
                self.app.consents.all().delete()
                ApplicantDocument.objects.filter(application=self.app, doc_type__in=('ic', 'parent_ic')).delete()

    def test_settled_it_is_the_files_fault_and_another_file_opens_both(self):
        self._send(THE_STUDENTS, 'ic', '')
        self._send(BUSY, 'parent_ic', 'father')
        self._hours_pass(73)
        self._sweep(BUSY)
        self.assertNotIn(NOT_YET, self._sign_step())
        self.assertEqual((bool(self._sign_step()), self._submit_step()), (True, False))
        another = self._send(HIS, 'parent_ic', 'father')
        self.assertEqual((self._live('parent_ic', 'father'), self._sign_step(), self._submit_step()),
                         ([another.pk], [], True))
