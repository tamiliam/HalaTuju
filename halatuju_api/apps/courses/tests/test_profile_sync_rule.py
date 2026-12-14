"""Data Safety S1 v2 (option B): the sign-in resend fills only; a page save goes as typed; an
unmarked sync keeps option A (after Submit it fills empty fields and never replaces a saved one).

The rule is `apps/courses/profile_sync_rule.py`; the plan is `docs/plans/data-safety-s1-plan.md`
("S1 v2" section). Unit tests drive `filter_sync` for EVERY fill-only field; the view tests drive the
real sync and PUT doors with factory-built students and applications. The grade-map backstop has its
own file, `test_grade_map_backstop.py`.
"""
import logging
import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.db import models
from django.test import RequestFactory, override_settings
from django.utils import timezone

from apps.courses import profile_sync_rule as rule
from apps.courses.models import StudentProfile
from apps.courses.serializers import ProfileUpdateSerializer
from apps.courses.views import ProfileSyncView, ProfileView
from apps.scholarship.tests.factories import make_application, make_student

GRADES = {'bm': 'A', 'eng': 'B+', 'math': 'A-', 'sej': 'B', 'pi': 'A'}
STALE_GRADES = {'bm': 'C', 'eng': 'D', 'math': 'C', 'sej': 'D', 'pi': 'C'}
STPM = {'PA': 'B', 'MATH_T': 'B+', 'PHY': 'B', 'CHEM': 'A-'}
FILL_ONLY = sorted(f for f, kind in rule.RULES.items() if kind == rule.FILL_ONLY)


def _call(view, method, data, uid):
    request = getattr(RequestFactory(), method)('/api/v1/profile/', data=data,
                                                content_type='application/json')
    request.user_id = uid
    request.data = data
    return getattr(view(), method)(request)


def _sync(data, uid, source=None):
    data = dict(data, **({rule.SOURCE_KEY: source} if source is not None else {}))
    return _call(ProfileSyncView, 'post', data, uid)


@pytest.fixture
def kept_lines(caplog):
    """The `profile_sync_kept` lines. The `apps` logger does not propagate (settings LOGGING), so
    caplog's handler is attached to the rule's own logger."""
    rule.logger.addHandler(caplog.handler)
    caplog.handler.setLevel(logging.INFO)
    level = rule.logger.level
    rule.logger.setLevel(logging.INFO)
    yield lambda: [r.getMessage() for r in caplog.records if 'profile_sync_kept' in r.getMessage()]
    rule.logger.removeHandler(caplog.handler)
    rule.logger.setLevel(level)


def _reload(student):
    return StudentProfile.objects.get(pk=student.pk)


def _submitted(stage='profile_complete', **profile):
    student = make_student(**profile)
    make_application(stage, student=student)
    return student


def _values(field):
    """(saved, different, blank) for a field, by its model type."""
    f = StudentProfile._meta.get_field(field)
    if isinstance(f, models.JSONField):
        if f.default is list or 'qualifications' in field:
            return ['spm'], ['stpm'], []
        return {'k': 'A'}, {'k': 'B'}, {}
    if isinstance(f, models.BooleanField):
        return True, False, None
    if isinstance(f, (models.IntegerField, models.FloatField)):
        return 3, 4, None
    return 'saved', 'other', ''


# ── The table ───────────────────────────────────────────────────────────────────────────────
def test_every_writable_serializer_field_has_a_rule():
    """GUARD: a field added to ProfileUpdateSerializer without a rule here fails the gate."""
    writable = {n for n, f in ProfileUpdateSerializer().fields.items() if not f.read_only}
    missing = writable - set(rule.RULES)
    assert not missing, f'add these to profile_sync_rule.RULES: {sorted(missing)}'
    assert set(rule.RULES) - writable == {'referral_source'}   # handled by apply_ref_code
    assert set(rule.RULES.values()) == {rule.FILL_ONLY, rule.OWN_GUARD}


def test_results_fields_are_all_fill_only():
    assert all(rule.RULES[f] == rule.FILL_ONLY for f in rule.RESULTS_FIELDS)


def test_submitted_statuses_cover_the_model():
    from apps.scholarship.models import ScholarshipApplication
    statuses = {s for s, _ in ScholarshipApplication.STATUS_CHOICES}
    either_way = {'submitted', 'shortlisted', 'expired', 'rejected', 'withdrawn'}
    assert set(rule.SUBMITTED_STATUSES) | either_way == statuses
    assert not set(rule.SUBMITTED_STATUSES) & either_way


def test_results_ask_codes_match_their_homes_and_the_web():
    from apps.scholarship import higher_owed, stpm_asks
    assert rule.RESULTS_ASK_CODES == (stpm_asks.GRADES_CODE, stpm_asks.KOKO_CODE,
                                      higher_owed.DECLARE_ASK_CODE)
    web = (Path(__file__).resolve().parents[4] / 'halatuju-web/src/lib/actionCentreTasks.ts').read_text()
    block = re.search(r'const ONBOARDING_ASKS[^{]*\{(.*?)\n\}', web, re.S).group(1)
    assert set(re.findall(r'^\s+(\w+): \{', block, re.M)) == set(rule.RESULTS_ASK_CODES)


@pytest.mark.parametrize('value,empty', [
    (None, True), ('', True), ('   ', True), ({}, True), ([], True),
    (False, False), (0, False), (0.0, False), ('x', False), ({'a': 1}, False), (['spm'], False)])
def test_is_empty(value, empty):
    assert rule.is_empty(value) is empty


# ── applies() ───────────────────────────────────────────────────────────────────────────────
@pytest.mark.django_db
class TestApplies:
    def test_no_application(self):
        assert not rule.applies(make_student())

    def test_not_yet_submitted(self):
        assert not rule.applies(_submitted('shortlisted'))

    def test_submitted(self):
        assert rule.applies(_submitted())

    def test_send_back_keeps_first_submit(self):
        student = make_student()
        make_application('shortlisted', student=student, first_submitted_at=timezone.now())
        assert rule.applies(student)

    def test_legacy_row_with_no_stamp(self):
        student = make_student()
        make_application('interviewing', student=student, profile_completed_at=None)
        assert rule.applies(student)


# ── filter_sync(), every fill-only field ────────────────────────────────────────────────────
@pytest.mark.django_db
class TestEveryFillOnlyField:
    @pytest.mark.parametrize('field', FILL_ONLY)
    def test_saved_value_is_kept(self, field):
        student = _submitted()
        saved, other, blank = _values(field)
        setattr(student, field, saved)
        for incoming in (other, blank):
            data, refused = rule.filter_sync(student, {field: incoming, 'name': 'x'})
            assert field not in data and field in refused
            assert data == {'name': 'x'}                     # own-guard fields pass through

    @pytest.mark.parametrize('field', FILL_ONLY)
    def test_same_value_is_dropped_not_refused(self, field):
        student = _submitted()
        saved, _, _ = _values(field)
        setattr(student, field, saved)
        assert rule.filter_sync(student, {field: saved}) == ({}, [])

    @pytest.mark.parametrize('field', FILL_ONLY)
    def test_empty_server_field_is_filled(self, field):
        student = _submitted()
        saved, _, blank = _values(field)
        setattr(student, field, blank)
        assert rule.filter_sync(student, {field: saved}) == ({field: saved}, [])

    @pytest.mark.parametrize('field', FILL_ONLY)
    def test_before_submit_nothing_changes(self, field):
        student = _submitted('shortlisted')
        saved, other, _ = _values(field)
        setattr(student, field, saved)
        assert rule.filter_sync(student, {field: other}) == ({field: other}, [])

    def test_a_stored_false_is_an_answer(self):
        student = _submitted(colorblind=False)
        assert rule.filter_sync(_reload(student), {'colorblind': True}) == ({}, ['colorblind'])

    def test_results_move_as_a_set(self):
        student = _submitted(grades=GRADES)              # muet_band and coq_score empty
        data, refused = rule.filter_sync(
            student, {'grades': STALE_GRADES, 'muet_band': 4, 'coq_score': 8, 'gender': 'female'})
        assert data == {'gender': 'female'}              # gender was empty: filled
        assert refused == ['coq_score', 'grades', 'muet_band']

    def test_same_results_do_not_block_a_fill(self):
        student = _submitted(grades=GRADES)
        data, refused = rule.filter_sync(student, {'grades': dict(GRADES), 'stream_subjects': ['phy']})
        assert (data, refused) == ({'stream_subjects': ['phy']}, [])


# ── The real sync door ──────────────────────────────────────────────────────────────────────
@pytest.mark.django_db
class TestSyncDoor:
    def test_stale_grades_do_not_replace_saved_ones(self):
        student = _submitted(grades=GRADES, gender='female')
        assert _sync({'grades': STALE_GRADES, 'gender': 'male'}, student.pk).status_code == 200
        p = _reload(student)
        assert p.grades == GRADES and p.gender == 'female'

    def test_blank_grades_do_not_wipe(self):
        student = _submitted(grades=GRADES)
        _sync({'grades': {}}, student.pk)
        assert _reload(student).grades == GRADES

    def test_empty_field_is_filled(self):
        student = _submitted(grades=GRADES)
        _sync({'preferred_state': 'Johor', 'household_income': 2000}, student.pk)
        p = _reload(student)
        assert p.preferred_state == 'Johor' and p.household_income == 2000

    def test_no_submit_behaves_as_today(self):
        student = _submitted('shortlisted', grades=GRADES, gender='female')
        _sync({'grades': STALE_GRADES, 'gender': 'male'}, student.pk)
        p = _reload(student)
        assert p.grades == STALE_GRADES and p.gender == 'male'

    def test_send_back_is_still_protected(self):
        student = make_student(grades=GRADES)
        make_application('shortlisted', student=student, first_submitted_at=timezone.now())
        _sync({'grades': STALE_GRADES}, student.pk)
        assert _reload(student).grades == GRADES

    def test_results_set_is_never_half_written(self):
        student = _submitted(grades=GRADES)
        _sync({'grades': STALE_GRADES, 'muet_band': 4, 'stream_subjects': ['phy']}, student.pk)
        p = _reload(student)
        assert (p.grades, p.muet_band, p.stream_subjects) == (GRADES, None, [])

    def test_stpm_results_kept(self):
        student = _submitted(exam_type='stpm', results_exam_type='stpm', stpm_grades=STPM,
                             completed_qualifications=['stpm'], grades=GRADES)
        _sync({'stpm_grades': {'PA': 'C'}, 'stpm_cgpa': 2.0, 'results_exam_type': 'spm',
               'exam_type': 'spm', 'completed_qualifications': ['spm']}, student.pk)
        p = _reload(student)
        assert p.stpm_grades == STPM and p.results_exam_type == 'stpm'
        assert p.completed_qualifications == ['stpm']

    def test_seed_name_rule_unchanged(self):
        student = _submitted(name='Kavitha Raj')
        before = _reload(student).name
        _sync({'name': 'kav 1204'}, student.pk)
        assert _reload(student).name == before

    def test_quiz_keeps_its_own_rule(self):
        saved = {'field_interest': {'field_health': 3}}
        retake = {'field_interest': {'field_engineering': 2}}
        student = _submitted(student_signals=saved)
        _sync({'student_signals': {}}, student.pk)
        assert _reload(student).student_signals == saved
        _sync({'student_signals': retake}, student.pk)
        assert _reload(student).student_signals == retake       # a retake is her own act


@pytest.mark.django_db
class TestDoorsThatStayOpen:
    def _stpm_student(self, stage='profile_complete', **app):
        student = make_student(exam_type='stpm', results_exam_type='stpm', stpm_grades=STPM,
                               completed_qualifications=['stpm'], gender='female')
        return student, make_application(stage, student=student, **app)

    def test_open_check2_ask_lets_her_add_stpm_subjects(self):
        from apps.scholarship.models import ResolutionItem
        student, app = self._stpm_student()
        ResolutionItem.objects.create(application=app, code='stpm_grades_incomplete',
                                      source='check2', fact='academic', status='open')
        more = {**STPM, 'BIO': 'B'}
        _sync({'stpm_grades': more, 'results_exam_type': 'stpm', 'gender': 'male'}, student.pk)
        p = _reload(student)
        assert p.stpm_grades == more
        assert p.gender == 'female'                      # the rest stays fill-only

    def test_resolved_ask_closes_the_door(self):
        from apps.scholarship.models import ResolutionItem
        student, app = self._stpm_student()
        ResolutionItem.objects.create(application=app, code='stpm_grades_incomplete',
                                      source='check2', fact='academic', status='resolved')
        _sync({'stpm_grades': {**STPM, 'BIO': 'B'}}, student.pk)
        assert _reload(student).stpm_grades == STPM

    def test_switch_to_spm_still_refused_while_an_application_rests_on_it(self):
        student, _ = self._stpm_student()
        resp = _sync({'clear_held_results': True, 'results_exam_type': 'spm', 'grades': GRADES},
                     student.pk)
        assert resp.status_code == 400 and 'clear_held_results' in resp.data
        assert _reload(student).stpm_grades == STPM

    def test_switch_to_spm_still_works_when_nothing_rests_on_it(self):
        student, _ = self._stpm_student(status='withdrawn')
        assert rule.applies(student)
        resp = _sync({'clear_held_results': True, 'results_exam_type': 'spm', 'grades': GRADES},
                     student.pk)
        assert resp.status_code == 200
        p = _reload(student)
        assert (p.stpm_grades, p.results_exam_type, p.grades) == ({}, 'spm', GRADES)


@pytest.mark.django_db
@pytest.mark.parametrize('source,named', [(None, 'unmarked'), ('signin', 'signin')])
def test_log_line_carries_source_and_names_only(kept_lines, source, named):
    student = _submitted(grades=GRADES, contact_phone='0123456789', name='Kavitha Raj')
    secret = {'bm': 'ZZQ-SENTINEL'}
    _sync({'grades': secret, 'contact_phone': '0199999999', 'name': 'Other Name'}, student.pk,
          source)
    lines = kept_lines()
    assert lines == [f'profile_sync_kept source={named} fields=contact_phone,grades']
    for value in ('ZZQ', '0199999999', '0123456789', 'Kavitha', 'Other', student.nric, student.pk):
        assert value not in lines[0]


@pytest.mark.django_db
def test_no_log_line_when_nothing_refused(kept_lines):
    student = _submitted(grades=GRADES)
    _sync({'grades': dict(GRADES), 'gender': 'female'}, student.pk)
    _sync({'grades': STALE_GRADES}, student.pk, 'page')
    assert kept_lines() == []


# ── PUT /profile/ is untouched ──────────────────────────────────────────────────────────────
@pytest.mark.django_db
class TestPutUnchanged:
    @pytest.mark.parametrize('saved,sent', [
        ({'grades': GRADES}, {'grades': STALE_GRADES}),                      # results
        ({'gender': 'female', 'preferred_state': 'Johor'},
         {'gender': 'male', 'preferred_state': 'Perak'}),                    # about her
        ({'household_income': 2000, 'household_size': 4},
         {'household_income': 3000, 'household_size': 5}),                  # household
        ({'father_name': 'Raj Kumar'}, {'father_name': 'Raj Kumar Muthu'}),  # family
        ({'school': 'SMK Lama', 'address': '1 Jalan A'},
         {'school': 'SMK Baru', 'address': '2 Jalan B'}),                    # contact / school
        ({'uncertainty_note': 'old note'}, {'uncertainty_note': 'new note'}),  # pathway
    ])
    def test_put_still_replaces_after_submit(self, saved, sent):
        student = _submitted(**saved)
        assert _call(ProfileView, 'put', dict(sent), student.pk).status_code == 200
        p = _reload(student)
        assert {k: getattr(p, k) for k in sent} == sent


@override_settings(THIRD_ROUTE_OPEN=True)
@pytest.mark.django_db
def test_third_route_fill_and_keep():
    student = _submitted(grades=GRADES)
    data, refused = rule.filter_sync(student, {'higher_cgpa': 3.5, 'higher_institution_type': 'public'})
    assert refused == [] and data == {'higher_cgpa': 3.5, 'higher_institution_type': 'public'}
    student.higher_cgpa = 3.2
    assert rule.filter_sync(student, {'higher_cgpa': 3.9})[1] == ['higher_cgpa']


# ── S1 v2: the sync_source marker ───────────────────────────────────────────────────────────
@pytest.mark.parametrize('marker,source', [
    ('signin', 'signin'), ('page', 'page'), (None, 'unmarked'), ('PAGE', 'unmarked'),
    ('other', 'unmarked'), ({'page': 1}, 'unmarked'), (['signin'], 'unmarked'), (1, 'unmarked')])
def test_source_of_pops_the_marker(marker, source):
    data = {'gender': 'female', rule.SOURCE_KEY: marker}
    assert rule.source_of(data) == source
    assert data == {'gender': 'female'}                  # never left for the serializer


@pytest.mark.django_db
class TestSyncSource:
    def test_signin_fills_only_before_submit(self):
        student = make_student(grades=GRADES, gender='female')            # no application
        _sync({'grades': STALE_GRADES, 'gender': 'male', 'preferred_state': 'Johor'}, student.pk,
              'signin')
        p = _reload(student)
        assert (p.grades, p.gender, p.preferred_state) == (GRADES, 'female', 'Johor')

    def test_signin_fills_only_after_submit(self):
        student = _submitted(grades=GRADES, gender='female')
        _sync({'grades': STALE_GRADES, 'gender': 'male'}, student.pk, 'signin')
        p = _reload(student)
        assert (p.grades, p.gender) == (GRADES, 'female')

    def test_signin_opens_no_door(self):
        """An open Check-2 results ask is answered on a page ('page'), never by a resend."""
        from apps.scholarship.models import ResolutionItem
        student = make_student(exam_type='stpm', results_exam_type='stpm', stpm_grades=STPM,
                               completed_qualifications=['stpm'])
        app = make_application('profile_complete', student=student)
        ResolutionItem.objects.create(application=app, code='stpm_grades_incomplete',
                                      source='check2', fact='academic', status='open')
        _sync({'stpm_grades': {**STPM, 'BIO': 'B'}}, student.pk, 'signin')
        assert _reload(student).stpm_grades == STPM

    def test_signin_on_a_fresh_profile_brings_the_guest_results_in(self):
        """GET /profile/ made the row with its defaults (exam_type 'spm', nationality, ...)."""
        student = StudentProfile.objects.create(supabase_user_id='fresh-signin-uid')
        sent = {'exam_type': 'stpm', 'results_exam_type': 'stpm', 'stpm_grades': STPM,
                'completed_qualifications': ['stpm'], 'nationality': 'Bukan Warganegara',
                'whatsapp_opt_in': False, 'gender': 'female'}
        assert _sync(sent, student.pk, 'signin').status_code == 200
        p = _reload(student)
        assert (p.exam_type, p.stpm_grades, p.nationality, p.whatsapp_opt_in, p.gender) == (
            'stpm', STPM, 'Bukan Warganegara', False, 'female')

    def test_signin_on_a_partly_fresh_profile_takes_the_guest_declaration(self):
        """Review round 1 NIT: a declared 'stpm' with no results on file protects nothing."""
        student = make_student(exam_type='stpm')
        _sync({'exam_type': 'spm', 'results_exam_type': 'spm', 'grades': GRADES,
               'completed_qualifications': ['spm']}, student.pk, 'signin')
        p = _reload(student)
        assert (p.exam_type, p.results_exam_type, p.grades, p.completed_qualifications) == (
            'spm', 'spm', GRADES, ['spm'])

    @pytest.mark.parametrize('submitted', [False, True])
    def test_signin_move_up_brings_the_new_results_in(self, submitted):
        """Review round 1 BLOCKER (S2b round 2, finding B): an SPM-only account completes STPM
        signed out, then signs in; the web sends the set on purpose (`browserMovesUp`)."""
        student = make_student(exam_type='spm', results_exam_type='spm', grades=GRADES,
                               completed_qualifications=['spm'])
        if submitted:
            make_application('profile_complete', student=student)
        sent = {'exam_type': 'stpm', 'results_exam_type': 'stpm', 'stpm_grades': STPM,
                'completed_qualifications': ['spm', 'stpm'], 'muet_band': 4,
                'grades': STALE_GRADES}
        assert _sync(sent, student.pk, 'signin').status_code == 200
        p = _reload(student)
        assert (p.exam_type, p.results_exam_type, p.stpm_grades, p.muet_band) == (
            'stpm', 'stpm', STPM, 4)
        assert set(p.completed_qualifications) == {'spm', 'stpm'}
        assert p.grades == GRADES                              # SPM results stay fill-only

    @pytest.mark.parametrize('completed', ['before', 'at', None])
    def test_signin_stpm_completion_older_than_the_switch_is_no_move_up(self, completed):
        """Review round 2 (1): the old browser's STPM completion predates the switch to SPM."""
        stamp = timezone.now() - timedelta(days=1)
        student = _submitted(exam_type='spm', results_exam_type='spm', grades=GRADES,
                             completed_qualifications=['spm'], muet_band=5, spm_stream='science',
                             spm_elective_subjects=['addmath'], held_results_cleared_at=stamp)
        sent = {'exam_type': 'stpm', 'results_exam_type': 'stpm', 'stpm_grades': STPM,
                'completed_qualifications': ['spm', 'stpm'], 'muet_band': 2,
                'spm_stream': 'arts', 'spm_elective_subjects': ['ekonomi']}
        if completed:
            sent['results_completed_at'] = (stamp if completed == 'at' else
                                            stamp - timedelta(days=3)).isoformat()
        assert _sync(sent, student.pk, 'signin').status_code == 200
        p = _reload(student)
        assert (p.exam_type, p.results_exam_type, p.stpm_grades, p.muet_band, p.spm_stream,
                p.spm_elective_subjects) == ('spm', 'spm', {}, 5, 'science', ['addmath'])

    def test_signin_stpm_completion_after_the_switch_still_moves_up(self):
        stamp = timezone.now() - timedelta(days=3)
        student = _submitted(exam_type='spm', results_exam_type='spm', grades=GRADES,
                             completed_qualifications=['spm'], held_results_cleared_at=stamp)
        _sync({'exam_type': 'stpm', 'results_exam_type': 'stpm', 'stpm_grades': STPM,
               'completed_qualifications': ['spm', 'stpm'], 'muet_band': 4,
               'results_completed_at': timezone.now().isoformat()}, student.pk, 'signin')
        p = _reload(student)
        assert (p.results_exam_type, p.stpm_grades, p.muet_band) == ('stpm', STPM, 4)

    def test_signin_legacy_row_with_stpm_results_is_no_move_up(self):
        """Review round 2 (2): blank completion list, recorded 'spm', STPM results on file."""
        student = _submitted(exam_type='spm', results_exam_type='spm', grades=GRADES,
                             completed_qualifications=[], stpm_grades=STPM, stpm_cgpa=3.0,
                             muet_band=3)
        stale = {'PA': 'A', 'MATH_T': 'A', 'PHY': 'A', 'CHEM': 'A'}
        sent = {'exam_type': 'stpm', 'results_exam_type': 'stpm', 'stpm_grades': stale,
                'stpm_cgpa': 3.9, 'completed_qualifications': ['spm', 'stpm'], 'muet_band': 5}
        assert rule._moves_up(student, dict(sent)) is False
        _sync(sent, student.pk, 'signin')
        p = _reload(student)
        assert (p.results_exam_type, p.stpm_grades, p.stpm_cgpa, p.muet_band) == (
            'spm', STPM, 3.0, 3)

    def test_signin_resend_that_is_no_move_up_is_still_refused(self):
        student = make_student(exam_type='stpm', results_exam_type='stpm', stpm_grades=STPM,
                               completed_qualifications=['stpm'], muet_band=3)
        stale = {'PA': 'C', 'MATH_T': 'C', 'PHY': 'D', 'CHEM': 'C'}
        data, refused = rule.filter_sync(student, {
            'results_exam_type': 'stpm', 'stpm_grades': stale, 'muet_band': 5}, rule.SIGNIN)
        assert (data, refused) == ({}, ['muet_band', 'stpm_grades'])
        spm = make_student(exam_type='spm', results_exam_type='spm', grades=GRADES)
        data, refused = rule.filter_sync(spm, {'results_exam_type': 'spm', 'grades': STALE_GRADES,
                                               'muet_band': 5}, rule.SIGNIN)
        assert data == {} and refused == ['grades', 'muet_band']

    def test_signin_keeps_defaults_once_results_are_on_file(self):
        student = make_student(grades=GRADES)                 # exam_type 'spm' by default
        data, refused = rule.filter_sync(student, {'exam_type': 'stpm'}, rule.SIGNIN)
        assert (data, refused) == ({}, ['exam_type'])

    def test_page_save_writes_after_submit(self):
        student = _submitted(grades=GRADES, gender='female', muet_band=3)
        assert _sync({'grades': STALE_GRADES, 'gender': 'male', 'muet_band': 5}, student.pk,
                     'page').status_code == 200
        p = _reload(student)
        assert (p.grades, p.gender, p.muet_band) == (STALE_GRADES, 'male', 5)

    def test_page_save_still_runs_every_guard(self):
        student = make_student(exam_type='stpm', results_exam_type='stpm', stpm_grades=STPM,
                               completed_qualifications=['stpm'], name='Kavitha Raj',
                               student_signals={'field_interest': {'field_health': 3}})
        make_application('profile_complete', student=student)
        name = _reload(student).name
        resp = _sync({'clear_held_results': True, 'results_exam_type': 'spm', 'grades': GRADES},
                     student.pk, 'page')
        assert resp.status_code == 400 and 'clear_held_results' in resp.data   # the switch's lock
        _sync({'name': 'kav 1204', 'student_signals': {}, 'stpm_grades': {'PA': 'A'}}, student.pk,
              'page')
        p = _reload(student)
        assert p.name == name                                  # seed-only name
        assert p.student_signals == {'field_interest': {'field_health': 3}}   # quiz keep_saved
        assert p.stpm_grades == {**STPM, 'PA': 'A'}            # grade-map backstop

    @pytest.mark.parametrize('marker', [None, 'other', ''])
    def test_unmarked_is_option_a(self, marker):
        before = make_student(grades=GRADES)                   # no submit: written
        _sync({'grades': STALE_GRADES}, before.pk, marker)
        assert _reload(before).grades == STALE_GRADES
        after = _submitted(grades=GRADES)                      # submitted: fill only
        _sync({'grades': STALE_GRADES}, after.pk, marker)
        assert _reload(after).grades == GRADES

    def test_sync_source_is_never_stored_nor_refused(self):
        student = make_student()
        resp = _sync({'gender': 'female'}, student.pk, 'page')
        assert resp.status_code == 200
        assert _reload(student).gender == 'female'
        assert not hasattr(StudentProfile, rule.SOURCE_KEY)
        assert rule.SOURCE_KEY not in ProfileUpdateSerializer().fields
