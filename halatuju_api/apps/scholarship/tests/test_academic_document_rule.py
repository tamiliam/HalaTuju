"""Request #90 P2b1: the document-grades helper (``academic_document_rule``), SHADOW only. True = Rule not met
on a value the document PRINTS (even the best case fails), False = the worst case passes, None = cannot say.
Synthetic stand-ins only: no database, no storage, no network."""
from types import SimpleNamespace as NS

from django.test import SimpleTestCase

from apps.scholarship import academic_document_rule as R
from apps.scholarship import criteria

SUBJECTS = ('BAHASA MELAYU', 'BAHASA INGGERIS', 'MATEMATIK', 'SEJARAH', 'SAINS', 'FIZIK', 'KIMIA', 'BIOLOGI')
#: The slip prints its total as a Malay cardinal; the readers know six and up (``_MALAY_NUM``).
TOTAL_WORDS = {6: 'ENAM', 7: 'TUJUH', 8: 'LAPAN'}
SIX = 6


def _profile(held='spm', **kw):
    base = dict(results_exam_type=held, completed_qualifications=[held], exam_type=held, grades={},
                spm_prereq_grades={}, stpm_grades={}, stpm_cgpa=None, higher_cgpa=None, higher_koko=None)
    return NS(**{**base, **kw})


def _app(tree, held='spm', **profile_kw):
    return NS(cohort=NS(id=1, code='t', criteria=tree), profile=_profile(held, **profile_kw))


def _results(mode, *groups):
    return {'section': 'results', mode: list(groups)}


def _spm(n, grade='C'):
    return {'route': 'spm', 'all': [{'test': 'grade_count', 'at_least': n, 'grade_or_better': grade}]}


def _post(floor):
    return {'route': 'post_spm', 'all': [{'test': 'min_pngk', 'value': floor}]}


def _merit(test, value):
    return {'section': 'merit', 'all': [{'test': test, 'value': value}]}


def _tree(*sections):
    t = {'all': list(sections)}
    assert criteria.validate_tree(t) == [], criteria.validate_tree(t)
    return t


def _slip(grades, total='known', verdict='ok'):
    """An SPM slip read: one row per grade (None = a row with no readable grade)."""
    rows = [{'subject': SUBJECTS[i], 'grade': g or ''} for i, g in enumerate(grades)]
    fields = {'results': rows}
    if total is not None:
        n = len(grades) if total == 'known' else total
        fields['_debug_rows'] = [f'JUMLAH MATA PELAJARAN : {TOTAL_WORDS[n]}']
    return NS(vision_fields={'student_verdict': verdict, 'fields': fields})


def _higher(cgpa, kind='stpm', label='PNGK', verdict='ok'):
    return NS(vision_fields={'student_verdict': verdict, 'fields': {
        'results_kind_detected': kind, 'cgpa': cgpa, 'cgpa_label': label}})


class SlipReadTests(SimpleTestCase):
    def test_the_printed_total_is_read_off_the_stored_page(self):
        rows, total = R.slip_grade_rows(_slip(['A', 'B', None, 'A', 'A', 'A'], total=8))
        self.assertEqual(total, 8)
        self.assertEqual(rows, [('A', 'A'), ('B', 'B'), (None, None)] + [('A', 'A')] * 3)

    def test_letter_and_band_that_disagree_give_a_best_and_a_worst(self):
        doc = NS(vision_fields={'student_verdict': 'ok', 'fields': {'results': [
            {'subject': 'MATEMATIK', 'grade': 'A', 'band': 'KEPUJIAN'}]}})
        (best, worst), = R.slip_grade_rows(doc)[0]
        self.assertEqual(criteria.GRADES.index(best), criteria.GRADES.index('A'))
        self.assertGreater(criteria.GRADES.index(worst), criteria.GRADES.index(best))

    def test_a_slip_not_read_shows_nothing(self):
        for verdict in ('', 'review_manually', 'wrong_doc', 'unreadable'):
            self.assertEqual(R.slip_grade_rows(_slip(['D'] * SIX, verdict=verdict)), (None, None))
        self.assertEqual(R.slip_grade_rows(None), (None, None))


class SpmGradeCountTests(SimpleTestCase):
    def setUp(self):
        self.tree = _tree(_results('own', _spm(5)))

    def test_every_printed_row_fails_and_the_total_is_known(self):
        self.assertIs(R.document_rule_answer(_app(self.tree), _slip(['D'] * SIX)), True)

    def test_every_printed_row_passes(self):
        self.assertIs(R.document_rule_answer(_app(self.tree), _slip(['A'] * SIX)), False)

    def test_an_unknown_total_is_best_case_so_never_true(self):
        self.assertIsNone(R.document_rule_answer(_app(self.tree), _slip(['D'] * 5, total=None)))

    def test_a_short_read_counts_the_missed_rows_as_best_case(self):
        tree = _tree(_results('own', _spm(3)))
        self.assertIs(R.document_rule_answer(_app(tree), _slip(['D'] * SIX, total=8)), True)   # 2 missed rows as A+ < 3
        tree = _tree(_results('own', _spm(2)))
        self.assertIsNone(R.document_rule_answer(_app(tree), _slip(['D'] * SIX, total=8)))

    def test_a_row_with_no_readable_grade_is_best_then_worst(self):
        tree = _tree(_results('own', _spm(1)))
        self.assertIsNone(R.document_rule_answer(_app(tree), _slip(['D'] * 5 + [None])))

    def test_no_slip_is_never_true(self):
        self.assertIsNone(R.document_rule_answer(_app(self.tree), None))

    def test_typed_grades_that_differ_do_not_count_when_the_slip_passes(self):
        app = _app(self.tree, grades={'bm': 'D', 'eng': 'D'})
        self.assertIs(R.document_rule_answer(app, _slip(['A'] * SIX)), False)


class StpmPngkTests(SimpleTestCase):
    def setUp(self):
        self.tree = _tree(_results('own', _post(3.0)))

    def test_a_printed_pngk_below_the_floor(self):
        self.assertIs(R.document_rule_answer(_app(self.tree, 'stpm'), None, _higher('2.50')), True)

    def test_a_printed_pngk_at_the_floor(self):
        self.assertIs(R.document_rule_answer(_app(self.tree, 'stpm'), None, _higher('3.00')), False)

    def test_the_typed_pngk_or_grades_are_never_read(self):
        app = _app(self.tree, 'stpm', stpm_cgpa=1.5)
        app.profile.stpm_grades = {'PA': 'D', 'ECO': 'D', 'BIO': 'D', 'CHE': 'D'}
        self.assertIs(R.document_rule_answer(app, None, _higher('3.50')), False)

    def test_a_semester_gpa_only_is_not_shown(self):
        for label in ('PNG', 'GPA', ''):
            self.assertIsNone(R.document_rule_answer(_app(self.tree, 'stpm'), None, _higher('2.10', label=label)))

    def test_another_kind_or_no_read_is_not_shown(self):
        app = _app(self.tree, 'stpm')
        self.assertIsNone(R.document_rule_answer(app, None, _higher('2.10', kind='matric')))
        self.assertIsNone(R.document_rule_answer(app, None, _higher('2.10', verdict='review_manually')))
        self.assertIsNone(R.document_rule_answer(app, None, None))


class HigherCgpaTests(SimpleTestCase):
    def test_a_diploma_cgpa_below_the_floor(self):
        tree = _tree(_results('own', _post(3.0)))
        self.assertIs(R.document_rule_answer(_app(tree, 'diploma'), None, _higher('2.90', 'diploma', 'CGPA')), True)
        self.assertIs(R.document_rule_answer(_app(tree, 'diploma'), None, _higher('3.10', 'diploma', 'CGPA')), False)

    def test_matric_co_curriculum_not_printed_ranges_0_to_10(self):
        tree = _tree(_results('own', _post(3.1)))
        app = _app(tree, 'matric')
        # 0.9 x 3.20 + 0.4 = 3.28 passes; 0.9 x 3.20 + 0 = 2.88 fails: cannot say.
        self.assertIsNone(R.document_rule_answer(app, None, _higher('3.20', 'matric', 'PNGK/CGPA')))
        # 0.9 x 2.50 + 0.4 = 2.65: even the best case fails.
        self.assertIs(R.document_rule_answer(app, None, _higher('2.50', 'matric', 'PNGK/CGPA')), True)
        # 0.9 x 3.60 = 3.24: even the worst case passes.
        self.assertIs(R.document_rule_answer(app, None, _higher('3.60', 'matric', 'PNGK/CGPA')), False)


class MeritTests(SimpleTestCase):
    def test_post_spm_merit_shown_and_failing_even_with_full_co_curriculum(self):
        tree = _tree(_merit('min_merit', 80))
        # (0.9 x 3.00 + 0.4) / 4 x 100 = 77.5 < 80.
        self.assertIs(R.document_rule_answer(_app(tree, 'stpm'), None, _higher('3.00')), True)

    def test_post_spm_merit_shown_and_passing_with_no_co_curriculum(self):
        tree = _tree(_merit('min_merit', 80))
        self.assertIs(R.document_rule_answer(_app(tree, 'stpm'), None, _higher('3.90')), False)   # 87.75

    def test_post_spm_merit_not_shown(self):
        tree = _tree(_merit('min_merit', 80))
        self.assertIsNone(R.document_rule_answer(_app(tree, 'stpm'), None, None))
        self.assertIsNone(R.document_rule_answer(_app(tree, 'stpm'), None, _higher('3.00', label='GPA')))

    def test_the_spm_upu_merit_is_never_true(self):
        tree = _tree(_merit('min_upu_merit', 99))
        self.assertIsNone(R.document_rule_answer(_app(tree), _slip(['G'] * SIX)))
        self.assertIsNone(R.document_rule_answer(_app(tree), _slip(['A+'] * SIX)))


class ModeTests(SimpleTestCase):
    def test_own_any_all_for_an_stpm_holder_with_no_slip(self):
        low = _higher('2.50')
        own = _tree(_results('own', _post(3.0), _spm(5)))
        self.assertIs(R.document_rule_answer(_app(own, 'stpm'), None, low), True)
        any_ = _tree(_results('any', _post(3.0), _spm(5)))
        self.assertIsNone(R.document_rule_answer(_app(any_, 'stpm'), None, low))    # the SPM door is not shown
        all_ = _tree(_results('all', _post(3.0), _spm(5)))
        self.assertIs(R.document_rule_answer(_app(all_, 'stpm'), None, low), True)

    def test_any_with_both_documents_failing(self):
        tree = _tree(_results('any', _post(3.0), _spm(5)))
        self.assertIs(R.document_rule_answer(_app(tree, 'stpm'), _slip(['D'] * SIX), _higher('2.50')), True)
        self.assertIs(R.document_rule_answer(_app(tree, 'stpm'), _slip(['A'] * SIX), _higher('2.50')), False)

    def test_a_route_failure_is_not_a_document_value(self):
        tree = _tree(_results('own', _post(3.0)))          # an SPM holder fails this whatever she shows
        self.assertIsNone(R.document_rule_answer(_app(tree, 'spm'), _slip(['A+'] * SIX)))


class GuardTests(SimpleTestCase):
    def test_no_criteria_passes(self):
        self.assertIs(R.document_rule_answer(_app({'all': []}), _slip(['G'] * SIX)), False)

    def test_a_refused_stored_tree_cannot_say(self):
        with self.assertLogs('apps.scholarship.criteria', level='ERROR'):
            self.assertIsNone(R.document_rule_answer(_app({'bogus': 1}), _slip(['G'] * SIX)))

    def test_no_intake_cannot_say(self):
        self.assertIsNone(R.document_rule_answer(NS(cohort=None, profile=_profile()), _slip(['G'] * SIX)))

    def test_a_red_name_or_type_cannot_say(self):
        tree = _tree(_results('own', _spm(5)))
        for field in ('name', 'type'):
            rows = [(field, 'not', 'mismatch', False), ('results', 'verified', 'match', False)]
            self.assertIsNone(R.document_rule_answer(_app(tree), _slip(['D'] * SIX), rows=rows))
        amber = [('name', 'partial', 'partial', False)]
        self.assertIs(R.document_rule_answer(_app(tree), _slip(['D'] * SIX), rows=amber), True)

    def test_any_document_still_being_read_cannot_say(self):
        """Review r1 nit 3: a card with any entry waiting is never Rule not met (nor judged a pass)."""
        tree = _tree(_results('own', _spm(5)))
        self.assertIsNone(R.document_rule_answer(_app(tree), _slip(['D'] * SIX), waiting=True))
        self.assertIsNone(R.document_rule_answer(_app(tree), _slip(['A'] * SIX), waiting=True))
        stpm = _tree(_results('own', _post(3.0)))
        self.assertIsNone(R.document_rule_answer(_app(stpm, 'stpm'), None, _higher('2.50'), waiting=True))
        self.assertIs(R.document_rule_answer(_app(tree), _slip(['D'] * SIX), waiting=False), True)

    def test_the_stand_in_holds_what_the_student_holds_and_is_never_a_model(self):
        for held in ('spm', 'stpm', 'matric', 'asasi', 'diploma'):
            p = R._stand_in(held, {'r0': 'A'}, 3.0, 5.0)
            self.assertEqual(criteria.courses_public.results_held(p), held)
            self.assertFalse(hasattr(p, 'save'))
