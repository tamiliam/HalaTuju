"""OCR-19: the PISMP rules lane (`offer_parse_pismp`): a digital Institut Pendidikan Guru Malaysia offer letter for
the teacher-training degree, read from its page-1 layout on the owner's anchors only (name after NAMA, IC after NO.
KAD PENGENALAN, the PISMP title plus BIDANG PENGKHUSUSAN, the campus after TEMPAT PENGAJIAN, the reporting date after
TARIKH PENDAFTARAN). Any letter that does not fit refuses. The lane ships OFF. Synthetic letters only (made-up names,
numbers and addresses)."""
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship import offer_exact, offer_parse
from apps.scholarship import offer_parse_pismp as pismp
from apps.scholarship.offer_owner_words import OWNER_WORDS, missing
from apps.scholarship.offer_parse_unimap import _pin_digest
from apps.scholarship.offer_parse_pismp import INK_LABELS, INK_OPTIONAL, LANE, NOT_PRINTED, REPORT_LABEL, is_pismp
from apps.scholarship.offer_parse_pismp import pismp_ink_targets, pismp_later_pages, pismp_letter_refusal
from apps.scholarship.offer_parse_pismp import read_pismp as _read_pismp

BASE = ' ' * 10
NAME = 'ZORBEX QUENTARO A/L ALFEN'
IC = '000000-00-0000'
BIDANG = 'PENDIDIKAN MATEMATIK (SEKOLAH RENDAH)'
SESSION = '2026/2032'
CAMPUS_ROW = 'INSTITUT PENDIDIKAN GURU KAMPUS CONTOH'
#: TD-841 (1): the closed IPG campus list as the catalogue holds it (Institution rows IPG-*, mixed case): the 27
#: public campus names, plus the two made-up campuses these tests print (CONTOH, ABCDEF).
CAMPUSES = tuple('Institut Pendidikan Guru Kampus ' + c for c in (
    'Perlis', 'Darulaman', 'Sultan Abdul Halim', 'Pulau Pinang', 'Tuanku Bainun', 'Bahasa Melayu',
    'Bahasa Antarabangsa', 'Ilmu Khas', 'Pendidikan Islam', 'Ipoh', 'Pendidikan Teknik', 'Raja Melewar',
    'Perempuan Melayu Melaka', 'Tun Hussein Onn', 'Temenggong Ibrahim', 'Kota Bharu', 'Sultan Mizan',
    "Dato' Razali Ismail", 'Tengku Ampuan Afzan', 'Gaya', 'Kent', 'Keningau', 'Tawau', 'Batu Lintang',
    'Tun Abdul Razak', 'Rajang', 'Sarawak', 'Contoh', 'Abcdef'))
ADDRESS = ('JALAN CONTOH 3,', '01000 KANGAR,', 'PERLIS')
REPORT = '8 OGOS 2026'
LETTERHEAD = ('KEMENTERIAN PENDIDIKAN MALAYSIA', 'INSTITUT PENDIDIKAN GURU MALAYSIA', 'ARAS 1, BLOK CONTOH',
              'LAMAN WEB : WWW.IPGM.EXAMPLE')
TITLE = ('TAWARAN RASMI MENGIKUTI PROGRAM IJAZAH SARJANA MUDA PERGURUAN (PISMP) AMBILAN 2026',)
INTRO = ('Dengan segala hormatnya saya merujuk perkara di atas.',
         '2. Sukacita dimaklumkan bahawa tuan/puan ditawarkan mengikuti program seperti butiran berikut:')
CLOSING = '4. Tawaran ini akan TERBATAL dengan sendirinya sekiranya tuan/puan:'
#: The one PENGESAHAN clause the template prints, inside its conditions list (made-up words around it).
CLAUSE = '6. Yuran dibayar walaupun pengesahan tersebut diterima selepas melapor diri.'
#: A made-up conditions list in the template's shape (the closing words, GAGAL items, a right to withdraw): never
#: the real block. The module pins the MEASURED block by digest; these tests pin this one the same way.
COND = ('3. Tuan/puan dikehendaki melapor diri pada tarikh yang ditetapkan.', CLOSING,
        '  a) gagal melapor diri pada tarikh yang ditetapkan;', '  b) gagal mengemukakan dokumen asal.',
        '5. Pihak institut berhak menarik balik tawaran ini pada bila-bila masa.', CLAUSE)
SIGN = ('Sekian, terima kasih.', '(QARIM VELTO BIN DURAN)', 'Bagi pihak Rektor')
NOTES = COND + SIGN
#: The head and table values in the measured shapes (made up): the reference, the offer date, the candidate's
#: address row, the salutation, the two table values never read.
RUJ = 'ABC1234/56DE789F/01-23/(4567)'
OFFER_DATE = '01 Jul 2026'
HEADS = (('Ruj. Kami', RUJ), ('Tarikh', OFFER_DATE), ('NAMA', NAME), ('NO. KAD PENGENALAN', IC))
ADDRESS_LABEL = 'ALAMAT SURAT'
HOME = 'NO. 1, JALAN CONTOH, 02000 PEKAN CONTOH, PERLIS'
SALUTATION = 'Tuan/Puan,'
MOD = 'SEPENUH MASA CONTOH'
TEMPOH = '6 TAHUN ( 1 TAHUN AWAL DAN 5 TAHUN PROGRAM CONTOH PENUH )'
SYNTHETIC_PINS = frozenset({(len(COND), _pin_digest(COND))})
REAL_PINS = pismp.CONDITIONS_PINS
#: Review round 1: the synthetic template pinned the way the module pins the measured one.
SYNTHETIC_TEMPLATE = {
    'letterhead': frozenset({(len(LETTERHEAD), _pin_digest(LETTERHEAD))}),
    'address_label': frozenset({_pin_digest([ADDRESS_LABEL])}),
    'salutation': frozenset({_pin_digest([SALUTATION])}),
    'title': frozenset({_pin_digest(TITLE, '2026')}),
    'intro': frozenset({(len(INTRO), _pin_digest(INTRO))}),
    'mod': frozenset({_pin_digest([MOD])}),
    'tempoh': frozenset({_pin_digest([TEMPOH])}),
    'tail': frozenset({(len(NOTES), _pin_digest(NOTES))}),
}
REAL_TEMPLATE = pismp.TEMPLATE_PINS
_PINS = mock.patch.object(pismp, 'CONDITIONS_PINS', SYNTHETIC_PINS)
_TEMPLATE = mock.patch.object(pismp, 'TEMPLATE_PINS', SYNTHETIC_TEMPLATE)


def setUpModule():
    _PINS.start()
    _TEMPLATE.start()


def tearDownModule():
    _TEMPLATE.stop()
    _PINS.stop()


def head(label, value):
    return BASE + label.ljust(20) + ': ' + value


def row(label, value):
    return ' ' * 14 + label.ljust(24) + ':  ' + value


def address_line(value):
    return ' ' * 14 + ' ' * 24 + '   ' + value


def table(bidang=BIDANG, session=SESSION, campus=CAMPUS_ROW, address=ADDRESS, report=REPORT, rows=None):
    rows = rows if rows is not None else (
        ('BIDANG PENGKHUSUSAN', bidang), ('MOD PENGAJIAN', MOD), ('TEMPOH PENGAJIAN', TEMPOH),
        ('AMBILAN/KELUARAN', session), ('TEMPAT PENGAJIAN', campus), ('TARIKH PENDAFTARAN', report))
    out = []
    for label, value in rows:
        out.append(row(label, value))
        if label == 'TEMPAT PENGAJIAN':
            out += [address_line(a) for a in address]
    return out


def layout(name=NAME, ic=IC, title=TITLE, tab=None, notes=NOTES, heads=None, letterhead=LETTERHEAD, extra=(),
           after=(), home=HOME, intro=INTRO):
    """``extra``: lines between the table and the conditions block; ``after``: lines straight after the block;
    ``home``: the candidate's address row after the IC (None: no such row)."""
    heads = heads if heads is not None else (('Ruj. Kami', RUJ), ('Tarikh', OFFER_DATE), ('NAMA', name),
                                             ('NO. KAD PENGENALAN', ic))
    if after:
        notes = notes[:len(COND)] + tuple(after) + notes[len(COND):]
    lines = [*(BASE + x for x in letterhead), *(head(k, v) for k, v in heads),
             *([head(ADDRESS_LABEL, home)] if home is not None else []), BASE + SALUTATION,
             *(BASE + x for x in title), *(BASE + x for x in intro), *(tab if tab is not None else table()),
             *(BASE + x for x in (*extra, *notes))]
    return '\n'.join(lines)


def plain(lay):
    return '\n'.join(' '.join(ln.split()) for ln in lay.splitlines() if ln.strip())


def run(lay=None, page2=None, campuses=CAMPUSES):
    lay = lay if lay is not None else layout()
    p1 = plain(lay)
    pages = [p1] + ([page2] if page2 is not None else [])
    return offer_parse.diagnose('\n'.join(pages), p1, lay, pages, ipg_campuses=campuses)


def read_pismp(source, campuses=CAMPUSES):
    """`offer_parse_pismp.read_pismp` with the test campus list (TD-841), as `run` passes it."""
    return _read_pismp(source, campuses)


def with_campus(kw):
    """The test list plus the campus a test prints (``kw['campus']``), so `_campus_ok`, not the list, refuses it."""
    return CAMPUSES + ((kw['campus'],) if 'campus' in kw else ())


def why(d):
    return d['guard'] or ('empty:' + ','.join(d['empty_required']) if d['empty_required'] else None)


class PismpLockTest(SimpleTestCase):
    def test_a_clean_letter_locks(self):
        d = run()
        self.assertIsNotNone(d['locked'], why(d))
        lock = d['locked']
        self.assertEqual((d['family'], lock['rules_lane'], lock['_family']), ('pismp', LANE, 'pismp'))
        self.assertEqual(lock['candidate_name'], NAME)
        self.assertEqual((lock['candidate_nric'], lock['candidate_nric_source']), (IC, 'label'))
        self.assertEqual((lock['programme'], lock['bidang_pengkhususan']), ('IJAZAH SARJANA MUDA PERGURUAN', BIDANG))
        self.assertEqual((lock['institution'], lock['campus']), ('INSTITUT PENDIDIKAN GURU', 'KAMPUS CONTOH'))
        self.assertEqual(lock['intake'], 'AMBILAN 2026')
        self.assertEqual((lock['reporting_date'], lock['reporting_date_label']), ('8 Aug 2026', REPORT_LABEL))
        self.assertEqual((lock['offer_date'], lock['reporting_venue'], lock['stream']), ('', '', ''))
        self.assertEqual(lock['issuer'], 'Institut Pendidikan Guru Malaysia, Kementerian Pendidikan')
        self.assertEqual(lock['_offer_parser_version'], offer_parse.PARSER_VERSION)

    def test_measured_variants_still_lock(self):
        touching = table(rows=None)
        touching = [ln.replace(':  ', ':') for ln in touching]                 # the colon touches the value
        for lay in (layout(tab=table(address=ADDRESS[:2])), layout(tab=table(address=ADDRESS + ('MALAYSIA',))),
                    layout(tab=touching), layout(ic='000000000000'),
                    layout(tab=table(session='2026/2030'))):
            with self.subTest(lines=lay.count('\n'), size=len(lay)):
                self.assertIsNotNone(run(lay)['locked'], why(run(lay)))

    def test_is_pismp(self):
        self.assertTrue(is_pismp(layout().upper()))
        self.assertFalse(is_pismp('UNIVERSITI MALAYSIA PERLIS IJAZAH SARJANA MUDA'))
        self.assertFalse(is_pismp('INSTITUT PENDIDIKAN GURU KAMPUS CONTOH KURSUS PERSEDIAAN'))

    def test_the_monthly_dry_run_counts_the_lane(self):
        """The existing dry-run lane table (`ocr_first_dryrun`, via `rules_read`) counts PISMP letters as a rules
        lane: the monthly count line needs no new job."""
        from apps.scholarship.eval.offer_read_check import rules_read
        self.assertTrue(rules_read('pismp', {}))


class PismpRefusalTest(SimpleTestCase):
    def test_a_missing_anchor_refuses(self):
        cases = {
            'no_title': layout(title=('TAWARAN MENGIKUTI PROGRAM IJAZAH SARJANA MUDA PERGURUAN (PISMP) AMBILAN 2026',)),
            'no_row': layout(heads=(('Ruj. Kami', 'IPGM.600-2/1/3'), ('NAMA', NAME), ('NO. KAD PENGENALAN', IC))[1:]),
        }
        for reason, lay in cases.items():
            with self.subTest(reason=reason):
                d = run(lay)
                self.assertIsNone(d['locked'])
                self.assertEqual(read_pismp(lay)[1], reason)
        no_report = layout(tab=table()[:-1])
        self.assertIsNone(run(no_report)['locked'])
        self.assertEqual(read_pismp(no_report)[1], 'no_row')

    def test_a_missing_owner_phrase_refuses(self):
        self.assertEqual(missing(LANE, layout(), text_pdf=True), [])
        self.assertEqual(len(OWNER_WORDS[LANE]), 12)
        lay = layout(letterhead=LETTERHEAD[:3])                                   # no IPGM anywhere
        self.assertEqual(missing(LANE, lay, text_pdf=True), [1])
        self.assertEqual(run(lay)['guard'], 'template_changed')                  # the letterhead pin first
        pins = {**SYNTHETIC_TEMPLATE, 'letterhead': frozenset({(3, _pin_digest(LETTERHEAD[:3]))})}
        with mock.patch.object(pismp, 'TEMPLATE_PINS', pins):
            d = run(lay)
        self.assertIsNone(d['locked'])
        self.assertEqual(d['guard'], 'owner_words_missing')

    def test_two_candidates_refuse(self):
        two_names = (('Ruj. Kami', 'IPGM.600-2/1/3'), ('NAMA', NAME), ('NO. KAD PENGENALAN', IC), ('NAMA', 'QARIM DURAN'))
        two_ics = (('Ruj. Kami', 'IPGM.600-2/1/3'), ('NAMA', NAME), ('NO. KAD PENGENALAN', IC),
                   ('NO. KAD PENGENALAN', '000101-11-1111'))
        two_campus = table() + [row('TEMPAT PENGAJIAN', 'INSTITUT PENDIDIKAN GURU KAMPUS LAIN')]
        for lay in (layout(heads=two_names), layout(heads=two_ics), layout(tab=two_campus)):
            with self.subTest(size=len(lay)):
                self.assertIsNone(run(lay)['locked'])
                self.assertEqual(read_pismp(lay)[1], 'second_row')
        stray = layout(extra=('No. rujukan pelajar 000101-11-1111',))
        self.assertIsNone(run(stray)['locked'])
        self.assertEqual(read_pismp(stray)[1], 'second_ic')

    def test_the_wrong_order_refuses(self):
        swapped = (('Ruj. Kami', 'IPGM.600-2/1/3'), ('NO. KAD PENGENALAN', IC), ('NAMA', NAME))
        gap = (('Ruj. Kami', 'IPGM.600-2/1/3'), ('NAMA', NAME), ('Tarikh', '1 Julai 2026'), ('NO. KAD PENGENALAN', IC))
        closing_early = layout(extra=())
        closing_early = closing_early.replace(INTRO[0], NOTES[1])
        twice = layout(extra=(NOTES[1],))
        for lay in (layout(heads=swapped), layout(heads=gap), closing_early, twice):
            with self.subTest(size=len(lay)):
                self.assertIsNone(run(lay)['locked'])
                self.assertEqual(read_pismp(lay)[1], 'wrong_order')

    def test_the_closing_words_missing_refuse(self):
        lay = layout(notes=(NOTES[0], *NOTES[2:]))
        d = run(lay)
        self.assertIsNone(d['locked'])
        self.assertEqual(read_pismp(lay)[1], 'wrong_order')

    def test_a_non_ipg_letter_is_not_this_lane(self):
        other = layout().replace('INSTITUT PENDIDIKAN GURU', 'KOLEJ CONTOH')
        d = run(other)
        self.assertNotEqual(d['family'], 'pismp')
        self.assertIsNone(d['locked'])

    def test_the_old_layout_refuses(self):
        """The older IPG layout (no TAWARAN RASMI title, no AMBILAN/KELUARAN row) is the lane's, but refuses."""
        old_rows = (('BIDANG PENGKHUSUSAN', BIDANG), ('MOD PENGAJIAN', 'SEPENUH MASA'), ('TEMPOH PENGAJIAN', '6 TAHUN'),
                    ('TEMPAT PENGAJIAN', CAMPUS_ROW), ('TARIKH PENDAFTARAN', REPORT))
        lay = layout(title=('TAWARAN MENGIKUTI PROGRAM IJAZAH SARJANA MUDA PERGURUAN (PISMP) AMBILAN 2026',),
                     tab=table(rows=old_rows))
        d = run(lay)
        self.assertEqual(d['family'], 'pismp')
        self.assertIsNone(d['locked'])

    def test_a_changed_table_refuses(self):
        extra_row = table()
        extra_row.insert(1, row('KOD PROGRAM', 'X1'))
        moved = table()
        moved[1] = moved[1].replace('MOD PENGAJIAN'.ljust(24), 'MOD PENGAJIAN'.ljust(26))
        far = table(address=ADDRESS)
        far = [ln if 'JALAN' not in ln else ' ' * 10 + ln for ln in far]
        cases = {'template_changed': (extra_row, moved), 'address_shape': (table(address=()), far,
                                                                           table(address=('JALAN CONTOH 3', 'PERLIS')))}
        for reason, tabs in cases.items():
            for tab in tabs:
                with self.subTest(reason=reason, size=len(tab)):
                    self.assertIsNone(run(layout(tab=tab))['locked'])
                    self.assertEqual(read_pismp(layout(tab=tab))[1], reason)

    def test_a_bad_value_refuses(self):
        for kw, field in ((dict(bidang='matematik'), 'bidang_pengkhususan'), (dict(session='2026'), 'intake'),
                          (dict(campus='KOLEJ CONTOH'), 'campus'), (dict(report='8/8/2026'), 'reporting_date')):
            with self.subTest(field=field):
                d = run(layout(tab=table(**kw)))
                self.assertIsNone(d['locked'])
                self.assertEqual(d['empty_required'], [field])
        d = run(layout(name='zorbex 123'))
        self.assertEqual(d['empty_required'], ['candidate_name'])

    def test_insane_dates_refuse(self):
        for kw in (dict(session='2027/2033'), dict(session='2026/2027'), dict(report='31 JUN 2026'),
                   dict(report='8 OGOS 2027')):
            with self.subTest(**kw):
                lay = layout(tab=table(**kw))
                self.assertIsNone(run(lay)['locked'])
                self.assertEqual(read_pismp(lay)[1], 'dates_not_sane')

    def test_a_status_letter_or_withdrawal_refuses(self):
        self.assertEqual(read_pismp(layout(extra=('SURAT PENGESAHAN',)))[1], 'status_letter')
        for line in ('Tawaran ini telah ditarik balik.', 'Tawaran ini dibatalkan.'):
            with self.subTest(line=line):
                d = run(layout(after=(line,)))
                self.assertIsNone(d['locked'])
                self.assertEqual(pismp_letter_refusal(plain(layout(after=(line,))), IC), 'not_an_offer')
        self.assertEqual(pismp_letter_refusal(plain(layout()), IC), '')

    def test_the_one_pengesahan_clause_is_excused_once(self):
        self.assertIn('walaupun pengesahan tersebut diterima selepas melapor diri', CLAUSE)
        self.assertIsNotNone(run()['locked'])                                    # the clause is in the block
        self.assertEqual(read_pismp(layout(after=(CLAUSE,)))[1], 'status_letter')
        self.assertEqual(read_pismp(layout(after=('Borang pengesahan',)))[1], 'status_letter')

    def test_a_scan_or_a_later_page_refuses(self):
        self.assertEqual(offer_parse.diagnose(plain(layout()), '', '', None)['guard'], 'no_layout')
        self.assertEqual(pismp_later_pages(['Lampiran A']), 'later_page')
        self.assertEqual(pismp_later_pages(['', ' ']), '')
        self.assertEqual(run(page2='Lampiran A')['guard'], 'later_page')

    def test_a_placeholder_refuses(self):
        self.assertEqual(read_pismp(layout(name='{NAMA}'))[1], 'placeholder')


class PismpConditionsBlockTest(SimpleTestCase):
    """Owner fork 1 (chose A): the template's conditions list is excused once, pinned by digest, in its place only."""

    def refuses(self, lay):
        d = run(lay)
        self.assertIsNone(d['locked'])
        return pismp_letter_refusal(plain(lay), IC)

    def test_the_pinned_block_locks(self):
        self.assertIsNotNone(run()['locked'], why(run()))
        self.assertEqual(pismp_letter_refusal(plain(layout()), IC), '')
        self.assertTrue(any(w in ' '.join(COND).upper() for w in ('GAGAL', 'TERBATAL', 'MENARIK BALIK')))

    def test_one_word_changed_refuses(self):
        for k, line in enumerate(COND):
            words = line.split()
            changed = ' '.join(words[:-1] + [words[-1].upper() + 'X'])
            notes = COND[:k] + (changed,) + COND[k + 1:] + SIGN
            with self.subTest(line=k):
                self.assertEqual(self.refuses(layout(notes=notes)), 'not_an_offer')

    def test_a_line_taken_out_or_added_inside_refuses(self):
        for notes in (COND[:-1] + SIGN, COND[:2] + COND[3:] + SIGN, COND[:2] + ('  c) lain-lain.',) + COND[2:] + SIGN):
            with self.subTest(lines=len(notes)):
                self.assertEqual(self.refuses(layout(notes=notes)), 'not_an_offer')

    def test_a_withdrawal_word_outside_the_block_refuses(self):
        outside = ('Tuan/puan gagal memenuhi syarat.', 'Tawaran ini telah TERBATAL.', 'Tawaran ini DIBATALKAN.',
                   'Surat ini DIGANTIKAN dengan surat baharu.', 'Surat ini menggantikan surat terdahulu.',
                   'D I G A N T I K A N')
        for line in outside:
            with self.subTest(line=line, where='after the block'):
                self.assertEqual(self.refuses(layout(after=(line,))), 'not_an_offer')
            with self.subTest(line=line, where='after the sign-off'):
                self.assertEqual(self.refuses(layout(notes=NOTES + (line,))), 'not_an_offer')
        lay = layout().replace(INTRO[0], 'Tawaran terdahulu telah dibatalkan.')         # above the table
        self.assertEqual(self.refuses(lay), 'not_an_offer')

    def test_a_duplicated_block_refuses(self):
        for notes in (COND + COND + SIGN, COND + SIGN + COND):
            with self.subTest(lines=len(notes)):
                self.assertEqual(self.refuses(layout(notes=notes)), 'not_an_offer')

    def test_a_block_in_the_wrong_place_refuses(self):
        gap = layout(extra=('Sila bawa dokumen asal.',))                    # a line between the table and the block
        self.assertEqual(self.refuses(gap), 'not_an_offer')
        early = layout(notes=SIGN).replace(INTRO[0], '\n'.join(BASE + x for x in COND))   # above the table
        self.assertEqual(self.refuses(early), 'not_an_offer')
        late = layout(notes=SIGN + COND)                                     # after the sign-off
        self.assertEqual(self.refuses(late), 'not_an_offer')

    def test_a_letter_with_no_block_and_no_withdrawal_word_is_a_changed_template(self):
        clean = ('3. Tuan/puan dikehendaki melapor diri.', CLOSING + ' tidak melapor diri.')
        self.assertEqual(self.refuses(layout(notes=clean + SIGN)), 'template_changed')

    def test_the_measured_pin_is_a_digest_and_refuses_the_synthetic_letter(self):
        """The module ships the MEASURED pin: (line count, one sha256), never text; the synthetic block is not it."""
        self.assertEqual(len(REAL_PINS), 1)
        (count, digest), = REAL_PINS
        self.assertTrue(count > 0 and len(digest) == 64 and set(digest) <= set('0123456789abcdef'))
        self.assertFalse(REAL_PINS & SYNTHETIC_PINS)
        with mock.patch.object(pismp, 'CONDITIONS_PINS', REAL_PINS):
            self.assertEqual(pismp_letter_refusal(plain(layout()), IC), 'not_an_offer')
            self.assertIsNone(run()['locked'])

    def test_no_other_lane_is_excused(self):
        """The shared withdrawal check is untouched: the same block refuses through `letter_refusal`."""
        from apps.scholarship.offer_ums_refusal import letter_refusal
        self.assertEqual(letter_refusal(plain(layout())), 'not_an_offer')


class PismpReviewRound1Test(SimpleTestCase):
    """Review round 1: every failing input of the reviewer's notes refuses (synthetic letters only)."""

    def refuses(self, lay, reason):
        d = run(lay)
        self.assertIsNone(d['locked'])
        self.assertEqual(read_pismp(lay)[1], reason)

    def test_a_campus_that_wraps_refuses(self):
        for campus, cont in (('INSTITUT PENDIDIKAN GURU KAMPUS SULTAN', 'MIZAN'),
                             ("INSTITUT PENDIDIKAN GURU KAMPUS DATO' RAZALI", 'ISMAIL,'),
                             ('INSTITUT PENDIDIKAN GURU KAMPUS PENDIDIKAN', 'TEKNIK')):
            with self.subTest(words=len(campus.split())):
                self.refuses(layout(tab=table(campus=campus, address=(cont,) + ADDRESS)), 'address_shape')
        # a campus line so long that the first address word could not have fitted on it
        long_campus = 'INSTITUT PENDIDIKAN GURU KAMPUS ABCDEFGHIJ KLMNOPQRST UVWXYZ'
        self.refuses(layout(tab=table(campus=long_campus)), 'address_shape')
        self.assertIsNotNone(run(layout(tab=table(campus='INSTITUT PENDIDIKAN GURU KAMPUS ABCDEF')))['locked'])

    def test_free_text_must_be_the_pinned_template(self):
        cases = {
            'intro: other date': layout(intro=(INTRO[0], 'Tarikh lapor diri: 9 OGOS 2026.')),
            'intro: other campus': layout(intro=(INTRO[0], '2. Tuan/puan ditawarkan ke IPG KAMPUS LAIN.')),
            'intro: other bidang': layout(intro=(INTRO[0], 'BIDANG PENGKHUSUSAN KEDUA PENDIDIKAN SEJARAH')),
            'sign-off: other date': layout(notes=NOTES + ('Tarikh lapor diri: 15 OGOS 2026',)),
            'sign-off: other campus': layout(notes=NOTES + ('Sila lapor diri di INSTITUT PENDIDIKAN GURU KAMPUS LAIN.',)),
            'sign-off: other bidang': layout(notes=NOTES + ('Bidang: PENDIDIKAN SEJARAH',)),
            'sign-off: spaced label': layout(notes=NOTES + ('N A M A : QARIM DURAN',)),
            'letterhead changed': layout(letterhead=LETTERHEAD[:3] + ('LAMAN WEB : WWW.LAIN.EXAMPLE',)),
            'title: two AMBILAN': layout(title=(TITLE[0] + ' AMBILAN 2027',)),
            'title: PINDAAN': layout(title=(TITLE[0] + ' (PINDAAN)',)),
            'salutation changed': layout().replace(SALUTATION, 'Tuan/Puan QARIM,'),
            'mod value changed': layout(tab=table(rows=(
                ('BIDANG PENGKHUSUSAN', BIDANG), ('MOD PENGAJIAN', 'SEPARUH MASA'), ('TEMPOH PENGAJIAN', TEMPOH),
                ('AMBILAN/KELUARAN', SESSION), ('TEMPAT PENGAJIAN', CAMPUS_ROW), ('TARIKH PENDAFTARAN', REPORT)))),
            'address label changed': layout().replace(ADDRESS_LABEL, 'ALAMAT LAIN '),
        }
        for tag, lay in cases.items():
            with self.subTest(tag=tag):
                self.refuses(lay, 'template_changed')

    def test_a_line_between_the_head_rows_or_before_the_title_refuses(self):
        to_other = layout().replace(BASE + SALUTATION, head('Kepada', 'QARIM DURAN') + '\n' + BASE + SALUTATION)
        self.refuses(to_other, 'head_shape')
        self.refuses(layout(home=None), 'head_shape')

    def test_the_head_values_have_the_measured_shapes(self):
        for tag, heads in (('ruj', (('Ruj. Kami', 'IPGM.600-2/1/3 JLD.9 (12)'),) + HEADS[1:]),
                           ('offer date after report', HEADS[:1] + (('Tarikh', '09 Ogo 2026'),) + HEADS[2:]),
                           ('offer date long month', HEADS[:1] + (('Tarikh', '1 Julai 2026'),) + HEADS[2:]),
                           ('offer date not a day', HEADS[:1] + (('Tarikh', '31 Jun 2026'),) + HEADS[2:]),
                           ('offer date unknown month', HEADS[:1] + (('Tarikh', '01 Xyz 2026'),) + HEADS[2:])):
            with self.subTest(tag=tag):
                self.refuses(layout(heads=heads), 'head_shape')
        for home in ('NO. 1, JALAN CONTOH, PEKAN CONTOH, PERLIS', 'NO. 1, JALAN 2026, 02000 PEKAN CONTOH',
                     'D/A QARIM DURAN, 02000 PEKAN CONTOH', 'no. 1, jalan contoh, 02000 pekan'):
            with self.subTest(home=len(home)):
                self.refuses(layout(home=home), 'address_shape')

    def test_no_other_date_outside_the_two_date_rows(self):
        for addr in (('JALAN 9 OGOS,', '01000 KANGAR,', 'PERLIS'), ('LOT 1/8/26,', '01000 KANGAR,', 'PERLIS')):
            with self.subTest(addr=len(addr[0])):
                self.refuses(layout(tab=table(address=addr)), 'second_date')
        self.refuses(layout(home='NO. 1, JALAN MEI, 02000 PEKAN CONTOH'), 'second_date')
        # the backstop holds even where a pin would not: an intro pinned with a date in it
        intro = (INTRO[0], 'Tarikh lapor diri: 9 OGOS 2026.')
        pins = {**SYNTHETIC_TEMPLATE, 'intro': frozenset({(2, _pin_digest(intro))})}
        with mock.patch.object(pismp, 'TEMPLATE_PINS', pins):
            self.refuses(layout(intro=intro), 'second_date')
        third = plain(layout(notes=NOTES + ('Tarikh lapor diri: 15 OGOS 2026',)))
        self.assertEqual(pismp_letter_refusal(third, IC), 'second_date')
        self.assertEqual(pismp_letter_refusal(plain(layout()), IC), '')

    def test_no_other_campus_outside_the_campus_row(self):
        for line in ('INSTITUT PENDIDIKAN GURU KAMPUS LAIN', 'IPG LAIN', 'K A M P U S LAIN'):
            with self.subTest(line=line):
                self.refuses(layout(tab=table(address=(line,) + ADDRESS[1:])), 'second_campus')
        self.refuses(layout(name='ZORBEX KAMPUS QUENTARO'), 'second_campus')

    def test_a_one_word_name_is_not_read(self):
        for name in ('ALI', 'BIN', 'ALI BIN', 'ALI A/L', '@ ALI'):
            with self.subTest(name=name):
                d = run(layout(name=name))
                self.assertIsNone(d['locked'])
                self.assertEqual(d['empty_required'], ['candidate_name'])

    def test_a_specialism_with_no_distinctive_word_is_not_read(self):
        for bidang in ('PENDIDIKAN', 'PENDIDIKAN (SEKOLAH)'):
            with self.subTest(bidang=bidang):
                self.assertEqual(run(layout(tab=table(bidang=bidang)))['empty_required'], ['bidang_pengkhususan'])

    def test_a_specialism_that_says_none_is_not_read(self):
        # fork 2 (chose B): lane-local refusal until a catalogue-backed specialism list exists
        for bidang in ('TIADA', 'TIDAK BERKENAAN', 'TIDAK BERKAITAN', '-', 'N/A', 'N / A', 'TIADA (PENDIDIKAN MUZIK)'):
            with self.subTest(bidang=bidang):
                d = run(layout(tab=table(bidang=bidang)))
                self.assertIsNone(d['locked'])
                self.assertEqual(d['empty_required'], ['bidang_pengkhususan'])

    def test_the_lane_words_refuse_anywhere_outside_the_block(self):
        lines = ('Surat ini membatalkan surat terdahulu.', 'Penempatan tuan/puan dipinda.',
                 'Surat tawaran ini menggugurkan tawaran asal.', 'KEPUTUSAN RAYUAN', 'PENANGGUHAN', 'PENOLAKAN',
                 'MAKLUM BALAS', 'M A K L U M B A L A S')
        for line in lines:
            for where, lay in (('after the sign-off', layout(notes=NOTES + (line,))),
                               ('below the title', layout(intro=(line, INTRO[1]))),
                               ('above the title', layout(title=(line, *TITLE)))):
                with self.subTest(line=line, where=where):
                    self.assertIsNone(run(lay)['locked'])
                    self.assertEqual(pismp_letter_refusal(plain(lay), IC), 'not_an_offer')

    def test_the_measured_template_pins_are_digests_and_refuse_the_synthetic_letter(self):
        self.assertEqual(set(REAL_TEMPLATE), set(SYNTHETIC_TEMPLATE))
        for key, pins in REAL_TEMPLATE.items():
            with self.subTest(key=key):
                self.assertEqual(len(pins), 1)
                pin, = pins
                digest = pin[1] if isinstance(pin, tuple) else pin
                self.assertTrue(len(digest) == 64 and set(digest) <= set('0123456789abcdef'))
                self.assertFalse(pins & SYNTHETIC_TEMPLATE[key])
        with mock.patch.object(pismp, 'TEMPLATE_PINS', REAL_TEMPLATE):
            self.assertEqual(read_pismp(layout())[1], 'template_changed')
            self.assertIsNone(run()['locked'])


#: Review round 2 (M1): placeholder specialisms that locked as the specialism.
PLACEHOLDER_BIDANG = ('BELUM DITENTUKAN', 'AKAN DITENTUKAN KEMUDIAN', 'AKAN DIMAKLUMKAN', 'KOSONG', 'NONE',
                      'NOT APPLICABLE', 'TBA', 'TBC', 'XXXXX', 'SILA RUJUK LAMPIRAN', 'LIHAT LAMPIRAN A',
                      'SEPERTI DI ATAS', 'MENUNGGU KEPUTUSAN', 'DALAM PROSES', 'BIDANG PENGKHUSUSAN',
                      'IJAZAH SARJANA MUDA PERGURUAN', 'KURSUS PERSEDIAAN PROGRAM IJAZAH', 'PROGRAM PERSEDIAAN',
                      'SEKOLAH RENDAH', 'UMUM', 'PENDIDIKAN (SEKOLAH RENDAH)', 'PENDIDIKAN MATEMATIK XXXXX',
                      'PENDIDIKAN MATEMATIK -', 'PENDIDIKAN MATEMATIK (TBA)')
#: Review round 2 (S2) and the allow-list: a mixed, amended or unknown specialism.
MIXED_BIDANG = ('PENDIDIKAN MATEMATIK ATAU PENDIDIKAN SAINS', 'PENDIDIKAN SAINS (DITUKAR DARIPADA MATEMATIK)',
                'PENDIDIKAN SAINS (PINDAAN)', 'PENDIDIKAN SAINS GUGUR', 'PENDIDIKAN SAINS DIBATALKAN',
                'PENDIDIKAN MATEMATIK, PENDIDIKAN SAINS', 'PENDIDIKAN MATEMATIK (MAJOR) SAINS (MINOR)',
                'PENDIDIKAN MATEMATIK (ELEKTIF SAINS)', 'PENDIDIKAN BAHASA PUNJABI', 'PENDIDIKAN SAINS DITARIK BALIK',
                'PENDIDIKAN KHAS (MASALAH PENDENGARAN DAN MASALAH PENGLIHATAN)', 'PENDIDIKAN SAINS (KAMPUS LAIN)')
#: Review round 2 (M1): placeholder campuses after INSTITUT PENDIDIKAN GURU.
PLACEHOLDER_CAMPUS = ('KAMPUS TIADA', 'KAMPUS TIDAK BERKENAAN', 'KAMPUS BELUM DITETAPKAN', 'KAMPUS SEPERTI DI LAMPIRAN',
                      'KAMPUS KAMPUS', 'KAMPUS AKAN DIMAKLUMKAN', 'KAMPUS -', 'KAMPUS X', 'KAMPUS XXXXX',
                      'KAMPUS MALAYSIA', 'KAMPUS PENDIDIKAN', 'KAMPUS', 'KAMPUS CONTOH TBA', 'KAMPUS IPG CONTOH')
#: The two S1 inputs: a campus name that wraps onto the first address line, the postcode on the second line, as the
#: real letters print it (3 of 3: the first address line has no digit and no street word, so no shape tells them
#: apart). They locked as a shorter campus until the closed IPG campus list (TD-841 (1), 2 Dec).
WRAPPED_CAMPUS = (('INSTITUT PENDIDIKAN GURU KAMPUS TUANKU', ('BAINUN', '14000 BUKIT MERTAJAM,', 'PULAU PINANG')),
                  ("INSTITUT PENDIDIKAN GURU KAMPUS DATO' RAZALI", ('ISMAIL', '21030 KUALA NERUS,', 'TERENGGANU')))


class PismpReviewRound2Test(SimpleTestCase):
    """Review round 2: the specialism is a closed allow-list naming one subject, the none-words refuse a specialism
    and a campus name (synthetic letters only)."""

    def empty(self, field, **kw):
        d = run(layout(tab=table(**kw)), campuses=with_campus(kw))
        self.assertIsNone(d['locked'])
        self.assertEqual(d['empty_required'], [field])

    def test_a_placeholder_specialism_is_not_read(self):
        for bidang in PLACEHOLDER_BIDANG:
            with self.subTest(bidang=bidang):
                self.empty('bidang_pengkhususan', bidang=bidang)

    def test_a_mixed_amended_or_unknown_specialism_is_not_read(self):
        for bidang in MIXED_BIDANG:
            with self.subTest(bidang=bidang):
                self.empty('bidang_pengkhususan', bidang=bidang)

    def test_a_known_specialism_reads(self):
        for bidang in ('PENDIDIKAN MATEMATIK (SEKOLAH RENDAH)', 'PENGAJARAN BAHASA INGGERIS SEBAGAI BAHASA KEDUA (TESL)',
                       'PENDIDIKAN KHAS (MASALAH PENDENGARAN)', 'PENDIDIKAN AWAL KANAK-KANAK',
                       'REKA BENTUK DAN TEKNOLOGI (SEKOLAH RENDAH)', 'PENDIDIKAN BAHASA TAMIL (SJKT)',
                       'BIMBINGAN DAN KAUNSELING', 'PENDIDIKAN ISLAM (SEKOLAH RENDAH)', 'PENDIDIKAN SENI VISUAL'):
            with self.subTest(bidang=bidang):
                d = run(layout(tab=table(bidang=bidang)))
                self.assertIsNotNone(d['locked'], why(d))
                self.assertEqual(d['locked']['bidang_pengkhususan'], bidang)

    def test_the_catalogue_names_read_but_an_elektif(self):
        """The vocabulary is built from the catalogue's PISMP rows: every name reads but an ELEKTIF (a second
        subject), which refuses (review round 3: still 66 of 73 under the half-phrase rule)."""
        names = pismp_catalogue_names()
        self.assertEqual(len(names), 73)
        for name in names:
            with self.subTest(k=names.index(name)):
                self.assertEqual(pismp._bidang_ok(name), 'ELEKTIF' not in name)
        self.assertEqual(sum(pismp._bidang_ok(n) for n in names), 66)

    def test_a_placeholder_campus_is_not_read(self):
        for campus in PLACEHOLDER_CAMPUS:
            with self.subTest(campus=campus):
                self.empty('campus', campus='INSTITUT PENDIDIKAN GURU ' + campus)

    def test_a_real_campus_shape_reads(self):
        for campus in ('KAMPUS PENDIDIKAN TEKNIK', "KAMPUS DATO' RAZALI ISMAIL", 'KAMPUS BAHASA MELAYU',
                       'KAMPUS ILMU KHAS', 'KAMPUS TUN HUSSEIN ONN'):
            with self.subTest(campus=campus):
                d = run(layout(tab=table(campus='INSTITUT PENDIDIKAN GURU ' + campus)))
                self.assertIsNotNone(d['locked'], why(d))
                self.assertEqual(d['locked']['campus'], campus)

    def test_a_wrapped_campus_no_longer_reads_short(self):
        """The old known gap, flipped (TD-841 (1)): a wrapped campus is the leading words of a listed campus, no
        listed campus itself, so the campus does not lock (the AI reads the letter)."""
        for k, (campus, address) in enumerate(WRAPPED_CAMPUS):
            with self.subTest(k=k):
                d = run(layout(tab=table(campus=campus, address=address)))
                self.assertIsNone(d['locked'])
                self.assertEqual((why(d), d['fields']['campus']), ('empty:campus', ''))


def pismp_catalogue_names():
    """The catalogue's PISMP course names (`courses.json`, 50PD*), upper-cased, spaces squeezed."""
    import json
    import os
    path = os.path.join(os.path.dirname(offer_parse.__file__), '..', 'courses', 'fixtures', 'courses.json')
    with open(path, encoding='utf-8') as fh:
        return [' '.join(x['fields']['course'].upper().split()) for x in json.load(fh)
                if str(x['pk']).startswith('50PD')]


#: Review round 3 (should-fix 1): a second subject named by half a phrase (synthetic).
HALF_PHRASE_BIDANG = ('PENDIDIKAN BAHASA TAMIL DAN CINA', 'PENDIDIKAN BAHASA MELAYU DAN INGGERIS',
                      'PENDIDIKAN ISLAM DAN ARAB', 'PENDIDIKAN KHAS (MASALAH PENDENGARAN DAN PENGLIHATAN)',
                      'PENDIDIKAN MATEMATIK DAN SENI', 'PENDIDIKAN MUZIK DAN SENI', 'TESL DAN MELAYU',
                      'PENDIDIKAN MATEMATIK DAN REKA BENTUK', 'BAHASA MELAYU (INGGERIS)', 'PENDIDIKAN AWAL MATEMATIK',
                      'PENDIDIKAN KHAS MASALAH', 'KANAK KANAK', 'PENDIDIKAN SEJARAH DAN KAUNSELING',
                      'PENDIDIKAN SAINS (BAHASA IBAN DAN TAMIL)')
#: OCR-19 owed (2): a subject the catalogue has no PISMP course for (synthetic).
NOT_IN_CATALOGUE = ('SAINS KOMPUTER', 'PENDIDIKAN MORAL', 'PENDIDIKAN KESIHATAN', 'PENDIDIKAN KHAS', 'PRASEKOLAH',
                    'KAJIAN SOSIAL', 'GEOGRAFI', 'PENDIDIKAN JASMANI DAN KESIHATAN', 'PENDIDIKAN MATEMATIK DAN MORAL')


class PismpOwedItemsTest(SimpleTestCase):
    """The OCR-19 owed items that need no owner input: the subject list closed to the catalogue, the half-phrase
    second subject (review round 3), DAN in a campus name (review round 3)."""

    def empty(self, field, **kw):
        d = run(layout(tab=table(**kw)), campuses=with_campus(kw))
        self.assertIsNone(d['locked'])
        self.assertEqual(d['empty_required'], [field])

    def test_the_subject_list_is_the_catalogues(self):
        """Fails when the catalogue moves: a new PISMP subject (its name stops reading, above) or a dropped one."""
        names = [n for n in pismp_catalogue_names() if 'ELEKTIF' not in n]
        derived = set().union(*(pismp.bidang_subjects(n) or () for n in names))
        self.assertEqual(set(pismp._SUBJECTS.values()), derived)
        self.assertEqual(len(derived), 19)

    def test_a_subject_outside_the_catalogue_is_not_read(self):
        for bidang in NOT_IN_CATALOGUE:
            with self.subTest(bidang=bidang):
                self.assertFalse(pismp._bidang_ok(bidang))
                self.empty('bidang_pengkhususan', bidang=bidang)

    def test_a_second_subject_by_half_a_phrase_is_not_read(self):
        for bidang in HALF_PHRASE_BIDANG:
            with self.subTest(bidang=bidang):
                self.assertIsNone(pismp.bidang_subjects(bidang))
                self.empty('bidang_pengkhususan', bidang=bidang)

    def test_a_filler_outside_a_phrase_still_reads(self):
        for bidang, subject in (('PENGAJARAN BAHASA INGGERIS SEBAGAI BAHASA KEDUA', 'BAHASA INGGERIS'),
                                ('PENDIDIKAN BAHASA CINA (SJKC)', 'BAHASA CINA'),
                                ('PENDIDIKAN KHAS MASALAH PEMBELAJARAN', 'MASALAH PEMBELAJARAN'),
                                ('PENDIDIKAN SAINS SEKOLAH RENDAH', 'SAINS')):
            with self.subTest(bidang=bidang):
                self.assertEqual(pismp.bidang_subjects(bidang), {subject})
                self.assertEqual(run(layout(tab=table(bidang=bidang)))['locked']['bidang_pengkhususan'], bidang)

    def test_a_campus_with_dan_is_not_read(self):
        for campus in ('KAMPUS PERLIS DAN KEDAH', 'KAMPUS ILMU DAN KHAS', 'KAMPUS TUN DAN'):
            with self.subTest(campus=campus):
                self.empty('campus', campus='INSTITUT PENDIDIKAN GURU ' + campus)


#: The 2.9.0 rule, copied (review round 1 of the owed build): its subjects, fillers and reader, no filler check.
#: Written out in full (review round 2 nit), so a later change to `pismp._SUBJECTS` cannot move the baseline.
OLD_SUBJECTS = {
    'MATEMATIK': 'MATEMATIK', 'SAINS': 'SAINS', 'SAINS KOMPUTER': 'SAINS KOMPUTER', 'BAHASA MELAYU': 'BAHASA MELAYU',
    'BAHASA INGGERIS': 'BAHASA INGGERIS', 'TESL': 'BAHASA INGGERIS', 'BAHASA TAMIL': 'BAHASA TAMIL',
    'BAHASA CINA': 'BAHASA CINA', 'BAHASA ARAB': 'BAHASA ARAB', 'PENDIDIKAN ISLAM': 'PENDIDIKAN ISLAM',
    'PENDIDIKAN MORAL': 'PENDIDIKAN MORAL', 'PENDIDIKAN JASMANI': 'PENDIDIKAN JASMANI',
    'PENDIDIKAN KESIHATAN': 'PENDIDIKAN KESIHATAN', 'MUZIK': 'MUZIK', 'SENI VISUAL': 'SENI VISUAL',
    'PENDIDIKAN KHAS': 'PENDIDIKAN KHAS', 'PRASEKOLAH': 'PRASEKOLAH', 'SEJARAH': 'SEJARAH',
    'REKA BENTUK DAN TEKNOLOGI': 'REKA BENTUK DAN TEKNOLOGI', 'BIMBINGAN DAN KAUNSELING': 'BIMBINGAN DAN KAUNSELING',
    'KAJIAN SOSIAL': 'KAJIAN SOSIAL', 'GEOGRAFI': 'GEOGRAFI', 'BAHASA IBAN': 'BAHASA IBAN',
    'PENDIDIKAN AWAL KANAK KANAK': 'PENDIDIKAN AWAL KANAK KANAK',
    **{f'{k}MASALAH {m}': f'MASALAH {m}' for k in ('', 'PENDIDIKAN KHAS ')
       for m in ('PEMBELAJARAN', 'PENDENGARAN', 'PENGLIHATAN')},
}
OLD_FILLER = frozenset({'PENDIDIKAN', 'PENGAJARAN', 'SEKOLAH', 'RENDAH', 'MENENGAH', 'DAN', 'SEBAGAI', 'BAHASA',
                        'KEDUA', 'KEBANGSAAN', 'JENIS', 'SK', 'SJK', 'SJKC', 'SJKT', 'C', 'T', 'KHAS'})
OLD_WORDS = OLD_FILLER | {w for phrase in OLD_SUBJECTS for w in phrase.split()}


def old_subjects(value):
    """`bidang_subjects` as 2.9.0 had it."""
    import re
    words = re.findall(r'[A-Z]+', value.upper())
    if any(w not in OLD_WORDS for w in words):
        return None
    longest, found, k = max(len(p.split()) for p in OLD_SUBJECTS), set(), 0
    while k < len(words):
        n = next((n for n in range(longest, 0, -1) if ' '.join(words[k:k + n]) in OLD_SUBJECTS), 0)
        if n:
            found.add(OLD_SUBJECTS[' '.join(words[k:k + n])])
        k += n or 1
    return found


#: Review round 1 of the owed build (MUST): KHAS beside a subject, a second subject by BAHASA KEBANGSAAN or BAHASA
#: KEDUA, a context word out of its context (synthetic). None may lock.
OWED_R1_BIDANG = ('PENDIDIKAN KHAS MATEMATIK', 'PENDIDIKAN MATEMATIK DAN PENDIDIKAN KHAS', 'PENDIDIKAN KHAS (SAINS)',
                  'PENDIDIKAN KHAS DAN BAHASA MELAYU', 'PENDIDIKAN MATEMATIK DAN BAHASA KEBANGSAAN',
                  'PENDIDIKAN SAINS DAN BAHASA KEDUA', 'PENDIDIKAN MATEMATIK DAN BAHASA', 'PENDIDIKAN SAINS KEDUA',
                  'PENDIDIKAN SAINS KEBANGSAAN', 'PENDIDIKAN SAINS MENENGAH DAN KEBANGSAAN')
OWED_R1_CAMPUS = ('KAMPUS PERLIS AND KEDAH', 'KAMPUS PERLIS SERTA KEDAH', 'KAMPUS PERLIS DENGAN KEDAH',
                  'KAMPUS ILMU SERTA KHAS', 'KAMPUS TUN DENGAN')


class PismpOwedReviewRound1Test(SimpleTestCase):
    """Review round 1 of the owed build: 2.10.0 refuses more only, against 2.9.0 (synthetic values only)."""

    def empty(self, field, **kw):
        d = run(layout(tab=table(**kw)), campuses=with_campus(kw))
        self.assertIsNone(d['locked'])
        self.assertEqual(d['empty_required'], [field])

    def test_khas_or_a_half_phrase_second_subject_is_not_read(self):
        for bidang in OWED_R1_BIDANG:
            with self.subTest(bidang=bidang):
                self.assertIsNone(pismp.bidang_subjects(bidang))
                self.empty('bidang_pengkhususan', bidang=bidang)

    def test_khas_beside_any_subject_never_locks(self):
        """KHAS beside any subject that is not a special-education one (MASALAH ...: "PENDIDIKAN KHAS MASALAH
        PEMBELAJARAN" is the catalogue name and reads)."""
        for phrase in sorted(p for p, s in pismp._SUBJECTS.items() if not s.startswith('MASALAH')):
            for bidang in (f'PENDIDIKAN KHAS {phrase}', f'PENDIDIKAN KHAS ({phrase})', f'{phrase} DAN PENDIDIKAN KHAS',
                           f'PENDIDIKAN KHAS DAN {phrase}', f'PENDIDIKAN {phrase} PENDIDIKAN KHAS'):
                with self.subTest(bidang=bidang):
                    self.assertFalse(pismp._bidang_ok(bidang))

    def test_the_context_fillers_still_read_in_context(self):
        for bidang, subject in (('PENGAJARAN BAHASA INGGERIS SEBAGAI BAHASA KEDUA (TESL)', 'BAHASA INGGERIS'),
                                ('PENGAJARAN BAHASA INGGERIS SEBAGAI BAHASA', 'BAHASA INGGERIS'),
                                ('PENDIDIKAN SAINS (SEKOLAH JENIS KEBANGSAAN)', 'SAINS'),
                                ('PENDIDIKAN MATEMATIK SEKOLAH KEBANGSAAN', 'MATEMATIK'),
                                ('PENDIDIKAN SAINS (SEKOLAH MENENGAH)', 'SAINS'),
                                ('PENDIDIKAN MATEMATIK PENDIDIKAN MENENGAH', 'MATEMATIK')):
            with self.subTest(bidang=bidang):
                self.assertEqual(pismp.bidang_subjects(bidang), {subject})
                self.assertTrue(pismp._bidang_ok(bidang))

    def test_every_short_value_refused_at_2_9_0_still_refuses(self):
        """Every 1 to 3 word value over the old and new vocabulary: 2.10.0 names one subject only where 2.9.0 named
        one subject, so a value that refused at 2.9.0 never locks now (the other `_bidang_ok` checks are unchanged)."""
        import itertools
        vocab = sorted(OLD_WORDS | pismp._BIDANG_WORDS)
        flips = [' '.join(c) for size in (1, 2, 3) for c in itertools.product(vocab, repeat=size)
                 if len(pismp.bidang_subjects(' '.join(c)) or ()) == 1 and len(old_subjects(' '.join(c)) or ()) != 1]
        self.assertEqual(flips, [])

    def test_a_seeded_sample_of_longer_values_refused_at_2_9_0_still_refuses(self):
        """Review round 2 nit: the special-education phrases are 4 words, so also sample 4 to 8 word values
        (seeded, so a failure repeats)."""
        import random
        rng, vocab = random.Random(19), sorted(OLD_WORDS | pismp._BIDANG_WORDS)
        values = (' '.join(rng.choice(vocab) for _ in range(rng.randint(4, 8))) for _ in range(20000))
        flips = [v for v in values
                 if len(pismp.bidang_subjects(v) or ()) == 1 and len(old_subjects(v) or ()) != 1]
        self.assertEqual(flips, [])

    def test_every_catalogue_name_reads_as_it_did(self):
        for k, name in enumerate(pismp_catalogue_names()):
            with self.subTest(k=k):
                self.assertEqual(pismp.bidang_subjects(name), None if 'ELEKTIF' in name else old_subjects(name))

    def test_a_campus_with_a_joining_word_is_not_read(self):
        for campus in OWED_R1_CAMPUS:
            with self.subTest(campus=campus):
                self.assertFalse(pismp._campus_ok(campus))
                self.empty('campus', campus='INSTITUT PENDIDIKAN GURU ' + campus)
        self.assertFalse(pismp._campus_ok('KAMPUS PERLIS & KEDAH'))   # `_CAMPUS` cannot hold "&"; refused anyway


class PismpInkAndLaneTest(SimpleTestCase):
    def test_ink_targets_cover_every_printed_value(self):
        lock = run()['locked']
        phrases, values = pismp_ink_targets(lock, layout())
        self.assertEqual([lab for lab, _ in phrases], [f'p{k}' for k in range(1, 13)])
        got = dict(values)
        self.assertEqual((got['v:nric'], got['v:date'], got['v:intake'], got['v:campus']),
                         (IC, REPORT, 'AMBILAN 2026', CAMPUS_ROW))
        self.assertEqual((got['v:name'], got['v:bidang']), (NAME, BIDANG))
        self.assertEqual(set(INK_LABELS) | set(NOT_PRINTED), set(lock) - {'_family', 'rules_lane',
                                                                            '_offer_parser_version'})
        self.assertEqual(INK_OPTIONAL, ())

    def test_not_inked_dispatches_to_pismp(self):
        with mock.patch('apps.scholarship.pdf_ink.page1_ink', return_value=object()), \
                mock.patch('apps.scholarship.pdf_ink.ink_missing', return_value=[]) as ink:
            self.assertEqual(offer_exact._not_inked({'fields': run()['locked']}, b'', layout(), LANE), [])
            self.assertEqual(ink.call_args.kwargs['lane'], LANE)

    def test_the_labelled_ic_must_be_the_profile_ic(self):
        self.assertNotIn(LANE, offer_exact.ISSUER_PRINTS_NO_IC)
        lay = layout()
        p1 = plain(lay)
        with mock.patch.object(offer_exact, 'ipg_campus_names', return_value=CAMPUSES):
            ex = offer_exact.exact_read(p1, from_text_layer=True, page1_layer=p1, page1_layout=lay, page_texts=[p1],
                                        profile_nric=IC)
            self.assertEqual((ex['rules_lane'], ex['fields']['candidate_nric']), (LANE, IC))
            why_ = {}
            self.assertIsNone(offer_exact.exact_read(p1, from_text_layer=True, page1_layer=p1, page1_layout=lay,
                                                     page_texts=[p1], profile_nric='000101-11-1111', why=why_))
            self.assertEqual(why_.get('lane'), LANE)

    def _offer_read(self, why_=None):
        lay = layout()
        p1 = plain(lay)
        with mock.patch.object(offer_exact, 'pdf_layers', return_value=(p1, p1)), \
                mock.patch('apps.scholarship.pdf_rules_pages.pdf_page1_layout', return_value=lay), \
                mock.patch('apps.scholarship.pdf_rules_pages.pdf_rules_page_texts', return_value=[p1]), \
                mock.patch.object(offer_exact, '_not_inked', return_value=[]), \
                mock.patch.object(offer_exact, 'ipg_campus_names', return_value=CAMPUSES):
            return offer_exact.exact_offer_read(p1, image=b'%PDF', content_type='application/pdf',
                                                profile_nric=IC, why=why_)

    @override_settings(OCR_FIRST_LANES=[])
    def test_the_lane_is_off_by_default(self):
        why_ = {}
        self.assertIsNone(self._offer_read(why_))
        self.assertEqual(why_, {'lane': LANE, 'reason': 'lane_off'})

    @override_settings(OCR_FIRST_LANES=[LANE])
    def test_the_lane_reads_when_on(self):
        ex = self._offer_read()
        self.assertEqual((ex['rules_lane'], ex['fields']['candidate_name']), (LANE, NAME))


def campus_letter(campus):
    return layout(tab=table(campus='INSTITUT PENDIDIKAN GURU ' + campus))


class PismpCampusListTest(SimpleTestCase):
    """TD-841 (1): the campus locks only as exactly ONE campus of the closed IPG list the caller passes in; else the
    campus does not lock (``empty:campus``: the AI reads the letter; never a refusal of the document)."""

    def no_campus(self, lay, campuses=CAMPUSES):
        d = run(lay, campuses=campuses)
        self.assertIsNone(d['locked'])
        self.assertEqual(why(d), 'empty:campus')

    def test_an_exact_match_locks(self):
        for campus in ('KAMPUS PERLIS', 'KAMPUS SULTAN ABDUL HALIM', 'KAMPUS TUN ABDUL RAZAK', 'KAMPUS KENT'):
            with self.subTest(campus=campus):
                d = run(campus_letter(campus))
                self.assertIsNotNone(d['locked'], why(d))
                self.assertEqual(d['locked']['campus'], campus)
        spaced = ('Institut  Pendidikan Guru   Kampus Contoh',)          # one-spaced and upper-cased, both sides
        self.assertEqual(run(campuses=spaced)['locked']['campus'], 'KAMPUS CONTOH')

    def test_a_wrapped_or_short_campus_does_not_lock(self):
        for campus, address in WRAPPED_CAMPUS:
            with self.subTest(words=len(campus.split())):
                self.no_campus(layout(tab=table(campus=campus, address=address)))
        for campus in ('KAMPUS TUN', 'KAMPUS SULTAN', 'KAMPUS BAHASA', 'KAMPUS PERLIS KEDAH'):
            with self.subTest(campus=campus):
                self.no_campus(campus_letter(campus))

    def test_a_hyphen_pair_does_not_lock(self):
        for campus in ('KAMPUS PERLIS-KEDAH', 'KAMPUS GAYA-KENINGAU', 'KAMPUS RAJANG-SARAWAK'):
            with self.subTest(campus=campus):
                self.assertTrue(pismp._campus_ok(campus))               # the shape alone would read it
                self.no_campus(campus_letter(campus))

    def test_a_name_two_rows_share_does_not_lock(self):
        self.no_campus(layout(), CAMPUSES + ('INSTITUT PENDIDIKAN GURU KAMPUS CONTOH',))
        self.no_campus(layout(), CAMPUSES + ('Institut Pendidikan Guru  Kampus  contoh',))
        # the leading words of a longer listed campus: a wrap, never a campus of its own
        self.no_campus(layout(), ('Institut Pendidikan Guru Kampus Contoh', 'Institut Pendidikan Guru Kampus Contoh Baru'))

    def test_an_empty_list_never_locks(self):
        for campuses in ((), None, [], ('',)):
            with self.subTest(campuses=campuses):
                self.no_campus(layout(), campuses)
        self.assertEqual(read_pismp(layout(), ())[1], 'empty:campus')
        self.assertFalse(pismp._campus_listed('', ('',)))
        # a caller that passes no list (`parse_govt_offer`, an old caller) locks no campus
        p1 = plain(layout())
        self.assertIsNone(offer_parse.diagnose(p1, p1, layout(), [p1])['locked'])

    def test_exact_read_reads_the_list_for_a_pismp_text_layer_only(self):
        lay = layout()
        p1 = plain(lay)
        with mock.patch.object(offer_exact, 'ipg_campus_names', return_value=CAMPUSES) as names:
            ex = offer_exact.exact_read(p1, from_text_layer=True, page1_layer=p1, page1_layout=lay, page_texts=[p1],
                                        profile_nric=IC)
            self.assertEqual(ex['fields']['campus'], 'KAMPUS CONTOH')
            self.assertEqual(names.call_count, 1)
            offer_exact.exact_read(p1, from_text_layer=False, profile_nric=IC)        # not a text layer: no read
            offer_exact.exact_read('SURAT TAWARAN LAIN', from_text_layer=True, page1_layer='x', page1_layout='x')
            self.assertEqual(names.call_count, 1)
        why_ = {}
        with mock.patch.object(offer_exact, 'ipg_campus_names', return_value=()):     # an empty or unread table
            self.assertIsNone(offer_exact.exact_read(p1, from_text_layer=True, page1_layer=p1, page1_layout=lay,
                                                     page_texts=[p1], profile_nric=IC, why=why_))
        self.assertEqual(why_, {'lane': LANE, 'reason': 'read_empty:campus'})

    def test_a_failed_table_read_locks_no_campus(self):
        with mock.patch('apps.courses.models.Institution.objects') as objects, \
                self.assertLogs('apps.scholarship.offer_exact', level='ERROR'):
            objects.filter.side_effect = RuntimeError('database down')
            self.assertEqual(offer_exact.ipg_campus_names(), ())


class IpgCampusNamesTest(TestCase):
    """`offer_exact.ipg_campus_names` reads the catalogue's IPG-* Institution rows at run time (TD-841 (1))."""

    def test_reads_the_ipg_rows_only(self):
        from apps.courses.models import Institution
        for k, name in enumerate(CAMPUSES[:3], start=1):
            Institution.objects.create(institution_id=f'IPG-{k:03d}', institution_name=name, type='IPG',
                                       state='Contoh')
        Institution.objects.create(institution_id='UA-001', institution_name='Universiti Contoh', type='IPTA',
                                   state='Contoh')
        self.assertEqual(sorted(offer_exact.ipg_campus_names()), sorted(CAMPUSES[:3]))

    def test_an_empty_table_gives_no_list(self):
        self.assertEqual(offer_exact.ipg_campus_names(), ())
