"""Request #90 P2f2c: ``band_shift_report --income-switch`` (the live Income band against the card points'
band, ids / codes / counts only), and the small gaps closed beside it: a card that is not Certain always says
why, and the IC chip on screen is the one the card scored. Synthetic people only.

``LIVE`` is what 3b4ea3d6a itself answered for these cases (its own ``build_verdict``, run in a checkout of
that commit, 12 Dec 2026), so the report's old side is held to the live rule and not to our copy of it."""
import io
import re
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase
from django.utils import timezone

from apps.scholarship.eval.income_band_before import income_switch_case, old_income_fact, render_income_switch
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET, UNSURE, UNVERIFIABLE
from apps.scholarship.income_open_reason import open_reasons
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import APPROVED_INFORMAL_FIELDS
from apps.scholarship.tests.test_req90_p2f2c_income_switch import (
    BROTHER, BROTHER_NRIC, FATHER, FATHER_NRIC, IncomeSwitchBase, STRANGER, STRANGER_NRIC)

SUSPECT = {'authenticity': {'status': 'suspect', 'probability': 0.5, 'doc_seen': 'str'}}
WRONG_KIND = {'authenticity': {'status': 'not_genuine', 'probability': 0.1, 'doc_seen': 'payslip'}}


def build_case(t, name):
    """One household per name, on the test ``t`` (an ``IncomeSwitchBase``)."""
    if name.startswith('str_'):
        app = t.app(route='str')
        t.ic(app)
        kw = {'str_cap': {'more': SUSPECT}, 'str_wrong_kind': {'more': WRONG_KIND},
              'str_rejected': {'status': 'Ditolak'},
              'str_stranger': {'name': STRANGER, 'nric': STRANGER_NRIC}}.get(name, {})
        t.str_(app, **kw)
        return app
    if name == 'no_route':
        return t.app(route='', earner='', members=(), occupation='')
    if name == 'untapped_old_slip':
        app = t.app(route='', earner='', members=())
        t.ic(app)
        t.slip(app, years_ago=2)
        return app
    app = t.app()
    if name != 'salary_no_ic':
        t.ic(app)
    if name == 'salary_informal':
        t.letter(app)
    elif name != 'salary_no_proof':
        t.slip(app, gross='RM9,000' if name == 'salary_over' else 'RM2,000',
               years_ago=2 if name == 'salary_old_slip' else 0,
               **({'more': SUSPECT} if name == 'salary_suspect_slip' else {}))
    return app


#: case -> the band 3b4ea3d6a gave it.
LIVE = {
    'str_clean': CERTAIN, 'str_cap': PROBABLE, 'str_wrong_kind': PROBABLE, 'str_rejected': UNSURE,
    'str_stranger': UNSURE, 'salary_clean': CERTAIN, 'salary_over': RULE_NOT_MET, 'salary_no_ic': UNVERIFIABLE,
    'salary_no_proof': UNSURE, 'salary_informal': UNSURE, 'salary_old_slip': CERTAIN,
    'salary_suspect_slip': CERTAIN, 'no_route': UNVERIFIABLE, 'untapped_old_slip': UNVERIFIABLE,
}


class IncomeSwitchCaseTests(IncomeSwitchBase):
    def test_the_old_side_is_the_live_rule_and_the_new_side_is_the_verdict(self):
        for name, live in LIVE.items():
            with self.subTest(name):
                app = build_case(self, name)
                row = income_switch_case(app)
                self.assertEqual(row['old'], live)
                fact = self.fact(app)
                self.assertEqual((row['new'], row['codes']), (fact['band'], self.codes(fact)))

    def test_a_suspect_birth_certificate_caps_the_old_side_only_when_the_mother_holds_the_str(self):
        raw = {'fact': 'income', 'status': 'verified', 'evidence': [], 'unresolved': []}
        for earner, docs in (('mother', ['str', 'birth_certificate']), ('father', ['str'])):
            with mock.patch('apps.scholarship.verdict_engine._suspect_genuineness', return_value='suspect') as ask:
                fact = old_income_fact(self.app(route='str', earner=earner), raw)
            self.assertEqual((ask.call_args.args[1], fact['status']), (docs, 'review'))
        self.assertEqual(raw['status'], 'verified')          # the raw fact is the new side's input too

    def test_a_programme_that_asks_for_no_income_proof_has_no_band(self):
        app = self.app()
        with mock.patch('apps.scholarship.requirements.asks_for', return_value=False):
            row = income_switch_case(app)
        self.assertEqual((row['old'], row['new']), (None, None))


class RenderTests(SimpleTestCase):
    def row(self, pk, old, new, submitted=False, waiting=False, codes=()):
        return {'id': pk, 'submitted': submitted, 'old': old, 'new': new, 'waiting': waiting, 'codes': list(codes)}

    def test_the_lines(self):
        lines = render_income_switch([
            self.row(3, UNSURE, CERTAIN), self.row(4, UNSURE, CERTAIN), self.row(5, CERTAIN, CERTAIN),
            self.row(6, PROBABLE, UNVERIFIABLE, codes=['earner_ic_missing', 'str_not_current']),
            self.row(7, UNVERIFIABLE, RULE_NOT_MET), self.row(8, UNSURE, PROBABLE, submitted=True, waiting=True),
            self.row(9, None, None, submitted=True)])
        for want in (f'[income] open {UNSURE} -> {CERTAIN}: 2 ids=3,4',
                     f'[income] submitted {UNSURE} -> {PROBABLE}: 1 ids=8',
                     '[income] open old totals: certain=1 probable=1 unsure=2 unverifiable=1 ruleNotMet=0 not_asked=0',
                     '[income] open new totals: certain=3 probable=0 unsure=0 unverifiable=1 ruleNotMet=1 not_asked=0',
                     '[income] becomes_certain open: 2 ids=3,4', '[income] becomes_certain submitted: 0 ids=-',
                     '[income] becomes_red open: 1 ids=6',     # 7 was red already: in the pairs only
                     f'[income] becomes_red open id=6 {PROBABLE} -> {UNVERIFIABLE} '
                     'codes=earner_ic_missing,str_not_current',
                     '[income] waiting submitted: 1 ids=8'):
            self.assertIn(want, lines)
        self.assertEqual(lines[-1], 'income_switch_cases=7 changed=5')


class CommandTests(IncomeSwitchBase):
    def run_it(self, *ids):
        out = io.StringIO()
        call_command('band_shift_report', '--allow-sqlite', '--income-switch', '--ids', ','.join(map(str, ids)),
                     stdout=out)
        return out.getvalue()

    def test_ids_bands_and_codes_only_and_nothing_written(self):
        rejected, old_slip, _left_out = (build_case(self, n) for n in ('str_rejected', 'salary_old_slip', 'no_route'))
        before = list(ApplicantDocument.objects.order_by('id').values())
        text = self.run_it(rejected.id, old_slip.id)
        self.assertEqual(list(ApplicantDocument.objects.order_by('id').values()), before)
        self.assertIn(f'[income] open {UNSURE} -> {UNVERIFIABLE}: 1 ids={rejected.id}\n', text)
        self.assertIn(f'[income] open {CERTAIN} -> {PROBABLE}: 1 ids={old_slip.id}\n', text)
        self.assertIn('income_switch_cases=2 changed=2', text)
        self.assertIn('income_switch_failed=0 ids=', text)
        self.assertNotIn('submitted_added_blocks', text)      # this section only
        for value in (FATHER, FATHER_NRIC, 'ANIS', '060303', 'RM', '2000', '900.', 'salary_slip/'):
            self.assertNotIn(value, text)

    def test_a_failed_case_is_counted_by_id_and_class_and_the_rest_go_on(self):
        good, bad = build_case(self, 'salary_clean'), build_case(self, 'no_route')
        real = income_switch_case

        def boom(app):
            if app.id == bad.id:
                raise ValueError('a name that must not be printed')
            return real(app)
        with mock.patch('apps.scholarship.eval.income_band_before.income_switch_case', boom):
            text = self.run_it(good.id, bad.id)
        self.assertIn(f'income_switch_failed=1 ids={bad.id}:ValueError', text)
        self.assertIn('income_switch_cases=1 changed=0', text)
        self.assertNotIn('a name', text)


class TheOldRuleIsReportOnlyTests(SimpleTestCase):
    def test_only_the_report_names_it(self):
        root = Path(__file__).resolve().parents[3]
        named = {p.relative_to(root).as_posix() for part in ('apps', 'halatuju') for p in (root / part).rglob('*.py')
                 if 'tests' not in p.parts and re.search(r'import.*income_band_before|income_band_before import',
                                                         p.read_text(encoding='utf-8'))}
        self.assertEqual(named, {'apps/scholarship/management/commands/band_shift_report.py'})


class AlwaysAReasonTests(IncomeSwitchBase):
    """Gap 4: a card that is not Certain never comes without a line, in existing codes only."""
    def untapped(self):
        return self.app(route='', earner='', members=())

    def test_every_case_that_is_not_certain_says_why(self):
        for name in LIVE:
            with self.subTest(name):
                fact = self.fact(build_case(self, name))
                self.assertEqual(bool(fact['unresolved']), fact['band'] != CERTAIN, fact)

    def test_an_old_payslip_gives_the_officers_open_line(self):
        for name in ('untapped_old_slip', 'salary_old_slip'):
            self.assertEqual(self.codes(self.assertCard(build_case(self, name), PROBABLE, 3)),
                             ['income_unverified_needs_interview'])

    def test_no_route_chosen_and_no_ic_asks_for_the_earners_ic(self):
        app = self.untapped()
        self.slip(app)
        fact = self.fact(app)
        self.assertNotEqual(fact['band'], CERTAIN)
        item = next(i for i in fact['unresolved'] if i['code'] == 'earner_ic_missing')
        self.assertEqual(item['params'], {'members': ['father']})

    def test_a_card_only_waiting_has_no_reason_yet(self):
        entry = {'track': 'income_proof', 'doc': 'salary_slip', 'member': 'father', 'missing': False,
                 'rows': [('salary', 'unknown', 'pending', False)]}
        routes = [{'kind': 'salary', 'entries': [entry], 'over_limit': False}]
        self.assertEqual(open_reasons(None, routes, waiting=True), [])

    def test_the_codes_of_the_scored_chips_biggest_first(self):
        def entry(track, doc, *rows, missing=False, member='mother'):
            return {'track': track, 'doc': doc, 'member': member, 'missing': missing, 'rows': list(rows)}
        cases = (
            (entry('relationship', 'birth_certificate', missing=True), 'birth_cert_missing'),
            (entry('relationship', 'birth_certificate', ('type', 'not', 'unreadable')), 'birth_cert_unreadable'),
            (entry('relationship', 'birth_certificate', ('type', 'not', 'wrong')), 'birth_cert_not_genuine'),
            (entry('relationship', 'birth_certificate', ('relationship', 'not', 'x')), 'birth_cert_mismatch'),
            (entry('relationship', 'guardianship_letter', missing=True), 'guardianship_letter_missing'),
            (entry('name_link', 'parent_ic', ('relationship', 'not', 'x'), member='father'),
             'father_patronymic_mismatch'),
            (entry('parent_ic', 'parent_ic', ('name', 'not', 'unreadable')), 'earner_ic_unreadable'),
            (entry('parent_ic', 'parent_ic', ('ic_no', 'not', 'x')), 'str_recipient_mismatch'),
            (entry('str', 'str', ('current', 'not', 'rejected')), 'str_not_current'))
        for one, code in cases:
            with self.subTest(code):
                got = open_reasons(None, [{'kind': 'str', 'entries': [one], 'over_limit': False}])
                self.assertEqual([i['code'] for i in got], [code])
        self.assertEqual(got[0]['params'], {'status': 'rejected'})


class OneHolderRuleTests(IncomeSwitchBase):
    def test_the_genuineness_line_asks_the_holder_the_score_found(self):
        """Gap 3: an untagged STR with no earner declared, whose card on file is the mother's: the birth
        certificate is asked too, as the score counts it."""
        from apps.scholarship.verdict_income_salary import _add_genuineness_line
        app = self.app(route='', earner='', members=())
        self.str_(app, member='')
        fact = {'unresolved': []}
        with mock.patch('apps.scholarship.card_chips_income._str_holder', return_value='mother'), \
                mock.patch('apps.scholarship.verdict_engine._suspect_genuineness', return_value=None) as ask:
            _add_genuineness_line(app, fact, {'route': 'str'})
        self.assertEqual(ask.call_args.args[1], ['str', 'birth_certificate'])


class TheScreenShowsTheScoredIcTests(IncomeSwitchBase):
    """Gap 2: the earner's IC chip compares with the paper the score used, also on a route nobody tapped."""
    def chips(self, ic):
        from apps.scholarship.card_chips import served_card_chips
        from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
        return {r['key']: r['status'] for r in served_card_chips(ic, AdminApplicantDocumentSerializer())['rows']}

    def test_the_ic_is_read_against_the_chosen_paper(self):
        app = self.app(route='str')                    # STR tapped, but it names a stranger: the payslip wins
        ic = self.ic(app)
        self.str_(app, name=STRANGER, nric=STRANGER_NRIC)
        self.slip(app)
        self.assertCard(app, CERTAIN, 0)
        rows = self.chips(ic)
        self.assertEqual((rows['name'], rows['ic_no']), ('verified', 'verified'))

    def test_an_ic_the_score_does_not_use_keeps_the_served_check(self):
        app = self.app()
        self.ic(app)
        self.slip(app)
        other = self.ic(app, 'brother', BROTHER, BROTHER_NRIC)
        self.assertIn('name', self.chips(other))


class EpfBesideAnInformalPayslipTests(IncomeSwitchBase):
    """Lead ruling 12 Dec 2026, the cautious reading: an EPF statement alone can be Certain; with an informal
    payslip of the same earner beside it the card is Probable at best."""
    def test_pinned(self):
        today = timezone.localdate()
        for informal, band in ((False, CERTAIN), (True, PROBABLE)):
            app = self.app()
            self.ic(app)
            self.doc(app, 'epf', 'father', {
                'name': FATHER, 'nric': FATHER_NRIC, 'employer': 'ABC SDN BHD', 'monthly_contribution': 'RM480',
                'latest_contribution_amount': '480.00', 'salary_amount': 'RM2,000',
                'latest_contribution_month': today.strftime('%B %Y'), 'statement_date': today.strftime('%d/%m/%Y')})
            if informal:
                self.slip(app, more={'authenticity': {'status': 'suspect', 'probability': 0.5,
                                                      'doc_seen': 'informal'}})
                slip = app.documents.get(doc_type='salary_slip')
                slip.vision_fields['fields'].update(APPROVED_INFORMAL_FIELDS)
                slip.save()
            with self.subTest(informal=informal):
                self.assertCard(app, band)
