"""spm-slip-guard (2026-12-01, owner decision A): the slip parser hands a SHORT read to the AI read.

Doc 6921 (a certified copy of a 2022 SPM slip) was read locally with 4 of its 9 subjects: the OCR split
"BAHASA" / "INGGERIS ...", "GRAFIK" / "C ( KEPUJIAN )", "FIZIK" / "E ( LULUS )", left "KIMIA" with no
grade, and printed its total as "MATA PELAJARAN SEMBILAN" with the JUMLAH word on another line. The
fixture below is its STORED grouped lines (`_debug_rows`, the parser's own rows; no word boxes are
stored for a local read), in the stored order. Personal lines (name, IC, school, signatures, address)
are neutral placeholders; every subject, grade and total line is exactly as stored.
"""
from django.test import SimpleTestCase

from apps.scholarship.academic_engine import parse_spm_slip
from apps.scholarship.slip_guard import split_line_total, under_read
from apps.scholarship.tests import test_academic_engine as slip_fixtures
from apps.scholarship.vision.field_extraction import SLIP_READER_VERSION

# Plain lists, never the TestCase class itself at module level (pytest would collect it twice).
_slip_words, _word = slip_fixtures._slip_words, slip_fixtures._word
_HEADER = list(slip_fixtures.TestParseSpmSlip.HEADER)
_ROWS = list(slip_fixtures.TestParseSpmSlip.SHARMILA)   # 9 graded rows, all four compulsory subjects

DOC_6921_LINES = [
    'KEMENTERIAN PENDIDIKAN MALAYSIA',
    'MINISTRY OF EDUCATION MALAYSIA',
    'LEMBAGA PEPERIKSAAN',
    'BARIS LAIN',
    'BARIS ALAMAT',
    'BARIS LAIN',
    'SIJIL PELAJARAN MALAYSIA',
    'NAMA CALON',
    '000000-00-0000',
    'BARIS',
    'NAMA SEKOLAH',
    'Mata Pelajaran Gred',
    'BARIS LAIN',
    'BAHASA MELAYU B ( KEPUJIAN TINGGI )',
    'INGGERIS A ( CEMERLANG TINGG ! )',
    'BAHASA',
    'PENDIDIKAN MORAL C + ( KEPUJIAN ATAS )',
    'SEJARAH D ( LULUS ATAS )',
    'MATEMATIK A ( CEMERLANG TINGGI )',
    'KOMUNIKASI TEKNIKAL A ( CEMERLANG TINGGI',
    'GRAFIK',
    'C ( KEPUJIAN )',
    'FIZIK',
    'E ( LULUS )',
    'KIMIA',
    'TAMIL C + ( KEPUJIAN ATAS )',
    'BAHASA',
    'UHAN LISAN BAHASA MELAYU : KEPUJIAN',
    'KESELURUHAN CEFR BAHASA INGGERIS : B2',
    'TAHAP Saya sahkan bahawa',
    'ini adalah salinan yang',
    'BARIS LAIN',
    'BARIS LAIN',
    'BARIS LAIN',
    'TANDATANGAN PEGAWAI',
    'BARIS',
    'TANDATANGAN',
    'BARIS LAIN',
    'TANDATANGAN PEGAWAI',
    'MATA PELAJARAN SEMBILAN',
    'JUMLAR Pengarah Peperiksaan',
    'PEPERIKSAAN TAHUN 2022 Director of Examinations',
    'TANDATANGAN PEGAWAI',
    'Ministry of Education Malaysia',
    'BARIS LAIN',
]


def _line_words(lines, *, gap=40):
    """One stored line = one grouped row: each line on its own Y, its tokens left to right."""
    return [_word(tok, 100 + j * 60, 100 + i * gap) for i, line in enumerate(lines)
            for j, tok in enumerate(line.split())]


def _rows_of(lines):
    return [[{'text': t} for t in line.split()] for line in lines]


def _parse(rows=None, extra=()):
    """The Sharmila slip, plus ``extra`` lines (text) under its table."""
    words = _slip_words(_HEADER, rows or _ROWS)
    y = 400 + 40 * len(rows or _ROWS) + 40
    for i, line in enumerate(extra):
        words += [_word(tok, 100 + j * 60, y + i * 40) for j, tok in enumerate(line.split())]
    return parse_spm_slip(words)


class Doc6921Test(SimpleTestCase):
    def test_the_6921_slip_goes_to_the_ai_read(self):
        self.assertIsNone(parse_spm_slip(_line_words(DOC_6921_LINES)))

    def test_every_guard_names_6921(self):
        rows = _rows_of(DOC_6921_LINES)
        kept = [{'subject': s} for s in ('Bahasa Melayu', 'Pendidikan Moral', 'Sejarah', 'Matematik')]
        self.assertEqual(under_read(rows, kept, None),
                         ['declared_short', 'compulsory_missing', 'orphan_grade', 'orphan_subject'])

    def test_its_total_is_read_off_the_split_line(self):
        self.assertEqual(split_line_total(DOC_6921_LINES), 9)


class SplitTotalTest(SimpleTestCase):
    def test_a_total_on_its_own_line_reads(self):
        for line, n in (('MATA PELAJARAN SEMBILAN', 9), ('MATA PELAJARAN : SEPULUH', 10),
                        ('Mata Pelajaran Lapan', 8), ('MATA PELAJARAN DUA BELAS', 12),
                        ('MATA PELAJARAN 9', 9)):
            with self.subTest(line=line):
                self.assertEqual(split_line_total([line]), n)

    def test_headers_and_other_text_never_read_as_a_total(self):
        for line in ('KOD MATA PELAJARAN', 'Mata Pelajaran Gred', 'SENARAI MATA PELAJARAN : SEPULUH',
                     'KOD NAMA MATA PELAJARAN SEBELAS GRED', 'MATA PELAJARAN SEMBILAN GRED',
                     'MATA PELAJARAN', 'MATA PELAJARAN TAMBAHAN', 'MATA PELAJARAN 0'):
            with self.subTest(line=line):
                self.assertIsNone(split_line_total([line]))

    def test_a_split_total_met_keeps_the_read(self):
        out = _parse(extra=['MATA PELAJARAN SEMBILAN', 'JUMLAR'])
        self.assertIsNotNone(out)
        self.assertEqual(len(out['results']), 9)

    def test_a_split_total_not_met_sends_the_slip_to_the_ai(self):
        self.assertIsNone(_parse(extra=['MATA PELAJARAN SEPULUH', 'JUMLAR']))

    def test_the_one_line_total_still_decides_first(self):
        self.assertIsNone(_parse(extra=['JUMLAH MATA PELAJARAN : SEPULUH']))
        self.assertIsNotNone(_parse(extra=['JUMLAH MATA PELAJARAN : SEMBILAN']))


class CompulsoryTest(SimpleTestCase):
    def test_a_complete_slip_stands(self):
        self.assertEqual(len(_parse()['results']), 9)

    def test_each_missing_compulsory_subject_sends_the_slip_to_the_ai(self):
        for subject in ('BAHASA MELAYU', 'BAHASA INGGERIS', 'SEJARAH', 'MATEMATIK'):
            with self.subTest(subject=subject):
                self.assertIsNone(_parse(rows=[r for r in _ROWS if r[0] != subject]))

    def test_the_set_is_the_officer_screens_own(self):
        from apps.scholarship.academic_compare import _COMPULSORY
        rows = [{'subject': s} for s in ('Bahasa Melayu', 'Bahasa Inggeris', 'Sejarah', 'Matematik')]
        self.assertEqual({r['subject'].lower() for r in rows}, set(_COMPULSORY))
        self.assertNotIn('compulsory_missing', under_read([], rows, None))


class OrphanLineTest(SimpleTestCase):
    def test_a_grade_with_no_subject_sends_the_slip_to_the_ai(self):
        for line in ('C ( KEPUJIAN )', 'E ( LULUS )', 'A + CEMERLANG TERTINGGI', 'TH TIDAK HADIR'):
            with self.subTest(line=line):
                self.assertIsNone(_parse(extra=[line]))

    def test_a_subject_with_no_grade_sends_the_slip_to_the_ai(self):
        for line in ('FIZIK', '4541 KIMIA', 'BIOLOGI'):
            with self.subTest(line=line):
                self.assertIsNone(_parse(extra=[line]))

    def test_header_footer_and_legend_lines_do_not_trip_it(self):
        lines = ['Mata Pelajaran Gred', 'KESELURUHAN CEFR BAHASA INGGERIS : B2',
                 'UJIAN LISAN BAHASA MELAYU : KEPUJIAN',
                 'A+ CEMERLANG TERTINGGI A CEMERLANG TINGGI A- CEMERLANG',   # a legend: several bands
                 'SEJARAH',                                                  # a subject the read kept
                 'BAHASA', 'FIZIK A',                                        # a fragment / no band
                 'TAHAP Saya sahkan bahawa', 'PEPERIKSAAN TAHUN 2022']
        out = _parse(extra=lines)
        self.assertIsNotNone(out)
        self.assertEqual(len(out['results']), 9)


class VersionTest(SimpleTestCase):
    def test_the_slip_reader_version_moved(self):
        self.assertEqual(SLIP_READER_VERSION, 'spm_slip 1.4.0')
