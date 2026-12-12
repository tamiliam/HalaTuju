"""Request #90 P2f1: the key document v1.2 income chips, SHADOW ONLY (nothing live calls them).

Key document: halatuju_api/docs/card-points-system.html v1.2, lines 74-130, 412-581 and 656-706. Every value
here is invented (no real name, IC number or document text). "Today" is fixed with ``mock.patch``.
"""
import datetime
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import doc_chips as D
from apps.scholarship import doc_chips_identity as I
from apps.scholarship import doc_chips_income as V      # the v1.2 income rows (moved out of doc_chips)
from apps.scholarship import doc_chips_relationship as R

NRIC = '030303-14-0201'          # invented
OTHER_NRIC = '000101-14-5000'    # invented (an agreed fake birth date, TD-843)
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
                    self.assertEqual(V.v11_income_proof_rows(slip(period))[-1], want)

    def test_slip_rows_literal(self):
        with _today():
            self.assertEqual(V.v11_income_proof_rows(slip()), [
                ('name', 'verified', 'match', False), ('ic_no', 'verified', 'match', False),
                ('date', 'verified', 'current', False)])

    def test_no_date_shown_is_amber(self):
        with _today():
            self.assertEqual(V.v11_income_proof_rows(slip(''))[-1], ('date', 'partial', 'unknown', False))

    def test_epf_statement_date_is_aged_too(self):
        doc = {'doc_type': 'epf', 'income_proof_check': {
            'name_status': 'match', 'nric': NRIC, 'nric_status': 'match',
            'points': [{'key': 'statementDate', 'value': '12/03/2025'}]}}
        with _today():
            self.assertEqual(V.v11_income_proof_rows(doc), [
                ('name', 'verified', 'match', False), ('ic_no', 'verified', 'match', False),
                ('date', 'not', 'stale', False)])

    def test_no_ic_printed_is_grey_not_printed(self):
        with _today():
            self.assertEqual(V.v11_income_proof_rows(slip(nric='', nric_status='no_ref'))[1],
                             ('ic_no', 'unknown', 'not_printed', False))

    def test_unreadable_slip_ic_no_stays_amber(self):
        doc = dict(slip(nric=''), vision_fields={'student_verdict': 'unreadable'})
        with _today():
            self.assertEqual(V.v11_income_proof_rows(doc)[1], ('ic_no', 'partial', 'unreadable', False))

    def test_wrong_type_does_not_cap_name_ic_or_date_r1_s5(self):
        """Review r1 S5 (replaces the r0 literal that capped Name and IC No): the key document is silent, so
        the v1.2 rows follow the live request #88 rule: the red Type alone carries the problem."""
        doc = dict(slip(), authenticity={'status': 'not_salary_slip'})
        with _today():
            self.assertEqual(V.v11_income_proof_rows(doc), [
                ('type', 'not', 'not_salary_slip', False), ('name', 'verified', 'match', False),
                ('ic_no', 'verified', 'match', False), ('date', 'verified', 'current', False)])

    def test_raw_mismatch_beats_a_softer_display_word_r1_s6(self):
        doc = slip(name_status='mismatch', display_name_status='close',
                   nric_status='mismatch', display_nric_status='close')
        with _today():
            self.assertEqual(V.v11_income_proof_rows(doc)[:2], [
                ('name', 'not', 'mismatch', False), ('ic_no', 'not', 'mismatch', False)])
            # live unchanged: the display word still sets today's chip
            self.assertEqual(D.fact_chips(doc)[0]['state'], 'amber')

    def test_epf_year_only_date_r1_s7(self):
        table = (('2024', ('date', 'not', 'stale', False)),          # 2 years before 2026: red
                 ('2023', ('date', 'not', 'stale', False)),
                 ('2025', ('date', 'partial', 'unknown', False)),     # may be under 12 months: amber
                 ('2026', ('date', 'partial', 'unknown', False)),
                 ('2027', ('date', 'partial', 'future', False)))
        for value, want in table:
            doc = {'doc_type': 'epf', 'income_proof_check': {
                'name_status': 'match', 'nric': NRIC, 'nric_status': 'match',
                'points': [{'key': 'statementDate', 'value': value}]}}
            with self.subTest(value=value), _today():
                self.assertEqual(V.v11_income_proof_rows(doc)[-1], want)

    def test_future_period_with_no_upload_date_is_amber_r1_s8(self):
        with _today():
            self.assertEqual(V.v11_income_proof_rows(slip('Jul 2026'))[-1], ('date', 'partial', 'future', False))
            self.assertEqual(V.v11_income_proof_rows(slip('Dec 2026'))[-1], ('date', 'partial', 'future', False))
            self.assertEqual(V.v11_income_proof_rows(slip('Jun 2026'))[-1], ('date', 'verified', 'current', False))

    def test_live_date_rule_unchanged_never_red(self):
        with _today():
            self.assertEqual(D._slip_date_status('May 2025'), ('partial', 'older'))
            self.assertEqual([c['key'] for c in D.fact_chips(slip('May 2025'))],
                             ['name', 'ic_no', 'date', 'amount'])
            self.assertEqual(D.fact_chips(slip('May 2025'))[2]['state'], 'amber')


READ = {'student_verdict': 'ok', 'fields': {'period': 'Mar 2026'}}     # a slip that WAS read (invented)


class SlipReviewR2Tests(SimpleTestCase):
    """Review r2 S-D (the raw mismatch rule) and S-F (IC No when no number was read)."""

    def test_clean_name_rescue_stays_green_r2_s_d(self):
        doc = slip(name_status='mismatch', display_name_status='match',
                   nric_status='mismatch', display_nric_status='match')
        with _today():
            self.assertEqual(V.v11_income_proof_rows(doc)[:2], [
                ('name', 'verified', 'match', False), ('ic_no', 'verified', 'match', False)])

    def test_a_softer_display_word_goes_red_r2_s_d(self):
        for word in ('partial', 'close', 'no_ref'):
            doc = slip(name_status='mismatch', display_name_status=word,
                       nric_status='mismatch', display_nric_status=word)
            with self.subTest(word=word), _today():
                self.assertEqual(V.v11_income_proof_rows(doc)[:2], [
                    ('name', 'not', 'mismatch', False), ('ic_no', 'not', 'mismatch', False)])

    def test_a_waiting_slip_is_grey_pending_r2_s_d_s_f(self):
        pending = [('name', 'unknown', 'pending', False), ('ic_no', 'unknown', 'pending', False),
                   ('date', 'unknown', 'pending', False)]
        base = slip(name_status='mismatch', nric='', nric_status='no_ref')
        for extra in ({'vision_fields': {'student_verdict': 'review_manually'}},       # deferred
                      {'vision_fields': {}},                                         # never ran
                      {'vision_fields': {'student_verdict': 'ok'}, 'vision_run_at': None},     # not run yet
                      {'vision_fields': READ, 'vision_error': 'All AI models failed: invented'}):  # ours
            with self.subTest(extra=extra), _today():
                self.assertEqual(V.v11_income_proof_rows(dict(base, **extra)), pending)
        # Read fields are judged even with no read stamp: a read from before the stamp existed is never read
        # again, so it would wait for ever (request #90 P2f2c3, ruling 4; read_errors).
        with _today():
            rows = V.v11_income_proof_rows(dict(base, vision_fields=READ, vision_run_at=None))
        self.assertEqual(rows[0], ('name', 'not', 'mismatch', False))

    def test_ic_no_when_no_number_was_read_r2_s_f(self):
        base = slip(nric='', nric_status='no_ref')
        with _today():
            read = dict(base, vision_fields=READ, vision_run_at='2026-06-01')
            self.assertEqual(V.v11_income_proof_rows(read)[1], ('ic_no', 'unknown', 'not_printed', False))
            failed = dict(base, vision_fields=READ, vision_error='no text read')    # the document's failure
            self.assertEqual(V.v11_income_proof_rows(failed)[1], ('ic_no', 'partial', 'unreadable', False))
            wrong = dict(base, vision_fields={'student_verdict': 'wrong_doc'})
            self.assertEqual(V.v11_income_proof_rows(wrong)[1], ('ic_no', 'partial', 'wrong_doc', False))
            # a wrong type does not cap (r1 S5): the failed read keeps its own amber
            capped = dict(base, vision_fields={'student_verdict': 'unreadable'},
                          authenticity={'status': 'not_salary_slip'})
            self.assertEqual(V.v11_income_proof_rows(capped)[2], ('ic_no', 'partial', 'unreadable', False))


def str_doc(**check):
    c = {'name_status': 'match', 'nric': NRIC, 'nric_status': 'match', 'current_status': 'current'}
    c.update(check)
    return {'doc_type': 'str', 'str_check': c}


class StrTests(SimpleTestCase):
    def test_current_literal(self):
        self.assertEqual(V.v11_str_rows(str_doc()), [
            ('recipient', 'verified', 'match', False), ('ic_no', 'verified', 'match', False),
            ('status', 'verified', 'current', False), ('current', 'verified', 'current', False)])

    def test_old_year_is_red(self):
        # review r2 M-A: the expected Status was ('status', 'unknown', 'stale') - grey, the named defect. A
        # 'stale' page is now judged from its raw status; this fixture serves none, so it did not read.
        self.assertEqual(V.v11_str_rows(str_doc(current_status='stale'))[2:], [
            ('status', V._V12_STR_STATUS_UNREAD, 'unreadable', False), ('current', 'not', 'stale', False)])

    def test_year_not_printed_is_amber(self):
        self.assertEqual(V.v11_str_rows(str_doc(current_status='unconfirmed'))[2:], [
            ('status', 'verified', 'unconfirmed', False), ('current', 'partial', 'unconfirmed', False)])

    def test_status_unreadable_is_red_year_amber(self):
        # r2 lead note: the colour is pinned once, in StrStatusReviewR2Tests.test_status_that_did_not_read_colour
        self.assertEqual(V.v11_str_rows(str_doc(current_status='unreadable'))[2:], [
            ('status', V._V12_STR_STATUS_UNREAD, 'unreadable', False), ('current', 'partial', 'unreadable', False)])

    def test_no_ic_printed_is_grey(self):
        self.assertEqual(V.v11_str_rows(str_doc(nric=''))[1], ('ic_no', 'unknown', 'not_printed', False))

    def test_live_str_unchanged(self):
        chips = D.fact_chips(str_doc(current_status='stale'))
        self.assertEqual([(c['key'], c['state']) for c in chips],
                         [('recipient', 'green'), ('ic_no', 'green'), ('status', 'grey'), ('current', 'amber')])


class StrStatusReviewR2Tests(SimpleTestCase):
    """Review r2 M-A / S-E: every current word handled; a 'stale' / 'future' Status from the raw status."""

    def test_status_that_did_not_read_colour(self):
        """THE one pin of the colour of an STR Status that did not read (lead note: a ruling may make it
        amber; flip ``doc_chips_income._V12_STR_STATUS_UNREAD`` and this one expected value). Key doc line 660: red."""
        self.assertEqual(V._V12_STR_STATUS_UNREAD, 'not')
        for cur, raw in (('unreadable', 'Lulus'), ('stale', ''), ('future', '  '), ('stale', None)):
            with self.subTest(cur=cur, raw=raw):
                self.assertEqual(V.v11_str_rows(str_doc(current_status=cur, status=raw))[2],
                                 ('status', V._V12_STR_STATUS_UNREAD, 'unreadable', False))

    def test_every_current_word(self):
        unread = (V._V12_STR_STATUS_UNREAD, 'unreadable')
        table = (('current', '', ('verified', 'current')), ('unconfirmed', '', ('verified', 'unconfirmed')),
                 ('rejected', 'Lulus', ('not', 'rejected')), ('wrong_type', '', ('not', 'wrong_type')),
                 ('not_approved', '', ('not', 'not_approved')), ('unreadable', '', unread),
                 ('unknown', '', ('unknown', 'pending')),
                 ('stale', 'Lulus', ('verified', 'read')), ('stale', 'Tidak Diluluskan', ('not', 'not_approved')),
                 ('stale', 'Dalam Proses', ('not', 'not_approved')), ('stale', '', unread),
                 ('future', 'DILULUSKAN', ('verified', 'read')), ('future', 'Ditolak', ('not', 'not_approved')),
                 ('future', 'Permohonan Diterima', ('not', 'not_approved')), ('future', '', unread),
                 ('', 'Lulus', ('verified', 'read')), ('invented_word', '', unread),
                 ('invented_word', 'invented text', ('not', 'not_approved')))
        for cur, raw, (status, reason) in table:
            with self.subTest(cur=cur, raw=raw):
                row = V.v11_str_rows(str_doc(current_status=cur, status=raw))[2]
                self.assertEqual(row, ('status', status, reason, False))
                if cur != 'unknown':
                    self.assertNotEqual(row[1], 'unknown')       # never grey for a word the engine served

    def test_deferred_read_is_waiting_on_status_and_year(self):
        self.assertEqual(V.v11_str_rows(str_doc(current_status='unknown'))[2:], [
            ('status', 'unknown', 'pending', False), ('current', 'unknown', 'pending', False)])

    def test_the_year_stays_in_the_year_chip(self):
        # review r3: the Year was ('current', 'partial', 'future') - amber; key document line 563 makes a page
        # that is not this year's red (an old year and a later year alike)
        rows = V.v11_str_rows(str_doc(current_status='future', status='Lulus'))
        self.assertEqual(rows[2:], [('status', 'verified', 'read', False), ('current', 'not', 'future', False)])

    def test_a_later_year_page_with_an_approved_status_has_a_red_year_r3(self):
        """Review r3 (key document lines 424 and 563): an approved STR page for a LATER year is Status green,
        Year RED (costs 3 like an old year), so the card is never Certain on it. The live Year stays amber."""
        doc = str_doc(current_status='future', status='DILULUSKAN')
        rows = V.v11_str_rows(doc)
        self.assertEqual(rows[2], ('status', 'verified', 'read', False))
        self.assertEqual(rows[3], ('current', 'not', 'future', False))
        self.assertEqual(D.STATES[rows[3][1]], 'red')
        self.assertEqual(V.v11_str_rows(str_doc(current_status='stale', status='DILULUSKAN'))[3][1], rows[3][1])
        live = dict((c['key'], c['state']) for c in D.fact_chips(doc))
        self.assertEqual(live['current'], 'amber')

    def test_wrong_type_does_not_cap_r2_s_e(self):
        """Line 661: the points replace the STR genuineness cap. The red Type costs its own points; Name, IC
        No, Status and Year keep their own colours. The live rows still cap (unchanged)."""
        doc = dict(str_doc(), authenticity={'status': 'not_str'})
        self.assertEqual(V.v11_str_rows(doc), [
            ('type', 'not', 'not_str', False), ('recipient', 'verified', 'match', False),
            ('ic_no', 'verified', 'match', False), ('status', 'verified', 'current', False),
            ('current', 'verified', 'current', False)])
        live = dict((c['key'], c['state']) for c in D.fact_chips(doc))
        self.assertEqual(live['recipient'], 'red')


def support(**check):
    c = {'name': 'TEST EARNER ONE', 'amount': 'RM800', 'kind': 'employer_letter', 'read_status': 'read'}
    c.update(check)
    # review r1 M3: the read number sits in vision_fields['fields'] (as the stored read), not at the top
    return {'doc_type': 'income_support_doc', 'support_doc_check': c,
            'vision_fields': {'student_verdict': 'ok', 'fields': {'nric': NRIC}}}


def approval(**fields):
    """A support letter whose served read carries the approval fields (invented values)."""
    doc = support()
    doc['vision_fields']['fields'].update(fields)
    return doc


SIGNED_AND_STAMPED = {'issuer_header': 'INVENTED TRADING SDN BHD', 'approver_name': 'INVENTED MANAGER',
                      'has_signature': 'yes', 'has_stamp': 'yes'}


class SupportDocReviewR1Tests(SimpleTestCase):
    def test_nested_number_is_read_r1_m3(self):
        self.assertEqual(V.v11_support_doc_rows(support())[2], ('ic_no', 'unknown', 'not_compared', False))
        flat = dict(support(), vision_fields={'student_verdict': 'ok', 'nric': NRIC})   # top level: not the read
        self.assertEqual(V.v11_support_doc_rows(flat)[2], ('ic_no', 'unknown', 'not_printed', False))

    def test_letter_with_no_stamp_or_signature_is_red_r1_s1(self):
        for missing in ({'has_signature': 'no'}, {'has_signature': 'no', 'has_stamp': 'no'},
                        {'issuer_header': '', 'has_stamp': 'no'}, {'approver_name': ''}):
            with self.subTest(missing=missing):
                doc = approval(**{**SIGNED_AND_STAMPED, **missing})
                self.assertEqual(V.v11_support_doc_rows(doc)[0], ('type', 'not', 'unapproved', False))

    def test_the_line_550_example(self):
        """Key document line 550: an informal letter with no stamp or signature, Type red: 2 x 3 = 6, Can't
        verify. The Type row is red; Name and IC No keep their own (grey, weight 0) rows."""
        doc = approval(issuer_header='', approver_name='', has_signature='no', has_stamp='no')
        rows = V.v11_support_doc_rows(doc)
        self.assertEqual(rows, [('type', 'not', 'unapproved', False), ('name', 'unknown', 'not_compared', False),
                                ('ic_no', 'unknown', 'not_compared', False)])
        self.assertEqual(D.STATES[rows[0][1]], 'red')

    def test_signed_and_stamped_letter_is_green(self):
        self.assertEqual(V.v11_support_doc_rows(approval(**SIGNED_AND_STAMPED))[0],
                         ('type', 'verified', 'ok', False))
        # the older one-word mark, a stamp with a named signer standing in for the letterhead
        old = approval(approver_name='INVENTED KETUA', has_stamp_or_signature='both')
        self.assertEqual(V.v11_support_doc_rows(old)[0], ('type', 'verified', 'ok', False))

    def test_a_bank_statement_is_exempt(self):
        doc = support(kind='bank_statement', issuer='INVENTED BRANCH MAYBANK BERHAD')
        doc['vision_fields']['fields'].update({'has_signature': 'no', 'has_stamp': 'no'})
        self.assertEqual(V.v11_support_doc_rows(doc)[0], ('type', 'verified', 'ok', False))
        # a self-typed "bank statement" that names no known bank is a letter: no stamp, red
        doc = support(kind='bank_statement', issuer='PENYATA BANK')
        doc['vision_fields']['fields'].update({'has_signature': 'no', 'has_stamp': 'no'})
        self.assertEqual(V.v11_support_doc_rows(doc)[0], ('type', 'not', 'unapproved', False))

    def test_grey_only_when_no_approval_read_is_served(self):
        self.assertEqual(V.v11_support_doc_rows(support())[0], ('type', 'unknown', 'not_compared', False))

    def test_a_red_genuineness_chip_wins_then_unapproved_beats_amber(self):
        doc = dict(approval(has_signature='no'), authenticity={'status': 'not_income_support_doc'})
        self.assertEqual(V.v11_support_doc_rows(doc)[0], ('type', 'not', 'not_income_support_doc', False))
        doc = dict(approval(**{**SIGNED_AND_STAMPED, 'has_signature': 'no'}), authenticity={'status': 'suspect'})
        self.assertEqual(V.v11_support_doc_rows(doc)[0], ('type', 'not', 'unapproved', False))
        doc = dict(approval(**SIGNED_AND_STAMPED), authenticity={'status': 'suspect'})
        self.assertEqual(V.v11_support_doc_rows(doc)[0], ('type', 'partial', 'suspect', False))

    def test_waiting_is_grey_pending_never_red_r1_s3(self):
        pending = [('type', 'unknown', 'pending', False), ('name', 'unknown', 'pending', False),
                   ('ic_no', 'unknown', 'pending', False)]
        no_verdict = dict(support(read_status='unread'), vision_fields={})
        self.assertEqual(V.v11_support_doc_rows(no_verdict), pending)
        not_run = dict(support(read_status='unread'), vision_run_at=None, vision_fields={})
        self.assertEqual(V.v11_support_doc_rows(not_run), pending)
        # a read that FAILED (an error is served) is red, not waiting
        failed = dict(support(read_status='unread'), vision_fields={}, vision_error='InventedError')
        self.assertEqual([r[1:3] for r in V.v11_support_doc_rows(failed)], [('not', 'unreadable')] * 3)

    def test_a_deferred_read_is_waiting_not_red_r2_s_c(self):
        pending = [('type', 'unknown', 'pending', False), ('name', 'unknown', 'pending', False),
                   ('ic_no', 'unknown', 'pending', False)]
        deferred = dict(support(read_status='unread'), vision_fields={'student_verdict': 'review_manually'})
        self.assertEqual(V.v11_support_doc_rows(deferred), pending)
        ours = dict(support(read_status='unread'), vision_fields={'student_verdict': 'review_manually'},
                    vision_error='All AI models failed: invented')
        self.assertEqual(V.v11_support_doc_rows(ours), pending)
        # a deferred verdict that still carries read fields was judged: read as usual
        judged = dict(support(), vision_fields={'student_verdict': 'review_manually', 'fields': {'nric': NRIC}})
        self.assertEqual(V.v11_support_doc_rows(judged)[2], ('ic_no', 'unknown', 'not_compared', False))


class SupportDocTests(SimpleTestCase):
    def test_read_letter_literal(self):
        self.assertEqual(V.v11_support_doc_rows(support()), [
            ('type', 'unknown', 'not_compared', False), ('name', 'unknown', 'not_compared', False),
            ('ic_no', 'unknown', 'not_compared', False)])

    def test_unread_is_all_red(self):
        self.assertEqual(V.v11_support_doc_rows(support(read_status='unread')), [
            ('type', 'not', 'unreadable', False), ('name', 'not', 'unreadable', False),
            ('ic_no', 'not', 'unreadable', False)])

    def test_no_name_red_no_ic_grey(self):
        doc = dict(support(name=''), vision_fields={'student_verdict': 'ok'})   # read (r1 S3), no number
        self.assertEqual(V.v11_support_doc_rows(doc)[1:], [
            ('name', 'not', 'unreadable', False), ('ic_no', 'unknown', 'not_printed', False)])

    def test_live_evidence_chip_unchanged(self):
        self.assertEqual([(c['key'], c['state']) for c in D.fact_chips(support())],
                         [('evidence', 'green'), ('amount', 'grey')])


class WithinLimitTests(SimpleTestCase):
    def _row(self, items, limit=5000):
        out = V.v11_within_limit(items, limit)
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

    # review r1 S2: never a false green
    UNREADABLE = (('withinLimit', 'not', 'unreadable', False), False)

    def test_nan_inf_and_negative_amounts_are_red(self):
        for bad in (float('nan'), float('inf'), float('-inf'), -100, 'nan', 'inf', '-50', True):
            with self.subTest(bad=bad):
                self.assertEqual(self._row([{'amount': 1000, 'state': 'read'}, {'amount': bad, 'state': 'read'}]),
                                 self.UNREADABLE)

    def test_unknown_or_missing_state_is_red(self):
        for item in ({'amount': 1000}, {'amount': 1000, 'state': 'guess'}, {'amount': 1000, 'state': None}):
            with self.subTest(item=item):
                self.assertEqual(self._row([item]), self.UNREADABLE)

    def test_empty_items_are_grey(self):
        for items in ([], None, ['not a dict']):
            with self.subTest(items=items):
                self.assertEqual(self._row(items), (('withinLimit', 'unknown', 'not_compared', False), False))

    def test_text_amounts(self):
        self.assertEqual(self._row([{'amount': 'RM1,000.50', 'state': 'read'}, {'amount': '800', 'state': 'read'}]),
                         (('withinLimit', 'verified', 'ok', False), False))
        self.assertEqual(self._row([{'amount': 'RM5,000.01', 'state': 'read'}]),
                         (('withinLimit', 'not', 'over_limit', False), True))
        for junk in ('about RM800', 'RM 8OO', '1.000,00', ''):
            with self.subTest(junk=junk):
                self.assertEqual(self._row([{'amount': junk, 'state': 'read'}]), self.UNREADABLE)

    def test_limit_none_or_junk_is_grey(self):
        for limit in (None, float('nan'), -1, 'no limit'):
            with self.subTest(limit=limit):
                self.assertEqual(self._row([{'amount': 1, 'state': 'read'}], limit=limit),
                                 (('withinLimit', 'unknown', 'not_compared', False), False))

    def test_a_sum_exactly_on_the_limit_is_green(self):
        """The stated choice: ON the limit is not OVER it (line 477 names only under = green and over = Rule
        not met), as the live engine's ``<=``."""
        self.assertEqual(self._row([{'amount': 2500, 'state': 'read'}, {'amount': 'RM2,500', 'state': 'read'}]),
                         (('withinLimit', 'verified', 'ok', False), False))
        self.assertEqual(self._row([{'amount': 4000, 'state': 'unsure', 'worst': 5000}]),
                         (('withinLimit', 'partial', 'uncertain', False), False))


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

    def test_a_read_card_with_its_marker_out_of_place_is_amber_never_waiting(self):
        """Key document line 86: amber = a gap, or not sure of the read. A card we have not read stays grey."""
        amber, grey = ('relationship', 'partial', 'uncertain', False), ('relationship', 'unknown', 'pending', False)
        for label, served, check, want in (
                ('read', {'vision_run_at': '2026-12-12T00:00:00Z'}, {}, amber),
                ('a bad photo, read', {'vision_run_at': None, 'vision_error': 'Bad image data'}, {}, amber),
                ('never read', {'vision_run_at': None}, {}, grey),
                ('our service failed', {'vision_error': '503 Service Unavailable'}, {}, grey),
                ('waits for its second opinion', {}, {'deferred': True}, grey),
                ('no finding', {}, {'marker_out_of_place': False}, grey)):
            for member in ('father', 'brother'):
                with self.subTest(label, member=member):
                    doc, c = parent(member, **{'name_status': 'pending', 'marker_out_of_place': True, **check})
                    self.assertEqual(I.v11_parent_ic_rows(dict(doc, **served), c, officer=True)[-1], want)

    def test_live_unreadable_stays_amber(self):
        doc, c = parent(readable=False)
        self.assertEqual(I.parent_ic_rows(doc, c)[0], ('name', 'partial', 'not_readable', False))

    def test_route_3_earner_with_a_support_letter_is_grey_not_compared_r1_m1(self):
        """The engine never compares the card with the support letter, so proof_kind is empty; the caller
        says the earner is informal (no served fact on this payload tells route 3 apart: a P2f2 gap)."""
        doc, c = parent(proof_kind='', proof_name_status='no_ref', proof_nric_status='no_ref')
        self.assertEqual(I.v11_parent_ic_rows(doc, c, informal=True), [
            ('name', 'unknown', 'not_compared', False), ('ic_no', 'unknown', 'not_compared', False)])
        # before any income document on routes 1 and 2: still 'no_ref' (line 523)
        self.assertEqual(I.v11_parent_ic_rows(doc, c)[0], ('name', 'unknown', 'no_ref', False))

    def test_a_proof_present_but_unread_r1_m2(self):
        doc, c = parent(proof_kind='salary_slip', proof_name_status='no_ref', proof_nric_status='no_ref')
        self.assertEqual(I.v11_parent_ic_rows(doc, c), [
            ('name', 'not', 'unreadable', False), ('ic_no', 'not', 'unreadable', False)])
        # read (the name was compared) but no number printed: IC No grey not_printed
        doc, c = parent(proof_kind='salary_slip', proof_name_status='mismatch', proof_nric_status='no_ref')
        self.assertEqual(I.v11_parent_ic_rows(doc, c), [
            ('name', 'not', 'mismatch', False), ('ic_no', 'unknown', 'not_printed', False)])
        # a chain-verified earner: the engine turns a mismatch into no_ref, so nothing to tell (grey)
        doc, c = parent(proof_kind='str', proof_name_status='no_ref', proof_nric_status='no_ref',
                        chain_verified=True)
        self.assertEqual(I.v11_parent_ic_rows(doc, c), [
            ('name', 'unknown', 'no_ref', False), ('ic_no', 'unknown', 'no_ref', False)])

    def test_waiting_card_is_grey_pending_never_red_r1_s3(self):
        pending = [('name', 'unknown', 'pending', False), ('ic_no', 'unknown', 'pending', False)]
        doc, c = parent(readable=False, deferred=True)
        self.assertEqual(I.v11_parent_ic_rows(doc, c), pending)
        doc, c = parent(readable=False, nric='')
        self.assertEqual(I.v11_parent_ic_rows(dict(doc, vision_run_at=None), c), pending)
        # our read service failed on it: Waiting too, as the Identity card (read_errors.is_ic_service_error)
        self.assertEqual(I.v11_parent_ic_rows(dict(doc, vision_error='503 service unavailable'), c), pending)
        # a file that cannot be opened is not waiting: red as before
        self.assertEqual(I.v11_parent_ic_rows(dict(doc, vision_run_at=None, vision_error='Bad image data.'), c),
                         [('name', 'not', 'not_readable', False), ('ic_no', 'not', 'not_readable', False)])

    def test_raw_mismatch_rule_r2_s_d(self):
        # the clean-name rescue against the proof (display 'match') stays green
        doc, c = parent(proof_name_status='mismatch', display_proof_name_status='match',
                        proof_nric_status='mismatch', display_proof_nric_status='match')
        self.assertEqual(I.v11_parent_ic_rows(doc, c), [
            ('name', 'verified', 'match', False), ('ic_no', 'verified', 'match', False)])
        # a softer display word: the raw mismatch is red
        for word in ('partial', 'close', 'no_ref'):
            with self.subTest(word=word):
                doc, c = parent(proof_name_status='mismatch', display_proof_name_status=word)
                self.assertEqual(I.v11_parent_ic_rows(doc, c)[0], ('name', 'not', 'mismatch', False))
        # a deferred card stays Waiting, and the tie word does not force the mismatch
        doc, c = parent(proof_name_status='mismatch', display_proof_name_status='close', deferred=True)
        self.assertEqual(I.v11_parent_ic_rows(doc, c)[0], ('name', 'unknown', 'pending', False))
        self.assertEqual(I._v12_proof_word(c, 'display_proof_name_status', 'proof_name_status'), 'close')


class RelationshipBandTests(SimpleTestCase):
    def test_band_table(self):
        table = ((0, ('verified', 'match')), (1, ('verified', 'match')), (2, ('verified', 'close')),
                 (3, ('verified', 'close')), (4, ('partial', 'uncertain')), (5, ('partial', 'uncertain')),
                 (6, ('not', 'cannot_verify')), (9, ('not', 'cannot_verify')))
        for points, want in table:
            with self.subTest(points=points):
                self.assertEqual(R._v12_band(points), want)

    def test_side_points(self):
        self.assertEqual(R._v12_side_points('match'), (0, [('name', 'verified'), ('ic_no', 'verified')]))
        self.assertEqual(R._v12_side_points('check_name')[0], 3)
        self.assertEqual(R._v12_side_points('check_near', ic_printed=False), (2, [('name', 'partial')]))
        self.assertEqual(R._v12_side_points('mismatch', ic_printed=False)[0], 6)
        self.assertEqual(R._v12_side_points('no_ref'), (None, []))


def bc(**check):
    c = {'child_status': 'match', 'mother_status': 'match', 'mother_nric': OTHER_NRIC, 'unreadable': False}
    c.update(check)
    return {'doc_type': 'birth_certificate', 'bc_check': c}, c


class BirthCertificateTests(SimpleTestCase):
    def test_the_key_document_example_green_with_note(self):
        _, c = bc(child_status='check_name')
        self.assertEqual(R._v12_bc_relationship(c, 'mother'), {
            'row': ('relationship', 'verified', 'close', False), 'points': 3,
            'note': "Child name differs from the student's IC; IC No matches exactly."})

    def test_name_amber_ic_red_is_amber(self):
        _, c = bc(mother_status='check')
        self.assertEqual(R._v12_bc_relationship(c, 'mother')['row'], ('relationship', 'partial', 'uncertain', False))

    def test_no_mother_ic_printed_name_weight_2(self):
        _, c = bc(mother_status='check_near', mother_nric='')
        self.assertEqual(R._v12_bc_relationship(c, 'mother')['points'], 2)

    def test_no_father_named_is_red(self):
        _, c = bc()
        self.assertEqual(R._v12_bc_relationship(c, 'father')['row'], ('relationship', 'not', 'no_father', False))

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

    WAITING = {'row': ('relationship', 'unknown', 'pending', False), 'points': None, 'note': ''}

    def test_a_waiting_certificate_is_grey_before_no_father_r2_s_a(self):
        doc, c = bc()                                             # names no father
        for extra in ({'vision_run_at': None}, {'vision_fields': {'student_verdict': 'review_manually'}},
                      {'vision_fields': {}}, {'vision_error': 'All AI models failed: invented'}):
            with self.subTest(extra=extra):
                for earner in ('father', 'mother'):
                    self.assertEqual(R._v12_bc_relationship(c, earner, dict(doc, **extra)), self.WAITING)
        self.assertEqual(R.v11_bc_rows(dict(doc, vision_run_at=None), c, earner='father')[-1],
                         ('relationship', 'unknown', 'pending', False))

    def test_a_certificate_that_read_nothing_is_grey_r2_s_a(self):
        _, c = bc(child_name='', mother_name='', mother_nric='', father_name='', bc_number='',
                  child_status='no_ref', mother_status='no_ref')
        self.assertEqual(R._v12_bc_relationship(c, 'father'), self.WAITING)
        self.assertEqual(R._v12_bc_relationship(c, 'mother'), self.WAITING)

    def test_a_read_certificate_naming_no_father_is_still_red_r2_s_a(self):
        doc, c = bc(child_name='INVENTED CHILD', mother_name='INVENTED MOTHER', father_name='',
                    bc_number='INVENTED-0001')
        read = dict(doc, vision_fields={'student_verdict': 'ok', 'fields': {'bc_number': 'INVENTED-0001'}},
                    vision_run_at='2026-06-01')
        self.assertEqual(R._v12_bc_relationship(c, 'father', read)['row'],
                         ('relationship', 'not', 'no_father', False))
        # a failed read (the document's error) is not waiting either
        self.assertEqual(R._v12_bc_relationship(c, 'father', dict(read, vision_error='no text read'))['row'],
                         ('relationship', 'not', 'no_father', False))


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

    def test_an_uncapped_red_row_beats_a_capped_row(self):
        capped = [('relationship', 'not', 'not_birth_certificate', True)]
        red = [('relationship', 'not', 'cannot_verify', False)]
        self.assertEqual(R.v11_best_relationship([capped, red]), ('relationship', 'not', 'cannot_verify', False))
        self.assertEqual(R.v11_best_relationship([red, capped]), ('relationship', 'not', 'cannot_verify', False))

    def test_same_reason_the_cheaper_colour_wins(self):
        father = [('relationship', 'not', 'mismatch', False)]
        sibling = [('relationship', 'partial', 'mismatch', False)]
        self.assertEqual(R.v11_best_relationship([father, sibling]), ('relationship', 'partial', 'mismatch', False))


class OpenSideTests(SimpleTestCase):
    """Review r1: a side with nothing to compare (grey / unknown) never lets the Relationship chip go green."""

    def test_birth_certificate_with_one_side_grey_or_unknown(self):
        for word in ('no_ref', 'pending', 'unknown', ''):
            with self.subTest(word=word):
                _, c = bc(mother_status=word)
                self.assertEqual(R._v12_bc_relationship(c, 'mother'), {
                    'row': ('relationship', 'unknown', 'no_ref', False), 'points': None, 'note': ''})

    def test_one_side_grey_and_the_other_amber_or_red_still_shows(self):
        _, c = bc(child_status='mismatch', mother_status='no_ref')
        self.assertEqual(R._v12_bc_relationship(c, 'mother')['row'], ('relationship', 'not', 'cannot_verify', False))
        _, c = bc(child_status='check_both', mother_status='pending')
        self.assertEqual(R._v12_bc_relationship(c, 'mother')['row'], ('relationship', 'partial', 'uncertain', False))

    def test_guardianship_letter_whose_guardian_has_no_number(self):
        c = {'guardian_status': 'check_near', 'guardian_nric': '', 'ward_status': 'match', 'unreadable': False}
        self.assertEqual(R._v12_guardianship_relationship(c), {
            'row': ('relationship', 'verified', 'close', False), 'points': 2,
            'note': "Guardian name is close to the guardian's IC."})
        c = dict(c, guardian_status='mismatch')
        self.assertEqual(R._v12_guardianship_relationship(c)['row'], ('relationship', 'not', 'cannot_verify', False))
        c = dict(c, guardian_status='no_ref')
        self.assertEqual(R._v12_guardianship_relationship(c)['row'], ('relationship', 'unknown', 'no_ref', False))
