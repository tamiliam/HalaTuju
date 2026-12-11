"""#807 (owner 1 Dec 2026, chip colour only): the optional SPM slip of a tertiary holder, read short.

Case 807: a Diploma holder typed the compulsory four; the slip read caught four graded rows and missed
English. The tertiary route keeps the engine word Subjects 'match' (the verdict, the doc match and the
promotion read it, and they must not move). The CHIP turns Subjects amber, with the SPM route's
'pending' reason, only when the read is short AND a typed subject went unchecked (``subjects_short``).
All values are invented.
"""
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship import academic_engine, doc_chips as O, doc_chips_student as S
from apps.scholarship.academic_engine import student_slip_check
from apps.scholarship.help_engine import verdict_for_document
from apps.scholarship.resolution import doc_match_verdict
from apps.scholarship.services.blockers import document_red_blockers, document_unreadable_blockers
from apps.scholarship.slip_coach import coach_detail
from apps.scholarship.verdict_ladder import _academic_red_chips
from apps.scholarship.tests.test_slip_check_matrix import (
    CORE_ROWS, CORE_TYPED, DEGREE, DIPLOMA_HELD, GENUINE, POST_SPM, SHORT_ROWS, SPM_HELD, _academic, _app,
    _doc, cgpa_read, spm_read)

HELD = {**DIPLOMA_HELD, 'spm_prereq_grades': CORE_TYPED}
#: The 807 shape: four graded rows, English not among them.
READ_807 = [r for r in CORE_ROWS if r['subject'] != 'BAHASA INGGERIS'] + [{'subject': 'FIZIK', 'grade': 'A'}]
G = {'status': 'genuine', 'reason': '', 'doc_seen': ''}


def _payload(chk, a=G):
    return {'doc_type': 'results_slip', 'academic_check': chk, 'authenticity': a}


def _officer(doc):
    return {c['key']: (c['state'], c['reason']) for c in O.chips_for(doc) if c['kind'] == 'fact'}


def _student(doc):
    return {c['key']: (c['state'], c['student_action']) for c in S.chips_for(doc) if c['kind'] == 'fact'}


def _without_flag(doc):
    chk = dict(student_slip_check(doc))
    chk.pop('subjects_short', None)
    return chk


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class TertiaryShortRead807(TestCase):
    def _case(self, rows, printed=None):
        app = _app(HELD, DEGREE)
        slip = _doc(app, 'results_slip', spm_read(rows, printed), GENUINE)
        _doc(app, 'higher_results', cgpa_read('diploma', '3.20'), GENUINE)
        return app, slip

    def test_the_engine_word_stays_and_the_flag_is_set(self):
        _, slip = self._case(READ_807)
        chk = student_slip_check(slip)
        self.assertEqual((chk['subjects'], chk['results'], chk['subjects_short']), ('match', 'pending', True))

    def test_the_807_chip_is_amber_on_both_screens(self):
        _, slip = self._case(READ_807)
        doc = _payload(student_slip_check(slip))
        self.assertEqual(_officer(doc)['subjects'], ('amber', 'pending'))
        self.assertEqual(_student(doc)['subjects'][0], 'amber')
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'check')

    def test_without_the_flag_the_chip_was_green(self):
        # The bug: before #807 the same check drew a green Subjects beside an amber Results.
        _, slip = self._case(READ_807)
        self.assertEqual(_officer(_payload(_without_flag(slip)))['subjects'][0], 'green')

    def test_no_verdict_doc_match_or_ladder_moves(self):
        # Every reader imports student_slip_check inside its function, so the patch reaches them all.
        app, slip = self._case(READ_807)

        def readers():
            return (_academic(app), doc_match_verdict(slip), verdict_for_document(slip), _academic_red_chips(app),
                    document_red_blockers(app), document_unreadable_blockers(app),
                    coach_detail(slip, 'slip_grade_mismatch'))

        before = readers()
        with mock.patch.object(academic_engine, 'student_slip_check', _without_flag):
            self.assertEqual(readers(), before)
        fact = before[0]
        # Key doc v1.2, Academic "Each student on their own result: the student's highest result" and principle 9
        # (a document the gift's rule does not read costs 0): the clean higher results decide, 0 = Certain. The
        # SPM prerequisite is the course's, not the gift's rule; the reason line still reaches the officer.
        self.assertEqual((fact['status'], fact['band']), ('verified', 'certain'))
        self.assertIn('academic_grades_unchecked', {i['code'] for i in fact['unresolved']})

    def test_a_short_read_that_caught_every_typed_subject_stays_green(self):
        # The slip prints six rows, the read reached four: every typed subject caught, nothing unchecked.
        _, slip = self._case(CORE_ROWS, printed=6)
        chk = student_slip_check(slip)
        self.assertEqual((chk['subjects'], chk['subjects_short']), ('match', False))
        self.assertEqual(_officer(_payload(chk))['subjects'][0], 'green')

    def test_a_full_read_stays_green(self):
        _, slip = self._case(CORE_ROWS)
        chk = student_slip_check(slip)
        self.assertEqual((chk['subjects'], chk['results'], chk['subjects_short']), ('match', 'match', False))
        self.assertEqual(_officer(_payload(chk))['subjects'][0], 'green')

    def test_nothing_checked_stays_grey(self):
        # Only English read: no typed subject grade-checked, so nothing was compared (6 Nov review 3).
        _, slip = self._case([{'subject': 'BAHASA INGGERIS', 'grade': ''}])
        chk = student_slip_check(slip)
        self.assertEqual(chk['subjects'], 'not_compared')
        self.assertEqual(_officer(_payload(chk))['subjects'][0], 'grey')


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class SpmRouteShortReadUnchanged(TestCase):
    def test_the_spm_route_short_read_chip_is_as_before(self):
        # The SPM route already says 'pending' on a short read: the flag adds nothing there.
        app = _app(SPM_HELD, POST_SPM)
        slip = _doc(app, 'results_slip', spm_read(SHORT_ROWS), GENUINE)
        chk = student_slip_check(slip)
        self.assertEqual((chk['subjects'], chk['subjects_short']), ('pending', True))
        self.assertEqual(_officer(_payload(chk)), _officer(_payload(_without_flag(slip))))
        self.assertEqual(_officer(_payload(chk))['subjects'], ('amber', 'pending'))


class SubjectsShortChipRule(SimpleTestCase):
    """The chip rule alone, on invented payloads."""

    def _chk(self, **c):
        return {'name': 'match', 'subjects': 'match', 'results': 'pending', 'slip_count': 4,
                'exam': 'SPM', 'exam_year': '2025', 'exam_year_status': 'current', **c}

    def test_only_subjects_turns_amber(self):
        got = _officer(_payload(self._chk(subjects_short=True, results='match')))
        self.assertEqual((got['name'], got['subjects'], got['results']),
                         (('green', 'match'), ('amber', 'pending'), ('green', 'match')))

    def test_the_student_action_is_the_spm_short_read_action(self):
        tertiary = _student(_payload(self._chk(subjects_short=True)))['subjects']
        spm = _student(_payload(self._chk(subjects='pending')))['subjects']
        self.assertEqual(tertiary, spm)

    def test_the_flag_needs_true_a_read_and_a_match(self):
        for c, state in (({'subjects_short': 'yes'}, 'green'), ({'subjects_short': 1}, 'green'),
                         ({'subjects_short': True, 'slip_count': 0}, 'green'),
                         ({'subjects_short': True, 'subjects': 'mismatch'}, 'red'),
                         ({'subjects_short': True, 'subjects': 'not_compared'}, 'grey'),
                         ({'subjects_short': False}, 'green'), ({}, 'green')):
            with self.subTest(c):
                self.assertEqual(_officer(_payload(self._chk(**c)))['subjects'][0], state)

    def test_a_wrong_document_still_caps_red(self):
        doc = _payload(self._chk(subjects_short=True), {'status': 'not_results_slip', 'reason': '', 'doc_seen': ''})
        self.assertEqual(_officer(doc)['subjects'][0], 'red')
