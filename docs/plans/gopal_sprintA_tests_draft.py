"""DRAFT, not built: Sprint A hint tests for Gopal's (b) slip_subjects_extra and
(c) offer_pathway_mismatch (owner rulings, 9 Dec 23:57), plus the one-cause / one-action rule.

Destination: halatuju_api/apps/scholarship/tests/test_help_engine.py, plus the view tests in
test_help_view.py. Written against origin/main as of 9 Dec. These tests FAIL on main today by
design: they specify Sprint A.

Names Sprint A introduces (proposed; the builder may rename them):
  help_engine.VERDICT_ACTION : dict[code -> ONE imperative sentence]. The single source of each
      code's action; VERDICT_FIX_HINT keeps only tone or extra rules and has no second action.
  _specifics_block(context) renders:
      context['extra_subjects'] = [{'subject': 'Kimia', 'typed': 'A'}, ...]  (b)
      context['offer_course']   = {'programme': ..., 'institution': ...}     (c)
      context['profile_course'] = {'programme': ..., 'institution': ...}     (c)
  The documents in these tests are fake; no real names.
"""
import re
from unittest.mock import patch

from django.test import TestCase

from apps.scholarship import help_engine

SEAM = 'apps.scholarship.profile_engine._call_gemini_text'

# Words that mean "upload or re-take the document" (EN / MS). Per the owner, upload advice belongs
# only to the codes whose cause IS the image (slip_skewed_unclear, unreadable, wrong_doc, ...).
_UPLOAD_WORDS = re.compile(r'\b(upload|re-?upload|photo|screenshot|scan|muat\s*naik|gambar)\b', re.I)
# A second action hides behind "or you can", "alternatively", "or leave". ("Otherwise you are done"
# is allowed: the owner's slip_grade_uncertain ruling is one conditional action, not two.)
_SECOND_ACTION = re.compile(r'\b(or you can|alternatively|or simply|or leave|you could also)\b', re.I)

SLIP_AND_OFFER_NO_UPLOAD = ('slip_subjects_extra', 'slip_grade_mismatch', 'slip_grade_uncertain',
                            'offer_pathway_mismatch')


def _prompt(verdict, context=None, doc_type='results_slip'):
    return help_engine._build_help_prompt(doc_type, verdict, 'Aina', 'English', context)


class TestOneCauseOneAction(TestCase):
    """Owner, 9 Dec: one cause, one action, for every coach code."""

    def test_every_code_has_exactly_one_action(self):
        # str_not_current is excluded: its single action depends on the STR state, so Sprint B gives
        # it STR_SUBCODE_ACTION instead (gopal_sprintB_str_tests_draft.py).
        self.assertEqual(set(help_engine.VERDICT_ACTION),
                         set(help_engine.VERDICT_GUIDANCE) - {'str_not_current'})
        for code, action in help_engine.VERDICT_ACTION.items():
            with self.subTest(code=code):
                self.assertTrue(action.strip())
                # one sentence: a single terminal full stop, no semicolon-joined second step
                self.assertEqual(len(re.findall(r'[.!?](\s|$)', action.strip())), 1, action)
                self.assertNotIn(';', action)
                self.assertIsNone(_SECOND_ACTION.search(action), action)

    def test_fix_hints_carry_no_second_action(self):
        for code, hint in help_engine.VERDICT_FIX_HINT.items():
            if code == 'str_not_current':
                continue   # Sprint B
            with self.subTest(code=code):
                self.assertIsNone(_SECOND_ACTION.search(hint), hint)

    def test_slip_and_offer_codes_never_advise_an_upload(self):
        for code in SLIP_AND_OFFER_NO_UPLOAD:
            with self.subTest(code=code):
                text = help_engine.VERDICT_ACTION[code] + ' ' + help_engine.VERDICT_FIX_HINT.get(code, '')
                self.assertIsNone(_UPLOAD_WORDS.search(text), text)

    def test_skewed_slip_keeps_its_upload_action(self):
        self.assertIsNotNone(_UPLOAD_WORDS.search(help_engine.VERDICT_ACTION['slip_skewed_unclear']))


class TestExtraSubject(TestCase):
    """(b) Owner: name the subject AND the typed grade; one action, to make the Profile match the
    slip; no upload advice."""

    CTX = {'extra_subjects': [{'subject': 'Kimia', 'typed': 'A'}]}

    def test_prompt_names_the_subject_and_the_typed_grade(self):
        p = _prompt('slip_subjects_extra', self.CTX)
        self.assertIn('Kimia', p)
        self.assertRegex(p, r'Kimia\W+(grade\W+)?A\b')

    def test_prompt_says_the_slip_does_not_list_it(self):
        p = _prompt('slip_subjects_extra', self.CTX)
        self.assertRegex(p.lower(), r'(not (on|in)|does not (mention|list|show)).{0,40}slip')

    def test_action_is_make_profile_match_slip(self):
        a = help_engine.VERDICT_ACTION['slip_subjects_extra'].lower()
        self.assertIn('profile', a)
        self.assertIn('slip', a)
        self.assertIsNone(_UPLOAD_WORDS.search(a))

    def test_two_extra_subjects_both_named(self):
        ctx = {'extra_subjects': [{'subject': 'Kimia', 'typed': 'A'}, {'subject': 'Biologi', 'typed': 'B+'}]}
        p = _prompt('slip_subjects_extra', ctx)
        self.assertIn('Kimia', p)
        self.assertIn('Biologi', p)

    def test_no_specifics_still_builds_a_prompt(self):
        # The read can drop the typed grade (a subject typed with no grade): name the subject only.
        p = _prompt('slip_subjects_extra', {'extra_subjects': [{'subject': 'Kimia', 'typed': ''}]})
        self.assertIn('Kimia', p)

    def test_specifics_never_carry_identity_data(self):
        p = _prompt('slip_subjects_extra', self.CTX)
        self.assertNotRegex(p, r'\d{6}-\d{2}-\d{4}')   # no NRIC shape


class TestOfferPathwayMismatch(TestCase):
    """(c) Owner: usually after the fact; one action, to make sure the Profile course matches the
    offer letter. No "leave it", no upload."""

    CTX = {'offer_course': {'programme': 'Diploma Kejuruteraan Contoh', 'institution': 'Politeknik Contoh'},
           'profile_course': {'programme': 'Asasi Sains Contoh', 'institution': 'Universiti Contoh'}}

    def test_prompt_names_both_courses(self):
        p = _prompt('offer_pathway_mismatch', self.CTX, doc_type='offer_letter')
        for s in ('Diploma Kejuruteraan Contoh', 'Politeknik Contoh', 'Asasi Sains Contoh', 'Universiti Contoh'):
            self.assertIn(s, p)

    def test_action_is_make_profile_match_offer(self):
        a = help_engine.VERDICT_ACTION['offer_pathway_mismatch'].lower()
        self.assertIn('profile', a)
        self.assertIn('offer', a)
        self.assertNotIn('leave', a)
        self.assertIsNone(_UPLOAD_WORDS.search(a))

    def test_blank_profile_course_still_names_the_offer(self):
        ctx = {'offer_course': self.CTX['offer_course'], 'profile_course': {'programme': '', 'institution': ''}}
        p = _prompt('offer_pathway_mismatch', ctx, doc_type='offer_letter')
        self.assertIn('Diploma Kejuruteraan Contoh', p)


class TestSlipGradeUncertain(TestCase):
    """Owner ruling (td-new-gopal-slip-uncertain-msg, changed in place): name the subject, say what
    was typed and what we read, point to the Malay band word on the slip, change the Profile only
    if it differs (otherwise done). Never an upload."""

    CTX = {'uncertain_grades': [{'subject': 'Matematik', 'typed': 'A+', 'slip': 'A', 'band': 'Cemerlang Tinggi'}]}

    def test_prompt_names_subject_typed_read_and_band(self):
        p = _prompt('slip_grade_uncertain', self.CTX)
        for s in ('Matematik', 'A+', 'Cemerlang Tinggi'):
            self.assertIn(s, p)

    def test_prompt_gives_the_band_key(self):
        p = _prompt('slip_grade_uncertain', self.CTX)
        self.assertIn('Cemerlang Tertinggi', p)   # = A+
        self.assertRegex(p, r'Cemerlang Tinggi\W+(=|means|is)\W+A\b')

    def test_action_changes_profile_only_if_different_and_never_uploads(self):
        a = help_engine.VERDICT_ACTION['slip_grade_uncertain'].lower()
        self.assertIn('profile', a)
        self.assertRegex(a, r'only if|if it (is )?differ')
        self.assertIsNone(_UPLOAD_WORDS.search(a + ' ' + help_engine.VERDICT_FIX_HINT.get('slip_grade_uncertain', '')))


class TestCacheFollowsTheFacts(TestCase):
    """help_cache keys on the prompt hash, so new specifics must change the key: a student who fixes
    Kimia and is then flagged for Biologi must not be served the cached Kimia message."""

    def test_different_subject_gives_a_different_prompt(self):
        a = _prompt('slip_subjects_extra', {'extra_subjects': [{'subject': 'Kimia', 'typed': 'A'}]})
        b = _prompt('slip_subjects_extra', {'extra_subjects': [{'subject': 'Biologi', 'typed': 'A'}]})
        self.assertNotEqual(a, b)


# ── View-level (test_help_view.py) ─────────────────────────────────────────────────────────
# DocumentHelpView today calls help_cache.cached_help WITHOUT context for every document verdict
# (views/help.py ~line 62), so these are the tests that prove the facts reach Gopal:
#
#   test_extra_subject_view_passes_subject_and_typed_grade:
#       a results_slip doc whose slip check gives extra=['Kimia'] and the profile has Kimia=A
#       -> patch help_cache.cached_help, GET the view, assert
#          kwargs['context']['extra_subjects'] == [{'subject': 'Kimia', 'typed': 'A'}]
#   test_offer_mismatch_view_passes_both_courses:
#       an offer_letter doc with student_offer_check pathway='mismatch'
#       -> context['offer_course'] == {programme, institution} from the letter and
#          context['profile_course'] == _declared_pathway(application)
#   test_other_verdicts_pass_no_course_or_subject_context  (firewall: nothing extra leaks)
#   test_response_extra_subjects_shape_unchanged  (the FE list under the message still gets names)
