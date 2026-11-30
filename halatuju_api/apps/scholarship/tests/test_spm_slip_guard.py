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

# The word-box helpers only (never the TestCase class at module level: pytest would collect it twice).
_slip_words, _word = slip_fixtures._slip_words, slip_fixtures._word
# A neutral synthetic slip of this file's own (no person's data): 9 graded rows, all four compulsory.
_HEADER = [('LEMBAGA PEPERIKSAAN', 150), ('SIJIL PELAJARAN MALAYSIA', 200), ('NAMA CALON', 250)]
_ROWS = [
    ('BAHASA MELAYU', 'B', 'KEPUJIAN TINGGI'),
    ('BAHASA INGGERIS', 'C+', 'KEPUJIAN ATAS'),
    ('PENDIDIKAN MORAL', 'A', 'CEMERLANG TINGGI'),
    ('SEJARAH', 'C', 'KEPUJIAN'),
    ('MATEMATIK', 'A-', 'CEMERLANG'),
    ('SAINS', 'B+', 'KEPUJIAN TERTINGGI'),
    ('PERTANIAN', 'A', 'CEMERLANG TINGGI'),
    ('PERNIAGAAN', 'B', 'KEPUJIAN TINGGI'),
    ('BAHASA TAMIL', 'D', 'LULUS ATAS'),
]
_ORAL_BM = 'UJIAN LISAN BAHASA MELAYU : KEPUJIAN'
_FOOT = ['KESELURUHAN CEFR BAHASA INGGERIS : B2', _ORAL_BM, 'JUMLAH MATA PELAJARAN : SEMBILAN']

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
    """The synthetic slip, plus ``extra`` lines (text) under its table."""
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
                        ('MATA PELAJARAN 9', 9), ('MATA PELAJARAN: SEMBILAN.', 9),
                        ('MATA PELAJARAN SEMBILAN (9)', 9), ('MATA PELAJARAN : SEPULUH ( 10 ) .', 10),
                        ('MATA PELAJARAN : 9 ( SEMBILAN )', 9), ('MATA PELAJARAN 12 (DUA BELAS)', 12)):
            with self.subTest(line=line):
                self.assertEqual(split_line_total([line]), n)

    def test_a_stray_out_of_range_figure_never_hides_a_later_total(self):
        for stray in ('MATA PELAJARAN 0', 'MATA PELAJARAN 20'):
            with self.subTest(stray=stray):
                self.assertEqual(split_line_total([stray, 'MATA PELAJARAN SEMBILAN']), 9)

    def test_headers_and_other_text_never_read_as_a_total(self):
        for line in ('KOD MATA PELAJARAN', 'Mata Pelajaran Gred', 'SENARAI MATA PELAJARAN : SEPULUH',
                     'KOD NAMA MATA PELAJARAN SEBELAS GRED', 'MATA PELAJARAN SEMBILAN GRED',
                     'MATA PELAJARAN', 'MATA PELAJARAN TAMBAHAN', 'MATA PELAJARAN 0',
                     'MATA PELAJARAN (TAMBAHAN)', 'MATA PELAJARAN 9 ( SEMBILAN ) GRED'):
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
        lines = ['BAHASA MELAYU B KEPUJIAN', 'BAHASA INGGERIS C KEPUJIAN', 'SEJARAH C KEPUJIAN',
                 'MATEMATIK A CEMERLANG']
        kept = [{'subject': s} for s in ('Bahasa Melayu', 'Bahasa Inggeris', 'Sejarah', 'Matematik')]
        self.assertEqual({r['subject'].lower() for r in kept}, set(_COMPULSORY))
        self.assertNotIn('compulsory_missing', under_read(_rows_of(lines), kept, None))


class OralLineTest(SimpleTestCase):
    """Review r1 blocker: the oral-test line parses as a Bahasa Melayu row, so with the real row split
    away it stood in for BM with the ORAL grade and the read was kept with a wrong BM grade."""

    def _split(self, subject, first, rest, oral):
        rows = [r for r in _ROWS if r[0] != subject]
        # The printed total (9) is MET: the oral row makes up the count, so only this guard catches it.
        return _parse(rows=rows, extra=[first, rest, oral, 'JUMLAH MATA PELAJARAN : SEMBILAN'])

    def test_the_oral_line_parses_as_bm_so_the_guard_is_needed(self):
        from apps.scholarship.academic_engine import _parse_grade_row
        gr = _parse_grade_row([{'text': t} for t in _ORAL_BM.split()])
        self.assertIsNotNone(gr)
        self.assertEqual(gr['subject'], 'Bahasa Melayu')

    def test_the_oral_line_never_stands_in_for_bahasa_melayu(self):
        self.assertIsNone(self._split('BAHASA MELAYU', 'BAHASA', 'MELAYU B ( KEPUJIAN TINGGI )', _ORAL_BM))

    def test_nor_for_bahasa_inggeris(self):
        self.assertIsNone(self._split('BAHASA INGGERIS', 'BAHASA', 'INGGERIS C + ( KEPUJIAN ATAS )',
                                      'UJIAN LISAN BAHASA INGGERIS : KEPUJIAN'))

    def test_a_full_slip_with_its_oral_and_cefr_lines_stands_with_the_real_bm_grade(self):
        out = _parse(extra=_FOOT)
        self.assertIsNotNone(out)
        self.assertEqual(len(out['results']), 9)
        self.assertEqual(out['results'][0]['grade'], 'B')


class OrphanLineTest(SimpleTestCase):
    def test_a_grade_with_no_subject_sends_the_slip_to_the_ai(self):
        for line in ('C ( KEPUJIAN )', 'E ( LULUS )', 'A + CEMERLANG TERTINGGI', 'TH TIDAK HADIR',
                     '4531 E ( LULUS )', 'LULUS'):
            with self.subTest(line=line):
                self.assertIsNone(_parse(extra=[line]))

    def test_a_subject_with_no_grade_sends_the_slip_to_the_ai(self):
        for line in ('FIZIK', '4541 KIMIA', 'BIOLOGI', 'PENDIDIKAN ISLAM'):
            with self.subTest(line=line):
                self.assertIsNone(_parse(extra=[line]))

    def test_in_table_lines_that_are_not_orphans_do_not_trip_it(self):
        lines = ['Mata Pelajaran Gred',
                 'A+ CEMERLANG TERTINGGI A CEMERLANG TINGGI A- CEMERLANG',   # a legend: several bands
                 'SEJARAH',                                                  # a subject the read kept
                 'BAHASA', 'FIZIK A']                                        # a fragment / no band
        out = _parse(extra=lines + _FOOT)
        self.assertIsNotNone(out)
        self.assertEqual(len(out['results']), 9)


class TableSpanTest(SimpleTestCase):
    """Review r1 should-fix: orphans are looked for only inside the results table, from the first graded
    row down to the first footer line (LISAN, CEFR, MLAH, SAHKAN)."""
    BELOW = {
        'a vertical grade legend': ['A+ CEMERLANG TERTINGGI', 'A CEMERLANG TINGGI', 'B KEPUJIAN TINGGI',
                                    'E LULUS', 'G GAGAL'],
        'a lone LULUS stamp': ['LULUS'],
        'a split oral line': ['UJIAN LISAN BAHASA MELAYU', ': KEPUJIAN'],
        'a subject named in a footer': ['PENDIDIKAN ISLAM'],
    }

    def test_lines_below_the_footer_do_not_trip_it(self):
        for name, lines in self.BELOW.items():
            with self.subTest(name):
                out = _parse(extra=['KESELURUHAN CEFR BAHASA INGGERIS : B2'] + lines
                             + ['JUMLAH MATA PELAJARAN : SEMBILAN'])
                self.assertIsNotNone(out)
                self.assertEqual(len(out['results']), 9)

    def test_the_same_lines_inside_the_table_do(self):
        for name, lines in self.BELOW.items():
            if name == 'a split oral line':
                continue                       # its first half is a footer line itself
            with self.subTest(name):
                self.assertIsNone(_parse(extra=lines + _FOOT))

    def test_each_footer_word_closes_the_table(self):
        for foot in ('UJIAN LISAN BAHASA MELAYU : KEPUJIAN', 'KESELURUHAN CEFR BAHASA INGGERIS : B2',
                     'JUMLAH MATA PELAJARAN : SEMBILAN', 'Saya sahkan bahawa'):
            with self.subTest(foot=foot):
                self.assertIsNotNone(_parse(extra=[foot, 'C ( KEPUJIAN )', 'FIZIK']))

    def test_lines_above_the_first_graded_row_do_not_trip_it(self):
        words = _slip_words(_HEADER + [('LULUS', 300), ('FIZIK', 330)], _ROWS)
        self.assertIsNotNone(parse_spm_slip(words))


_TOP = [h for h, _ in _HEADER]
_FOUR = ['BAHASA MELAYU B ( KEPUJIAN TINGGI )', 'BAHASA INGGERIS C + ( KEPUJIAN ATAS )',
         'SEJARAH C ( KEPUJIAN )', 'MATEMATIK A ( CEMERLANG TINGGI )']


def _slip(lines):
    """The parse of a slip given line by line: the synthetic header, then ``lines``."""
    return parse_spm_slip(_line_words(_TOP + lines))


class FooterInsideTheTableTest(SimpleTestCase):
    """Review r2 should-fix: a footer word INSIDE the table cut the window short, so an orphan under it
    was never seen and the read stood with a wrong grade (Kimia read with Fizik's E). Footer words
    match as whole words, and the footer is looked for only under the LAST graded subject row."""

    def test_a_stamp_line_between_rows_does_not_hide_the_orphans_under_it(self):
        tail = ['FIZIK', 'KIMIA E ( LULUS )', 'BIOLOGI B ( KEPUJIAN TINGGI )', 'C ( KEPUJIAN )']
        for stamp in (['DISAHKAN SALINAN YANG BENAR'], ['Saya sahkan bahawa'], []):
            with self.subTest(stamp=stamp):
                self.assertIsNone(_slip(_FOUR + ['PENDIDIKAN MORAL A ( CEMERLANG TINGGI )'] + stamp + tail))

    def test_a_penulisan_skrip_row_is_a_subject_not_an_oral_line(self):
        lines = (_FOUR[:2] + ['PENULISAN SKRIP A ( CEMERLANG )', 'FIZIK', 'KIMIA E ( LULUS )']
                 + _FOUR[2:] + ['C ( KEPUJIAN )'])
        self.assertIsNone(_slip(lines))
        out = _slip(_FOUR[:2] + ['PENULISAN SKRIP A ( CEMERLANG )'] + _FOUR[2:])
        self.assertIsNotNone(out)
        self.assertIn('Penulisan Skrip', [r['subject'] for r in out['results']])

    def test_a_stamp_merged_into_a_row_does_not_hide_the_orphans_under_it(self):
        lines = (_FOUR[:2] + ['SAINS B ( KEPUJIAN TINGGI ) DISAHKAN', 'FIZIK', 'KIMIA E ( LULUS )']
                 + _FOUR[2:] + ['C ( KEPUJIAN )'])
        self.assertIsNone(_slip(lines))

    def test_the_same_slips_with_whole_rows_stand_with_the_right_grades(self):
        for stamp in ('DISAHKAN SALINAN YANG BENAR', 'SAINS B ( KEPUJIAN TINGGI ) DISAHKAN'):
            with self.subTest(stamp=stamp):
                out = _slip(_FOUR + [stamp, 'FIZIK C ( KEPUJIAN )', 'KIMIA E ( LULUS )'])
                self.assertIsNotNone(out)
                grades = {r['subject']: r['grade'] for r in out['results']}
                self.assertEqual((grades['Fizik'], grades['Kimia']), ('C', 'E'))

    def test_a_full_good_slip_with_oral_cefr_stamp_and_legend_below_stands(self):
        below = _FOOT + ['DISAHKAN SALINAN YANG BENAR', 'Saya sahkan bahawa', 'A+ CEMERLANG TERTINGGI',
                         'C KEPUJIAN', 'E LULUS', 'LULUS', 'PENDIDIKAN ISLAM']
        out = _parse(extra=below)
        self.assertIsNotNone(out)
        self.assertEqual(len(out['results']), 9)
        self.assertEqual(out['results'][0]['grade'], 'B')

    def test_the_oral_line_still_never_counts_as_bahasa_melayu(self):
        rows = _rows_of([_ORAL_BM] + _FOUR[1:])
        kept = [{'subject': s} for s in ('Bahasa Melayu', 'Bahasa Inggeris', 'Sejarah', 'Matematik')]
        self.assertIn('compulsory_missing', under_read(rows, kept, None))
        self.assertNotIn('compulsory_missing', under_read(_rows_of(_FOUR + [_ORAL_BM]), kept, None))


class NoisyOrphanGradeTest(SimpleTestCase):
    """Review r2 nit: an OCR-noisy band and a bracket with no spaces are orphan grades too."""

    def test_a_noisy_or_unspaced_grade_line_sends_the_slip_to_the_ai(self):
        for line in ('A ( CEMERLANG TINGG ! )', 'C(KEPUJIAN)', 'C (KEPUJIAN)', 'B+(KEPUJIAN TERTINGGI)'):
            with self.subTest(line=line):
                self.assertIsNone(_parse(extra=[line] + _FOOT))

    def test_kept_rows_with_noisy_bands_and_in_table_legends_do_not_trip_it(self):
        rows = [r if r[0] != 'SAINS' else ('SAINS', 'B+', 'KEPUJIAN TERTINGG !') for r in _ROWS]
        for extra in ([], ['A+ CEMERLANG TERTINGG A CEMERLANG TINGG A- CEMERLANG'],
                      ['C(KEPUJIAN) D(LULUS ATAS)'], ['KEPUTUSAN'], ['TINGGI']):
            with self.subTest(extra=extra):
                out = _parse(rows=rows, extra=extra + _FOOT)
                self.assertIsNotNone(out)
                self.assertEqual(len(out['results']), 9)


class VersionTest(SimpleTestCase):
    def test_the_slip_reader_version_moved(self):
        self.assertEqual(SLIP_READER_VERSION, 'spm_slip 1.4.0')
