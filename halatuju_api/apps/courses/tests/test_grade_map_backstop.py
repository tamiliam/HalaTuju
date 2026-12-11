"""Data Safety S1 v2: a save never wipes a whole group of stored grades by leaving it out.

The rule is `apps/courses/grade_map_backstop.py` (run first in `ProfileUpdateSerializer.validate`);
the plan is `docs/plans/data-safety-s1-plan.md` ("S1 v2", item 5). Driven through the real sync door
(every source) and PUT /profile/.
"""
import re
from pathlib import Path

import pytest
from django.test import RequestFactory

from apps.courses import grade_map_backstop as backstop
from apps.courses.models import StudentProfile
from apps.courses.views import ProfileSyncView, ProfileView
from apps.scholarship.tests.factories import make_application, make_student

CORE = {'bm': 'A', 'eng': 'B+', 'hist': 'B', 'math': 'A-'}
STREAM = {'phy': 'A', 'chem': 'B', 'bio': 'B+', 'addmath': 'C'}
EIGHT = {**CORE, **STREAM}
STPM5 = {'PA': 'B', 'MATH_T': 'B+', 'PHYSICS': 'B', 'CHEMISTRY': 'A-', 'BIOLOGY': 'C'}


def _call(view, method, data, uid):
    request = getattr(RequestFactory(), method)('/api/v1/profile/', data=data,
                                                content_type='application/json')
    request.user_id = uid
    request.data = data
    return getattr(view(), method)(request)


def _sync(student, data, source=None):
    data = dict(data, **({'sync_source': source} if source else {}))
    assert _call(ProfileSyncView, 'post', data, student.pk).status_code == 200
    return StudentProfile.objects.get(pk=student.pk)


def _put(student, data):
    assert _call(ProfileView, 'put', dict(data), student.pk).status_code == 200
    return StudentProfile.objects.get(pk=student.pk)


def _stpm_student(**kw):
    return make_student(exam_type='stpm', results_exam_type='stpm', stpm_grades=dict(STPM5),
                        completed_qualifications=['stpm'], spm_prereq_grades=dict(EIGHT),
                        spm_elective_subjects=['addmath'], spm_stream='science', **kw)


def test_core_keys_match_the_web():
    """`SPM_CORE_KEYS` mirrors subjects.ts (`core: true` and `SPM_PREREQ_COMPULSORY`)."""
    web = (Path(__file__).resolve().parents[4] / 'halatuju-web/src/lib/subjects.ts').read_text()
    core = set(re.findall(r"\{ id: '(\w+)', core: true \}", web))
    block = re.search(r'export const SPM_PREREQ_COMPULSORY = \[(.*?)\]', web, re.S).group(1)
    assert core == set(re.findall(r"id: '(\w+)'", block)) == set(backstop.SPM_CORE_KEYS)


@pytest.mark.django_db
class TestSpmPrereqGrades:
    @pytest.mark.parametrize('source', [None, 'signin', 'page'])
    def test_the_deletion_repro_keeps_all_eight(self, source):
        """Stored 8, a page that showed blank stream slots sends the 4 core: 8 kept."""
        student = _stpm_student()
        p = _sync(student, {'spm_prereq_grades': dict(CORE), 'spm_elective_subjects': [],
                            'spm_stream': ''}, source)
        assert p.spm_prereq_grades == EIGHT
        assert (p.spm_elective_subjects, p.spm_stream) == (['addmath'], 'science')

    def test_after_submit_a_page_save_keeps_them_and_takes_the_new_core_grade(self):
        student = _stpm_student()
        make_application('profile_complete', student=student)
        p = _sync(student, {'spm_prereq_grades': {**CORE, 'bm': 'A+'}}, 'page')
        assert p.spm_prereq_grades == {**EIGHT, 'bm': 'A+'}

    def test_put_keeps_them_too(self):
        assert _put(_stpm_student(), {'spm_prereq_grades': dict(CORE)}).spm_prereq_grades == EIGHT

    @pytest.mark.parametrize('source', [None, 'signin', 'page'])
    def test_a_new_stream_does_not_bring_the_old_stream_grades_back(self, source):
        """Review round 1: science -> arts deletes the science grades; Save needs only the core."""
        student = _stpm_student()
        p = _sync(student, {'spm_prereq_grades': dict(CORE), 'spm_elective_subjects': [],
                            'spm_stream': 'arts'}, source)
        if source == 'signin':                                  # fill-only: nothing replaced
            assert (p.spm_prereq_grades, p.spm_stream) == (EIGHT, 'science')
        else:
            assert (p.spm_prereq_grades, p.spm_stream) == (CORE, 'arts')

    def test_the_same_stream_still_keeps_them(self):
        p = _sync(_stpm_student(), {'spm_prereq_grades': dict(CORE), 'spm_stream': 'Science'},
                  'page')
        assert (p.spm_prereq_grades, p.spm_stream) == (EIGHT, 'science')

    def test_a_deliberate_swap_of_one_stream_subject_replaces(self):
        swapped = {**CORE, 'phy': 'A', 'chem': 'B', 'bio': 'B+', 'ekonomi': 'A'}
        p = _sync(_stpm_student(), {'spm_prereq_grades': swapped}, 'page')
        assert p.spm_prereq_grades == swapped

    def test_a_deliberate_drop_of_one_stream_subject_replaces(self):
        seven = {k: v for k, v in EIGHT.items() if k != 'addmath'}
        assert _sync(_stpm_student(), {'spm_prereq_grades': seven}, 'page').spm_prereq_grades == seven

    def test_an_empty_map_is_a_whole_clear(self):
        assert _sync(_stpm_student(), {'spm_prereq_grades': {}}, 'page').spm_prereq_grades == {}


@pytest.mark.django_db
class TestSpmGrades:
    @staticmethod
    def _science():
        return make_student(grades=dict(EIGHT), stream_subjects=['phy', 'chem', 'bio', 'addmath'],
                            elective_subjects=[])

    @pytest.mark.parametrize('source', [None, 'page', 'put'])
    def test_a_stream_change_on_the_grades_page_drops_the_old_stream_grades(self, source):
        """Round 1, second message: science -> arts deletes the science grades and saves an empty
        stream list; nothing on the server tells that from a blank section, so a page save of
        the main map (and unmarked, and PUT) goes as typed."""
        sent = {'grades': {**CORE, 'eng': 'A'}, 'stream_subjects': [], 'elective_subjects': []}
        student = self._science()
        p = _put(student, sent) if source == 'put' else _sync(student, sent, source)
        assert (p.grades, p.stream_subjects) == ({**CORE, 'eng': 'A'}, [])

    @pytest.mark.parametrize('source', [None, 'page', 'put'])
    def test_a_legacy_row_core_only_save_keeps_them(self, source):
        """Review round 2 (3): no stored stream list, so the page shows blank stream slots."""
        student = make_student(grades=dict(EIGHT), stream_subjects=[], elective_subjects=[])
        sent = {'grades': {**CORE, 'eng': 'A'}, 'stream_subjects': [], 'elective_subjects': []}
        p = _put(student, sent) if source == 'put' else _sync(student, sent, source)
        assert p.grades == {**EIGHT, 'eng': 'A'}

    def test_a_legacy_row_with_new_stream_subjects_replaces_as_typed(self):
        student = make_student(grades=dict(EIGHT), stream_subjects=[], elective_subjects=[])
        sent = {**CORE, 'ekonomi': 'A', 'poa': 'B'}
        p = _sync(student, {'grades': sent, 'stream_subjects': ['ekonomi', 'poa']}, 'page')
        assert (p.grades, p.stream_subjects) == (sent, ['ekonomi', 'poa'])

    def test_a_signin_resend_with_only_the_core_keeps_them(self):
        p = _sync(self._science(), {'grades': dict(CORE), 'stream_subjects': [],
                                    'elective_subjects': []}, 'signin')
        assert (p.grades, p.stream_subjects) == (EIGHT, ['phy', 'chem', 'bio', 'addmath'])

    def test_the_backstop_merges_the_main_map_for_signin_only(self):
        student = self._science()
        attrs = {'grades': dict(CORE), 'stream_subjects': []}
        assert backstop.keep_stored_groups(student, attrs, 'signin') == ['grades']
        assert attrs == {'grades': EIGHT}                   # the empty list is dropped too
        for source in (None, 'page', 'unmarked'):
            attrs = {'grades': dict(CORE), 'stream_subjects': []}
            assert backstop.keep_stored_groups(student, attrs, source) == []
            assert attrs == {'grades': CORE, 'stream_subjects': []}

    def test_a_stream_swap_replaces_with_its_lists(self):
        student = make_student(grades=dict(EIGHT), stream_subjects=['phy', 'chem', 'bio', 'addmath'])
        sent = {**CORE, 'ekonomi': 'A', 'poa': 'B'}
        p = _put(student, {'grades': sent, 'stream_subjects': ['ekonomi', 'poa']})
        assert (p.grades, p.stream_subjects) == (sent, ['ekonomi', 'poa'])


@pytest.mark.django_db
class TestStpmGrades:
    def test_four_to_three_subjects_works(self):
        three = {k: v for k, v in STPM5.items() if k != 'BIOLOGY'}
        p = _sync(_stpm_student(), {'stpm_grades': three, 'results_exam_type': 'stpm'}, 'page')
        assert p.stpm_grades == three

    def test_pa_only_keeps_the_stored_subjects(self):
        p = _sync(_stpm_student(), {'stpm_grades': {'PA': 'A'}, 'results_exam_type': 'stpm'}, 'page')
        assert p.stpm_grades == {**STPM5, 'PA': 'A'}
        assert p.stpm_cgpa is not None                        # worked out from the merged set

    def test_the_switch_to_spm_still_clears_them(self):
        student = _stpm_student(grades=dict(EIGHT))
        p = _sync(student, {'clear_held_results': True, 'results_exam_type': 'spm',
                            'grades': dict(EIGHT), 'stpm_grades': {'PA': 'B'}}, 'page')
        assert (p.stpm_grades, p.results_exam_type) == ({}, 'spm')


def test_no_instance_no_change():
    attrs = {'grades': dict(CORE)}
    assert backstop.keep_stored_groups(None, attrs) == [] and attrs == {'grades': CORE}
