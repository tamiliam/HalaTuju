"""The Exact offer read 2.0.0 (offer exact-read S5, 2026-11-03): one synthetic twin per failure class the
real corpus showed (A-E), the two wrong values (poly offer date, matric range), the reporting date as a
DATE ONLY (owner ruling 2026-11-03), the output conventions and the offer-title requirement.

Synthetic text only — invented names, ICs and schools (rule: tests never read the gitignored corpus,
`test_no_gitignored_corpus.py`). Each twin copies the SHAPE of a real layout, never its content."""
from django.test import SimpleTestCase

from apps.scholarship.offer_parse import PARSER_VERSION, diagnose, first_date, parse_govt_offer
from apps.scholarship.tests._timing import assert_linear

# ── A. STPM photo: six numbered labels, the numbers split from their words, a school code line, an
# address under the school, the school's name wrapped onto a second line, "Melapor".
STPM_SIX = """SURAT TAWARAN CETAKAN KOMPUTER
SEKTOR OPERASI SEKOLAH
KEMENTERIAN PENDIDIKAN MALAYSIA
TARIKH CETAKAN: 02 MEI 2031
Rujukan Kami : KPM.600-4/1/22 (34) 000101019999
Tarikh: 28 April 2031
Nama: QORIN A/L VESTRAN
No. Kad Pengenalan: 030303100211
TAWARAN KEMASUKAN KE TINGKATAN ENAM SEMESTER 1 TAHUN 2031
2. Sukacita dimaklumkan bahawa saudara/saudari telah ditawarkan ke Tingkatan Enam Semester 1
Tahun 2031 seperti ketetapan berikut:
2.1. Bidang
2.2. Pusat Tingkatan Enam
2.3. Tarikh Melapor Diri
2.4.
2.5.
Masa Melapor Diri
Dokumen diperlukan
(Asal dan salinan)
2.6. Pakaian
SAINS SOSIAL
ABC1234
SEKOLAH MENENGAH KEBANGSAAN TINGGI ZELVORA
UTARA
JALAN QUERIN
12345 ZELVORA
PERAK
No. Telefon: 051234567
E-mel: abc1234@moe.edu.my
14 Jun 2031 (Isnin)
Minggu hala tuju bermula selepas sesi pendaftaran.
7:30 Pagi
i. Surat Tawaran
Kemas dan sopan
"""

# ── B. Matriculation text layer glued onto one line (the K of "K/P" stuck to the name), with the
# engineering letter's "Aliran" label and the issue date glued after the reference.
MATRIC_GLUED = ("ZENTARO A/L MIRVEXK/P : 000101080355NO MATRIK : MA1234567890NO 5, JALAN QORA 2, TAMAN "
                "ZELVA, 31400 IPOH,PERAK Saudara/ Saudari, TAWARAN KEMASUKAN PROGRAM MATRIKULASI KEMENTERIAN "
                "PENDIDIKAN SESI 2031/2032 Dengan hormatnya perkara di atas adalah dirujuk.\n"
                "Jurusan: KEJURUTERAANAliran: KEJURUTERAAN AWAMTempoh Pengajian: DUA SEMESTER (10 BULAN)"
                "Kolej: KOLEJ MATRIKULASI KEJURUTERAAN ZELVAPendaftaran dalam talian: 13 MEI HINGGA 06 JUN "
                "2031Tarikh Kemasukan ke kolej: 8 JUN 2031Yuran Pendaftaran: RM499.00\n"
                "Rujukan Kami :KPM.BM.S.600-4/1/2 JLD3 (123456)Tarikh : 27 APRIL 2031\n"
                "KEMENTERIAN PENDIDIKANBahagian MatrikulasiAras 3-6, Blok E15\n")

# ── C + E. Matriculation photo: a one-word name with no parentage marker above "K/P:", the label block
# split into two runs by the OCR, and a reporting RANGE (its first day is the date).
MATRIC_SPLIT = """KEMENTERIAN PENDIDIKAN
Bahagian Matrikulasi
Rujukan Kami: KPM.BM.S.600-4/1/2 JLD3(123456)
Tarikh:
9 Mei 2031
VELKORAN
K/P: 030303060355
NO. MATRIK: MS1234567890
KAMPUNG QORVA, 89000 ZELVA,
SABAH
KEPUTUSAN PERTUKARAN PROGRAM/ JURUSAN PENEMPATAN PROGRAM MATRIKULASI KEMENTERIAN PENDIDIKAN SESI
2031/2032
Jurusan:
Tempoh Pengajian:
Kolej:
SAINS
DUA SEMESTER (10 BULAN)
KOLEJ MATRIKULASI LABUAN
Pendaftaran dalam talian:
Tarikh Kemasukan ke kolej:
Yuran Pendaftaran:
13 MEI HINGGA 06 JUN 2031
8 HINGGA 9 JUN 2031
RM499.00
"""

# ── C + D + E. Polytechnic photo: phone status-bar noise pushes the name below line 20, the name has no
# parentage marker, the session numeral is OCR'd "1", the block is interleaved, the label is
# "Tarikh Daftar", the reporting time window has no bracket and a "TENGAHARI" typo.
POLY_NOISY = "\n".join(['10:42 4G'] * 12) + """
JABATAN PENDIDIKAN POLITEKNIK DAN KOLEJ KOMUNITI
KEMENTERIAN PENDIDIKAN TINGGI
No. Rujukan: JPPKK/10/01/400/030303101234
Tarikh: 22/05/2031
QIAN ZHOU MEI (030303101234)
LOT 5, KAMPUNG ZELVA
SURAT TAWARAN PENGAJIAN SESI 1:2031/2032
Program
DKA - DIPLOMA KEJURUTERAAN AWAM
Mod Pengajian
: SEPENUH MASA
Institusi
Tempoh Pengajian
: POLITEKNIK ZELVORA (POLITEKNIK PREMIER)
: 6 SEMESTER
Tarikh Daftar: 14 JUN 2031 8.00 PAGI - 12.30 TENGAHARI
1. Tawaran ini adalah MUKTAMAD.
"""

# ── E. Polytechnic: "Sesi" and "Tarikh dan Masa" / "Daftar" (split label) in the block, a long
# programme wrapped onto a second line.
POLY_SESI_LABEL = """JABATAN PENDIDIKAN POLITEKNIK DAN KOLEJ KOMUNITI
Tarikh 01/06/2031
ZARA BINTI QUENTIN (000101121234)
SURAT TAWARAN PENGAJIAN SESI II: 2031/2032
Program
DE123 - DIPLOMA PENGURUSAN LOGISTIK DAN RANTAIAN
BEKALAN
Mod Pengajian
Institusi
Tempoh Pengajian
Sesi
Tarikh dan Masa
Daftar
: SEPENUH MASA
: POLITEKNIK ZELVORA
: 6 SEMESTER
:II: 2031/2032
: 14 JULAI 2031 (2.00 PETANG - 5.00 PETANG)
"""


class TestClassA_StpmSixLabels(SimpleTestCase):
    def test_every_value_lands_by_shape(self):
        r = parse_govt_offer(STPM_SIX)
        self.assertIsNotNone(r)
        self.assertEqual(r['stream'], 'SAINS SOSIAL')
        self.assertEqual(r['institution'], 'SEKOLAH MENENGAH KEBANGSAAN TINGGI ZELVORA UTARA')   # wrapped name
        self.assertEqual(r['reporting_date'], '14 Jun 2031')                                    # no weekday
        self.assertEqual(r['offer_date'], '28 April 2031')                                      # not the print date
        self.assertEqual(r['intake'], 'SEMESTER 1 TAHUN 2031')

    def test_an_address_line_is_never_a_wrapped_name(self):
        text = STPM_SIX.replace('UTARA\n', '')
        self.assertEqual(parse_govt_offer(text)['institution'], 'SEKOLAH MENENGAH KEBANGSAAN TINGGI ZELVORA')


class TestClassB_GluedMatric(SimpleTestCase):
    def test_the_glued_layer_reads_label_by_label(self):
        r = parse_govt_offer(MATRIC_GLUED)
        self.assertIsNotNone(r)
        self.assertEqual(r['candidate_name'], 'ZENTARO A/L MIRVEX')      # the glued K belongs to "K/P"
        self.assertEqual((r['candidate_nric'], r['candidate_nric_source']), ('000101-08-0355', 'label'))
        self.assertEqual(r['stream'], 'KEJURUTERAAN')                    # not the Aliran
        self.assertEqual(r['institution'], 'KOLEJ MATRIKULASI KEJURUTERAAN ZELVA')
        self.assertEqual(r['reporting_date'], '8 Jun 2031')            # the house shape (review M4)
        self.assertEqual(r['intake'], 'SESI 2031/2032')
        self.assertEqual(r['offer_date'], '27 APRIL 2031')


class TestClassC_Names(SimpleTestCase):
    def test_matric_one_word_name_above_the_ic_label(self):
        r = parse_govt_offer(MATRIC_SPLIT)
        self.assertEqual(r['candidate_name'], 'VELKORAN')

    def test_a_long_single_word_is_two_words_glued_and_never_locks(self):
        self.assertIsNone(parse_govt_offer(MATRIC_SPLIT.replace('VELKORAN', 'VELKORANZENTRO')))

    def test_a_template_line_above_the_ic_is_not_a_name(self):
        self.assertIsNone(parse_govt_offer(MATRIC_SPLIT.replace('VELKORAN\n', 'MALAYSIA\n')))

    def test_poly_name_without_a_marker_below_line_twenty(self):
        r = parse_govt_offer(POLY_NOISY)
        self.assertEqual((r['candidate_name'], r['candidate_nric']), ('QIAN ZHOU MEI', '030303-10-1234'))
        self.assertEqual(r['candidate_nric_source'], 'label')


class TestClassD_SessionNumeral(SimpleTestCase):
    def test_an_ocr_digit_reads_as_the_printed_roman_numeral(self):
        self.assertEqual(parse_govt_offer(POLY_NOISY)['intake'], 'SESI I : 2031/2032')
        self.assertEqual(parse_govt_offer(POLY_NOISY.replace('SESI 1:', 'SESIl:'))['intake'],
                         'SESI I : 2031/2032')
        self.assertEqual(parse_govt_offer(POLY_SESI_LABEL)['intake'], 'SESI II : 2031/2032')


class TestClassE_BlockVariants(SimpleTestCase):
    def test_a_label_block_split_in_two_runs(self):
        r = parse_govt_offer(MATRIC_SPLIT)
        self.assertEqual((r['stream'], r['institution']), ('SAINS', 'KOLEJ MATRIKULASI LABUAN'))

    def test_poly_tarikh_daftar_and_an_interleaved_block(self):
        r = parse_govt_offer(POLY_NOISY)
        self.assertEqual(r['institution'], 'POLITEKNIK ZELVORA (POLITEKNIK PREMIER)')
        self.assertEqual(r['reporting_date'], '14 Jun 2031')

    def test_poly_sesi_label_and_a_split_registration_label(self):
        r = parse_govt_offer(POLY_SESI_LABEL)
        self.assertEqual(r['institution'], 'POLITEKNIK ZELVORA')
        self.assertEqual(r['reporting_date'], '14 Jul 2031')
        self.assertEqual(r['programme'], 'DIPLOMA PENGURUSAN LOGISTIK DAN RANTAIAN BEKALAN')   # wrapped
        self.assertEqual(r['programme_code'], 'DE123')


class TestValueBugs(SimpleTestCase):
    def test_poly_offer_date_is_the_issue_date_never_the_registration_date(self):
        self.assertEqual(parse_govt_offer(POLY_NOISY)['offer_date'], '22/05/2031')
        self.assertEqual(parse_govt_offer(POLY_SESI_LABEL)['offer_date'], '01/06/2031')

    def test_a_reporting_range_takes_its_first_day(self):
        self.assertEqual(parse_govt_offer(MATRIC_SPLIT)['reporting_date'], '8 Jun 2031')
        self.assertEqual(first_date('13 MEI HINGGA 06 JUN 2031'), '13 MEI 2031')


class TestReportingDateIsTheDateOnly(SimpleTestCase):
    """Owner ruling 2026-11-03: the reporting date is the DATE; the time window is not part of it."""

    def test_every_time_window_is_dropped(self):
        for raw in ('15 JUN 2031 (8.30 PAGI - 11.30 PAGI)', '15 JUN 2031 (8.00 PAGI - 12.30 TENGAHARI)',
                    '15 JUN 2031 (8.00 PAGI - 12.30 TENGAH HARI)', '15 JUN 2031 2.00 PETANG - 5.00 PETANG',
                    '15 JUN 2031 8.00 PAGI'):
            self.assertEqual(first_date(raw), '15 JUN 2031', raw)
        self.assertEqual(first_date('28/07/2031 (10.00 PAGI - 12.00 TENGAH HARI)'), '28/07/2031')

    def test_no_family_ever_stores_a_time(self):
        for text in (STPM_SIX, MATRIC_GLUED, MATRIC_SPLIT, POLY_NOISY, POLY_SESI_LABEL):
            rd = parse_govt_offer(text)['reporting_date']
            for word in ('PAGI', 'PETANG', 'TENGAH', '(', ':'):
                self.assertNotIn(word, rd.upper())


class TestConventionsAndShape(SimpleTestCase):
    def test_version_and_output_shape(self):
        r = parse_govt_offer(POLY_NOISY)
        self.assertEqual(PARSER_VERSION, '2.10.12')
        self.assertEqual(r['_offer_parser_version'], '2.10.12')
        self.assertEqual(r['campus'], '')
        self.assertEqual((r['programme'], r['programme_code']), ('DIPLOMA KEJURUTERAAN AWAM', 'DKA'))

    def test_a_code_whose_dash_the_ocr_dropped_still_leaves_the_programme(self):
        r = parse_govt_offer(POLY_NOISY.replace('DKA - DIPLOMA', 'DKA DIPLOMA'))
        self.assertEqual((r['programme'], r['programme_code']), ('DIPLOMA KEJURUTERAAN AWAM', 'DKA'))

    def test_matric_bracket_is_kept_for_its_five_call_sites(self):
        self.assertEqual(parse_govt_offer(MATRIC_SPLIT)['programme'], 'Program Matrikulasi (SAINS)')

    def test_an_unlabelled_ic_is_marked_other(self):
        text = (STPM_SIX.replace('(34) 000101019999', '(34)')
                .replace('No. Kad Pengenalan: 030303100211', 'Rujukan 030303100211'))
        r = parse_govt_offer(text)
        self.assertEqual((r['candidate_nric'], r['candidate_nric_source']), ('030303-10-0211', 'other'))

    def test_identity_comes_from_page_one_when_given(self):
        self.assertEqual(parse_govt_offer(STPM_SIX, page1_text=STPM_SIX)['candidate_name'], 'QORIN A/L VESTRAN')

    def test_h1_a_page_one_identity_that_disagrees_with_the_whole_text_never_locks(self):
        page1 = STPM_SIX.replace('QORIN A/L VESTRAN', 'PAGEONE A/L ONLY')
        d = diagnose(STPM_SIX, page1_text=page1)
        self.assertEqual((d['guard'], d['locked']), ('identity_disagree', None))
        d = diagnose(STPM_SIX, page1_text=STPM_SIX.replace('030303100211', '030303100299'))
        self.assertEqual(d['guard'], 'identity_disagree')


class TestNeverLocks(SimpleTestCase):
    def test_a_page_naming_the_family_without_the_offer_title(self):
        portal = MATRIC_SPLIT.replace('KEPUTUSAN PERTUKARAN PROGRAM/', 'Status permohonan')
        d = diagnose(portal)
        self.assertEqual((d['family'], d['titled'], d['locked']), ('matriculation', False, None))

    def test_an_unknown_stream_defers(self):
        self.assertIsNone(parse_govt_offer(STPM_SIX.replace('SAINS SOSIAL\n', 'SASTERA ZEN\n')))

    def test_a_missing_institution_defers(self):
        self.assertIsNone(parse_govt_offer(POLY_NOISY.replace(': POLITEKNIK ZELVORA (POLITEKNIK PREMIER)\n', '')))


class TestReviewFixes(SimpleTestCase):
    """The adversarial review of 9298e2c9 (2026-11-03): M1-M4, L1."""

    def test_m1_a_long_space_run_never_hangs_any_family(self):
        # TD-693: linear, counted (the calls at 3,000 and 6,000 spaces), not timed against the machine
        for text in (STPM_SIX, MATRIC_GLUED, MATRIC_SPLIT, POLY_NOISY, POLY_SESI_LABEL):
            for bait in ('SESI', 'Tarikh', 'K/P', 'No. Kad Pengenalan', '2.1. Bidang', '8 HINGGA', '12'):
                assert_linear(self, diagnose, lambda n: text + '\n' + bait + ' ' * n + 'x\n' + bait + ' ' * n,
                              3000, bait)

    def test_m1_a_long_space_run_never_hangs_the_ums_reader(self):
        """OCR-first S1 review round 1 (#13): the UMS family too, as Vision text and as layout text."""
        from apps.scholarship.tests.test_offer_parse_university import ums
        for bait in ('untuk mendapat', 'Tarikh Lapor Diri', 'Program :', 'Kampus :', 'Tarikh :', '28 - 29',
                     '28 September hingga', 'TAWARAN KEMASUKAN KE UNIVERSITI MALAYSIA SABAH', 'UH'):
            def make(n, b=bait):
                return ums() + '\n' + b + ' ' * n + 'x\n' + b + ' ' * n
            for read in (diagnose, lambda t: diagnose(t, page1_text=t, page1_layout=t)):
                with self.subTest(bait=bait):
                    assert_linear(self, read, make, 3000, bait)

    def test_m2_a_portal_page_quoting_the_title_never_locks(self):
        portal = MATRIC_SPLIT.replace(
            'KEPUTUSAN PERTUKARAN PROGRAM/ JURUSAN PENEMPATAN PROGRAM MATRIKULASI KEMENTERIAN PENDIDIKAN SESI',
            'Tahniah! Anda layak menerima Tawaran Kemasukan Program Matrikulasi Kementerian Pendidikan SESI')
        self.assertIsNone(parse_govt_offer(portal))
        # the title in capitals at a line start, but on a page with a portal's own words
        self.assertIsNone(parse_govt_offer('SEMAKAN KEPUTUSAN\n' + MATRIC_SPLIT))
        self.assertIsNone(parse_govt_offer(MATRIC_SPLIT + 'Surat Tawaran (Sila Cetak)\n'))
        # mid-line, lower case: not the title
        self.assertIsNone(parse_govt_offer(MATRIC_SPLIT.replace('KEPUTUSAN PERTUKARAN PROGRAM/',
                                                                'Status: keputusan pertukaran program/')))
        # a real polytechnic letter says "Tahniah dan sukacita" — that is no portal tell
        self.assertIsNotNone(parse_govt_offer(POLY_NOISY + 'Tahniah dan sukacita dimaklumkan bahawa anda\n'))

    def test_m3_a_state_or_stamp_above_the_ic_is_no_name(self):
        for word in ('PERAK', 'SEGERA', 'SULIT', 'KPM'):
            self.assertIsNone(parse_govt_offer(MATRIC_SPLIT.replace('VELKORAN\n', word + '\n')), word)

    def test_m3_a_name_wrapped_after_its_marker_is_joined_and_a_cut_one_is_refused(self):
        wrapped = MATRIC_SPLIT.replace('VELKORAN\n', 'AHMAD HAKIM BIN\nZENTARO\n')
        self.assertEqual(parse_govt_offer(wrapped)['candidate_name'], 'AHMAD HAKIM BIN ZENTARO')
        self.assertIsNone(parse_govt_offer(MATRIC_SPLIT.replace('VELKORAN\n', 'AHMAD HAKIM BIN\n')))

    def test_m4_a_numeric_reporting_date_is_stored_in_the_house_shape(self):
        from apps.scholarship.pathway_engine import parse_reporting_date
        r = parse_govt_offer(POLY_NOISY.replace('14 JUN 2031 8.00 PAGI', '14/06/2031 8.00 PAGI'))
        self.assertEqual(r['reporting_date'], '14 Jun 2031')
        self.assertIsNotNone(parse_reporting_date(r['reporting_date']))
        self.assertEqual(r['offer_date'], '22/05/2031')                  # not core, kept as printed

    def test_l1_a_thirteen_digit_labelled_number_is_no_ic(self):
        d = diagnose(MATRIC_SPLIT.replace('K/P: 030303060355', 'K/P: 0303030603551'))
        self.assertEqual(d['fields']['candidate_nric'], '')               # never cut to 12 digits
        stpm = diagnose(STPM_SIX.replace('030303100211', '0303031002111'))
        self.assertNotEqual(stpm['fields']['candidate_nric'], '030303-10-0211')


def _above_kp(text):
    """MATRIC_SPLIT with ``text`` as the lines above "K/P:" (in place of the name)."""
    return MATRIC_SPLIT.replace('VELKORAN\n', text)


class TestSecondReview(SimpleTestCase):
    """The second adversarial review (2026-11-03): items 1-3, 6, 7."""

    def test_1_a_place_or_letter_word_above_the_ic_is_no_name(self):
        for line in ('KUALA LUMPUR', 'WILAYAH PERSEKUTUAN', 'W.P. KUALA LUMPUR', 'JOHOR BAHRU', 'KOTA KINABALU',
                     'BANDAR BARU BANGI', 'SERI KEMBANGAN', 'PENGARAH', 'KEPADA', 'LAMPIRAN', 'PERHATIAN',
                     'MAKLUMAT PENTING', 'URUSETIA', 'CAWANGAN', 'BUTIRAN', 'ASAL'):
            self.assertIsNone(parse_govt_offer(_above_kp(line + '\n')), line)

    def test_1_the_tail_is_tested_on_its_own_before_a_join(self):
        self.assertIsNone(parse_govt_offer(_above_kp('ALI BIN\nPERAK\n')))
        self.assertIsNone(parse_govt_offer(_above_kp('ALI A/L\nKUALA LUMPUR\n')))
        self.assertEqual(parse_govt_offer(_above_kp('ALI BIN\nZENTARO\n'))['candidate_name'], 'ALI BIN ZENTARO')

    def test_1_a_tail_wrapped_without_its_marker_is_no_name(self):
        self.assertIsNone(parse_govt_offer(_above_kp('NUR AISYAH BINTI ABDUL\nRAHMAN\n')))
        self.assertIsNone(parse_govt_offer(_above_kp('NUR AISYAH BINTI ZEN\nABDUL RAHMAN\n')))

    def test_1_a_name_with_its_marker_or_after_a_non_name_line_still_locks(self):
        self.assertEqual(parse_govt_offer(_above_kp('ZARA BINTI QUENTIN\n'))['candidate_name'], 'ZARA BINTI QUENTIN')
        self.assertEqual(parse_govt_offer(_above_kp('TAN WEI MING\n'))['candidate_name'], 'TAN WEI MING')
        self.assertEqual(parse_govt_offer(MATRIC_SPLIT)['candidate_name'], 'VELKORAN')   # above it: a date

    def test_2_a_long_run_of_labels_is_fast_and_reads_nothing(self):
        # TD-693: past `MAX_BLOCK_LABELS` the block reads as nothing, and the work is linear in the run (the calls
        # at 4,000 and 8,000 labels, counted), not timed against the machine
        self.assertIsNone(parse_govt_offer(POLY_NOISY.replace('Program\n', 'Program\nzz\n' * 8000)))
        assert_linear(self, parse_govt_offer, lambda n: POLY_NOISY.replace('Program\n', 'Program\nzz\n' * n), 4000)

    def test_3_non_ascii_digits_are_never_an_ic(self):
        wide = ''.join(chr(0xFF10 + int(c)) for c in '030303060355')                                    # fullwidth
        arabic = ''.join(chr(0x0660 + int(c)) for c in '030303060355')      # Arabic-Indic
        for ic in (wide, arabic):
            d = diagnose(MATRIC_SPLIT.replace('030303060355', ic))
            self.assertEqual(d['fields']['candidate_nric'], '')

    def test_6_a_separated_thirteenth_digit_is_no_ic(self):
        for ic in ('030303 06 0355 1', '030303-06-0355-1'):
            d = diagnose(MATRIC_SPLIT.replace('030303060355', ic))
            self.assertEqual(d['fields']['candidate_nric'], '', ic)

    def test_7_wider_portal_tells_and_zero_width_characters(self):
        for page in ('Tahniah, anda ditawarkan\n' + MATRIC_SPLIT, 'TAHNIAH. Anda layak\n' + MATRIC_SPLIT,
                     MATRIC_SPLIT + 'SILA   CETAK\n', MATRIC_SPLIT + 'LAYAK\n MENERIMA\n',
                     'S E M A K A N\n' + MATRIC_SPLIT, 'Semakan_Keputusan\n' + MATRIC_SPLIT,
                     MATRIC_SPLIT + 'Sila​ Cetak\n', MATRIC_SPLIT + 'SEM‍AKAN KEPUTUSAN\n'):
            self.assertIsNone(parse_govt_offer(page), page[:30])
        # a real letter's "Tahniah dan sukacita" and a body "semakan" are no tells
        self.assertIsNotNone(parse_govt_offer(POLY_NOISY + 'Tahniah dan sukacita dimaklumkan\nrujuk skrin semakan\n'))
        # a zero-width character inside the title no longer hides it
        self.assertIsNotNone(parse_govt_offer(MATRIC_SPLIT.replace('KEPUTUSAN PERTUKARAN', 'KEPUTUSAN​ PERTUKARAN')))

