"""Request #90 P2e: ``required_doc_rows``, the Documents panel lists every required document
(key document v1.2, "The Documents panel"). Synthetic data only."""
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.scholarship.serializers_admin.detail_blocks import required_doc_rows
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.tests.test_income_evidence_homes import (
    FATHER_NAME, FATHER_NRIC, IncomeHomesBase, _doc, _str_doc)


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
        create_document(app, 'ic', vision_run_at=timezone.now(), vision_nric='010101-14-1111', vision_name='Read Name')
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
    """Once the route is chosen the gate's own compulsory income slots are served (review round 2)."""

    def _income(self, app):
        return [(r['doc_type'], r.get('member', ''), r['state']) for r in required_doc_rows(app) if r['card'] == 'income']

    def test_str_route_with_nothing_uploaded_serves_missing_str_and_earner_ic(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', 'father'
        income = self._income(app)
        self.assertIn(('str', '', 'missing'), income)
        self.assertIn(('parent_ic', 'father', 'missing'), income)
        self.assertNotIn('income_proof', [i[0] for i in income])

    def test_an_unread_str_is_checking_not_uploaded(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', 'father'
        create_document(app, 'str')
        create_document(app, 'parent_ic', household_member='father')
        income = self._income(app)
        self.assertIn(('str', '', 'checking'), income)
        self.assertIn(('parent_ic', 'father', 'uploaded'), income)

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


GATE = 'apps.scholarship.services.blockers.income_doc_blockers'


def income_rows(app):
    return [(r['doc_type'], r.get('member', ''), r['state']) for r in required_doc_rows(app) if r['card'] == 'income']


class EveryGateCodeIsARowTests(IncomeHomesBase):
    """Review round 3: a code the gate emits that no expected slot names still becomes a row."""

    MOTHER_NAME = 'Kamala A/P Suppiah'
    MOTHER_NRIC = '000101-14-5002'

    def test_the_owners_example_the_mothers_str_with_only_the_fathers_ic(self):
        for route, kw in (('salary', {}), ('str', {'members': (), 'earner': 'father'})):
            with self.subTest(route=route):
                app = self._app(route=route, **kw)
                _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
                _str_doc(app, recipient_name=self.MOTHER_NAME, recipient_nric=self.MOTHER_NRIC)
                income = income_rows(app)
                self.assertIn(('parent_ic', 'mother', 'missing'), income)
                self.assertIn(('parent_ic', 'father', 'uploaded'), income)

    def test_the_familys_own_str_with_the_earners_ic_is_uploaded(self):
        app = self._app(route='str', members=(), earner='father')
        _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
        _str_doc(app, recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC)
        income = income_rows(app)
        self.assertIn(('str', '', 'uploaded'), income)
        self.assertIn(('parent_ic', 'father', 'uploaded'), income)
        self.assertEqual([i for i in income if i[2] != 'uploaded'], [])

    def test_str_needs_recipient_ic_is_a_missing_row_with_its_member(self):
        app = self._app(route='str', members=(), earner='father')
        with mock.patch(GATE, return_value=['str_needs_recipient_ic:mother']):
            self.assertIn(('str_needs_recipient_ic', 'mother', 'missing'), income_rows(app))

    def test_income_document_unreadable_is_a_missing_row(self):
        app = self._app()
        with mock.patch(GATE, return_value=['income_document_unreadable']):
            self.assertIn(('income_document_unreadable', '', 'missing'), income_rows(app))

    def test_a_stranger_str_is_missing_not_uploaded(self):
        app = self._app(route='str', members=(), earner='father')
        create_document(app, 'str')
        with mock.patch(GATE, return_value=['str_not_household']):
            income = income_rows(app)
        self.assertIn(('str', '', 'missing'), income)
        self.assertNotIn(('str', '', 'uploaded'), income)

    def test_s1_a_stranger_str_row_says_why_on_both_routes(self):
        # Review round 4 S1: never "not uploaded yet" while that STR's own row sits below it.
        for route, kw in (('str', {'members': (), 'earner': 'father'}), ('salary', {})):
            with self.subTest(route=route):
                app = self._app(route=route, **kw)
                create_document(app, 'str')
                with mock.patch(GATE, return_value=['str_not_household']):
                    rows = [r for r in required_doc_rows(app, codes=['str_not_household']) if r['doc_type'] == 'str']
                self.assertEqual([(r['state'], r.get('reason')) for r in rows], [('missing', 'not_household')])

    def test_a_str_still_being_checked_is_checking_not_uploaded(self):
        app = self._app(route='str', members=(), earner='father')
        create_document(app, 'str')
        with mock.patch(GATE, return_value=['ic_service_down']):
            income = income_rows(app)
        self.assertIn(('str', '', 'checking'), income)
        self.assertNotIn(('str', '', 'uploaded'), income)

    def test_our_side_still_checking_on_the_salary_route_is_a_neutral_row(self):
        app = self._app()
        with mock.patch(GATE, return_value=['ic_service_down']):
            income = income_rows(app)
        self.assertIn(('income_checking', '', 'checking'), income)
        self.assertNotIn('missing', [i[2] for i in income if i[0] == 'income_checking'])

    def test_an_unapproved_letter_is_a_missing_evidence_row_with_the_reason(self):
        app = self._app()
        with mock.patch(GATE, return_value=['income_doc_unapproved:father']):
            rows = [r for r in required_doc_rows(app) if r['doc_type'] == 'income_evidence']
        self.assertEqual([(r['state'], r.get('reason')) for r in rows], [('missing', 'unapproved')])


class RowsNotServedTests(TestCase):
    def test_a_failure_serves_none_not_an_empty_list(self):
        from apps.scholarship.serializers_admin.detail_blocks import ServesTheDetailBlocks
        app = make_application('shortlisted')
        with mock.patch('apps.scholarship.serializers_admin.detail_blocks.required_doc_rows', side_effect=ValueError('x')):
            self.assertIsNone(ServesTheDetailBlocks().get_required_doc_rows(app))


RED = 'apps.scholarship.services.blockers.document_red_blockers'
UNREAD = 'apps.scholarship.services.blockers.document_unreadable_blockers'


class RefusedCopiesAreMissingTests(IncomeHomesBase):
    """Review round 4 B2: a copy the gate refuses through ``document_red_blockers`` /
    ``document_unreadable_blockers`` is never 'uploaded': its slot is Missing with a reason."""

    def _rows(self, app, doc, code, *, unreadable=False, gate=None):
        target, other = (UNREAD, RED) if unreadable else (RED, UNREAD)
        with mock.patch(target, return_value=[(doc, code)]), mock.patch(other, return_value=[]), \
                mock.patch(GATE, return_value=list(gate or [])):
            return required_doc_rows(app, codes=[code, *(gate or [])])

    def assertRefused(self, rows, doc_type, member, reason):
        mine = [r for r in rows if r['card'] == 'income' and r['doc_type'] == doc_type and r.get('member', '') == member]
        self.assertEqual([(r['state'], r.get('reason')) for r in mine], [('missing', reason)])
        income = [r for r in rows if r['card'] == 'income']
        self.assertLess(sum(r['state'] == 'uploaded' for r in income), len(income))   # never "N of N uploaded"

    def test_an_unreadable_earner_ic(self):
        for route, kw in (('salary', {}), ('str', {'members': (), 'earner': 'father'})):
            with self.subTest(route=route):
                app = self._app(route=route, **kw)
                ic = _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
                self.assertRefused(self._rows(app, ic, 'income_document_unreadable', unreadable=True),
                                   'parent_ic', 'father', 'unreadable')

    def test_an_unreadable_relationship_document(self):
        app = self._app(route='str', members=(), earner='mother')
        bc = _doc(app, 'birth_certificate')
        self.assertRefused(self._rows(app, bc, 'income_document_unreadable', unreadable=True),
                           'birth_certificate', '', 'unreadable')

    def test_each_refused_str_code(self):
        for code, reason in (('str_not_approved', 'not_approved'), ('str_stale:2024', 'stale'), ('str_stale', 'stale'),
                             ('str_not_this_year', 'not_this_year'), ('str_person_mismatch', 'str_wrong')):
            with self.subTest(code=code):
                app = self._app(route='str', members=(), earner='father')
                _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
                str_doc = _str_doc(app, recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC)
                rows = self._rows(app, str_doc, code)
                self.assertRefused(rows, 'str', '', reason)
                self.assertNotIn(('str', 'uploaded'), [(r['doc_type'], r['state']) for r in rows])

    def test_a_refused_str_on_the_salary_route_gets_a_row_of_its_own(self):
        app = self._app()
        str_doc = _str_doc(app, status='Lulus', year='2024')
        self.assertRefused(self._rows(app, str_doc, 'str_stale:2024'), 'str', '', 'stale')

    def test_wrong_person_copies(self):
        cases = (('parent_ic', 'father', 'parent_ic_person_mismatch', ('parent_ic', 'father')),
                 ('salary_slip', 'father', 'salary_slip_person_mismatch', ('income_evidence', 'father')),
                 ('birth_certificate', '', 'birth_cert_person_mismatch', ('birth_certificate', '')),
                 ('guardianship_letter', '', 'guardianship_person_mismatch', ('guardianship_letter', '')))
        for doc_type, member, code, (slot, slot_member) in cases:
            with self.subTest(code=code):
                app = self._app()
                doc = _doc(app, doc_type, member)
                self.assertRefused(self._rows(app, doc, code), slot, slot_member, 'wrong_person')

    def test_a_broken_parent_link(self):
        # The father links by his name in the student's; the mother by her birth certificate (its row too).
        app = self._app()
        ic = _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
        self.assertRefused(self._rows(app, ic, 'parent_name_link_mismatch'), 'parent_ic', 'father', 'link')
        app = self._app(route='str', members=(), earner='mother')
        ic = _doc(app, 'parent_ic', 'mother', name='Kamala A/P Suppiah', nric='000101-14-5002')
        _doc(app, 'birth_certificate')
        rows = self._rows(app, ic, 'parent_link_mismatch')
        self.assertRefused(rows, 'parent_ic', 'mother', 'link')
        self.assertRefused(rows, 'birth_certificate', '', 'link')

    def test_a_code_the_gate_does_not_give_changes_nothing(self):
        app = self._app(route='str', members=(), earner='father')
        ic = _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
        with mock.patch(RED, return_value=[(ic, 'parent_ic_person_mismatch')]), mock.patch(UNREAD, return_value=[]), \
                mock.patch(GATE, return_value=['str_missing']):
            rows = required_doc_rows(app, codes=['str_missing'])
        self.assertIn(('parent_ic', 'father', 'uploaded'), [(r['doc_type'], r.get('member', ''), r['state']) for r in rows])

    def test_an_unknown_refusal_still_turns_the_slot_missing(self):
        app = self._app()
        ic = _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
        self.assertRefused(self._rows(app, ic, 'parent_ic_some_new_red'), 'parent_ic', 'father', 'refused')

    def test_an_untagged_legacy_parent_ic_marks_the_earners_slot(self):
        # #90 integration (P2e should-fix S1): a blank-tagged legacy copy is keyed by the member it can only
        # belong to (implied_single_member: the STR earner), never by '' as a stray row of its own.
        app = self._app(route='str', members=(), earner='father')
        ic = _doc(app, 'parent_ic', '', name=FATHER_NAME, nric=FATHER_NRIC)
        rows = self._rows(app, ic, 'income_document_unreadable', unreadable=True)
        self.assertRefused(rows, 'parent_ic', 'father', 'unreadable')
        self.assertEqual([r for r in rows if r['card'] == 'income' and r['doc_type'] == 'parent_ic' and not r.get('member')], [])

    def test_an_untagged_payslip_on_the_salary_route_stays_unkeyed(self):
        # The salary route has no single member to imply (implied_single_member is ''), so nothing is guessed.
        from apps.scholarship.serializers_admin.detail_blocks import _refused_slot
        app = self._app()
        slip = _doc(app, 'salary_slip', '')
        self.assertEqual(_refused_slot(app, slip), ('income_evidence', ''))
        app = self._app(route='str', members=(), earner='mother')
        for doc_type, slot in (('salary_slip', 'income_evidence'), ('epf', 'epf'), ('parent_ic', 'parent_ic')):
            with self.subTest(doc_type=doc_type):
                self.assertEqual(_refused_slot(app, _doc(app, doc_type, '')), (slot, 'mother'))

    def test_a_real_stale_str_end_to_end(self):
        # No mocks: the gate itself refuses an earlier year's STR; the panel follows it.
        app = self._app(route='str', members=(), earner='father')
        _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
        _str_doc(app, status='Lulus', year='2024', recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC)
        from apps.scholarship.services import consent_blockers
        self.assertIn('str_stale:2024', consent_blockers(app))
        self.assertRefused(required_doc_rows(app), 'str', '', 'stale')


class ChecksUnavailableTests(TestCase):
    """#90 integration (P2e review should-fix S2): the gate's ``checks_unavailable`` (our card check raised)
    is a neutral Checking row, counted, never Missing and never uploaded."""

    def test_a_card_check_fault_is_a_checking_row_not_missing(self):
        app = make_application('shortlisted')
        from apps.scholarship.services import consent_blockers
        with mock.patch('apps.scholarship.services.consent_blockers.live_card_blocks', side_effect=ValueError('x')):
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

