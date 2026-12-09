"""DRAFT, not built: Sprint B (td-new-str-not-current-subcodes) hint tests for Gopal's STR advice.
Opus build plus an adversarial review, after the freeze. Owner "table yes", 00:01 on 10 Dec 2026.

The owner's table: one cause, one action, for each STR state.
  not_approved          ("under process" words)          -> not approved; take the salary route
  unconfirmed           (approved, no current date)      -> upload Semakan Status with Maklumat
                                                            Pembayaran open, like the sample (no
                                                            January wording)
  wrong_type + genuine  (a real STR page, no approval)   -> take the salary route
  wrong_type + not_str  (not an STR page at all)         -> upload the Semakan Status page, like the sample
  rejected                                               -> take the salary route
  stale                 (earlier year)                   -> this page is from <year>; upload this year's
                                                            page with Maklumat Pembayaran open
  future                (later year)                     -> upload this year's page
  unreadable                                             -> upload a clear screenshot of Semakan Status

Design these tests assume (proposed; the builder may rename):
  * The verdict code stays 'str_not_current'. It is read by verdict_engine, verdict_caps,
    verdict_income_str, verdict_narrative, resolution and income_route_guard, so it must not be
    split. Gopal picks a SUBCODE from facts passed in the context:
        help_engine.str_subcode(state, authenticity) -> one of STR_SUBCODES
        help_engine.STR_SUBCODE_ACTION[subcode]      -> ONE sentence
  * DocumentHelpView passes, for str_not_current only:
        context = {'str_state': sc['current_status'],                     # student_str_check
                   'str_authenticity': canonical_status(stored_status(vf), 'str'),
                   'str_read_year': <int from _STR_YEAR_RE on sc['year']> or None,
                   'str_this_year': str_this_year(application)}
    No recipient name, NRIC or amount goes in.
  * wrong_type comes from the CLASSIFIER (source_type 'unknown'). genuine/not_str comes from the
    separate GENUINENESS check (vision_fields['authenticity'].status). They are two signals, and
    the second can be missing ('' = unscored, flag off, or deferred) or 'suspect'. The owner's table
    does not cover those, so FALLBACK_PROPOSED below needs the owner's word before the build.

KNOWN LIMIT (lead, read off the running services about 00:15 on 10 Dec 2026): GENUINENESS_MODEL is
NOT SET on halatuju-api or the release-decisions job, and DOC_GENUINENESS_CHECK_ENABLED=1. So live STR
genuineness runs the 2.5 path (on_38 False) with the default 1.1.0 prompt, which still lists "the
wrong form" as not the expected type. A SALINAN can therefore score not_str and gets the not_an_str
action ("upload the Semakan Status page"), not the salary route. This is a two-step route, not harm:
the new page reads not_approved and the salary advice follows. These tests are written for that LIVE
path. If the service moves to 3.8, a SALINAN scores genuine and gets str_page_no_approval directly;
no test here changes, only which subcode a SALINAN lands in.
"""
import re

from django.test import TestCase

from apps.scholarship import help_engine

_UPLOAD = re.compile(r'\b(upload|screenshot|muat\s*naik)\b', re.I)
_SALARY = re.compile(r'\bsalary\b', re.I)
_SECOND_ACTION = re.compile(r'\b(or you can|alternatively|or simply|or leave|you could also)\b', re.I)

STR_SUBCODES = {'not_approved', 'unconfirmed', 'str_page_no_approval', 'not_an_str',
                'rejected', 'stale', 'future', 'unreadable'}
SALARY_ROUTE = ('not_approved', 'str_page_no_approval', 'rejected')
UPLOAD_ROUTE = ('unconfirmed', 'not_an_str', 'stale', 'future', 'unreadable')

#: NOT RULED: wrong_type with authenticity 'suspect' or '' (unscored). Proposed: the not_an_str
#: action (upload the Semakan Status page). Asking for the status page is harmless: if the family's
#: STR is not approved, the new page reads not_approved and the salary-route advice follows. The
#: other way round, telling a family with an approved STR to switch route, does harm.
FALLBACK_PROPOSED = 'not_an_str'


def _ctx(state, auth='genuine', read_year=None, this_year=2026):
    return {'str_state': state, 'str_authenticity': auth,
            'str_read_year': read_year, 'str_this_year': this_year}


def _prompt(ctx):
    return help_engine._build_help_prompt('str', 'str_not_current', 'Aina', 'English', ctx)


class TestSubcodeFromFacts(TestCase):
    """Gopal tells the two wrong_type kinds apart from facts he can see: the authenticity status."""

    def test_the_six_plain_states_map_to_themselves(self):
        for st in ('not_approved', 'unconfirmed', 'rejected', 'stale', 'future', 'unreadable'):
            with self.subTest(state=st):
                self.assertEqual(help_engine.str_subcode(st, 'genuine'), st)
                self.assertEqual(help_engine.str_subcode(st, ''), st)

    def test_wrong_type_genuine_is_a_real_str_page_without_approval(self):
        self.assertEqual(help_engine.str_subcode('wrong_type', 'genuine'), 'str_page_no_approval')

    def test_wrong_type_not_str_is_not_an_str_page(self):
        self.assertEqual(help_engine.str_subcode('wrong_type', 'not_str'), 'not_an_str')

    def test_live_path_salinan_scored_not_str_is_asked_for_the_status_page(self):
        # KNOWN LIMIT (module docstring): on the live 1.1.0 prompt a SALINAN may score not_str. The
        # subcode follows the stored fact; it never guesses "SALINAN" from anything else.
        self.assertEqual(help_engine.str_subcode('wrong_type', 'not_str'), 'not_an_str')
        self.assertIn('Semakan Status', help_engine.STR_SUBCODE_ACTION['not_an_str'])
        self.assertIsNone(_SALARY.search(help_engine.STR_SUBCODE_ACTION['not_an_str']))

    def test_wrong_type_with_no_clear_authenticity_uses_the_fallback(self):
        # FALLBACK_PROPOSED stays pinned until the owner rules (lead asking, 10 Dec).
        # NEEDS THE OWNER'S WORD (see FALLBACK_PROPOSED).
        for auth in ('suspect', ''):
            with self.subTest(auth=auth):
                self.assertEqual(help_engine.str_subcode('wrong_type', auth), FALLBACK_PROPOSED)


class TestOneActionPerSubcode(TestCase):

    def test_every_subcode_has_one_action_sentence(self):
        self.assertEqual(set(help_engine.STR_SUBCODE_ACTION), STR_SUBCODES)
        for code, action in help_engine.STR_SUBCODE_ACTION.items():
            with self.subTest(code=code):
                self.assertEqual(len(re.findall(r'[.!?](\s|$)', action.strip())), 1, action)
                self.assertNotIn(';', action)
                self.assertIsNone(_SECOND_ACTION.search(action), action)

    def test_salary_route_codes_say_salary_and_never_upload_an_str(self):
        for code in SALARY_ROUTE:
            with self.subTest(code=code):
                a = help_engine.STR_SUBCODE_ACTION[code]
                self.assertRegex(a, _SALARY)
                self.assertIsNone(re.search(r'upload .{0,30}STR', a, re.I), a)

    def test_upload_codes_ask_for_an_upload_and_never_the_salary_route(self):
        for code in UPLOAD_ROUTE:
            with self.subTest(code=code):
                a = help_engine.STR_SUBCODE_ACTION[code]
                self.assertRegex(a, _UPLOAD)
                self.assertIsNone(_SALARY.search(a), a)

    def test_not_approved_says_not_approved_not_rejected(self):
        a = help_engine.STR_SUBCODE_ACTION['not_approved'].lower()
        self.assertIn('not approved', a)
        self.assertNotIn('reject', a)

    def test_maklumat_pembayaran_for_unconfirmed_and_stale(self):
        for code in ('unconfirmed', 'stale'):
            with self.subTest(code=code):
                self.assertIn('Maklumat Pembayaran', help_engine.STR_SUBCODE_ACTION[code])

    def test_semakan_status_for_not_an_str_and_unreadable(self):
        for code in ('not_an_str', 'unreadable'):
            with self.subTest(code=code):
                self.assertIn('Semakan Status', help_engine.STR_SUBCODE_ACTION[code])

    def test_no_january_wording(self):
        # Owner ruling "STR 2": January gets no special wording; Maklumat Pembayaran is asked anyway.
        for a in help_engine.STR_SUBCODE_ACTION.values():
            self.assertIsNone(re.search(r'januar', a, re.I), a)


class TestPromptCarriesTheFacts(TestCase):

    def test_stale_names_the_page_year_and_this_year(self):
        p = _prompt(_ctx('stale', read_year=2025))
        self.assertIn('2025', p)
        self.assertIn('2026', p)

    def test_future_asks_for_this_year_and_does_not_blame(self):
        p = _prompt(_ctx('future', read_year=2027))
        self.assertIn('2026', p)
        self.assertIsNone(re.search(r'\b(mistake|wrong)\b', help_engine.STR_SUBCODE_ACTION['future'], re.I))

    def test_prompt_carries_only_its_own_action(self):
        # One cause, one action: the prompt for one subcode does not list the others' actions.
        for code, action in help_engine.STR_SUBCODE_ACTION.items():
            state = {'str_page_no_approval': 'wrong_type', 'not_an_str': 'wrong_type'}.get(code, code)
            auth = 'not_str' if code == 'not_an_str' else 'genuine'
            p = _prompt(_ctx(state, auth=auth, read_year=2025 if code == 'stale' else None))
            with self.subTest(code=code):
                self.assertIn(action.split('{')[0][:40], p)
                for other, other_action in help_engine.STR_SUBCODE_ACTION.items():
                    if other_action != action:
                        self.assertNotIn(other_action.split('{')[0][:40], p)

    def test_the_old_catch_all_list_is_gone(self):
        p = _prompt(_ctx('rejected'))
        self.assertNotIn('SALINAN', p)
        self.assertNotIn('SARA', p)

    def test_each_subcode_gives_a_different_prompt(self):
        # help_cache keys on the prompt hash: a family that moves from stale to unconfirmed must get
        # the new advice, not the cached stale one.
        prompts = {_prompt(_ctx('stale', read_year=2025)), _prompt(_ctx('unconfirmed')),
                   _prompt(_ctx('wrong_type', 'genuine')), _prompt(_ctx('wrong_type', 'not_str'))}
        self.assertEqual(len(prompts), 4)


# ── View-level (test_help_view.py) ─────────────────────────────────────────────────────────
#   test_str_view_passes_the_four_facts_and_nothing_else:
#       an STR doc reading stale 2025 -> patch help_cache.cached_help, GET the view, assert
#       kwargs['context'] == {'str_state': 'stale', 'str_authenticity': 'genuine',
#                             'str_read_year': 2025, 'str_this_year': 2026}
#       (exact equality: no recipient name, NRIC or amount leaks into the prompt)
#   test_str_view_wrong_type_carries_not_str:  vision_fields authenticity 'not_str' -> 'not_str'
#   test_str_view_shows_the_portal_sample_for_upload_codes:  unconfirmed / stale / not_an_str /
#       unreadable / future -> the response names samples/str_portal.svg; the salary-route codes
#       show no STR sample
#   test_str_this_year_follows_submission:  a submitted application uses the submission year
#       (str_this_year), not today
