"""Chip Sprint 3 (owner 2026-11-28): the salary slip, the EPF statement and the support document on the
one chip standard.

Officer and student both see Type, Name, IC No, then the slip's Date; the amount (slip) and the
contribution (EPF) are plain values, and the EPF statement date is a plain value too (the engine never
checks it). The Date follows the engine's own limit and is never red. All values here are invented.
"""
import datetime
import json
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship import doc_chips as O, doc_chips_student as S
from apps.scholarship.eval import chip_dry_run
from apps.scholarship.income_engine.freshness import _INCOME_DOC_CURRENT_MONTHS
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.tests.factories import create_document, make_application

EARNER = 'SAMPLE EARNER'
LOCALES = Path(__file__).resolve().parents[4] / 'halatuju-web' / 'src' / 'messages'


def proof(doc_type='salary_slip', auth=None, period='05/2099', extra=None, **check):
    c = {'name': EARNER, 'nric': '', 'name_status': 'match', 'nric_status': 'no_ref',
         'points': [{'key': 'amount', 'value': '1500'}, {'key': 'period', 'value': period}]
         if doc_type == 'salary_slip' else [{'key': 'avgContribution', 'value': '180'},
                                            {'key': 'monthsAveraged', 'value': '6'},
                                            {'key': 'statementDate', 'value': '31/12/2001'}]}
    c.update(check)
    doc = {'id': 1, 'doc_type': doc_type, 'income_proof_check': c}
    if auth:
        doc['authenticity'] = {'status': auth, 'reason': '', 'doc_seen': ''}
    doc.update(extra or {})
    return doc


def states(chips):
    return {c['key']: c['state'] for c in chips}


class OfficerIncomeChipTests(SimpleTestCase):
    def test_the_order_is_type_name_ic_no_date_then_the_amount(self):
        chips = O.chips_for(proof(auth='suspect', nric='030303010001', nric_status='match'))
        self.assertEqual([c['key'] for c in chips], ['type', 'name', 'ic_no', 'date', 'amount'])
        self.assertEqual(chips[-1], {'key': 'amount', 'status': 'unknown', 'state': 'grey',
                                     'student_action': 'none', 'reason': 'read', 'kind': 'plain',
                                     'value': '1500'})

    def test_epf_has_no_date_chip_and_the_statement_date_is_plain(self):
        chips = O.chips_for(proof('epf'))
        self.assertEqual([(c['key'], c['kind']) for c in chips],
                         [('name', 'fact'), ('contribution', 'plain'), ('statementDate', 'plain')])
        self.assertEqual(chips[-1]['value'], '31/12/2001')
        self.assertNotIn('date', states(chips))

    def test_period_balance_and_months_averaged_are_not_drawer_chips(self):
        keys = {c['key'] for c in O.chips_for(proof('epf')) + O.chips_for(proof())}
        for gone in ('period', 'monthsAveraged', 'totalAccumulated', 'balance', 'address', 'current'):
            self.assertNotIn(gone, keys)

    def test_the_name_words(self):
        for word, state in (('match', 'green'), ('check', 'amber'), ('check_near', 'amber'),
                            ('check_name', 'amber'), ('check_one', 'amber'), ('check_both', 'amber'),
                            ('close', 'amber'), ('mismatch', 'red'), ('no_ref', 'grey'), ('not_read', 'grey')):
            with self.subTest(word):
                self.assertEqual(states(O.chips_for(proof(name_status=word)))['name'], state)

    def test_close_on_the_display_word_wins_over_the_engine_mismatch(self):
        chips = O.chips_for(proof(name_status='mismatch', display_name_status='close'))
        self.assertEqual(states(chips)['name'], 'amber')

    def test_the_ic_no_is_one_key(self):
        self.assertEqual(states(O.chips_for(proof(nric='030303010001', nric_status='mismatch')))['ic_no'], 'red')
        self.assertEqual(states(O.chips_for(proof(nric='030303010001', nric_status='match')))['ic_no'], 'green')
        for verdict in ('unreadable', 'wrong_doc'):
            got = O.chips_for(proof(extra={'vision_fields': {'student_verdict': verdict}}))
            self.assertEqual(states(got)['ic_no'], 'amber')
        self.assertNotIn('ic_no', states(O.chips_for(proof())))

    def test_no_state_worded_key_is_left(self):
        docs = [proof(nric='7', nric_status='mismatch'), proof(extra={'figure_refused': True}),
                proof('epf', extra={'figure_refused': True}),
                proof(extra={'vision_fields': {'student_verdict': 'unreadable'}})]
        for doc in docs:
            for key in states(O.chips_for(doc)):
                self.assertNotIn(key, ('ic_no_mismatch', 'ic_no_unreadable', 'amount_unusable',
                                       'contribution_unusable', 'period', 'balance', 'current'))

    def test_figure_refused_is_the_same_key_amber(self):
        self.assertEqual(states(O.chips_for(proof(extra={'figure_refused': True})))['amount'], 'amber')
        epf = O.chips_for(proof('epf', extra={'figure_refused': True}))
        self.assertEqual(states(epf)['contribution'], 'amber')
        self.assertEqual([c['kind'] for c in epf if c['key'] == 'contribution'], ['fact'])

    def test_likely_genuine_and_genuine_are_hidden(self):
        for auth in ('likely_genuine', 'genuine'):
            self.assertNotIn('type', states(O.chips_for(proof(auth=auth))))
        self.assertEqual(states(O.chips_for(proof(auth='not_salary_slip')))['type'], 'red')

    def test_a_wrong_type_leaves_name_and_ic_no_their_own_colour_and_drops_the_values(self):
        # request #88 Part 1: the Type chip alone carries the problem; a matching Name / IC No stays green
        for doc_type, auth in (('salary_slip', 'not_salary_slip'), ('epf', 'not_epf')):
            chips = O.chips_for(proof(doc_type, auth=auth, nric='030303010001', nric_status='match'))
            got = states(chips)
            self.assertEqual((got['type'], got['name'], got['ic_no']), ('red', 'green', 'green'))
            self.assertEqual([c for c in chips if c['kind'] == 'plain'], [])
            self.assertEqual(O.pill_for(chips), 'problem')   # the Type chip still says it
        mismatch = states(O.chips_for(proof(auth='not_salary_slip', name_status='mismatch',
                                            nric='030303010001', nric_status='mismatch')))
        self.assertEqual((mismatch['name'], mismatch['ic_no']), ('red', 'red'))
        self.assertEqual(states(O.chips_for(proof(auth='not_salary_slip')))['date'], 'green')
        self.assertNotIn('ic_no', states(O.chips_for(proof(auth='not_salary_slip',
                                                            extra={'vision_fields': {'student_verdict': 'wrong_doc'}}))))

    def test_the_support_doc(self):
        read = O.chips_for({'id': 1, 'doc_type': 'income_support_doc',
                            'support_doc_check': {'read_status': 'read', 'amount': '650'}})
        self.assertEqual([(c['key'], c['state'], c['kind']) for c in read],
                         [('evidence', 'green', 'fact'), ('amount', 'grey', 'plain')])
        unread = O.chips_for({'id': 1, 'doc_type': 'income_support_doc',
                              'support_doc_check': {'read_status': 'unread', 'amount': ''}})
        self.assertEqual(states(unread), {'evidence': 'amber'})


class SlipDateTests(SimpleTestCase):
    def _date(self, period, today):
        with mock.patch.object(O, '_slip_today', lambda: today):
            return states(O.chips_for(proof(period=period)))['date']

    def test_the_edges_follow_the_engine_limit(self):
        today = datetime.date(2030, 6, 15)
        self.assertEqual(self._date('06/2030', today), 'green')
        self.assertEqual(self._date('Mac 2030', today), 'green')               # 3 months: still current
        self.assertEqual(self._date('Feb 2030', today), 'amber')               # 4 months: older
        self.assertEqual(self._date('2030-07', today), 'green')                # a future month is current
        self.assertEqual(self._date('Dis 2029', today), 'amber')

    def test_never_red(self):
        today = datetime.date(2030, 6, 15)
        for period in ('Jan 2001', '01/1999', '', 'bulan lepas', '13/2030'):
            with self.subTest(period):
                self.assertEqual(self._date(period, today), 'amber')

    def test_the_reasons(self):
        self.assertEqual(O._slip_date_status('05/2099'), ('verified', 'current'))
        self.assertEqual(O._slip_date_status('Jan 2001'), ('partial', 'older'))
        self.assertEqual(O._slip_date_status(None), ('partial', 'unknown'))

    def test_the_older_words_carry_the_engine_limit(self):
        for lang in ('en', 'ms', 'ta'):
            with self.subTest(lang):
                words = json.loads((LOCALES / f'{lang}.json').read_text(encoding='utf-8'))
                self.assertIn(str(_INCOME_DOC_CURRENT_MONTHS), words['admin']['scholarship']['docsDrawer']['reason']['incomeDateOlder'])

    def test_the_student_add_doc_words_carry_the_engine_limit(self):
        for lang in ('en', 'ms', 'ta'):
            with self.subTest(lang):
                words = json.loads((LOCALES / f'{lang}.json').read_text(encoding='utf-8'))
                line = words['scholarship']['docs']['incomeProofCheck']['action']['addDoc']
                self.assertIn(str(_INCOME_DOC_CURRENT_MONTHS), line)


class StudentIncomeChipTests(SimpleTestCase):
    def test_the_student_sees_the_officer_colours(self):
        for doc in (proof(nric='030303010001', nric_status='mismatch', name_status='check_one'),
                    proof(period='Jan 2001'), proof(auth='not_salary_slip'), proof('epf', auth='suspect')):
            officer = {('icNo' if k == 'ic_no' else k): v for k, v in states(O.chips_for(doc)).items()}
            student = states(c for c in S.chips_for(doc) if c['kind'] == 'fact')
            for key, state in student.items():
                self.assertEqual(state, officer[key], key)

    def test_the_action_table(self):
        def act(doc):
            return {c['key']: c['student_action'] for c in S.chips_for(doc)}
        self.assertEqual(act(proof(name_status='mismatch'))['name'], 'fix_entry')
        self.assertEqual(act(proof(name_status='close'))['name'], 'we_check')
        self.assertEqual(act(proof(nric='7', nric_status='mismatch'))['icNo'], 'fix_entry')
        self.assertEqual(act(proof(nric='7', nric_status='check_both'))['icNo'], 'reupload')
        self.assertEqual(act(proof(auth='not_salary_slip'))['type'], 'reupload')
        wrong = act(proof(auth='not_salary_slip', nric='7', nric_status='match'))   # request #88 Part 1
        self.assertEqual((wrong['name'], wrong['icNo']), ('none', 'none'))
        self.assertEqual(act(proof(period='Jan 2001'))['date'], 'add_doc')
        self.assertEqual(act(proof(period='bulan lepas'))['date'], 'reupload')

    def test_every_amber_or_red_chip_asks_and_every_other_chip_does_not(self):
        docs = [proof(nric='7', nric_status=n, name_status=m, period=p, auth=a)
                for n, m, p, a in (('mismatch', 'close', 'Jan 2001', 'suspect'),
                                   ('match', 'match', '05/2099', None),
                                   ('check_both', 'no_ref', '', 'not_salary_slip'))] + [proof('epf')]
        for doc in docs:
            for c in S.chips_for(doc):
                with self.subTest(c['key'], state=c['state']):
                    if c['state'] in ('amber', 'red'):
                        self.assertIn(c['student_action'], ('reupload', 'fix_entry', 'add_doc', 'we_check'))
                    else:
                        self.assertEqual(c['student_action'], 'none')

    def test_a_wrong_type_leaves_a_matching_name_and_ic_no_green(self):
        # request #88 Part 1: only the Type chip is red; Name and IC No show their own match
        for doc_type, auth in (('salary_slip', 'not_salary_slip'), ('epf', 'not_epf')):
            chips = S.chips_for(proof(doc_type, auth=auth, nric='030303010001', nric_status='match'))
            got = states(chips)
            self.assertEqual((got['type'], got['name'], got['icNo']), ('red', 'green', 'green'))
            self.assertEqual([c for c in chips if c['kind'] == 'plain'], [])

    def test_labels_are_the_field_names_and_the_amount_is_plain(self):
        chips = S.chips_for(proof(auth='suspect', extra={'figure_refused': True}))
        self.assertEqual([c['label'] for c in chips],
                         ['scholarship.docs.incomeProofCheck.' + k for k in ('type', 'name', 'date', 'amount')])
        self.assertEqual(chips[-1]['kind'], 'plain')            # figure_refused is officer only
        self.assertNotIn('note', {c['kind'] for c in chips})    # the Type chip replaces the note


def _sprint2_officer(payload):
    """The officer income chips BEFORE Sprint 3 (name, ic_no, amount read, period read), frozen for the
    dry run."""
    if payload.get('doc_type') not in ('salary_slip', 'epf'):
        return O.chips_for(payload)
    c = payload.get('income_proof_check') or {}
    keys = {p.get('key') for p in c.get('points') or [] if p.get('value')}
    read = {True: 'green', False: 'grey'}
    return [{'key': 'name', 'state': O.STATES[O.fact_status(c.get('name_status'))], 'kind': 'fact'},
            {'key': 'amount', 'state': read['amount' in keys], 'kind': 'fact'},
            {'key': 'period', 'state': read['period' in keys], 'kind': 'fact'}]


class IncomeDryRunTests(TestCase):
    def test_no_band_changes_and_the_slip_chips_that_change_are_counted(self):
        app = make_application()
        create_document(app, 'salary_slip', storage_path='s')
        served = {'name': EARNER, 'nric': '', 'name_status': 'match', 'nric_status': 'no_ref',
                  'points': [{'key': 'amount', 'value': '1500'}, {'key': 'period', 'value': '05/2099'}]}
        with mock.patch.object(ApplicantDocumentSerializer, 'get_income_proof_check', lambda self, obj: served):
            result = chip_dry_run.run_dry(old=_sprint2_officer, allow_sqlite=True)
        self.assertTrue(result['bands_identical'])
        row = result['per_type']['salary_slip']
        # old name/amount/period vs new name/date/amount: date and amount move, name stays green
        self.assertEqual(row['state_changed'], 2)
        self.assertEqual(row['problem_pills'], 0)
