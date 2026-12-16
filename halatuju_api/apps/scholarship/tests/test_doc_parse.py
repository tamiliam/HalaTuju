"""Deterministic capture scaffold — label helpers + dispatcher (apps.scholarship.doc_parse).

Per-doc-type parsers (STR, TNB, KWSP, …) get their own real-file-validated tests as they
land; this covers the shared infrastructure they all build on."""
from django.test import SimpleTestCase, TestCase

from apps.scholarship import doc_parse
from apps.scholarship.doc_parse import (find_value, has, first_nric, first_amount,
                                        parse_by_labels, register)


class TestFindValue(SimpleTestCase):
    def test_same_line_after_separator(self):
        self.assertEqual(find_value('No. Kad Pengenalan : 030303-14-0236', r'no\.?\s*kad pengenalan'),
                         '030303-14-0236')

    def test_falls_to_next_non_empty_line_when_label_alone(self):
        text = 'Nama\n\nVASANTHA KUMARI A/P PALANISAMY\n'
        self.assertEqual(find_value(text, r'nama'), 'VASANTHA KUMARI A/P PALANISAMY')

    def test_case_insensitive_and_trims(self):
        self.assertEqual(find_value('STATUS:   Berjaya  ', r'status'), 'Berjaya')

    def test_missing_label_returns_blank(self):
        self.assertEqual(find_value('nothing here', r'jumlah'), '')

    def test_first_match_wins(self):
        self.assertEqual(find_value('Nama: A\nNama: B', r'nama'), 'A')


class TestMarkersAndScalars(SimpleTestCase):
    def test_has_any_pattern(self):
        self.assertTrue(has('… Semakan Status …', r'semakan status'))
        self.assertTrue(has('MySTR portal', r'\bMySTR\b'))
        self.assertFalse(has('plain text', r'dashboard'))

    def test_first_nric_normalises_spacing_and_dashes(self):
        self.assertEqual(first_nric('No 030303 14 0236 here'), '030303-14-0236')
        self.assertEqual(first_nric('030303-14-0236'), '030303-14-0236')
        self.assertEqual(first_nric('no ic at all'), '')

    def test_first_amount_strips_commas(self):
        self.assertEqual(first_amount('Jumlah Bil Anda (RM) 1,234.50'), 'RM1234.50')
        self.assertEqual(first_amount('RM700'), 'RM700')
        self.assertEqual(first_amount('no money'), '')


class TestDispatcher(SimpleTestCase):
    def test_unregistered_doc_type_returns_none(self):
        self.assertIsNone(parse_by_labels('totally_unknown_type', 'some text'))

    def test_blank_text_returns_none(self):
        self.assertIsNone(parse_by_labels('str', '   '))

    def test_a_raising_parser_degrades_to_none(self):
        @register('_test_boom')
        def _boom(_text):
            raise ValueError('kaboom')
        try:
            self.assertIsNone(parse_by_labels('_test_boom', 'x'))
        finally:
            doc_parse._PARSERS.pop('_test_boom', None)

    def test_a_parser_returning_empty_or_nondict_is_none(self):
        @register('_test_empty')
        def _empty(_text):
            return {}
        @register('_test_str')
        def _str(_text):
            return 'not a dict'
        try:
            self.assertIsNone(parse_by_labels('_test_empty', 'x'))
            self.assertIsNone(parse_by_labels('_test_str', 'x'))
        finally:
            doc_parse._PARSERS.pop('_test_empty', None)
            doc_parse._PARSERS.pop('_test_str', None)

    def test_a_valid_parser_result_passes_through(self):
        @register('_test_ok')
        def _ok(_text):
            return {'recipient_name': 'A', 'source_type': 'letter'}
        try:
            self.assertEqual(parse_by_labels('_test_ok', 'x'),
                             {'recipient_name': 'A', 'source_type': 'letter'})
        finally:
            doc_parse._PARSERS.pop('_test_ok', None)


# ── STR parser (P1) — synthetic fixtures mirror the REAL OCR structures validated
# against live uploads (letters #29/#61, semakan #62/#51, SALINAN #23, SARA #63). Fake
# names/NRICs only — no PII in the repo (lessons.md). ───────────────────────────────────

# A Kementerian Kewangan approval LETTER: approves STR **and** SARA; the "layak STR …
# dengan jumlah RM<x>" line is the STR-specific entitlement (≠ combined ≠ SARA figure).
_LETTER = """KEMENTERIAN KEWANGAN MALAYSIA
No. Rujukan : STR-01(A)(i)
No Pengenalan : 030303140239
Tarikh : 09/01/2026
AHMAD BIN TESTABU
12 JALAN UJIAN, 50000 KUALA LUMPUR
SUMBANGAN TUNAI RAHMAH (STR) DAN SUMBANGAN ASAS RAHMAH (SARA) TAHUN 2026
2. permohonan STR dan SARA 2026 tuan/puan telah diluluskan dengan jumlah keseluruhan
kelayakan STR dan SARA sebanyak RM2,400. Tuan/Puan layak STR 2026 dengan jumlah RM1,200
setahun manakala kelayakan SARA 2026 tuan/puan sebanyak RM1,200 setahun.
Nama Penerima : AHMAD BIN TESTABU
"""

# MySTR mobile "Semakan Status": labels in one OCR column, values in another; a stray info
# icon "i" bleeds onto the status label; the keseluruhan total ≥ the amount paid so far.
_SEMAKAN = """Semakan Status
Maklumat Pemohon
Nama
No. MyKad
SITI A/P TESTAMMA
030303140240
Status Pedalaman
Status Permohonan Semasa i
Lulus
Jumlah Telah Dibayar
RM 600
Jumlah Bayaran
RM 1,200
Keseluruhan STR
"""

# A MySTR Semakan in the mobile LABELS-then-VALUES OCR order (#104): "Status Permohonan Semasa" is
# followed by the NEXT LABEL ("Fasa Bayaran"), not its value — the value "Lulus" sits in the values
# column further down. The status read must NOT leak "Fasa Bayaran"; it body-scans to "Lulus".
_SEMAKAN_COLUMNS = """Semakan Status
Maklumat Pemohon
Nama
No. MyKad
Status Pedalaman
Status Permohonan Semasa
Fasa Bayaran
YOGESWARY A/P TESTAMMA
030303140242
Tidak
Lulus
Fasa 1 Fasa 2 Fasa 3 Fasa 4
150 200 0 0
Jumlah Telah Dibayar
RM 350
Jumlah Bayaran Keseluruhan STR
RM 700
"""

# A MySTR app DASHBOARD (the #23 shape): heading "Status Permohonan STR" with the value "Lulus"
# on the next line; the Jumlah tiles are surface signatures, not decision variables. No date.
_DASHBOARD = """Dashboard
NALINI A/P TESTAMMA
030303140244
Profil
Status Permohonan STR
Lulus
Jumlah Telah Dibayar
RM 850.00
Jumlah Bayaran Keseluruhan STR
RM 1,200.00
"""

# A MySTR application-record COPY — STR-marked but stamped SALINAN, no approval status.
_SALINAN = """KERAJAAN MALAYSIA
SUMBANGAN TUNAI RAHMAH (STR)
SALINAN
MAKLUMAT PEMOHON
Nama :
RAJA A/L TESTAN
No. MyKad
030303140246
"""

# A SARA-only Perdana Menteri letter (the #63 shape) — no STR entitlement, no NRIC.
_SARA_ONLY = """PERDANA MENTERI MALAYSIA
SELVI A/P TESTAH
03 Januari 2026
Saya bersyukur kerana saudara/saudari adalah salah seorang yang terpilih untuk terus
menerima bantuan SARA.
ANWAR IBRAHIM
MALAYSIA MADANI
"""


class TestStrParser(SimpleTestCase):
    def test_letter_reads_str_specific_amount_not_combined_or_sara(self):
        r = parse_by_labels('str', _LETTER)
        self.assertEqual(r['source_type'], 'letter')
        self.assertEqual(r['recipient_name'], 'AHMAD BIN TESTABU')
        self.assertEqual(r['recipient_nric'], '030303-14-0239')
        self.assertEqual(r['status'], 'diluluskan')
        self.assertEqual(r['year'], '2026')
        self.assertEqual(r['amount'], 'RM1200')      # the STR line, NOT RM2,400 / the SARA RM1,200

    def test_semakan_layout_independent_name_nric_status_total(self):
        r = parse_by_labels('str', _SEMAKAN)
        self.assertEqual(r['source_type'], 'semakan_status')
        self.assertEqual(r['recipient_name'], 'SITI A/P TESTAMMA')   # read despite labels-then-values
        self.assertEqual(r['recipient_nric'], '030303-14-0240')
        self.assertEqual(r['status'], 'Lulus')        # the stray "i" was rejected → body word
        self.assertEqual(r['year'], '')               # no year on the page → current (#5)
        self.assertEqual(r['amount'], 'RM1200')       # keseluruhan total, not the RM600 paid

    def test_semakan_labels_then_values_reads_lulus_not_fasa_bayaran(self):
        # #104: the label-anchored read grabs the next LABEL ("Fasa Bayaran"); the parser rejects a
        # non-status word and body-scans to the actual status "Lulus" (else it read 'unreadable' → 🟡).
        r = parse_by_labels('str', _SEMAKAN_COLUMNS)
        self.assertEqual(r['source_type'], 'semakan_status')
        self.assertEqual(r['status'], 'Lulus')
        self.assertEqual(r['recipient_name'], 'YOGESWARY A/P TESTAMMA')
        self.assertEqual(r['recipient_nric'], '030303-14-0242')

    def test_dashboard_classified_and_status_reads_lulus_not_str(self):
        # #23: the dashboard heading "Status Permohonan STR" must NOT (a) mis-tag the surface as
        # semakan_status, nor (b) leak the trailing "STR" as the status. Reads dashboard + Lulus.
        r = parse_by_labels('str', _DASHBOARD)
        self.assertEqual(r['source_type'], 'dashboard')
        self.assertEqual(r['recipient_name'], 'NALINI A/P TESTAMMA')
        self.assertEqual(r['recipient_nric'], '030303-14-0244')
        self.assertEqual(r['status'], 'Lulus')          # the VALUE, not the "STR" heading leak
        self.assertEqual(r['amount'], '')               # dashboard amounts are signatures, not variables

    def test_salinan_is_unknown_not_a_proof(self):
        r = parse_by_labels('str', _SALINAN)
        self.assertEqual(r['source_type'], 'unknown')   # application copy → gated to unconfirmed

    def test_sara_only_letter_is_unknown_the_deterministic_gate(self):
        r = parse_by_labels('str', _SARA_ONLY)
        self.assertEqual(r['source_type'], 'unknown')   # retires the #63 AI-inference mis-pass
        self.assertEqual(r['recipient_name'], 'SELVI A/P TESTAH')

    def test_non_str_document_returns_none(self):
        self.assertIsNone(parse_by_labels('str', 'PENYATA GAJI PEKERJA\nMajikan: ACME\nGaji Pokok 3000'))

    def test_str_marked_but_no_recipient_falls_to_gemini(self):
        # An STR mention with no name + no NRIC → don't trust a deterministic read.
        self.assertIsNone(parse_by_labels('str', 'Sumbangan Tunai Rahmah STR 2026 portal'))


# #945: a MySTR Semakan Status page whose current status is "Kekal Kelulusan Asal" (the original
# approval stands), with a dated Maklumat Pembayaran line. Invented person. Built in BOTH OCR orders
# the file models: label-then-value on adjacent lines, and the labels column then the values column.
_KK_NAME, _KK_NRIC = 'KAVITHA A/P TESTRAJ', '030303140249'


def _semakan_page(status, *, columns=False, appeal=''):
    pairs = [('Nama', _KK_NAME), ('No. MyKad', _KK_NRIC)]
    if appeal:
        pairs.append(('Rayuan', appeal))
    pairs += [('Status Pedalaman', 'Tidak'), ('Status Permohonan Semasa', status),
              ('Fasa Bayaran', 'Fasa 1')]
    if columns:
        body = [label for label, _ in pairs] + [value for _, value in pairs]
    else:
        body = [line for pair in pairs for line in pair]
    tail = ['Maklumat Pembayaran', '15/03/2026', 'RM 150', 'Jumlah Bayaran Keseluruhan STR', 'RM 700']
    return '\n'.join(['Semakan Status', 'Maklumat Pemohon'] + body + tail) + '\n'


_BOTH_ORDERS = (False, True)


def _currency(r):
    from apps.scholarship.income_engine import _str_currency
    return _str_currency(r['status'], r['year'], 2026, r['source_type'])


class TestStrKekalKelulusanAsal(SimpleTestCase):
    def test_the_945_page_reads_the_phrase_in_both_orders(self):
        for columns in _BOTH_ORDERS:
            with self.subTest(columns=columns):
                r = parse_by_labels('str', _semakan_page('Kekal Kelulusan Asal', columns=columns))
                self.assertEqual(r['source_type'], 'semakan_status')
                self.assertEqual(r['status'], 'Kekal Kelulusan Asal')
                self.assertEqual(r['year'], '2026')
                self.assertEqual(r['recipient_name'], _KK_NAME)
                self.assertEqual(r['recipient_nric'], '030303-14-0249')
                self.assertEqual(_currency(r), 'current')      # was '' → 'unreadable' before the fix

    def test_case_and_spacing_do_not_matter(self):
        for phrase in ('KEKAL  KELULUSAN ASAL', 'kekal kelulusan\tasal'):
            for columns in _BOTH_ORDERS:
                with self.subTest(phrase=phrase, columns=columns):
                    r = parse_by_labels('str', _semakan_page(phrase, columns=columns))
                    self.assertEqual(r['status'].lower().split(), ['kekal', 'kelulusan', 'asal'])
                    self.assertEqual(_currency(r), 'current')

    def test_near_misses_are_not_approvals(self):
        # "Kelulusan" alone is not the phrase: waiting, in process, half the phrase. (An appeal in
        # process, "Dalam Proses Rayuan", is no longer blank: TD-718 reads it red — test_td718.)
        for status in ('Menunggu Kelulusan', 'Dalam Proses Kelulusan',
                       'Kekal Kelulusan', 'Kelulusan Asal', 'Tarikh Kelulusan'):
            for columns in _BOTH_ORDERS:
                with self.subTest(status=status, columns=columns):
                    r = parse_by_labels('str', _semakan_page(status, columns=columns))
                    self.assertEqual(r['status'], '')
                    self.assertEqual(_currency(r), 'unreadable')

    def test_a_page_with_only_tarikh_kelulusan_is_not_an_approval(self):
        page = ('Semakan Status\nNama\n' + _KK_NAME + '\nNo. MyKad\n' + _KK_NRIC +
                '\nTarikh Kelulusan\n15/01/2026\nJumlah Bayaran Keseluruhan STR\nRM 700\n')
        r = parse_by_labels('str', page)
        self.assertEqual(r['status'], '')
        self.assertEqual(_currency(r), 'unreadable')

    def test_rejections_still_win(self):
        for status in ('Ditolak', 'Tidak Layak'):
            for columns in _BOTH_ORDERS:
                with self.subTest(status=status, columns=columns):
                    r = parse_by_labels('str', _semakan_page(status, columns=columns))
                    self.assertEqual(r['status'], status)
                    self.assertEqual(_currency(r), 'rejected')

    def test_a_rejected_appeal_above_the_phrase_is_pinned_not_designed(self):
        # PINNED for the owner, not a design: an appeal "Rayuan: Ditolak" above the phrase. Adjacent
        # order: the label read takes the status line → approval. Columns: the label read misses, the
        # body scan takes the FIRST status word, the appeal's "Ditolak" → rejected.
        adjacent = parse_by_labels('str', _semakan_page('Kekal Kelulusan Asal', appeal='Ditolak'))
        self.assertEqual((adjacent['status'], _currency(adjacent)), ('Kekal Kelulusan Asal', 'current'))
        columns = parse_by_labels('str', _semakan_page('Kekal Kelulusan Asal', columns=True,
                                                       appeal='Ditolak'))
        self.assertEqual((columns['status'], _currency(columns)), ('Ditolak', 'rejected'))


class TestKekalKelulusanAsalKeepBetter(TestCase):
    """End to end through the real engine: the parsed #945 Semakan outranks an approved dashboard."""

    def test_the_semakan_outranks_a_lulus_rayuan_dashboard(self):
        from apps.scholarship.income_engine import str_proof_quality, student_str_check
        from apps.scholarship.tests.test_td403_str_this_year import _family, _promotes, _upload_str
        for columns in _BOTH_ORDERS:
            with self.subTest(columns=columns):
                app, dash = _family('str', year='', status='Lulus Rayuan', source_type='dashboard')
                r = parse_by_labels('str', _semakan_page('Kekal Kelulusan Asal', columns=columns))
                sem = _upload_str(app, year=r['year'], status=r['status'], source_type=r['source_type'])
                self.assertEqual(student_str_check(sem)['current_status'], 'current')
                self.assertEqual(student_str_check(dash)['current_status'], 'unconfirmed')
                self.assertGreater(str_proof_quality(sem), str_proof_quality(dash))
                self.assertIs(_promotes(sem, dash), True)
                again = _upload_str(app, year='', status='Lulus Rayuan', source_type='dashboard')
                self.assertIs(_promotes(again, sem), False)     # a dashboard never displaces it


# A TNB "Bil Elektrik Anda" — label then value on the next line; amount = Caj Semasa (the
# month's charge that + Baki Terdahulu arrears = Jumlah Bil Anda). Mirrors the real layout
# validated against 8 live bills. (Sabah=SESB / Sarawak=SEB differ → fall to Gemini.)
_TNB = """Bil Elektrik Anda
ALAMAT POS
AHMAD BIN TESTABU
12 JALAN UJIAN
TAMAN TEST
50000 KUALA LUMPUR
WP KUALA LUMPUR
TARIKH BIL
05.05.2026
TEMPOH BIL
04.04.2026 - 03.05.2026
(30 Hari)
NO. AKAUN
220000000000
TARIF
Domestik Am
BAYARAN BAGI TEMPOH
04.04.2026 - 03.05.2026
RM72.15
Jumlah Bil Anda (RM)
576.65
Baki Terdahulu (RM)
268.45
Caj Semasa (RM)
308.22
Tenaga Nasional Berhad 999999999901 (200866-W)
"""

# The myTNB "Express Payment / Verify Your Account" screen (S6 item 5: not a bill).
_EXPRESS = ("myTNB\nExpress Payment\nPay your electricity bill conveniently here\n"
            "1. Verify Your Account\n220000000000\n2, JLN UJIAN, TMN TEST, 40400,\nSHAH ALAM, Selangor.\n"
            "MY AMOUNT DUE\n212.05\nDue Date 14-May-2026\n"
            "I AM PAYING (RM)\n0.00\nNote: You may pay up to RM 250.00")


class TestElectricityParser(SimpleTestCase):
    def test_tnb_bill_full_read(self):
        r = parse_by_labels('electricity_bill', _TNB)
        self.assertEqual(r['name'], 'AHMAD BIN TESTABU')
        self.assertEqual(r['address'], '12 JALAN UJIAN, TAMAN TEST, 50000 KUALA LUMPUR, WP KUALA LUMPUR')
        self.assertEqual(r['amount'], 'RM308.22')          # Caj Semasa, NOT Jumlah Bil (576.65)
        self.assertEqual(r['unpaid_balance'], 'RM268.45')  # Baki Terdahulu (arrears)
        self.assertEqual(r['billing_period'], '04.04.2026 - 03.05.2026')
        self.assertEqual(r['bill_date'], '05.05.2026')     # S6 item 3: Tarikh Bil

    def test_rm_label_value_on_next_line_not_the_unit(self):
        # "Caj Semasa (RM)" then "308.22" — must read the value line, not the "(RM)" unit.
        self.assertEqual(parse_by_labels('electricity_bill', _TNB)['amount'], 'RM308.22')

    def test_non_tnb_utility_falls_to_gemini(self):
        # A Sarawak Energy / water bill etc. lacks the TNB markers → Gemini.
        self.assertIsNone(parse_by_labels('electricity_bill',
                          'SARAWAK ENERGY BERHAD\nBil Elektrik\nJumlah RM50'))
        self.assertIsNone(parse_by_labels('electricity_bill', 'SYARIKAT AIR MELAKA\nBIL AIR\nRM27'))

    def test_no_text_layer_falls_to_gemini(self):
        self.assertIsNone(parse_by_labels('electricity_bill', 'CamScanner'))

    def test_a_credit_baki_terdahulu_keeps_its_minus_sign(self):
        """TD-261 defect 1. A household IN CREDIT has a negative Baki Terdahulu; the reader used
        to drop the sign and store it as arrears of RM40.00. The sign sits AFTER the 'RM' —
        `income_engine._arrears_amount` and the cockpit both read that shape as a credit."""
        r = parse_by_labels('electricity_bill', _TNB.replace('Baki Terdahulu (RM)\n268.45',
                                                             'Baki Terdahulu (RM)\n-40.00'))
        self.assertEqual(r['unpaid_balance'], 'RM-40.00')
        self.assertEqual(r['amount'], 'RM308.22')      # the current charge is untouched

    def test_a_one_decimal_figure_keeps_its_decimals(self):
        """TD-261 defect 2. 'RM 1234.5' used to read as RM1234 — the pattern admitted two
        decimals or none. Reported as printed, not padded to two places."""
        r = parse_by_labels('electricity_bill', _TNB.replace('Caj Semasa (RM)\n308.22',
                                                             'Caj Semasa (RM)\n308.2'))
        self.assertEqual(r['amount'], 'RM308.2')

    def test_a_hyphen_between_figures_is_not_read_as_a_sign(self):
        """The guard on defect 1's fix: the minus must bind to the digits that follow it. A
        dash used as a separator ('RM 88.20 - 30/04') leaves the figure positive."""
        r = parse_by_labels('electricity_bill', _TNB.replace('Caj Semasa (RM)\n308.22',
                                                             'Caj Semasa (RM)\n- 308.22'))
        self.assertEqual(r['amount'], 'RM308.22')

    def test_mytnb_express_payment_screenshot_is_not_a_bill(self):
        # Students often submit the myTNB "Express Payment / Verify Your Account" screen instead of
        # the full bill. S6 item 5 (owner 2026-12-02, decision A): it is NOT a bill, so it never
        # locks, and the door gives it an empty deterministic read (no Gemini), stamped by lane.
        from apps.scholarship.doc_parse import not_the_bill_read
        r = not_the_bill_read('electricity_bill', _EXPRESS)
        self.assertIsNone(parse_by_labels('electricity_bill', _EXPRESS))
        self.assertEqual(r, {'fields': {}, 'warnings': [], 'error': '', 'capture': 'deterministic',
                             'parser_version': 'electricity_parse tnb_express 1.2.0'})
        # The Verify Your Account heading alone, or no amount figure, is still the same screen.
        self.assertIsNotNone(not_the_bill_read('electricity_bill', _EXPRESS.replace('Express Payment\n', '')))
        self.assertIsNotNone(not_the_bill_read('electricity_bill', _EXPRESS.replace('212.05', '')))

    def test_only_the_express_screen_in_the_electricity_slot_is_not_a_bill(self):
        from apps.scholarship.doc_parse import not_the_bill_read
        self.assertIsNone(not_the_bill_read('water_bill', _EXPRESS))
        self.assertIsNone(not_the_bill_read('electricity_bill', _TNB))             # the full PDF bill
        self.assertIsNotNone(parse_by_labels('electricity_bill', _TNB))
        # A full bill that also prints the Express Payment words keeps its read (full-bill labels).
        self.assertIsNone(not_the_bill_read('electricity_bill', _TNB + '\nExpress Payment\nAmount Due\n'))
        self.assertIsNone(not_the_bill_read('electricity_bill',
                                            'Tempoh Bil\nExpress Payment\nAmount Due\n12.05\n'))
        self.assertIsNone(not_the_bill_read('electricity_bill', 'Express Payment\n12.05\n'))  # no Amount Due
        self.assertIsNone(not_the_bill_read('electricity_bill', ''))


# OCR roadmap S6 (OCR-18): the format A address stop, the skip-read money figures, the Tarikh Bil.
_STATE = 'WP KUALA LUMPUR\n'
_TAIL_NOTICE = ('WP KUALA LUMPUR\nSila jelaskan bil anda dalam tempoh 30 hari\n1234 5678 9012\n'
                'Jumlah Bil (RM)\n576.65\n')
_MONEY_PLAIN = 'Baki Terdahulu (RM)\n268.45\nCaj Semasa (RM)\n308.22\n'


def _skip_money(rounding_label='Pelarasan Penggenapan', caj='308.22', rounding='-0.02'):
    """The money block with the Caj Semasa figure printed two lines below its label."""
    return f'Baki Terdahulu (RM)\n268.45\nCaj Semasa (RM)\n{rounding_label}\n{caj}\n{rounding}\n'


class TestElectricityFormatAS6(SimpleTestCase):
    # ── item 1: the address stops at the postcode / state line ──
    def test_address_stops_at_the_state_line(self):
        r = parse_by_labels('electricity_bill', _TNB.replace(_STATE, _TAIL_NOTICE))
        self.assertEqual(r['address'], '12 JALAN UJIAN, TAMAN TEST, 50000 KUALA LUMPUR, WP KUALA LUMPUR')

    def test_address_stops_at_the_postcode_line_when_no_state_follows(self):
        r = parse_by_labels('electricity_bill', _TNB.replace(_STATE, 'Sila jelaskan bil anda\n1234 5678\n'))
        self.assertEqual(r['address'], '12 JALAN UJIAN, TAMAN TEST, 50000 KUALA LUMPUR')

    def test_address_without_a_postcode_line_reads_as_before(self):
        r = parse_by_labels('electricity_bill', _TNB.replace('50000 KUALA LUMPUR\n', 'KUALA LUMPUR\n'))
        self.assertEqual(r['address'], '12 JALAN UJIAN, TAMAN TEST, KUALA LUMPUR, WP KUALA LUMPUR')

    # ── item 2: a figure two lines below its label, only when the sum reconciles to the sen ──
    def test_skip_read_charge_when_the_summary_reconciles(self):
        r = parse_by_labels('electricity_bill', _TNB.replace(_MONEY_PLAIN, _skip_money()))
        self.assertEqual(r['amount'], 'RM308.22')        # 268.45 + 308.22 - 0.02 = 576.65
        self.assertEqual(r['unpaid_balance'], 'RM268.45')

    def test_skip_read_with_the_plain_penggenapan_label(self):
        r = parse_by_labels('electricity_bill', _TNB.replace(_MONEY_PLAIN, _skip_money('Penggenapan')))
        self.assertEqual(r['amount'], 'RM308.22')

    def test_skip_read_blank_when_the_sum_is_off_by_a_sen(self):
        r = parse_by_labels('electricity_bill', _TNB.replace(_MONEY_PLAIN, _skip_money(rounding='-0.01')))
        self.assertEqual(r['amount'], '')                # never a figure the total does not prove
        self.assertEqual(r['unpaid_balance'], 'RM268.45')

    def test_skip_read_blank_without_a_jumlah_bil_figure(self):
        txt = _TNB.replace(_MONEY_PLAIN, _skip_money()).replace('Jumlah Bil Anda (RM)\n576.65\n', '')
        self.assertEqual(parse_by_labels('electricity_bill', txt)['amount'], '')

    def test_skip_read_blank_when_the_figure_is_rounding_sized(self):
        # The rounding printed first: the skip figure would be the rounding, not the charge.
        txt = _TNB.replace(_MONEY_PLAIN, _skip_money(caj='-0.02', rounding='308.22'))
        self.assertEqual(parse_by_labels('electricity_bill', txt)['amount'], '')

    def test_labels_stacked_above_their_figures_leave_arrears_blank(self):
        # "Baki Terdahulu", "Caj Semasa", <caj>, <baki>: both reads land on one line → no fill.
        txt = _TNB.replace(_MONEY_PLAIN, 'Baki Terdahulu (RM)\nCaj Semasa (RM)\n308.22\n268.45\n')
        r = parse_by_labels('electricity_bill', txt)
        self.assertEqual(r['amount'], 'RM308.22')
        self.assertEqual(r['unpaid_balance'], '')

    def test_plain_reads_are_never_replaced(self):
        r = parse_by_labels('electricity_bill', _TNB)
        self.assertEqual((r['amount'], r['unpaid_balance']), ('RM308.22', 'RM268.45'))

    # ── item 3: Tarikh Bil, a dd.mm.yyyy date 0-31 days after the billing period ends ──
    def test_bill_date_read(self):
        self.assertEqual(parse_by_labels('electricity_bill', _TNB)['bill_date'], '05.05.2026')

    def test_bill_date_blank_when_too_late(self):
        txt = _TNB.replace('TARIKH BIL\n05.05.2026', 'TARIKH BIL\n12.06.2026')   # 40 days after
        self.assertEqual(parse_by_labels('electricity_bill', txt)['bill_date'], '')

    def test_bill_date_blank_when_before_the_period_ends(self):
        txt = _TNB.replace('TARIKH BIL\n05.05.2026', 'TARIKH BIL\n01.05.2026')
        self.assertEqual(parse_by_labels('electricity_bill', txt)['bill_date'], '')

    def test_bill_date_blank_when_garbled(self):
        for bad in ('05.O5.2026', '5.5.2026', '31.02.2026 x', '31.13.2026'):
            txt = _TNB.replace('TARIKH BIL\n05.05.2026', 'TARIKH BIL\n' + bad)
            self.assertEqual(parse_by_labels('electricity_bill', txt)['bill_date'], '', bad)

    def test_bill_date_blank_without_a_period(self):
        txt = _TNB.replace('TEMPOH BIL\n04.04.2026 - 03.05.2026\n(30 Hari)\n', '')
        self.assertEqual(parse_by_labels('electricity_bill', txt)['bill_date'], '')

    def test_income_engine_dates_the_bill_by_its_tarikh_bil(self):
        """The live effect (S6 item 3): `_bill_as_of` prefers bill_date, so a format A bill now
        speaks to the month it was issued, not the month its period starts."""
        from apps.scholarship.income_engine.utilities import _bill_as_of
        r = parse_by_labels('electricity_bill', _TNB)
        self.assertEqual(_bill_as_of(r), (2026, 5))
        # No bill_date: the period '04.04.2026 - 03.05.2026' is a numeric range within the TD-807
        # cap, so since #88 Part 2 Rule 4 it reads its later end (May), not its start (April).
        self.assertEqual(_bill_as_of({**r, 'bill_date': ''}), (2026, 5))


# A KWSP "Penyata Ahli": name after SULIT…, fixed labels, CARUMAN rows (latest = monthly).
_KWSP = """SULIT DAN PERSENDIRIAN

AHMAD BIN TESTABU
NO 5 JALAN TEST
40000 SHAH ALAM
Selangor
PENYATA AHLI TAHUN 2026
RINGKASAN AKAUN
No. Ahli KWSP : 12345678 Tarikh Penyata : 10/06/2026
No. Kad Pengenalan : 030303140253
No. Majikan : 001307002
JUMLAH SIMPANAN: RM150,000.50
Akaun Persaraan (Akaun 1) 140,000.00 9,000.00 0.00 0.00 149,000.00
JUMLAH (RM) 150,000.50
CARUMAN SEMASA
Jan-26 Caruman - IWS 16/01/2026 221.00 187.00 408.00
Feb-26 Caruman - IWS 20/02/2026 250.00 210.00 460.00
PENGELUARAN
"""

# A Borang EC (income statement) mis-slotted into the EPF slot — none of the KWSP labels.
_BORANG_EC = """Jab Akauntan Negara Msia
Penyata Gaji Pekerja AGENSI KERAJAAN EC
PENYATA SARAAN DARIPADA PENGGAJIAN
BORANG EC INI PERLU DISEDIAKAN UNTUK DISERAHKAN KEPADA PEKERJA
A BUTIRAN PEKERJA
1. Nama Penuh Pekerja/Pesara
"""


class TestEpfParser(SimpleTestCase):
    def test_kwsp_penyata_full_read(self):
        r = parse_by_labels('epf', _KWSP)
        self.assertEqual(r['name'], 'AHMAD BIN TESTABU')
        self.assertEqual(r['nric'], '030303-14-0253')
        self.assertEqual(r['employer'], '001307002')
        self.assertEqual(r['latest_balance'], 'RM150000.50')
        self.assertEqual(r['monthly_contribution'], 'RM460.00')   # the LAST (most recent) row
        # NEW: the AVERAGE over both months (408 + 460) / 2 = 434, with the count + status,
        # plus the statement date + a best-effort address block.
        self.assertEqual(r['avg_monthly_contribution'], 'RM434.00')
        self.assertEqual(r['months_counted'], '2')
        self.assertEqual(r['contribution_status'], 'has')
        self.assertEqual(r['statement_date'], '10/06/2026')
        self.assertIn('40000 SHAH ALAM', r['address'])
        self.assertEqual(r['year'], '2026')

    def test_zero_contribution_is_a_signal_not_unreadable(self):
        # "Tiada Transaksi" → a GENUINE zero (no formal salary), distinct from an unreadable table.
        zero = _KWSP.replace(
            'Jan-26 Caruman - IWS 16/01/2026 221.00 187.00 408.00\n'
            'Feb-26 Caruman - IWS 20/02/2026 250.00 210.00 460.00\n',
            'Tiada Transaksi\n')
        r = parse_by_labels('epf', zero)
        self.assertEqual(r['contribution_status'], 'zero')
        self.assertEqual(r['avg_monthly_contribution'], 'RM0.00')

    def test_unreadable_caruman_is_unknown_not_zero(self):
        # The Penyata is recognised but the CARUMAN table didn't parse → 'unknown', NOT 'zero'
        # (#72: a parse miss must never be read as "no income").
        no_rows = _KWSP.replace(
            'Jan-26 Caruman - IWS 16/01/2026 221.00 187.00 408.00\n'
            'Feb-26 Caruman - IWS 20/02/2026 250.00 210.00 460.00\n', '')
        r = parse_by_labels('epf', no_rows)
        self.assertEqual(r['contribution_status'], 'unknown')
        self.assertEqual(r['avg_monthly_contribution'], '')

    def test_borang_ec_in_epf_slot_returns_none_misslot_detection(self):
        # The deterministic parser refuses a non-KWSP doc → Gemini reads it (and the
        # mis-slot is visible because no KWSP fields were captured).
        self.assertIsNone(parse_by_labels('epf', _BORANG_EC))

    def test_employer_blanks_when_label_value_adjacency_breaks(self):
        # Image OCR can put a non-numeric line after "No. Majikan" → employer must blank,
        # not capture "RINGKASAN" / ":".
        broken = _KWSP.replace('No. Majikan : 001307002', 'No. Majikan\nRINGKASAN AKAUN')
        self.assertEqual(parse_by_labels('epf', broken)['employer'], '')

    # ── TD-EPF-1 (reader 1.4.0): the No. Majikan, never the member's IC ──────────────────────
    _LABELS_INLINE = 'No. Kad Pengenalan : 030303140253\nNo. Majikan : 001307002'

    def _employer(self, block):
        from apps.scholarship.income_engine.salary_figures import epf_no_employer
        r = parse_by_labels('epf', self._edit(_KWSP, self._LABELS_INLINE, block))
        return r['employer'], epf_no_employer(r), r['nric']

    def test_labels_printed_as_a_block_read_the_employer_not_the_ic(self):
        # The labels above their values: the line after "No. Majikan" is the IC. It was stored as
        # the employer ('030303140253'); now the nine-digit number below it is read.
        for block in ('No. Kad Pengenalan\nNo. Majikan\n: 030303140253\n: 001307002',
                      'No. Kad Pengenalan\nNo. Majikan\n030303140253\n001307002',
                      'No. Kad Pengenalan\nNo. Majikan\n:030303140253\n:001307002'):
            employer, no_employer, nric = self._employer(block)
            self.assertEqual(employer, '001307002', block)
            self.assertNotEqual(employer, nric.replace('-', ''))
            self.assertFalse(no_employer)

    def test_member_number_and_ic_before_the_employer_are_skipped(self):
        block = ('No. Kad Pengenalan\nNo. Majikan\nStatus Ahli (Nota 1)\n: 12345678\n:030303140253\n'
                 '001307002')
        self.assertEqual(self._employer(block)[0], '001307002')

    def test_all_zeros_on_the_line_after_the_ic_keeps_the_no_employer_proof(self):
        employer, no_employer, _ = self._employer(
            'No. Kad Pengenalan\nNo. Majikan\n: 000101140253\n: 000000000')
        self.assertEqual((employer, no_employer), ('000000000', True))

    def test_all_zeros_inline_keeps_the_no_employer_proof(self):
        employer, no_employer, _ = self._employer(
            'No. Kad Pengenalan : 030303140253\nNo. Majikan : 000000000')
        self.assertEqual((employer, no_employer), ('000000000', True))

    def test_the_ic_after_the_label_is_never_the_employer(self):
        # Only the IC follows the label (12 digits, plain, dashed or spaced): blank, not the IC,
        # and never a no-employer proof.
        for block in ('No. Kad Pengenalan\nNo. Majikan\n: 030303140253',
                      'No. Kad Pengenalan : 030303-14-0253\nNo. Majikan : 030303-14-0253',
                      'No. Kad Pengenalan : 030303140253\nNo. Majikan : 030303140253',
                      'No. Kad Pengenalan : 030303 14 0253\nNo. Majikan\n030303 14 0253'):
            self.assertEqual(self._employer(block)[:2], ('', False), block)

    def test_a_label_with_no_number_is_blank(self):
        for block in ('No. Kad Pengenalan : 030303140253\nNo. Majikan',
                      'No. Kad Pengenalan : 030303140253\nNo. Majikan :',
                      'No. Kad Pengenalan : 030303140253\nNo. Majikan : RINGKASAN'):
            self.assertEqual(self._employer(block)[:2], ('', False), block)

    def test_a_number_that_is_not_nine_digits_alone_is_blank(self):
        for block in ('No. Kad Pengenalan : 030303140253\nNo. Majikan : 00130700',
                      'No. Kad Pengenalan : 030303140253\nNo. Majikan : 0013070021',
                      'No. Kad Pengenalan : 030303140253\nNo. Majikan\n001307002 SDN BHD'):
            self.assertEqual(self._employer(block)[0], '', block)

    def test_two_different_employer_numbers_are_blank(self):
        block = 'No. Kad Pengenalan : 030303140253\nNo. Majikan : 001307002\nNo. Majikan : 000000000'
        self.assertEqual(self._employer(block)[:2], ('', False))

    def test_two_nine_digit_lines_under_one_label_are_blank(self):
        # Review r1: the window took the first nine-digit line, so the zeros above a real employer
        # number read as "no employer" (and the other order hid the zeros). Both orders: blank.
        for block in ('No. Kad Pengenalan\nNo. Majikan\nNo. Ahli KWSP\n: 030303140253\n: 000000000\n: 001307002',
                      'No. Kad Pengenalan\nNo. Majikan\nNo. Ahli KWSP\n: 030303140253\n: 001307002\n: 000000000'):
            self.assertEqual(self._employer(block)[:2], ('', False), block)

    def test_a_slash_suffix_after_the_number_is_blank(self):
        # TD-1008 (1.4.1): a space before the slash suffix is refused too, never the zeros.
        for block in ('No. Kad Pengenalan : 030303140253\nNo. Majikan : 000000000/01',
                      'No. Kad Pengenalan : 030303140253\nNo. Majikan : 000000000 /01',
                      'No. Kad Pengenalan : 030303140253\nNo. Majikan : 000000000  / 01',
                      'No. Kad Pengenalan : 030303140253\nNo. Majikan : 001307002 /01',
                      'No. Kad Pengenalan : 030303140253\nNo. Majikan : 001307002-A'):
            self.assertEqual(self._employer(block)[:2], ('', False), block)

    def test_a_number_far_below_the_label_is_not_taken(self):
        block = 'No. Kad Pengenalan : 030303140253\nNo. Majikan\n' + 'x\n' * 8 + '001307002'
        self.assertEqual(self._employer(block)[0], '')

    def test_inline_nine_digit_employer_reads_as_before(self):
        self.assertEqual(parse_by_labels('epf', _KWSP)['employer'], '001307002')
        employer, _, _ = self._employer(
            'No. Kad Pengenalan : 030303140253\nNo. Majikan : 001307002 Tarikh Penyata : 10/06/2026')
        self.assertEqual(employer, '001307002')

    def test_non_kwsp_text_returns_none(self):
        self.assertIsNone(parse_by_labels('epf', 'just some random text with no kwsp markers'))

    # ── TD-EPF (reader 1.3.0): the statement date and the balance, as live PDFs print them ────
    def test_label_alone_statement_date_drops_the_leading_colon(self):
        # "Tarikh Penyata" alone on its line, the value on the next as ': dd/mm/yyyy' (the real
        # layout the synthetic twins copy). It was stored as ': 31/05/2026'.
        from apps.scholarship.tests.fixtures_epf import FLAT_FIVE
        self.assertIn('Tarikh Penyata\n: 31/05/2026\n', FLAT_FIVE)
        self.assertEqual(parse_by_labels('epf', FLAT_FIVE)['statement_date'], '31/05/2026')
        tight = self._edit(FLAT_FIVE, ': 31/05/2026\n', ':31/05/2026\n')
        self.assertEqual(parse_by_labels('epf', tight)['statement_date'], '31/05/2026')

    def test_a_colon_alone_statement_date_falls_back_to_the_year(self):
        from apps.scholarship.tests.fixtures_epf import FLAT_FIVE
        r = parse_by_labels('epf', self._edit(FLAT_FIVE, ': 31/05/2026\n', ':\n'))
        self.assertEqual((r['statement_date'], r['year']), ('2026', '2026'))

    def test_a_balance_with_a_comma_and_no_digit_is_blank_not_rm(self):
        r = parse_by_labels('epf', self._edit(_KWSP, 'JUMLAH SIMPANAN: RM150,000.50',
                                              'JUMLAH SIMPANAN: RM ,'))
        self.assertEqual(r['latest_balance'], '')
        self.assertEqual(r['name'], 'AHMAD BIN TESTABU')            # the rest still reads

    def test_a_digitless_balance_keeps_the_read_or_refuse_gate(self):
        # No name, no NRIC and a balance cell of ',' : still a rules read (as before 1.3.0), only
        # its balance blank. The blank must not send the statement to the AI on its own.
        bare = 'PENYATA AHLI TAHUN 2026\nAhli KWSP\nJUMLAH SIMPANAN: ,\n'
        r = parse_by_labels('epf', bare)
        self.assertIsNotNone(r)
        self.assertEqual((r['name'], r['nric'], r['latest_balance']), ('', '', ''))
        self.assertIsNone(parse_by_labels('epf', 'PENYATA AHLI TAHUN 2026\nAhli KWSP\n'))

    # ── TD-EPF part 2: the real balance off the PDF text layer (synthetic twin of its layout) ──
    def test_text_layer_note_above_the_label_reads_the_real_balance(self):
        from apps.scholarship.doc_parse_text import find_value
        from apps.scholarship.tests.fixtures_epf import TEXT_LAYER, TEXT_LAYER_NOTE
        # The cause: the first "jumlah simpanan" is inside the note's sentence, before the label.
        self.assertTrue(TEXT_LAYER_NOTE.endswith(find_value(TEXT_LAYER, r'jumlah\s+simpanan')))
        r = parse_by_labels('epf', TEXT_LAYER)
        self.assertEqual(r['latest_balance'], 'RM8150.00')
        self.assertEqual((r['name'], r['nric'], r['statement_date']),
                         ('RAVI A/L CONTOHSAMY', '030303-14-0208', '31/10/2026'))
        self.assertEqual((r['months_counted'], r['monthly_contribution']), ('2', 'RM550.00'))

    def test_a_figure_inside_the_note_is_never_the_balance(self):
        from apps.scholarship.tests.fixtures_epf import TEXT_LAYER, TEXT_LAYER_NOTE
        # The same note worded with no comma before its age figure: the old first-match read
        # would have stored 'RM55'. With the real label line it still reads the real balance...
        no_comma = self._edit(TEXT_LAYER, TEXT_LAYER_NOTE,
                              'Akaun 55 ialah jumlah simpanan ahli berumur 55')
        self.assertEqual(parse_by_labels('epf', no_comma)['latest_balance'], 'RM8150.00')
        # ...and without it, nothing — never the sentence's figure.
        no_label = self._edit(no_comma, 'JUMLAH SIMPANAN: RM8,150.00\n', '')
        self.assertEqual(parse_by_labels('epf', no_label)['latest_balance'], '')
        self.assertEqual(parse_by_labels('epf', self._edit(TEXT_LAYER, 'JUMLAH SIMPANAN: RM8,150.00\n',
                                                           ''))['latest_balance'], '')

    def test_a_note_ending_on_the_label_does_not_take_the_next_line(self):
        from apps.scholarship.tests.fixtures_epf import TEXT_LAYER, TEXT_LAYER_NOTE
        # The sentence wrapped so the label ends its line and the next line opens with the age.
        wrapped = self._edit(TEXT_LAYER, TEXT_LAYER_NOTE + '\ntahun.',
                             'Akaun 55 merujuk kepada jumlah simpanan\n55 tahun ke atas.')
        self.assertEqual(parse_by_labels('epf', wrapped)['latest_balance'], 'RM8150.00')
        alone = self._edit(wrapped, 'JUMLAH SIMPANAN: RM8,150.00\n', '')
        self.assertEqual(parse_by_labels('epf', alone)['latest_balance'], '')

    def test_two_different_balances_are_blank(self):
        from apps.scholarship.tests.fixtures_epf import TEXT_LAYER
        two = self._edit(TEXT_LAYER, 'JUMLAH SIMPANAN: RM8,150.00\n',
                         'JUMLAH SIMPANAN: RM8,150.00\nJUMLAH SIMPANAN: RM9,150.00\n')
        self.assertEqual(parse_by_labels('epf', two)['latest_balance'], '')
        same = self._edit(TEXT_LAYER, 'JUMLAH SIMPANAN: RM8,150.00\n',
                          'JUMLAH SIMPANAN: RM8,150.00\nJUMLAH SIMPANAN : RM 8,150.00\n')
        self.assertEqual(parse_by_labels('epf', same)['latest_balance'], 'RM8150.00')

    def test_balance_label_shapes_that_read(self):
        from apps.scholarship.tests.fixtures_epf import TEXT_LAYER
        cases = {'JUMLAH SIMPANAN: RM8,150.00 (sehingga 31/10/2026)': 'RM8150.00',
                 'JUMLAH SIMPANAN (RM) 8,150.00': 'RM8150.00',
                 'JUMLAH SIMPANAN\n: RM 8,150.00': 'RM8150.00',
                 'JUMLAH SIMPANAN\nRM8,150.5': 'RM8150.5',
                 'JUMLAH SIMPANAN: RM8,150.005': '',          # a figure that runs on is not read
                 'JUMLAH SIMPANAN\nRM8,150.00 Akaun Emas': '',  # label alone: the next line IS it
                 'JUMLAH SIMPANAN: Rujuk Ringkasan': ''}
        for line, want in cases.items():
            with self.subTest(line=line):
                text = self._edit(TEXT_LAYER, 'JUMLAH SIMPANAN: RM8,150.00', line)
                self.assertEqual(parse_by_labels('epf', text)['latest_balance'], want)

    def test_balance_wrong_number_probes_refuse(self):
        from apps.scholarship.tests.fixtures_epf import TEXT_LAYER
        probes = ['jumlah simpanan 55 tahun ke atas RM 1,000',
                  'Nota jumlah simpanan: 2025 dividen',
                  'Jumlah simpanan RM 10,000 akan dikreditkan',
                  'JUMLAH SIMPANAN: RM1 234.56',
                  'JUMLAH SIMPANAN: RM1, 234.56',
                  'JUMLAH SIMPANAN\n2026',
                  'JUMLAH SIMPANAN: RM1,2,3',
                  'JUMLAH SIMPANAN: ٣٤٥.00',     # non-ASCII digits (review r2 nit)
                  'JUMLAH SIMPANAN\nRM1,234.56 (nota)']          # next-line form takes no note
        for line in probes:
            with self.subTest(line=line):
                text = self._edit(TEXT_LAYER, 'JUMLAH SIMPANAN: RM8,150.00', line)
                self.assertEqual(parse_by_labels('epf', text)['latest_balance'], '')

    def test_balance_keep_cases_and_numeric_equality(self):
        from apps.scholarship.tests.fixtures_epf import TEXT_LAYER
        cases = {'JUMLAH SIMPANAN: RM 1,234.56': 'RM1234.56',
                 'JUMLAH SIMPANAN RM1234.56': 'RM1234.56',
                 'JUMLAH SIMPANAN (RM) 1,234.56': 'RM1234.56',
                 'jumlah simpanan: RM1,234.56': 'RM1234.56',
                 '  JUMLAH SIMPANAN\n  RM1,234.56': 'RM1234.56',
                 'JUMLAH SIMPANAN\n1,234.56': 'RM1234.56',
                 'JUMLAH SIMPANAN: RM0.00': 'RM0.00',
                 'JUMLAH SIMPANAN: RM0': 'RM0',
                 'JUMLAH SIMPANAN: RM1,234.5\nJUMLAH SIMPANAN: 1,234.50': 'RM1234.5',
                 'JUMLAH SIMPANAN: RM1,234.56\nJUMLAH SIMPANAN: RM1,234.56': 'RM1234.56',
                 'JUMLAH SIMPANAN: RM1,234.56\nJUMLAH SIMPANAN: RM2,234.56': '',
                 # review round 2: a leading minus is the figure's sign, not a separator
                 'JUMLAH SIMPANAN -5,000.00': 'RM-5000.00',
                 'JUMLAH SIMPANAN: -5,000.00': 'RM-5000.00',
                 'JUMLAH SIMPANAN - RM5,000.00': 'RM5000.00',
                 'JUMLAH \t SIMPANAN  :   RM  1,234.56': 'RM1234.56'}
        for line, want in cases.items():
            with self.subTest(line=line):
                text = self._edit(TEXT_LAYER, 'JUMLAH SIMPANAN: RM8,150.00', line)
                self.assertEqual(parse_by_labels('epf', text)['latest_balance'], want)

    def test_balance_padded_label_line_is_fast(self):
        # Review round 2: adjacent optional spaces backtracked cubically (1600 spaces took ~30 s, so
        # 5000 would take far past the backstop). TD-693: time is only the hang backstop.
        from apps.scholarship.doc_parse_epf import _epf_balance
        from apps.scholarship.tests._timing import wall_backstop
        with wall_backstop(self):
            self.assertEqual(_epf_balance('JUMLAH SIMPANAN' + ' ' * 5000 + 'x'), '')
            self.assertEqual(_epf_balance('JUMLAH SIMPANAN' + ' \t' * 3000 + 'RM1,234.56'), 'RM1234.56')

    def test_good_layouts_read_as_before(self):
        from apps.scholarship.tests.fixtures_epf import SYNTHETIC
        r = parse_by_labels('epf', _KWSP)                          # inline 'Tarikh Penyata : ...'
        self.assertEqual((r['statement_date'], r['latest_balance']), ('10/06/2026', 'RM150000.50'))
        expect = {'flat_five': ('31/05/2026', 'RM31250.40'),
                  'year_twelve': ('31/12/2025', 'RM182004.15'),
                  'varying_six': ('30/06/2026', 'RM64880.00'),
                  'tiada': ('31/05/2026', 'RM31250.40'),
                  'truncated': ('31/12/2025', 'RM12000.00')}
        for key, (text, *_rest) in SYNTHETIC.items():
            with self.subTest(statement=key):
                r = parse_by_labels('epf', text)
                self.assertEqual((r['statement_date'], r['latest_balance']), expect[key])

    # ── TD-317: the employer-share and member-share TOTALS, as the Gemini read carries them ──
    def test_rows_with_both_shares_emit_both_totals(self):
        r = parse_by_labels('epf', _KWSP)
        # Caruman Majikan 221 + 250, Caruman Ahli 187 + 210, summed by hand from the fixture.
        self.assertEqual(r['employer_contribution_total'], 'RM471.00')
        self.assertEqual(r['employee_contribution_total'], 'RM397.00')
        self.assertEqual(r['months_counted'], '2')                 # the n they are divided by

    def test_rows_with_only_a_total_are_refused(self):
        # S6 review round 2 (M1): a lone figure could be a SHARE, not the total, so a row that
        # does not print its three figures refuses the table → 'unknown' (the AI read decides).
        totals_only = _KWSP.replace('221.00 187.00 408.00', '408.00').replace(
            '250.00 210.00 460.00', '460.00')
        r = parse_by_labels('epf', totals_only)
        self.assertNotIn('employer_contribution_total', r)
        self.assertNotIn('employee_contribution_total', r)
        self.assertEqual((r['contribution_status'], r['monthly_contribution'], r['months_counted']),
                         ('unknown', '', ''))

    def test_ONE_row_without_a_split_drops_both_totals(self):
        """All or nothing: the totals are divided by `months_counted`, which counts every row."""
        r = parse_by_labels('epf', _KWSP.replace('250.00 210.00 460.00', '460.00'))
        self.assertNotIn('employer_contribution_total', r)
        self.assertEqual(r['contribution_status'], 'unknown')

    def test_shares_that_do_not_add_up_are_a_misread_not_a_total(self):
        r = parse_by_labels('epf', _KWSP.replace('221.00 187.00 408.00', '221.00 178.00 408.00'))
        self.assertNotIn('employer_contribution_total', r)
        self.assertNotIn('employee_contribution_total', r)
        self.assertEqual(r['contribution_status'], 'unknown')       # S6 review round 2 (M1)

    def test_a_zero_statement_carries_no_totals(self):
        zero = _KWSP.replace('Jan-26 Caruman - IWS 16/01/2026 221.00 187.00 408.00\n'
                             'Feb-26 Caruman - IWS 20/02/2026 250.00 210.00 460.00\n',
                             'Tiada Transaksi\n')
        self.assertNotIn('employer_contribution_total', parse_by_labels('epf', zero))

    # ── Review F2: real OCR prints the CARUMAN table ONE CELL PER LINE. ──────────────────────
    # ⚠ SYNTHETIC TWINS, NOT THE CORPUS. The real statements (`eval/snapshots`) are gitignored
    # PII, absent from the deploy gate, so a test reading them is green here and red there
    # (build 2650b9c7, 2026-10-01). `fixtures_epf` copies their LAYOUT with invented people and
    # amounts; the real-corpus measurement is `eval/epf_table_check.py`, run by hand.

    @staticmethod
    def _edit(text, old, new):
        """One replacement that MUST land — a mutation that finds nothing would test nothing."""
        assert text.count(old) == 1, (old, text.count(old))
        return text.replace(old, new)

    def test_one_cell_per_line_statements_yield_both_totals(self):
        from apps.scholarship.tests.fixtures_epf import SYNTHETIC
        tabled = {k: v for k, v in SYNTHETIC.items() if v[1]}
        self.assertGreaterEqual(len(tabled), 3, 'the synthetic set lost a tabled statement')
        for key, (text, months, er, ee) in tabled.items():
            with self.subTest(statement=key):
                r = parse_by_labels('epf', text)
                self.assertEqual((r['employer_contribution_total'],
                                  r['employee_contribution_total'], r['months_counted'],
                                  r['contribution_status']), (er, ee, str(months), 'has'))

    def test_a_one_cell_per_line_statement_reads_to_the_sen(self):
        # flat_five: five rows of Majikan 230.00 + Ahli 195.00 = 425.00, summed by hand.
        from apps.scholarship.tests.fixtures_epf import FLAT_FIVE
        r = parse_by_labels('epf', FLAT_FIVE)
        self.assertEqual((r['employer_contribution_total'], r['employee_contribution_total'],
                          r['months_counted'], r['avg_monthly_contribution'],
                          r['monthly_contribution']),
                         ('RM1150.00', 'RM975.00', '5', 'RM425.00', 'RM425.00'))

    def test_a_tiada_transaksi_statement_is_still_zero_with_no_totals(self):
        from apps.scholarship.tests.fixtures_epf import TIADA
        r = parse_by_labels('epf', TIADA)
        self.assertEqual(r['contribution_status'], 'zero')
        self.assertNotIn('employer_contribution_total', r)

    def test_a_statement_cut_off_above_its_table_is_unknown_with_no_totals(self):
        from apps.scholarship.tests.fixtures_epf import TRUNCATED
        r = parse_by_labels('epf', TRUNCATED)
        self.assertEqual((r['contribution_status'], r['months_counted']), ('unknown', ''))
        self.assertNotIn('employer_contribution_total', r)

    def test_cell_layout_all_or_nothing(self):
        from apps.scholarship.tests.fixtures_epf import FLAT_FIVE as text
        with self.subTest('a row whose shares do not add up'):
            r = parse_by_labels('epf', self._edit(text, '230.00\n195.00\n425.00\n15/02',
                                                  '230.00\n159.00\n425.00\n15/02'))
            self.assertNotIn('employer_contribution_total', r)
        with self.subTest('a row missing a cell'):
            r = parse_by_labels('epf', self._edit(text, '15/02/2026\n230.00\n', '15/02/2026\n'))
            self.assertNotIn('employer_contribution_total', r)
            self.assertEqual(r['contribution_status'], 'unknown')     # as before F2: unread
        with self.subTest('more month labels than rows'):
            r = parse_by_labels('epf', self._edit(text, 'Mei-26\nCaruman IWS\n',
                                                  'Mei-26\nCaruman IWS\nJun-26\nCaruman IWS\n'))
            self.assertNotIn('employer_contribution_total', r)
        with self.subTest('a grand total that disagrees with the rows'):
            r = parse_by_labels('epf', self._edit(text, '2,125.00', '2,135.00'))
            self.assertNotIn('employer_contribution_total', r)

    def test_the_epf_module_imports_FIRST_in_a_fresh_interpreter(self):
        """Review F3: either import order must work. A fresh interpreter, so nothing has loaded
        `doc_parse` before it; and the parser must still be registered afterwards."""
        import os
        import subprocess
        import sys
        api = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))))
        code = ('from apps.scholarship import doc_parse_epf; '
                'from apps.scholarship import doc_parse; '
                'assert doc_parse._PARSERS["epf"] is doc_parse_epf._parse_epf; print("ok")')
        res = subprocess.run([sys.executable, '-c', code], cwd=api, capture_output=True,
                             text=True, encoding='utf-8', errors='replace', timeout=120)
        self.assertEqual((res.returncode, res.stdout.strip()), (0, 'ok'), res.stderr[-800:])

    def test_the_moved_parser_is_the_registered_one_and_keeps_its_old_names(self):
        from apps.scholarship import doc_parse_epf
        self.assertIs(doc_parse._PARSERS['epf'], doc_parse_epf._parse_epf)
        for name in ('_parse_epf', '_caruman_amounts', '_last_caruman', '_epf_address',
                     '_CARUMAN_RE'):
            self.assertIs(getattr(doc_parse, name), getattr(doc_parse_epf, name), name)


# A JPN LM15 BC as Vision reads it — sections interleaved, English "Name" labels present,
# the child's IC under "No. Daftar" (NOT captured as a parent), parents under "No. Kad
# Pengenalan" (father then mother), one NRIC spaced as JPN OCR renders it.
_BC = """JPN. LM15
KERAJAAN MALAYSIA
SIJIL KELAHIRAN
BIRTH CERTIFICATE
030303-14-0254
No. Daftar
Register No
CA99999
Nama Penuh TESTCHILD A/P TESTFATHER
Full Name
KANAK-KANAK / CHILD
Tarikh dan Waktu Kelahiran 08 OGOS 2008
Nama TESTFATHER A/L TESTGRANDF
Name
No. Kad Pengenalan 030303-14-0257
BAPA/FATHER
IBU / MOTHER
Nama
Name
TESTMOTHER A/P TESTGRANDM
No. Kad Pengenalan 030303 - 14 - 0258
"""

# LM05 with a MONONYM child (the #55 / HARINI shape).
_BC_MONONYM = """JPN. LM05
SIJIL KELAHIRAN
Nama
TESTKID
KANAK-KANAK
Nama
TESTDAD A/L GRANDPA
No. Kad Pengenalan
030303-14-0257
Nama
TESTMUM A/P GRANDMA
No. Kad Pengenalan
030303-14-0258
"""


class TestBcParser(SimpleTestCase):
    def test_lm15_child_and_both_parents_with_spaced_nric(self):
        r = parse_by_labels('birth_certificate', _BC)
        self.assertEqual(r['bc_child_name'], 'TESTCHILD A/P TESTFATHER')   # not the "Name" label
        self.assertEqual(r['bc_child_nric'], '')                          # No.Daftar IC not a parent
        self.assertEqual(r['bc_father_name'], 'TESTFATHER A/L TESTGRANDF')
        self.assertEqual(r['bc_father_nric'], '030303-14-0257')
        self.assertEqual(r['bc_mother_name'], 'TESTMOTHER A/P TESTGRANDM')
        self.assertEqual(r['bc_mother_nric'], '030303-14-0258')           # normalised from spaced

    def test_lm05_mononym_child(self):
        r = parse_by_labels('birth_certificate', _BC_MONONYM)
        self.assertEqual(r['bc_child_name'], 'TESTKID')                   # mononym, not a parent
        self.assertEqual(r['bc_father_name'], 'TESTDAD A/L GRANDPA')
        self.assertEqual(r['bc_father_nric'], '030303-14-0257')
        self.assertEqual(r['bc_mother_name'], 'TESTMUM A/P GRANDMA')

    def test_letterhead_not_taken_as_child(self):
        # app #10: OCR put "KERAJAAN MALAYSIA" right where the child name is scanned (after a
        # bare 'Nama' label) — the parser must skip the letterhead and find the real child.
        bc = """SIJIL KELAHIRAN
BIRTH CERTIFICATE
Nama
KERAJAAN MALAYSIA
KAVIYASRI A/P TESTFATHER
KANAK-KANAK
Nama
TESTDAD A/L GRANDPA
No. Kad Pengenalan 030303-14-0257
Nama
TESTMUM A/P GRANDMA
No. Kad Pengenalan 030303-14-0258
"""
        r = parse_by_labels('birth_certificate', bc)
        self.assertEqual(r['bc_child_name'], 'KAVIYASRI A/P TESTFATHER')   # not "KERAJAAN MALAYSIA"

    def test_only_letterhead_no_real_child_falls_to_gemini(self):
        # If the only "name-like" line is a letterhead, defer to Gemini rather than return it.
        bc = """SIJIL KELAHIRAN
Nama
KERAJAAN MALAYSIA
No. Kad Pengenalan 030303-14-0257
No. Kad Pengenalan 030303-14-0258
"""
        self.assertIsNone(parse_by_labels('birth_certificate', bc))

    def test_misslotted_ic_in_bc_slot_returns_none(self):
        # A MyKad uploaded into the BC slot (the "mother ic.png" case) → not a BC → Gemini.
        self.assertIsNone(parse_by_labels('birth_certificate',
                          'KAD PENGENALAN\nMYKAD\nNAMA SESEORANG BIN ALI\n030303-14-0260'))

    def test_partial_bc_one_parent_falls_to_gemini(self):
        partial = """SIJIL KELAHIRAN
BIRTH CERTIFICATE
Nama Penuh ANAK A/P BAPA
Nama IBU A/P DATUK
No. Kad Pengenalan 030303-14-0258
"""
        self.assertIsNone(parse_by_labels('birth_certificate', partial))



# Water bills — shared Malay labels (Bil Semasa = current, Baki Terdahulu / Tunggakan = arrears).
_WATER_AIRSGR = """INVOIS
BIL AIR
KANDASAMY A/L TESTSAMY
NO 2 JLN 25/27C TMN SRI MUDA
40400 SHAH ALAM
Wilayah
Tarikh
: 12/05/2026
RINGKASAN BIL
Baki Terdahulu RM 39.85
Bayaran Sehingga Kini (Bayaran Terakhir 08/04/2026)
Bil Semasa (Bayar Sebelum 15/06/2026) RM 13.00
Jumlah Perlu Dibayar RM 52.85
No. Akaun :3482012000
"""

# a80-style OCR interleaving: the header label/value pairs get shuffled, so the "Tarikh" date sits a
# line or two below the label (with the Wilayah value spliced between).
_WATER_INTERLEAVED = """INVOIS
BIL AIR
LETCHUMY A/P TESTAMMAL
41200 KLANG SELANGOR
Tarikh
: Hulu Selangor
: 26/05/2026
Baki Terdahulu RM 20.00
Bil Semasa (Bayar Sebelum 25/06/2026) RM 30.00
Jumlah Perlu Dibayar RM 50.00
No. Akaun :8659871000
"""

_WATER_MASKED = """INVOIS
BIL AIR
L*****G
42200 KAPAR SELANGOR
Baki Terdahulu RM 25.70
Bil Semasa (Bayar Sebelum 11/06/2026) RM 25.95
Jumlah Perlu Dibayar RM 51.65
No. Akaun :6400040000
"""


class TestWaterParser(SimpleTestCase):
    def test_air_selangor_amount_and_arrears(self):
        r = parse_by_labels('water_bill', _WATER_AIRSGR)
        self.assertEqual(r['name'], 'KANDASAMY A/L TESTSAMY')
        self.assertEqual(r['amount'], 'RM13.00')          # Bil Semasa (after the inline date clause)
        self.assertEqual(r['unpaid_balance'], 'RM39.85')  # Baki Terdahulu
        # The bill is dated from the "Tarikh" header (so recency works) — NOT the due date
        # (15/06/2026) or the last-payment date (08/04/2026).
        self.assertEqual(r['bill_date'], '12/05/2026')
        # #117 fix: the address is now read (postcode-anchored: street line + postcode line), never
        # the hardcoded '' that made _bill_needs_upload re-ask forever.
        self.assertEqual(r['address'], 'NO 2 JLN 25/27C TMN SRI MUDA 40400 SHAH ALAM')

    def test_no_readable_address_bails_to_gemini(self):
        # THE #117 load-bearing rule: a recognised water bill whose address can't be read must
        # return None (→ Gemini), never a dict with a blank address (which looped #36/#66).
        no_addr = ("BIL AIR\nSOME HOLDER\nBaki Terdahulu RM 5.00\n"
                   "Bil Semasa RM 20.00\nJumlah Perlu Dibayar RM 25.00\nNo. Akaun :1\n")
        self.assertIsNone(parse_by_labels('water_bill', no_addr))

    def test_bill_date_survives_ocr_interleaving(self):
        # a80-style: the "Tarikh" date sits two lines below the label (Wilayah value spliced in).
        r = parse_by_labels('water_bill', _WATER_INTERLEAVED)
        self.assertEqual(r['bill_date'], '26/05/2026')    # not the due date 25/06/2026

    def test_masked_name_still_reads_amounts(self):
        r = parse_by_labels('water_bill', _WATER_MASKED)
        self.assertEqual(r['name'], '')                   # company masked it → soft, fine
        self.assertEqual(r['amount'], 'RM25.95')
        self.assertEqual(r['unpaid_balance'], 'RM25.70')
        # No "Tarikh" header (only a "Bayar Sebelum" due date) → bill_date empty, NOT the due date.
        self.assertEqual(r['bill_date'], '')

    def test_tunggakan_arrears_variant(self):
        txt = ("BIL AIR\nTESTNAME A/P RAJU\n8 LORONG TEST\n41000 KLANG\n"
               "Tunggakan RM 10.00\nBil Semasa RM 27.22\nNo. Akaun 123\n")
        r = parse_by_labels('water_bill', txt)
        self.assertEqual(r['amount'], 'RM27.22')
        self.assertEqual(r['unpaid_balance'], 'RM10.00')  # via the Tunggakan alternate
        self.assertEqual(r['address'], '8 LORONG TEST 41000 KLANG')

    def test_non_water_or_unrecognised_defers(self):
        self.assertIsNone(parse_by_labels('water_bill', 'CamScanner'))
        self.assertIsNone(parse_by_labels('water_bill', 'SYARIKAT XYZ\nsome bill\nRM50'))
