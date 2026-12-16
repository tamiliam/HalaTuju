"""Chip Sprint 5 Phase A (Academic): the results slip and the higher results, PRESENTING only (the engine
words come from ``academic_engine.student_slip_check``, ``wrong_slip.slip_check`` and
``higher_results.student_higher_check``; nothing here decides). One rule for both audiences
(``doc_chips_academic``): a Type chip from the genuineness (hidden when genuine / likely_genuine), the red
cap, the field name only, and on the student screen what to do next. All values are invented."""
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import card_chips, doc_chips as O, doc_chips_academic as A, doc_chips_student as S
from apps.scholarship.slip_ic import SLIP_IC_READER_VERSION, SOURCE_KEY, STAMP_KEY
from apps.scholarship.slip_ic_match import slip_ic_status

G = {'status': 'genuine', 'reason': '', 'doc_seen': ''}
SLIP_WORDS = {'match': 'green', 'partial': 'amber', 'uncertain': 'amber', 'unreadable': 'amber',
              'mismatch': 'red', 'not_compared': 'grey', 'not_spm': 'grey', 'pending': 'grey', '': 'grey'}


def auth(s, seen=''):
    return {'status': s, 'reason': '', 'doc_seen': seen}


def slip(a=G, **c):
    check = {'name': 'match', 'subjects': 'match', 'results': 'match', 'exam': 'SPM', 'exam_year': '2025',
             'exam_year_status': 'current', **c}
    return {'doc_type': 'results_slip', 'academic_check': check, 'authenticity': a}


def higher(a=G, **c):
    check = {'name': 'match', 'kind_status': 'match', 'cgpa_status': 'match', 'grades_status': 'match',
             'readable': True, 'cgpa_slip': 3.5, 'cgpa_entered': 3.5, 'exam_year': '2025',
             'exam_year_status': 'current', **c}
    return {'doc_type': 'higher_results', 'higher_check': check, 'authenticity': a}


def officer(doc):
    return {c['key']: c['state'] for c in O.chips_for(doc) if c['kind'] == 'fact'}


def student(doc):
    return {c['key']: (c['state'], c['student_action']) for c in S.chips_for(doc) if c['kind'] == 'fact'}


def reason(doc, key):
    return next(c['reason'] for c in O.chips_for(doc) if c['key'] == key)


class SlipStateTests(SimpleTestCase):
    def test_every_engine_word_on_name_subjects_results_both_screens(self):
        for word, state in SLIP_WORDS.items():
            for key in ('name', 'subjects', 'results'):
                with self.subTest(word, key=key):
                    self.assertEqual(officer(slip(**{key: word}))[key], state)
                    self.assertEqual(student(slip(**{key: word}))[key][0], state)

    def test_pending_not_read_is_grey(self):
        for count in ({}, {'slip_count': 0}, {'slip_count': None}, {'slip_count': True}, {'slip_count': '5'}):
            with self.subTest(count):
                doc = slip(name='pending', subjects='pending', results='pending', **count)
                self.assertEqual(officer(doc), {'name': 'grey', 'subjects': 'grey', 'results': 'grey'})
                self.assertEqual(O.pill_for(O.chips_for(doc)), 'unread')
                self.assertEqual(set(student(doc).values()), {('grey', 'none')})

    def test_pending_after_a_read_is_amber_we_check(self):
        # academic_compare.spm_slip_compare: a short read / an entered subject with no readable grade,
        # "check by eye", no tick. Name 'pending' is always "not read yet": grey.
        doc = slip(name='pending', subjects='pending', results='pending', slip_count=5)
        self.assertEqual(officer(doc), {'name': 'grey', 'subjects': 'amber', 'results': 'amber'})
        self.assertEqual((reason(doc, 'subjects'), reason(doc, 'results')), ('pending', 'pending'))
        self.assertEqual(student(doc), {'name': ('grey', 'none'), 'subjects': ('amber', 'we_check'),
                                        'results': ('amber', 'we_check')})

    def test_all_match_but_subjects_pending_after_a_read_is_a_check_pill(self):
        self.assertEqual(O.pill_for(O.chips_for(slip(slip_count=6))), 'verified')
        self.assertEqual(O.pill_for(O.chips_for(slip(subjects='pending', slip_count=6))), 'check')

    def test_student_unreadable_is_amber_no_longer_grey(self):
        self.assertEqual(student(slip(subjects='unreadable'))['subjects'], ('amber', 'reupload'))

    def test_student_not_compared_is_a_grey_chip_no_longer_dropped(self):
        s = student(slip(subjects='not_compared', results='not_compared'))
        self.assertEqual((s['subjects'], s['results']), (('grey', 'none'), ('grey', 'none')))

    def test_the_order_is_type_name_subjects_results(self):
        self.assertEqual(list(officer(slip(auth('suspect')))), ['type', 'name', 'subjects', 'results'])
        self.assertEqual(list(student(slip(auth('suspect')))), ['type', 'name', 'subjects', 'results'])

    def test_the_year_chip_is_unchanged(self):
        for word, state in (('current', 'green'), ('off', 'amber'), ('', 'grey')):
            with self.subTest(word):
                year = [c for c in O.chips_for(slip(exam_year_status=word)) if c['kind'] == 'year']
                self.assertEqual([(c['key'], c['state'], c['value']) for c in year], [('examYear', state, '2025')])
        self.assertNotIn('year', {c['kind'] for c in S.chips_for(slip())})


class SlipTypeAndCapTests(SimpleTestCase):
    def test_genuine_and_likely_genuine_hide_the_type_chip(self):
        for a in (G, auth('likely_genuine'), None):
            with self.subTest(a):
                self.assertNotIn('type', officer(slip(a)))
                self.assertNotIn('type', student(slip(a)))

    def test_suspect_is_an_amber_type_and_caps_nothing(self):
        o = officer(slip(auth('suspect')))
        self.assertEqual(o, {'type': 'amber', 'name': 'green', 'subjects': 'green', 'results': 'green'})
        self.assertEqual(student(slip(auth('suspect')))['type'], ('amber', 'reupload'))

    def test_a_wrong_type_caps_name_subjects_results_red(self):
        doc = slip(auth('not_results_slip'))
        self.assertEqual(officer(doc), {'type': 'red', 'name': 'red', 'subjects': 'red', 'results': 'red'})
        self.assertEqual({c['reason'] for c in O.chips_for(doc) if c['kind'] == 'fact'}, {'not_results_slip'})
        self.assertEqual(set(student(doc).values()), {('red', 'reupload')})
        self.assertNotIn('plain', {c['kind'] for c in S.chips_for(doc)})   # the exam tag is dropped

    def test_the_old_officer_genuineness_keys_are_gone(self):
        for a in (auth('suspect'), auth('not_results_slip')):
            keys = {c['key'] for c in O.chips_for(slip(a))}
            self.assertFalse(keys & {'genuine', 'wrongType'})

    def test_a_higher_result_on_the_slip_is_one_red_type_chip(self):
        doc = slip(G, higher_kind='stpm', subjects='not_spm', results='not_spm')
        self.assertEqual(officer(doc), {'type': 'red', 'name': 'green'})
        self.assertEqual(reason(doc, 'type'), 'higher_kind')
        self.assertEqual(student(doc), {'type': ('red', 'reupload'), 'name': ('green', 'none')})
        self.assertEqual([c['kind'] for c in S.chips_for(doc)], ['fact', 'fact'])    # no exam tag

    def test_a_higher_result_on_the_slip_shows_no_second_type_chip(self):
        doc = slip(auth('suspect'), higher_kind='matric', name='partial')
        self.assertEqual(officer(doc), {'type': 'red', 'name': 'amber'})
        self.assertEqual(reason(doc, 'type'), 'higher_kind')

    def test_a_higher_result_on_a_wrong_type_caps_the_name(self):
        doc = slip(auth('not_results_slip'), higher_kind='stpm')
        self.assertEqual(officer(doc), {'type': 'red', 'name': 'red'})
        self.assertEqual(reason(doc, 'name'), 'not_results_slip')


class HigherStateTests(SimpleTestCase):
    def test_kind(self):
        for word, state in (('match', 'green'), ('different', 'red'), ('spm', 'red'), ('', 'grey'),
                            ('unreadable', 'grey')):
            with self.subTest(word):
                self.assertEqual(officer(higher(kind_status=word))['kind'], state)
                self.assertEqual(student(higher(kind_status=word))['kind'][0], state)

    def test_the_kind_key_replaces_type(self):
        self.assertEqual(list(officer(higher())), ['name', 'kind', 'cgpa', 'results'])
        self.assertEqual(list(student(higher())), ['name', 'kind', 'cgpa', 'results'])

    def test_name_uses_the_slip_rule(self):
        for word, state in SLIP_WORDS.items():
            with self.subTest(word):
                self.assertEqual(officer(higher(name=word))['name'], state)

    def test_cgpa_match_mismatch_unreadable(self):
        for word, state in (('match', 'green'), ('mismatch', 'red'), ('unreadable', 'amber')):
            with self.subTest(word):
                self.assertEqual(officer(higher(cgpa_status=word))['cgpa'], state)

    def test_cgpa_pending_not_read_is_grey(self):
        doc = higher(cgpa_status='pending', readable=None, cgpa_slip=None)
        self.assertEqual(officer(doc)['cgpa'], 'grey')
        self.assertEqual(student(doc)['cgpa'], ('grey', 'none'))

    def test_cgpa_pending_nothing_entered_is_grey(self):
        doc = higher(cgpa_status='pending', cgpa_entered=None)
        self.assertEqual(officer(doc)['cgpa'], 'grey')
        self.assertEqual(student(doc)['cgpa'], ('grey', 'none'))

    def test_cgpa_pending_on_an_unknown_label_is_amber_we_check(self):
        doc = higher(cgpa_status='pending', cgpa_slip=3.2, cgpa_entered=3.6)
        self.assertEqual(officer(doc)['cgpa'], 'amber')
        self.assertEqual(reason(doc, 'cgpa'), 'unknown_label')
        self.assertEqual(student(doc)['cgpa'], ('amber', 'we_check'))   # read: a person looks (was reupload)

    def test_results_only_when_grades_status_is_set(self):
        self.assertNotIn('results', officer(higher(grades_status='')))
        self.assertNotIn('results', student(higher(grades_status='')))
        for word, state in (('not_compared', 'grey'), ('match', 'green'), ('mismatch', 'red'), ('pending', 'amber')):
            with self.subTest(word):
                self.assertEqual(officer(higher(grades_status=word))['results'], state)
                self.assertEqual(student(higher(grades_status=word))['results'][0], state)


class HigherTypeAndCapTests(SimpleTestCase):
    def test_genuine_hides_and_suspect_is_amber(self):
        self.assertNotIn('type', officer(higher(auth('likely_genuine'))))
        o = officer(higher(auth('suspect')))
        self.assertEqual(o, {'type': 'amber', 'name': 'green', 'kind': 'green', 'cgpa': 'green', 'results': 'green'})

    def test_a_wrong_type_caps_name_kind_cgpa_results(self):
        doc = higher(auth('not_higher_results'))
        self.assertEqual(officer(doc), {'type': 'red', 'name': 'red', 'kind': 'red', 'cgpa': 'red',
                                        'results': 'red'})
        self.assertEqual(reason(doc, 'kind'), 'not_higher_results')
        self.assertEqual(set(student(doc).values()), {('red', 'reupload')})
        self.assertEqual(A.HIGHER_CAPPED, ('name', 'kind', 'cgpa', 'results'))

    def test_the_cap_holds_whatever_the_kind_word(self):
        for word in ('match', 'different', 'spm', ''):
            with self.subTest(word):
                doc = higher(auth('not_higher_results'), kind_status=word)
                self.assertEqual(officer(doc)['kind'], 'red')
                self.assertEqual(student(doc)['kind'], ('red', 'reupload'))

    def test_final_owed_is_an_amber_type(self):
        # Review r2 (was grey): the engine's Academic card is not clean on a non-final result.
        self.assertEqual(officer(higher(auth('final_owed')))['type'], 'amber')
        self.assertEqual(student(higher(auth('final_owed')))['type'], ('amber', 'add_doc'))


class StudentActionTests(SimpleTestCase):
    def test_name(self):
        self.assertEqual(student(slip(name='mismatch'))['name'], ('red', 'fix_entry'))
        self.assertEqual(student(slip(name='partial'))['name'], ('amber', 'we_check'))
        self.assertEqual(student(slip(name='unreadable'))['name'], ('amber', 'reupload'))
        self.assertEqual(student(higher(name='mismatch'))['name'], ('red', 'fix_entry'))
        self.assertEqual(student(higher(name='partial'))['name'], ('amber', 'we_check'))

    def test_subjects_and_results(self):
        for key in ('subjects', 'results'):
            with self.subTest(key):
                self.assertEqual(student(slip(**{key: 'mismatch'}))[key], ('red', 'fix_entry'))
                self.assertEqual(student(slip(**{key: 'uncertain'}))[key], ('amber', 'we_check'))
                self.assertEqual(student(slip(**{key: 'unreadable'}))[key], ('amber', 'reupload'))
        self.assertEqual(student(higher(grades_status='mismatch'))['results'], ('red', 'fix_entry'))

    def test_kind(self):
        self.assertEqual(student(higher(kind_status='different'))['kind'], ('red', 'fix_entry'))
        self.assertEqual(student(higher(kind_status='spm'))['kind'], ('red', 'reupload'))

    def test_cgpa(self):
        self.assertEqual(student(higher(cgpa_status='mismatch'))['cgpa'], ('red', 'fix_entry'))
        self.assertEqual(student(higher(cgpa_status='unreadable'))['cgpa'], ('amber', 'reupload'))
        self.assertEqual(student(higher(cgpa_status='pending', cgpa_slip=3.2))['cgpa'], ('amber', 'we_check'))

    def test_results_pending_we_check(self):
        # An unrecognised / uncertain / unchecked row: a person looks. With none, review r2: reupload.
        doc = higher(grades_status='pending', unrecognised=['SUBJECT X'])
        self.assertEqual(student(doc)['results'], ('amber', 'we_check'))
        self.assertEqual(student(slip(results='pending', slip_count=3))['results'], ('amber', 'we_check'))

    def test_type(self):
        self.assertEqual(student(slip(auth('suspect')))['type'], ('amber', 'reupload'))
        self.assertEqual(student(higher(auth('not_higher_results')))['type'], ('red', 'reupload'))

    def test_green_grey_and_plain_carry_none(self):
        chips = (S.chips_for(slip(subjects='pending', exam_year='2025'))
                 + S.chips_for(higher(kind_status='', kind_held='', cgpa_status='pending', cgpa_entered=None)))
        for c in chips:
            if c['state'] in ('green', 'grey'):
                with self.subTest(c['key'], state=c['state'], kind=c['kind']):
                    self.assertEqual(c['student_action'], 'none')
        self.assertIn('plain', {c['kind'] for c in chips})
        self.assertIn('grey', {c['state'] for c in chips if c['kind'] == 'fact'})

    def test_the_action_rule_directly(self):
        self.assertEqual(A.student_action('cgpa', 'amber', 'unknown_label', False), 'we_check')
        self.assertEqual(A.student_action('subjects', 'amber', 'pending', False), 'we_check')
        self.assertEqual(A.student_action('kind', 'red', 'not_x', True), 'reupload')
        self.assertEqual(A.student_action('name', 'red', 'not_x', True), 'reupload')
        self.assertEqual(A.student_action('name', 'green', 'match', False), 'none')
        self.assertEqual(A.student_action('results', 'grey', 'pending', False), 'none')

    def test_officer_chips_ask_nothing(self):
        for doc in (slip(auth('not_results_slip')), higher(auth('suspect'), cgpa_status='mismatch')):
            self.assertEqual({c['student_action'] for c in O.chips_for(doc)}, {'none'})

    def test_officer_amber_and_red_chips_carry_a_reason(self):
        for doc in (slip(name='partial', subjects='mismatch', results='uncertain'),
                    higher(kind_status='different', cgpa_status='unreadable', grades_status='mismatch')):
            for c in O.chips_for(doc):
                if c['state'] in ('amber', 'red'):
                    with self.subTest(c['key']):
                        self.assertTrue(c['reason'])


class StudentLabelAndNoteTests(SimpleTestCase):
    def test_the_label_is_the_field_name_key(self):
        for doc in (slip(auth('suspect')), higher(auth('suspect'))):
            for c in S.chips_for(doc):
                if c['kind'] == 'fact':
                    with self.subTest(c['key']):
                        self.assertEqual(c['label'], 'scholarship.docs.slipCheck.' + c['key'])

    def test_the_plain_note_is_replaced_by_the_type_chip(self):
        for doc in (slip(auth('suspect')), slip(auth('not_results_slip')), higher(auth('suspect'))):
            self.assertNotIn('note', {c['kind'] for c in S.chips_for(doc)})

    def test_the_special_notes_stay(self):
        cases = ((slip(auth('suspect', 'sample_document')), 'genuineness.sampleDoc'),
                 (slip(auth('suspect', 'matric_result_slip')), 'genuineness.askFinal'),
                 (higher(auth('suspect', 'matric_offer_letter')), 'genuineness.notResults'),
                 (higher(auth('final_owed', 'poly_transcript_not_final')), 'genuineness.askFinal'))
        for doc, label in cases:
            with self.subTest(label):
                notes = [c for c in S.chips_for(doc) if c['kind'] == 'note']
                self.assertEqual([c['label'] for c in notes], ['scholarship.docs.' + label])

    def test_no_type_chip_keeps_the_note_as_before_sprint_5(self):
        # Review r1: the generic note is hidden only beside a Type chip that really appears. Genuine: no
        # note (as before); likely genuine: no Type chip, so today's generic note stays (as before).
        for doc in (slip(), higher()):
            with self.subTest(doc['doc_type'], status='genuine'):
                self.assertNotIn('note', {c['kind'] for c in S.chips_for(doc)})
        for doc in (slip(auth('likely_genuine')), higher(auth('likely_genuine'))):
            with self.subTest(doc['doc_type'], status='likely_genuine'):
                notes = [c['label'] for c in S.chips_for(doc) if c['kind'] == 'note']
                self.assertEqual(notes, ['scholarship.docs.genuineness.note'])
                self.assertNotIn('type', student(doc))

    def test_a_higher_kind_type_chip_still_hides_the_generic_note(self):
        notes = [c for c in S.chips_for(slip(auth('likely_genuine'), higher_kind='stpm')) if c['kind'] == 'note']
        self.assertEqual(notes, [])

    def test_the_switch_brings_back_every_note(self):
        from unittest import mock
        with mock.patch.object(S, 'ACADEMIC_NOTE_SPECIAL_ONLY', False):
            notes = [c for c in S.chips_for(slip(auth('suspect'))) if c['kind'] == 'note']
        self.assertEqual([c['label'] for c in notes], ['scholarship.docs.genuineness.note'])

    def test_no_check_yet_keeps_the_old_path(self):
        doc = {'doc_type': 'higher_results', 'authenticity': auth('suspect')}
        self.assertEqual([c['kind'] for c in S.chips_for(doc)], ['note'])
        self.assertEqual(O.chips_for({'doc_type': 'results_slip', 'academic_check': None}), [])


class JunkTests(SimpleTestCase):
    def test_junk_values_never_raise(self):
        junk = ([], {}, 5, None, True, ['match'])
        for j in junk:
            for doc in (slip(j, name=j, subjects=j, results=j, higher_kind=j),
                        higher(j, name=j, kind_status=j, cgpa_status=j, grades_status=j, readable=j,
                               cgpa_slip=j, cgpa_entered=j)):
                with self.subTest(repr(j), dt=doc['doc_type']):
                    for chips in (O.chips_for(doc), S.chips_for(doc)):
                        for c in chips:
                            self.assertEqual(c['state'], O.STATES[c['status']])


class V11AcademicRowsTests(SimpleTestCase):
    """Request #90 P2a: key document v1.1 (request #90), grade and CGPA chips by colour of consequence,
    and the new IC No chip. The live ``slip_rows`` / ``higher_rows`` are unchanged."""

    @staticmethod
    def _st(rows):
        return {f: (st, why) for f, st, why, _c in rows}

    def test_slip_results_unreadable_is_red_and_asks_for_a_clearer_copy(self):
        d = slip(results='unreadable', subjects='unreadable')
        rows = self._st(A.v11_slip_rows(d, d['academic_check']))
        self.assertEqual(rows['results'], ('not', 'unreadable'))
        self.assertEqual(rows['subjects'][0], 'partial')          # Subjects is a supporting detail: unchanged
        self.assertEqual(A.v11_student_action('results', 'red', 'unreadable', False), 'reupload')

    def test_a_wrong_typed_grade_is_amber_with_fix_entry(self):
        d = slip(results='mismatch')
        self.assertEqual(self._st(A.v11_slip_rows(d, d['academic_check']))['results'], ('partial', 'mismatch'))
        self.assertEqual(self._st(A.slip_rows(d, d['academic_check']))['results'][0], 'not')   # live: red
        self.assertEqual(A.v11_student_action('results', 'amber', 'mismatch', False), 'fix_entry')

    def test_a_broken_rule_is_red_rule_not_met(self):
        d = slip(results='mismatch')
        rows = self._st(A.v11_slip_rows(d, d['academic_check'], rule_broken=True))
        self.assertEqual(rows['results'], ('not', 'rule_not_met'))

    def test_the_ic_no_chip(self):
        d = slip()
        c = d['academic_check']
        # Never read today: grey, reason slip_ic_not_captured (printed on the slip, not kept by our read).
        self.assertEqual(self._st(A.v11_slip_rows(d, c))['ic'], ('unknown', 'slip_ic_not_captured'))
        self.assertEqual(self._st(A.v11_slip_rows(d, c, ic_status='match'))['ic'][0], 'verified')
        self.assertEqual(self._st(A.v11_slip_rows(d, c, ic_status='mismatch'))['ic'][0], 'not')
        self.assertEqual(self._st(A.v11_higher_rows(higher(), higher()['higher_check'],
                                                    ic_status='not_printed'))['ic'], ('unknown', 'not_printed'))

    def test_slip_ic_not_captured_only_on_spm_and_stpm(self):
        """Lead, 9 Dec: the grey IC No chip of an SPM slip or an STPM result carries slip_ic_not_captured;
        a Matriculation / Asasi / Diploma result does not (its IC is not printed); a not-printed STPM
        IC stays not_printed."""
        h = higher()
        c = h['higher_check']
        self.assertEqual(self._st(A.v11_higher_rows(h, c, stpm=True))['ic'], ('unknown', 'slip_ic_not_captured'))
        self.assertEqual(self._st(A.v11_higher_rows(h, c))['ic'], ('unknown', 'not_read'))
        self.assertEqual(self._st(A.v11_higher_rows(h, c, ic_status='not_printed', stpm=True))['ic'],
                         ('unknown', 'not_printed'))
        self.assertEqual(self._st(A.v11_higher_rows(h, c, ic_status='match', stpm=True))['ic'][0], 'verified')

    def test_a_red_type_caps_the_ic_no_chip_too(self):
        d = slip(a=auth('not_results_slip'))
        rows = A.v11_slip_rows(d, d['academic_check'], ic_status='match')
        self.assertEqual(rows[-1][:2], ('ic', 'not'))
        self.assertTrue(rows[-1][3])

    def test_higher_cgpa_and_grades(self):
        d = higher(cgpa_status='unreadable', grades_status='pending')
        rows = self._st(A.v11_higher_rows(d, d['higher_check']))
        self.assertEqual(rows['cgpa'], ('not', 'unreadable'))
        self.assertEqual(rows['results'], ('not', 'unreadable'))   # no result row read at all
        d = higher(cgpa_status='mismatch', grades_status='mismatch')
        rows = self._st(A.v11_higher_rows(d, d['higher_check']))
        self.assertEqual((rows['cgpa'][0], rows['results'][0]), ('partial', 'partial'))
        d = higher(grades_status='pending', unrecognised=['x'])
        self.assertEqual(self._st(A.v11_higher_rows(d, d['higher_check']))['results'], ('partial', 'pending'))


# TD-1044 part B: the SPM slip / STPM IC No chip from the IC the read keeps. Fake ICs only.
HERS, HERS_DIGITS = '030303-14-5671', '030303145671'
ONE_OFF, TWO_OFF, STRANGER = '030303-14-5672', '030303-14-5682', '000101-14-5682'
NOT_CAPTURED = ('ic', 'unknown', A.SLIP_IC_NOT_CAPTURED)


def ic_read(nric, source='parser', stamped=True):
    """A stored read's ``vision_fields``; ``stamped``: the slip IC reader (part A) took part in it."""
    vf = {'fields': {'candidate_name': 'X', 'nric': nric}}
    if stamped:
        vf.update({STAMP_KEY: SLIP_IC_READER_VERSION, SOURCE_KEY: source})
    return vf


def entry_rows(doc, results_kind='stpm', rule_broken=False):
    """The rows ``card_chips.slip_entry`` / ``higher_entry`` build for this payload (the real wiring)."""
    make = card_chips.slip_entry if doc['doc_type'] == 'results_slip' else card_chips.higher_entry
    with mock.patch.object(card_chips, 'doc_payload', return_value=doc):
        return make(mock.Mock(results_kind=results_kind), None, rule_broken)['rows']


def ic_row(vf, own=HERS, kind='spm_slip'):
    """The IC No row of an SPM slip ('spm_slip') or a higher result of ``kind``, its check carrying the
    words ``student_slip_check`` / ``student_higher_check`` serve (``slip_ic_status``)."""
    words = slip_ic_status(vf, own)
    doc = slip(**words) if kind == 'spm_slip' else higher(**words)
    return next(r[:3] for r in entry_rows(doc, kind) if r[0] == 'ic')


class SlipIcChipTests(SimpleTestCase):
    """The lead's rulings (16 Dec): only a stamped read is trusted; parser / label source: same green, two
    or more digits off red; source 'only': any difference grey; one digit off grey; stamped with no IC
    grey; an older unstamped read unchanged. Every grey keeps reason slip_ic_not_captured."""

    KINDS = ('spm_slip', 'stpm')

    def test_green(self):
        for kind in self.KINDS:
            for nric, source in ((HERS_DIGITS, 'parser'), (HERS, 'label'), (HERS, 'only')):
                with self.subTest(kind=kind, source=source):
                    self.assertEqual(ic_row(ic_read(nric, source), kind=kind), ('ic', 'verified', 'match'))

    def test_red_parser_and_label(self):
        for kind in self.KINDS:
            for nric, source in ((TWO_OFF, 'parser'), (STRANGER, 'parser'), (TWO_OFF, 'label'),
                                 (STRANGER, 'label')):
                with self.subTest(kind=kind, nric=nric, source=source):
                    self.assertEqual(ic_row(ic_read(nric, source), kind=kind), ('ic', 'not', 'mismatch'))

    def test_grey_only(self):
        for kind in self.KINDS:
            for nric, source in ((TWO_OFF, 'only'), (STRANGER, 'only'), (STRANGER, '')):
                with self.subTest(kind=kind, nric=nric, source=source):
                    self.assertEqual(ic_row(ic_read(nric, source), kind=kind), NOT_CAPTURED)

    def test_grey_one_digit_on_every_source(self):
        for kind in self.KINDS:
            for source in ('parser', 'label', 'only', ''):
                with self.subTest(kind=kind, source=source):
                    self.assertEqual(ic_row(ic_read(ONE_OFF, source), kind=kind), NOT_CAPTURED)

    def test_unstamped_old_read_with_an_ic_is_unchanged(self):
        for kind in self.KINDS:
            for nric in (HERS, HERS_DIGITS, STRANGER):
                with self.subTest(kind=kind, nric=nric):
                    self.assertEqual(ic_row(ic_read(nric, stamped=False), kind=kind), NOT_CAPTURED)

    def test_stamped_with_no_ic(self):
        for kind in self.KINDS:
            for source in ('parser', 'label', 'only', ''):
                with self.subTest(kind=kind, source=source):
                    self.assertEqual(ic_row(ic_read('', source), kind=kind), NOT_CAPTURED)

    def test_no_ic_on_her_profile_is_grey(self):
        self.assertEqual(ic_row(ic_read(HERS, 'label'), own=''), NOT_CAPTURED)

    def test_a_matric_asasi_or_diploma_read_keeps_not_read(self):
        """TD-1044 part B covers the SPM slip and STPM only: a stamped Matric / Asasi / Diploma read whose
        parser IC matches hers still shows a grey 'not_read' IC No (Name carries the tie)."""
        for kind in ('matric', 'asasi', 'diploma'):
            for nric in (HERS, STRANGER):
                with self.subTest(kind=kind, nric=nric):
                    self.assertEqual(ic_row(ic_read(nric, 'parser'), kind=kind), ('ic', 'unknown', 'not_read'))

    def test_a_red_type_still_caps_a_green_ic(self):
        doc = slip(auth('not_results_slip'), **slip_ic_status(ic_read(HERS, 'label'), HERS))
        self.assertEqual(next(r[:2] for r in entry_rows(doc) if r[0] == 'ic'), ('ic', 'not'))


def _slip_cases():
    for word in SLIP_WORDS:
        for key in ('name', 'subjects', 'results'):
            yield slip(**{key: word})
    for a in (auth('suspect'), auth('not_results_slip'), auth('likely_genuine'), None):
        yield slip(a)
    yield slip(G, higher_kind='stpm', subjects='not_spm', results='not_spm')
    yield slip(auth('suspect'), higher_kind='matric', name='partial')


def _higher_cases():
    for word in ('match', 'different', 'spm', '', 'unreadable'):
        yield higher(kind_status=word)
    for word in ('match', 'mismatch', 'unreadable', 'pending'):
        yield higher(cgpa_status=word)
    for word in ('', 'not_compared', 'match', 'mismatch', 'pending'):
        yield higher(grades_status=word)
    for word in SLIP_WORDS:
        yield higher(name=word)
    for a in (auth('suspect'), auth('not_higher_results'), auth('final_owed')):
        yield higher(a)
    yield higher(cgpa_status='pending', cgpa_entered=None, kind_held='stpm')


class SlipIcUnstampedUnchangedTests(SimpleTestCase):
    """Every stored read today is unstamped: across the slip and higher cases above, its check (now with
    the IC words beside it) builds the SAME rows ``card_chips`` built before part B (no IC word passed),
    on both tracks and with or without a broken rule, and the same screen chips."""

    def _with_ic(self, doc, vf):
        source = 'academic_check' if doc['doc_type'] == 'results_slip' else 'higher_check'
        return dict(doc, **{source: dict(doc[source], **slip_ic_status(vf, HERS))})

    def test_the_same_rows_as_before(self):
        for vf in (ic_read(HERS, stamped=False), ic_read(STRANGER, stamped=False), {}):
            for rb in (False, True):
                for doc in _slip_cases():
                    with self.subTest(vf=vf, rb=rb, check=doc['academic_check'], a=doc['authenticity']):
                        before = A.v11_slip_rows(doc, doc['academic_check'], rule_broken=rb)
                        self.assertEqual(entry_rows(self._with_ic(doc, vf), rule_broken=rb), before)
                for doc in _higher_cases():
                    for kind in ('stpm', 'matric', 'diploma'):
                        with self.subTest(vf=vf, rb=rb, kind=kind, check=doc['higher_check']):
                            before = A.v11_higher_rows(doc, doc['higher_check'], rule_broken=rb,
                                                       stpm=kind == 'stpm')
                            self.assertEqual(entry_rows(self._with_ic(doc, vf), kind, rb), before)

    def test_the_screen_chips_are_unchanged(self):
        for doc in list(_slip_cases()) + list(_higher_cases()):
            for vf in (ic_read(HERS, stamped=False), ic_read(HERS, 'label')):
                with self.subTest(dt=doc['doc_type'], vf=vf):
                    with_ic = self._with_ic(doc, vf)
                    self.assertEqual(O.chips_for(with_ic), O.chips_for(doc))
                    self.assertEqual(S.chips_for(with_ic), S.chips_for(doc))
