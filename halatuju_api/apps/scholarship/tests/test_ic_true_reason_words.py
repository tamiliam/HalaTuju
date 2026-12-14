"""Audit fix sprint 1, part 1.1c: the server's own words for an IC PDF we could not draw give the true reason.

Locked file, a file our system could not open, our system busy: never "blurry" or "a clearer IC". Every other case keeps
today's words. Made-up documents only; no rule moves.
"""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import help_engine
from apps.scholarship.help_verdict import IC_PDF_VERDICTS, ic_pdf_verdict, verdict_for_document
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY
from apps.scholarship.services import query_items
from apps.scholarship.services.query_item_titles import TITLES

CODES = (PDF_PASSWORD, PDF_GATE_REFUSED, PDF_RENDER_BUSY)
BLAME = ('blurry', 'unclear', 'clearer', 'dark', 'jelas yang lebih', 'kabur')


def _ic(error, doc_type='ic'):
    return SimpleNamespace(doc_type=doc_type, vision_run_at=1, vision_error=error, vision_nric='', vision_name='',
                           vision_fields={}, household_member='', application=SimpleNamespace(income_earner='',
                                                                                            profile=None))


class TheCoachVerdict(SimpleTestCase):
    def test_each_code_has_its_own_verdict_for_the_students_ic_and_a_plain_parent_ic(self):
        for code, verdict in zip(CODES, ('ic_pdf_locked', 'ic_pdf_refused', 'ic_pdf_busy')):
            for doc_type in ('ic', 'parent_ic'):
                with self.subTest(code=code, doc_type=doc_type):
                    self.assertEqual(verdict_for_document(_ic(code, doc_type)), verdict)
        self.assertEqual(set(IC_PDF_VERDICTS.values()), {'ic_pdf_locked', 'ic_pdf_refused', 'ic_pdf_busy'})

    def test_every_other_error_keeps_the_old_verdict(self):
        for error in ('Bad image data.', 'empty image', '', 'quota'):
            with self.subTest(error=error):
                self.assertEqual(verdict_for_document(_ic(error)), 'unreadable')
                self.assertEqual(ic_pdf_verdict(_ic(error)), 'unreadable')

    def test_an_earners_cluster_advice_gives_the_true_reason(self):
        from apps.scholarship.income_engine import income_cluster_advice
        for code, verdict in (*zip(CODES, ('ic_pdf_locked', 'ic_pdf_refused', 'ic_pdf_busy')), ('Bad image data.', 'unreadable')):
            with self.subTest(code=code):
                ic = _ic(code, 'parent_ic')
                with mock.patch('apps.scholarship.income_engine.advice._member_ic_doc', return_value=ic), \
                        mock.patch('apps.scholarship.income_engine.advice.student_income_ic_check',
                                   return_value={'name_status': 'pending', 'readable': False}), \
                        mock.patch('apps.scholarship.income_engine.advice.latest_doc', return_value=None):
                    app = SimpleNamespace(income_route='salary')
                    self.assertEqual(income_cluster_advice(app, 'father'), verdict)

    def test_the_words_never_blame_the_photo_and_say_what_to_do(self):
        for verdict in IC_PDF_VERDICTS.values():
            said = (help_engine.VERDICT_GUIDANCE[verdict] + ' ' + help_engine.VERDICT_FIX_HINT[verdict]).lower()
            self.assertNotIn('may be blurry', said)
        self.assertIn('password', help_engine.VERDICT_FIX_HINT['ic_pdf_locked'])
        self.assertIn('our system could not open', help_engine.VERDICT_GUIDANCE['ic_pdf_refused'])
        self.assertIn('nothing', help_engine.VERDICT_GUIDANCE['ic_pdf_busy'])
        self.assertIn('blurry', help_engine.VERDICT_GUIDANCE['unreadable'])     # the old case, unchanged


class TheEmailTitle(SimpleTestCase):
    def _title(self, error, lang, code='ic_unreadable', source='check2'):
        item = SimpleNamespace(source=source, code=code, params={}, application=object())
        with mock.patch('apps.scholarship.document_snapshot.latest_doc',
                        return_value=SimpleNamespace(vision_error=error)):
            return query_items.item_title(item, lang)

    def test_each_code_in_each_language(self):
        for code in CODES:
            for idx, lang in enumerate(('en', 'ms', 'ta')):
                with self.subTest(code=code, lang=lang):
                    title = self._title(code, lang)
                    self.assertEqual(title, TITLES[IC_PDF_VERDICTS[code]][idx])
                    self.assertNotEqual(title, TITLES['ic_unreadable'][idx])
                    self.assertTrue(title.strip())
        for code in CODES[:2]:
            self.assertIn('photo of your IC', self._title(code, 'en'))
        self.assertIn('read it ourselves', self._title(PDF_RENDER_BUSY, 'en'))
        for code in CODES:
            self.assertFalse([w for w in BLAME if w in ' '.join(TITLES[IC_PDF_VERDICTS[code]]).lower()])

    def test_every_other_case_keeps_todays_title(self):
        for error in ('Bad image data.', '', 'quota'):
            for idx, lang in enumerate(('en', 'ms', 'ta')):
                self.assertEqual(self._title(error, lang), TITLES['ic_unreadable'][idx])
        self.assertEqual(self._title(PDF_PASSWORD, 'en', code='results_slip_unreadable'),
                         TITLES['results_slip_unreadable'][0])
        self.assertEqual(self._title(PDF_PASSWORD, 'en', code='earner_ic_unreadable'),
                         query_items.TEAM_QUESTION[0])     # an earner's IC stays private in an email
