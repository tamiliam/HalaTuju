"""Vircle spending import — S1 (docs/plans/2026-09-10-sponsor-spending-roadmap.md).

Fixtures use INVENTED merchants, wallets and names. The real corpus lives outside the repo and
carries student names and wallet ids; the one test that reads it SKIPS when it is absent, so CI
never depends on it.

Each test names the measured fact it protects. The corpus figures quoted throughout are from
`docs/plans/2026-09-09-sponsor-spending-reports-brief.md` §0b.
"""
import os
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.courses.models import PartnerOrganisation, StudentProfile
from apps.scholarship import spending_import as si
from apps.scholarship.models import (
    BursarySpendTxn, Programme, ScholarshipApplication, ScholarshipCohort,
)

D = Decimal
_SEQ = {'n': 0}

#: The real corpus, if this machine has it. Never committed.
CORPUS_DIR = r'C:\Users\tamil\Downloads\spending'

# The three header rows Vircle has actually shipped, in the order they appeared.
HEADER_A = ['transaction_date', 'wallet_id', 'BrightPath name', 'transaction_id', 'Sender',
            'Receiver', 'duitnow_type', 'Entry Type', 'TX Type', 'amount', 'Status']
HEADER_B = ['transaction_date', 'wallet_id', 'transaction_id', 'Wallet User', 'Child User',
            'Receiver', 'duitnow_type', 'Entry Type', 'TX Type', 'amount', 'Status']
HEADER_C = ['transaction_date', 'wallet_id', 'transaction_id', 'Wallet User', 'Child User',
            'Merchant Name', 'duitnow_type', 'Entry Type', 'TX Type', 'amount', 'Status']

MERCHANT_QR = 'STATIC_MERCHANT_QR_CODE_DUITNOW'


def row_c(txn_id, wallet, *, merchant='TEST CAFE', amount=5, when='30 Aug 2026',
          child='null', duitnow=MERCHANT_QR, tx='Spend', status='00', entry='CREDIT'):
    return [when, wallet, txn_id, 'Test Holder', child, merchant, duitnow, entry, tx,
            amount, status]


def make_org(code='spend-bp'):
    return PartnerOrganisation.objects.create(code=code, name='BrightPath')


def make_cohort(org):
    programme, _ = Programme.objects.get_or_create(
        organisation=org, code=f'{org.code}-prog', defaults={'name_en': 'Bursary'})
    return ScholarshipCohort.objects.create(
        code=f'{org.code}-c', name='B40', year=2026, owning_organisation=org,
        programme=programme)


def make_app(cohort, org, wallet, *, status='awarded'):
    _SEQ['n'] += 1
    i = _SEQ['n']
    prof = StudentProfile.objects.create(
        supabase_user_id=f'spend-stud-{i}', nric=f'{i:06d}-14-{i:04d}',
        name=f'Student {i}', contact_phone=f'01{i:08d}')
    return ScholarshipApplication.objects.create(
        cohort=cohort, profile=prof, owning_organisation=org, status=status,
        chosen_pathway='matric', award_amount=D('2000'), vircle_id=wallet)


# ── the parser ────────────────────────────────────────────────────────────────

class TestColumnResolution(TestCase):
    """The layout has drifted four times in eight weeks. Every past shape must still load."""

    def test_all_three_real_header_variants_resolve(self):
        for header in (HEADER_A, HEADER_B, HEADER_C):
            indexes, _ = si.resolve_columns(header)
            self.assertIn('merchant', indexes)
            self.assertIn('holder_name', indexes)

    def test_merchant_reads_from_either_name(self):
        a, _ = si.resolve_columns(HEADER_B)      # 'Receiver'
        c, _ = si.resolve_columns(HEADER_C)      # 'Merchant Name'
        self.assertEqual(HEADER_B[a['merchant']], 'Receiver')
        self.assertEqual(HEADER_C[c['merchant']], 'Merchant Name')

    def test_header_matching_ignores_case_and_spacing(self):
        header = list(HEADER_C)
        header[5] = '  MERCHANT   name '
        indexes, _ = si.resolve_columns(header)
        self.assertEqual(indexes['merchant'], 5)

    def test_a_missing_required_column_refuses_the_file_and_names_it(self):
        """⚠ THE ONE FAILURE THAT CAN MISATTRIBUTE MONEY. It must stop, not guess."""
        header = [h for h in HEADER_C if h != 'wallet_id']
        with self.assertRaises(si.UnreadableReport) as ctx:
            si.resolve_columns(header)
        self.assertIn('wallet_id', str(ctx.exception))

    def test_a_renamed_column_is_refused_not_silently_dropped(self):
        header = ['Merchant' if h == 'Merchant Name' else h for h in HEADER_C]
        with self.assertRaises(si.UnreadableReport):
            si.resolve_columns(header)

    def test_an_unknown_extra_column_is_reported_but_the_file_still_loads(self):
        header = HEADER_C + ['some_new_vircle_column']
        _, unknown = si.resolve_columns(header)
        self.assertEqual(unknown, ['some_new_vircle_column'])

    def test_sender_is_known_and_not_reported(self):
        """It existed in the two oldest reports and was dropped. Reporting it every run is noise."""
        _, unknown = si.resolve_columns(HEADER_A)
        self.assertEqual(unknown, [])


class TestAmountParsing(TestCase):
    """⚠ 1,280 real amounts are numbers and 88 are the string 'RM26.90'. Both, or 88 vanish."""

    def test_numbers_and_currency_strings_both_parse(self):
        self.assertEqual(si.parse_amount(2), D('2.00'))
        self.assertEqual(si.parse_amount(12.4), D('12.40'))
        self.assertEqual(si.parse_amount('RM26.90'), D('26.90'))
        self.assertEqual(si.parse_amount('RM1,234.50'), D('1234.50'))
        self.assertEqual(si.parse_amount(' rm 3.00 '), D('3.00'))

    def test_it_returns_decimal_never_float(self):
        """Money is summed and shown to a sponsor; float drift is not acceptable here."""
        self.assertIsInstance(si.parse_amount(0.1), Decimal)

    def test_unparseable_returns_none_so_the_caller_can_COUNT_it(self):
        for bad in (None, '', 'n/a', 'RM', True):
            self.assertIsNone(si.parse_amount(bad), bad)


class TestDateParsing(TestCase):
    """⚠ The two oldest reports carry a time of day; the rest do not."""

    def test_both_real_formats_parse_and_the_time_is_dropped(self):
        self.assertEqual(si.parse_txn_date('30 Aug 2026'), date(2026, 8, 30))
        self.assertEqual(si.parse_txn_date('5 Jul 2026, 15:14:59'), date(2026, 7, 5))
        self.assertEqual(si.parse_txn_date(datetime(2026, 7, 5, 15, 14)), date(2026, 7, 5))

    def test_unparseable_returns_none(self):
        self.assertIsNone(si.parse_txn_date('sometime last week'))

    def test_SEPT_parses(self):
        """⚠⚠ THE BUG THIS CLASS EXISTED FOR AND DID NOT CATCH (2026-09-12).

        `%b` wants exactly `Sep`, `%B` wants exactly `September`. The corpus writes **`Sept`**,
        which matches NEITHER — so every September row returned `None`, was counted as an
        unparsed date, and **was never stored**. It went unnoticed for eleven days because
        September is the ONE English month whose everyday short form is four letters: the file
        held 230 rows to 6 September and the screen showed 9, stopping at 31 August.

        The owner found it by comparing the sheet against the screen. The tests above did not,
        because they asserted the two spellings the corpus happened to use in JULY AND AUGUST.
        """
        self.assertEqual(si.parse_txn_date('1 Sept 2026'), date(2026, 9, 1))
        self.assertEqual(si.parse_txn_date('6 Sept 2026'), date(2026, 9, 6))

    def test_EVERY_MONTH_IN_EVERY_SPELLING_A_PERSON_MIGHT_WRITE(self):
        """⚠ ENUMERATED, NOT SAMPLED. A sampled test is exactly what missed `Sept`: the sample
        was "the spellings we have seen so far", which is a statement about the past. This walks
        all twelve months through every abbreviation length, so the next four-letter surprise
        fails here instead of on production."""
        names = ('January', 'February', 'March', 'April', 'May', 'June',
                 'July', 'August', 'September', 'October', 'November', 'December')
        for month, name in enumerate(names, start=1):
            for length in range(3, len(name) + 1):
                word = name[:length]
                for spelling in (word, word.upper(), word.lower()):
                    self.assertEqual(
                        si.parse_txn_date(f'7 {spelling} 2026'), date(2026, month, 7),
                        f'{spelling!r} did not parse')

    def test_a_word_that_merely_STARTS_like_a_month_is_not_a_date(self):
        """⚠ The lazy repair — compare the first three letters — turns `Marble` into March and
        would read a merchant name as a date. The whole word has to be a PREFIX of the month."""
        for text in ('7 Marble 2026', '7 Augment 2026', '7 Maybe 2026', '7 Dec0 2026'):
            self.assertIsNone(si.parse_txn_date(text), text)

    def test_the_normaliser_leaves_a_date_that_already_worked_alone(self):
        """The repair must not move any date that parsed before it existed."""
        self.assertEqual(si.parse_txn_date('2026-09-01'), date(2026, 9, 1))
        self.assertEqual(si.parse_txn_date('01/09/2026'), date(2026, 9, 1))
        self.assertEqual(si.parse_txn_date('5 Jul 2026, 15:14:59'), date(2026, 7, 5))


class TestRowFacts(TestCase):
    def test_child_user_null_is_not_a_child_but_a_name_is(self):
        """⚠ Vircle writes an absent Child User as the literal string 'null'."""
        rows, _ = si.rows_from_values(
            HEADER_C, [row_c('t1', '8000400170001'), row_c('t2', '8000400170001', child='A Child')],
            'f.xlsx')
        self.assertFalse(rows[0].spender_is_child)
        self.assertTrue(rows[1].spender_is_child)

    def test_person_transfer_comes_from_duitnow_type_never_from_the_name(self):
        """⚠ Half the real merchants are people's names. Name-shape matching would file a
        student's daily meals as money sent to a friend."""
        rows, _ = si.rows_from_values(HEADER_C, [
            row_c('t1', '8000400170001', merchant='AZMI BIN BAKAR'),
            row_c('t2', '8000400170001', merchant='99 SPEEDMART',
                  duitnow=si.DUITNOW_P2P),
        ], 'f.xlsx')
        self.assertFalse(rows[0].is_person_transfer)   # a person's NAME, but a shop
        self.assertTrue(rows[1].is_person_transfer)    # a shop's name, but a person

    def test_a_spend_is_read_from_duitnow_type_not_tx_type_or_entry_type(self):
        """⚠ TD-799: both words drift. A merchant QR row is a spend whatever they say."""
        rows, _ = si.rows_from_values(HEADER_C, [
            row_c('t1', '8000400170001', tx='Spend', entry='CREDIT'),
            row_c('t2', '8000400170001', tx='Received', entry='DEBIT'),
        ], 'f.xlsx')
        self.assertTrue(rows[0].is_spend)
        self.assertTrue(rows[1].is_spend)

    def test_merchant_and_wallet_are_normalised(self):
        rows, _ = si.rows_from_values(
            HEADER_C, [row_c('t1', ' 8000-4001 70001 ', merchant='99  Speedmart ')], 'f.xlsx')
        self.assertEqual(rows[0].merchant, '99 SPEEDMART')
        self.assertEqual(rows[0].wallet_id, '8000400170001')

    def test_blank_rows_are_skipped_but_nothing_else_is(self):
        rows, _ = si.rows_from_values(
            HEADER_C, [row_c('t1', '8000400170001'), [None] * 11], 'f.xlsx')
        self.assertEqual(len(rows), 1)


# ── the ingest ────────────────────────────────────────────────────────────────

class TestIngest(TestCase):
    def setUp(self):
        self.org = make_org()
        self.cohort = make_cohort(self.org)
        self.wallet = '8000400170001'
        self.app = make_app(self.cohort, self.org, self.wallet)

    def _ingest(self, value_rows, *, apply=False, header=None):
        rows, unknown = si.rows_from_values(header or HEADER_C, value_rows, 'f.xlsx')
        return si.ingest([('f.xlsx', rows, unknown)], apply=apply)

    def test_report_mode_writes_NOTHING(self):
        """⚠ Read-only BY CONSTRUCTION, not by intent."""
        report = self._ingest([row_c('t1', self.wallet)])
        self.assertEqual(report.rows_stored, 1)          # it would have stored one
        self.assertEqual(BursarySpendTxn.objects.count(), 0)   # and it stored none

    def test_apply_stores_and_joins_to_the_student(self):
        self._ingest([row_c('t1', self.wallet, amount='RM26.90')], apply=True)
        txn = BursarySpendTxn.objects.get(txn_id='t1')
        self.assertEqual(txn.application_id, self.app.id)
        self.assertEqual(txn.amount, D('26.90'))
        self.assertEqual(txn.category, '')               # the sorter has not run
        self.assertEqual(txn.decided_by, '')

    def test_running_twice_stores_nothing_the_second_time(self):
        self._ingest([row_c('t1', self.wallet)], apply=True)
        report = self._ingest([row_c('t1', self.wallet)], apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 1)
        self.assertEqual(report.rows_stored, 0)
        self.assertEqual(report.rows_already_stored, 1)

    def test_an_identical_repeat_across_files_is_counted_and_stored_once(self):
        """⚠ 186 real rows repeated when the 2 Aug export ran a week early."""
        report = self._ingest([row_c('t1', self.wallet), row_c('t1', self.wallet)], apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 1)
        self.assertEqual(report.repeats_identical, 1)
        self.assertFalse(report.repeats_conflicting)

    def test_a_repeat_that_DISAGREES_is_reported_and_not_stored(self):
        """⚠ A restated figure is a correction. Keeping the first copy silently freezes the
        wrong number into a sponsor's chart."""
        report = self._ingest(
            [row_c('t1', self.wallet, amount=5), row_c('t1', self.wallet, amount=50)], apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 1)
        self.assertEqual(len(report.repeats_conflicting), 1)
        self.assertTrue(report.needs_attention)

    def test_an_unknown_wallet_is_skipped_and_named(self):
        report = self._ingest([row_c('t1', '8000400179999')], apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 0)
        self.assertEqual(report.unknown_wallets, {'8000400179999': 1})
        self.assertTrue(report.needs_attention)

    def test_a_wallet_claimed_by_two_students_is_skipped_not_guessed(self):
        """⚠ Two siblings on one parent-held account. Picking either files one student's
        spending against the other."""
        make_app(self.cohort, self.org, self.wallet)
        report = self._ingest([row_c('t1', self.wallet)], apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 0)
        self.assertIn(self.wallet, report.ambiguous_wallets)
        self.assertTrue(report.needs_attention)

    def test_an_unparseable_amount_is_counted_never_silently_dropped(self):
        """⚠ The fault this whole module was written against: a silent skip under-reported the
        real corpus by RM621 and nothing looked wrong."""
        report = self._ingest([row_c('t1', self.wallet, amount='n/a')], apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 0)
        self.assertEqual(len(report.unparsed_amount), 1)
        self.assertTrue(report.needs_attention)

    def test_a_funded_student_with_no_wallet_is_a_separate_finding(self):
        """⚠ 'We do not know this wallet' and 'we hold no wallet for this student' are opposite
        faults with different fixes."""
        make_app(self.cohort, self.org, '')
        report = self._ingest([row_c('t1', self.wallet)])
        self.assertEqual(len(report.students_without_wallet), 1)
        self.assertFalse(report.unknown_wallets)

    def test_a_closed_student_with_no_wallet_is_not_a_finding(self):
        make_app(self.cohort, self.org, '', status='closed')
        report = self._ingest([row_c('t1', self.wallet)])
        self.assertFalse(report.students_without_wallet)

    def test_non_spend_rows_are_stored_and_excluded_from_the_spend_total(self):
        """⚠ Two real rows are RECEIVED. Dropping them at import would make the table unable to
        answer a question we were handed the data for."""
        report = self._ingest([
            row_c('t1', self.wallet, amount=5, tx='Spend'),
            row_c('t2', self.wallet, amount=7, tx='Received', entry='DEBIT', duitnow=si.DUITNOW_P2P),
        ], apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 2)
        self.assertEqual(report.spend_rows, 1)
        self.assertEqual(report.spend_total, D('5.00'))

    def test_coverage_comes_from_the_dates_inside_not_the_file_name(self):
        """⚠ The 26 July report covers FOURTEEN days. A missing file is not a missing week."""
        report = self._ingest([
            row_c('t1', self.wallet, when='13 Jul 2026'),
            row_c('t2', self.wallet, when='26 Jul 2026'),
        ])
        self.assertEqual(report.coverage_from, date(2026, 7, 13))
        self.assertEqual(report.coverage_to, date(2026, 7, 26))

    def test_a_clean_run_needs_no_attention(self):
        report = self._ingest([row_c('t1', self.wallet)], apply=True)
        self.assertFalse(report.needs_attention)


class TestCommandWiring(TestCase):
    """⚠ A unit test on a helper does not prove the helper is CALLED. This drives the real
    command over a real file, which is the test that would actually have failed."""

    def setUp(self):
        self.org = make_org()
        self.cohort = make_cohort(self.org)
        self.app = make_app(self.cohort, self.org, '8000400170001')

    def _write_xlsx(self, path, header, rows):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(header)
        for row in rows:
            ws.append(row)
        wb.save(path)

    def test_the_command_reads_a_file_and_report_mode_writes_nothing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'report.xlsx')
            self._write_xlsx(path, HEADER_C, [row_c('t1', '8000400170001', amount='RM9.60')])
            call_command('ingest_spending', file=[path])
            self.assertEqual(BursarySpendTxn.objects.count(), 0)
            call_command('ingest_spending', file=[path], apply=True)
            self.assertEqual(BursarySpendTxn.objects.get().amount, D('9.60'))


class TestWhichFilesToRead(TestCase):
    """⚠ S2's central rule: NEW OR CHANGED, with no state of our own (owner ruling, option C)."""

    def setUp(self):
        self.org = make_org()
        self.cohort = make_cohort(self.org)
        self.wallet = '8000400170001'
        self.app = make_app(self.cohort, self.org, self.wallet)

    def _store(self, name, txn_id='t1'):
        rows, unknown = si.rows_from_values(HEADER_C, [row_c(txn_id, self.wallet)], name)
        si.ingest([(name, rows, unknown)], apply=True)

    def test_a_file_we_have_never_read_is_read(self):
        listing = [('id1', 'new.xlsx', timezone.now())]
        self.assertEqual(si.files_needing_read(listing), listing)

    def test_a_file_we_have_read_and_that_has_not_changed_is_SKIPPED(self):
        self._store('seen.xlsx')
        older = timezone.now() - timedelta(days=1)
        self.assertEqual(si.files_needing_read([('id1', 'seen.xlsx', older)]), [])

    def test_a_file_EDITED_SINCE_WE_READ_IT_is_read_again(self):
        """⚠ The case a seen-list would silently miss. The owner edited one of these files on
        2026-09-10 to remove 186 duplicated rows; the officer may fix a wrong amount next."""
        self._store('edited.xlsx')
        later = timezone.now() + timedelta(hours=1)
        self.assertEqual(len(si.files_needing_read([('id1', 'edited.xlsx', later)])), 1)

    def test_a_file_that_stored_nothing_is_read_again_and_that_is_honest(self):
        """An all-duplicate export leaves no record, so we have no evidence we ever read it."""
        listing = [('id1', 'all-duplicates.xlsx', timezone.now())]
        self.assertEqual(si.files_needing_read(listing), listing)


class TestStalenessNudge(TestCase):
    """⚠ A forgotten manual upload fails silently, and an absent file looks exactly like a quiet
    week. This is the only thing that tells them apart."""

    def test_it_fires_on_the_threshold_and_every_multiple(self):
        self.assertTrue(si.should_nudge(14, 14))
        self.assertTrue(si.should_nudge(28, 14))
        self.assertTrue(si.should_nudge(42, 14))

    def test_it_stays_quiet_before_the_threshold_and_between_multiples(self):
        for days in (0, 1, 13, 15, 27):
            self.assertFalse(si.should_nudge(days, 14), days)

    def test_nothing_imported_EVER_is_not_a_nudge(self):
        """That is a system nobody has started, not one that has gone quiet."""
        self.assertFalse(si.should_nudge(None, 14))
        self.assertIsNone(si.days_since_last_report())


class TestDriveMode(TestCase):
    """The Drive adapter. The live call cannot be made from a laptop, so the seam is mocked —
    what is proven here is the WIRING and the silence rules, not Drive itself."""

    def setUp(self):
        self.org = make_org()
        self.cohort = make_cohort(self.org)
        self.app = make_app(self.cohort, self.org, '8000400170001')

    def _drive(self, listing, values):
        return mock.patch.multiple(
            'apps.scholarship.sheets',
            spending_reports_in=mock.Mock(return_value=listing),
            read_spending_report=mock.Mock(return_value=values))

    def test_drive_rows_go_through_the_SAME_parser_as_a_local_file(self):
        listing = [('id1', '2026-08-30 Usage Report.xlsx', timezone.now())]
        values = [HEADER_C, row_c('t1', '8000400170001', amount='RM9.60')]
        with self._drive(listing, values):
            call_command('ingest_spending', drive=True, apply=True, no_email=True)
        self.assertEqual(BursarySpendTxn.objects.get().amount, D('9.60'))

    def test_THE_REPORT_REACHES_THE_LOG_and_a_finding_raises_its_level(self):
        """⚠⚠ FOUND BY A SILENT BITE (2026-09-12). Deleting the log line failed nothing.

        Under cron this command's stdout is captured into the HTTP response body, which Cloud
        Scheduler reads and throws away — so on the live service the report existed NOWHERE a
        person could reach. When the owner asked why five students had no spending, the answer
        (unknown wallets? unparsed dates?) had already been discarded by every run that could
        have said it. The alert email only fires when something needs attention, and a QUESTION
        is not always a fault.

        WARNING when a human is wanted, so a severity filter finds it; INFO otherwise.
        """
        listing = [('id1', '2026-08-30 Usage Report.xlsx', timezone.now())]
        clean = [HEADER_C, row_c('t1', '8000400170001')]
        with self._drive(listing, clean):
            with self.assertLogs(
                    'apps.scholarship.management.commands.ingest_spending', level='INFO') as caught:
                call_command('ingest_spending', drive=True, apply=True, no_email=True)
        self.assertTrue(any('rows stored' in line for line in caught.output), caught.output)
        self.assertTrue(any(line.startswith('INFO') for line in caught.output), caught.output)

        BursarySpendTxn.objects.all().delete()
        # An unknown wallet is a finding, so the same report must arrive at WARNING.
        dirty = [HEADER_C, row_c('t2', '9999999999999')]
        with self._drive(listing, dirty):
            with self.assertLogs(
                    'apps.scholarship.management.commands.ingest_spending', level='INFO') as caught:
                call_command('ingest_spending', drive=True, apply=True, no_email=True)
        self.assertTrue(any(line.startswith('WARNING') for line in caught.output), caught.output)
        self.assertTrue(any('9999999999999' in line for line in caught.output), caught.output)

    def test_reread_reads_a_file_we_have_ALREADY_imported(self):
        """⚠ THE RECOVERY DOOR. Fixing a parser does not bring back the rows it dropped: the file
        is already marked read, so the nightly rule skips it until somebody edits the sheet. This
        is how the September blackout was recovered."""
        listing = [('id1', '2026-08-30 Usage Report.xlsx', timezone.now())]
        values = [HEADER_C, row_c('t1', '8000400170001')]
        with self._drive(listing, values):
            call_command('ingest_spending', drive=True, apply=True, no_email=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 1)

        # A second ordinary run sees nothing new — the file is unchanged.
        later = [HEADER_C, row_c('t1', '8000400170001'), row_c('t2', '8000400170001')]
        with self._drive(listing, later):
            call_command('ingest_spending', drive=True, apply=True, no_email=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 1)

        # --reread looks again, and the row the parser had missed lands.
        with self._drive(listing, later):
            call_command('ingest_spending', drive=True, apply=True, no_email=True, reread=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 2)

    def test_a_quiet_day_does_nothing_and_sends_nothing(self):
        """⚠ Most days there is genuinely nothing to do, and the job must be silent about it."""
        with self._drive([], []):
            with mock.patch('apps.scholarship.emails.send_spending_alert_email') as send:
                call_command('ingest_spending', drive=True, apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 0)
        send.assert_not_called()

    def test_a_STANDING_finding_does_not_email_on_every_quiet_day(self):
        """⚠ THE TEST A SILENT BITE-CHECK ASKED FOR. Removing the quiet-day guard changed no
        assertion, so I asked what it actually protects. This: a funded student with no wallet is
        a STANDING condition, true every day until somebody fixes it. Without the guard, a Drive
        run with nothing new still builds a report, still finds that student, and emails about
        them — every single day, for ever. That is the all-clear email the owner refused, wearing
        a finding's clothes."""
        make_app(self.cohort, self.org, '')          # funded, no wallet recorded
        with self._drive([], []):
            with mock.patch('apps.scholarship.emails.send_spending_alert_email') as send:
                call_command('ingest_spending', drive=True, apply=True)
        send.assert_not_called()

    def test_a_quiet_day_says_so_and_prints_no_report(self):
        from io import StringIO
        out = StringIO()
        with self._drive([], []):
            call_command('ingest_spending', drive=True, apply=True, no_email=True, stdout=out)
        text = out.getvalue()
        self.assertIn('nothing new to read', text)
        self.assertNotIn('rows seen', text)

    def test_a_clean_run_with_new_data_sends_NO_all_clear(self):
        listing = [('id1', '2026-08-30 Usage Report.xlsx', timezone.now())]
        values = [HEADER_C, row_c('t1', '8000400170001')]
        with self._drive(listing, values):
            with mock.patch('apps.scholarship.emails.send_spending_alert_email') as send:
                call_command('ingest_spending', drive=True, apply=True)
        self.assertEqual(BursarySpendTxn.objects.count(), 1)
        send.assert_not_called()

    def test_a_finding_DOES_send_one_email(self):
        listing = [('id1', '2026-08-30 Usage Report.xlsx', timezone.now())]
        values = [HEADER_C, row_c('t1', '8000400179999')]        # a wallet we do not know
        with self._drive(listing, values):
            with mock.patch('apps.scholarship.emails.send_spending_alert_email') as send:
                call_command('ingest_spending', drive=True, apply=True)
        self.assertEqual(send.call_count, 1)

    def test_an_unreadable_export_is_reported_and_the_run_continues(self):
        listing = [('id1', '2026-08-30 Usage Report.xlsx', timezone.now())]
        broken = [[h for h in HEADER_C if h != 'wallet_id'], []]
        with self._drive(listing, broken):
            report_sources, unreadable, failed_reads = si.drive_sources('any/folder')
        self.assertEqual(report_sources, [])
        self.assertEqual(len(unreadable), 1)
        self.assertIn('wallet_id', unreadable[0][1])
        self.assertEqual(failed_reads, [])

    def test_a_drive_failure_returns_nothing_rather_than_raising(self):
        """⚠ Best-effort, the same contract as the guide fetch: a Drive hiccup breaks nothing."""
        with mock.patch('apps.scholarship.sheets.spending_reports_in', return_value=[]):
            sources, unreadable, failed_reads = si.drive_sources('missing/folder')
        self.assertEqual((sources, unreadable, failed_reads), ([], [], []))


class TestFailedReadIsAFinding(TestCase):
    """TD-242. On 2026-09-11 a listed export's read failed, was skipped like an empty sheet, and
    the run printed APPLIED 63 payments short. A failed read is a NAMED finding; empty is not."""

    GOOD, LOST = '2026-08-30 Usage Report', '2026-09-06 Usage Report'

    def setUp(self):
        self.org = make_org()
        self.cohort = make_cohort(self.org)
        self.app = make_app(self.cohort, self.org, '8000400170001')
        self.listing = [('id-good', self.GOOD, timezone.now()),
                        ('id-lost', self.LOST, timezone.now())]

    def test_the_sheets_seam_tells_a_failed_read_from_an_empty_sheet(self):
        from apps.scholarship import sheets
        import google.auth.exceptions
        dwd = 'halatuju-meet@example-project.iam.gserviceaccount.com'
        # A keyless build that FAILS: the runtime identity cannot be found, so the read RAISES
        # inside the seam. TD-329 (2026-10-04) deleted the key path this test was first written
        # against; it now drives the only path there is. Expectations unchanged.
        with self.settings(GOOGLE_DWD_SERVICE_ACCOUNT=dwd), \
                mock.patch('google.auth.default', side_effect=(
                    google.auth.exceptions.DefaultCredentialsError('no runtime identity'))):
            self.assertIsNone(sheets.read_spending_report('id-lost'))
            self.assertEqual(sheets.read_sheet_values('id-lost', 'A1:B2'), [],
                             'the general reader keeps its [] contract')
        api = mock.Mock()
        api.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {}
        # TD-799 review round 1: the read asks the sheet for its GRID size before paging.
        api.spreadsheets.return_value.get.return_value.execute.return_value = {
            'sheets': [{'properties': {'title': 'Sheet1', 'gridProperties': {'rowCount': 1000}}}]}
        with self.settings(GOOGLE_DWD_SERVICE_ACCOUNT=dwd), \
                mock.patch('google.auth.default', return_value=(mock.Mock(), 'p')), \
                mock.patch('google.auth.iam.Signer'), \
                mock.patch('google.oauth2.service_account.Credentials'), \
                mock.patch('googleapiclient.discovery.build', return_value=api):
            self.assertEqual(sheets.read_spending_report('id-empty'), [])

    def _run(self, reads, **kw):
        from io import StringIO
        out = StringIO()
        reader = mock.Mock(side_effect=lambda file_id: reads[file_id])
        with mock.patch.multiple('apps.scholarship.sheets',
                                 spending_reports_in=mock.Mock(return_value=self.listing),
                                 read_spending_report=reader), \
                mock.patch('apps.scholarship.emails.send_spending_alert_email') as send:
            call_command('ingest_spending', drive=True, apply=True, stdout=out, **kw)
        return out.getvalue(), send

    def test_a_listed_file_whose_read_FAILED_is_named_and_needs_attention(self):
        good = [HEADER_C, row_c('t1', '8000400170001')]
        text, send = self._run({'id-good': good, 'id-lost': None})
        self.assertEqual(BursarySpendTxn.objects.count(), 1, 'the readable file still loads')
        self.assertIn('FILES LISTED BUT NOT READ', text)
        self.assertIn(self.LOST, text)
        self.assertIn('NEEDS ATTENTION', text)
        self.assertNotIn('(APPLIED)', text, 'never a bare APPLIED while short')
        self.assertIn('PARTLY APPLIED - SHORT: 1 listed file(s)', text)
        self.assertEqual(send.call_count, 1)
        self.assertTrue(any(self.LOST in line for line in send.call_args[0][0]))
        report = si.IngestReport(failed_reads=[self.LOST])
        self.assertTrue(report.needs_attention)

    def test_the_ONLY_listed_file_failing_is_not_a_quiet_day(self):
        self.listing = self.listing[1:]
        text, send = self._run({'id-lost': None})
        self.assertNotIn('nothing new to read', text)
        self.assertIn(self.LOST, text)
        self.assertEqual(send.call_count, 1)

    def test_an_EMPTY_sheet_is_still_skipped_quietly(self):
        self.listing = self.listing[1:]
        text, send = self._run({'id-lost': []})
        self.assertIn('nothing new to read', text)
        self.assertNotIn('FILES LISTED BUT NOT READ', text)
        send.assert_not_called()


class TestCronRegistration(TestCase):
    """⚠ A job in the registry that `call_command` cannot invoke is a job that fails at 3am."""

    def test_the_spending_job_is_registered_with_its_flags(self):
        from apps.scholarship.views import CronRunView
        self.assertEqual(CronRunView.JOBS['spending-ingest'],
                         ('ingest_spending', ('--drive', '--apply')))

    def test_every_registered_job_is_a_real_command(self):
        from django.core.management import get_commands
        from apps.scholarship.views import CronRunView
        known = get_commands()
        for slug, entry in CronRunView.JOBS.items():
            name = entry[0] if isinstance(entry, tuple) else entry
            self.assertIn(name, known, f'{slug} -> {name}')

    def test_the_cron_ENDPOINT_can_actually_invoke_it(self):
        """⚠ Checking the registry entry is not the same as checking it RUNS. `call_command`
        takes a name and arguments, so a tuple left unhandled would fail at 3am, in a job whose
        whole job is to be silent."""
        with self.settings(CRON_SECRET='test-secret'):
            with mock.patch('apps.scholarship.sheets.spending_reports_in', return_value=[]):
                res = self.client.post('/api/v1/internal/cron/spending-ingest/',
                                       data='{}', content_type='application/json',
                                       HTTP_X_CRON_SECRET='test-secret')
        self.assertEqual(res.status_code, 200)
        self.assertNotIn('error', res.json())

    def test_a_plain_string_job_still_works_unchanged(self):
        """The tuple support is ADDITIVE — every other job is a bare name."""
        with self.settings(CRON_SECRET='test-secret'):
            with mock.patch('apps.scholarship.services.send_application_reminders',
                            return_value=None, create=True):
                res = self.client.post('/api/v1/internal/cron/application-reminders/',
                                       data='{}', content_type='application/json',
                                       HTTP_X_CRON_SECRET='test-secret')
        self.assertEqual(res.status_code, 200)


class TestSpendingFilenameGuard(TestCase):
    """⚠ THE GUARD THAT STOPS US READING OUR OWN OUTPUT. S4 files a Gemini-written summary back
    into the same tree; without this the next run would parse it as a Vircle report."""

    def test_a_real_export_name_is_accepted(self):
        from apps.scholarship.sheets import _SPENDING_FILENAME_RE
        self.assertTrue(_SPENDING_FILENAME_RE.match(
            '2026-08-30 BrightPath Bursary_Bursary Usage Report_Table'))

    def test_our_own_summary_is_REFUSED(self):
        from apps.scholarship.sheets import _SPENDING_FILENAME_RE
        for ours in ('2026-08-30 Spending summary',
                     'Spending summary 2026-08-30',
                     'Weekly summary for sponsors'):
            self.assertFalse(_SPENDING_FILENAME_RE.match(ours), ours)

    def test_it_does_not_hard_code_the_tenant_brand(self):
        """A second tenant's export carries its own programme name."""
        from apps.scholarship.sheets import _SPENDING_FILENAME_RE
        self.assertTrue(_SPENDING_FILENAME_RE.match(
            '2026-08-30 Sabah Bursary_Bursary Usage Report_Table'))

    def test_THE_LISTING_ACTUALLY_APPLIES_IT(self):
        """⚠ THE TEST A SILENT BITE-CHECK ASKED FOR — the second time this lesson has landed.
        The three tests above prove the PATTERN is right and are blind to whether anything calls
        it: deleting the filter from `spending_reports_in` left them all green. A unit test on a
        helper does not prove the helper is used."""
        from apps.scholarship import sheets

        listing = {'files': [
            {'id': 'a', 'name': '2026-08-30 BrightPath Bursary_Bursary Usage Report_Table',
             'modifiedTime': '2026-08-30T10:00:00Z'},
            {'id': 'b', 'name': 'Spending summary 2026-08-30',      # OUR OWN OUTPUT
             'modifiedTime': '2026-08-31T10:00:00Z'},
        ]}
        drive = mock.MagicMock()
        drive.files.return_value.list.return_value.execute.return_value = listing
        with mock.patch.object(sheets, 'sheets_enabled', return_value=True), \
                mock.patch.object(sheets, '_drive_for_upload', return_value=drive), \
                mock.patch.object(sheets, '_find_folder_path', return_value='folder-id'):
            found = sheets.spending_reports_in('any/folder')
        self.assertEqual([name for _id, name, _m in found],
                         ['2026-08-30 BrightPath Bursary_Bursary Usage Report_Table'])


class TestRealCorpus(TestCase):
    """The acceptance criterion, run against the eight real exports when this machine has them.

    ⚠ SKIPS when the folder is absent — the corpus carries student names and wallet ids and is
    never committed, so CI must not depend on it. Applications are built FROM the wallets found
    in the files, so no real identity is needed to prove the whole path.
    """

    def test_the_eight_real_reports_reproduce_the_measured_figures(self):
        if not os.path.isdir(CORPUS_DIR):
            self.skipTest('real corpus not present on this machine')
        import glob
        paths = sorted(p for p in glob.glob(os.path.join(CORPUS_DIR, '*.xlsx'))
                       if not os.path.basename(p).startswith('~$'))
        if not paths:
            self.skipTest('no .xlsx in the corpus folder')

        sources = []
        wallets = set()
        for path in paths:
            rows, unknown = si.rows_from_xlsx(path)
            sources.append((os.path.basename(path), rows, unknown))
            wallets |= {r.wallet_id for r in rows if r.wallet_id}

        org = make_org(code='corpus-bp')
        cohort = make_cohort(org)
        for wallet in sorted(wallets):
            make_app(cohort, org, wallet)

        report = si.ingest(sources, apply=True)

        self.assertEqual(report.rows_stored, 1368, 'unique transactions')
        self.assertEqual(report.spend_rows, 1366, 'SPEND rows')
        self.assertEqual(report.spend_total, D('10650.22'), 'SPEND total')
        self.assertEqual(report.unparsed_amount, [], 'every amount must parse')
        self.assertEqual(report.unparsed_date, [], 'every date must parse')
        self.assertEqual(report.unknown_headers, set(), 'no unknown columns')
        self.assertEqual(report.coverage_from, date(2026, 7, 1))
        self.assertEqual(report.coverage_to, date(2026, 8, 30))
        self.assertEqual(
            BursarySpendTxn.objects.filter(spender_is_child=True).count(), 28,
            'parent-held wallets')
        self.assertEqual(
            BursarySpendTxn.objects.filter(is_person_transfer=True).count(), 2,
            'person-to-person rows')
