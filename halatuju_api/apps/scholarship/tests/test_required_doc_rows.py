"""Request #90 P2e: ``required_doc_rows``, the Documents panel lists every required document
(key document v1.2, "The Documents panel"). Synthetic data only."""
import itertools
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.scholarship.serializers_admin.detail_blocks import required_doc_rows
from apps.scholarship.services.income_gate import income_card_blockers
from apps.scholarship.tests.factories import APPROVED_INFORMAL_FIELDS, create_document, make_application
from apps.scholarship.tests.test_req90_p2f2d_income_gate import GateBase
from apps.scholarship.tests.test_req90_p2f2c_income_switch import FATHER, FATHER_NRIC, STRANGER, STRANGER_NRIC


def _snapshot(**docs):
    """A frozen requirements copy (what a submitted application reads); ``required_documents`` reads it."""
    base = {'ic': 'required', 'results_slip': 'required', 'offer_letter': 'required', 'income_proof': 'required'}
    return {'captured_at': '2026-12-01T00:00:00+00:00', 'documents': {**base, **docs}, 'questions': {}}


def by_type(rows):
    return {r['doc_type']: (r['card'], r['state']) for r in rows}


class RequiredDocRowsTests(TestCase):
    def test_nothing_uploaded_lists_each_required_document_missing_and_income_waiting(self):
        app = make_application('shortlisted')
        app.income_route = ''
        rows = by_type(required_doc_rows(app))
        self.assertEqual(rows['ic'], ('identity', 'missing'))
        self.assertEqual(rows['results_slip'], ('academic', 'missing'))
        self.assertEqual(rows['offer_letter'], ('pathway', 'missing'))
        self.assertEqual(rows['income_proof'], ('income', 'waiting'))

    def test_an_uploaded_document_is_uploaded(self):
        app = make_application('shortlisted')
        create_document(app, 'ic', vision_run_at=timezone.now(), vision_nric='030303-14-1111', vision_name='Read Name')
        self.assertEqual(by_type(required_doc_rows(app))['ic'], ('identity', 'uploaded'))

    def test_an_ic_our_service_has_not_read_yet_is_checking_not_uploaded(self):
        # Review round 4 S2, no mocks: the gate says ic_service_down for an IC never read.
        app = make_application('shortlisted')
        create_document(app, 'ic')
        self.assertEqual(by_type(required_doc_rows(app))['ic'], ('identity', 'checking'))

    def test_a_replaced_copy_does_not_count(self):
        app = make_application('shortlisted')
        create_document(app, 'ic', superseded_at=timezone.now())
        self.assertEqual(by_type(required_doc_rows(app))['ic'], ('identity', 'missing'))

    def test_a_higher_results_upload_does_not_satisfy_a_required_results_slip(self):
        # The gate judges each required type on its own (required_types.issubset(present)).
        app = make_application('shortlisted')
        create_document(app, 'higher_results')
        self.assertEqual(by_type(required_doc_rows(app))['results_slip'], ('academic', 'missing'))

    def test_a_results_slip_does_not_satisfy_a_required_higher_results_row(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(results_slip='optional', higher_results='required')
        create_document(app, 'results_slip')
        self.assertEqual(by_type(required_doc_rows(app))['higher_results'], ('academic', 'missing'))

    def test_income_is_not_waiting_once_the_route_is_chosen(self):
        app = make_application('shortlisted')
        app.income_route = 'str'
        self.assertNotIn('income_proof', by_type(required_doc_rows(app)))

    def test_rows_come_in_card_order(self):
        app = make_application('shortlisted')
        app.income_route = ''
        cards = [r['card'] for r in required_doc_rows(app)]
        self.assertEqual(cards, ['identity', 'academic', 'pathway', 'income'])


class RequiredDocRowsProgrammeConfigTests(TestCase):
    """The programme's own set decides the rows (make_application alone uses the platform defaults)."""

    def test_a_higher_route_student_has_a_higher_results_row_and_no_results_slip_row(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(results_slip='optional', higher_results='required')
        rows = by_type(required_doc_rows(app))
        self.assertNotIn('results_slip', rows)
        self.assertEqual(rows['higher_results'], ('academic', 'missing'))

    def test_a_required_photo_or_statement_is_a_missing_additional_row(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(photo='required', statement_of_intent='required')
        rows = by_type(required_doc_rows(app))
        self.assertEqual(rows['photo'], ('additional', 'missing'))
        self.assertEqual(rows['statement_of_intent'], ('additional', 'missing'))
        create_document(app, 'photo')
        self.assertEqual(by_type(required_doc_rows(app))['photo'], ('additional', 'uploaded'))

    def test_an_optional_extra_has_no_row(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(photo='optional', water_bill='optional')
        rows = by_type(required_doc_rows(app))
        self.assertNotIn('photo', rows)
        self.assertNotIn('water_bill', rows)

    def test_a_submitted_case_reads_the_frozen_snapshot_not_the_live_catalogue(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(ic='off', photo='required')
        rows = by_type(required_doc_rows(app))
        self.assertNotIn('ic', rows)
        self.assertEqual(rows['photo'], ('additional', 'missing'))

    def test_a_required_water_bill_not_on_file_is_a_missing_income_row(self):
        app = make_application('shortlisted')
        app.income_route = 'str'
        app.requirements_snapshot = _snapshot(water_bill='required')
        self.assertEqual(by_type(required_doc_rows(app))['water_bill'], ('income', 'missing'))
        create_document(app, 'water_bill')
        self.assertEqual(by_type(required_doc_rows(app))['water_bill'], ('income', 'uploaded'))


class RequiredDocRowsIncomeRouteTests(TestCase):
    """Once the question is answered the Income card's own documents are served (#90 Sprint 3 d1b)."""

    def _income(self, app):
        return [(r['doc_type'], r.get('member', ''), r['state']) for r in required_doc_rows(app) if r['card'] == 'income']

    def test_str_route_with_nothing_uploaded_serves_missing_str_and_earner_ic(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', 'father'
        income = self._income(app)
        self.assertIn(('str', '', 'missing'), income)
        self.assertIn(('parent_ic', 'father', 'missing'), income)
        self.assertNotIn('income_proof', [i[0] for i in income])

    def test_str_route_with_no_earner_chosen_serves_income_incomplete(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', ''
        self.assertEqual(self._income(app), [('income_incomplete', '', 'missing')])

    def test_salary_route_with_no_member_serves_income_incomplete(self):
        app = make_application('shortlisted')
        app.income_route, app.income_working_members = 'salary', []
        self.assertEqual(self._income(app), [('income_incomplete', '', 'missing')])

    def test_salary_route_serves_each_members_ic_and_evidence(self):
        app = make_application('shortlisted')
        app.income_route, app.income_working_members = 'salary', ['father']
        income = self._income(app)
        self.assertIn(('parent_ic', 'father', 'missing'), income)
        self.assertIn(('income_evidence', 'father', 'missing'), income)

    def test_a_supporting_document_is_never_a_row(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', 'father'
        create_document(app, 'salary_slip', household_member='father')
        self.assertNotIn('salary_slip', [i[0] for i in self._income(app)])

    def test_income_proof_optional_still_shows_waiting_when_route_not_chosen(self):
        app = make_application('shortlisted')
        app.income_route = ''
        app.requirements_snapshot = _snapshot(income_proof='optional')
        self.assertEqual(by_type(required_doc_rows(app))['income_proof'], ('income', 'waiting'))

    def test_income_proof_off_serves_no_income_rows(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', 'father'
        app.requirements_snapshot = _snapshot(income_proof='off')
        self.assertEqual(self._income(app), [])


class IncomeRowsFollowTheCardTests(GateBase):
    """#90 Sprint 3 d1b: the Income rows are read off the Income card (``income_gate.scored_card``), never off
    the old per-document rule: what the card calls missing, waits for or refuses is that in the panel too."""

    def rows(self, app):
        return {(r['doc_type'], r.get('member', '')): (r['state'], r.get('reason', ''))
                for r in required_doc_rows(app) if r['card'] == 'income'}

    def gate(self, app):
        return income_card_blockers(app)

    def test_a_clean_set_is_uploaded_on_both_routes(self):
        app = self.app(route='str')
        self.ic(app)
        self.str_(app)
        self.assertEqual(self.rows(app), {('str', ''): ('uploaded', ''), ('parent_ic', 'father'): ('uploaded', '')})
        app = self.app()
        self.ic(app)
        self.slip(app)
        self.assertEqual(self.rows(app), {('income_evidence', 'father'): ('uploaded', ''),
                                          ('parent_ic', 'father'): ('uploaded', '')})

    def test_good_payslips_on_an_str_tap_owe_no_str(self):
        # The documents decide the route: the card stands on the payslip, so the panel does not ask for the STR.
        app = self.app(route='str')
        self.ic(app)
        self.slip(app)
        self.assertEqual(self.rows(app), {('income_evidence', 'father'): ('uploaded', ''),
                                          ('parent_ic', 'father'): ('uploaded', '')})

    def test_no_answer_but_good_papers_lists_the_papers(self):
        app = self.app(route='', earner='')
        self.ic(app)
        self.slip(app)
        self.assertNotIn(('income_proof', ''), self.rows(app))
        self.assertEqual(self.rows(app)[('income_evidence', 'father')], ('uploaded', ''))

    def test_a_document_the_card_calls_missing_is_missing(self):
        app = self.app()
        self.slip(app)
        self.assertEqual(self.rows(app)[('parent_ic', 'father')], ('missing', ''))
        app = self.app()
        self.ic(app)
        self.assertEqual(self.rows(app)[('income_evidence', 'father')], ('missing', ''))

    def test_a_document_still_being_read_is_checking(self):
        app = self.app(route='str')
        self.ic(app)
        self.doc(app, 'str', vision_run_at=None)
        self.assertEqual(self.rows(app)[('str', '')], ('checking', ''))
        app = self.app()
        self.doc(app, 'parent_ic', vision_error='vision_client_unavailable')
        self.slip(app)
        self.assertEqual(self.rows(app)[('parent_ic', 'father')], ('checking', ''))
        self.assertEqual(self.rows(self.submitted(app))[('parent_ic', 'father')], ('checking', ''))

    def test_each_refused_str(self):
        year = timezone.localdate().year
        for kw, reason in (({'status': 'Permohonan Diterima'}, 'not_approved'), ({'year': year - 1}, 'stale'),
                           ({'year': year + 1}, 'not_this_year')):
            with self.subTest(reason=reason):
                app = self.app(route='str')
                self.doc(app, 'str', 'father', {'recipient_name': STRANGER, 'recipient_nric': STRANGER_NRIC,
                                                'status': kw.get('status', 'Lulus'), 'year': str(kw.get('year', year))})
                self.assertTrue(self.gate(app))
                self.assertEqual(self.rows(app)[('str', '')], ('missing', reason))

    def test_a_paper_that_is_not_an_str_in_the_str_slot(self):
        app = self.app(route='str')
        self.ic(app)
        self.doc(app, 'str', 'father', {'recipient_name': FATHER, 'recipient_nric': FATHER_NRIC, 'status': 'Lulus',
                                        'year': str(timezone.localdate().year)},
                 more={'authenticity': {'status': 'not_str'}})
        self.assertTrue(self.gate(app))
        self.assertEqual(self.rows(app)[('str', '')], ('missing', 'str_wrong'))

    def test_a_support_letter_nobody_approved(self):
        app = self.app()
        self.ic(app)
        self.doc(app, 'income_support_doc', 'father', {
            'name': FATHER, 'nric': FATHER_NRIC, 'amount': 'RM900', **APPROVED_INFORMAL_FIELDS,
            'approver_name': '', 'has_stamp_or_signature': 'no', 'issuer_header': ''})
        self.assertTrue(self.gate(app))
        self.assertEqual(self.rows(app)[('income_evidence', 'father')], ('missing', 'unapproved'))

    def test_another_persons_card_is_refused(self):
        app = self.app()
        self.ic(app, name=STRANGER, nric=STRANGER_NRIC)
        self.slip(app)
        self.assertTrue(self.gate(app))
        self.assertEqual(self.rows(app)[('parent_ic', 'father')], ('missing', 'wrong_person'))

    def test_a_red_chip_on_a_card_that_is_not_red_is_accepted(self):
        app = self.app()
        self.ic(app)
        self.slip(app, years_ago=3)
        self.assertEqual(self.gate(app), [])
        self.assertEqual(self.rows(app)[('income_evidence', 'father')], ('uploaded', ''))

    def declaration(self, app, *, approved=True, **kw):
        """An approved declaration in the payslip slot, with no amount and no pay month unless given."""
        approval = ({**APPROVED_INFORMAL_FIELDS, 'has_signature': 'yes', 'has_stamp': 'yes'} if approved else
                    dict.fromkeys(('issuer_header', 'approver_name', 'approver_title'), '')
                    | dict.fromkeys(('has_stamp_or_signature', 'has_signature', 'has_stamp'), 'no'))
        more = {'authenticity': {'status': 'suspect', 'doc_seen': 'declaration'}, **kw.pop('more', {})}
        return self.doc(app, 'salary_slip', 'father',
                        {'name': FATHER, 'nric': FATHER_NRIC, **approval, **kw}, more=more)

    def test_a_paper_read_without_an_amount_is_uploaded_though_the_card_is_red(self):
        # Case 845: the paper is there and was read; the card note says it shows no monthly amount.
        for name, build in (('declaration', self.declaration), ('payslip', lambda a: self.slip(a, gross='')),
                            ('old payslip', lambda a: self.slip(a, gross='', years_ago=3))):
            with self.subTest(paper=name):
                app = self.app()
                self.ic(app)
                build(app)
                self.assertEqual(self.gate(app), ['income_unverifiable'])
                self.assertEqual(self.rows(app), {('parent_ic', 'father'): ('uploaded', ''),
                                                  ('income_evidence', 'father'): ('uploaded', '')})

    def test_a_declaration_the_reader_stored_as_a_wrong_document_is_uploaded(self):
        app = self.app()
        self.ic(app)
        self.declaration(app, more={'student_verdict': 'wrong_doc'})
        self.assertTrue(self.gate(app))
        self.assertEqual(self.rows(app)[('income_evidence', 'father')], ('uploaded', ''))

    def test_a_declaration_never_has_a_missing_row_for_its_date(self):
        # Its amount is shown, and another person's card makes the Income card red: only that card is refused.
        app = self.app()
        self.ic(app, name=STRANGER, nric=STRANGER_NRIC)
        self.declaration(app, gross_income='RM900')
        self.assertTrue(self.gate(app))
        self.assertEqual(self.rows(app), {('parent_ic', 'father'): ('missing', 'wrong_person'),
                                          ('income_evidence', 'father'): ('uploaded', '')})

    def test_an_income_paper_nobody_could_read_is_missing_unreadable(self):
        for name, build in (
                ('payslip', lambda a: self.slip(a, gross='', more={'student_verdict': 'unreadable'})),
                ('declaration', lambda a: self.declaration(a, more={'student_verdict': 'unreadable'}))):
            with self.subTest(paper=name):
                app = self.app()
                self.ic(app)
                build(app)
                self.assertTrue(self.gate(app))
                self.assertEqual(self.rows(app)[('income_evidence', 'father')][0], 'missing')

    def test_with_two_earners_the_rows_follow_the_one_the_card_follows(self):
        mother, mother_nric = 'KAVITHA A/P RAMAN', '030303-10-4444'
        # Both parents work; the father's papers are good, the mother's IC was never uploaded. The card stands on
        # the father, so the panel lists the father's papers only.
        app = self.app(members=('father', 'mother'), occupation='')
        self.ic(app)
        self.slip(app)
        self.slip(app, 'mother', mother, mother_nric)
        self.assertEqual(self.gate(app), [])
        self.assertEqual(self.rows(app), {('parent_ic', 'father'): ('uploaded', ''),
                                          ('income_evidence', 'father'): ('uploaded', '')})
        # The father is over the line, so the card follows the mother: her missing IC is a missing row, her
        # payslip is uploaded, and the father's rows are not listed.
        app = self.app(members=('father', 'mother'), occupation='')
        self.ic(app)
        self.slip(app, gross='RM9,000')
        self.slip(app, 'mother', mother, mother_nric)
        self.assertTrue(self.gate(app))
        rows = self.rows(app)
        self.assertEqual(rows[('parent_ic', 'mother')], ('missing', ''))
        self.assertEqual(rows[('income_evidence', 'mother')], ('uploaded', ''))
        self.assertNotIn(('parent_ic', 'father'), rows)
        self.assertNotIn(('income_evidence', 'father'), rows)

    def test_a_declaration_nobody_approved_is_still_missing(self):
        app = self.app()
        self.ic(app)
        self.declaration(app, approved=False)
        self.assertTrue(self.gate(app))
        self.assertEqual(self.rows(app)[('income_evidence', 'father')], ('missing', 'unapproved'))

    def test_an_informal_letter_with_its_amount_is_unchanged(self):
        # Case 608's shape: Probable, nothing missing, and the note's words do not change.
        from apps.scholarship.card_notes import NO_AMOUNT, SHOW_AMOUNT, card_notes
        app = self.app()
        self.ic(app)
        self.letter(app)
        fact = self.assertCard(app, 'probable')
        self.assertEqual(self.gate(app), [])
        self.assertEqual(self.rows(app), {('parent_ic', 'father'): ('uploaded', ''),
                                          ('income_evidence', 'father'): ('uploaded', '')})
        note = next(n for n in card_notes(app, [fact], with_income=True) if n['card'] == 'income')
        self.assertNotIn(NO_AMOUNT, [i['reason'] for i in note['found']])
        self.assertNotIn(SHOW_AMOUNT, [n['action'] for n in note['needed']])

    def test_the_drawer_never_says_an_approved_declaration_was_flagged(self):
        # 'suspect' ("its genuineness check flagged it") is for a formal payslip family only.
        from apps.scholarship.income_shown import income_shown
        for approved, reasons in ((True, []), (False, ['approval_no_header_approver'])):
            with self.subTest(approved=approved):
                app = self.app()
                self.declaration(app, approved=approved)
                self.assertEqual([u.reason for u in income_shown(app, 'father').unusable], reasons)

    def test_over_the_limit_refuses_no_document(self):
        app = self.app()
        self.ic(app)
        self.slip(app, gross='RM9,000')
        self.assertEqual(self.gate(app), ['income_rule_not_met'])
        self.assertEqual({s for s, _r in self.rows(app).values()}, {'uploaded'})

    def test_the_panel_never_reads_all_uploaded_while_the_card_is_unverifiable(self):
        # The one exception is a paper read without an amount (above): no document is missing there.
        builds = {
            'nothing': lambda a: None, 'ic': lambda a: self.ic(a), 'slip': lambda a: self.slip(a),
            'xic+slip': lambda a: (self.ic(a, name=STRANGER, nric=STRANGER_NRIC), self.slip(a)),
            'ic+xslip': lambda a: (self.ic(a), self.slip(a, name=STRANGER, nric=STRANGER_NRIC)),
            'ic+slip': lambda a: (self.ic(a), self.slip(a)), 'ic+letter': lambda a: (self.ic(a), self.letter(a)),
            'ic+str': lambda a: (self.ic(a), self.str_(a)), 'ic+bad str': lambda a: (self.ic(a), self.str_(a, status='Ditolak')),
            'str': lambda a: self.str_(a),
        }
        for (name, build), route, sent in itertools.product(builds.items(), ('salary', 'str'), (False, True)):
            with self.subTest(papers=name, route=route, submitted=sent):
                app = self.app(route=route)
                build(app)
                if sent:
                    self.submitted(app)
                band, rows = self.fact(app)['band'], self.rows(app)
                held = [k for k, (state, _r) in rows.items() if state != 'uploaded']
                if band == 'unverifiable':
                    self.assertTrue(held, rows)
                if band == 'certain':
                    self.assertEqual(held, [])

    def test_a_fault_of_ours_is_a_checking_row_and_keeps_the_panel(self):
        app = self.submitted(self.app())
        with mock.patch('apps.scholarship.card_chips_income.income_card_input', side_effect=ValueError('x')), \
                self.assertLogs('apps.scholarship.services', 'ERROR'):
            self.assertEqual(self.rows(app), {('income_checking', ''): ('checking', '')})


class RowsNotServedTests(TestCase):
    def test_a_failure_serves_none_not_an_empty_list(self):
        from apps.scholarship.serializers_admin.detail_blocks import ServesTheDetailBlocks
        app = make_application('shortlisted')
        with mock.patch('apps.scholarship.serializers_admin.detail_blocks.required_doc_rows', side_effect=ValueError('x')):
            self.assertIsNone(ServesTheDetailBlocks().get_required_doc_rows(app))


class ChecksUnavailableTests(TestCase):
    """#90 integration (P2e review should-fix S2): the gate's ``checks_unavailable`` (our card check raised)
    is a neutral Checking row, counted, never Missing and never uploaded."""

    def test_a_card_check_fault_is_a_checking_row_not_missing(self):
        app = make_application('shortlisted')
        from apps.scholarship.services import consent_blockers
        with mock.patch('apps.scholarship.services.document_gate.live_card_blocks', side_effect=ValueError('x')):
            codes = consent_blockers(app)
            self.assertIn('checks_unavailable', codes)
            rows = required_doc_rows(app, codes=codes)
        mine = [r for r in rows if r['doc_type'] == 'checks_unavailable']
        self.assertEqual(mine, [{'card': 'identity', 'doc_type': 'checks_unavailable', 'state': 'checking'}])

    def test_no_fault_no_row(self):
        app = make_application('shortlisted')
        self.assertNotIn('checks_unavailable', [r['doc_type'] for r in required_doc_rows(app, codes=[])])


class OwnIcCheckingTests(TestCase):
    """Review round 4 S2: our IC read service down is a neutral row, counted, never uploaded."""

    IDENT = 'apps.scholarship.services.blockers.ic_identity_blockers'

    def test_our_ic_read_down_is_checking(self):
        app = make_application('shortlisted')
        create_document(app, 'ic')
        with mock.patch(self.IDENT, return_value=['ic_service_down']):
            self.assertEqual(by_type(required_doc_rows(app, codes=['ic_service_down']))['ic'], ('identity', 'checking'))

    def test_the_income_sides_try_later_alone_leaves_the_ic_uploaded(self):
        app = make_application('shortlisted')
        create_document(app, 'ic')
        with mock.patch(self.IDENT, return_value=[]):
            self.assertEqual(by_type(required_doc_rows(app, codes=['ic_service_down']))['ic'], ('identity', 'uploaded'))

    def test_an_ic_not_required_but_being_read_still_has_a_checking_row(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(ic='off')
        create_document(app, 'ic')
        with mock.patch(self.IDENT, return_value=['ic_service_down']):
            self.assertEqual(by_type(required_doc_rows(app, codes=['ic_service_down']))['ic'], ('identity', 'checking'))


class CardHeldSlotsTests(TestCase):
    """Review round 4 S4: every empty slot a red card holds has a row, even one the programme does not
    list as required (a post-SPM-only gift's higher results, ``card_chips.results_documents_read``)."""

    POST_SPM = 'apps.scholarship.card_chips.post_spm_only'
    CONSENT = 'apps.scholarship.services.consent_blockers.consent_blockers'

    def test_the_gap_exists_a_post_spm_only_gift_holds_the_higher_results_it_does_not_require(self):
        from apps.scholarship.services.consent_blockers import consent_blocking_slots
        app = make_application('shortlisted')
        with mock.patch(self.POST_SPM, return_value=True), mock.patch(self.CONSENT, return_value=['academic_unverifiable']):
            _slots, missing = consent_blocking_slots(app)
            rows = by_type(required_doc_rows(app))
        self.assertIn(('higher_results', None), missing)
        self.assertEqual(rows['higher_results'], ('academic', 'missing'))
        self.assertEqual(rows['results_slip'], ('academic', 'missing'))

    def test_no_red_card_no_extra_row(self):
        app = make_application('shortlisted')
        with mock.patch(self.POST_SPM, return_value=True):
            self.assertNotIn('higher_results', by_type(required_doc_rows(app, codes=[])))

    def test_every_slot_a_red_card_holds_empty_has_a_row(self):
        # Parity with the gate's own `missing` set, for each card code, with nothing uploaded and even
        # with the card's document not required (the gate then holds the card's own default).
        from apps.scholarship.services.consent_blockers import _CARD_BLOCK_DOC_TYPES, consent_blocking_slots
        for code in sorted(_CARD_BLOCK_DOC_TYPES):
            for snap in (None, _snapshot(ic='off', results_slip='off', offer_letter='off')):
                with self.subTest(code=code, snapshot=bool(snap)):
                    app = make_application('shortlisted')
                    if snap:
                        app.requirements_snapshot = snap
                    with mock.patch(self.POST_SPM, return_value=True), mock.patch(self.CONSENT, return_value=[code]):
                        _slots, missing = consent_blocking_slots(app)
                        rows = required_doc_rows(app)
                    named = {r['doc_type'] for r in rows if r['state'] == 'missing'}
                    for doc_type, _member in missing:
                        self.assertIn(doc_type, named)

