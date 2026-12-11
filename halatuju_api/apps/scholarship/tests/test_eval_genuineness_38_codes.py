"""OCR-16 fix: `eval_genuineness_38 --codes`. Gemini and Storage are mocked (no network); synthetic rows only
(IC 000000-00-0000). Each disagreement line shows the id, the check, stored -> new and the closed defect code;
never the free-text reason, doc_seen or any document text. The run still writes nothing."""
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from apps.scholarship.genuineness import ai_model, ic
from apps.scholarship.management.commands import eval_genuineness_38 as ev
from apps.scholarship.models import ApplicantDocument, ApplicantDocumentOcrText
from apps.scholarship.tests.factories import make_application, make_cohort, make_student

SEAM = 'apps.scholarship.vision._call_gemini_json'
IMG = 'apps.scholarship.vision._as_image_for_gemini'
FETCH = 'apps.scholarship.vision._fetch_image_bytes'
SECRET_REASON = 'MODEL-FREE-TEXT-NEVER-PRINTED'
SECRET_SEEN = 'DOC-SEEN-NEVER-PRINTED'
STORED_REASON = 'STORED-REASON-NEVER-PRINTED'
IC_NUMBER = '000000-00-0000'
RUN = ('--run', '--max-cost-usd', '1.00')


def _seam(ic_code='edited_values', str_code='not-a-listed-code'):
    def answer(prompt, schema, **k):
        if 'is_official' in schema['properties']:
            return {'is_official': False, 'is_expected_type': True, 'doc_seen': SECRET_SEEN, 'verdict': 'suspect',
                    'reason': SECRET_REASON, 'defect_code': str_code}
        return {**{m: True for m in ic._IC_GENUINENESS_MARKERS}, 'verdict': 'suspect', 'reason': SECRET_REASON,
                'defect_code': ic_code}
    return answer


class TestTheCodesOption(TestCase):
    def setUp(self):
        self.cohort = make_cohort()

    def doc(self, doc_type):
        app = make_application(cohort=self.cohort, student=make_student())
        vf = {'authenticity': {'status': 'genuine', 'reason': STORED_REASON, 'markers': {}},
              'fields': {'nric': IC_NUMBER}}
        return ApplicantDocument.objects.create(
            application=app, doc_type=doc_type, storage_path=f'test/{doc_type}', content_type='image/jpeg',
            verification_status='pending', vision_fields=vf)

    def run_cmd(self, *args, seam):
        out = StringIO()
        with patch(SEAM, side_effect=seam), patch(FETCH, return_value=b'img'), \
                patch(IMG, return_value=(b'i', 'image/jpeg')):
            call_command('eval_genuineness_38', *args, stdout=out)
        return out.getvalue()

    def test_one_line_per_disagreement_with_the_closed_code_only(self):
        a_ic, a_str = self.doc('ic'), self.doc('str')
        before = list(ApplicantDocument.objects.order_by('pk').values())
        text = self.run_cmd(*RUN, '--codes', '--ids', f'{a_ic.pk},{a_str.pk}', seam=_seam())
        self.assertIn(f'[ic] {a_ic.pk}: genuine -> suspect defect_code edited_values', text)
        # a code outside the closed list is never echoed: it reads 'unspecified'
        self.assertIn(f'[supporting] {a_str.pk}: genuine -> suspect defect_code unspecified', text)
        self.assertNotIn('not-a-listed-code', text)
        for secret in (SECRET_REASON, SECRET_SEEN, STORED_REASON, IC_NUMBER):
            self.assertNotIn(secret, text)
        # it still writes nothing
        self.assertEqual(list(ApplicantDocument.objects.order_by('pk').values()), before)
        self.assertFalse(ApplicantDocumentOcrText.objects.exists())

    def test_every_printed_code_is_from_the_closed_list(self):
        docs = [self.doc('ic') for _ in range(3)]
        text = self.run_cmd(*RUN, '--codes', '--ids', ','.join(str(d.pk) for d in docs),
                            seam=_seam(ic_code=SECRET_REASON))
        allowed = set(ai_model.DEFECT_CODES) | {ai_model.DEFECT_UNSPECIFIED, ev.NO_CODE}
        codes = [line.rsplit(' defect_code ', 1)[1].strip() for line in text.splitlines() if ' defect_code ' in line]
        self.assertEqual(len(codes), 3)
        self.assertTrue(set(codes) <= allowed, codes)

    def test_not_official_copy_is_shown_round_3(self):
        a_str = self.doc('str')
        text = self.run_cmd(*RUN, '--codes', '--ids', str(a_str.pk), seam=_seam(str_code='not_official_copy'))
        self.assertIn(f'[supporting] {a_str.pk}: genuine -> suspect defect_code not_official_copy', text)
        self.assertEqual(ev.code_of({'defect_code': 'not_official_copy'}), 'not_official_copy')

    def test_without_the_option_the_lines_are_as_before(self):
        d = self.doc('ic')
        text = self.run_cmd(*RUN, '--ids', str(d.pk), seam=_seam())
        self.assertIn(f'[ic] {d.pk}: genuine -> suspect\n', text)
        self.assertNotIn('defect_code', text)

    def test_code_of_never_passes_free_text(self):
        self.assertEqual(ev.code_of({'defect_code': 'pasted_or_overlaid'}), 'pasted_or_overlaid')
        for bad in ({'defect_code': SECRET_REASON}, {}, {'defect_code': None}, None, 'x'):
            self.assertEqual(ev.code_of(bad), ai_model.DEFECT_UNSPECIFIED)

    def test_the_private_promise_names_the_codes(self):
        self.assertIn('closed-list codes only', ev.__doc__)
        self.assertIn('never a name, an IC number', ev.__doc__)
