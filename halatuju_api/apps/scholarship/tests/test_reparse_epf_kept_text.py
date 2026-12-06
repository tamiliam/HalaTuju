"""TD-EPF-1 Path B: `reparse_epf_kept_text` re-parses EPF statements from their kept OCR text with the rules
reader (1.4.0). Synthetic texts only (`fixtures_epf`, fake ICs 030303-14-xxxx); every network and paid seam is
patched to raise, so a call would fail the test."""
import os
import re
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.doc_parse import parse_by_labels
from apps.scholarship.income_engine.occupation import epf_confirms_unemployment
from apps.scholarship.income_engine.salary_figures import _doc_fields, _epf_monthly_salary, epf_no_employer
from apps.scholarship.models import ApplicantDocument, ApplicantDocumentOcrText, ScholarshipApplication
from apps.scholarship.tests import fixtures_epf as fx
from apps.scholarship.tests.factories import create_document, make_application, make_cohort
from apps.scholarship.vision import field_extraction as fe

CMD = 'apps.scholarship.management.commands.reparse_epf_kept_text'
MARKER = 'reparse_epf_2026_12'
FAKE_IC = '030303140202'      # the fixture member's IC (fake), stored in the employer box by the old reader
ZERO_TEXT = fx.block_layout(fx.FLAT_FIVE_ROWS, **dict(fx._WHO_A, employer='000000000'))


class _Paid(AssertionError):
    pass


def _boom(*_a, **_k):
    raise _Paid('a network or paid seam was called')


#: Every seam a read could reach the network through: Gemini (text and image reads, the client), the
#: Storage fetch, Vision OCR. Each raises, and each is asserted never called.
SEAMS = (
    'apps.scholarship.vision.extract_document_fields',
    'apps.scholarship.vision._fetch_image_bytes',
    'apps.scholarship.vision.ocr_document',
    'apps.scholarship.vision.ocr_document_full',
    'google.genai.Client',                          # imported lazily by gemini.py / gemini_read.py
    'google.cloud.vision.ImageAnnotatorClient',
)


def _old_read(text, **override):
    """A stored read as the OLD reader left it: the parse of ``text`` with the employer box overridden."""
    fields = dict(parse_by_labels('epf', text), **override)
    return {'fields': fields, 'warnings': [], 'student_verdict': 'ok', 'capture': 'deterministic', 'error': '',
            'parser_version': 'epf_parse old 1.3.0', 'reextract_2026_06': True,
            'authenticity': {'status': 'genuine', 'model_version': 'kept'}}


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class ReparseEpfTests(TestCase):
    def setUp(self):
        self.cohort = make_cohort()
        self.app = make_application(cohort=self.cohort)
        self.seams = []
        for target in SEAMS:
            p = patch(target, side_effect=_boom, create=False)
            self.seams.append(p.start())
            self.addCleanup(p.stop)

    def tearDown(self):
        for m in self.seams:
            self.assertEqual(m.call_count, 0, 'a network or paid seam was called')

    def _doc(self, text, vf, app=None, member='father', keep=True):
        doc = create_document(application=app or self.app, doc_type='epf', storage_path='e',
                              household_member=member, vision_fields=vf)
        if keep:
            ApplicantDocumentOcrText.objects.create(document=doc, text=text, source='vision_ocr',
                                                    stored_at=timezone.now())
        return doc

    def _run(self, *args, job='release-decisions'):
        out = StringIO()
        with patch.dict('os.environ', {'CLOUD_RUN_JOB': job or ''}):
            if job is None:                         # unset (job='' leaves it set but empty)
                os.environ.pop('CLOUD_RUN_JOB')
            call_command('reparse_epf_kept_text', *args, stdout=out)
        return out.getvalue()

    @staticmethod
    def _vf(doc):
        return ApplicantDocument.objects.get(pk=doc.pk).vision_fields

    def _three(self):
        ic_row = self._doc(fx.FLAT_FIVE, _old_read(fx.FLAT_FIVE, employer=FAKE_IC))
        zero_row = self._doc(ZERO_TEXT, _old_read(ZERO_TEXT, employer=FAKE_IC), member='mother')
        same = parse_by_labels('epf', fx.YEAR_TWELVE)
        same_row = self._doc(fx.YEAR_TWELVE, dict(_old_read(fx.YEAR_TWELVE), fields=same), member='guardian')
        return ic_row, zero_row, same_row

    # ── selection, the dry run and --apply ────────────────────────────────────────────────────────────────
    def test_refuses_without_cloud_run_job(self):
        doc = self._doc(fx.FLAT_FIVE, _old_read(fx.FLAT_FIVE, employer=FAKE_IC))
        before = self._vf(doc)
        for job in ('', None):
            with self.subTest(job=job), self.assertRaises(CommandError) as cm:
                self._run('--apply', job=job)
            self.assertIn('CLOUD_RUN_JOB', str(cm.exception))
        self.assertEqual(self._vf(doc), before)

    def test_dry_run_writes_nothing(self):
        rows = self._three()
        before = {d.pk: (self._vf(d), ApplicantDocument.objects.get(pk=d.pk).vision_fields_run_at) for d in rows}
        out = self._run()
        for d in rows:
            self.assertEqual((self._vf(d), ApplicantDocument.objects.get(pk=d.pk).vision_fields_run_at),
                             before[d.pk])
        self.assertIn('DRY RUN', out)
        self.assertIn('would_write=2', out)
        self.assertIn('unchanged=1', out)

    def test_apply_fixes_the_ic_row_and_the_zeros_row_and_leaves_the_unchanged_row(self):
        ic_row, zero_row, same_row = self._three()
        same_before = self._vf(same_row)
        out = self._run('--apply')
        ic_vf, zero_vf = self._vf(ic_row), self._vf(zero_row)
        self.assertEqual(ic_vf['fields']['employer'], '000123456')                 # nine_digit
        self.assertEqual(zero_vf['fields']['employer'], '000000000')
        self.assertTrue(epf_no_employer(zero_vf['fields']))
        for vf in (ic_vf, zero_vf):
            self.assertTrue(vf['parser_version'].startswith('epf_parse '))
            self.assertTrue(vf['parser_version'].endswith(' 1.4.0'))
            self.assertIs(vf[MARKER], True)
            self.assertIs(vf['reextract_2026_06'], True)                             # an unowned key is kept
            self.assertEqual(vf['capture'], 'deterministic')
            self.assertIn('authenticity', vf)
        self.assertEqual(self._vf(same_row), same_before)                             # not written
        self.assertNotIn(MARKER, self._vf(same_row))
        self.assertIn(f'doc{ic_row.pk} employer ic_like -> nine_digit | no_employer False -> False', out)
        self.assertIn(f'doc{zero_row.pk} employer ic_like -> zeros | no_employer False -> True '
                      '| salary_changed yes', out)
        self.assertIn('employer ic_like->nine_digit: 1', out)
        self.assertIn('employer ic_like->zeros: 1', out)
        self.assertIn('no_employer flips False->True: 1, True->False: 0', out)
        self.assertIn('written=2', out)
        self.assertIn('stored verdicts changed: 0 (decided cases skipped)', out)

    def test_a_second_apply_writes_nothing(self):
        self._three()
        self._run('--apply')
        out = self._run('--apply')
        self.assertIn('unchanged=3', out)
        self.assertNotIn('written=', out)

    def test_doc_without_kept_text_is_not_selected(self):
        doc = self._doc(fx.FLAT_FIVE, _old_read(fx.FLAT_FIVE, employer=FAKE_IC), keep=False)
        before = self._vf(doc)
        out = self._run('--apply')
        self.assertEqual(self._vf(doc), before)
        self.assertIn('no_kept_text=1', out)
        self.assertNotIn(f'doc{doc.pk} ', out)

    def test_ids_limit_the_run(self):
        ic_row, zero_row, _same = self._three()
        self._run('--apply', '--ids', str(ic_row.pk))
        self.assertIn(MARKER, self._vf(ic_row))
        self.assertNotIn(MARKER, self._vf(zero_row))

    # ── decided cases ─────────────────────────────────────────────────────────────────────────────────────
    def test_decided_case_is_skipped_at_select_time(self):
        decided = make_application(cohort=self.cohort, ai_verdict_context={'k': 'v'})
        doc = self._doc(fx.FLAT_FIVE, _old_read(fx.FLAT_FIVE, employer=FAKE_IC), app=decided)
        before = self._vf(doc)
        with patch(f'{CMD}.read_fields_offline') as read:
            out = self._run('--apply')
        read.assert_not_called()
        self.assertEqual(self._vf(doc), before)
        self.assertIn('skipped_decided=1', out)

    def test_decided_case_is_skipped_at_write_time(self):
        doc = self._doc(fx.FLAT_FIVE, _old_read(fx.FLAT_FIVE, employer=FAKE_IC))
        before = self._vf(doc)
        real = fe.read_fields_offline

        def decide_then_read(d, **kw):     # the case is decided while the job runs
            ScholarshipApplication.objects.filter(pk=d.application_id).update(ai_verdict_context={'k': 'v'})
            return real(d, **kw)

        with patch(f'{CMD}.read_fields_offline', side_effect=decide_then_read):
            out = self._run('--apply')
        self.assertEqual(self._vf(doc), before)
        self.assertIn(f'doc{doc.pk} ', out)
        self.assertIn('decided_at_write', out)
        self.assertIn('skipped_decided=1', out)
        self.assertNotIn('written=', out)

    def test_no_include_decided_flag(self):
        with self.assertRaises(CommandError):
            self._run('--include-decided')

    # ── no network, no paid call ──────────────────────────────────────────────────────────────────────────
    def test_contribution_unknown_needs_paid_and_no_gemini_call(self):
        self.assertEqual(parse_by_labels('epf', fx.TRUNCATED)['contribution_status'], 'unknown')
        doc = self._doc(fx.TRUNCATED, _old_read(fx.TRUNCATED, employer=FAKE_IC))
        before = self._vf(doc)
        out = self._run('--apply')
        self.assertEqual(self._vf(doc), before)
        self.assertIn(f'doc{doc.pk} needs_paid (gemini)', out)
        self.assertIn('needs_paid=1 gemini=1', out)
        # tearDown asserts every seam (Gemini, Storage, Vision, the clients) was never called

    def test_a_text_the_parser_does_not_recognise_needs_paid(self):
        doc = self._doc('BORANG EC\nSOMETHING ELSE\n', _old_read(fx.FLAT_FIVE, employer=FAKE_IC))
        out = self._run('--apply')
        self.assertIn(f'doc{doc.pk} needs_paid (gemini)', out)

    def test_offline_read_refuses_other_doc_types(self):
        slip = create_document(application=self.app, doc_type='salary_slip', storage_path='s')
        with self.assertRaises(ValueError):
            fe.read_fields_offline(slip, text='x', names=[])

    # ── personal-data-free output ─────────────────────────────────────────────────────────────────────────
    def test_output_has_no_six_digit_run(self):
        self._three()
        self._doc(fx.TRUNCATED, _old_read(fx.TRUNCATED, employer='030303-14-0202'), member='')
        for args in ((), ('--apply',)):
            out = self._run(*args)
            self.assertIsNone(re.search(r'\d{6,}', out), 'a 6+ digit run reached the output')
            for word in ('MEENA', 'TESTRAJ', 'KUMARAN', 'JALAN'):
                self.assertNotIn(word, out)

    # ── the engine reads the new values through the normal snapshot ───────────────────────────────────────
    def test_engine_reads_the_new_values(self):
        _ic, zero_row, _same = self._three()
        doc = ApplicantDocument.objects.get(pk=zero_row.pk)
        self.assertFalse(epf_confirms_unemployment(self.app, 'mother'))
        self.assertNotEqual(_epf_monthly_salary(_doc_fields(doc)), 0.0)
        self._run('--apply')
        doc.refresh_from_db()
        self.assertTrue(epf_confirms_unemployment(self.app, 'mother'))
        self.assertEqual(_epf_monthly_salary(_doc_fields(doc)), 0.0)
