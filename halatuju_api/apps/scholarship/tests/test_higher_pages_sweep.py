"""The safe rule of `vision/higher_pages.py` as ONE invariant over generated files, not over examples:

* no flag  = the stored CGPA is the latest cumulative one the student's document prints;
* a flag   = the stored CGPA and label are page 1's own read, which is what the app stored before this module.

Each case is a made-up document first (whose pages, which semesters, which figures), and only then what the AI
says of it, with the things that go wrong: a label or a value that cannot be used, an unreadable name, pages of
somebody else, pages out of order, a missing answer. The truth comes from the document, never from the code.

NOT generated, because nothing on the paper or in the answer can show it (each is a known limit): pages out of
order that print no semester, session or page number at all, or that stand among the pages of a long file that
are not shown; another person's page that prints nothing at all of
its own; a figure, or a whole clue, misread as another perfectly good one; a figure the AI says is not there.
Gemini is never called and every value is invented."""
import itertools
import random
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship.vision import higher_pages as hp

ME, MY_IC, MY_NO = 'ZORBEX A/L QUENTARO', '000000-00-0001', 'T0001'
POLY, COURSE = 'POLITEKNIK REKAAN', 'DIPLOMA UJIAN AWAM'
TITLE = 'TRANSKRIP AKADEMIK'

CUMULATIVE = ('CGPA', 'PNGK', 'PNGK KESELURUHAN', 'CUMULATIVE GPA', 'PURATA NILAI GRED KUMULATIF (PNGK)', 'HPNM', 'cgpa :',
              'HIMPUNAN PURATA NILAIAN MATA', 'C.G.P.A.', 'P. N. G. K', 'CUM. GPA', 'ACCUMULATED GPA', 'CPA',
              'CUMULATIVE GRADE POINT AVERAGE (CGPA)', 'PNGK / CGPA', 'CGPA TERKINI', 'FINAL CGPA')
#: Labels that do name the student's figure, but not clearly enough: they may be flagged, never dropped in silence.
MAYBE = ('', 'JUMLAH', 'FINAL GPA', 'GPA (ALL SEMESTERS)', 'CGPA (TOTAL CREDIT HOURS 90)', 'PNGK / JAM KREDIT', 'CGPA*', 'C6PA',
         'OVERALL', 'NILAI', 'JAM KREDIT', 'PNGK SEMESTER 5', 'ПNGK')
#: Labels of some other figure: (label, the value printed beside it).
NOT_MINE = tuple((label, value) for value, labels in (
    ('4.00', ('MAXIMUM CGPA', 'CGPA SCALE', 'SKALA PNGK', 'PNGK MAKSIMUM')),
    ('2.00', ('MIN CGPA', 'MIN. PNGK', 'CGPA FOR GRADUATION', 'CGPA DIPERLUKAN', 'PNGK KELAYAKAN', 'PNGK SEMESTER LEPAS',
              'TARGET CGPA', 'SYARAT PNGK', 'PNGK LULUS', 'CGPA TO PASS', 'PNGK BAGI PENGANUGERAHAN')),
    ('3.75', ("DEAN'S LIST CGPA", 'CLASS AVERAGE CGPA', 'PURATA PNGK KOHORT', 'CGPA PREVIOUS', 'PNGK TERDAHULU',
              'PREDICTED CGPA', 'CGPA OF BATCH', 'HIGHEST CGPA', 'PNGK TERTINGGI', 'PNGK SPM'))) for label in labels)
ONE_SEMESTER = ('GPA', 'PNG', 'PNM', 'PURATA NILAIAN MATA', 'GPA SEMESTER 5', 'PNG SEMASA')

#: How a value may come back. A plain one is the figure itself; a spoiled one may only be flagged.
PLAIN = ('{v}', ' {v} ', '{v}/4.00', '{v} / 4.00')
SPOILED = ('{d}', '{o}', '{v}*', '{v} (KEPUJIAN)', 'CGPA {v}', '{s}', '{v}/4.000', '{v} 3.99', '{v};', '-{v}', '{v}%', '{w}', '')


def spoil(form, v):
    return form.format(v=v, d=v.replace('.', ''), o=v[:-1] + 'O', s=v.replace('.', ' .'), w=v[0])


#: Where a page says it stands, for the true semester k = 1, 2, 3 …: (semester, session, printed page).
CLUES = {
    'number': lambda k: (f'SEMESTER {k}', '', ''),
    'roman': lambda k: ('SEMESTER ' + 'I II III IV V VI'.split()[k - 1], '', ''),
    'malay': lambda k: ('SEMESTER ' + 'PERTAMA KEDUA KETIGA KEEMPAT KELIMA KEENAM'.split()[k - 1], '', ''),
    'study year': lambda k: (f'SEMESTER {(k - 1) % 2 + 1} TAHUN {(k + 1) // 2}', '', ''),
    'session': lambda k: ('', f'{(k - 1) % 2 + 1} {2029 + (k + 1) // 2}/{2030 + (k + 1) // 2}', ''),
    'month': lambda k: ('', f"{('JUN', 'DISEMBER')[(k - 1) % 2]} {2029 + (k + 1) // 2}", ''),
    'both': lambda k: (f'SEMESTER {(k - 1) % 2 + 1}', f'SESI {2029 + (k + 1) // 2}/{2030 + (k + 1) // 2}', ''),
    'page': lambda k: ('', '', f'Page {k} of 6'),
}
UNREADABLE = ('SEMESTER lV', 'SEMESTER ?', 'S3M 4', 'SEMESTER 45', 'SEMESTER 4 5')
UNKNOWN = object()      # a figure is printed, but the answer does not give it


def entry(number, **over):
    return {'page': str(number), 'page_kind': 'results', 'title': '', 'institution': '', 'programme': '', 'student_name': '',
            'student_name_state': 'not_printed', 'nric': '', 'student_no': '', 'signatory_name': '', 'printed_page': '',
            'cgpa': '', 'cgpa_label': '', 'cgpa_state': 'not_printed', 'semester': '', 'session': '', **over}


class Sweep:
    """Runs `add_later_pages` with the file, the images and the AI replaced; one set of patches for all cases."""

    def __enter__(self):
        self.seam, self.count = mock.Mock(), mock.Mock()
        self.patches = [mock.patch('apps.scholarship.vision._call_gemini_json', self.seam), mock.patch('time.sleep'),
                        mock.patch('apps.scholarship.vision._is_pdf', return_value=True),
                        mock.patch('apps.scholarship.pdf_pages.pdf_page_count', self.count),
                        mock.patch.object(hp, '_page_pngs', lambda data, pages, in_file: [b'png'] * len(pages))]
        for p in self.patches:
            p.start()
        self.cases = self.flagged = 0
        self.wrong = []
        return self

    def __exit__(self, *_):
        for p in self.patches:
            p.stop()

    def case(self, first, entries, truth, *, in_file=0, plain=False, profile_ic=''):
        """``first`` = page 1's own read (cgpa, label); ``truth`` = the figure the document proves, '' for none.
        ``plain`` = a clean, ordinary document: it must be stored with no flag. ``profile_ic`` = the verified IC."""
        self.count.return_value = in_file or len(entries)
        answer = entries if isinstance(entries, dict) else {'pages': [e for e in entries if e], '_model': 'test'}
        self.seam.return_value = answer
        fields = {'candidate_name': ME, 'exam': TITLE, 'institution': '', 'cgpa': first[0], 'cgpa_label': first[1], 'results': [{}]}
        out = hp.add_later_pages({'fields': fields, 'warnings': [], 'error': ''}, b'pdf', 'application/pdf',
                                 profile_ic=profile_ic)
        got = out['fields']['cgpa'], out['fields']['cgpa_label']
        flag = bool({hp.NOT_LATEST_NOTE, hp.LEFT_EMPTY_NOTE} & set(out['warnings']))
        self.cases += 1
        self.flagged += flag
        right = got == first if flag else truth is not UNKNOWN and (
            got[0] == truth if not truth or not got[0] else float(got[0].split('/')[0]) == float(truth))
        if not right or (plain and flag):
            self.wrong.append((first, entries, got, flag, 'unknown' if truth is UNKNOWN else truth))


class _Drawn:
    """A case out of this test's quarter of the seeded stream: it was drawn (so the stream stays in step) and not run."""

    @staticmethod
    def case(*_args, **_kwargs):
        pass


class TheInvariant(SimpleTestCase):
    def finish(self, sweep, at_least):
        self.assertGreaterEqual(sweep.cases, at_least)
        self.assertGreater(sweep.flagged, 0)
        self.assertLess(sweep.flagged, sweep.cases)
        shown = '\n'.join(str([first, [{k: v for k, v in (e or {}).items() if v} for e in pages], *rest])
                          for first, pages, *rest in sweep.wrong[:3] if isinstance(pages, list))
        self.assertEqual(len(sweep.wrong), 0, f'{len(sweep.wrong)} of {sweep.cases} cases break the invariant:\n{shown}')

    def test_every_label_with_every_value(self):
        """Labels x value forms x what page 1 gave x where the figure stands."""
        labels = ([(la, 'mine') for la in CUMULATIVE] + [(la, 'maybe') for la in MAYBE]
                  + [(la, v) for la, v in NOT_MINE] + [(la, 'semester') for la in ONE_SEMESTER])
        with Sweep() as sweep:
            for (label, means), form, page_1, state, shape in itertools.product(
                    labels, PLAIN + SPOILED, ('3.55', '3.10', ''), ('read', 'not_legible'), ('last', 'then silent', 'page 1')):
                value = '3.10' if means in ('mine', 'maybe') else '3.39' if means == 'semester' else means
                printed = dict(cgpa=spoil(form, value), cgpa_label=label, cgpa_state=state)
                good = form in PLAIN and state == 'read'
                first = (page_1, 'PNGK' if page_1 else '')
                head = entry(1, student_name=ME, student_name_state='read', cgpa=page_1, cgpa_label=first[1],
                             cgpa_state='read' if page_1 else 'not_printed')
                if shape == 'page 1':           # the second reading of page 1 gives it; the first read is `first`
                    if not page_1 or means not in ('mine', 'maybe'):
                        continue
                    entries, truth = [entry(1, student_name=ME, student_name_state='read', **printed), entry(2)], '3.10'
                else:
                    entries = [head, entry(2, **printed)] + [entry(3)] * (shape == 'then silent')
                    truth = '3.10' if means in ('mine', 'maybe') else page_1
                sweep.case(first, entries, truth, plain=good and means == 'mine' and shape != 'page 1')
        self.finish(sweep, 10000)

    def test_every_page_order_with_every_clue(self):
        """Three semesters of one student in every file order x how the order is printed x what is spoiled."""
        with Sweep() as sweep:
            for order, (style, clue), start, figures, spoiled, p1 in itertools.product(
                    itertools.permutations((0, 1, 2)), CLUES.items(), (1, 2, 4),
                    (('3.55', '3.40', '3.10'), ('3.10', '3.40', '3.55'), ('3.55', '3.10', '3.55'), ('', '3.55', '3.10'),
                     ('3.55', '', '3.10'), ('3.55', '3.10', ''), ('3.10', '3.10', '3.40')),
                    (None, (0, 'clue'), (1, 'clue'), (2, 'clue'), (0, 'value'), (1, 'value'), (2, 'value'), (1, 'gone')), (True, False)):
                truth = next(f for f in reversed(figures) if f)
                entries = []
                for number, k in enumerate(order, 1):
                    semester, session, printed = clue(start + k)
                    figure = figures[k]
                    e = entry(number, semester=semester, session=session, printed_page=printed, cgpa=figure,
                              cgpa_label='PNGK' if figure else '', cgpa_state='read' if figure else 'not_printed')
                    if number == 1 or (start + k) % 2:
                        e.update(student_name=ME, student_name_state='read')
                    entries.append(e)
                first = (figures[order[0]] if p1 else '', 'PNGK' if figures[order[0]] and p1 else '')
                if spoiled:
                    at, what = spoiled
                    hit = entries[at]
                    if what == 'clue':
                        if style == 'page':
                            hit.update(printed_page='Page ? of 6')
                        else:
                            hit.update(semester=UNREADABLE[(at + start) % len(UNREADABLE)], session='')
                    elif what == 'gone':
                        entries[at] = None
                        truth = UNKNOWN
                    elif hit['cgpa']:
                        hit.update(cgpa='', cgpa_state='not_legible')
                        if figures[order[at]] == truth and figures.count(truth) == 1 and not (at == 0 and p1):
                            truth = UNKNOWN
                sweep.case(first, entries, truth, plain=not spoiled and order == (0, 1, 2))
        self.finish(sweep, 5000)

    def test_every_identity_of_a_later_page(self):
        """Whose page 2 is (mine, or not) x what it prints to show it x what page 1 prints."""
        names = (('read', ME, True), ('not_printed', '', None), ('not_legible', '', None), ('not_legible', 'ZOR', None), ('read', '', None),
                 ('read', 'PELLIN A/L QUENTARO', False), ('read', 'QUENTARO', False), ('not_printed', 'PELLIN A/P DRUVANE', False),
                 ('read', 'QUENTARO A/L ZORBEX', False))
        def item(good, bad):
            return (('', None), (good, True), (bad, False))
        with Sweep() as sweep:
            for (state, name, n), (ic, i), (no, s), (inst, p), (course, c), (title, t), (shows, q), kind, label in itertools.product(
                    names, item(MY_IC, '000000-00-0002'), item(MY_NO, 'T0002'), item(POLY, 'KOLEJ KHAYALAN'),
                    item(COURSE, 'DIPLOMA UJIAN LAUT'), (('', None), (TITLE, True), ('SIJIL MATRIKULASI', False)),
                    ((('', None), ('2', True), ('1', None), ('7', None))), ('results', 'other'), ('PNGK', 'JUMLAH')):
                facts = (n, i, s, p, c, t)
                mine = False not in facts and kind == 'results'
                second = entry(2, page_kind=kind, student_name=name, student_name_state=state, nric=ic, student_no=no, institution=inst,
                               programme=course, title=title, printed_page=shows, cgpa='3.10', cgpa_label=label, cgpa_state='read')
                # page 1 prints everything about itself, or the name alone; the verified profile IC (TD-1456) may
                # stand in for page 1's missing IC and must never let a foreign page in
                for bare, profile_ic in ((False, ''), (True, ''), (True, MY_IC)):
                    head = entry(1, student_name=ME, student_name_state='read', cgpa='3.55', cgpa_label='PNGK', cgpa_state='read')
                    if not bare:
                        head.update(nric=MY_IC, student_no=MY_NO, institution=POLY, programme=COURSE, title=TITLE, printed_page='1')
                    sweep.case(('3.55', 'PNGK'), [head, second], '3.10' if mine else '3.55', profile_ic=profile_ic,
                               plain=mine and not bare and label == 'PNGK' and state in ('read', 'not_printed') and bool(
                                   name or state == 'not_printed') and shows in ('', '2'))
        # A foreign page may never be stored, and one that carries a figure is never passed over in silence.
        self.finish(sweep, 45000)

    #: The 60,000 random files are ONE seeded stream, run as four quarters so that xdist can spread them over
    #: workers (a method is the unit it spreads). Every test draws the whole stream from the same seed, in the same
    #: order, and runs only the cases whose index falls in its quarter; drawing is cheap (about 2 s for all 60,000),
    #: running a case is not. The quarters tile 0..60000 with no gap and no overlap
    #: (`test_the_four_quarters_tile_the_whole_stream`), so together they run exactly the cases the single loop ran.
    RANDOM_FILES, QUARTERS, SEED = 60000, 4, 20301212

    def quarter(self, part):
        """The case indexes ``[lo, hi)`` of quarter ``part`` (0 to 3) of the seeded stream."""
        return part * self.RANDOM_FILES // self.QUARTERS, (part + 1) * self.RANDOM_FILES // self.QUARTERS

    def random_quarter(self, part):
        """Random files of 2 to 4 pages shown (some longer), with every kind of trouble at once. The seed is fixed."""
        lo, hi = self.quarter(part)
        rng = random.Random(self.SEED)
        with Sweep() as sweep:
            for index in range(self.RANDOM_FILES):
                self.one_random_file(rng, sweep if lo <= index < hi else _Drawn)
        self.finish(sweep, hi - lo)
        self.assertEqual(sweep.cases, hi - lo)

    def test_any_mix_of_all_of_it__quarter_1(self):
        self.random_quarter(0)

    def test_any_mix_of_all_of_it__quarter_2(self):
        self.random_quarter(1)

    def test_any_mix_of_all_of_it__quarter_3(self):
        self.random_quarter(2)

    def test_any_mix_of_all_of_it__quarter_4(self):
        self.random_quarter(3)

    def test_the_four_quarters_tile_the_whole_stream(self):
        """No gap, no overlap, and 60,000 in all: the four quarters above are the one sweep this file always ran."""
        ranges = [self.quarter(part) for part in range(self.QUARTERS)]
        self.assertEqual(ranges[0][0], 0)
        self.assertEqual(ranges[-1][1], 60000)
        self.assertEqual([hi for _lo, hi in ranges[:-1]], [lo for lo, _hi in ranges[1:]])
        self.assertEqual(sum(hi - lo for lo, hi in ranges), 60000)
        self.assertEqual(self.QUARTERS, 4)
        self.assertEqual(self.SEED, 20301212)

    def one_random_file(self, rng, sweep):
        n = rng.choice((2, 2, 3, 3, 4))
        long_file = n == 4 and rng.random() < .3
        trouble = rng.random() < .75
        style = rng.choice(list(CLUES))
        mine = [True] + [not (trouble and rng.random() < .2) for _ in range(n - 1)]
        pool = [f'{rng.randint(200, 400) / 100:.2f}' for _ in range(3)]
        start = rng.choice((1, 2))
        terms = list(range(start, start + n))
        if trouble and not long_file and rng.random() < .3:
            rng.shuffle(terms)
        clued = terms != sorted(terms) or rng.random() < .6     # pages out of order always print where they stand
        header = rng.random() < .5
        true, entries, spoiled = {}, [], False
        for number in range(1, n + 1):
            k, own = terms[number - 1], mine[number - 1]
            e = entry(number)
            if clued:
                e['semester'], e['session'], e['printed_page'] = CLUES[style](k)
                if trouble and rng.random() < .05:
                    spoiled = True
                    e['semester'] = rng.choice(UNREADABLE)
            if number == 1 or rng.random() < .5:
                e.update(student_name=ME if own else 'PELLIN A/L QUENTARO', student_name_state='read')
            if header and (number == 1 or rng.random() < .4):
                e.update(institution=POLY, programme=COURSE)
            if not own and not e['student_name']:
                e.update(rng.choice((dict(programme='DIPLOMA LAIN'), dict(institution='KOLEJ KHAYALAN'), dict(page_kind='other'),
                                     dict(student_name_state='not_legible'))))
            figure = rng.choice(pool) if rng.random() < .8 else ''
            if figure:
                label, value, state, known = rng.choice(CUMULATIVE), rng.choice(PLAIN).format(v=figure), 'read', figure
                luck = rng.random() if trouble else 1
                if luck < .07:
                    value, state, known = rng.choice(('', value)), 'not_legible', UNKNOWN
                elif luck < .14:
                    value, known = spoil(rng.choice(SPOILED), figure), UNKNOWN
                elif luck < .21:
                    label, known = rng.choice(MAYBE), figure
                elif luck < .28:
                    (label, value), known = rng.choice(NOT_MINE), UNKNOWN       # and the page's own figure is missed
                elif luck < .35:
                    label, value, known = rng.choice(ONE_SEMESTER), figure, ''  # a page with one semester's average
                spoiled = spoiled or luck < .35
                e.update(cgpa=value, cgpa_label=label, cgpa_state=state)
                if own and known:
                    true[k] = known, figure
            entries.append(e)
        page_1 = true.get(terms[0])
        first = (page_1[1], 'PNGK') if page_1 and rng.random() < .75 else ('', '')
        if page_1 and trouble and rng.random() < .05:
            first, spoiled = ('3.33', rng.choice(('PNGK', 'JUMLAH'))), True
        if page_1 and first[0] == page_1[1]:
            true[terms[0]] = page_1[1], page_1[1]       # page 1's own read is good, whatever the second one says
        truth = true[max(true)] if true else ('', '')
        truth = truth[0] if truth[0] is UNKNOWN and not first[0] == truth[1] else truth[1]
        gone = trouble and rng.random() < .04
        if gone:
            lost = rng.randrange(1, n)
            entries[lost] = None
            truth = UNKNOWN
        in_file = n
        if long_file:
            in_file = n + 2
            for e in entries[1:]:       # what the hidden pages hold is not known, so a nameless page prints its place
                if e and e['student_name'] != ME:
                    e['printed_page'] = ''
            if not any(mine[i] and true.get(terms[i]) for i in range(1, n)):
                truth = UNKNOWN
        sweep.case(first, entries, truth, in_file=in_file, plain=not (trouble or long_file) and (
            clued or len({e['cgpa'].strip()[:4] for e in entries if e['cgpa']}) == sum(bool(e['cgpa']) for e in entries)))
