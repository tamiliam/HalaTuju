"""UMS C2 (2026-11-30): the line under the name is the ADDRESS (a one-column name-like first address line no
longer blanks the name), and the 'partial' net — a UMS lock whose name only partly matches the profile name is
refused and the AI reads the letter (`offer_exact.name_cut_verdict`).

Synthetic twins only — invented names, ICs and places (`test_no_gitignored_corpus.py`)."""
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.scholarship import vision
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.offer_exact import NAME_PARTIAL_REFUSES, exact_read, name_cut_verdict
from apps.scholarship.offer_parse_university import LANE, _may_wrap, read_ums
from apps.scholarship.tests.factories import make_application
from apps.scholarship.tests.test_offer_parse_university import NAME, NRIC, ONE, PINNED, ums
from apps.scholarship.tests.test_offer_reader import png

#: The whole name a wrapped letter would print over two lines: the letter's line 1 is `NAME`.
WHOLE = f'{NAME} QUELLAN ZORB'


class TestTheAddressDefault(SimpleTestCase):
    """(C): a one-column, name-like line with no street word under the name is the first address line."""

    def test_a_one_word_first_address_line_keeps_the_name(self):
        """The regression (docs 9003 / 8907, corpus 3444 / 4264): a town or village alone on its line."""
        for nxt in ('ZANTHARION', 'KUDATOR', 'KOTA ZANTHARION', 'QUELLAN ZORB', 'BUKIT ZANTHARION BARU'):
            with self.subTest(nxt=nxt):
                self.assertFalse(_may_wrap(nxt))
                f, reason = read_ums(ums(name=f'{NAME}\n{nxt}'))
                self.assertEqual((reason, f['candidate_name']), ('', NAME))

    def test_what_may_still_be_a_tail_still_refuses(self):
        """Unchanged: a connector or '@', a name-like column beside another, name-like words before a street
        word or a postcode, a word then a colon."""
        for nxt in ('BIN ZORB', 'QUELLAN @ ZORB', 'QUELLAN ZORB        KOTA ZANTHARION',
                    'QUELLAN, JALAN ZANTHARION', 'QUELLAN 88000 KOTA ZANTHARION', 'QUELLAN No. Kad :'):
            with self.subTest(nxt=nxt):
                self.assertTrue(_may_wrap(nxt))
                self.assertEqual(read_ums(ums(name=f'{NAME}\n{nxt}'))[0]['candidate_name'], '')

    def test_the_ic_label_line_under_the_name_still_reads(self):
        self.assertEqual(read_ums(ums())[0]['candidate_name'], NAME)


class TestThePartialNet(SimpleTestCase):
    """(2): UMS only; a 'partial' name refuses the lock (either direction); match, pending and mismatch do not."""

    def test_a_wrapped_name_cut_short_never_locks(self):
        """Fail closed: the letter wraps the name (its tail reads as the address); the profile holds it whole."""
        why = {}
        self.assertIsNone(exact_read(ums(name=f'{NAME}\nQUELLAN ZORB'), profile_name=WHOLE, why=why))
        self.assertEqual(why, {'lane': LANE, 'reason': 'read_name_partial'})

    def test_a_letter_name_longer_than_the_profile_refuses_too(self):
        why = {}
        self.assertIsNone(exact_read(ums(name=WHOLE), profile_name=NAME, why=why))
        self.assertEqual(why['reason'], 'read_name_partial')

    def test_a_whole_name_a_missing_profile_name_or_a_mismatch_still_locks(self):
        for profile in (NAME, '', 'XYLO BIN WREN'):
            with self.subTest(profile=profile):
                ex = exact_read(ums(name=f'{NAME}\nQUELLAN ZORB'), profile_name=profile)
                self.assertEqual(ex['fields']['candidate_name'], NAME)

    def test_the_default_is_no_profile_name(self):
        self.assertEqual(exact_read(ums())['fields']['candidate_name'], NAME)

    def test_only_the_ums_lane_has_the_net(self):
        self.assertEqual(NAME_PARTIAL_REFUSES, frozenset({LANE}))
        self.assertTrue(name_cut_verdict(LANE, NAME, WHOLE))
        for lane in ('', 'ua:UUM', 'ua:UiTM', 'ua:UMK'):
            with self.subTest(lane=lane):
                self.assertFalse(name_cut_verdict(lane, NAME, WHOLE))


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, OCR_FIRST_LANES=(LANE,))
class TestTheVisionBranchSendsTheProfileName(TestCase):
    def _run(self, profile_name):
        app = make_application('submitted')
        app.profile.nric, app.profile.name = NRIC.replace('-', ''), profile_name
        app.profile.save(update_fields=['nric', 'name'])
        doc = ApplicantDocument.objects.create(
            application=app, doc_type='offer_letter', storage_path=f'{app.id}/offer/x', content_type='image/png',
            vision_fields={'fields': {}}, vision_run_at=timezone.now())
        vision._run_field_extraction_impl(doc, names=[profile_name],
                                          ocr={'text': ums(name=f'{NAME}\nQUELLAN ZORB'), 'error': '', 'image': png()})
        doc.refresh_from_db()
        return doc

    def test_a_partial_name_goes_to_the_ai_and_says_why(self):
        with mock.patch(PINNED, return_value=ONE), mock.patch(
                'apps.scholarship.vision.extract_document_fields',
                return_value={'fields': {}, 'warnings': [], 'error': ''}) as ai:
            doc = self._run(WHOLE)
        ai.assert_called_once()
        self.assertEqual(doc.vision_fields['capture'], 'ai')
        self.assertEqual(doc.vision_fields['offer_reader_inputs']['rules_fallback'],
                         {'lane': LANE, 'reason': 'read_name_partial'})

    def test_a_whole_name_is_the_rules_read(self):
        with mock.patch(PINNED, return_value=ONE), mock.patch.object(vision, '_call_gemini_json') as gemini:
            doc = self._run(NAME)
        gemini.assert_not_called()
        self.assertEqual(doc.vision_fields['capture'], 'deterministic')
        self.assertEqual(doc.vision_fields['fields']['candidate_name'], NAME)
