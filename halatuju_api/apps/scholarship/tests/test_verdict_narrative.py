"""Check-2 case summary (verdict_narrative). The LLM seam is mocked — no billable call.
Covers: the band label mirrors officerCockpit.factTileTone; item gloss + interpolation;
the generator's flag gate, all-Certain short-circuit, caching, and error passthrough."""
from types import SimpleNamespace
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from apps.scholarship import verdict_narrative as vn


def _fact(fact, status, evidence=None, unresolved=None):
    return {'fact': fact, 'status': status,
            'evidence': evidence or [], 'unresolved': unresolved or []}


def _item(code, **params):
    return {'code': code, 'params': params}


class TestFactBand(SimpleTestCase):
    """Must mirror halatuju-web officerCockpit.factTileTone + TONE_BAND_KEY."""
    def test_verified_is_certain(self):
        self.assertEqual(vn._fact_band(_fact('income', 'verified')), 'Certain')

    def test_recommend_is_unsure(self):
        self.assertEqual(vn._fact_band(_fact('income', 'recommend')), 'Unsure')

    def test_gap_is_cant_verify(self):
        self.assertEqual(vn._fact_band(_fact('income', 'gap')), "Can't verify")

    def test_review_with_a_green_is_probable(self):
        f = _fact('income', 'review', evidence=[_item('relationship_confirmed')])
        self.assertEqual(vn._fact_band(f), 'Probable')

    def test_review_with_only_soft_evidence_is_unsure(self):
        # A review backed only by a soft signal (utility_hardship) is Unsure, not Probable.
        f = _fact('income', 'review', evidence=[_item('utility_hardship')])
        self.assertEqual(vn._fact_band(f), 'Unsure')

    def test_a_card_band_is_read_first(self):
        """#90 P2b2 review r1 finding 5: a fact carrying its card-points band reads THAT band, as
        ``fact_bands.fact_band`` does; the status rules are only the fallback for a fact with no band."""
        probable = dict(_fact('pathway', 'review', evidence=[_item('pathway_declared')]), band='probable')
        self.assertEqual(vn._fact_band(probable), 'Probable')            # soft evidence, still Probable
        rule = dict(_fact('pathway', 'gap'), band='ruleNotMet')
        self.assertEqual(vn._fact_band(rule), 'Rule not met')
        cant = dict(_fact('identity', 'gap'), band='unverifiable')
        self.assertEqual(vn._fact_band(cant), "Can't verify")


class TestRenderItem(SimpleTestCase):
    def test_interpolates_amount(self):
        self.assertIn('RM688', vn._render_item(_item('income_salary_probable', amount='688')))

    def test_str_not_current_is_status_specific(self):
        self.assertIn('NOT an STR', vn._render_item(_item('str_not_current', status='wrong_type')))
        # TD-403: 'stale' is any EARLIER year's page, no longer "approved, prior cycle".
        self.assertIn('EARLIER year', vn._render_item(_item('str_not_current', status='stale')))
        self.assertIn('LATER year', vn._render_item(_item('str_not_current', status='future')))

    def test_members_list_joins(self):
        self.assertIn('father', vn._render_item(_item('earner_ic_missing', members=['father'])))

    def test_unknown_code_falls_back_to_humanised(self):
        self.assertEqual(vn._render_item(_item('some_new_code')), 'some new code')

    def test_start_year_lines_are_glossed(self):
        # H3a: plain sentences with the years filled in, never the humanised code.
        self.assertEqual(
            vn._render_item(_item('pathway_start_year_outside', start_year='2024', years='2025, 2026')),
            'the course started in 2024, but this gift is for students who started in 2025, 2026 — '
            'recommend reject unless the interview shows a later start')
        self.assertEqual(
            vn._render_item(_item('pathway_start_year_unknown', years='2025, 2026')),
            'the start year could not be read from the offer letter; this gift is for students who '
            'started in 2025, 2026, so check the year on the letter')

    def test_ipts_offer_line_is_glossed(self):
        # IPTS offers (2026-11-18): a plain sentence naming the place; the extra `signal` param is ignored.
        self.assertEqual(
            vn._render_item(_item('pathway_offer_private', institution='UTM SPACE', signal='name')),
            'the offer letter is from a private college or university (IPTS): UTM SPACE; HalaTuju supports '
            'public courses only — recommend reject unless the letter is public')


@override_settings(VERDICT_CASE_SUMMARY_ENABLED=True)
class TestVerdictCaseSummary(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.app = SimpleNamespace(id=102)
        # An income fact that isn't Certain (wrong_type STR → salary probable).
        self.facts = [
            _fact('identity', 'verified'),
            _fact('income', 'review',
                  evidence=[_item('relationship_confirmed'),
                            _item('income_salary_probable', amount='688')],
                  unresolved=[_item('str_not_current', status='wrong_type')]),
        ]

    def test_flag_off_returns_disabled(self):
        with override_settings(VERDICT_CASE_SUMMARY_ENABLED=False):
            self.assertEqual(vn.verdict_case_summary(self.app), {'enabled': False})

    def test_generates_and_caches(self):
        with mock.patch.object(vn, 'build_verdict', return_value=self.facts), \
             mock.patch.object(vn, '_call_gemini_text',
                               return_value={'markdown': 'Probable B40, on the salary route.',
                                             'model_used': 'gemini-2.5-flash'}) as gem:
            first = vn.verdict_case_summary(self.app)
            self.assertEqual(first['summary'], 'Probable B40, on the salary route.')
            self.assertFalse(first['cached'])
            second = vn.verdict_case_summary(self.app)          # same verdict → cache hit
            self.assertTrue(second['cached'])
            self.assertEqual(gem.call_count, 1)                 # not re-called per open

    def test_all_certain_returns_empty(self):
        with mock.patch.object(vn, 'build_verdict', return_value=[_fact('income', 'verified')]), \
             mock.patch.object(vn, '_call_gemini_text') as gem:
            res = vn.verdict_case_summary(self.app)
            self.assertEqual(res['summary'], '')
            gem.assert_not_called()

    def test_gemini_error_is_passed_through(self):
        with mock.patch.object(vn, 'build_verdict', return_value=self.facts), \
             mock.patch.object(vn, '_call_gemini_text', return_value={'error': 'boom'}):
            self.assertEqual(vn.verdict_case_summary(self.app).get('error'), 'boom')

    def test_prompt_carries_grounding_and_rules(self):
        captured = {}
        def _fake(prompt, lang, models=None):
            captured['prompt'] = prompt
            return {'markdown': 'ok'}
        with mock.patch.object(vn, 'build_verdict', return_value=self.facts), \
             mock.patch.object(vn, '_call_gemini_text', side_effect=_fake):
            vn.verdict_case_summary(self.app)
        p = captured['prompt']
        self.assertIn('verdict band: Probable', p)         # the ported band
        self.assertIn('NOT an STR', p)                      # glossed open finding
        self.assertIn('GROSS', p)                           # the gross/per-capita rule
        self.assertIn('never', p.lower())                   # the "never invent / never take-home" rules


class TestNoIncomeBandVocabulary(SimpleTestCase):
    """⚠ THE PYTHON GLOSS IS THE TWIN OF THE MESSAGE FILES, AND TWINS GO STALE SEPARATELY.

    ``_CODE_GLOSS`` is a SECOND English copy of the same officer sentences — it grounds the
    Check-2 case summary. The web guard (`incomeVocabulary.test.ts`) cannot see it, so a fix
    applied only to `en.json` would leave the LLM still reasoning about "the B40 line" while
    the tile beside it said nothing of the kind.

    B40 / M40 / T20 are DOSM's national income bands. A gift may set no income ceiling at
    all, so none of them belongs in copy that describes a gift's own threshold.
    """
    BANDS = ('B40', 'M40', 'T20')

    def test_no_band_in_any_gloss(self):
        hits = []
        for code, gloss in vn._CODE_GLOSS.items():
            texts = gloss.values() if isinstance(gloss, dict) else [gloss]
            for t in texts:
                for band in self.BANDS:
                    if band in t:
                        hits.append(f'{code}: {band}')
        self.assertEqual(hits, [])

    def test_scanned_a_real_corpus(self):
        # A gloss map that failed to import reads empty, and an empty loop passes.
        self.assertGreater(len(vn._CODE_GLOSS), 15)

    def test_no_band_in_the_prompt_head(self):
        for band in self.BANDS:
            self.assertNotIn(band, vn._PROMPT_HEAD)

    def test_the_no_means_test_gloss_forbids_threshold_reasoning(self):
        # ⚠ The model is told the ABSENCE of a limit is not a pass. Without that sentence a
        # summariser reads "income: no limit" as "income cleared".
        g = vn._CODE_GLOSS['income_not_means_tested']
        self.assertIn('NO household income limit', g)
        self.assertIn('not treat the absence of one as a pass', g)
