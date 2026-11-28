"""TD-799 (2026-11-28): the spending import after Vircle swapped its `TX Type` words.

Direction comes from `duitnow_type` alone; person transfers of all three kinds never reach the
model; a long sheet is read in full or refused; a stored row that a newer export of the same dates
no longer carries is named. Every value here is MADE UP: no real name, wallet or id.
"""
from datetime import date
from decimal import Decimal
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship import sheets
from apps.scholarship import spend_category as sc
from apps.scholarship import spending_import as si
from apps.scholarship import spending_types as st
from apps.scholarship.models import BursarySpendTxn
from apps.scholarship.tests.test_spend_category import SEAM
from apps.scholarship.tests.test_spending_import import (
    HEADER_A, HEADER_C, make_app, make_cohort, make_org, row_c,
)

D = Decimal
WALLET = '8000400179999'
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

    def _read(self, pages, size=3):
        calls = []

        def fake(file_id, cell_range):
            calls.append(cell_range)
            page = pages[len(calls) - 1] if len(calls) <= len(pages) else []
            return page() if callable(page) else page

        with mock.patch.object(sheets, '_SPENDING_PAGE_ROWS', size), \
                mock.patch.object(sheets, '_sheet_values_or_none', side_effect=fake):
            return sheets.read_spending_report('id'), calls

    def test_a_short_sheet_is_one_read(self):
        values, calls = self._read([[['h'], ['a']]])
        self.assertEqual((values, calls), ([['h'], ['a']], ['A1:Z3']))

    def test_an_empty_sheet_is_still_empty(self):
        self.assertEqual(self._read([[]])[0], [])

    def test_EXACTLY_one_full_page_asks_once_more_and_keeps_every_row(self):
        values, calls = self._read([[['h'], ['a'], ['b']], []])
        self.assertEqual(len(values), 3)
        self.assertEqual(calls, ['A1:Z3', 'A4:Z6'])

    def test_one_row_past_a_page_is_read_not_cut(self):
        values, calls = self._read([[['h'], ['a'], ['b']], [['c']]])
        self.assertEqual(values, [['h'], ['a'], ['b'], ['c']])
        self.assertEqual(calls, ['A1:Z3', 'A4:Z6'])

    def test_a_failed_later_page_fails_the_WHOLE_read(self):
        self.assertIsNone(self._read([[['h'], ['a'], ['b']], None])[0])

    def test_a_sheet_still_full_at_the_cap_is_REFUSED_not_cut(self):
        full = [['x']] * 3
        values, calls = self._read([full] * sheets._SPENDING_MAX_PAGES)
        self.assertIsNone(values)
        self.assertEqual(len(calls), sheets._SPENDING_MAX_PAGES)

    def test_the_live_page_is_the_old_range(self):
        self.assertEqual(sheets._SPENDING_PAGE_ROWS, 5000)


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

    def test_rows_ON_the_boundary_dates_count_and_one_day_outside_does_not(self):
        self._store(OLDER, [('lo', 10), ('hi', 12), ('out', 13)])
        report = self._missing(self._src(NEWER, [('a', 10), ('b', 12)]))
        self.assertEqual([m[0] for m in report.missing_from_newer], ['lo', 'hi'])

    def test_a_newer_export_with_a_SHORTER_range_judges_only_its_own_dates(self):
        self._store(OLDER, [('t10', 10), ('t11', 11), ('t12', 12)])
        report = self._missing(self._src(NEWER, [('t11', 11), ('x', 12)]))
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

    def test_a_file_name_with_no_date_judges_nothing(self):
        self._store(OLDER, [('t1', 10)])
        report = self._missing(self._src('export.xlsx', [('x', 10)]))
        self.assertEqual(report.missing_from_newer, [])

    def test_report_mode_names_the_same_rows_and_writes_nothing(self):
        report = self._missing(self._src(OLDER, [('t1', 10), ('t2', 11)]),
                               self._src(NEWER, [('t1', 10), ('t3', 11)]))
        self.assertEqual([m[0] for m in report.missing_from_newer], ['t2'])
        self.assertEqual(BursarySpendTxn.objects.count(), 0)
