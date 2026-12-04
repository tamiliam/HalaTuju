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

    def test_in_table_legends_and_header_words_do_not_trip_it(self):
        # Round 3: a kept row with a NOISY modifier and a lone "TINGGI" line now refuse (BandSplitTest);
        # the r2 legend, two-band and header lines still do not.
        for extra in ([], ['A+ CEMERLANG TERTINGG A CEMERLANG TINGG A- CEMERLANG'],
                      ['C(KEPUJIAN) D(LULUS ATAS)'], ['KEPUTUSAN']):
            with self.subTest(extra=extra):
                out = _parse(extra=extra + _FOOT)
                self.assertIsNotNone(out)
                self.assertEqual(len(out['results']), 9)


# ── Round 3 (spm_slip 1.5.0) ───────────────────────────────────────────────────────────────────
_NINE = ['JUMLAH MATA PELAJARAN : SEMBILAN']
_BM_SPLIT = ['BAHASA', 'MELAYU B ( KEPUJIAN TINGGI )']
_ORAL_FORMS = {
    'split oral line': ['UJIAN LISAN', 'BAHASA MELAYU : KEPUJIAN'],
    'glued UJIANLISAN': ['UJIANLISAN BAHASA MELAYU : KEPUJIAN'],
    'misread LlSAN': ['UJIAN LlSAN BAHASA MELAYU : KEPUJIAN'],
}


def _no_bm(top=()):
    """The synthetic slip's rows without its BM row, plus ``top`` lines above the rest of the table."""
    return list(top) + [f'{s} {g} ( {b} )' for s, g, b in _ROWS if s != 'BAHASA MELAYU']


class BmFirstTest(SimpleTestCase):
    """Round 3 (1): with the BM row split ("BAHASA" / "MELAYU B ...") and the oral line split, glued or
    misread, the oral piece parsed as BM (grade C, not B) and made up the printed total of 9, so the
    read was kept with a wrong BM grade. BM now counts only as the FIRST graded row."""

    def test_every_split_bm_with_an_oral_form_goes_to_the_ai(self):
        for name, oral in _ORAL_FORMS.items():
            with self.subTest(oral=name):
                # The BM pieces sit above the first graded row; the oral piece makes up the total of 9.
                lines = _no_bm(top=_BM_SPLIT) + oral + _NINE
                self.assertIsNone(_slip(lines))
                kept = [{'subject': r[0].title()} for r in _ROWS]
                self.assertEqual(under_read(_rows_of(lines), kept, 9), ['compulsory_missing'])

    def test_the_oral_line_first_never_counts_as_bm(self):
        # Above the real BM row the oral line is the row the parser KEEPS for BM (first per subject).
        for oral in (_ORAL_BM, 'UJIANLISAN BAHASA MELAYU : KEPUJIAN', 'BAHASA MELAYU : KEPUJIAN'):
            with self.subTest(oral=oral):
                self.assertIsNone(_slip([oral] + _FOUR))
                self.assertIsNone(_slip(['UJIAN LISAN', oral] + _FOUR))

    def test_a_bm_row_that_is_not_first_does_not_count(self):
        lines = [_FOUR[1], _FOUR[0]] + _FOUR[2:]                  # BI printed above BM
        self.assertIsNone(_slip(lines))

    def test_an_oral_shaped_line_never_counts_as_a_subject(self):
        for line in ('UJIANLISAN BAHASA INGGERIS : KEPUJIAN', 'UJIAN LlSAN BAHASA INGGERIS : ( KEPUJIAN )'):
            with self.subTest(line=line):
                self.assertIsNone(_slip([_FOUR[0]] + _FOUR[2:] + [line]))

    def test_a_full_slip_bm_first_with_oral_and_cefr_lines_at_the_bottom_stands_with_bm_b(self):
        for oral in [_FOOT] + [['KESELURUHAN CEFR BAHASA INGGERIS : B2'] + o for o in _ORAL_FORMS.values()]:
            with self.subTest(oral=oral):
                out = _parse(extra=oral + _NINE)
                self.assertIsNotNone(out)
                self.assertEqual(len(out['results']), 9)
                self.assertEqual(out['results'][0], {'subject': 'Bahasa Melayu', 'grade': 'B',
                                                     'band': 'kepujian tinggi'})


class BandSplitTest(SimpleTestCase):
    """Round 3 (2): the band is the authoritative grade, so a modifier that did not read cleanly gave a
    wrong grade on a KEPT row (A- for A, A- for A+). Such a read now goes to the AI."""

    def _with_row(self, row, below=()):
        rows = [r for r in _ROWS if r[0] != 'MATEMATIK']
        lines = [f'{s} {g} ( {b} )' for s, g, b in rows]
        return _slip(lines[:3] + [row] + list(below) + lines[3:])

    def test_a_noisy_modifier_on_a_kept_row_goes_to_the_ai(self):
        for row in ('MATEMATIK A ( CEMERLANG TINGG ! )', 'MATEMATIK A ( CEMERLANG TINGGI! )',
                    'MATEMATIK A ( CEMERLANG TINGGI, )', 'MATEMATIK A ( CEMERLANG TERTINGG )',
                    'MATEMATIK A ( CEMERLANG ! TINGGI )', 'MATEMATIK C + ( KEPUJIAN ATAS! )',
                    'MATEMATIK B + ( KEPUJIAN TERTINGGI\' )'):
            with self.subTest(row=row):
                self.assertIsNone(self._with_row(row))

    def test_a_wrapped_modifier_line_goes_to_the_ai(self):
        for row, below in (('BAHASA MELAYU A + ( CEMERLANG', 'TERTINGGI )'),
                           ('MATEMATIK A ( CEMERLANG', 'TINGGI )'), ('MATEMATIK C + KEPUJIAN', 'ATAS'),
                           ('MATEMATIK A ( CEMERLANG', '( TINGG ! )'), ('MATEMATIK A+ CEMERLANG', '+ TERTINGGI')):
            with self.subTest(row=row):
                if row.startswith('BAHASA MELAYU'):
                    self.assertIsNone(_slip([row, below] + _FOUR[1:]))
                else:
                    self.assertIsNone(self._with_row(row, [below]))

    def test_the_wrapped_line_under_the_last_row_goes_to_the_ai(self):
        lines = _FOUR[:3] + ['MATEMATIK A ( CEMERLANG', 'TINGGI )'] + _FOOT[:2]      # no printed total
        self.assertIsNone(_slip(lines))
        self.assertEqual(under_read(_rows_of(lines), [{'subject': 'Matematik'}], None), ['band_split'])

    def test_exact_clean_rows_stand_with_their_grades(self):
        cases = (('A+', 'CEMERLANG TERTINGGI'), ('A', 'CEMERLANG TINGGI'), ('A-', 'CEMERLANG'),
                 ('B+', 'KEPUJIAN TERTINGGI'), ('B', 'KEPUJIAN TINGGI'), ('C+', 'KEPUJIAN ATAS'),
                 ('C', 'KEPUJIAN'), ('D', 'LULUS ATAS'), ('E', 'LULUS'), ('G', 'GAGAL'), ('TH', 'TIDAK HADIR'))
        for grade, band in cases:
            for row in (f'MATEMATIK {grade} ( {band} )', f'MATEMATIK {grade} ({band})', f'MATEMATIK {grade} {band}',
                        f'1449 MATEMATIK {grade} ( {band} ) DISAHKAN'):
                with self.subTest(row=row):
                    out = self._with_row(row)
                    self.assertIsNotNone(out)
                    self.assertEqual({r['subject']: r['grade'] for r in out['results']}['Matematik'], grade)

    def test_the_synthetic_slip_with_its_footer_still_stands(self):
        out = _parse(extra=_FOOT + _NINE + ['A+ CEMERLANG TERTINGGI', 'TINGGI', 'ATAS'])
        self.assertIsNotNone(out)
        self.assertEqual(len(out['results']), 9)


class Round3SmallItemsTest(SimpleTestCase):
    def test_a_quote_or_dash_hung_on_an_orphan_grade_no_longer_hides_it(self):
        for line in ("C ( KEPUJIAN ) '", 'C ( KEPUJIAN ) —', 'C ( KEPUJIAN ) –', 'E ( LULUS ) "',
                     'C ( KEPUJIAN ) ’', '‘C ( KEPUJIAN )'):
            with self.subTest(line=line):
                self.assertIsNone(_parse(extra=[line] + _FOOT))

    def test_the_larger_of_two_printed_totals_is_read(self):
        for line, n in (('MATA PELAJARAN : SEMBILAN ( 10 )', 10), ('MATA PELAJARAN : 10 ( SEMBILAN )', 10),
                        ('MATA PELAJARAN : SEMBILAN ( 9 )', 9), ('MATA PELAJARAN 0 ( SEMBILAN )', 9)):
            with self.subTest(line=line):
                self.assertEqual(split_line_total([line]), n)
        self.assertEqual(split_line_total(['MATA PELAJARAN SEMBILAN', 'MATA PELAJARAN SEPULUH']), 10)

    def test_a_disagreeing_total_sends_the_nine_row_slip_to_the_ai(self):
        self.assertIsNone(_parse(extra=['MATA PELAJARAN : SEMBILAN ( 10 )', 'JUMLAR']))
        self.assertIsNotNone(_parse(extra=['MATA PELAJARAN : SEMBILAN ( 9 )', 'JUMLAR']))


# ── Review r1 of 1.5.0 ─────────────────────────────────────────────────────────────────────────
def _maths_at(row, below=()):
    """The synthetic slip with its Matematik row replaced by ``row`` (and ``below`` lines under it)."""
    lines = [f'{s} {g} ( {b} )' for s, g, b in _ROWS if s != 'MATEMATIK']
    return _slip(lines[:3] + [row] + list(below) + lines[3:])


class ModifierNoiseTest(SimpleTestCase):
    """Review r1 of 1.5.0, should-fix 1: OCR noise INSIDE the modifier word ("TlNGGI", "ATA5") was not
    seen, so the parser read the bare head and the row was kept with a wrong grade (A- for A, C for C+)."""

    NOISY = ('MATEMATIK A ( CEMERLANG TlNGGI )', 'MATEMATIK A ( CEMERLANG T!NGGI )',
             'MATEMATIK A ( CEMERLANG T1NGGI )', 'MATEMATIK A ( CEMERLANG TINCGI )',
             'MATEMATIK A ( CEMERLANG TlNGG! )', 'MATEMATIK A ( CEMERLANG T|NGGI )',
             'MATEMATIK A+ ( CEMERLANG TERT1NGGI )', 'MATEMATIK C+ ( KEPUJIAN ATA5 )',
             'MATEMATIK D ( LULUS AT4S )', 'MATEMATIK A ( CEMERLANG NGGI )')

    def test_the_parser_alone_reads_the_bare_head(self):
        from apps.scholarship.academic_engine import _parse_grade_row
        for row, wrong in (('MATEMATIK A ( CEMERLANG TlNGGI )', 'A-'), ('MATEMATIK C+ ( KEPUJIAN ATA5 )', 'C')):
            with self.subTest(row=row):
                self.assertEqual(_parse_grade_row([{'text': t} for t in row.split()])['grade'], wrong)

    def test_a_noisy_modifier_word_goes_to_the_ai(self):
        for row in self.NOISY:
            with self.subTest(row=row):
                self.assertIsNone(_maths_at(row))
                # Item 13: a row whose printed sign or letter disagrees with the bare head also gives
                # letter_band ("A+ ... TERT1NGGI" reads A-); band_split always fires first.
                reasons = under_read(_rows_of(_FOUR[:3] + [row]), [{'subject': 'Matematik'}], None)
                self.assertEqual(reasons[0], 'band_split')
                self.assertLessEqual(set(reasons), {'band_split', 'letter_band'})

    def test_a_wrapped_noisy_modifier_line_in_the_table_goes_to_the_ai(self):
        for below in ('TlNGGI )', 'T!NGGI', 'T1NGGI )', 'TINCGI', '( TlNGG! )', 'TERT1NGGI )', 'ATA5'):
            with self.subTest(below=below):
                self.assertIsNone(_maths_at('MATEMATIK A ( CEMERLANG', [below]))
                lines = _FOUR[:3] + ['MATEMATIK A ( CEMERLANG', below]
                self.assertEqual(under_read(_rows_of(lines), [{'subject': 'Matematik'}], None), ['band_split'])

    def test_clean_rows_in_any_case_stand_with_their_grades(self):
        cases = (('A+', 'CEMERLANG TERTINGGI'), ('A', 'CEMERLANG TINGGI'), ('A-', 'CEMERLANG'),
                 ('B+', 'KEPUJIAN TERTINGGI'), ('B', 'KEPUJIAN TINGGI'), ('C+', 'KEPUJIAN ATAS'),
                 ('C', 'KEPUJIAN'), ('D', 'LULUS ATAS'), ('E', 'LULUS'), ('G', 'GAGAL'), ('TH', 'TIDAK HADIR'))
        for grade, band in cases:
            for row in (f'MATEMATIK {grade} ( {band} )', f'Matematik {grade} ( {band.title()} )',
                        f'1449 MATEMATIK {grade} ({band.lower()})'):
                with self.subTest(row=row):
                    out = _maths_at(row)
                    self.assertIsNotNone(out)
                    self.assertEqual({r['subject']: r['grade'] for r in out['results']}['Matematik'], grade)


class MergedTailTest(SimpleTestCase):
    """Review r1 of 1.5.0, should-fix 2: a band wrapped off one row and merged into the NEXT row, left of
    that row's band. The first row read the bare head (BM = C, not B) and the next row's own band read
    clean, so nothing looked at the stray modifier."""

    BM_CUT = 'BAHASA MELAYU B ( KEPUJIAN'

    def test_the_cut_row_alone_reads_the_bare_head(self):
        from apps.scholarship.academic_engine import _parse_grade_row
        self.assertEqual(_parse_grade_row([{'text': t} for t in self.BM_CUT.split()])['grade'], 'C')

    def test_a_tail_merged_into_the_next_row_goes_to_the_ai(self):
        for nxt in ('BAHASA INGGERIS C+ ( TINGGI KEPUJIAN ATAS )', 'BAHASA INGGERIS C + TINGGI ( KEPUJIAN ATAS )',
                    'BAHASA INGGERIS C+ ( TlNGGI ) ( KEPUJIAN ATAS )', 'BAHASA INGGERIS C+ ( KEPUJIAN ATAS ) TINGGI',
                    'BAHASA INGGERIS C ( TERTINGGI KEPUJIAN )', 'BAHASA INGGERIS C ( ATAS KEPUJIAN )'):
            with self.subTest(nxt=nxt):
                lines = [self.BM_CUT, nxt] + _FOUR[2:]
                self.assertIsNone(_slip(lines))
                kept = [{'subject': s} for s in ('Bahasa Melayu', 'Bahasa Inggeris', 'Sejarah', 'Matematik')]
                # Item 13: the cut BM row prints B beside a bare KEPUJIAN, so letter_band fires too.
                self.assertEqual(under_read(_rows_of(lines), kept, None), ['band_split', 'letter_band'])

    def test_the_same_tail_mid_table_goes_to_the_ai(self):
        self.assertIsNone(_maths_at('MATEMATIK A ( CEMERLANG', ['SAINS B+ ( TINGGI KEPUJIAN TERTINGGI )']))

    def test_the_same_rows_whole_stand_with_the_right_grades(self):
        out = _slip(['BAHASA MELAYU B ( KEPUJIAN TINGGI )', 'BAHASA INGGERIS C+ ( KEPUJIAN ATAS )'] + _FOUR[2:])
        self.assertIsNotNone(out)
        grades = {r['subject']: r['grade'] for r in out['results']}
        self.assertEqual((grades['Bahasa Melayu'], grades['Bahasa Inggeris']), ('B', 'C+'))
        self.assertEqual(len(_parse(extra=_FOOT)['results']), 9)


class OralWithNoColonTest(SimpleTestCase):
    """Review r1 of 1.5.0 nit: a glued oral line with no colon, above the BM row, still counted as BM.
    A compulsory subject now counts only when the row the parser KEEPS for it is a real subject row."""

    def test_a_glued_oral_line_first_never_counts_as_bm(self):
        for oral in ('UJIANLISAN BAHASA MELAYU KEPUJIAN', 'UJIAN LlSAN BAHASA MELAYU KEPUJIAN',
                     'UJIANLlSAN BAHASA MELAYU ( KEPUJIAN )', 'UJlAN BAHASA MELAYU KEPUJIAN'):
            with self.subTest(oral=oral):
                self.assertIsNone(_slip([oral] + _FOUR))
                self.assertIn('compulsory_missing', under_read(_rows_of([oral] + _FOUR), [], None))

    def test_an_oral_line_above_another_compulsory_row_does_not_count_for_it(self):
        for oral in ('UJIAN LISAN BAHASA INGGERIS : KEPUJIAN', 'UJIANLISAN BAHASA INGGERIS KEPUJIAN'):
            with self.subTest(oral=oral):
                self.assertIsNone(_slip([_FOUR[0], oral] + _FOUR[1:]))

    def test_oral_lines_under_the_table_and_a_penulisan_row_still_stand(self):
        out = _slip(_FOUR + ['PENULISAN SKRIP A ( CEMERLANG TINGGI )', 'UJIANLISAN BAHASA MELAYU KEPUJIAN'])
        self.assertIsNotNone(out)
        self.assertEqual(out['results'][0]['grade'], 'B')


# ── Item 13 of 1.5.0: the letter and the band must agree ───────────────────────────────────────
_BANDS = (('A+', 'CEMERLANG TERTINGGI'), ('A', 'CEMERLANG TINGGI'), ('A-', 'CEMERLANG'),
          ('B+', 'KEPUJIAN TERTINGGI'), ('B', 'KEPUJIAN TINGGI'), ('C+', 'KEPUJIAN ATAS'),
          ('C', 'KEPUJIAN'), ('D', 'LULUS ATAS'), ('E', 'LULUS'), ('G', 'GAGAL'), ('TH', 'TIDAK HADIR'))


def _maths_grade(row):
    out = _maths_at(row)
    return None if out is None else {r['subject']: r['grade'] for r in out['results']}['Matematik']


class LetterBandTest(SimpleTestCase):
    """Item 13 of 1.5.0: a band tail merged straight AFTER the next row's band head reads as a clean
    modifier, so both rows were kept with the wrong grade. Each prints a letter its band does not imply,
    so a kept row whose letter and band disagree now goes to the AI (reason ``letter_band``). Several
    earlier band_split inputs print a letter or sign their bare head does not imply, so they now give
    both reasons (ModifierNoiseTest, MergedTailTest)."""

    BM_CUT = 'BAHASA MELAYU B ( KEPUJIAN'
    BI_MERGED = 'BAHASA INGGERIS C ( KEPUJIAN TINGGI )'

    def test_the_parser_alone_keeps_both_wrong_grades(self):
        from apps.scholarship.academic_engine import _parse_grade_row
        grades = [_parse_grade_row([{'text': t} for t in line.split()])['grade']
                  for line in (self.BM_CUT, self.BI_MERGED)]
        self.assertEqual(grades, ['C', 'B'])

    def test_the_item_13_slip_goes_to_the_ai(self):
        lines = [self.BM_CUT, self.BI_MERGED] + _FOUR[2:]
        self.assertIsNone(_slip(lines))
        kept = [{'subject': s} for s in ('Bahasa Melayu', 'Bahasa Inggeris', 'Sejarah', 'Matematik')]
        # Review r2: the cut BM row opens a bracket it never closes, so band_split fires too.
        self.assertEqual(under_read(_rows_of(lines), kept, None), ['band_split', 'letter_band'])
        self.assertIsNone(_maths_at('MATEMATIK A ( CEMERLANG', ['SAINS C ( KEPUJIAN TINGGI )']))

    def test_a_letter_its_band_does_not_imply_goes_to_the_ai(self):
        for row in ('MATEMATIK C ( KEPUJIAN TINGGI )', 'MATEMATIK A- ( CEMERLANG TINGGI )',
                    'MATEMATIK B ( KEPUJIAN )', 'MATEMATIK A+ ( CEMERLANG TINGGI )',
                    'MATEMATIK A + ( CEMERLANG )', 'MATEMATIK A- ( CEMERLANG TERTINGGI )',
                    'MATEMATIK B+ ( KEPUJIAN TINGGI )', 'MATEMATIK B ( KEPUJIAN ATAS )',
                    'MATEMATIK C+ ( KEPUJIAN )', 'MATEMATIK C+ ( KEPUJIAN TERTINGGI )', 'MATEMATIK E ( LULUS ATAS )',
                    'MATEMATIK G ( LULUS )', 'MATEMATIK TH ( GAGAL )', 'MATEMATIK E ( TIDAK HADIR )',
                    'Matematik c ( Kepujian Tinggi )', 'matematik a- ( cemerlang tinggi )',
                    'MATEMATIK D ( LULUS TINGGI )', '1449 MATEMATIK B ( KEPUJIAN ) DISAHKAN'):
            with self.subTest(row=row):
                self.assertIsNone(_maths_at(row))
                self.assertEqual(under_read(_rows_of(_FOUR[:3] + [row]), [{'subject': 'Matematik'}], None),
                                 ['letter_band'])

    def test_every_clean_band_in_any_case_stands_with_its_grade(self):
        for grade, band in _BANDS:
            for row in (f'MATEMATIK {grade} ( {band} )', f'Matematik {grade} ( {band.title()} )',
                        f'matematik {grade.lower()} ( {band.lower()} )', f'1449 MATEMATIK {grade} ({band})',
                        f'MATEMATIK {" ".join(grade)} ( {band} )'):
                with self.subTest(row=row):
                    self.assertEqual(_maths_grade(row), grade)

    def test_a_row_with_no_readable_letter_keeps_the_band_grade(self):
        # Unchanged: with no letter left of the band (missing, unreadable, or printed after the band),
        # the band decides, as the parser always did.
        for row, grade in (('MATEMATIK ( CEMERLANG TINGGI )', 'A'), ('MATEMATIK X ( KEPUJIAN )', 'C'),
                           ('MATEMATIK 8 ( KEPUJIAN TINGGI )', 'B'), ('MATEMATIK ( TIDAK HADIR )', 'TH'),
                           ('MATEMATIK CEMERLANG TINGGI B', 'A')):
            with self.subTest(row=row):
                self.assertEqual(_maths_grade(row), grade)

    def test_a_letter_missing_only_its_sign_keeps_the_band_grade(self):
        # Unchanged: the OCR often drops a +/- (test_band_is_authoritative_over_letter; a real fixture
        # slip prints A- and reads "A ( CEMERLANG )"). The band decides, as the parser always did.
        for row, grade in (('MATEMATIK A ( CEMERLANG TERTINGGI )', 'A+'), ('MATEMATIK A ( CEMERLANG )', 'A-'),
                           ('MATEMATIK B ( KEPUJIAN TERTINGGI )', 'B+'), ('MATEMATIK C ( KEPUJIAN ATAS )', 'C+')):
            with self.subTest(row=row):
                self.assertEqual(_maths_grade(row), grade)

    def test_the_clean_slips_still_stand(self):
        self.assertEqual(len(_parse(extra=_FOOT)['results']), 9)
        out = _slip(['BAHASA MELAYU B ( KEPUJIAN TINGGI )', 'BAHASA INGGERIS C ( KEPUJIAN )'] + _FOUR[2:])
        self.assertEqual([r['grade'] for r in out['results']], ['B', 'C', 'C', 'A'])


# ── Review r2 of the follow-up: a bare band head whose band is not shown to end there ──────────
_KEPT4 = [{'subject': s} for s in ('Bahasa Melayu', 'Bahasa Inggeris', 'Sejarah', 'Matematik')]


class BareHeadLeftOpenTest(SimpleTestCase):
    """Review r2 of the follow-up. (1) A smudged modifier scrap after a bare head ("CEMERLANG TIN )") is
    no modifier to the parser, so a true A was kept as A-. (2) A band cut after its head, its tail
    wrapped into the next row ("MATEMATIK A ( CEMERLANG" / "SAINS ( CEMERLANG TINGGI )"), kept both rows
    with the wrong grade. Both now refuse as ``band_split``; only kept rows the parser read as a bare
    CEMERLANG, KEPUJIAN or LULUS are looked at."""

    SCRAPS = ('TIN', 'TI', 'T', 'I', 'GI', 'GGI', 'TlN', 'TER')

    def test_the_parser_alone_reads_the_bare_head(self):
        from apps.scholarship.academic_engine import _parse_grade_row
        for row in ('MATEMATIK A ( CEMERLANG TIN )', 'MATEMATIK ( CEMERLANG TIN )'):
            with self.subTest(row=row):
                self.assertEqual(_parse_grade_row([{'text': t} for t in row.split()])['grade'], 'A-')

    def test_a_modifier_scrap_after_a_bare_head_goes_to_the_ai(self):
        for scrap in self.SCRAPS:
            for row in (f'MATEMATIK A ( CEMERLANG {scrap} )', f'MATEMATIK ( CEMERLANG {scrap} )',
                        f'MATEMATIK A ( CEMERLANG {scrap}', f'MATEMATIK A CEMERLANG {scrap}',
                        f'MATEMATIK B ( KEPUJIAN {scrap} )', f'MATEMATIK C ( KEPUJIAN {scrap} )',
                        f'MATEMATIK D ( LULUS {scrap} )', f'matematik a ( cemerlang {scrap.lower()} )'):
                with self.subTest(row=row):
                    self.assertIsNone(_maths_at(row))
                    reasons = under_read(_rows_of(_FOUR[:3] + [row]), [{'subject': 'Matematik'}], None)
                    self.assertIn('band_split', reasons)

    def test_a_scrap_on_the_first_or_last_row_goes_to_the_ai(self):
        # A letter that agrees with the bare head (C beside KEPUJIAN) and no printed total (_FOOT[:2]),
        # so no other guard fires.
        self.assertIsNone(_slip(['BAHASA MELAYU C ( KEPUJIAN TI )'] + _FOUR[1:]))
        self.assertIsNone(_slip(_FOUR[:3] + ['MATEMATIK A ( CEMERLANG GGI )'] + _FOOT[:2]))
        self.assertEqual(under_read(_rows_of(_FOUR[:3] + ['MATEMATIK A ( CEMERLANG TIN )']), _KEPT4[3:], None),
                         ['band_split'])

    def test_a_wrapped_tail_merged_into_the_next_row_goes_to_the_ai(self):
        for cut, nxt in (('MATEMATIK A ( CEMERLANG', 'SAINS ( CEMERLANG TINGGI )'),
                         ('MATEMATIK A ( CEMERLANG', 'SAINS A ( CEMERLANG TINGGI )'),
                         ('MATEMATIK A ( CEMERLANG', 'SAINS CEMERLANG TINGGI A-'),
                         ('MATEMATIK ( CEMERLANG', 'SAINS ( CEMERLANG TINGGI )'),
                         ('MATEMATIK C ( KEPUJIAN', 'SAINS C ( KEPUJIAN ATAS )'),
                         ('MATEMATIK C ( KEPUJIAN', 'SAINS ( KEPUJIAN ATAS )'),
                         ('MATEMATIK E [ LULUS', 'SAINS D ( LULUS ATAS )'),
                         ('MATEMATIK A (CEMERLANG', 'SAINS (CEMERLANG TINGGI)')):
            with self.subTest(cut=cut, nxt=nxt):
                self.assertIsNone(_maths_at(cut, [nxt]))
                rows = _rows_of(_FOUR[:3] + [cut, nxt])
                kept = _KEPT4[3:] + [{'subject': 'Sains'}]
                self.assertEqual(under_read(rows, kept, None)[0], 'band_split')

    def test_the_cut_last_row_goes_to_the_ai(self):
        self.assertIsNone(_slip(_FOUR[:3] + ['MATEMATIK A ( CEMERLANG'] + _FOOT[:2]))
        self.assertIsNotNone(_slip(_FOUR[:3] + ['MATEMATIK A ( CEMERLANG )'] + _FOOT[:2]))

    def test_every_clean_band_stands_with_its_grade(self):
        for grade, band in _BANDS:
            for row in (f'MATEMATIK {grade} ( {band} )', f'Matematik {grade} ( {band.title()} )',
                        f'matematik {grade.lower()} ( {band.lower()} )', f'MATEMATIK {grade} ({band})',
                        f'MATEMATIK {grade} {band}', f'matematik {grade.lower()} {band.lower()}',
                        f'Matematik {grade} {band.title()}', f'MATEMATIK {grade} [ {band} ]',
                        f'MATEMATIK {grade} {band} )', f'MATEMATIK {grade} ( {band} ) .'):
                with self.subTest(row=row):
                    self.assertEqual(_maths_grade(row), grade)

    def test_a_clean_band_then_a_bracket_then_a_footer_or_date_stands(self):
        for grade, band in _BANDS:
            for tail in ('DISAHKAN', '12/04/2026', '2022', "'", ') 2022', 'SALINAN 2022'):
                row = f'MATEMATIK {grade} ( {band} ) {tail}'
                with self.subTest(row=row):
                    self.assertEqual(_maths_grade(row), grade)
                    self.assertEqual(under_read(_rows_of(_FOUR[:3] + [row]), [{'subject': 'Matematik'}], None),
                                     [])

    def test_a_closing_bracket_wrapped_alone_onto_the_next_line_stands(self):
        for row, grade in (('MATEMATIK A- ( CEMERLANG', 'A-'), ('MATEMATIK C ( KEPUJIAN', 'C'),
                           ('MATEMATIK E ( LULUS', 'E')):
            with self.subTest(row=row):
                self.assertEqual(_maths_grade(row + ' )'), grade)
                rows = _rows_of(_FOUR[:3] + [row, ')'])
                self.assertEqual(under_read(rows, [{'subject': 'Matematik'}], None), [])

    def test_gagal_and_tidak_hadir_take_no_modifier_so_are_not_looked_at(self):
        for row in ('MATEMATIK G ( GAGAL', 'MATEMATIK TH ( TIDAK HADIR', 'MATEMATIK G ( GAGAL X )'):
            with self.subTest(row=row):
                self.assertEqual(under_read(_rows_of(_FOUR[:3] + [row]), [{'subject': 'Matematik'}], None), [])

    def test_the_clean_slips_still_stand(self):
        self.assertEqual(len(_parse(extra=_FOOT)['results']), 9)
        self.assertEqual([r['grade'] for r in _slip(_FOUR)['results']], ['B', 'C+', 'C', 'A'])


class VersionTest(SimpleTestCase):
    def test_the_slip_reader_version_moved(self):
        self.assertEqual(SLIP_READER_VERSION, 'spm_slip 1.5.0')
