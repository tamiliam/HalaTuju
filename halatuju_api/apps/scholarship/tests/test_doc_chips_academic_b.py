"""Chip Sprint 5 Phase B (Academic): the semester result and the school-leaving certificate, PRESENTING only
(the engine words come from ``academic_engine.semester_check`` and
``academic_engine.student_school_leaving_check``; nothing here decides). One rule for both audiences
(``doc_chips_academic.semester_rows`` / ``leaving_rows``): Name / School / IC No match green, partial amber,
mismatch red, 'no_ref' split by the value read; the semester CGPA a plain value; the school-leaving Type chip
only on a wrong type (behind ``SCHOOL_LEAVING_TYPE_CHIP``), capping School, Name, IC No and Behaviour (review
r1). All values are invented."""
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import doc_chips as O, doc_chips_academic as A, doc_chips_student as S

NM, NR, SC = 'TEST STUDENT ONE', '000000-00-0001', 'SMK CONTOH'
G = {'status': 'genuine', 'reason': '', 'doc_seen': ''}
ID_WORDS = {'match': 'green', 'partial': 'amber', 'mismatch': 'red', '': 'grey', 'pending': 'grey'}


def auth(s, seen=''):
    return {'status': s, 'reason': '', 'doc_seen': seen}


def sem(a=None, **c):
    check = {'name': NM, 'nric': NR, 'cgpa': '3.50', 'name_status': 'match', 'nric_status': 'match', **c}
    doc = {'doc_type': 'semester_result', 'semester_check': check}
    return doc if a is None else dict(doc, authenticity=a)


def lv(a=G, **c):
    check = {'school': SC, 'school_status': 'match', 'name': NM, 'name_status': 'match', 'nric': NR,
             'nric_status': 'match', 'kelakuan': 'BAIK', 'kelakuan_status': 'good', 'activities': '', **c}
    return {'doc_type': 'school_leaving_cert', 'school_leaving_check': check, 'authenticity': a}


def officer(doc):
    return {c['key']: c['state'] for c in O.chips_for(doc) if c['kind'] == 'fact'}


def student(doc):
    return {c['key']: (c['state'], c['student_action']) for c in S.chips_for(doc) if c['kind'] == 'fact'}


def ochip(doc, key):
    return next(c for c in O.chips_for(doc) if c['key'] == key)


def schip(doc, key):
    return next(c for c in S.chips_for(doc) if c['key'] == key)


WRONG = auth('not_school_leaving_cert')


class SemesterStateTests(SimpleTestCase):
    def test_every_engine_word_on_name_and_ic_both_screens(self):
        for word, state in ID_WORDS.items():
            for status_key, okey, skey in (('name_status', 'name', 'name'), ('nric_status', 'ic_no', 'icNo')):
                with self.subTest(word, key=okey):
                    self.assertEqual(officer(sem(**{status_key: word}))[okey], state)
                    self.assertEqual(student(sem(**{status_key: word}))[skey][0], state)

    def test_all_match_is_name_ic_and_a_plain_cgpa_no_type_chip(self):
        self.assertEqual([(c['key'], c['state'], c['kind']) for c in O.chips_for(sem())],
                         [('name', 'green', 'fact'), ('ic_no', 'green', 'fact'), ('cgpa', 'grey', 'plain')])
        self.assertEqual(O.pill_for(O.chips_for(sem())), 'verified')

    def test_no_type_chip_even_on_a_wrong_or_suspect_genuineness(self):
        for a in (auth('suspect'), auth('not_semester_result'), auth('suspect', 'sample_document')):
            with self.subTest(a['status']):
                self.assertNotIn('type', officer(sem(a)))
                self.assertNotIn('type', student(sem(a)))

    def test_mismatch_is_red_and_the_pill_a_problem(self):
        doc = sem(name_status='mismatch', nric_status='mismatch')
        self.assertEqual(officer(doc), {'name': 'red', 'ic_no': 'red'})
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'problem')


class SemesterCgpaTests(SimpleTestCase):
    def test_cgpa_is_a_plain_value_never_coloured(self):
        for audience in (O.chips_for, S.chips_for):
            chip = next(c for c in audience(sem(cgpa='3.75')) if c['key'] == 'cgpa')
            self.assertEqual((chip['kind'], chip['state'], chip['value'], chip['student_action']),
                             ('plain', 'grey', '3.75', 'none'))

    def test_cgpa_blank_or_missing_has_no_chip(self):
        for cgpa in ('', '   ', None):
            with self.subTest(repr(cgpa)):
                self.assertNotIn('cgpa', [c['key'] for c in O.chips_for(sem(cgpa=cgpa))])
                self.assertNotIn('cgpa', [c['key'] for c in S.chips_for(sem(cgpa=cgpa))])

    def test_cgpa_value_is_trimmed(self):
        self.assertEqual(ochip(sem(cgpa=' 3.10 '), 'cgpa')['value'], '3.10')

    def test_the_plain_cgpa_does_not_change_the_pill(self):
        self.assertEqual(O.pill_for(O.chips_for(sem(name_status='partial'))), 'check')


class NoRefSplitTests(SimpleTestCase):
    def test_semester_no_ref_with_a_value_read_is_grey(self):
        doc = sem(name_status='no_ref', nric_status='no_ref')
        self.assertEqual(officer(doc), {'name': 'grey', 'ic_no': 'grey'})
        self.assertEqual(ochip(doc, 'name')['reason'], 'no_ref')
        self.assertEqual(student(doc), {'name': ('grey', 'none'), 'icNo': ('grey', 'none')})

    def test_semester_no_ref_with_nothing_read_is_amber_unreadable(self):
        doc = sem(name='', nric='  ', name_status='no_ref', nric_status='no_ref')
        self.assertEqual(officer(doc), {'name': 'amber', 'ic_no': 'amber'})
        self.assertEqual(ochip(doc, 'ic_no')['reason'], 'unreadable')
        self.assertEqual(student(doc), {'name': ('amber', 'reupload'), 'icNo': ('amber', 'reupload')})

    def test_leaving_no_ref_splits_each_field_on_its_own_value(self):
        doc = lv(school_status='no_ref', name='', name_status='no_ref', nric=None, nric_status='no_ref')
        self.assertEqual(officer(doc), {'school': 'grey', 'name': 'amber', 'ic_no': 'amber',
                                        'behaviour': 'green'})
        self.assertEqual(student(doc)['school'], ('grey', 'none'))
        self.assertEqual(student(doc)['name'], ('amber', 'reupload'))

    def test_a_value_that_is_not_a_string_counts_as_blank(self):
        self.assertEqual(officer(sem(name=123, name_status='no_ref'))['name'], 'amber')

    def test_punctuation_only_counts_as_not_read(self):
        # Review r1: a value with no letter or digit ('-', '.', '  ') is NOT read: amber 'unreadable'.
        for v in ('-', '.', '  ', ' - ', '--', '/'):
            with self.subTest(repr(v)):
                doc = lv(school=v, school_status='no_ref', name=v, name_status='no_ref', nric=v,
                         nric_status='no_ref')
                self.assertEqual(officer(doc), {'school': 'amber', 'name': 'amber', 'ic_no': 'amber',
                                                'behaviour': 'green'})
                self.assertEqual({ochip(doc, k)['reason'] for k in ('school', 'name', 'ic_no')}, {'unreadable'})
                self.assertEqual(student(doc)['school'], ('amber', 'reupload'))
                s = sem(name=v, name_status='no_ref', nric=v, nric_status='no_ref')
                self.assertEqual(officer(s), {'name': 'amber', 'ic_no': 'amber'})

    def test_one_letter_or_digit_counts_as_read(self):
        for v in ('A', '7', '-A-', 'SMK X.', '\u0b85'):
            with self.subTest(repr(v)):
                self.assertEqual(officer(lv(school=v, school_status='no_ref'))['school'], 'grey')
                self.assertEqual(officer(sem(nric=v, nric_status='no_ref'))['ic_no'], 'grey')


class LeavingStateTests(SimpleTestCase):
    def test_every_engine_word_on_school_name_ic_both_screens(self):
        fields = (('school_status', 'school', 'school'), ('name_status', 'name', 'name'),
                  ('nric_status', 'ic_no', 'icNo'))
        for word, state in ID_WORDS.items():
            for status_key, okey, skey in fields:
                with self.subTest(word, key=okey):
                    self.assertEqual(officer(lv(**{status_key: word}))[okey], state)
                    self.assertEqual(student(lv(**{status_key: word}))[skey][0], state)

    def test_behaviour_keeps_todays_colours(self):
        # 'unknown' on a blank rating: nothing read, grey (a READ rating no rule classifies is amber since
        # review r2: test_doc_chips_academic_r2).
        for word, state in {'good': 'green', 'concern': 'amber', 'bad': 'red', 'unknown': 'grey',
                            '': 'grey'}.items():
            with self.subTest(word):
                self.assertEqual(officer(lv(kelakuan='', kelakuan_status=word))['behaviour'], state)
                self.assertEqual(student(lv(kelakuan='', kelakuan_status=word))['behaviour'][0], state)

    def test_all_match_order_and_no_type_chip(self):
        self.assertEqual([c['key'] for c in O.chips_for(lv())], ['school', 'name', 'ic_no', 'behaviour'])
        self.assertEqual([c['key'] for c in S.chips_for(lv())], ['school', 'name', 'icNo', 'behaviour'])

    def test_officer_reason_is_the_engine_word(self):
        doc = lv(school_status='partial', name_status='mismatch', kelakuan_status='concern')
        self.assertEqual([ochip(doc, k)['reason'] for k in ('school', 'name', 'behaviour')],
                         ['partial', 'mismatch', 'concern'])


class LeavingTypeChipTests(SimpleTestCase):
    def test_wrong_type_is_a_red_type_chip_first(self):
        chips = O.chips_for(lv(WRONG))
        self.assertEqual((chips[0]['key'], chips[0]['state'], chips[0]['reason']),
                         ('type', 'red', 'not_school_leaving_cert'))

    def test_wrong_type_caps_school_name_ic_and_behaviour(self):
        # Review r1: the rating was read off a document that is not a school-leaving certificate.
        for word in ('good', 'concern', 'bad', 'unknown', ''):
            with self.subTest(word):
                doc = lv(WRONG, kelakuan_status=word)
                self.assertEqual(officer(doc), {'type': 'red', 'school': 'red', 'name': 'red', 'ic_no': 'red',
                                                'behaviour': 'red'})
                self.assertEqual(ochip(doc, 'school')['reason'], 'not_school_leaving_cert')
                self.assertEqual(ochip(doc, 'behaviour')['reason'], 'not_school_leaving_cert')
                self.assertEqual(student(doc)['behaviour'], ('red', 'reupload'))
        self.assertEqual(A.LEAVING_CAPPED, ('school', 'name', 'ic', 'behaviour'))

    def test_genuine_suspect_and_likely_genuine_show_no_type_chip(self):
        # (any not_* word is red; the serializer serves only not_school_leaving_cert, AUTH_WRONG_TYPE_ONLY)
        for a in (G, auth('suspect'), auth('likely_genuine'), None):
            with self.subTest(a and a['status']):
                self.assertNotIn('type', officer(lv(a)))
                self.assertNotIn('type', student(lv(a)))
                self.assertEqual(officer(lv(a))['school'], 'green')

    def test_switch_off_no_type_chip_no_cap(self):
        with mock.patch.object(A, 'SCHOOL_LEAVING_TYPE_CHIP', False):
            self.assertEqual(officer(lv(WRONG)), {'school': 'green', 'name': 'green', 'ic_no': 'green',
                                                  'behaviour': 'green'})
            self.assertNotIn('type', student(lv(WRONG)))

    def test_switch_on_hides_the_generic_note_off_brings_it_back(self):
        notes = [c for c in S.chips_for(lv(WRONG)) if c['kind'] == 'note']
        self.assertEqual(notes, [])
        with mock.patch.object(A, 'SCHOOL_LEAVING_TYPE_CHIP', False):
            notes = [c['label'] for c in S.chips_for(lv(WRONG)) if c['kind'] == 'note']
        self.assertEqual(notes, ['scholarship.docs.genuineness.note'])

    def test_wrong_type_sample_copy_keeps_its_special_note(self):
        notes = [c['label'] for c in S.chips_for(lv(auth('not_school_leaving_cert', 'sample_document')))
                 if c['kind'] == 'note']
        self.assertEqual(notes, ['scholarship.docs.genuineness.sampleDoc'])


class StudentActionTests(SimpleTestCase):
    def test_name_and_school_red_fix_entry_partial_we_check(self):
        for status_key, key in (('name_status', 'name'), ('school_status', 'school')):
            with self.subTest(key):
                self.assertEqual(student(lv(**{status_key: 'mismatch'}))[key], ('red', 'fix_entry'))
                self.assertEqual(student(lv(**{status_key: 'partial'}))[key], ('amber', 'we_check'))
        self.assertEqual(student(sem(name_status='mismatch'))['name'], ('red', 'fix_entry'))
        self.assertEqual(student(sem(name_status='partial'))['name'], ('amber', 'we_check'))

    def test_name_and_school_blank_on_the_document_reupload(self):
        doc = lv(school='', school_status='no_ref', name='', name_status='no_ref')
        self.assertEqual(student(doc)['school'], ('amber', 'reupload'))
        self.assertEqual(student(doc)['name'], ('amber', 'reupload'))

    def test_ic_red_fix_entry_amber_reupload(self):
        for doc_fn in (sem, lv):
            with self.subTest(doc_fn.__name__):
                self.assertEqual(student(doc_fn(nric_status='mismatch'))['icNo'], ('red', 'fix_entry'))
                self.assertEqual(student(doc_fn(nric_status='partial'))['icNo'], ('amber', 'reupload'))
                self.assertEqual(student(doc_fn(nric='', nric_status='no_ref'))['icNo'], ('amber', 'reupload'))

    def test_type_red_and_the_capped_fields_reupload(self):
        got = student(lv(WRONG, kelakuan_status='bad'))
        self.assertEqual(got, {k: ('red', 'reupload') for k in ('type', 'school', 'name', 'icNo', 'behaviour')})

    def test_behaviour_concern_or_bad_we_check(self):
        self.assertEqual(student(lv(kelakuan_status='concern'))['behaviour'], ('amber', 'we_check'))
        self.assertEqual(student(lv(kelakuan_status='bad'))['behaviour'], ('red', 'we_check'))
        self.assertEqual(student(lv(WRONG, kelakuan_status='bad'))['behaviour'], ('red', 'reupload'))   # capped

    def test_green_grey_and_plain_carry_none(self):
        docs = (sem(), sem(name_status='no_ref', nric_status=''), lv(), lv(kelakuan_status='unknown'),
                lv(school_status='no_ref'))
        for doc in docs:
            for c in S.chips_for(doc):
                if c['state'] in ('green', 'grey') or c['kind'] == 'plain':
                    with self.subTest(doc['doc_type'], key=c['key']):
                        self.assertEqual(c['student_action'], 'none')

    def test_every_amber_and_red_carries_an_action(self):
        docs = (sem(name_status='partial', nric_status='mismatch'), sem(name='', name_status='no_ref'),
                lv(WRONG, kelakuan_status='concern'), lv(school_status='partial', name_status='mismatch'))
        for doc in docs:
            for c in S.chips_for(doc):
                if c['state'] in ('amber', 'red') and c['kind'] == 'fact':
                    with self.subTest(doc['doc_type'], key=c['key']):
                        self.assertIn(c['student_action'], ('reupload', 'fix_entry', 'add_doc', 'we_check'))


class LabelAndPathTests(SimpleTestCase):
    def test_labels_are_the_field_name_in_the_type_family(self):
        self.assertEqual([c['label'] for c in S.chips_for(sem())],
                         ['scholarship.docs.semesterCheck.' + k for k in ('name', 'icNo', 'cgpa')])
        self.assertEqual([c['label'] for c in S.chips_for(lv(WRONG))],
                         ['scholarship.docs.schoolLeavingCheck.' + k
                          for k in ('type', 'school', 'name', 'icNo', 'behaviour')])

    def test_not_read_keeps_todays_path(self):
        for dt in ('semester_result', 'school_leaving_cert'):
            with self.subTest(dt):
                self.assertEqual(O.chips_for({'doc_type': dt}), [])
                self.assertEqual(S.chips_for({'doc_type': dt}), [])
                notes = [c['label'] for c in S.chips_for({'doc_type': dt, 'authenticity': auth('suspect')})]
                self.assertEqual(notes, ['scholarship.docs.genuineness.note'])

    def test_a_check_that_is_not_an_object_keeps_todays_path(self):
        for dt, field in (('semester_result', 'semester_check'), ('school_leaving_cert', 'school_leaving_check')):
            for junk in ('junk', ['x'], 7, True):
                with self.subTest(dt, junk=junk):
                    self.assertEqual(O.chips_for({'doc_type': dt, field: junk}), [])
                    self.assertEqual(S.chips_for({'doc_type': dt, field: junk}), [])

    def test_semester_keeps_its_genuineness_note(self):
        notes = [c['label'] for c in S.chips_for(sem(auth('suspect'))) if c['kind'] == 'note']
        self.assertEqual(notes, ['scholarship.docs.genuineness.note'])
        notes = [c['label'] for c in S.chips_for(sem(auth('suspect', 'sample_document'))) if c['kind'] == 'note']
        self.assertEqual(notes, ['scholarship.docs.genuineness.sampleDoc'])

    def test_junk_values_never_raise(self):
        junk = (None, 7, ['x'], {'a': 1}, True, '  ')
        for v in junk:
            for k in ('name', 'nric', 'cgpa', 'name_status', 'nric_status'):
                with self.subTest(k, v=v):
                    O.chips_for(sem(**{k: v}))
                    S.chips_for(sem(**{k: v}))
            for k in ('school', 'school_status', 'kelakuan_status', 'nric_status'):
                with self.subTest(k, v=v):
                    O.chips_for(lv(**{k: v}))
                    S.chips_for(lv(**{k: v}))
            with self.subTest('authenticity', v=v):
                O.chips_for(lv(v))
                S.chips_for(lv(v))
