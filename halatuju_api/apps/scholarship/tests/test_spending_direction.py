"""TD-799 (2026-11-28): the spending import after Vircle swapped its `TX Type` words.

Direction comes from `duitnow_type` alone; person transfers of all three kinds never reach the
model; a long sheet is read in full or refused; a stored row that a newer export of the same dates
no longer carries is named. Every value here is MADE UP: no real name, wallet or id.
"""
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import sheets
from apps.scholarship import spend_category as sc
from apps.scholarship import spending_coverage
from apps.scholarship import spending_import as si
from apps.scholarship import spending_sheet
from apps.scholarship import spending_types as st
from apps.scholarship.models import BursarySpendTxn
from apps.scholarship.tests.test_spend_category import SEAM
from apps.scholarship.tests.test_spending_import import (
    HEADER_A, HEADER_C, make_app, make_cohort, make_org, row_c,
)

D = Decimal
WALLET = '8000400179999'
OTHER_WALLET = '8000400170000'    # another programme's student
SHOP = 'STATIC_MERCHANT_QR_CODE_DUITNOW'
SHOP_DYNAMIC = 'DYNAMIC_MERCHANT_QR_CODE_DUITNOW'
PERSON_TYPES = ('STATIC_CUSTOMER_QR_CODE_DUITNOW_P2P', 'DYNAMIC_CUSTOMER_QR_CODE_DUITNOW_P2P',
                'P2P_DUITNOW_BY_ACCOUNT')
OLD = 'old'       # before ~16 Nov 2026: a shop reads Spend, a person reads Received
NEW = 'new'       # after: a shop reads Received + DEBIT, a person reads Spend + CREDIT


def shop_row(txn_id, shape, **kw):
    words = {'tx': 'Spend', 'entry': 'CREDIT'} if shape == OLD else {'tx': 'Received',
                                                                     'entry': 'DEBIT'}
    return row_c(txn_id, kw.pop('wallet', WALLET), **{**words, **kw})


def person_row(txn_id, shape, duitnow, **kw):
    words = {'tx': 'Received', 'entry': 'CREDIT'} if shape == OLD else {'tx': 'Spend',
                                                                        'entry': 'CREDIT'}
    return row_c(txn_id, kw.pop('wallet', WALLET), duitnow=duitnow, **{**words, **kw})


def parse(value_rows, name='f.xlsx', header=HEADER_C):
    rows, _unknown = si.rows_from_values(header, value_rows, name)
    return rows


# ── item 1: the rule ─────────────────────────────────────────────────────────

class TestDirectionComesFromTheDuitNowType(SimpleTestCase):

    def test_an_OLD_file_shop_is_a_spend_and_a_person_is_money_in(self):
        rows = parse([shop_row('t0', OLD)] +
                     [person_row(f't{i}', OLD, p) for i, p in enumerate(PERSON_TYPES, 1)])
        self.assertEqual(rows[0].tx_type, 'SPEND')
        self.assertFalse(rows[0].is_person_transfer)
        for row in rows[1:]:
            self.assertEqual((row.tx_type, row.is_person_transfer), ('RECEIVED', True))

    def test_a_NEW_file_with_the_SWAPPED_words_gives_the_same_answer(self):
        """⚠ The regression: a shop payment now reads Received + DEBIT."""
        rows = parse([shop_row('t0', NEW)] +
                     [person_row(f't{i}', NEW, p) for i, p in enumerate(PERSON_TYPES, 1)])
        self.assertEqual(rows[0].tx_type, 'SPEND')
        self.assertTrue(rows[0].is_spend)
        for row in rows[1:]:
            self.assertEqual((row.tx_type, row.is_person_transfer), ('RECEIVED', True))
            self.assertFalse(row.is_spend)

    def test_old_and_new_shapes_agree_row_for_row(self):
        for duitnow in (SHOP, SHOP_DYNAMIC) + PERSON_TYPES:
            old = parse([row_c('t', WALLET, duitnow=duitnow, tx='Spend', entry='CREDIT')])[0]
            new = parse([row_c('t', WALLET, duitnow=duitnow, tx='Received', entry='DEBIT')])[0]
            self.assertEqual((old.tx_type, old.is_person_transfer),
                             (new.tx_type, new.is_person_transfer), duitnow)

    def test_the_raw_word_is_kept_apart_and_never_used(self):
        row = parse([shop_row('t0', NEW)])[0]
        self.assertEqual((row.tx_label, row.tx_type), ('RECEIVED', 'SPEND'))

    def test_the_oldest_header_shape_follows_the_same_rule(self):
        value = ['5 Jul 2026, 15:14:59', WALLET, 'Test Holder', 'ta1', '', 'TEST STALL',
                 SHOP, 'CREDIT', 'Received', 3, '00']
        self.assertEqual(parse([value], header=HEADER_A)[0].tx_type, 'SPEND')

    def test_a_dynamic_merchant_qr_is_a_spend(self):
        self.assertEqual(st.direction_for_duitnow_type(SHOP_DYNAMIC), 'SPEND')

    def test_an_unknown_or_blank_type_is_NOT_guessed(self):
        for duitnow in ('', 'SOME_NEW_DUITNOW_TYPE'):
            row = parse([row_c('t', WALLET, duitnow=duitnow, tx='Spend')])[0]
            self.assertEqual(row.tx_type, '', duitnow)
            self.assertFalse(row.is_spend)
            self.assertFalse(row.is_person_transfer)

    def test_only_a_code_shaped_value_is_ever_printed(self):
        self.assertEqual(st.printable_type_code('SOME_NEW_TYPE'), 'SOME_NEW_TYPE')
        self.assertEqual(st.printable_type_code(''), '<blank>')
        for not_a_code in ('TEST PERSON NAME', 'TESTNAME', '1234567890123', 'A' * 70 + '_B'):
            self.assertEqual(st.printable_type_code(not_a_code), '<not a type code>', not_a_code)


class TestTheImportUnderTheRule(TestCase):

    def setUp(self):
        org = make_org(code='dir-bp')
        self.app = make_app(make_cohort(org), org, WALLET)

    def _ingest(self, value_rows, *, apply=False, name='f.xlsx'):
        return si.ingest([(name, parse(value_rows, name), [])], apply=apply)

    def test_new_shape_rows_store_the_DERIVED_direction(self):
        report = self._ingest([shop_row('t1', NEW, amount=5)] +
                              [person_row(f'p{i}', NEW, p, amount=7)
                               for i, p in enumerate(PERSON_TYPES)], apply=True)
        self.assertEqual(BursarySpendTxn.objects.get(txn_id='t1').tx_type, 'SPEND')
        for txn in BursarySpendTxn.objects.filter(txn_id__startswith='p'):
            self.assertEqual((txn.tx_type, txn.is_person_transfer), ('RECEIVED', True))
        self.assertEqual((report.spend_rows, report.spend_total), (1, D('5.00')))
        self.assertEqual(report.label_disagreed, 4)
        self.assertFalse(report.needs_attention, 'a swapped word alone is not a finding')
        self.assertEqual(report.stored_by_type, {SHOP: 1, **{p: 1 for p in PERSON_TYPES}})

    def test_an_unknown_type_is_skipped_NAMED_and_raises_the_alert(self):
        report = self._ingest([row_c('t1', WALLET, duitnow='SOME_NEW_DUITNOW_TYPE'),
                               row_c('t2', WALLET, duitnow=''),
                               row_c('t3', WALLET, duitnow='TEST PERSON NAME')], apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 0)
        self.assertEqual(report.unknown_types, [('f.xlsx', 2, 'SOME_NEW_DUITNOW_TYPE'),
                                                ('f.xlsx', 3, '<blank>'),
                                                ('f.xlsx', 4, '<not a type code>')])
        self.assertTrue(report.needs_attention)
        text = '\n'.join(report.lines())
        self.assertIn('UNKNOWN OR BLANK DuitNow TYPE', text)
        self.assertNotIn('TEST PERSON NAME', text)

    def test_an_old_copy_and_a_new_copy_of_one_txn_are_an_IDENTICAL_repeat(self):
        """⚠ Identity compares the derived direction, so a re-export in the new words is not a
        'correction' to resolve by hand."""
        self._ingest([shop_row('t1', OLD)], apply=True)
        report = self._ingest([shop_row('t1', NEW)], apply=True)
        self.assertEqual(report.repeats_conflicting, [])
        self.assertEqual(report.rows_already_stored, 1)

    def test_a_conflict_line_names_FIELDS_not_the_merchant_or_amount(self):
        self._ingest([shop_row('t1', OLD, merchant='TEST PERSON STALL', amount=5)], apply=True)
        report = self._ingest([shop_row('t1', OLD, merchant='TEST PERSON STALL', amount=9)])
        text = '\n'.join(report.lines())
        self.assertIn("t1: differs on ['amount']", text)
        self.assertNotIn('TEST PERSON STALL', text)
        self.assertNotIn('9.00', text)


# ── item 2: a person is never sent to the model ──────────────────────────────

class TestTheSorterNeverSendsAPerson(TestCase):

    def setUp(self):
        org = make_org(code='dir-sort')
        make_app(make_cohort(org), org, WALLET)

    def test_no_person_type_reaches_the_model_and_each_is_a_transfer(self):
        names = [f'TEST PERSON {i}' for i in range(len(PERSON_TYPES))]
        value_rows = [person_row(f'p{i}', NEW, p, merchant=names[i])
                      for i, p in enumerate(PERSON_TYPES)]
        value_rows.append(shop_row('s1', NEW, merchant='ZQX UNPLACEABLE TRADING'))
        si.ingest([('f.xlsx', parse(value_rows), [])], apply=True)
        with mock.patch(SEAM, return_value={'merchants': []}) as seam:
            sc.sort_transactions(apply=True)
        self.assertTrue(seam.called, 'the shop was asked, so the seam is really in the path')
        sent = repr(seam.call_args_list)
        self.assertIn('ZQX UNPLACEABLE TRADING', sent)
        for name in names:
            self.assertNotIn(name, sent)
        for txn in BursarySpendTxn.objects.filter(txn_id__startswith='p'):
            self.assertEqual((txn.category, txn.decided_by), ('transfer', sc.BY_DUITNOW))

    def test_a_stored_row_of_an_unknown_type_is_unsorted_and_never_sent(self):
        org = make_org(code='dir-sort2')
        app = make_app(make_cohort(org), org, '8000400178888')
        BursarySpendTxn.objects.create(
            application=app, txn_id='u1', txn_date=date(2026, 11, 20), wallet_id=app.vircle_id,
            merchant='TEST PERSON ODD', amount=D('4.00'), duitnow_type='', entry_type='',
            tx_type='', status='00', source_file='f.xlsx')
        with mock.patch(SEAM, return_value={'merchants': []}) as seam:
            sc.sort_transactions(apply=True)
        self.assertNotIn('TEST PERSON ODD', repr(seam.call_args_list))
        txn = BursarySpendTxn.objects.get(txn_id='u1')
        self.assertEqual((txn.category, txn.decided_by), ('unsorted', ''))


# ── item 3: a long sheet is read in full, or refused ─────────────────────────

class TestTheSpendingSheetIsReadInPages(SimpleTestCase):
    """⚠ Review round 1 (BLOCKER): the API trims the empty rows at the end of EACH requested
    range, so a short page proves nothing. The read pages up to the sheet's GRID size instead."""

    def _read(self, pages, grid_rows, size=3, title='Export'):
        calls = []

        def fake(file_id, cell_range):
            calls.append(cell_range)
            return pages[len(calls) - 1] if len(calls) <= len(pages) else []

        tab = None if grid_rows is None else (title, grid_rows)
        with mock.patch.object(spending_sheet, 'PAGE_ROWS', size), \
                mock.patch.object(spending_sheet, 'first_visible_tab', return_value=tab), \
                mock.patch.object(sheets, '_sheet_values_or_none', side_effect=fake):
            return sheets.read_spending_report('id'), calls

    def test_a_short_sheet_is_one_read_of_its_named_tab(self):
        values, calls = self._read([[['h'], ['a']]], grid_rows=3)
        self.assertEqual((values, calls), ([['h'], ['a']], ["'Export'!A1:Z3"]))

    def test_an_empty_sheet_is_still_empty(self):
        self.assertEqual(self._read([[]], grid_rows=3)[0], [])

    def test_PROBE_a_blank_row_on_a_page_edge_does_NOT_end_the_read(self):
        """The reviewer's probe: row 3 is blank, so page 1 comes back [h, a] — trimmed, SHORT —
        and the old loop stopped there and lost `c` in silence."""
        values, calls = self._read([[['h'], ['a']], [['c']]], grid_rows=6)
        self.assertEqual(values, [['h'], ['a'], [], ['c']], 'every row, each on its own row')
        self.assertEqual(calls, ["'Export'!A1:Z3", "'Export'!A4:Z6"])
        rows, _unknown = si.rows_from_values(HEADER_C, [shop_row('t1', NEW), [],
                                                        shop_row('t2', NEW)], 'f')
        self.assertEqual([r.row_number for r in rows], [2, 4], 'the blank keeps its number')

    def test_the_last_page_asks_only_up_to_the_grid(self):
        values, calls = self._read([[['h'], ['a'], ['b']], [['c'], ['d']]], grid_rows=5)
        self.assertEqual(len(values), 5)
        self.assertEqual(calls, ["'Export'!A1:Z3", "'Export'!A4:Z5"])

    def test_a_FAILED_size_lookup_is_a_failed_read_and_reads_nothing(self):
        values, calls = self._read([[['h']]], grid_rows=None)
        self.assertIsNone(values)
        self.assertEqual(calls, [])

    def test_a_failed_later_page_fails_the_WHOLE_read(self):
        self.assertIsNone(self._read([[['h'], ['a'], ['b']], None], grid_rows=6)[0])

    def test_a_page_LONGER_than_asked_is_not_trusted(self):
        self.assertIsNone(self._read([[['h'], ['a'], ['b'], ['x']]], grid_rows=3)[0])

    def test_a_sheet_over_the_cap_is_REFUSED_and_never_read_in_part(self):
        values, calls = self._read([[['h']]], grid_rows=spending_sheet.MAX_ROWS + 1)
        self.assertIsNone(values)
        self.assertEqual(calls, [])

    def test_a_tab_name_with_a_quote_is_quoted(self):
        calls = self._read([[['h']]], grid_rows=3, title="Bob's export")[1]
        self.assertEqual(calls, ["'Bob''s export'!A1:Z3"])

    def test_the_live_page_is_the_old_range(self):
        self.assertEqual((spending_sheet.PAGE_ROWS, spending_sheet.MAX_ROWS), (5000, 100_000))


class TestTheGridSizeLookup(SimpleTestCase):

    def _tab(self, *props):
        return spending_sheet._tab_from_meta({'sheets': [{'properties': p} for p in props]})

    def test_it_names_the_first_VISIBLE_tab_the_one_an_unqualified_range_reads(self):
        grid = {'rowCount': 6000}
        self.assertEqual(self._tab({'title': 'Old', 'hidden': True, 'gridProperties': grid},
                                   {'title': 'Export', 'gridProperties': grid}), ('Export', 6000))

    def test_a_missing_or_odd_answer_is_None_never_a_guessed_size(self):
        for meta in (None, {}, {'sheets': []}, mock.Mock(), {'sheets': ['x']}):
            self.assertIsNone(spending_sheet._tab_from_meta(meta), meta)
        for props in ({'title': 'Export'}, {'title': '', 'gridProperties': {'rowCount': 5}},
                      {'title': 'Export', 'gridProperties': {'rowCount': 0}},
                      {'title': 'Export', 'gridProperties': {'rowCount': '9'}}):
            self.assertIsNone(self._tab(props), props)

    def test_the_lookup_FAILING_is_None(self):
        with mock.patch.object(sheets, 'sheets_enabled', return_value=True), \
                mock.patch.object(spending_sheet.google_dwd, 'dwd_credentials',
                                  side_effect=RuntimeError('no identity')):
            self.assertIsNone(spending_sheet.first_visible_tab('id'))


# ── item 4: a stored row a newer export no longer carries ────────────────────

OLDER = '2026-11-16 Test Bursary_Bursary Usage Report_Table'
NEWER = '2026-11-23 Test Bursary_Bursary Usage Report_Table'


class TestMissingFromANewerExport(TestCase):

    def setUp(self):
        org = make_org(code='dir-miss')
        make_app(make_cohort(org), org, WALLET)

    def _src(self, name, ids_and_days):
        return (name, parse([shop_row(t, NEW, when=f'{d} Nov 2026') for t, d in ids_and_days],
                            name), [])

    def _store(self, name, ids_and_days):
        si.ingest([self._src(name, ids_and_days)], apply=True)

    def _missing(self, *sources, apply=False):
        return si.ingest(list(sources), apply=apply)

    def test_a_row_absent_from_a_newer_export_of_its_dates_is_named(self):
        self._store(OLDER, [('t1', 10), ('t2', 11), ('t3', 12)])
        report = self._missing(self._src(NEWER, [('t1', 10), ('t3', 12)]))
        self.assertEqual(report.missing_from_newer, [('t2', date(2026, 11, 11), WALLET, OLDER)])
        self.assertTrue(report.needs_attention)
        text = '\n'.join(report.lines())
        self.assertIn('STORED ROWS MISSING FROM A NEWER EXPORT', text)
        self.assertNotIn('TEST CAFE', text)

    def test_rows_ON_the_boundary_dates_are_NOT_judged_and_one_day_outside_is_not(self):
        """Review round 1: the range's first and last days are not judged (a week can end partway
        through a day). Only dates STRICTLY inside are."""
        self._store(OLDER, [('lo', 10), ('mid', 11), ('hi', 12), ('out', 13)])
        report = self._missing(self._src(NEWER, [('a', 10), ('b', 12)]))
        self.assertEqual([m[0] for m in report.missing_from_newer], ['mid'])

    def test_a_newer_export_with_a_SHORTER_range_judges_only_its_own_dates(self):
        self._store(OLDER, [('t10', 10), ('t11', 11), ('t12', 12), ('t13', 13)])
        report = self._missing(self._src(NEWER, [('t11', 11), ('x', 13)]))
        self.assertEqual([m[0] for m in report.missing_from_newer], ['t12'])

    def test_DUPLICATE_rows_are_one_id_and_never_a_false_alarm(self):
        self._store(OLDER, [('t1', 10), ('t1', 10), ('t2', 11)])
        report = self._missing(self._src(NEWER, [('t1', 10), ('t1', 10), ('t2', 11)]))
        self.assertEqual(report.missing_from_newer, [])

    def test_exports_of_the_SAME_date_never_judge_each_other(self):
        """A full export split into A and B carries one date and disjoint rows."""
        report = self._missing(self._src(NEWER + ' A', [('a1', 10), ('a2', 12)]),
                               self._src(NEWER + ' B', [('b1', 10), ('b2', 12)]))
        self.assertEqual(report.missing_from_newer, [])

    def test_the_halves_of_one_date_in_ONE_local_run_are_pooled(self):
        self._store(OLDER, [('t1', 11), ('t2', 12)])
        report = self._missing(self._src(NEWER + ' A', [('e1', 10), ('t1', 11), ('e2', 13)]),
                               self._src(NEWER + ' B', [('t2', 12)]))
        self.assertEqual(report.missing_from_newer, [])

    def test_a_file_name_with_no_date_judges_nothing(self):
        self._store(OLDER, [('t1', 10)])
        report = self._missing(self._src('export.xlsx', [('x', 10)]))
        self.assertEqual(report.missing_from_newer, [])

    def test_report_mode_names_the_same_rows_and_writes_nothing(self):
        report = self._missing(self._src(OLDER, [('t1', 10), ('t2', 11)]),
                               self._src(NEWER, [('t1', 10), ('t3', 12)]))
        self.assertEqual([m[0] for m in report.missing_from_newer], ['t2'])
        self.assertEqual(BursarySpendTxn.objects.count(), 0)

    # review round 1, 2b: a day shared by two weeks

    def test_PROBE_a_shared_boundary_day_is_not_a_false_alarm(self):
        """Week 1 ends partway through 16 Nov; week 2 starts later on 16 Nov."""
        self._store(OLDER, [('w1a', 10), ('w1b', 16)])
        report = self._missing(self._src(NEWER, [('w2a', 16), ('w2b', 20), ('w2c', 23)]))
        self.assertEqual(report.missing_from_newer, [])

    # review round 1, 2c: another programme's export in the same folder

    def test_PROBE_an_export_of_OTHER_wallets_judges_none_of_ours(self):
        self._store(OLDER, [('t1', 11), ('t2', 12)])
        other = (NEWER, parse([shop_row(t, NEW, when=f'{d} Nov 2026', wallet=OTHER_WALLET)
                               for t, d in [('o1', 10), ('o2', 11), ('o3', 13)]], NEWER), [])
        self.assertEqual(self._missing(other).missing_from_newer, [])

    def test_the_wallet_test_still_names_OUR_missing_row(self):
        self._store(OLDER, [('t1', 11), ('t2', 12)])
        mixed = (NEWER, parse([shop_row('o1', NEW, when='10 Nov 2026', wallet=OTHER_WALLET),
                               shop_row('t1', NEW, when='11 Nov 2026'),
                               shop_row('o3', NEW, when='13 Nov 2026', wallet=OTHER_WALLET)],
                              NEWER), [])
        self.assertEqual([m[0] for m in self._missing(mixed).missing_from_newer], ['t2'])


def days_ago(days):
    return timezone.now() - timedelta(days=days)


class TestSplitHalvesOnDifferentNights(TestCase):
    """Review round 1, 2a. The nightly run reads only NEW files, so half A of one export date can
    arrive on night 1 and half B on night 2. Judged alone, B named the rows of A as missing."""

    A, B = NEWER + ' A', NEWER + ' B'

    def setUp(self):
        org = make_org(code='dir-split')
        make_app(make_cohort(org), org, WALLET)
        self.sheets = {'id-a': self._sheet([('e1', 10), ('t1', 11), ('e2', 13)]),
                       'id-b': self._sheet([('f1', 10), ('t2', 12), ('f2', 13)])}
        self._store(OLDER, [('t1', 11), ('t2', 12)])
        self._store(self.A, [('e1', 10), ('t1', 11), ('e2', 13)])          # night 1: half A

    def _sheet(self, ids_and_days):
        return [HEADER_C] + [shop_row(t, NEW, when=f'{d} Nov 2026') for t, d in ids_and_days]

    def _store(self, name, ids_and_days):
        si.ingest([(name, parse(self._sheet(ids_and_days)[1:], name), [])], apply=True)

    def _drive(self, listing, evidence):
        reader = mock.Mock(side_effect=lambda fid: self.sheets[fid])
        with mock.patch.multiple('apps.scholarship.sheets',
                                 spending_reports_in=mock.Mock(return_value=listing),
                                 read_spending_report=reader):
            sources, unreadable, failed = si.drive_sources('any', evidence=evidence)
        return sources, unreadable, failed, reader

    def _night(self, *, use_evidence=True, a_new=False):
        listing = [('id-a', self.A, days_ago(0 if a_new else 3)), ('id-b', self.B, days_ago(0))]
        evidence = spending_coverage.Evidence() if use_evidence else None
        sources, unreadable, failed, _reader = self._drive(listing, evidence)
        report = si.ingest(sources, evidence=evidence)
        report.failed_reads.extend(failed)
        report.unreadable_files.extend(unreadable)
        return sources, report

    def test_PROBE_night_2_reads_half_A_for_ids_and_names_nothing(self):
        sources, report = self._night()
        self.assertEqual([name for name, _r, _u in sources], [self.B], 'A is NOT ingested again')
        self.assertEqual(report.missing_from_newer, [])
        self.assertEqual(report.coverage_unchecked, [])
        self.assertEqual(report.rows_stored, 2, 'f1 and f2 are new; t2 is already stored')

    def test_without_the_sibling_the_same_night_WOULD_name_t1(self):
        """Proves the probe above is a real test: the sibling read is what clears t1."""
        _sources, report = self._night(use_evidence=False)
        self.assertEqual([m[0] for m in report.missing_from_newer], ['t1'])

    def test_a_sibling_that_cannot_be_read_marks_its_date_NOT_CHECKED(self):
        self.sheets['id-a'] = None
        _sources, report = self._night()
        self.assertEqual(report.missing_from_newer, [], 'never judged on half an export')
        self.assertEqual(report.coverage_unchecked, [(date(2026, 11, 23), [self.A])])
        self.assertTrue(report.needs_attention)
        self.assertIn('NOT CHECKED FOR MISSING ROWS', '\n'.join(report.lines()))

    def test_a_half_whose_OWN_read_failed_in_this_run_marks_its_date_NOT_CHECKED(self):
        self.sheets['id-b'] = None
        sources, report = self._night(a_new=True)
        self.assertEqual([name for name, _r, _u in sources], [self.A])
        self.assertEqual(report.missing_from_newer, [], 'without B, t2 would be named')
        self.assertEqual(report.coverage_unchecked, [(date(2026, 11, 23), [self.B])])
        self.assertEqual(report.failed_reads, [self.B])

    def test_a_file_of_ANOTHER_date_is_never_read_for_ids(self):
        self.sheets['id-old'] = None        # it would show as "not checked" if it were read
        listing = [('id-old', OLDER, days_ago(3)), ('id-b', self.B, days_ago(0))]
        evidence = spending_coverage.Evidence()
        _s, _u, _f, reader = self._drive(listing, evidence)
        self.assertEqual([c.args[0] for c in reader.call_args_list], ['id-b'])
        self.assertEqual((evidence.siblings, evidence.unchecked), ([], {}))
