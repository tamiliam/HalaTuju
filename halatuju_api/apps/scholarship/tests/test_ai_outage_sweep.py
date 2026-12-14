"""The 2026-10-24 incident, part 2 (split from ``test_ai_outage.py``, TD-1071): the hourly sweep that heals
the reads the outage left behind, the outage alert, and the cascade error. Part 1 and the story: ``test_ai_outage.py``."""
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import gemini, read_errors, vision
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.ai_outage_support import _402, _404, _IMAGE, _SERVICE_READ, _doc, _gemini_client
from apps.scholarship.tests.factories import make_application


# ── 2. The hourly sweep heals what the outage left behind ──────────────────────────────────────

@override_settings(GEMINI_API_KEY='test-key', DOC_GENUINENESS_CHECK_ENABLED=False)
class TheSweepReReadsServiceErrorReads(TestCase):
    def setUp(self):
        self.app = make_application('shortlisted')
        self.name = self.app.profile.name
        self.full = {'text': 'penyata gaji', 'words': None, 'image': _IMAGE, 'error': None}
        self.good = {'name': self.name, 'employer': 'ACME', 'gross_income': '3000',
                     'net_income': '2700', 'period': 'Jan 2026', 'warnings': []}

    def _sweep(self, gemini_answer):
        from apps.scholarship.services import reprocess_unread_ic_documents
        with patch('apps.scholarship.vision.ocr_document_full', return_value=self.full), \
                patch('apps.scholarship.vision._call_gemini_json', return_value=gemini_answer) as gem:
            return reprocess_unread_ic_documents(), gem

    def _service_doc(self, **vf):
        return _doc(self.app, 'salary_slip', vision_run_at=timezone.now(),
                    vision_fields_run_at=timezone.now() - timedelta(hours=3),
                    vision_fields={**_SERVICE_READ, **vf})

    def test_a_service_error_read_is_re_read_and_recovers(self):
        doc = self._service_doc()
        r, gem = self._sweep(dict(self.good))
        doc.refresh_from_db()
        self.assertEqual(gem.call_count, 1)
        self.assertEqual(doc.vision_fields['student_verdict'], 'ok')
        self.assertEqual(doc.vision_fields['fields']['gross_income'], '3000')
        self.assertNotIn('service_retry_until', doc.vision_fields)
        self.assertEqual(r, {'scanned': 1, 'processed': 1, 'errored': 0})

    def test_a_row_stored_before_the_marker_is_healed_too(self):
        """The incident's own rows say 'unreadable' with the cascade error and carry no marker."""
        doc = self._service_doc(student_verdict='unreadable', service_error=None)
        self._sweep(dict(self.good))
        doc.refresh_from_db()
        self.assertEqual(doc.vision_fields['student_verdict'], 'ok')

    def test_a_good_read_is_never_touched(self):
        good = _doc(self.app, 'salary_slip', vision_run_at=timezone.now(),
                    vision_fields_run_at=timezone.now(),
                    vision_fields={'fields': {'gross_income': '2500'}, 'warnings': [],
                                   'student_verdict': 'ok', 'capture': 'ai', 'error': ''})
        # Defensive: even a row whose error looks like ours is left alone while it holds fields.
        odd = self._service_doc(fields={'gross_income': '1800'})
        r, gem = self._sweep({'_error': 'All AI models failed: still down'})
        gem.assert_not_called()
        self.assertEqual(r['scanned'], 0)
        for doc, figure in ((good, '2500'), (odd, '1800')):
            doc.refresh_from_db()
            self.assertEqual(doc.vision_fields['fields']['gross_income'], figure)

    def test_still_down_probes_once_then_waits_and_the_window_runs_out(self):
        """Findings 5 and 8: one paid probe, the rest of the batch waits; while the recent reads
        say Gemini is down nothing is re-read at all; and each document has 72 hours."""
        first, second = self._service_doc(), self._service_doc()
        down = {'_error': f'All AI models failed: gemini-2.5-flash: {_402}'}
        with patch('apps.scholarship.vision.ocr_document_full', return_value=self.full) as ocr, \
                patch('apps.scholarship.vision._call_gemini_json', return_value=down) as gem:
            from apps.scholarship.services import reprocess_unread_ic_documents
            r = reprocess_unread_ic_documents()
            self.assertEqual((gem.call_count, ocr.call_count), (1, 1))     # one probe, then stop
            self.assertEqual(r, {'scanned': 1, 'processed': 0, 'errored': 1})
            r = reprocess_unread_ic_documents()                 # its failure is now the recent window
            self.assertEqual((gem.call_count, ocr.call_count), (1, 1))     # nothing billed
            self.assertEqual(r['scanned'], 0)
        first.refresh_from_db()
        second.refresh_from_db()
        tried = [d for d in (first, second) if 'service_retry_until' in d.vision_fields]
        self.assertEqual(len(tried), 1)                         # the other was never touched
        probed = tried[0]
        vf = probed.vision_fields
        self.assertEqual(vf['student_verdict'], 'review_manually')
        until = vf['service_retry_until']
        self.assertAlmostEqual(until, (timezone.now() + timedelta(hours=72)).timestamp(), delta=120)
        from apps.scholarship.services.read_retry import service_error_documents
        probed.vision_fields = {**vf, 'service_retry_until': int(timezone.now().timestamp()) - 1}
        probed.save(update_fields=['vision_fields'])
        self.assertNotIn(probed.id, [d.id for d in service_error_documents(200)])

    def test_a_process_killed_mid_read_has_already_started_its_window(self):
        class Killed(BaseException):
            pass
        from apps.scholarship.services import reprocess_unread_ic_documents
        doc = self._service_doc()
        before = doc.vision_fields_run_at
        with patch('apps.scholarship.reextract.reextract_document', side_effect=Killed), \
                self.assertRaises(Killed):
            reprocess_unread_ic_documents()
        doc.refresh_from_db()
        self.assertIn('service_retry_until', doc.vision_fields)
        self.assertGreater(doc.vision_fields_run_at, before)    # moved to the back of the queue

    def test_a_closed_case_is_left_alone(self):
        from apps.scholarship.services.read_retry import service_error_documents
        closed = make_application('rejected')
        _doc(closed, 'salary_slip', vision_fields=dict(_SERVICE_READ),
             vision_fields_run_at=timezone.now() - timedelta(hours=3))
        live = self._service_doc()
        self.assertEqual([d.id for d in service_error_documents(200)], [live.id])

    def test_the_soft_and_post_award_reads_are_retried_too(self):
        from apps.scholarship.services.read_retry import service_error_documents
        kinds = ('water_bill', 'electricity_bill', 'bank_statement', 'school_leaving_cert',
                 'semester_result')
        made = {_doc(self.app, k, vision_fields=dict(_SERVICE_READ),
                     vision_fields_run_at=timezone.now() - timedelta(hours=3)).id for k in kinds}
        self.assertEqual({d.id for d in service_error_documents(200)}, made)

    def test_a_broken_retry_query_does_not_stop_the_never_read_sweep(self):
        from apps.scholarship.services import reprocess_unread_ic_documents
        stuck = _doc(self.app, 'offer_letter')                  # never read at all
        with patch('apps.scholarship.services.read_retry.reduce', side_effect=RuntimeError('db')), \
                patch('apps.scholarship.reextract.reextract_document') as rx:
            r = reprocess_unread_ic_documents()
        self.assertEqual([c.args[0].id for c in rx.call_args_list], [stuck.id])
        self.assertEqual(r['scanned'], 1)

    def test_a_document_level_failure_and_a_replaced_copy_are_not_re_read(self):
        _doc(self.app, 'salary_slip', vision_fields_run_at=timezone.now(),
             vision_fields={'fields': {}, 'student_verdict': 'unreadable', 'error': 'no text read'})
        replaced = self._service_doc()
        replaced.superseded_at = timezone.now()
        replaced.save(update_fields=['superseded_at'])
        r, gem = self._sweep(dict(self.good))
        gem.assert_not_called()
        self.assertEqual(r['scanned'], 0)

    @override_settings(DOC_ASSIST_RATE_LIMIT_PER_HOUR=2)
    def test_a_rate_limited_read_waits_for_the_same_hourly_cap_the_upload_path_uses(self):
        throttled = _doc(self.app, 'epf', vision_fields_run_at=timezone.now() - timedelta(hours=2),
                         vision_fields={'fields': {}, 'warnings': [],
                                        'student_verdict': 'review_manually', 'error': 'rate_limited'})
        busy = [_doc(self.app, 'water_bill', vision_fields_run_at=timezone.now(),
                     vision_fields={'student_verdict': 'ok', 'error': ''}) for _ in range(2)]
        from apps.scholarship.services.read_retry import service_error_documents
        self.assertEqual(service_error_documents(200), [])      # two reads this hour = the cap
        busy[0].vision_fields_run_at = timezone.now() - timedelta(hours=2)
        busy[0].save(update_fields=['vision_fields_run_at'])
        self.assertEqual([d.id for d in service_error_documents(200)], [throttled.id])

    def test_dry_run_counts_them_and_reads_nothing(self):
        from apps.scholarship.services import reprocess_unread_ic_documents
        self._service_doc()
        with patch('apps.scholarship.reextract.reextract_document') as rx:
            r = reprocess_unread_ic_documents(dry_run=True)
        rx.assert_not_called()
        self.assertEqual(r, {'scanned': 1, 'by_type': {'salary_slip': 1}})


# ── 3. The alert covers Gemini, and the hourly mode mails the start only ───────────────────────

@override_settings(ADMIN_NOTIFY_EMAIL='ops@example.test')
class TheOutageAlertCoversGeminiReads(TestCase):
    def setUp(self):
        self.app = make_application('shortlisted')
        self.other = make_application('shortlisted')
        self.now = timezone.now()

    def _read(self, hours_ago, *, error='', capture='ai', app=None):
        return _doc(app or self.app, 'offer_letter',
                    vision_fields_run_at=self.now - timedelta(hours=hours_ago),
                    vision_fields={'fields': {}, 'student_verdict': 'review_manually' if error else 'ok',
                                   'capture': capture, 'error': error})

    def _fail(self, hours_ago, app=None):
        return self._read(hours_ago, error=f'All AI models failed: gemini-2.5-flash: {_402}', app=app)

    def _fail_twice(self, hours_ago):
        """The hourly mode's floor: two failures, two families."""
        self._fail(hours_ago)
        self._fail(hours_ago, app=self.other)

    def _down(self, **kw):
        from apps.scholarship.services import detect_service_outages
        return [s['service'] for s in detect_service_outages(now=self.now, **kw)]

    def test_a_gemini_only_outage_is_detected_and_mailed_with_its_cause(self):
        self._fail(1)
        self._fail(3)
        self.assertEqual(self._down(), ['gemini'])
        call_command('alert_vision_outage')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Gemini', mail.outbox[0].subject)
        self.assertIn('prepayment credits are depleted', mail.outbox[0].body)
        self.assertIn('repeat daily', mail.outbox[0].body)

    def test_one_success_means_not_down(self):
        self._fail(1)
        self._read(5)
        self.assertEqual(self._down(), [])

    def test_an_exact_read_or_our_own_throttle_proves_nothing_either_way(self):
        self._fail(1)
        self._read(2, capture='deterministic')                  # never asked Gemini
        self.assertEqual(self._down(), ['gemini'])
        ApplicantDocument.objects.all().delete()
        self._read(1, error='rate_limited', capture='')
        self.assertEqual(self._down(), [])

    def test_the_hourly_mode_mails_the_hour_an_outage_starts_and_not_the_next(self):
        self._read(2.5)                                         # the last success
        self._fail_twice(0.5)
        self.assertEqual(self._down(window_hours=2, start_edge=True), ['gemini'])
        # One hour later — give or take Cloud Scheduler's jitter — the outage is still on, and the
        # previous run already reported it.
        for minutes in (55, 60, 65):
            with self.subTest(minutes=minutes):
                self.now = timezone.now() + timedelta(minutes=minutes)
                self.assertEqual(self._down(window_hours=2), ['gemini'])
                self.assertEqual(self._down(window_hours=2, start_edge=True), [])
            self.now = timezone.now()

    def test_a_late_scheduler_tick_does_not_swallow_the_first_alert(self):
        """The previous run fired five minutes late (65 minutes ago) and saw nothing: failures that
        began 62 minutes ago are news to it, so this run must still mail."""
        self._fail_twice(62 / 60)
        self.assertEqual(self._down(window_hours=2, start_edge=True), ['gemini'])

    def test_the_hourly_mode_needs_two_failures_from_two_families(self):
        self._fail(0.5)
        self._fail(0.4)                                         # two failures, ONE application
        self.assertEqual(self._down(window_hours=2), ['gemini'])          # the daily rule: down
        self.assertEqual(self._down(window_hours=2, start_edge=True), [])  # hourly: not yet
        self._fail(0.3, app=self.other)
        self.assertEqual(self._down(window_hours=2, start_edge=True), ['gemini'])

    def test_the_hourly_command_mails_once_with_the_start_wording(self):
        last_success = self._read(2.5)
        self._fail_twice(0.5)
        call_command('alert_vision_outage', '--hourly')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('STARTS', mail.outbox[0].body)
        # An outage the run an hour ago could already see (no success in ITS window) is not news.
        last_success.delete()
        self._fail_twice(1.5)
        mail.outbox.clear()
        call_command('alert_vision_outage', '--hourly')
        self.assertEqual(len(mail.outbox), 0)

    def test_a_supporting_documents_vision_failure_counts_for_vision_not_gemini(self):
        """Round 2, finding 6: a Vision outage on supporting documents raised no alert at all."""
        self._read(1, error='OCR service failed: 403 billing disabled')
        for app in (self.app, self.other):                      # OCR ran and found no text: the files'
            _doc(app, 'water_bill', vision_run_at=self.now - timedelta(hours=1),
                 vision_error='no text read')                   # problem, never an outage on its own
        self.assertEqual(self._down(), [])
        for app in (self.app, self.other):
            _doc(app, 'salary_slip', vision_run_at=self.now - timedelta(hours=1),
                 vision_error='403 Cloud Vision API billing disabled')
        self.assertEqual(self._down(), ['vision'])
        _doc(self.app, 'water_bill', vision_run_at=self.now - timedelta(hours=1),
             vision_error='no text read')                       # the file's problem, not Vision's
        self.assertEqual(self._down(), ['vision'])
        _doc(self.app, 'water_bill', vision_run_at=self.now - timedelta(hours=1), vision_error='')
        self.assertEqual(self._down(), [])                      # one OCR success: Vision is up

    def test_a_clean_pdf_payslip_does_not_mask_an_ic_vision_outage(self):
        """Round 3, finding 2: a digital PDF is read from its text layer and never reaches Vision,
        but the name check still stamps `vision_run_at` — it is no proof Vision is up."""
        for app in (self.app, self.other):
            _doc(app, 'ic', vision_run_at=self.now - timedelta(hours=1),
                 vision_error='403 Cloud Vision API has not been used in project')
        _doc(self.app, 'salary_slip', content_type='application/pdf',
             vision_run_at=self.now - timedelta(hours=1), vision_error='')
        self.assertEqual(self._down(), ['vision'])
        _doc(self.app, 'salary_slip', vision_run_at=self.now - timedelta(hours=1), vision_error='')
        self.assertEqual(self._down(), [])                      # an IMAGE that read: Vision is up

    def test_the_hourly_job_has_a_cron_door_and_carries_its_flag(self):
        from apps.scholarship.views import CronRunView
        self.assertEqual(CronRunView.JOBS['read-outage-start'], ('alert_vision_outage', ('--hourly',)))
        self.assertEqual(CronRunView.JOBS['vision-outage'], 'alert_vision_outage')   # daily: unchanged


# ── 4. The cascade error names every model ─────────────────────────────────────────────────────

@override_settings(GEMINI_API_KEY='test-key')
class TheCascadeErrorCarriesEveryModel(TestCase):
    def test_the_json_seam_reports_each_models_own_error(self):
        client = _gemini_client({'gemini-3.8-flash': '3.8: 429 RESOURCE_EXHAUSTED', 'gemini-3.6-flash': _402,
                                 'gemini-3.5-flash-lite': 'lite: 503 UNAVAILABLE'})
        with patch('google.genai.Client', return_value=client):
            err = vision._call_gemini_json('prompt', {'type': 'object'})['_error']
        self.assertEqual(client.asked, ['gemini-3.8-flash', 'gemini-3.6-flash', 'gemini-3.5-flash-lite'])
        self.assertTrue(err.startswith('All AI models failed: gemini-3.8-flash: 3.8: 429'))
        self.assertIn('gemini-3.6-flash: 402', err)
        self.assertIn('gemini-3.5-flash-lite: lite: 503 UNAVAILABLE', err)
        self.assertLessEqual(len(err), 600)

    def test_the_prose_seam_reports_each_models_own_error(self):
        from apps.scholarship.profile_engine import _call_gemini_text
        client = _gemini_client({'gemini-3.8-flash': '3.8 down', 'gemini-3.6-flash': _402,
                                 'gemini-3.5-flash-lite': 'lite down'})
        with patch('google.genai.Client', return_value=client):
            err = _call_gemini_text('prompt', 'English')['error']
        self.assertIn('gemini-3.8-flash: 3.8 down', err)
        self.assertIn('gemini-3.6-flash: 402', err)
        self.assertIn('gemini-3.5-flash-lite: lite down', err)

    def test_long_errors_are_cut_so_every_model_still_shows(self):
        err = gemini.cascade_failure([('gemini-2.5-pro', 'x' * 5000), ('gemini-2.5-flash', _402 * 5),
                                      ('gemini-2.5-flash-lite', _404)])
        self.assertLessEqual(len(err), 600)
        for model in ('gemini-2.5-pro: ', 'gemini-2.5-flash: 402', 'gemini-2.5-flash-lite: 404'):
            self.assertIn(model, err)
        self.assertTrue(read_errors.is_ai_service_error(err))

    def test_the_retired_model_is_in_no_runtime_cascade(self):
        from apps.courses.management.commands import map_course_careers
        from apps.reports import report_engine
        from apps.scholarship import profile_engine
        for cascade in (profile_engine.MODEL_CASCADE, profile_engine.PRO_CASCADE,
                        report_engine.MODEL_CASCADE, map_course_careers.MODEL_CASCADE):
            with self.subTest(cascade=cascade):
                self.assertTrue(cascade)
                self.assertNotIn('gemini-2.0-flash', cascade)
