"""Third results route S3a + S3b — the higher-results upload (2026-10-26; rulings D6 D9 D12 D13).

Roadmap: docs/plans/2026-10-25-third-results-route-roadmap.md §5 S3, §7a. Every door in §4 marked
S3 is pinned here: requirements resolve + the submit snapshot, completeness (both arms), consent
blockers, red / unreadable blockers, resolution tickets, promotion, upload → extraction →
detection, the Academic verdict + ladder, the help coach, and the two student actions.
"""
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from apps.courses.models import FieldTaxonomy, StpmCourse
from apps.scholarship import requirements, results_kind, results_route
from apps.scholarship.higher_results import (
    TICKETS, match_verdict, student_higher_check,
)
from apps.scholarship.models import Consent, FundingNeed, ScholarshipApplication
from apps.scholarship.services.completeness import application_completeness
from apps.scholarship.services.consent_blockers import consent_blocking_slots, consent_blockers
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.stpm_parse import PARSER_VERSION
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, clean_card_documents, make_application, make_student,
    matched_str_pair,
)
from apps.scholarship.verdict_engine import build_verdict
from apps.scholarship.tests.factories import create_document

SPM = {f'sub{i}': 'A' for i in range(10)}
STPM = {'PA': 'A', 'MATH_T': 'A-', 'PHYSICS': 'A-'}           # academic CGPA (4+3.67+3.67)/3 = 3.78
DEGREE_ID = 'UH6481001'
SPM_COURSE_ID = 'UA4224001'

STPM_HELD = dict(exam_type='stpm', results_exam_type='stpm', grades=SPM, stpm_grades=STPM,
                 stpm_cgpa=3.71, completed_qualifications=['spm', 'stpm'])
DIPLOMA_HELD = dict(exam_type='diploma', results_exam_type='diploma', grades=SPM, higher_cgpa=3.2,
                    higher_institution_type='public', completed_qualifications=['spm', 'diploma'])
MATRIC_HELD = dict(exam_type='matric', results_exam_type='matric', grades=SPM, higher_cgpa=3.5,
                   higher_koko=8, completed_qualifications=['spm', 'matric'])
SPM_HELD = dict(exam_type='spm', results_exam_type='spm', grades=SPM)

DEGREE = {'chosen_pathway': '', 'pathway_certainty': 'sure',
          'chosen_programme': {'course_id': DEGREE_ID, 'course_name': 'Ijazah Sarjana Muda X'}}
MATRIC_PATHWAY = {'chosen_pathway': 'matric', 'pathway_certainty': 'sure', 'chosen_programme': {}}
# Review fix 4: 'matric' / 'stpm' on a TERTIARY holder is a stale autofill (undecided), so the
# "post-SPM pathway, higher results typed" acceptance case is a pathway she has NOT passed.
POLY_PATHWAY = {'chosen_pathway': 'poly', 'pathway_certainty': 'sure',
                'chosen_programme': {'course_id': 'POLY-DIP-001', 'course_name': 'Diploma Kejuruteraan'}}
UNDECIDED = {'chosen_pathway': '', 'pathway_certainty': 'uncertain', 'chosen_programme': {}}

STPM_READ = {'candidate_name': 'PRIYA', 'exam': 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2025',
             'cgpa': '3.78', 'results_kind_detected': 'stpm',
             'results': [{'subject': 'PENGAJIAN AM', 'grade': 'A'},
                         {'subject': 'MATEMATIK (T)', 'grade': 'A-'},
                         {'subject': 'FIZIK', 'grade': 'A-'}]}
# STPM CGPA sprint C2 (2026-10-28) superseded the "clean upload" cases' use of STPM_HELD: the
# slip's PNGK is now checked against Pengajian Am + the best THREE others, the certificate's own
# rule, so PA + two subjects (above) has no PNGK to agree with and its CGPA reads 'pending'. A
# clean upload is a real certificate: PA + three, PNGK (4 + 3.67 + 3.67 + 3.33) / 4 = 3.67.
STPM_FULL = {**STPM, 'CHEMISTRY': 'B+'}
STPM_FULL_HELD = {**STPM_HELD, 'stpm_grades': STPM_FULL}
STPM_FULL_READ = {**STPM_READ, 'cgpa': '3.67',
                  'results': STPM_READ['results'] + [{'subject': 'KIMIA', 'grade': 'B+'}]}


def _degree_course():
    FieldTaxonomy.objects.get_or_create(key='s3-test', defaults={
        'name_en': 'X', 'name_ms': 'X', 'name_ta': 'X', 'image_slug': 'x'})
    StpmCourse.objects.get_or_create(course_id=DEGREE_ID, defaults={
        'course_name': 'Ijazah Sarjana Muda X', 'university': 'Universiti Malaya',
        'field_key_id': 's3-test'})


def _app(profile_fields, plan, stage='shortlisted', **kw):
    _degree_course()
    student = make_student(name='Priya', nric='030303-14-1234', **profile_fields)
    return make_application(stage, student=student, **plan, **kw)


def _doc(app, doc_type, fields=None, verdict='ok', **kw):
    vf = {'fields': fields, 'student_verdict': verdict, 'error': ''} if fields is not None else {}
    return create_document(application=app, doc_type=doc_type,
                                            storage_path=f'test/{doc_type}', vision_fields=vf, **kw)


def _states(app):
    fresh = ScholarshipApplication.objects.get(pk=app.pk)
    return requirements.resolve(fresh, 'document')


# ── D12: which results upload is required follows the chosen course ──────────────────────────


class TestDestination(TestCase):
    def setUp(self):
        _degree_course()

    def _dest(self, **plan):
        return results_route.destination(ScholarshipApplication(**plan))

    def test_a_degree_from_the_stpm_catalogue_is_a_degree(self):
        self.assertEqual(self._dest(chosen_programme={'course_id': DEGREE_ID}), 'degree')

    def test_a_course_from_the_spm_catalogue_is_post_spm_whatever_the_code(self):
        self.assertEqual(self._dest(chosen_pathway='university',
                                    chosen_programme={'course_id': SPM_COURSE_ID}), 'post_spm')

    def test_the_programme_wins_over_a_stale_pathway_code(self):
        """Live: an STPM holder with chosen_pathway='stpm' (her Form Six letter's autofill) and a degree."""
        self.assertEqual(self._dest(chosen_pathway='stpm',
                                    chosen_programme={'course_id': DEGREE_ID}), 'degree')

    def test_every_post_spm_pathway_code_including_pismp(self):
        for code in ('matric', 'stpm', 'asasi', 'poly', 'kkom', 'pismp', 'iljtm', 'ilkbs', 'diploma'):
            with self.subTest(code=code):
                self.assertEqual(self._dest(chosen_pathway=code), 'post_spm')

    def test_degree_code_and_an_offer_named_degree(self):
        self.assertEqual(self._dest(chosen_pathway='degree'), 'degree')
        self.assertEqual(self._dest(chosen_programme={'course_name': 'Bachelor of Science'}), 'degree')

    def test_a_pismp_offer_by_name_is_post_spm(self):
        self.assertEqual(self._dest(chosen_programme={
            'course_name': 'Ijazah Sarjana Muda Perguruan dengan Kepujian'}), 'post_spm')

    def test_a_passed_pre_u_code_on_a_tertiary_holder_is_a_stale_autofill_fix_4(self):
        """Lead's ruling: live #196 / #147 — an STPM holder whose stored pathway is 'stpm' or 'matric'
        (her own Form Six / college letter's autofill) with no course is undecided, so the results
        held decide. An SPM holder's 'stpm' is still where she is going; a polytechnic is still post-SPM."""
        stpm = make_student(**STPM_HELD)
        for code in ('stpm', 'matric', 'asasi'):
            with self.subTest(code=code):
                self.assertEqual(results_route.destination(
                    ScholarshipApplication(profile=stpm, chosen_pathway=code)), '')
        self.assertEqual(results_route.destination(
            ScholarshipApplication(profile=make_student(**DIPLOMA_HELD), chosen_pathway='diploma')), '')
        self.assertEqual(results_route.destination(
            ScholarshipApplication(profile=stpm, chosen_pathway='poly')), 'post_spm')
        self.assertEqual(results_route.destination(
            ScholarshipApplication(profile=make_student(**SPM_HELD), chosen_pathway='stpm')), 'post_spm')

    def test_nothing_chosen_or_a_bare_university_code_is_undecided(self):
        self.assertEqual(self._dest(), '')
        self.assertEqual(self._dest(chosen_pathway='university'), '')
        self.assertEqual(self._dest(chosen_pathway='ipts'), '')


class TestTheRequirementRule(TestCase):
    def test_university_bound_stpm_higher_required_spm_optional(self):
        s = _states(_app(STPM_HELD, DEGREE))
        self.assertEqual((s['higher_results'], s['results_slip']), ('required', 'optional'))

    def test_post_spm_pathway_with_stpm_typed_only_the_spm_slip(self):
        s = _states(_app(STPM_HELD, POLY_PATHWAY))
        self.assertEqual(s['results_slip'], 'required')
        self.assertNotIn('higher_results', s)

    def test_undecided_diploma_holder_higher_required(self):
        s = _states(_app(DIPLOMA_HELD, UNDECIDED))
        self.assertEqual((s['higher_results'], s['results_slip']), ('required', 'optional'))

    def test_undecided_spm_holder_unchanged(self):
        s = _states(_app(SPM_HELD, UNDECIDED))
        self.assertEqual(s['results_slip'], 'required')
        self.assertNotIn('higher_results', s)

    def test_owner_ruling_spm_only_holder_bound_for_a_degree_needs_both(self):
        """Owner 2026-10-26: a degree needs post-SPM results — the higher card is REQUIRED before
        submit, and her SPM slip stays required too (the 7 live rows of this shape)."""
        s = _states(_app(SPM_HELD, DEGREE))
        self.assertEqual((s['results_slip'], s['higher_results']), ('required', 'required'))

    def test_the_ruling_leaves_a_submitted_one_alone(self):
        frozen = {'captured_at': '2026-10-01T00:00:00+00:00', 'questions': {},
                  'documents': {'ic': 'required', 'results_slip': 'required'}}
        s = _states(_app(SPM_HELD, DEGREE, stage='profile_complete', requirements_snapshot=frozen))
        self.assertNotIn('higher_results', s)

    def test_never_escalates_beyond_the_programme_fix_5(self):
        app = ScholarshipApplication.objects.get(pk=_app(STPM_HELD, DEGREE).pk)
        self.assertEqual(results_route.map_documents(app, {'results_slip': 'optional'}),
                         {'results_slip': 'optional', 'higher_results': 'optional'})
        for state in ('off', 'unknown', None):
            with self.subTest(state=str(state)):
                resolved = {'results_slip': state} if state else {}
                self.assertEqual(results_route.map_documents(app, resolved), resolved)

    def test_a_tertiary_holder_with_a_stale_pre_u_code_is_asked_for_higher_results(self):
        s = _states(_app(STPM_HELD, {'chosen_pathway': 'stpm', 'pathway_certainty': 'sure',
                                     'chosen_programme': {}}))
        self.assertEqual((s['higher_results'], s['results_slip']), ('required', 'optional'))

    def test_the_freeze_stores_the_mapping(self):
        app = _app(STPM_HELD, DEGREE)
        snap = requirements.freeze(app, save=False)
        self.assertEqual(snap['documents']['higher_results'], 'required')

    def test_a_submitted_application_keeps_its_frozen_requirement(self):
        """A pre-S3a snapshot names no higher_results: SPM slip required, for ever."""
        frozen = {'captured_at': '2026-09-01T00:00:00+00:00', 'questions': {},
                  'documents': {'ic': 'required', 'results_slip': 'required'}}
        app = _app(STPM_HELD, DEGREE, stage='profile_complete', requirements_snapshot=frozen)
        s = _states(app)
        self.assertEqual(s['results_slip'], 'required')
        self.assertNotIn('higher_results', s)

    def test_payload_carries_the_answer(self):
        app = ScholarshipApplication.objects.get(pk=_app(STPM_HELD, DEGREE).pk)
        payload = requirements.payload_for(app, 'document')
        self.assertIn('higher_results', payload['required'])
        self.assertIn('results_slip', payload['optional'])


# ── The gates: completeness, consent, red / unreadable blockers, submit ──────────────────────


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheGates(TestCase):
    def _complete(self, app, results=('higher_results',)):
        FundingNeed.objects.create(application=app, categories=['living'], programme_months=36)
        # Request #90 sprint 3, owner permission 12 dec 2026: the cards decide at submit,
        # so her own papers are read and clean, and her name points to the father on the STR.
        app.profile.name = 'PRIYA A/P AROON'
        app.profile.save()
        clean_card_documents(app, only=('ic', 'offer_letter'))
        for dt in results:
            _doc(app, dt, {**STPM_READ, 'candidate_name': app.profile.name} if dt == 'higher_results' else None)
        matched_str_pair(app)
        Consent.objects.create(application=app, version='t', is_active=True)
        ScholarshipApplication.objects.filter(pk=app.id).update(
            income_route='str', income_earner='father', father_name='AROON A/L SAMY',
            father_occupation='driver', mother_name='KOMATHI', mother_occupation='homemaker',
            siblings_in_school=1, siblings_in_tertiary=0)
        return ScholarshipApplication.objects.get(pk=app.pk)

    def _profile_extras(self, **f):
        return dict(school='SMK X', student_signals={'field_interest': {'it': 5}},
                    address='No. 1 Jalan ABC', postal_code='62100', city='Putrajaya',
                    household_income=2500, receives_str=True, **f)

    @patch('apps.scholarship.services.confirmation.send_profile_complete_admin_email')
    def test_acceptance_university_bound_stpm_submits_with_higher_results_and_no_spm_slip(self, _m):
        app = self._complete(_app(self._profile_extras(**STPM_HELD), DEGREE,
                                  aspirations='a', plans='p', daily_life='d', fears='f'))
        self.assertTrue(application_completeness(app)['documents_done'])
        self.assertNotIn('academic_unverifiable', consent_blockers(app))   # #90 P2c: the Academic card is not red
        r = authed_client(app.profile).post(f'/api/v1/scholarship/applications/{app.id}/confirm/')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.requirements_snapshot['documents']['higher_results'], 'required')
        # …and once submitted under that frozen requirement, the grandfathered arm, which used to
        # demand an SPM slip, still reads her documents as done (the additive OR).
        self.assertTrue(application_completeness(app)['documents_done'])

    def test_acceptance_post_spm_pathway_stpm_typed_cannot_submit_without_the_spm_slip(self):
        app = self._complete(_app(self._profile_extras(**STPM_HELD), POLY_PATHWAY), results=())
        self.assertIn('academic_unverifiable', consent_blockers(app))   # #90 P2c key doc v1.2: the red Academic card blocks; the slot says which document
        self.assertIn(('results_slip', None), consent_blocking_slots(app)[1])
        self.assertNotIn(('higher_results', None), consent_blocking_slots(app)[1])
        self.assertFalse(application_completeness(app)['documents_done'])
        clean_card_documents(app, only=('results_slip',))
        self.assertTrue(application_completeness(app)['documents_done'])

    def test_a_degree_bound_stpm_applicant_without_higher_results_is_blocked(self):
        app = self._complete(_app(self._profile_extras(**STPM_HELD), DEGREE), results=())
        self.assertIn('academic_unverifiable', consent_blockers(app))   # #90 P2c key doc v1.2: the red Academic card blocks; the slot says which document
        self.assertIn(('higher_results', None), consent_blocking_slots(app)[1])
        self.assertNotIn(('results_slip', None), consent_blocking_slots(app)[1])
        self.assertFalse(application_completeness(app)['documents_done'])

    def test_D9_an_optional_spm_slip_never_blocks(self):
        app = self._complete(_app(self._profile_extras(**STPM_HELD), DEGREE))
        _doc(app, 'results_slip', {'candidate_name': 'SOMEONE ELSE', 'results': []},
             verdict='name_mismatch')
        _doc(app, 'results_slip', {'candidate_name': ''}, verdict='unreadable')
        self.assertEqual(document_codes(app), [])      # neither the wrong-name nor the unreadable optional slip holds her
        self.assertNotIn('academic_unverifiable', consent_blockers(app))   # #90 P2c: no card block from the optional slip
        self.assertTrue(application_completeness(app)['documents_done'])

    def test_higher_results_in_another_name_blocks_like_the_spm_slip(self):
        app = self._complete(_app(self._profile_extras(**STPM_HELD), DEGREE), results=())
        _doc(app, 'higher_results', {**STPM_READ, 'candidate_name': 'SOMEONE ELSE'},
             verdict='name_mismatch')
        # #90 key doc v1.2: the name red chip stays in the verdict; the gate reads the Academic card.
        self.assertIn('higher_results_name_mismatch', {i['code'] for i in build_verdict(app) and
                      next(f for f in build_verdict(app) if f['fact'] == 'academic')['unresolved']})
        self.assertIn('academic_unverifiable', consent_blockers(app))
        self.assertFalse(application_completeness(app)['documents_done'])

    def test_an_unreadable_higher_upload_blocks(self):
        app = self._complete(_app(self._profile_extras(**STPM_HELD), DEGREE), results=())
        _doc(app, 'higher_results', {}, verdict='unreadable')
        # #90 P2c key doc v1.2: an unreadable upload costs the Academic card its points; the red card blocks.
        self.assertIn('academic_unverifiable', consent_blockers(app))
        self.assertIn('academic_unverifiable', document_codes(app))

    def test_an_spm_only_degree_bound_applicant_is_blocked_without_higher_results(self):
        app = self._complete(_app(self._profile_extras(**SPM_HELD), DEGREE), results=('results_slip',))
        self.assertIn('academic_unverifiable', consent_blockers(app))   # #90 P2c key doc v1.2: the red Academic card blocks; the slot says which document
        self.assertIn(('higher_results', None), consent_blocking_slots(app)[1])
        self.assertFalse(application_completeness(app)['documents_done'])

    def test_an_spm_applicant_is_unchanged(self):
        app = self._complete(_app(self._profile_extras(**SPM_HELD), MATRIC_PATHWAY), results=())
        self.assertIn('academic_unverifiable', consent_blockers(app))   # #90 P2c key doc v1.2: the red Academic card blocks; the slot says which document
        self.assertIn(('results_slip', None), consent_blocking_slots(app)[1])
        self.assertNotIn('higher_results', requirements.resolve(app, 'document'))

    def test_legacy_submitted_arm_still_needs_the_spm_slip_under_a_pre_s3a_snapshot(self):
        frozen = {'captured_at': '2026-09-01T00:00:00+00:00', 'questions': {},
                  'documents': {'ic': 'required', 'results_slip': 'required'}}
        app = self._complete(_app(self._profile_extras(**STPM_HELD), DEGREE, stage='profile_complete',
                                  requirements_snapshot=frozen))
        _doc(app, 'parent_ic')
        self.assertFalse(application_completeness(app)['documents_done'])   # unchanged: no slip


# ── S3b: detection, the student's check, the notes ─────────────────────────────────────────


class TestDetection(SimpleTestCase):
    def test_fixed_markers(self):
        self.assertEqual(results_kind.detect('MAJLIS PEPERIKSAAN MALAYSIA SIJIL TINGGI PERSEKOLAHAN '
                                             'MALAYSIA 2025 PNGK 3.67'), 'stpm')
        self.assertEqual(results_kind.detect('KEPUTUSAN PEPERIKSAAN PROGRAM MATRIKULASI PNGK 3.5'),
                         'matric')
        self.assertEqual(results_kind.detect('PUSAT ASASI SAINS CGPA 3.10'), 'asasi')
        self.assertEqual(results_kind.detect('DIPLOMA IN ACCOUNTANCY TRANSCRIPT CGPA 3.0'), 'diploma')
        self.assertEqual(results_kind.detect('SIJIL PELAJARAN MALAYSIA TAHUN 2025 BAHASA MELAYU A'),
                         'spm')

    def test_cannot_tell_is_never_a_disagreement(self):
        self.assertEqual(results_kind.detect(''), '')
        self.assertEqual(results_kind.detect('ASASI SAINS DIPLOMA PERAKAUNAN'), '')    # two ways
        self.assertEqual(results_kind.detect('DIPLOMASI ANTARABANGSA'), '')            # whole words
        self.assertEqual(results_kind.detect('SPM CGPA 3.0'), '')                       # SPM has no CGPA

    def test_a_muet_slip_is_not_stpm(self):
        self.assertEqual(results_kind.detect('MAJLIS PEPERIKSAAN MALAYSIA MUET BAND 4'), '')

    def test_fallback_reads_the_exam_title(self):
        self.assertEqual(results_kind.detect_from_fields(
            {'exam': 'Sijil Tinggi Persekolahan Malaysia'}), 'stpm')


class TestTheStudentCheck(TestCase):
    def test_a_clean_stpm_upload_has_no_note(self):
        app = _app(STPM_FULL_HELD, DEGREE)
        chk = student_higher_check(_doc(app, 'higher_results', STPM_FULL_READ))
        self.assertEqual((chk['name'], chk['kind_status'], chk['cgpa_status'], chk['grades_status']),
                         ('match', 'match', 'match', 'match'))
        self.assertEqual(chk['note'], '')
        self.assertEqual(chk['cgpa_entered'], 3.67)    # the PNGK of the grades: PA + best three

    def test_pa_and_two_subjects_have_no_pngk_to_check(self):
        """CGPA sprint C2: with fewer than PA + three there is no PNGK, so the slip's figure is
        neither a match nor a mismatch — 'pending', never a red chip on the student."""
        app = _app(STPM_HELD, DEGREE)
        chk = student_higher_check(_doc(app, 'higher_results', STPM_READ))
        self.assertEqual((chk['cgpa_entered'], chk['cgpa_status'], chk['note']), (None, 'pending', ''))

    def test_note_D_an_spm_slip_in_the_card(self):
        app = _app(STPM_HELD, DEGREE)
        chk = student_higher_check(_doc(app, 'higher_results', {
            'candidate_name': 'PRIYA', 'exam': 'SIJIL PELAJARAN MALAYSIA', 'results_kind_detected': 'spm'}))
        self.assertEqual((chk['note'], chk['note_kind']), ('spm_slip', 'stpm'))

    def test_note_B_another_higher_kind_links_to_its_page(self):
        app = _app(STPM_HELD, DEGREE)
        chk = student_higher_check(_doc(app, 'higher_results', {
            'candidate_name': 'PRIYA', 'cgpa': '3.5', 'results_kind_detected': 'matric'}))
        self.assertEqual((chk['note'], chk['note_path']), ('kind_differs', '/onboarding/higher-grades'))

    def test_note_C_grades_differ(self):
        app = _app(STPM_HELD, DEGREE)
        read = {**STPM_READ, 'results': [{'subject': 'PENGAJIAN AM', 'grade': 'B'},
                                         {'subject': 'KIMIA', 'grade': 'A'}]}
        chk = student_higher_check(_doc(app, 'higher_results', read))
        self.assertEqual(chk['note'], 'grades_differ')
        self.assertEqual(chk['missing'], ['KIMIA'])
        self.assertEqual(chk['mismatched'], [{'subject': 'PENGAJIAN AM', 'typed': 'A', 'slip': 'B'}])
        self.assertEqual(chk['note_path'], '/onboarding/stpm-grades')

    def test_note_C_a_third_route_cgpa_that_differs(self):
        app = _app(MATRIC_HELD, DEGREE)
        chk = student_higher_check(_doc(app, 'higher_results', {
            'candidate_name': 'PRIYA', 'cgpa': '3.10', 'cgpa_label': 'PNGK', 'results_kind_detected': 'matric'}))
        self.assertEqual((chk['cgpa_status'], chk['note']), ('mismatch', 'grades_differ'))

    def test_note_C_cgpa_tolerance_and_only_a_cumulative_figure_fix_7(self):
        app = _app(MATRIC_HELD, DEGREE)                      # entered 3.50
        near = student_higher_check(_doc(app, 'higher_results', {
            'candidate_name': 'PRIYA', 'cgpa': '3.54', 'cgpa_label': 'PNGK', 'results_kind_detected': 'matric'}))
        self.assertEqual((near['cgpa_status'], near['note']), ('match', ''))
        for label in ('', 'PNG', 'GPA SEMESTER 2'):
            with self.subTest(label=label):
                sem = student_higher_check(_doc(app, 'higher_results', {
                    'candidate_name': 'PRIYA', 'cgpa': '3.10', 'cgpa_label': label,
                    'results_kind_detected': 'matric'}))
                self.assertEqual((sem['cgpa_status'], sem['note']), ('pending', ''))

    def test_unread_says_nothing(self):
        app = _app(STPM_HELD, DEGREE)
        chk = student_higher_check(_doc(app, 'higher_results'))
        self.assertEqual((chk['readable'], chk['note'], chk['kind_status']), (None, '', ''))
        self.assertEqual(match_verdict(_doc(app, 'higher_results')), 'pending')

    def test_a_note_is_never_a_mismatch_so_the_upload_is_promoted(self):
        app = _app(STPM_HELD, DEGREE)
        doc = _doc(app, 'higher_results', {'candidate_name': 'PRIYA', 'results_kind_detected': 'spm'})
        self.assertEqual(match_verdict(doc), 'ok')

    def test_the_tickets(self):
        self.assertEqual(set(TICKETS), {'higher_results_missing', 'higher_results_unreadable',
                                        'higher_results_name_mismatch'})
        from apps.scholarship.resolution import CODE_TO_TICKET, STUDENT_DOC_REQUEST_CODES
        self.assertTrue(set(TICKETS) <= set(CODE_TO_TICKET))
        self.assertIn('higher_results_missing', STUDENT_DOC_REQUEST_CODES)
        self.assertNotIn('higher_results_name_mismatch', STUDENT_DOC_REQUEST_CODES)

    def test_the_help_coach_stays_quiet(self):
        from apps.scholarship.help_engine import verdict_for_document
        app = _app(STPM_HELD, DEGREE)
        self.assertEqual(verdict_for_document(_doc(app, 'higher_results', {
            'candidate_name': 'X', 'results_kind_detected': 'spm'}, verdict='name_mismatch')), '')


class TestTheUploadRead(TestCase):
    """Upload → extraction → detection: the kind detected from the OCR text is stored beside the
    Gemini read; the upload's own `results_kind` is the results held (D13)."""

    def test_extract_stores_the_detection(self):
        from apps.scholarship.higher_results import extract
        app = _app(STPM_HELD, DEGREE)
        doc = _doc(app, 'higher_results')
        ex = extract(doc, {'text': 'PROGRAM MATRIKULASI PNGK 3.50'}, lambda: None,
                     lambda text, dt, **kw: {'fields': {'candidate_name': 'PRIYA', 'cgpa': '3.50'},
                                             'warnings': [], 'error': ''})
        self.assertEqual(ex['fields']['results_kind_detected'], 'matric')
        self.assertEqual(ex['fields']['results_kind_markers'], ['matric'])

    def test_an_stpm_document_is_read_exact_without_gemini(self):
        # STPM exact-read S2: a hit stores capture='deterministic' and never calls Gemini.
        from apps.scholarship.higher_results import extract
        from apps.scholarship.tests.test_stpm_parse import FOUR, slip_text
        doc = _doc(_app(STPM_HELD, DEGREE), 'higher_results')
        calls = []
        ex = extract(doc, {'text': slip_text(FOUR), 'words': None}, lambda: calls.append('image'),
                     lambda *a, **kw: calls.append('gemini'))
        self.assertEqual(calls, [])
        self.assertEqual((ex['capture'], ex['error']), ('deterministic', ''))
        self.assertEqual(ex['fields']['cgpa'], '3.17')
        self.assertEqual(ex['parser_version'], f'stpm_parse {PARSER_VERSION}')     # beside capture
        self.assertFalse([k for k in ex['fields'] if 'parser' in k])     # never in the fields
        self.assertEqual(ex['fields']['results_kind_detected'], 'stpm')

    def test_the_stored_read_keeps_the_version_outside_the_fields(self):
        from unittest.mock import patch

        from apps.scholarship import vision
        from apps.scholarship.tests.test_stpm_parse import FOUR, slip_text
        doc = _doc(_app(STPM_HELD, DEGREE), 'higher_results')
        with patch('apps.scholarship.vision.extract_document_fields', side_effect=AssertionError('gemini')):
            r = vision.run_field_extraction_for_document(
                doc, names=[], ocr={'text': slip_text(FOUR), 'words': None, 'image': b'x', 'error': None})
        self.assertEqual((r['capture'], r['parser_version']), ('deterministic', f'stpm_parse {PARSER_VERSION}'))
        self.assertNotIn('parser_version', r['fields'])

    def test_a_row_completed_from_the_students_entry_is_stored_with_its_audit_list(self):
        # End to end: profile stpm_grades → _entered_grade → stpm_parse rule 2 → vision_fields.
        from unittest.mock import patch

        from apps.scholarship import vision
        from apps.scholarship.tests.test_stpm_parse import SCAN_ROWS, _r, slip_words
        grades = {'PA': 'A-', 'BAHASA_MELAYU': 'B', 'SEJARAH': 'C+', 'ECONOMICS': ' c ', 'SENI_VISUAL': 'B+'}
        doc = _doc(_app({**STPM_HELD, 'stpm_grades': grades}, DEGREE), 'higher_results')
        rows = list(SCAN_ROWS)
        rows[7] = _r('944@60', 'EKONOMI@110', 'C@585')            # the grade point was not read
        with patch('apps.scholarship.vision.extract_document_fields', side_effect=AssertionError('gemini')):
            r = vision.run_field_extraction_for_document(
                doc, names=[], ocr={'text': '', 'words': slip_words(rows), 'image': b'x', 'error': None})
        self.assertEqual((r['capture'], r['stpm_rows_from_entry']), ('deterministic', ['EKONOMI']))
        self.assertNotIn('stpm_rows_from_entry', r['fields'])
        self.assertNotIn('_rows_from_entry', r['fields'])
        self.assertEqual(r['stpm_rows_sign_from_point'], [])           # ruling B: none here
        self.assertNotIn('_rows_sign_from_point', r['fields'])
        self.assertEqual(r['fields']['results'][3], {'subject': 'EKONOMI', 'grade': 'C'})
        doc.refresh_from_db()
        self.assertEqual(doc.vision_fields['stpm_rows_from_entry'], ['EKONOMI'])

    def test_the_exact_reader_gets_the_students_own_stpm_grades(self):
        from types import SimpleNamespace

        from apps.scholarship.higher_results import _entered_grade
        doc = SimpleNamespace(application=SimpleNamespace(profile=SimpleNamespace(
            stpm_grades={'ECONOMICS': 'C', 'PA': 'B+'})))
        mine = _entered_grade(doc)
        self.assertEqual((mine('EKONOMI'), mine('PENGAJIAN AM'), mine('SEJARAH')), ('C', 'B+', None))
        self.assertIsNone(_entered_grade(SimpleNamespace(application=SimpleNamespace(
            profile=SimpleNamespace(stpm_grades={})))))           # no entry → rule 1 only
        self.assertIsNone(_entered_grade(SimpleNamespace()))

    def test_a_broken_exact_reader_falls_back_to_gemini(self):
        import sys
        from unittest.mock import patch

        from apps.scholarship.higher_results import extract
        from apps.scholarship.tests.test_stpm_parse import FOUR, slip_text
        doc = _doc(_app(STPM_HELD, DEGREE), 'higher_results')
        with patch.dict(sys.modules, {'apps.scholarship.stpm_parse': None}):   # the import raises
            ex = extract(doc, {'text': slip_text(FOUR)}, lambda: b'img',
                         lambda *a, **kw: {'fields': {'candidate_name': 'PRIYA'}, 'warnings': [], 'error': ''})
        self.assertEqual(ex['capture'], 'ai')
        self.assertEqual(ex['fields']['candidate_name'], 'PRIYA')

    def test_an_unsure_stpm_read_falls_back_to_gemini(self):
        from apps.scholarship.higher_results import extract
        from apps.scholarship.tests.test_stpm_parse import FOUR, slip_text
        doc = _doc(_app(STPM_HELD, DEGREE), 'higher_results')
        calls = []

        def gemini(text, dt, **kw):
            calls.append(kw.get('image'))
            return {'fields': {'candidate_name': 'PRIYA', 'cgpa': '3.42'}, 'warnings': [], 'error': ''}
        ex = extract(doc, {'text': slip_text(FOUR, pngk='3.42')}, lambda: b'img', gemini)
        self.assertEqual(calls, [b'img'])                     # today's Gemini image read, unchanged
        self.assertEqual(ex['capture'], 'ai')
        self.assertEqual(ex['fields']['results_kind_detected'], 'stpm')

    def test_a_missing_institution_note_is_dropped_and_every_other_warning_kept(self):
        # An STPM certificate / slip never prints an institution: Gemini's note says nothing useful.
        from apps.scholarship.higher_results import _is_institution_noise, extract
        doc = _doc(_app(STPM_HELD, DEGREE), 'higher_results')
        kept = ['The CGPA is partly obscured.', 'The institution name does not match the school.',
                'Institution not specified; the grade for SEJARAH is unclear.',
                'Institution not specified, and the candidate name does not match the IC.',
                'No institution printed and CGPA label differs from the slip.',
                'The institution is not shown, which may indicate the document was cropped or edited.']
        noise = ['The institution where the candidate studied is not specified.',
                 'Institution not printed on the document', 'No institution is shown.',
                 'The name of the institution is missing.']
        ex = extract(doc, {'text': 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA'}, lambda: b'img',
                     lambda *a, **kw: {'fields': {'candidate_name': 'PRIYA'}, 'warnings': noise + kept,
                                       'error': ''})
        self.assertEqual(ex['warnings'], kept)
        self.assertFalse(any(_is_institution_noise(w) for w in kept + ['', None]))
        matric = extract(doc, {'text': 'PROGRAM MATRIKULASI PNGK 3.50'}, lambda: b'img',
                         lambda *a, **kw: {'fields': {'candidate_name': 'PRIYA'}, 'warnings': list(noise),
                                           'error': ''})
        self.assertEqual(matric['warnings'], noise)          # filtered only on an STPM document

    def test_registered_with_the_reader(self):
        from apps.scholarship import vision
        from apps.scholarship.views import SUPPORTING_NAME_CHECK_TYPES
        self.assertIn('higher_results', vision.GEMINI_EXTRACT_DOC_TYPES)
        self.assertIn('higher_results', vision._FIELD_SCHEMAS)
        self.assertIn('higher_results', SUPPORTING_NAME_CHECK_TYPES)

    def test_the_upload_kind_is_the_results_held(self):
        self.assertEqual(results_route.upload_kind(_app(DIPLOMA_HELD, DEGREE)), 'diploma')
        self.assertEqual(results_route.upload_kind(_app(SPM_HELD, DEGREE)), '')
