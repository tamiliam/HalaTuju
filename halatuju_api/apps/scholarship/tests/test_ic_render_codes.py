"""Audit fix sprint 1, part 1.1b: an IC PDF that cannot be drawn stores why, and the three codes are sorted.

A locked PDF and one our safety gate refuses are the file's fault (a red card, send another); a busy renderer is ours
(not yet read). None of the three ever counts as a Google Vision failure. Made-up files and people only.
"""
from datetime import timedelta
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.scholarship import card_chips, read_errors, vision
from apps.scholarship.fact_bands import UNVERIFIABLE
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.pdf_render_reason import CODES, PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY
from apps.scholarship.services import detect_service_outages, ic_identity_blockers, system_health
from apps.scholarship.services.outage import vision_outcome
from apps.scholarship.tests.doc_keys import issued_key
from apps.scholarship.tests.doc_upload import post_doc
from apps.scholarship.tests.factories import (TEST_JWT_SECRET, auth_token, create_document, make_application,
                                              make_student)
from apps.scholarship.tests.test_ocr15_parent_ic_text import _Base
from apps.scholarship.tests.test_pdf_render_reason import _case_1225, _corrupt, _locked

V = 'apps.scholarship.vision.'
BAD = 'Bad image data.'
GOOGLE = '503 Service Unavailable'
FILE_CODES = (PDF_PASSWORD, PDF_GATE_REFUSED)


def _render(code):
    """The page seam: no picture, and ``code`` (if any) as the reason."""
    def png(data, reason_out=None):
        if code and reason_out is not None:
            reason_out.append(code)
        return None
    return mock.patch(V + '_pdf_first_page_png', side_effect=png)


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class TheCodeIsStored(_Base):
    def _read(self, doc, data=b'%PDF-1.7'):
        with mock.patch(V + '_fetch_image_bytes', return_value=data), \
                mock.patch(V + '_vision_document_text') as google:
            answer = vision.run_vision_for_document(doc)
        google.assert_not_called()
        doc.refresh_from_db()
        self.assertIsNotNone(doc.vision_run_at)
        self.assertEqual((doc.vision_nric, doc.vision_name), ('', ''))
        return answer['error'], doc.vision_error

    def test_each_code_on_both_kinds_of_ic_and_no_code_as_before(self):
        for doc_type in ('ic', 'parent_ic'):
            for code, stored in (*((c, c) for c in CODES), (None, BAD)):
                with self.subTest(doc_type=doc_type, code=code), _render(code):
                    self.assertEqual(self._read(self.doc(doc_type)), (stored, stored))

    def test_real_files(self):
        for name, data, stored in (('gate', _case_1225(), PDF_GATE_REFUSED), ('password', _locked(), PDF_PASSWORD),
                                   ('corrupt', _corrupt()['cut in half'], BAD)):
            with self.subTest(name):
                self.assertEqual(self._read(self.doc('ic'), data), (stored, stored))

    def test_a_supporting_paper_still_answers_bad_image_data(self):
        for code in CODES:
            with self.subTest(code), _render(code), mock.patch(V + '_pdf_text_layer', return_value=''):
                self.assertEqual(vision.extract_text(b'%PDF-1.7', 'application/pdf'), {'text': '', 'error': BAD})


class WhoseFault(SimpleTestCase):
    def test_the_three_codes_and_the_old_words(self):
        for err, file_fault in ((PDF_PASSWORD, True), (PDF_GATE_REFUSED, True), (PDF_RENDER_BUSY, False),
                                (BAD, True), ('empty image', True), (GOOGLE, False)):
            with self.subTest(err):
                self.assertIs(read_errors.is_ic_decode_error(err), file_fault)
                self.assertIs(read_errors.is_ic_service_error(err), not file_fault)
                self.assertIs(read_errors.is_ocr_service_error(err), not file_fault)

    def test_a_code_is_matched_whole(self):
        self.assertFalse(read_errors.is_ic_decode_error('503 while handling pdf_password'))


class TheStudentsCard(TestCase):
    def _app(self, err):
        app = make_application('shortlisted')
        create_document(application=app, doc_type='ic', vision_error=err, vision_run_at=timezone.now())
        return app

    def test_a_file_fault_is_red_and_a_busy_renderer_waits(self):
        for err in (*FILE_CODES, BAD):
            with self.subTest(err):
                app = self._app(err)
                card = card_chips.card_scores(app)['identity']
                self.assertEqual((card['band'], card['waiting']), (UNVERIFIABLE, False))
                self.assertEqual(ic_identity_blockers(app), ['ic_unreadable'])
        for err in (PDF_RENDER_BUSY, GOOGLE):
            with self.subTest(err):
                app = self._app(err)
                card = card_chips.card_scores(app)['identity']
                self.assertNotEqual(card['band'], UNVERIFIABLE)
                self.assertTrue(card['waiting'])
                self.assertEqual(ic_identity_blockers(app), ['ic_service_down'])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class Case1225FromUploadToCard(TestCase):
    def test_the_refused_ic_is_a_red_card_with_its_reason(self):
        app = make_application('shortlisted', student=make_student(supabase_user_id='render-code-student'))
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth_token('render-code-student')}")
        with mock.patch('apps.scholarship.storage.object_exists', return_value=True), \
                mock.patch(V + '_fetch_image_bytes', return_value=_case_1225()), \
                mock.patch(V + '_vision_document_text') as google, \
                self.assertLogs('apps.scholarship.pdf_pages', 'WARNING') as logs:
            r = post_doc(client, {'doc_type': 'ic', 'storage_path': issued_key(app, 'ic', 'a'),
                                  'original_filename': 'a.pdf', 'size': 1000})
        self.assertEqual(r.status_code, 201, r.content)
        google.assert_not_called()
        self.assertIn('was read from bytes that are not its header', '\n'.join(logs.output))
        doc = ApplicantDocument.objects.get(application=app, doc_type='ic')
        self.assertEqual(doc.vision_error, PDF_GATE_REFUSED)
        self.assertEqual(card_chips.card_scores(app)['identity']['band'], UNVERIFIABLE)
        self.assertEqual(ic_identity_blockers(app), ['ic_unreadable'])


class NoGoogleAlarm(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.apps = [make_application('shortlisted') for _ in range(2)]

    def _store(self, err, doc_type):
        for app in self.apps:
            create_document(application=app, doc_type=doc_type, content_type='application/pdf',
                            vision_run_at=self.now - timedelta(minutes=10), vision_error=err)

    def _alarms(self):
        return ([s['service'] for s in detect_service_outages(now=self.now)],
                system_health.read_service_row('vision', self.now, system_health._vision_events(self.now))['status'])

    def test_the_codes_never_alarm_and_a_real_failure_does(self):
        for doc_type in ('ic', 'parent_ic'):
            with self.subTest(doc_type):
                ApplicantDocument.objects.all().delete()
                for code in CODES:
                    self._store(code, doc_type)
                self.assertEqual({vision_outcome(d) for d in ApplicantDocument.objects.all()}, {None})
                self.assertEqual(self._alarms(), ([], 'green'))
                self._store(GOOGLE, doc_type)               # the codes do not hide it either
                self.assertEqual(self._alarms(), (['vision'], 'red'))
