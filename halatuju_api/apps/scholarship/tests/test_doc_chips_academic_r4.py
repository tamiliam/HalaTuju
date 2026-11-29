"""Chip Sprint 5 review round 4 (Academic, owner Q3 a), PRESENTING only.

A read our AI service deferred ('review_manually', no fields; ``read_errors.deferred_by_us``) still has a
genuineness score: it comes from the page text, not the AI read. Before Sprint 5 the officer saw its red or
suspect Type chip; review r2 hid it. Round 4 keeps ONLY the Type row on a deferred read, by the same rule
as a read document (``doc_chips_academic.type_rows``), and serves no other chip:

- results slip / higher results: red on not_*, amber on suspect, amber final_owed;
- school-leaving certificate: red on a wrong type only (Q1 a); no Type on suspect;
- semester result: no Type chip, so nothing changes.

The student then takes the academic chips (red reupload, amber suspect we_check, final_owed add_doc) and
the generic note gives way to the Type chip (Q2 a; the special notes stay). With no Type row the student
keeps today's not-read path (never "upload again").

All values are invented."""
from django.test import SimpleTestCase

from apps.scholarship import doc_chips as O, doc_chips_academic as A, doc_chips_student as S

from apps.scholarship.tests.test_doc_chips_academic_r2 import auth, blank_docs, deferred, higher, lv, slip

WRONG = {'results_slip': 'not_results_slip', 'higher_results': 'not_higher_results',
         'school_leaving_cert': 'not_school_leaving_cert'}


def doc(dt, a):
    return deferred(blank_docs(a)[dt])


def facts(chips):
    return [(c['key'], c['state'], c['reason']) for c in chips if c['kind'] == 'fact']


def student(d):
    return [(c['key'], c['state'], c['student_action']) for c in S.chips_for(d) if c['kind'] == 'fact']


def notes(d):
    return [c['label'] for c in S.chips_for(d) if c['kind'] == 'note']


def todays_path(d):
    return S._listed(d) + S._genuineness_note(d)


class WrongTypeTests(SimpleTestCase):
    """deferred + not_*: one red Type and nothing else, on both screens."""

    def test_one_red_type_for_the_officer(self):
        for dt, word in WRONG.items():
            with self.subTest(dt):
                chips = O.chips_for(doc(dt, auth(word)))
                self.assertEqual(facts(chips), [('type', 'red', word)])
                self.assertEqual(len(chips), 1)
                self.assertEqual(O.pill_for(chips), 'problem')

    def test_one_red_type_reupload_for_the_student(self):
        for dt, word in WRONG.items():
            with self.subTest(dt):
                d = doc(dt, auth(word))
                self.assertEqual(student(d), [('type', 'red', 'reupload')])
                self.assertEqual(notes(d), [])                     # Q2 a: the generic note gives way
                self.assertEqual(S.pill_for(S.chips_for(d)), 'problem')
                self.assertTrue(A.serves_chips(d))

    def test_nothing_is_capped_because_nothing_else_is_served(self):
        for dt, word in WRONG.items():
            with self.subTest(dt):
                self.assertEqual([c['key'] for c in S.chips_for(doc(dt, auth(word)))], ['type'])

    def test_the_label_is_the_types_own_family(self):
        for dt, family in (('results_slip', 'slipCheck'), ('higher_results', 'slipCheck'),
                           ('school_leaving_cert', 'schoolLeavingCheck')):
            with self.subTest(dt):
                got = S.chips_for(doc(dt, auth(WRONG[dt])))
                self.assertEqual(got[0]['label'], 'scholarship.docs.' + family + '.type')


class SuspectTests(SimpleTestCase):
    """deferred + suspect: one amber Type (slip, higher); the student is told we check, never upload again."""

    def test_one_amber_type_we_check(self):
        for dt in ('results_slip', 'higher_results'):
            with self.subTest(dt):
                d = doc(dt, auth('suspect'))
                self.assertEqual(facts(O.chips_for(d)), [('type', 'amber', 'suspect')])
                self.assertEqual(O.pill_for(O.chips_for(d)), 'check')
                self.assertEqual(student(d), [('type', 'amber', 'we_check')])
                self.assertEqual(notes(d), [])
                self.assertEqual(S.pill_for(S.chips_for(d)), 'check')

    def test_a_read_suspect_slip_still_asks_for_a_reupload(self):
        # Only the deferred read changes: the read document keeps its Sprint 5 action.
        self.assertEqual(A.student_action('type', 'amber', 'suspect', False), 'reupload')
        self.assertEqual(A.student_action('type', 'amber', 'suspect', False, deferred=True), 'we_check')
        self.assertEqual(A.student_action('type', 'red', 'not_results_slip', False, deferred=True), 'reupload')
        # Web review r1: the same through chips_for, on a read slip (not deferred).
        self.assertEqual(student(slip(auth('suspect')))[0], ('type', 'amber', 'reupload'))

    def test_the_leaving_cert_has_no_type_on_suspect_so_today_path_stays(self):
        d = doc('school_leaving_cert', auth('suspect'))
        self.assertEqual(O.chips_for(d), [])
        self.assertEqual(S.chips_for(d), todays_path(d))
        self.assertFalse(A.serves_chips(d))
        self.assertEqual({c['student_action'] for c in S.chips_for(d)}, {'none'})

    def test_a_special_note_stays_beside_the_type(self):
        d = doc('higher_results', auth('suspect', 'matric_offer_letter'))
        self.assertEqual(student(d), [('type', 'amber', 'we_check')])
        self.assertEqual(notes(d), ['scholarship.docs.genuineness.notResults'])


class FinalOwedTests(SimpleTestCase):
    """deferred + final_owed: amber add_doc, as on a read document; the "ask for the final" note stays."""

    def test_amber_add_doc(self):
        for dt in ('results_slip', 'higher_results'):
            with self.subTest(dt):
                d = doc(dt, auth('final_owed', 'matric_result_slip'))
                self.assertEqual(facts(O.chips_for(d)), [('type', 'amber', 'final_owed')])
                self.assertEqual(student(d), [('type', 'amber', 'add_doc')])
                self.assertEqual(notes(d), ['scholarship.docs.genuineness.askFinal'])

    def test_the_leaving_cert_has_no_final_owed_type(self):
        d = doc('school_leaving_cert', auth('final_owed'))
        self.assertEqual(O.chips_for(d), [])
        self.assertEqual(S.chips_for(d), todays_path(d))


class NoTypeTests(SimpleTestCase):
    """deferred + genuine (or no signal): no chips; the student keeps today's path. Semester: unchanged."""

    def test_genuine_has_no_chips_and_todays_student_path(self):
        for a in (None, auth('genuine'), auth('likely_genuine'), auth('')):
            for dt in ('results_slip', 'higher_results', 'school_leaving_cert', 'semester_result'):
                with self.subTest(dt, a=a):
                    d = doc(dt, a)
                    self.assertEqual(O.chips_for(d), [])
                    self.assertEqual(O.pill_for(O.chips_for(d)), 'unread')
                    self.assertEqual(S.chips_for(d), todays_path(d))
                    self.assertFalse(A.serves_chips(d))

    def test_the_semester_result_is_unchanged_whatever_its_genuineness(self):
        for word in ('not_semester_result', 'suspect', 'final_owed'):
            with self.subTest(word):
                d = dict(doc('semester_result', None), authenticity=auth(word))
                self.assertEqual(O.chips_for(d), [])
                self.assertEqual(S.chips_for(d), todays_path(d))
                self.assertEqual(A.type_rows(d), [])

    def test_no_check_object_is_still_not_read(self):
        for dt, field in (('results_slip', 'academic_check'), ('higher_results', 'higher_check'),
                          ('school_leaving_cert', 'school_leaving_check')):
            with self.subTest(dt):
                d = dict(doc(dt, auth(WRONG[dt])), **{field: None})
                self.assertEqual(O.chips_for(d), [])
                self.assertEqual(S.chips_for(d), todays_path(d))

    def test_no_exam_tag_and_no_plain_value_on_a_deferred_read(self):
        d = deferred(dict(blank_docs(auth('suspect'))['results_slip']))
        d['academic_check'] = dict(d['academic_check'], exam='SPM')
        self.assertEqual([c['key'] for c in S.chips_for(d)], ['type'])
        sem = deferred(blank_docs()['semester_result'])
        sem['semester_check'] = dict(sem['semester_check'], cgpa='3.50')
        self.assertEqual(O.chips_for(sem), [])


class ReadDocumentsUnchangedTests(SimpleTestCase):
    """The refactor (``type_rows`` as the head of every row list) changes no read document."""

    def test_a_read_wrong_type_still_caps(self):
        self.assertEqual([s for _k, s, _r in facts(O.chips_for(slip(auth('not_results_slip'))))],
                         ['red'] * 4)
        self.assertEqual([s for _k, s, _r in facts(O.chips_for(higher(auth('not_higher_results'))))],
                         ['red'] * 5)
        self.assertEqual([s for _k, s, _r in facts(O.chips_for(lv(auth('not_school_leaving_cert'))))],
                         ['red'] * 5)
        self.assertEqual(facts(O.chips_for(lv(auth('suspect'))))[0][0], 'school')

    def test_every_amber_and_red_student_chip_carries_an_action(self):
        for dt in ('results_slip', 'higher_results', 'school_leaving_cert'):
            for word in (WRONG[dt], 'suspect', 'final_owed'):
                for c in S.chips_for(doc(dt, auth(word))):
                    with self.subTest(dt, word=word, key=c['key']):
                        if c['state'] in ('amber', 'red') and c['kind'] == 'fact':
                            self.assertIn(c['student_action'], ('reupload', 'add_doc', 'we_check'))
                        else:
                            self.assertEqual(c['student_action'], 'none')
