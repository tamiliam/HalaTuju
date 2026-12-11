"""Request #90 P2a: the band-shift report (key document v1.1, request #90). Synthetic data only.

Pure tests feed ``tally`` / ``render_report`` made-up rows; the command tests run it end to end on factory
applications (no stored reads beyond the factories', no AI, no storage) and check the output carries no
name, IC number or email.
"""
import io
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.scholarship import card_chips, verdict_ladder
from apps.scholarship.card_blocks import (ACADEMIC_RULE_NOT_MET, IDENTITY_UNVERIFIABLE,
                                          PATHWAY_OFFER_NOT_OFFICIAL_STPM)
from apps.scholarship import card_points
from apps.scholarship.doc_chips_academic import SLIP_IC_NOT_CAPTURED
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET, UNSURE, UNVERIFIABLE
from apps.scholarship.management.commands import band_shift_report as R
from apps.scholarship.tests import test_verdict_engine as VE
from apps.scholarship.tests.factories import create_document, make_application, make_cohort, make_student

CMD = 'apps.scholarship.management.commands.band_shift_report.compare_case'


def row(i, submitted=False, old=None, new=None, old_codes=(), new_codes=(), unguarded=None, shift=False,
        name_only=False):
    old = old or {}
    new = new or {}
    return {'id': i, 'submitted': submitted,
            'old_bands': {c: old.get(c, CERTAIN) for c in ('identity', 'academic', 'pathway')},
            'new_bands': {c: new.get(c, CERTAIN) for c in ('identity', 'academic', 'pathway')},
            'old_codes': list(old_codes), 'new_codes': list(new_codes),
            'unguarded_codes': list(new_codes if unguarded is None else unguarded), 'slip_ic_name_shift': shift,
            R.OFFER_NAME_ONLY_UNREADABLE_IC_GREEN: name_only}


NAME_ONLY = R.OFFER_NAME_ONLY_UNREADABLE_IC_GREEN
NAME_ONLY_LINE = (f'open expected_lose_block {NAME_ONLY}=1 ids=21 reason: v1.1: Name-only unreadable offer '
                  'letter, IC No green -> Probable, no block')


def name_only_row(i=21, new_band=PROBABLE, old_codes=('offer_letter_unreadable',), **kw):
    """An open case today's gate holds on ``offer_letter_unreadable`` whose shadow Pathway card is Probable."""
    return row(i, old={'pathway': UNVERIFIABLE}, new={'pathway': new_band}, old_codes=old_codes,
               new_codes=[], name_only=True, **kw)


class ExpectedLossTests(SimpleTestCase):
    """Lead ruling, 10 Dec: the Name-only unreadable offer letter (IC No green) losing its block is the
    intended v1.1 result. Counted and listed on its own line, never among the unexpected losses."""

    def test_counted_apart_with_its_reason(self):
        t = R.band_shift_tally([name_only_row()])
        self.assertEqual(t['expected_lose'][NAME_ONLY], [21])
        self.assertEqual((t['lose']['pathway'], t['lose_reason']['offer_letter_unreadable']), (0, 0))
        lines = R.render_report(t)
        self.assertIn(NAME_ONLY_LINE, lines)
        self.assertIn('open lose_block (unexpected) identity=0 academic=0 pathway=0', lines)

    def test_anything_else_stays_an_unexpected_loss(self):
        cases = {
            'flag not set': row(22, old={'pathway': UNVERIFIABLE}, new={'pathway': PROBABLE},
                                old_codes=['offer_letter_unreadable']),
            'new band not Probable': name_only_row(23, new_band=UNSURE),
            'another pathway code lost too': name_only_row(
                24, old_codes=('offer_letter_unreadable', 'offer_letter_mismatch')),
            'a different pathway code': name_only_row(25, old_codes=('offer_letter_mismatch',)),
        }
        for why, r in cases.items():
            with self.subTest(why=why):
                t = R.band_shift_tally([r])
                self.assertEqual(t['expected_lose'][NAME_ONLY], [])
                self.assertEqual(t['lose']['pathway'], 1)

    def test_only_the_pathway_card(self):
        r = row(26, old_codes=['ic_unreadable'], new_codes=[], name_only=True)
        self.assertIsNone(R.expected_loss(r, 'identity'))
        t = R.band_shift_tally([r])
        self.assertEqual((t['lose']['identity'], t['expected_lose'][NAME_ONLY]), (1, []))

    def test_a_submitted_case_is_never_an_expected_loss(self):
        """The submitted checks stay exactly as they are: a submitted case that lost a code is a lost block."""
        t = R.band_shift_tally([name_only_row(27, submitted=True)])
        self.assertEqual((t['expected_lose'][NAME_ONLY], t['lost_ids']), ([], [27]))


class TallyTests(SimpleTestCase):
    def test_the_matrix_splits_open_and_submitted(self):
        t = R.band_shift_tally([row(1, old={'identity': PROBABLE}, new={'identity': UNVERIFIABLE}),
                     row(2, old={'identity': PROBABLE}, new={'identity': UNVERIFIABLE}),
                     row(3, submitted=True, old={'identity': PROBABLE}, new={'identity': CERTAIN})])
        self.assertEqual(t['matrix'][('identity', 'open')][(PROBABLE, UNVERIFIABLE)], 2)
        self.assertEqual(t['matrix'][('identity', 'submitted')][(PROBABLE, CERTAIN)], 1)
        self.assertEqual(t['matrix'][('academic', 'open')][(CERTAIN, CERTAIN)], 2)
        self.assertEqual((t['open'], t['submitted'], t['changed']['identity']), (2, 1, 1))

    def test_gain_and_lose_blocks_by_reason(self):
        t = R.band_shift_tally([row(1, new_codes=[IDENTITY_UNVERIFIABLE]),
                     row(2, old_codes=['offer_letter_unreadable']),
                     row(3, new_codes=[PATHWAY_OFFER_NOT_OFFICIAL_STPM])])
        self.assertEqual((t['gain']['identity'], t['gain']['pathway'], t['lose']['pathway']), (1, 1, 1))
        self.assertEqual(t['gain_reason'][IDENTITY_UNVERIFIABLE], 1)
        self.assertEqual(t['lose_reason']['offer_letter_unreadable'], 1)
        self.assertEqual(t['new_block'][PATHWAY_OFFER_NOT_OFFICIAL_STPM], [3])
        lines = R.render_report(t)
        self.assertIn('open new block: STPM offer not official (pathway_offer_not_official_stpm)=1 ids=3', lines)
        self.assertIn('open new block: academic rule not met (academic_rule_not_met)=0 ids=', lines)
        self.assertFalse(any('contested' in line for line in lines))

    def test_open_academic_rule_not_met_has_its_own_line(self):
        t = R.band_shift_tally([row(4, new_codes=[ACADEMIC_RULE_NOT_MET]),
                     row(5, old_codes=['results_slip_missing'], new_codes=[ACADEMIC_RULE_NOT_MET]),
                     row(6, submitted=True, new_codes=[ACADEMIC_RULE_NOT_MET])])
        lines = R.render_report(t)
        self.assertIn('open academic_rule_not_met=2 ids=4,5', lines)
        # A gain only for 4 (5 was blocked already on the old side).
        self.assertIn('open new block: academic rule not met (academic_rule_not_met)=1 ids=4', lines)

    def test_slip_ic_name_shift_counted_open_and_submitted_apart(self):
        t = R.band_shift_tally([row(1, shift=True), row(2), row(3, submitted=True, shift=True), row(4, shift=True)])
        lines = R.render_report(t)
        self.assertIn('open academic_probable_not_certain_name_weight_2_slip_ic_not_captured=2 ids=1,4', lines)
        self.assertIn('submitted academic_probable_not_certain_name_weight_2_slip_ic_not_captured=1 ids=3', lines)

    def test_academic_owed_after_submit_counted_open_and_submitted_apart(self):
        """Rulings 6-9 (#90 P2b2): the cases whose Academic card names a higher result owed after submit,
        open and submitted apart, ids only. Every other line is as it was."""
        owed = R.ACADEMIC_OWED_AFTER_SUBMIT
        cases = [dict(row(31, submitted=True), **{owed: True}), dict(row(32), **{owed: True}),
                 dict(row(33, submitted=True), **{owed: True}), row(34, submitted=True), row(35)]
        t = R.band_shift_tally(cases)
        self.assertEqual(t['owed_after_submit'], {'open': [32], 'submitted': [31, 33]})
        lines = R.render_report(t)
        self.assertIn('open academic_owed_after_submit=1 ids=32', lines)
        self.assertIn('submitted academic_owed_after_submit=2 ids=31,33', lines)
        without = R.render_report(R.band_shift_tally([row(i, submitted=i in (31, 33, 34)) for i in (31, 32, 33, 34, 35)]))
        self.assertEqual([x for x in lines if owed not in x], [x for x in without if owed not in x])

    def test_academic_owed_after_submit_reads_the_academic_reason_line(self):
        from apps.scholarship import higher_owed
        def fact(name, *codes):
            return {'fact': name, 'unresolved': [{'code': c, 'params': {}} for c in codes]}
        self.assertTrue(R.academic_owed_after_submit([fact('academic', higher_owed.NOTE_CODE)]))
        self.assertTrue(R.academic_owed_after_submit([fact('academic', higher_owed.UNDECLARED_NOTE_CODE)]))
        self.assertFalse(R.academic_owed_after_submit([fact('academic', 'results_slip_missing')]))
        self.assertFalse(R.academic_owed_after_submit([fact('pathway', higher_owed.NOTE_CODE)]))
        self.assertFalse(R.academic_owed_after_submit([]))

    def test_a_block_kept_is_neither_gained_nor_lost(self):
        t = R.band_shift_tally([row(1, old_codes=['ic_missing'], new_codes=[IDENTITY_UNVERIFIABLE])])
        self.assertEqual((sum(t['gain'].values()), sum(t['lose'].values())), (0, 0))

    def test_submitted_added_blocks(self):
        t = R.band_shift_tally([row(7, submitted=True, new_codes=[IDENTITY_UNVERIFIABLE])])
        self.assertEqual(t['added_ids'], [7])
        self.assertIn('submitted_added_blocks=1', R.render_report(t))
        t = R.band_shift_tally([row(8, submitted=True, unguarded=[IDENTITY_UNVERIFIABLE])])
        self.assertEqual((t['added_ids'], t['would_block']), ([], 1))
        self.assertEqual(R.render_report(t)[-2:], ['submitted_added_blocks=0', 'submitted_lost_blocks=0'])

    def test_submitted_lost_blocks(self):
        """Review r1 finding 1: a submitted case whose shadow list LOST one of today's codes is flagged."""
        t = R.band_shift_tally([row(9, submitted=True, old_codes=['results_slip_missing'], new_codes=[]),
                                row(10, submitted=True, old_codes=['ic_missing'], new_codes=['ic_missing'])])
        self.assertEqual((t['lost_ids'], t['added_ids']), ([9], []))
        lines = R.render_report(t)
        self.assertIn('submitted_lost_block_ids=9', lines)
        self.assertIn('submitted_lost_blocks=1', lines)
        self.assertIn('submitted_added_blocks=0', lines)

    def test_a_submitted_case_with_any_added_code_counts(self):
        """Exact equality: an added code counts even when it is not a card code."""
        t = R.band_shift_tally([row(11, submitted=True, old_codes=[], new_codes=['offer_not_official'])])
        self.assertEqual(t['added_ids'], [11])

    def test_an_open_case_never_counts_as_submitted_added_or_lost(self):
        t = R.band_shift_tally([row(12, old_codes=['results_slip_missing'], new_codes=[])])
        self.assertEqual((t['added_ids'], t['lost_ids']), ([], []))

    def test_the_shown_band(self):
        self.assertIsNone(R._shown_band(None))
        self.assertEqual(R._shown_band({'band': CERTAIN, 'waiting': True}), R.WAITING)
        self.assertEqual(R._shown_band({'band': UNVERIFIABLE, 'waiting': True}), UNVERIFIABLE)


class QcHoldAndOfferTallyTests(SimpleTestCase):
    """Request #90 P2b2: the report's old side is the live ladder, the new side the P2b2 cards. A QC hold is
    an I/A/P fact the live QC floor holds (``fact_bands.floor_facts``: status 'gap', or Rule not met); counted
    gained and lost, open and submitted apart, ids only."""

    @staticmethod
    def _held(i, old=(), new=(), **kw):
        return dict(row(i, **kw), old_held=list(old), new_held=list(new))

    def test_a_rule_not_met_hold_lost_to_a_non_gap_band_is_counted(self):
        """Review should-fix: the floor holds Rule not met whatever the status, so a pre-P2b2 'recommend' fact
        carrying a then-disqualifier (no ``band``: the legacy set) is held, and the same card at Probable on
        the cards is not, so the hold is LOST. Counted only on the hold lines."""
        old_verdict = [{'fact': 'pathway', 'status': 'recommend', 'evidence': [],
                        'unresolved': [{'code': R.OFFER_NOT_OFFICIAL, 'params': {}}]},
                       {'fact': 'income', 'status': 'gap', 'evidence': [], 'unresolved': []}]
        new_verdict = [{'fact': 'pathway', 'status': 'review', 'band': PROBABLE, 'points': 2, 'waiting': False,
                        'evidence': [], 'unresolved': [{'code': R.OFFER_NOT_OFFICIAL, 'params': {}}]},
                       {'fact': 'income', 'status': 'gap', 'evidence': [], 'unresolved': []}]
        self.assertEqual((R._qc_held(old_verdict), R._qc_held(new_verdict)), (['pathway'], []))   # income: not I/A/P
        t = R.band_shift_tally([self._held(61, old=R._qc_held(old_verdict), new=R._qc_held(new_verdict)),
                                self._held(62, submitted=True, old=R._qc_held(old_verdict),
                                           new=R._qc_held(new_verdict))])
        self.assertEqual(t['qc_hold'], {'submitted_new_qc_hold': [], 'submitted_lost_qc_hold': [62],
                                        'open_new_qc_hold': [], 'open_lost_qc_hold': [61]})

    def test_new_and_lost_qc_holds_open_and_submitted(self):
        cases = [self._held(41, new=('pathway',), submitted=True),
                 self._held(42, old=('academic',), submitted=True),
                 self._held(43, old=('identity',), new=('identity',), submitted=True),   # held both sides
                 self._held(44, new=('identity',)),
                 self._held(45, old=('pathway',), new=('academic',)),                 # one lost, one new
                 self._held(46)]
        t = R.band_shift_tally(cases)
        self.assertEqual(t['qc_hold'], {'submitted_new_qc_hold': [41], 'submitted_lost_qc_hold': [42],
                                        'open_new_qc_hold': [44, 45], 'open_lost_qc_hold': [45]})
        lines = R.render_report(t)
        for line in ('submitted_new_qc_hold=1 ids=41', 'submitted_lost_qc_hold=1 ids=42',
                     'open_new_qc_hold=2 ids=44,45', 'open_lost_qc_hold=1 ids=45'):
            with self.subTest(line=line):
                self.assertIn(line, lines)

    def test_a_row_without_holds_counts_no_hold(self):
        t = R.band_shift_tally([row(47), row(48, submitted=True)])
        self.assertEqual(t['qc_hold'], {k: [] for k in R.QC_HOLD_KEYS})
        self.assertIn('open_new_qc_hold=0 ids=', R.render_report(t))

    def test_offer_not_official_rule_not_met_to_cant_verify(self):
        flag = R.OFFER_NOT_OFFICIAL
        cases = [dict(row(51, old={'pathway': RULE_NOT_MET}, new={'pathway': UNVERIFIABLE}), **{flag: True}),
                 dict(row(52, submitted=True, old={'pathway': RULE_NOT_MET}, new={'pathway': UNVERIFIABLE}),
                      **{flag: True}),
                 row(53, old={'pathway': RULE_NOT_MET}, new={'pathway': UNVERIFIABLE}),          # no caveat
                 dict(row(54, old={'pathway': RULE_NOT_MET}, new={'pathway': RULE_NOT_MET}), **{flag: True}),
                 dict(row(55, old={'pathway': UNSURE}, new={'pathway': UNVERIFIABLE}), **{flag: True})]
        t = R.band_shift_tally(cases)
        self.assertEqual(t[R.OFFER_RNM_TO_CV], [51, 52])
        self.assertIn('offer_not_official_rule_not_met_to_cant_verify=2 ids=51,52', R.render_report(t))

    def test_the_header_names_both_sides(self):
        lines = R.render_report(R.band_shift_tally([row(1), row(2, submitted=True)]))
        self.assertEqual(lines[0], 'band_shift_report live ladder vs P2b2 cards (request #90) cases=2 open=1 '
                                   'submitted=1')


class LiveLadderOldSideTests(TestCase):
    """Request #90 P2b2: the OLD side is ``build_verdict`` with the card points switched off, so it gives the
    pre-P2b2 value. Fixtures from ``test_verdict_engine`` whose expectation P2b2 changed; OLD asserts the
    origin/main expectation, NEW the current one."""

    def setUp(self):
        self.profile = make_student(supabase_user_id=f'bsr-{self.id()}',
                                    name=VE.TestPathway._OWN_OFFER['candidate_name'], nric='030303-05-0132',
                                    household_income=1800, household_size=4)
        self.app = make_application('shortlisted', cohort=make_cohort(code='c', name='B40', year=2026),
                                    student=self.profile, chosen_pathway='Matriculation')

    @staticmethod
    def _auth(doc, status):
        doc.vision_fields = dict(doc.vision_fields or {}, authenticity={'status': status, 'reason': 'x'})
        doc.save(update_fields=['vision_fields'])

    def _both(self, card):
        """(row, (old held?, old band), (new held?, new band)) for one card; held = on the live QC floor."""
        r = R.compare_case(self.app)
        return r, (card in r['old_held'], r['old_bands'][card]), (card in r['new_held'], r['new_bands'][card])

    def test_fake_offer_rule_not_met_on_the_ladder_cant_verify_on_the_cards(self):
        """test_fake_offer_is_a_red_type_cant_verify: origin/main 'recommend' + offer_not_official (then a
        disqualifier, so Rule not met); P2b2 a red Type, gap / Can't verify. The live floor holds Rule not met
        too, so it is held on BOTH sides: no new hold, only the offer_not_official line."""
        self._auth(VE._add_doc(self.app, 'offer_letter', student_verdict='ok', fields=VE.TestPathway._OWN_OFFER),
                   'not_offer_letter')
        r, old, new = self._both('pathway')
        self.assertEqual(old, (True, RULE_NOT_MET))
        self.assertEqual(new, (True, UNVERIFIABLE))
        self.assertTrue(r[R.OFFER_NOT_OFFICIAL])
        t = R.band_shift_tally([r])
        self.assertEqual(t[R.OFFER_RNM_TO_CV], [self.app.id])
        self.assertEqual(t['qc_hold']['open_new_qc_hold'], [])

    def test_identity_name_and_ic_both_wrong_unsure_on_the_ladder(self):
        """test_identity_name_and_nric_both_mismatch_is_cant_verify: origin/main 'recommend' (Unsure)."""
        self._auth(VE._add_ic(self.app, nric='000101-01-1234', name='SOMEONE ELSE'), 'genuine')
        r, old, new = self._both('identity')
        self.assertEqual(old, (False, UNSURE))
        self.assertEqual(new, (True, UNVERIFIABLE))
        self.assertFalse(r[R.OFFER_NOT_OFFICIAL])

    def test_slip_with_no_grade_read_review_on_the_ladder(self):
        """test_slip_with_no_grade_read_is_cant_verify: origin/main 'review' (grades pending)."""
        VE._add_doc(self.app, 'results_slip', student_verdict='ok', name_match='found')
        _, old, new = self._both('academic')
        self.assertEqual(old, (False, PROBABLE))
        self.assertEqual(new, (True, UNVERIFIABLE))

    def test_new_is_the_live_verdicts_bands(self):
        from apps.scholarship.fact_bands import fact_bands
        from apps.scholarship.verdict_engine import build_verdict
        VE._add_doc(self.app, 'results_slip', student_verdict='name_mismatch')
        self._auth(VE._add_ic(self.app, nric='030303-05-0132', name=self.profile.name), 'suspect')
        bands = fact_bands(build_verdict(self.app))
        self.assertEqual(R.compare_case(self.app)['new_bands'],
                         {c: bands.get(c) for c in ('identity', 'academic', 'pathway')})

    def test_the_patch_is_undone_after_each_case(self):
        original = verdict_ladder.card_point_scores
        R.compare_case(self.app)
        self.assertIs(verdict_ladder.card_point_scores, original)
        seen = []

        def boom(app):
            seen.append(verdict_ladder.card_point_scores is original)
            raise RuntimeError('inside the old call')
        with mock.patch('apps.scholarship.verdict_engine.build_verdict', side_effect=boom):
            with self.assertRaises(RuntimeError):
                R.live_ladder_verdict(self.app)
            with self.assertRaises(RuntimeError):
                R.compare_case(self.app)
        self.assertEqual(seen, [False, False])        # patched while the old call ran
        self.assertIs(verdict_ladder.card_point_scores, original)
        self.assertNotEqual(R.compare_case(self.app)['new_bands'], {})


class SlipIcNameShiftTests(SimpleTestCase):
    """card_chips.slip_ic_name_shift on synthetic chip rows: an SPM slip, Name amber, IC No grey."""

    def _slip(self, ic_reason, name='partial'):
        rows = [('type', 'verified', '', False), ('results', 'verified', '', False),
                ('subjects', 'verified', '', False), ('name', name, '', False), ('ic', 'unknown', ic_reason, False)]
        return [[{'track': 'spm_slip', 'rows': rows, 'missing': False, 'waiting': False}]]

    def test_name_amber_on_a_slip_whose_ic_we_do_not_keep(self):
        routes = self._slip(SLIP_IC_NOT_CAPTURED)
        score = card_points.card_score(routes)
        self.assertEqual((score['points'], score['band']), (2, PROBABLE))   # Name amber x weight 2
        self.assertTrue(card_chips.slip_ic_name_shift(routes, score))       # weight 1 would be Certain

    def test_not_counted_when_the_ic_is_not_printed_or_name_is_green(self):
        routes = self._slip('not_printed')
        self.assertFalse(card_chips.slip_ic_name_shift(routes, card_points.card_score(routes)))
        routes = self._slip(SLIP_IC_NOT_CAPTURED, name='verified')
        self.assertFalse(card_chips.slip_ic_name_shift(routes, card_points.card_score(routes)))
        routes = self._slip(SLIP_IC_NOT_CAPTURED, name='not')   # 6 points, 3 at weight 1: not Certain
        self.assertFalse(card_chips.slip_ic_name_shift(routes, card_points.card_score(routes)))


class CommandTests(TestCase):
    def _run(self, *args):
        out = io.StringIO()
        call_command('band_shift_report', '--allow-sqlite', *args, stdout=out)
        return out.getvalue()

    def test_runs_read_only_and_prints_no_personal_data(self):
        open_app = make_application('shortlisted')
        done = make_application('profile_complete')
        create_document(open_app, 'ic', storage_path='test/ic.jpg')
        text = self._run('--ids', f'{open_app.id},{done.id}')
        self.assertIn('submitted_added_blocks=0', text)
        self.assertIn('errors=0', text)
        self.assertIn(f'{open_app.id}\topen\tidentity', text)
        for app in (open_app, done):
            p = app.profile
            for value in (p.name, p.nric, p.nric.replace('-', ''), getattr(p, 'email', '') or 'x@x.invalid'):
                with self.subTest(value=value):
                    self.assertNotIn(value, text)
        self.assertNotIn('ic.jpg', text)

    def test_an_open_slip_that_fails_the_gift_rule_is_counted(self):
        from apps.scholarship.tests.factories import make_cohort
        from apps.scholarship.tests.test_card_chips import FIVE_CREDITS, read_slip
        failing = make_application('shortlisted', cohort=make_cohort(criteria=FIVE_CREDITS))
        passing = make_application('shortlisted', cohort=failing.cohort)
        read_slip(failing, ['D'] * 6)
        read_slip(passing, ['A'] * 6)
        text = self._run('--ids', f'{failing.id},{passing.id}')
        self.assertIn(f'open {ACADEMIC_RULE_NOT_MET}=1 ids={failing.id}', text)
        self.assertIn('errors=0', text)
        self.assertIn('submitted_added_blocks=0', text)

    def test_exit_1_when_a_submitted_case_would_be_blocked_anew(self):
        done = make_application('profile_complete')
        fake = row(done.id, submitted=True, new_codes=[IDENTITY_UNVERIFIABLE])
        with mock.patch(CMD, return_value=fake), self.assertRaises(SystemExit) as caught:
            self._run()
        self.assertEqual(caught.exception.code, 1)

    def test_exit_1_when_a_submitted_case_loses_a_block(self):
        done = make_application('profile_complete')
        fake = row(done.id, submitted=True, old_codes=['results_slip_missing'], new_codes=[])
        out = io.StringIO()
        with mock.patch(CMD, return_value=fake), self.assertRaises(SystemExit) as caught:
            call_command('band_shift_report', '--allow-sqlite', stdout=out)
        self.assertEqual(caught.exception.code, 1)
        self.assertIn('submitted_lost_blocks=1', out.getvalue())

    def test_a_submitted_student_with_no_slip_keeps_her_block_end_to_end(self):
        """Review r1 finding 1 (a): no slip on file after submit -> nothing dropped, nothing added.
        TD-NEW band-shift-report-old-gate-column (#90 P2c): the report's "old gate" column now runs the
        NEW gate (the live consent_blockers), which gives a submitted case no card code, so the old
        results_slip_missing is gone from it and the two lists stay equal."""
        done = make_application('profile_complete')
        row_ = R.compare_case(done)
        self.assertNotIn('results_slip_missing', row_['old_codes'])
        self.assertFalse({'academic_unverifiable', 'identity_unverifiable', 'pathway_unverifiable'} & set(row_['old_codes']))
        self.assertEqual(row_['new_codes'], row_['old_codes'])
        text = self._run('--ids', str(done.id))
        self.assertIn('submitted_lost_blocks=0', text)
        self.assertIn('submitted_added_blocks=0', text)
        self.assertIn('errors=0', text)

    def test_an_expected_loss_never_sets_exit_1(self):
        open_app = make_application('shortlisted')
        fake = name_only_row(open_app.id)
        with mock.patch(CMD, return_value=fake):
            text = self._run()                                  # no SystemExit
        self.assertIn(f'open expected_lose_block {NAME_ONLY}=1 ids={open_app.id} reason: ', text)
        self.assertIn('submitted_lost_blocks=0', text)

    def test_an_error_is_named_and_sets_exit_1(self):
        """Review r2 nit n2: an errored case is in no check, so the submitted ones are listed by id and any
        error fails the run."""
        open_app = make_application('shortlisted')
        done = make_application('profile_complete')
        out = io.StringIO()
        with mock.patch(CMD, side_effect=RuntimeError('boom')), self.assertRaises(SystemExit) as caught:
            call_command('band_shift_report', '--allow-sqlite', stdout=out)
        self.assertEqual(caught.exception.code, 1)
        text = out.getvalue()
        self.assertIn(f'errors=2 {open_app.id}:RuntimeError,{done.id}:RuntimeError', text)
        self.assertIn(f'submitted_errors=1 ids={done.id}', text)
        self.assertNotIn('boom', text)                          # the class only, never the message

    def test_an_open_only_error_still_sets_exit_1(self):
        open_app = make_application('shortlisted')
        out = io.StringIO()
        with mock.patch(CMD, side_effect=ValueError), self.assertRaises(SystemExit) as caught:
            call_command('band_shift_report', '--allow-sqlite', stdout=out)
        self.assertEqual(caught.exception.code, 1)
        self.assertIn('submitted_errors=0 ids=', out.getvalue())
        self.assertIn(f'errors=1 {open_app.id}:ValueError', out.getvalue())

    def test_no_error_prints_zero_submitted_errors(self):
        make_application('shortlisted')
        self.assertIn('submitted_errors=0 ids=', self._run())

    def test_chosen_pathway_is_stripped_and_lowered(self):
        """Review r1 nit 4 (r2 gap): ' STPM ' reads as STPM, as the live ``_offer_blocks`` reads it."""
        app = make_application('shortlisted')
        scores = {'pathway': {'points': 6, 'band': UNVERIFIABLE, 'waiting': False, 'type_red': True}}
        for raw, stpm in ((' STPM ', True), ('Stpm', True), ('stpm', True), ('matric', False), ('', False),
                          (None, False)):
            with self.subTest(raw=raw):
                app.chosen_pathway = raw
                with mock.patch('apps.scholarship.card_chips.shadow_scores', return_value=scores), \
                        mock.patch('apps.scholarship.card_blocks.shadow_consent_blockers',
                                   return_value=[]) as gate:
                    R.compare_case(app)
                self.assertEqual({c.kwargs['stpm_offer_type_red'] for c in gate.call_args_list}, {stpm})

    def test_refuses_sqlite_without_the_test_flag(self):
        from apps.scholarship.eval.offer_s4_dry_run import WriteRefused
        with self.assertRaises(WriteRefused):
            call_command('band_shift_report', stdout=io.StringIO())
