"""Request #90 P2f1: the key document v1.2 income chips, SHADOW ONLY (nothing live calls them).

Key document: halatuju_api/docs/card-points-system.html v1.2, lines 74-130, 412-581 and 656-706. Every value
here is invented (no real name, IC number or document text). "Today" is fixed with ``mock.patch``.
"""
import datetime
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import doc_chips as D
from apps.scholarship import doc_chips_identity as I
from apps.scholarship import doc_chips_relationship as R

NRIC = '030303-14-0201'          # invented
OTHER_NRIC = '700101-14-5000'    # invented
TODAY = datetime.date(2026, 6, 15)


def _today():
    return mock.patch('apps.scholarship.doc_chips._slip_today', return_value=TODAY)


def slip(period='Mar 2026', **check):
    c = {'name_status': 'match', 'nric': NRIC, 'nric_status': 'match',
         'points': [{'key': 'period', 'value': period}, {'key': 'amount', 'value': 'RM1,000'}]}
    c.update(check)
    return {'doc_type': 'salary_slip', 'income_proof_check': c}


class DateRowTests(SimpleTestCase):
    """Payslip / EPF Date: green up to 3 months, amber 4-12, red after 12 (table test)."""

    def test_date_ages_3_4_12_13(self):
        table = (('Mar 2026', ('date', 'verified', 'current', False)),    # 3 months
                 ('Feb 2026', ('date', 'partial', 'older', False)),       # 4 months
                 ('Jun 2025', ('date', 'partial', 'older', False)),       # 12 months
                 ('May 2025', ('date', 'not', 'stale', False)))         # 13 months
        with _today():
            for period, want in table:
                with self.subTest(period=period):
                    self.assertEqual(D.v11_income_proof_rows(slip(period))[-1], want)

    def test_slip_rows_literal(self):
        with _today():
            self.assertEqual(D.v11_income_proof_rows(slip()), [
                ('name', 'verified', 'match', False), ('ic_no', 'verified', 'match', False),
                ('date', 'verified', 'current', False)])

    def test_no_date_shown_is_amber(self):
        with _today():
            self.assertEqual(D.v11_income_proof_rows(slip(''))[-1], ('date', 'partial', 'unknown', False))

    def test_epf_statement_date_is_aged_too(self):
        doc = {'doc_type': 'epf', 'income_proof_check': {
            'name_status': 'match', 'nric': NRIC, 'nric_status': 'match',
            'points': [{'key': 'statementDate', 'value': '12/03/2025'}]}}
        with _today():
            self.assertEqual(D.v11_income_proof_rows(doc), [
                ('name', 'verified', 'match', False), ('ic_no', 'verified', 'match', False),
                ('date', 'not', 'stale', False)])

    def test_no_ic_printed_is_grey_not_printed(self):
        with _today():
            self.assertEqual(D.v11_income_proof_rows(slip(nric='', nric_status='no_ref'))[1],
                             ('ic_no', 'unknown', 'not_printed', False))

    def test_unreadable_slip_ic_no_stays_amber(self):
        doc = dict(slip(nric=''), vision_fields={'student_verdict': 'unreadable'})
        with _today():
            self.assertEqual(D.v11_income_proof_rows(doc)[1], ('ic_no', 'partial', 'unreadable', False))

    def test_wrong_type_caps_name_and_ic_not_date(self):
        doc = dict(slip(), authenticity={'status': 'not_salary_slip'})
        with _today():
            self.assertEqual(D.v11_income_proof_rows(doc), [
                ('type', 'not', 'not_salary_slip', False), ('name', 'not', 'not_salary_slip', True),
                ('ic_no', 'not', 'not_salary_slip', True), ('date', 'verified', 'current', False)])

    def test_live_date_rule_unchanged_never_red(self):
        with _today():
            self.assertEqual(D._slip_date_status('May 2025'), ('partial', 'older'))
            self.assertEqual([c['key'] for c in D.fact_chips(slip('May 2025'))],
                             ['name', 'ic_no', 'date', 'amount'])
            self.assertEqual(D.fact_chips(slip('May 2025'))[2]['state'], 'amber')


def str_doc(**check):
    c = {'name_status': 'match', 'nric': NRIC, 'nric_status': 'match', 'current_status': 'current'}
    c.update(check)
    return {'doc_type': 'str', 'str_check': c}


class StrTests(SimpleTestCase):
    def test_current_literal(self):
        self.assertEqual(D.v11_str_rows(str_doc()), [
            ('recipient', 'verified', 'match', False), ('ic_no', 'verified', 'match', False),
            ('status', 'verified', 'current', False), ('current', 'verified', 'current', False)])

    def test_old_year_is_red(self):
        self.assertEqual(D.v11_str_rows(str_doc(current_status='stale'))[2:], [
            ('status', 'unknown', 'stale', False), ('current', 'not', 'stale', False)])

    def test_year_not_printed_is_amber(self):
        self.assertEqual(D.v11_str_rows(str_doc(current_status='unconfirmed'))[2:], [
            ('status', 'verified', 'unconfirmed', False), ('current', 'partial', 'unconfirmed', False)])

    def test_status_unreadable_is_red_year_amber(self):
        self.assertEqual(D.v11_str_rows(str_doc(current_status='unreadable'))[2:], [
            ('status', 'not', 'unreadable', False), ('current', 'partial', 'unreadable', False)])

    def test_no_ic_printed_is_grey(self):
        self.assertEqual(D.v11_str_rows(str_doc(nric=''))[1], ('ic_no', 'unknown', 'not_printed', False))

    def test_live_str_unchanged(self):
        chips = D.fact_chips(str_doc(current_status='stale'))
        self.assertEqual([(c['key'], c['state']) for c in chips],
                         [('recipient', 'green'), ('ic_no', 'green'), ('status', 'grey'), ('current', 'amber')])


def support(**check):
    c = {'name': 'TEST EARNER ONE', 'amount': 'RM800', 'kind': 'employer_letter', 'read_status': 'read'}
    c.update(check)
    return {'doc_type': 'income_support_doc', 'support_doc_check': c, 'vision_fields': {'nric': NRIC}}


class SupportDocTests(SimpleTestCase):
    def test_read_letter_literal(self):
        self.assertEqual(D.v11_support_doc_rows(support()), [
            ('type', 'unknown', 'not_compared', False), ('name', 'unknown', 'not_compared', False),
            ('ic_no', 'unknown', 'not_compared', False)])

    def test_unread_is_all_red(self):
        self.assertEqual(D.v11_support_doc_rows(support(read_status='unread')), [
            ('type', 'not', 'unreadable', False), ('name', 'not', 'unreadable', False),
            ('ic_no', 'not', 'unreadable', False)])

    def test_no_name_red_no_ic_grey(self):
        doc = dict(support(name=''), vision_fields={})
        self.assertEqual(D.v11_support_doc_rows(doc)[1:], [
            ('name', 'not', 'unreadable', False), ('ic_no', 'unknown', 'not_printed', False)])

    def test_live_evidence_chip_unchanged(self):
        self.assertEqual([(c['key'], c['state']) for c in D.fact_chips(support())],
                         [('evidence', 'green'), ('amount', 'grey')])


class WithinLimitTests(SimpleTestCase):
    def _row(self, items, limit=5000):
        out = D.v11_within_limit(items, limit)
        return out['row'], out['over_limit']

    def test_under_and_on_the_line_are_green(self):
        self.assertEqual(self._row([{'amount': 3000, 'state': 'read'}, {'amount': 2000, 'state': 'read'}]),
                         (('withinLimit', 'verified', 'ok', False), False))

    def test_over_sets_the_flag(self):
        self.assertEqual(self._row([{'amount': 5001, 'state': 'read'}]),
                         (('withinLimit', 'not', 'over_limit', False), True))

    def test_unreadable_amount_is_red(self):
        self.assertEqual(self._row([{'amount': 1000, 'state': 'read'}, {'amount': None, 'state': 'unreadable'}]),
                         (('withinLimit', 'not', 'unreadable', False), False))

    def test_unsure_worst_under_is_amber(self):
        self.assertEqual(self._row([{'amount': 3000, 'state': 'unsure', 'worst': 4000}]),
                         (('withinLimit', 'partial', 'uncertain', False), False))

    def test_unsure_worst_over_is_red(self):
        self.assertEqual(self._row([{'amount': 3000, 'state': 'unsure', 'worst': 6000}]),
                         (('withinLimit', 'not', 'uncertain', False), False))

    def test_no_limit_is_grey(self):
        self.assertEqual(self._row([{'amount': 1, 'state': 'read'}], limit=None),
                         (('withinLimit', 'unknown', 'not_compared', False), False))


def parent(member='mother', **check):
    c = {'readable': True, 'nric': OTHER_NRIC, 'member': member, 'name_status': 'unknown',
         'proof_kind': 'str', 'proof_name_status': 'match', 'proof_nric_status': 'match'}
    c.update(check)
    return {'doc_type': 'parent_ic', 'income_ic_check': c}, c


class EarnerIcTests(SimpleTestCase):
    def test_match_literal(self):
        doc, c = parent()
        self.assertEqual(I.v11_parent_ic_rows(doc, c, officer=True), [
            ('name', 'verified', 'match', False), ('ic_no', 'verified', 'match', False)])

    def test_grey_before_the_income_document(self):
        doc, c = parent(proof_kind='', proof_name_status='no_ref', proof_nric_status='no_ref')
        self.assertEqual(I.v11_parent_ic_rows(doc, c), [
            ('name', 'unknown', 'no_ref', False), ('ic_no', 'unknown', 'no_ref', False)])

    def test_unreadable_card_is_red(self):
        doc, c = parent(readable=False)
        self.assertEqual(I.v11_parent_ic_rows(doc, c), [
            ('name', 'not', 'not_readable', False), ('ic_no', 'not', 'not_readable', False)])

    def test_no_number_read_is_red(self):
        doc, c = parent(nric='')
        self.assertEqual(I.v11_parent_ic_rows(doc, c)[1], ('ic_no', 'not', 'not_readable', False))

    def test_no_ic_on_income_document_is_grey_not_printed(self):
        doc, c = parent(proof_kind='salary_slip', proof_nric_status='no_ref')
        self.assertEqual(I.v11_parent_ic_rows(doc, c)[1], ('ic_no', 'unknown', 'not_printed', False))

    def test_mismatch_red_even_where_display_softens_it(self):
        doc, c = parent(proof_name_status='mismatch', display_proof_name_status='no_ref')
        self.assertEqual(I.v11_parent_ic_rows(doc, c)[0], ('name', 'not', 'mismatch', False))
        # live unchanged: the display word still wins there
        self.assertEqual(I.parent_ic_rows(doc, c)[0], ('name', 'unknown', 'no_ref', False))

    def test_wrong_card_stays_amber(self):
        doc, c = parent(wrong_card=True)
        self.assertEqual(I.v11_parent_ic_rows(doc, c), [
            ('name', 'partial', 'wrong_card', False), ('ic_no', 'partial', 'wrong_card', False)])

    def test_name_link_rows(self):
        table = (('father', 'match', ('relationship', 'verified', 'match', False)),
                 ('father', 'mismatch', ('relationship', 'not', 'mismatch', False)),
                 ('brother', 'mismatch', ('relationship', 'partial', 'mismatch', False)),
                 ('sister', 'pending', ('relationship', 'unknown', 'pending', False)))
        for member, ns, want in table:
            with self.subTest(member=member, ns=ns):
                doc, c = parent(member, name_status=ns)
                self.assertEqual(I.v11_parent_ic_rows(doc, c, officer=True)[-1], want)

    def test_live_unreadable_stays_amber(self):
        doc, c = parent(readable=False)
        self.assertEqual(I.parent_ic_rows(doc, c)[0], ('name', 'partial', 'not_readable', False))


class RelationshipBandTests(SimpleTestCase):
    def test_band_table(self):
        table = ((0, ('verified', 'match')), (1, ('verified', 'match')), (2, ('verified', 'close')),
                 (3, ('verified', 'close')), (4, ('partial', 'uncertain')), (5, ('partial', 'uncertain')),
                 (6, ('not', 'cannot_verify')), (9, ('not', 'cannot_verify')))
        for points, want in table:
            with self.subTest(points=points):
                self.assertEqual(R.v12_band(points), want)

    def test_side_points(self):
        self.assertEqual(R.v12_side_points('match'), (0, [('name', 'verified'), ('ic_no', 'verified')]))
        self.assertEqual(R.v12_side_points('check_name')[0], 3)
        self.assertEqual(R.v12_side_points('check_near', ic_printed=False), (2, [('name', 'partial')]))
        self.assertEqual(R.v12_side_points('mismatch', ic_printed=False)[0], 6)
        self.assertEqual(R.v12_side_points('no_ref'), (None, []))


def bc(**check):
    c = {'child_status': 'match', 'mother_status': 'match', 'mother_nric': OTHER_NRIC, 'unreadable': False}
    c.update(check)
    return {'doc_type': 'birth_certificate', 'bc_check': c}, c


class BirthCertificateTests(SimpleTestCase):
    def test_the_key_document_example_green_with_note(self):
        _, c = bc(child_status='check_name')
        self.assertEqual(R.v12_bc_relationship(c, 'mother'), {
            'row': ('relationship', 'verified', 'close', False), 'points': 3,
            'note': "Child name differs from the student's IC; IC No matches exactly."})

    def test_name_amber_ic_red_is_amber(self):
        _, c = bc(mother_status='check')
        self.assertEqual(R.v12_bc_relationship(c, 'mother')['row'], ('relationship', 'partial', 'uncertain', False))

    def test_no_mother_ic_printed_name_weight_2(self):
        _, c = bc(mother_status='check_near', mother_nric='')
        self.assertEqual(R.v12_bc_relationship(c, 'mother')['points'], 2)

    def test_no_father_named_is_red(self):
        _, c = bc()
        self.assertEqual(R.v12_bc_relationship(c, 'father')['row'], ('relationship', 'not', 'no_father', False))

    def test_rows_unreadable_all_red(self):
        doc, c = bc(unreadable=True)
        self.assertEqual(R.v11_bc_rows(doc, c, earner='mother'), [
            ('child', 'not', 'unreadable', False), ('mother', 'not', 'unreadable', False),
            ('father', 'not', 'unreadable', False), ('relationship', 'not', 'unreadable', False)])

    def test_rows_literal(self):
        doc, c = bc()
        self.assertEqual(R.v11_bc_rows(doc, c, earner='mother'), [
            ('child', 'verified', 'match', False), ('mother', 'verified', 'match', False),
            ('father', 'unknown', 'no_father', False), ('relationship', 'verified', 'match', False)])

    def test_live_unreadable_unchanged_amber(self):
        doc, c = bc(unreadable=True)
        self.assertEqual(R.bc_rows(doc, c)[0], ('child', 'partial', 'unreadable', False))


class GuardianshipTests(SimpleTestCase):
    def test_rows_literal_new_type_row(self):
        c = {'guardian_status': 'match', 'guardian_nric': OTHER_NRIC, 'ward_status': 'match', 'unreadable': False}
        self.assertEqual(R.v11_guardianship_rows({'doc_type': 'guardianship_letter'}, c), [
            ('type', 'unknown', 'not_compared', False), ('guardian', 'verified', 'match', False),
            ('ward', 'verified', 'match', False), ('relationship', 'verified', 'match', False)])

    def test_unreadable_all_red(self):
        c = {'unreadable': True}
        self.assertEqual(R.v11_guardianship_rows({'doc_type': 'guardianship_letter'}, c), [
            ('type', 'not', 'unreadable', False), ('guardian', 'not', 'unreadable', False),
            ('ward', 'not', 'unreadable', False), ('relationship', 'not', 'unreadable', False)])

    def test_live_has_no_type_row(self):
        c = {'guardian_status': 'match', 'ward_status': 'match'}
        self.assertEqual([r[0] for r in R.guardianship_rows({}, c)], ['guardian', 'ward'])


class BestPaperTests(SimpleTestCase):
    def test_the_better_paper_wins(self):
        a = [('child', 'verified', 'match', False), ('relationship', 'partial', 'uncertain', False)]
        b = [('relationship', 'verified', 'close', False)]
        self.assertEqual(R.v11_best_relationship([a, b]), ('relationship', 'verified', 'close', False))

    def test_no_paper_is_red(self):
        self.assertEqual(R.v11_best_relationship([]), ('relationship', 'not', 'not_found', False))
