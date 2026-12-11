"""OCR-first S6 (2026-11-19): the TNB photo lane, the relaxed EPF cell read, the lane stamp.

Synthetic text only. Both new lanes sit behind settings switches that are OFF by default; every
refusal here must stay a refusal (None / 'unknown' → the AI read, exactly as before S6).
"""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings

from apps.scholarship import doc_parse_epf
from apps.scholarship.doc_parse import parse_by_labels, rules_parser_version
from apps.scholarship.doc_parse_tnb import parse_tnb_photo

# The full TNB bill as PHOTO OCR prints it: labels on their own lines, a bare "RM" line before
# each figure, no ALAMAT POS. Summary: 268.45 + 308.22 - 0.02 = 576.65.
_PHOTO = """Bil Elektrik Anda
Tenaga Nasional Berhad
Tarikh Bil
05 Mei 2026
Tempoh Bil
04.04.2026 - 03.05.2026
No. Invois
123456789012
AHMAD BIN TESTABU
12 JALAN UJIAN
TAMAN TEST
50000 KUALA LUMPUR
WP KUALA LUMPUR
Jumlah Perlu Dibayar
RM
576.65
Tunggakan
RM
268.45
Caj Semasa
RM
308.22
Penggenapan
RM
-0.02
Jumlah Bil
RM
576.65
Sila Bayar Sebelum
Butiran Caj
Caj Semasa
308.22
"""

_ON = override_settings(OCR_FIRST_TNB_PHOTO_ENABLED=True)


class TestTnbPhotoLane(SimpleTestCase):
    @_ON
    def test_photo_layout_locks_with_the_switch_on(self):
        r = parse_by_labels('electricity_bill', _PHOTO)
        self.assertEqual(r, {'name': 'AHMAD BIN TESTABU',
                             'address': '12 JALAN UJIAN, TAMAN TEST, 50000 KUALA LUMPUR, WP KUALA LUMPUR',
                             'amount': 'RM308.22', 'unpaid_balance': 'RM268.45',
                             'billing_period': '04.04.2026 03.05.2026', 'bill_date': '05 Mei 2026'})

    def test_switch_off_keeps_the_photo_on_ai(self):
        self.assertIsNone(parse_by_labels('electricity_bill', _PHOTO))
        self.assertEqual(rules_parser_version('electricity_bill', _PHOTO), '')

    def test_the_env_var_turns_the_lane_on_when_no_setting_exists(self):
        from apps.scholarship.doc_parse_tnb import PHOTO_SWITCH, lane_on
        with mock.patch.dict('os.environ', {PHOTO_SWITCH: '1'}):
            self.assertTrue(lane_on(PHOTO_SWITCH))
        with mock.patch.dict('os.environ', {PHOTO_SWITCH: '0'}):
            self.assertFalse(lane_on(PHOTO_SWITCH))

    def _refuses(self, text):
        self.assertIsNone(parse_tnb_photo(text))

    def test_a_summary_that_does_not_reconcile_refuses(self):
        self._refuses(_PHOTO.replace('Jumlah Bil\nRM\n576.65', 'Jumlah Bil\nRM\n577.65'))

    def test_swapped_arrears_and_charge_refuse_on_the_itemised_line(self):
        swapped = _PHOTO.replace('Tunggakan\nRM\n268.45\nCaj Semasa\nRM\n308.22',
                                 'Tunggakan\nRM\n308.22\nCaj Semasa\nRM\n268.45')
        self._refuses(swapped)

    def test_a_missing_itemised_charge_refuses(self):
        self._refuses(_PHOTO.replace('Butiran Caj\nCaj Semasa\n308.22\n', ''))

    def test_two_figures_in_one_zone_refuse(self):
        self._refuses(_PHOTO.replace('Caj Semasa\nRM\n308.22', 'Caj Semasa\nRM\n308.22\n12.00'))

    def test_a_large_rounding_refuses(self):
        self._refuses(_PHOTO.replace('-0.02', '-1.02').replace('576.65', '575.65'))

    def test_sabah_and_sarawak_stay_ai(self):
        self._refuses(_PHOTO + 'Sarawak\n')
        self._refuses(_PHOTO.replace('Tenaga Nasional Berhad', 'Tenaga Nasional Berhad\nSESB'))

    def test_a_garbled_or_missing_bill_date_refuses(self):
        self._refuses(_PHOTO.replace('05 Mei 2026', '05 Mei 2O26'))
        self._refuses(_PHOTO.replace('05 Mei 2026', '05 Mei 2016'))
        self._refuses(_PHOTO.replace('Tarikh Bil\n05 Mei 2026\n', ''))

    def test_a_stray_number_in_the_address_refuses(self):
        self._refuses(_PHOTO.replace('TAMAN TEST', 'TAMAN TEST\n0123456789'))

    def test_a_name_without_a_parentage_connector_refuses(self):
        self._refuses(_PHOTO.replace('AHMAD BIN TESTABU', 'AHMAD TESTABU'))

    def test_a_name_not_after_the_invoice_number_refuses(self):
        self._refuses(_PHOTO.replace('123456789012\n', 'SILA SEMAK\n'))

    def test_an_address_not_ending_on_postcode_or_state_refuses(self):
        self._refuses(_PHOTO.replace('WP KUALA LUMPUR\nJumlah', 'TINGKAT 3\nJumlah'))

    def test_a_missing_period_refuses(self):
        # Review round 1: with no period the bill date cannot be checked, so no lock.
        self._refuses(_PHOTO.replace('04.04.2026 - 03.05.2026', 'empat April'))

    def test_a_bill_date_away_from_the_period_end_refuses(self):
        # Review round 1 (MED-1): a misread year or month would flip the bill current / stale.
        self._refuses(_PHOTO.replace('05 Mei 2026', '05 Mei 2025'))
        self._refuses(_PHOTO.replace('05 Mei 2026', '05 Dis 2026'))
        self._refuses(_PHOTO.replace('05 Mei 2026', '02 Mei 2026'))     # before the period ends
        self._refuses(_PHOTO.replace('05 Mei 2026', '04 Jun 2026'))     # 32 days after
        self._refuses(_PHOTO.replace('05 Mei 2026', '31 Feb 2026'))     # no such day

    def test_a_bill_date_up_to_31_days_after_the_period_locks(self):
        self.assertEqual(parse_tnb_photo(_PHOTO.replace('05 Mei 2026', '03 Mei 2026'))['bill_date'],
                         '03 Mei 2026')
        self.assertEqual(parse_tnb_photo(_PHOTO.replace('05 Mei 2026', '03 Jun 2026'))['bill_date'],
                         '03 Jun 2026')

    def test_a_negative_current_charge_refuses(self):
        # Review round 1 (LOW-4): 626.67 - 50.00 - 0.02 = 576.65 reconciles, but a charge is never negative.
        self._refuses(_PHOTO.replace('268.45', '626.67').replace('308.22', '-50.00'))

    def test_a_label_line_inside_the_address_refuses(self):
        # Review round 1 (LOW-5): a digit-free bill label is never part of an address.
        for label in ('No. Akaun', 'Tarikh Bil', 'Jumlah'):
            self._refuses(_PHOTO.replace('TAMAN TEST', f'TAMAN TEST\n{label}'))

    # S6 item 4 rule (b): the OCR printed the Jumlah Bil figure BEFORE its label.
    _TOTAL_FIRST = ('Penggenapan\nRM\n-0.02\nRM\n576.65\nJumlah Bil\nSila Bayar Sebelum',
                    'Penggenapan\nRM\n-0.02\nJumlah Bil\nRM\n576.65\nSila Bayar Sebelum')

    def _total_first(self, rounding='-0.02', total='576.65'):
        before, after = self._TOTAL_FIRST
        self.assertIn(after, _PHOTO)
        return _PHOTO.replace(after, before.replace('-0.02', rounding).replace('576.65', total))

    @_ON
    def test_a_total_printed_before_its_label_locks(self):
        self.assertEqual(parse_by_labels('electricity_bill', self._total_first()),
                         parse_by_labels('electricity_bill', _PHOTO))

    def test_a_total_before_its_label_that_does_not_reconcile_refuses(self):
        self._refuses(self._total_first(total='577.65'))

    def test_two_figures_before_the_label_with_no_rounding_figure_refuse(self):
        # The first of the two must be rounding-sized; 1.00 + 575.63 is not "rounding, then total".
        self._refuses(self._total_first(rounding='1.00', total='577.67'))

    def test_a_figure_on_both_sides_of_the_label_refuses(self):
        # The rule only fires when the Jumlah Bil zone is empty; a second total keeps the refusal.
        self._refuses(self._total_first().replace('Jumlah Bil\n', 'Jumlah Bil\nRM\n576.65\n'))


class TestLaneSwitchValues(SimpleTestCase):
    """Review round 1 (LOW-1): only a real True or the text '1' / 'true' / 'yes' turns a lane on."""

    def test_setting_values(self):
        from apps.scholarship.doc_parse_tnb import PHOTO_SWITCH, lane_on
        for value, on in ((True, True), ('1', True), ('true', True), ('Yes', True), (False, False),
                          ('0', False), ('False', False), ('no', False), ('', False), (1, False)):
            with self.subTest(value=value), override_settings(**{PHOTO_SWITCH: value}):
                self.assertIs(lane_on(PHOTO_SWITCH), on)

    def test_env_text_values(self):
        from apps.scholarship.doc_parse_tnb import PHOTO_SWITCH, lane_on
        for value, on in (('TRUE', True), ('false', False), ('off', False)):
            with self.subTest(value=value), mock.patch.dict('os.environ', {PHOTO_SWITCH: value}):
                self.assertIs(lane_on(PHOTO_SWITCH), on)


class TestLaneStamp(SimpleTestCase):
    def test_format_a_lane_and_no_format_b_lane(self):
        from apps.scholarship.tests.test_doc_parse import _EXPRESS, _TNB
        self.assertEqual(rules_parser_version('electricity_bill', _TNB), 'electricity_parse tnb_a 1.2.0')
        # S6 item 5: the Express Payment screen (the old tnb_b lane) is not a bill and never locks.
        self.assertEqual(rules_parser_version('electricity_bill', _EXPRESS), '')

    @_ON
    def test_photo_lane_stamp(self):
        self.assertEqual(rules_parser_version('electricity_bill', _PHOTO),
                         'electricity_parse tnb_a_photo 1.2.0')

    def test_no_stamp_for_an_unread_bill_or_another_type(self):
        self.assertEqual(rules_parser_version('electricity_bill', 'CamScanner'), '')
        self.assertEqual(rules_parser_version('str', 'anything'), '')

    def test_the_read_records_the_lane_beside_a_rules_read(self):
        from apps.scholarship.tests.test_doc_parse import _TNB
        from apps.scholarship.vision import field_extraction as fe
        doc = SimpleNamespace(doc_type='electricity_bill')
        with mock.patch.object(fe, '_read_approval', side_effect=lambda d, ex, t, f: ex):
            ex = fe._read_labelled_doc(doc, {'error': '', 'text': _TNB}, None)
        self.assertEqual(ex['parser_version'], 'electricity_parse tnb_a 1.2.0')

    def test_a_gemini_filled_mixed_read_is_not_stamped(self):
        # Review round 1 (LOW-2): the unread EPF table filled by Gemini is not a rules read.
        from apps.scholarship.vision import field_extraction as fe
        ai = {'fields': {'contribution_status': 'has', 'monthly_contribution': 'RM1.00'},
              'warnings': [], 'error': ''}
        doc = SimpleNamespace(doc_type='epf')
        with mock.patch.object(fe._v, 'extract_document_fields', return_value=ai), \
                mock.patch.object(fe, '_read_approval', side_effect=lambda d, ex, t, f: ex):
            ex = fe._read_labelled_doc(doc, {'error': '', 'text': _EPF}, None)
        self.assertEqual(ex['capture'], 'mixed')
        self.assertNotIn('parser_version', ex)


# A KWSP Penyata Ahli whose CARUMAN SEMASA cells OCR joined (date + figures on one line, two
# month labels on one line) and split (one row's figures over two lines). Grand total 868.00.
_EPF_HEAD = """SULIT DAN PERSENDIRIAN
AHMAD BIN TESTABU
NO 5 JALAN TEST
40000 SHAH ALAM
PENYATA AHLI TAHUN 2026
No. Ahli KWSP : 12345678
JUMLAH SIMPANAN: RM1,000.00
"""
_EPF_TABLE = """CARUMAN SEMASA
Jan-26 Feb-26
Caruman IWS
16/01/2026 221.00 187.00 408.00
20/02/2026 250.00
210.00 460.00
868.00
PENGELUARAN
"""
_EPF = _EPF_HEAD + _EPF_TABLE
_EPF_ON = override_settings(OCR_FIRST_EPF_RELAXED_ENABLED=True)


class TestEpfRelaxedRows(SimpleTestCase):
    def test_switch_off_keeps_the_old_unknown(self):
        r = parse_by_labels('epf', _EPF)
        self.assertEqual(r['contribution_status'], 'unknown')
        self.assertEqual(rules_parser_version('epf', _EPF), 'epf_parse kwsp_penyata 1.4.0')

    @_EPF_ON
    def test_joined_and_split_cells_reconcile_and_lock(self):
        r = parse_by_labels('epf', _EPF)
        self.assertEqual(r['contribution_status'], 'has')
        self.assertEqual(r['monthly_contribution'], 'RM460.00')        # the LATEST month
        self.assertEqual(r['avg_monthly_contribution'], 'RM434.00')
        self.assertEqual(r['months_counted'], '2')
        self.assertEqual(r['employer_contribution_total'], 'RM471.00')
        self.assertEqual(r['employee_contribution_total'], 'RM397.00')
        self.assertEqual(rules_parser_version('epf', _EPF), 'epf_parse kwsp_penyata_relaxed 1.4.0')

    @_EPF_ON
    def test_a_header_without_its_space_is_found(self):
        r = parse_by_labels('epf', _EPF.replace('CARUMAN SEMASA', 'CARUMANSEMASA'))
        self.assertEqual(r['monthly_contribution'], 'RM460.00')

    def _refuses(self, table):
        with _EPF_ON:
            self.assertEqual(doc_parse_epf._caruman_rows(_EPF_HEAD + table), [])
            self.assertEqual(parse_by_labels('epf', _EPF_HEAD + table)['contribution_status'], 'unknown')

    def test_shares_that_do_not_make_the_total_refuse(self):
        self._refuses(_EPF_TABLE.replace('187.00 408.00', '188.00 408.00'))

    def test_month_labels_not_matching_the_rows_refuse(self):
        self._refuses(_EPF_TABLE.replace('Jan-26 Feb-26', 'Jan-26'))

    def test_dates_out_of_order_refuse(self):
        self._refuses(_EPF_TABLE.replace('16/01/2026', '16/03/2026'))

    def test_a_wrong_grand_total_refuses(self):
        self._refuses(_EPF_TABLE.replace('868.00', '869.00'))

    def test_a_row_short_of_figures_refuses(self):
        self._refuses(_EPF_TABLE.replace('210.00 460.00\n', '460.00\n'))

    def test_two_loose_figures_refuse(self):
        self._refuses(_EPF_TABLE.replace('868.00', '868.00\n5.00'))

    def test_an_unreadable_figure_refuses_and_never_slides_the_total(self):
        # Review round 1 (MED-2): skipping "25O.00" slid the grand total into the last row.
        self._refuses("CARUMAN SEMASA\nJan-26 Feb-26\n16/01/2026 113.00 97.00 210.00\n"
                      "20/02/2026 25O.00 210.00 460.00\n670.00\nPENGELUARAN\n")
        self._refuses(_EPF_TABLE.replace('868.00', '868.0O'))

    @_EPF_ON
    def test_a_smaller_employer_share_keeps_the_rows_and_drops_only_the_split(self):
        # Review round 2 (H1): employer < member is NOT proof of swapped columns (an elected
        # higher member rate), so the rows stand for status / months / total; no split.
        r = parse_by_labels('epf', _EPF_HEAD + _EPF_TABLE.replace('221.00 187.00', '187.00 221.00'))
        self.assertEqual((r['contribution_status'], r['monthly_contribution'], r['months_counted']),
                         ('has', 'RM460.00', '2'))
        self.assertNotIn('employer_contribution_total', r)
        self.assertNotIn('employee_contribution_total', r)

    def test_a_partial_table_with_no_end_marker_or_total_refuses(self):
        # Review round 2 (M2): nothing proves the page was not cut mid-table.
        self._refuses(_EPF_TABLE.replace('868.00\nPENGELUARAN\n', ''))

    def test_a_table_closed_by_its_end_marker_needs_no_grand_total(self):
        with _EPF_ON:
            self.assertEqual(len(doc_parse_epf._caruman_rows(_EPF_HEAD + _EPF_TABLE.replace('868.00\n', ''))), 2)

    def test_a_reconciling_grand_total_proves_the_table_without_an_end_marker(self):
        with _EPF_ON:
            self.assertEqual(len(doc_parse_epf._caruman_rows(_EPF_HEAD + _EPF_TABLE.replace('PENGELUARAN\n', ''))), 2)

    def test_an_unreadable_figure_before_the_first_date_refuses(self):
        # Review round 2 (L2): "4O8.00" anywhere in the section, never skipped.
        self._refuses(_EPF_TABLE.replace('Caruman IWS', 'Caruman IWS 4O8.00'))
        self._refuses(_EPF_TABLE.replace('Jan-26 Feb-26', 'Jan-26 Feb-26 4O8.00'))

    @_EPF_ON
    def test_the_header_year_line_is_not_an_unreadable_figure(self):
        r = parse_by_labels('epf', _EPF_HEAD + _EPF_TABLE.replace(
            'CARUMAN SEMASA\n', 'CARUMAN SEMASA\n*Caruman semasa bagi\ntahun 2026 sahaja.\n'))
        self.assertEqual(r['contribution_status'], 'has')

    def test_an_all_zero_table_refuses_in_the_relaxed_read(self):
        # Review round 1 (LOW-6): 0 + 0 = 0 proves nothing, so the relaxed read never makes 'zero'.
        table = ("CARUMAN SEMASA\nJan-26 Feb-26\n16/01/2026 0.00 0.00 0.00\n20/02/2026 0.00\n0.00 0.00\n"
                 "PENGELUARAN\n")
        self._refuses(table)
        self.assertEqual(parse_by_labels('epf', _EPF_HEAD + table)['contribution_status'], 'unknown')

    def test_the_strict_cell_read_still_answers_zero_and_keeps_a_smaller_employer_share(self):
        zero = "CARUMAN SEMASA\nJan-26\n16/01/2026\n0.00\n0.00\n0.00\nPENGELUARAN\n"
        self.assertEqual(parse_by_labels('epf', _EPF_HEAD + zero)['contribution_status'], 'zero')
        good = "CARUMAN SEMASA\nJan-26\n16/01/2026\n221.00\n187.00\n408.00\nPENGELUARAN\n"
        self.assertEqual(parse_by_labels('epf', _EPF_HEAD + good)['contribution_status'], 'has')
        # Review round 2 (H1): the row stays; only the split is dropped.
        for table in (good.replace('221.00\n187.00', '187.00\n221.00'),
                      "CARUMAN SEMASA\nJan-26 16/01/2026 187.00 221.00 408.00\nPENGELUARAN\n"):
            with self.subTest(table=table):
                self.assertEqual(doc_parse_epf._strict_rows(_EPF_HEAD + table), [(187.0, 221.0, 408.0)])
                r = parse_by_labels('epf', _EPF_HEAD + table)
                self.assertEqual((r['contribution_status'], r['monthly_contribution']), ('has', 'RM408.00'))
                self.assertNotIn('employer_contribution_total', r)

    @_EPF_ON
    def test_a_strict_read_is_never_replaced(self):
        from apps.scholarship.tests.test_doc_parse import _KWSP
        self.assertEqual(doc_parse_epf._caruman_rows(_KWSP), doc_parse_epf._strict_rows(_KWSP))
        self.assertEqual(rules_parser_version('epf', _KWSP), 'epf_parse kwsp_penyata 1.4.0')


# Review round 2: an EMPTY withdrawals section, printed as real statements print it.
_PENGELUARAN_TIADA = "PENGELUARAN\nTiada Transaksi\n"


class TestEpfStrictRoundTwo(SimpleTestCase):
    """Switches OFF: the live strict read. Every case here refused nothing it should lock wrongly."""

    def _status(self, table):
        return parse_by_labels('epf', _EPF_HEAD + table)['contribution_status']

    def test_h1_the_exact_trigger_is_has_not_zero(self):
        # 0.00 / 500.00 / 500.00 (a member contributing with no employer share) on a statement
        # whose PENGELUARAN prints "Tiada Transaksi": main answered 'has'; it must stay 'has'.
        for table in ("CARUMAN SEMASA\nJan-26\n16/01/2026\n0.00\n500.00\n500.00\n" + _PENGELUARAN_TIADA,
                      "CARUMAN SEMASA\nJan-26 Caruman 16/01/2026 0.00 500.00 500.00\n" + _PENGELUARAN_TIADA):
            with self.subTest(table=table):
                r = parse_by_labels('epf', _EPF_HEAD + table)
                self.assertEqual((r['contribution_status'], r['monthly_contribution'], r['months_counted']),
                                 ('has', 'RM500.00', '1'))
                self.assertNotIn('employer_contribution_total', r)

    def test_h1_tiada_under_pengeluaran_only_never_makes_zero(self):
        # An unreadable contributions table + "Tiada Transaksi" under PENGELUARAN → 'unknown' (AI).
        for table in ("CARUMAN SEMASA\nJan-26\n16/01/2026\n2I0.00\n187.00\n397.00\n" + _PENGELUARAN_TIADA,
                      "CARUMAN SEMASA\n" + _PENGELUARAN_TIADA,
                      "CARUMAN SEMASA\nJan-26\n" + _PENGELUARAN_TIADA,
                      "PENGELUARAN\nTiada Transaksi\n",
                      "CARUMAN SEMASA\n16/01/2026 Tiada Transaksi\n" + _PENGELUARAN_TIADA,
                      "CARUMAN SEMASA\nTiada Transaksi\n"):               # no end marker read
            with self.subTest(table=table):
                self.assertEqual(self._status(table), 'unknown')

    def test_h1_tiada_inside_the_section_is_still_zero(self):
        for end in ("PENGELUARAN\n", "PELARASAN\n", _PENGELUARAN_TIADA):
            with self.subTest(end=end):
                self.assertEqual(self._status("CARUMAN SEMASA\n*Caruman semasa bagi\ntahun 2026 sahaja.\n"
                                              "- Tiada Transaksi\n" + end), 'zero')

    def test_m1_an_inline_label_whose_figures_moved_refuses(self):
        # Main locked 'has' with monthly 250.00 (the EMPLOYER share; the real total is 460.00).
        table = ("CARUMAN SEMASA\nJan-26 Caruman 16/01/2026\nFeb-26 Caruman 20/02/2026 250.00\n"
                 "210.00 460.00\nPENGELUARAN\n")
        self.assertEqual(doc_parse_epf._strict_rows(_EPF_HEAD + table), [])
        self.assertEqual(self._status(table), 'unknown')

    def test_m1_a_single_inline_row_with_a_share_as_its_last_figure_refuses(self):
        table = "CARUMAN SEMASA\nJan-26 Caruman 16/01/2026 250.00\n210.00 460.00\nPENGELUARAN\n"
        self.assertEqual(self._status(table), 'unknown')

    def test_m1_inline_needs_its_end_marker_or_a_reconciling_total(self):
        rows = ("CARUMAN SEMASA\nJan-26 Caruman 16/01/2026 221.00 187.00 408.00\n"
                "Feb-26 Caruman 20/02/2026 250.00 210.00 460.00\n")
        self.assertEqual(self._status(rows), 'unknown')                       # cut: nothing proves it whole
        self.assertEqual(self._status(rows + 'JUMLAH (RM) 868.00\n'), 'has')
        self.assertEqual(self._status(rows + 'JUMLAH (RM) 869.00\nPENGELUARAN\n'), 'unknown')
        self.assertEqual(self._status(rows + 'PENGELUARAN\n'), 'has')

    def test_m1_inline_rows_outside_the_section_are_not_contributions(self):
        table = ("CARUMAN SEMASA\nJan-26 Caruman 16/01/2026 221.00 187.00 408.00\nPENGELUARAN\n"
                 "Mac-26 Pengeluaran 05/03/2026 100.00 50.00 150.00\n")
        r = parse_by_labels('epf', _EPF_HEAD + table)
        self.assertEqual((r['months_counted'], r['monthly_contribution']), ('1', 'RM408.00'))

    def test_m2_the_cell_layout_cut_mid_table_refuses(self):
        table = "CARUMAN SEMASA\nJan-26\n16/01/2026\n221.00\n187.00\n408.00\n"
        self.assertEqual(self._status(table), 'unknown')
        self.assertEqual(self._status(table + '408.00\n'), 'has')               # reconciling total
        self.assertEqual(self._status(table + 'PENGELUARAN\n'), 'has')          # end marker

    def test_the_cell_layout_refuses_shares_that_do_not_make_the_total(self):
        table = "CARUMAN SEMASA\nJan-26\n16/01/2026\n221.00\n178.00\n408.00\nPENGELUARAN\n"
        self.assertEqual(self._status(table), 'unknown')


class TestTnbRoundTwo(SimpleTestCase):
    def _refuses(self, text):
        self.assertIsNone(parse_tnb_photo(text))

    def test_m3_a_period_that_runs_backwards_or_too_long_refuses(self):
        self._refuses(_PHOTO.replace('04.04.2026 - 03.05.2026', '04.04.2024 - 03.05.2026'))
        self._refuses(_PHOTO.replace('04.04.2026 - 03.05.2026', '04.09.2026 - 03.05.2026'))
        self._refuses(_PHOTO.replace('04.04.2026 - 03.05.2026', '25.04.2026 - 03.05.2026'))  # 8 days
        self._refuses(_PHOTO.replace('04.04.2026 - 03.05.2026', '31.02.2026 - 03.05.2026'))  # no such day

    def test_m3_the_span_bounds(self):
        self._refuses(_PHOTO.replace('04.04.2026 - 03.05.2026', '14.04.2026 - 03.05.2026'))  # 19 days
        got = parse_tnb_photo(_PHOTO.replace('04.04.2026 - 03.05.2026', '04.03.2026 - 03.05.2026'))
        self.assertEqual(got['billing_period'], '04.03.2026 03.05.2026')                      # 60 days

    def test_l1_premises_and_tariff_lines_are_not_an_address(self):
        for line in ('Jenis Premis Kediaman', 'Kod Tarif A', 'No. Meter 12345', 'Tarif Domestik'):
            with self.subTest(line=line):
                self._refuses(_PHOTO.replace('TAMAN TEST', f'{line}\nTAMAN TEST'))

    def test_l4_the_env_var_decides_when_django_settings_are_not_configured(self):
        from apps.scholarship.doc_parse_tnb import PHOTO_SWITCH, lane_on
        unconfigured = SimpleNamespace(configured=False)
        with mock.patch('django.conf.settings', unconfigured):
            with mock.patch.dict('os.environ', {PHOTO_SWITCH: '1'}):
                self.assertTrue(lane_on(PHOTO_SWITCH))
            with mock.patch.dict('os.environ', {PHOTO_SWITCH: ''}):
                self.assertFalse(lane_on(PHOTO_SWITCH))


class TestTnbFormatAReviewFixes(SimpleTestCase):
    """OCR-18 S6 Opus review (PASS with conditions): M1, M2, L1, L3 and the nits. Synthetic text."""

    @staticmethod
    def _read(text):
        return parse_by_labels('electricity_bill', text)

    @staticmethod
    def _tnb(old, new):
        from apps.scholarship.tests.test_doc_parse import _TNB
        assert old in _TNB, old
        return _TNB.replace(old, new)

    _MONEY = 'Baki Terdahulu (RM)\n268.45\nCaj Semasa (RM)\n308.22\n'

    # ── M1: both figures from the skip shape could be a swapped pair → no fill ──
    def test_m1_two_skip_reads_fill_nothing(self):
        from apps.scholarship.doc_parse_tnb import pdf_skip_figures
        both = ('Baki Terdahulu (RM)\nPenggenapan\n268.45\n'
                'Caj Semasa (RM)\nPelarasan Penggenapan\n308.22\n-0.02\n')   # 268.45 + 308.22 - 0.02
        r = self._read(self._tnb(self._MONEY, both))
        self.assertEqual((r['amount'], r['unpaid_balance']), ('', ''))
        lines = self._tnb(self._MONEY, both).splitlines()
        self.assertEqual(pdf_skip_figures(lines, '', ''), ('', ''))

    def test_m1_one_skip_read_beside_a_plain_read_still_fills(self):
        from apps.scholarship.tests.test_doc_parse import _skip_money
        r = self._read(self._tnb(self._MONEY, _skip_money()))
        self.assertEqual((r['amount'], r['unpaid_balance']), ('RM308.22', 'RM268.45'))

    # ── M2: the Tempoh Bil must run forward 20-62 days before it can date the bill ──
    def test_m2_a_backwards_period_gives_no_bill_date(self):
        txt = self._tnb('TEMPOH BIL\n04.04.2026 - 03.05.2026', 'TEMPOH BIL\n04.06.2026 - 03.05.2026')
        self.assertEqual(self._read(txt)['bill_date'], '')

    def test_m2_a_multi_year_period_gives_no_bill_date(self):
        txt = self._tnb('TEMPOH BIL\n04.04.2026 - 03.05.2026', 'TEMPOH BIL\n04.04.2024 - 03.05.2026')
        self.assertEqual(self._read(txt)['bill_date'], '')

    def test_m2_a_too_short_period_gives_no_bill_date(self):
        txt = self._tnb('TEMPOH BIL\n04.04.2026 - 03.05.2026', 'TEMPOH BIL\n25.04.2026 - 03.05.2026')
        self.assertEqual(self._read(txt)['bill_date'], '')

    def test_m2_the_span_bounds_still_date_the_bill(self):
        from apps.scholarship.doc_parse_tnb import pdf_bill_date
        lines = ['TARIKH BIL', '05.05.2026']
        self.assertEqual(pdf_bill_date(lines, '13.04.2026 - 03.05.2026'), '05.05.2026')   # 20 days
        self.assertEqual(pdf_bill_date(lines, '02.03.2026 - 03.05.2026'), '05.05.2026')   # 62 days
        self.assertEqual(pdf_bill_date(lines, '14.04.2026 - 03.05.2026'), '')             # 19 days
        self.assertEqual(pdf_bill_date(lines, '01.03.2026 - 03.05.2026'), '')             # 63 days

    def test_tarikh_bil_followed_by_a_label_or_a_due_date_is_not_the_bill_date(self):
        # Guards: the line after TARIKH BIL must itself be the date.
        for after in ('TARIKH BIL\nTEMPOH BIL\n', 'TARIKH BIL\nTARIKH AKHIR BAYARAN\n25.05.2026\n',
                      'TARIKH BIL\nSila bayar sebelum 25.05.2026\n', 'TARIKH BIL\n05.05.2026 25.05.2026\n'):
            with self.subTest(after=after):
                txt = self._tnb('TARIKH BIL\n05.05.2026\n', after)
                self.assertEqual(self._read(txt)['bill_date'], '')

    # ── L1: a five-digit house number is not the postcode line ──
    def test_l1_a_five_digit_house_number_does_not_cut_the_address(self):
        r = self._read(self._tnb('12 JALAN UJIAN\n', '12345 JALAN UJIAN\n'))
        self.assertEqual(r['address'], '12345 JALAN UJIAN, TAMAN TEST, 50000 KUALA LUMPUR, WP KUALA LUMPUR')

    def test_l1_with_no_state_the_last_postcode_line_ends_the_address(self):
        from apps.scholarship.doc_parse_tnb import pdf_address
        lines = ['12345 JALAN UJIAN', 'TAMAN TEST', '50000 BANDAR UJIAN', 'Sila jelaskan bil anda', '1234 5678']
        self.assertEqual(pdf_address(lines), lines[:3])

    def test_l1_a_postcode_line_naming_its_state_ends_the_address(self):
        from apps.scholarship.doc_parse_tnb import pdf_address
        lines = ['12345 JALAN UJIAN', 'TAMAN TEST', '75000 MELAKA', 'Sila jelaskan bil anda']
        self.assertEqual(pdf_address(lines), lines[:3])

    # ── L3: a skip-read Caj must be a positive charge ──
    def test_l3_a_negative_skip_read_charge_is_not_filled(self):
        from apps.scholarship.tests.test_doc_parse import _skip_money
        txt = self._tnb(self._MONEY, _skip_money(caj='-50.00')).replace(
            'Jumlah Bil Anda (RM)\n576.65', 'Jumlah Bil Anda (RM)\n218.43')            # 268.45 - 50.00 - 0.02
        r = self._read(txt)
        self.assertEqual((r['amount'], r['unpaid_balance']), ('', 'RM268.45'))

    # ── nits: guards that may already pass ──
    def test_two_jumlah_bil_labels_fill_nothing(self):
        from apps.scholarship.tests.test_doc_parse import _skip_money
        txt = self._tnb(self._MONEY, _skip_money() + 'Jumlah Bil Anda (RM)\n576.65\n')
        self.assertEqual(self._read(txt)['amount'], '')

    def test_no_penggenapan_label_in_range_fills_nothing(self):
        from apps.scholarship.tests.test_doc_parse import _skip_money
        txt = self._tnb(self._MONEY, _skip_money(rounding_label='Caj Semasa Bulan Ini'))
        self.assertEqual(self._read(txt)['amount'], '')

    def test_more_state_spellings_end_the_address(self):
        for state in ('PENANG', 'N. SEMBILAN', 'N.SEMBILAN', 'LABUAN', 'MALACCA'):
            with self.subTest(state=state):
                r = self._read(self._tnb('WP KUALA LUMPUR\n', state + '\nSila jelaskan bil anda\n'))
                self.assertEqual(r['address'], f'12 JALAN UJIAN, TAMAN TEST, 50000 KUALA LUMPUR, {state}')
