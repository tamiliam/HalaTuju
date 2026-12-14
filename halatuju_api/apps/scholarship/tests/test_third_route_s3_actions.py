"""Third results route S3b/D11/D13 (split from ``test_third_route_s3.py``, TD-1071): the reviewer's Academic card, the two student
actions, and one higher qualification at a time. The shared fixtures (``_app``, ``_doc``, the held-profile dicts) stay in
``test_third_route_s3.py`` and are imported from there."""
import logging
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.courses import public as eq
from apps.courses.models import StudentProfile
from apps.courses.serializers import ProfileUpdateSerializer
from apps.scholarship import results_route
from apps.scholarship.higher_results import student_higher_check
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.services.consent_blockers import consent_blocking_slots, consent_blockers
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_student
from apps.scholarship.tests.test_third_route_s3 import (
    DEGREE, DIPLOMA_HELD, MATRIC_PATHWAY, SPM, SPM_HELD, STPM, STPM_FULL_HELD, STPM_FULL_READ, STPM_HELD, STPM_READ,
    _app, _doc,
)
from apps.scholarship.verdict_engine import VERDICT_ENGINE_VERSION, build_verdict


# ── S3b: the reviewer's Academic card ────────────────────────────────────────────────────────


class TestTheAcademicCard(TestCase):
    def _academic(self, app):
        return next(f for f in build_verdict(ScholarshipApplication.objects.get(pk=app.pk))
                    if f['fact'] == 'academic')

    def test_the_engine_version_moved(self):
        # S3 moved it to 2026-10-26.3; S4 (#43, the wrong-slip card) moved it on — pinned there.
        self.assertGreaterEqual(VERDICT_ENGINE_VERSION, '2026-10-26.3')

    def test_missing_is_a_gap_and_asks_for_higher_results(self):
        f = self._academic(_app(STPM_HELD, DEGREE))
        self.assertEqual(f['status'], 'gap')
        self.assertEqual([i['code'] for i in f['unresolved']], ['higher_results_missing'])

    def test_clean_higher_results_without_an_spm_slip(self):
        app = _app(STPM_FULL_HELD, DEGREE)
        _doc(app, 'higher_results', STPM_FULL_READ)
        f = self._academic(app)
        codes = {i['code'] for i in f['evidence']}
        self.assertIn('higher_results_not_checked', codes)
        self.assertIn('higher_results_cgpa_ok', codes)
        self.assertNotIn('results_slip_missing', {i['code'] for i in f['unresolved']})   # D9
        self.assertEqual(f['status'], 'verified')

    @override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
    def test_a_read_cgpa_whose_grades_give_no_pngk_is_amber_not_red(self):
        # Key document v1.2 line 254 (owner 9 Dec; owner 10 Dec 21:13): red only when NO CGPA on the
        # document can be read. Here the printed CGPA 3.78 WAS read, but the document's three grade rows
        # (and her typed list) cannot give a PNGK to check it against: CGPA amber, never red.
        from apps.scholarship import card_chips
        app = _app(STPM_HELD, DEGREE)
        doc = _doc(app, 'higher_results', STPM_READ)
        rows = card_chips.served_card_chips(doc, card_chips._serializer())['rows']
        cgpa = {r['key']: (r['status'], r['reason']) for r in rows}['cgpa']
        self.assertEqual(cgpa, ('partial', 'cgpa_not_worked_out'))
        f = self._academic(app)
        self.assertEqual((f['status'], f['band'], f['points']), ('verified', 'certain', 1))

    @override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
    def test_her_short_typed_list_makes_the_cgpa_amber_not_red(self):
        # Lead ruling 5 narrowed (10 Dec; key document v1.2 colour by consequence, owner 9 Dec): she left
        # CHEMISTRY out of her typed STPM grades, so no CGPA can be worked out from HER list, but the full
        # read prints all four and the CGPA 3.67. The document is fine: CGPA amber (1) + Results amber (1)
        # = 2 points = Probable, never the red "cannot be read".
        from apps.scholarship import card_chips
        app = _app(STPM_HELD, DEGREE)
        doc = _doc(app, 'higher_results', STPM_FULL_READ)
        f = self._academic(app)
        self.assertEqual((f['status'], f['band'], f['points']), ('review', 'probable', 2))
        rows = card_chips.served_card_chips(doc, card_chips._serializer())['rows']
        cgpa = {r['key']: (r['status'], r['reason']) for r in rows}['cgpa']
        self.assertEqual(cgpa, ('partial', 'cgpa_not_worked_out'))

    def test_another_kind_is_reviewed_and_named(self):
        app = _app(STPM_HELD, DEGREE)
        _doc(app, 'higher_results', {'candidate_name': 'PRIYA', 'cgpa': '3.5',
                                     'results_kind_detected': 'matric'})
        f = self._academic(app)
        item = next(i for i in f['unresolved'] if i['code'] == 'higher_results_kind_differs')
        self.assertEqual(item['params'], {'held': 'STPM', 'seen': 'Matriculation'})
        self.assertNotEqual(f['status'], 'verified')

    def test_an_spm_slip_on_file_is_compared_too(self):
        # #62 review 2: with an SPM prereq to compare (none = nothing to compare, nothing held back)
        app = _app({**STPM_HELD, 'spm_prereq_grades': {'bm': 'A'}}, DEGREE)
        _doc(app, 'higher_results', STPM_READ)
        _doc(app, 'results_slip', {'candidate_name': 'PRIYA', 'results': []})
        f = self._academic(app)
        self.assertIn('grades_unverified', {i['code'] for i in f['unresolved']})

    def test_the_spm_route_is_untouched(self):
        f = self._academic(_app(SPM_HELD, MATRIC_PATHWAY))
        self.assertEqual([i['code'] for i in f['unresolved']], ['results_slip_missing'])


# ── D13: the two student actions ─────────────────────────────────────────────────────────────


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestMoveItToTheSpmSlip(TestCase):
    def test_the_slip_moves_keeps_its_file_and_is_read_again_as_an_spm_slip(self):
        app = _app(STPM_HELD, DEGREE)
        read = {'candidate_name': 'PRIYA', 'exam': 'SIJIL PELAJARAN MALAYSIA', 'results_kind_detected': 'spm'}
        doc = _doc(app, 'higher_results', read, results_kind='stpm')
        with self.assertLogs('apps.scholarship.results_route', logging.INFO) as logs:
            r = authed_client(app.profile).post('/api/v1/scholarship/results/refile-to-spm/',
                                                {'document_id': doc.id}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        doc.refresh_from_db()
        self.assertEqual((doc.doc_type, doc.storage_path, doc.results_kind), ('results_slip', 'test/higher_results', ''))
        # review fix 6: the higher-results read is cleared, so the live self-heal sweep (never a
        # local checkout) reads it again as an SPM slip — exactly the shape the sweep selects
        self.assertEqual((doc.vision_fields, doc.vision_fields_run_at, doc.vision_run_at), ({}, None, None))
        from apps.scholarship.services.blockers import _stuck_unread_documents
        self.assertIn(doc.id, [d.id for d in _stuck_unread_documents(50)])
        self.assertIsNone(doc.superseded_at)
        self.assertIn('AUDIT results_refiled_to_spm', ' '.join(logs.output))
        app.refresh_from_db()
        self.assertEqual([n['kind'] for n in app.results_change_notes], ['refiled_spm'])   # fix 3
        self.assertFalse(app.results_change_notes[0]['submitted'])
        app = ScholarshipApplication.objects.get(pk=app.pk)
        blockers = consent_blockers(app)
        self.assertIn('academic_unverifiable', blockers)          # the Academic card asks again (#90 P2c)
        self.assertIn(('higher_results', None), consent_blocking_slots(app)[1])
        self.assertNotIn(('results_slip', None), consent_blocking_slots(app)[1])   # the SPM slip is satisfied

    def test_one_live_slip_per_slot(self):
        app = _app(STPM_HELD, DEGREE)
        old = _doc(app, 'results_slip', {'candidate_name': 'PRIYA', 'results': []})
        doc = _doc(app, 'higher_results', {'candidate_name': 'PRIYA', 'results_kind_detected': 'spm'})
        results_route.refile_to_spm(app, doc)
        live = ApplicantDocument.objects.filter(application=app, doc_type='results_slip',
                                                superseded_at__isnull=True)
        self.assertEqual(live.count(), 1)
        old.refresh_from_db()
        self.assertTrue(old.superseded_at is not None or live.first().id == old.id)

    def test_refused_once_submitted_fix_1(self):
        for stage in ('profile_complete', 'interviewing', 'awarded'):
            with self.subTest(stage=stage):
                app = _app(STPM_HELD, DEGREE, stage=stage)
                doc = _doc(app, 'higher_results', {'candidate_name': 'PRIYA', 'results_kind_detected': 'spm'})
                r = authed_client(app.profile).post('/api/v1/scholarship/results/refile-to-spm/',
                                                    {'document_id': doc.id}, format='json')
                self.assertEqual((r.status_code, r.json()['code']), (409, 'application_submitted'))
                doc.refresh_from_db()
                self.assertEqual(doc.doc_type, 'higher_results')
                self.assertEqual(doc.vision_fields['fields']['candidate_name'], 'PRIYA')
                self.assertFalse(app.resolution_items.filter(code='higher_results_missing').exists())

    def test_the_note_offers_no_action_after_submit(self):
        app = _app(STPM_HELD, DEGREE, stage='profile_complete')
        doc = _doc(app, 'higher_results', {'candidate_name': 'PRIYA', 'results_kind_detected': 'spm'})
        self.assertFalse(student_higher_check(doc)['actions_open'])
        before = _app(STPM_HELD, DEGREE)
        self.assertTrue(student_higher_check(_doc(before, 'higher_results', {
            'candidate_name': 'PRIYA', 'results_kind_detected': 'spm'}))['actions_open'])

    def test_refused_when_it_does_not_read_as_an_spm_slip(self):
        app = _app(STPM_HELD, DEGREE)
        doc = _doc(app, 'higher_results', STPM_READ)
        r = authed_client(app.profile).post('/api/v1/scholarship/results/refile-to-spm/',
                                            {'document_id': doc.id}, format='json')
        self.assertEqual(r.status_code, 400)
        doc.refresh_from_db()
        self.assertEqual(doc.doc_type, 'higher_results')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestOnlySpmResults(TestCase):
    def _post(self, app, **body):
        return authed_client(app.profile).post('/api/v1/scholarship/results/spm-only/', body,
                                               format='json')

    def test_clears_the_higher_results_and_keeps_spm(self):
        app = _app(STPM_HELD, DEGREE)
        with self.assertLogs('apps.scholarship.results_route', logging.INFO) as logs:
            r = self._post(app)
        self.assertEqual(r.status_code, 200, r.content)
        p = StudentProfile.objects.get(pk=app.profile.pk)
        self.assertEqual((p.stpm_grades, p.stpm_cgpa, p.higher_cgpa), ({}, None, None))
        self.assertEqual(p.grades, SPM)
        self.assertEqual(eq.results_held(p), 'spm')
        self.assertIn('AUDIT results_cleared_to_spm', logs.output[-1])
        app.refresh_from_db()
        # review fix 3: ALWAYS a reviewer note — she may have been shortlisted on that CGPA
        self.assertEqual(len(app.results_change_notes), 1)
        note = app.results_change_notes[0]
        self.assertEqual((note['kind'], note['cleared'], note['cgpa'], note['submitted']),
                         ('only_spm', 'stpm', 3.71, False))
        from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
        self.assertIn('results_change_notes', AdminApplicationDetailSerializer.Meta.fields)

    def test_spm_grades_held_only_in_the_stpm_block_become_the_record(self):
        app = _app({**STPM_HELD, 'grades': {}, 'spm_prereq_grades': {'bm': 'A', 'eng': 'B'}}, DEGREE)
        self.assertEqual(self._post(app).status_code, 200)
        p = StudentProfile.objects.get(pk=app.profile.pk)
        self.assertEqual((p.grades, p.results_exam_type), ({'bm': 'A', 'eng': 'B'}, 'spm'))

    def test_refused_once_submitted_and_nothing_is_wiped_fix_2(self):
        for stage in ('profile_complete', 'interviewing', 'awarded'):
            with self.subTest(stage=stage):
                app = _app(STPM_HELD, DEGREE, stage=stage)
                with patch('apps.scholarship.services.intake.score_application') as score:
                    r = self._post(app)
                score.assert_not_called()
                self.assertEqual((r.status_code, r.json()['code']), (409, 'application_submitted'))
                p = StudentProfile.objects.get(pk=app.profile.pk)
                self.assertEqual((p.stpm_grades, p.stpm_cgpa), (STPM, 3.71))
                self.assertEqual(eq.results_held(p), 'stpm')
                app.refresh_from_db()
                self.assertEqual(app.results_change_notes, [])

    def test_the_misfiled_slip_is_moved_too(self):
        app = _app(STPM_HELD, DEGREE)
        doc = _doc(app, 'higher_results', {'candidate_name': 'PRIYA', 'results_kind_detected': 'spm'})
        r = self._post(app, document_id=doc.id)
        self.assertTrue(r.json()['refiled'])
        doc.refresh_from_db()
        self.assertEqual(doc.doc_type, 'results_slip')

    def test_nothing_to_clear_for_an_spm_holder(self):
        self.assertEqual(self._post(_app(SPM_HELD, DEGREE)).status_code, 400)

    def test_the_sync_guard_still_refuses_a_stale_demotion(self):
        """The explicit clear is the ONE door down; a stale browser's 'spm' sync still is not."""
        p = make_student(**STPM_HELD)
        s = ProfileUpdateSerializer(p, data={'results_exam_type': 'spm', 'exam_type': 'spm',
                                             'completed_qualifications': ['spm']}, partial=True)
        self.assertTrue(s.is_valid(), s.errors)
        self.assertEqual(eq.results_held(s.save()), 'stpm')


# ── D11/D13: one higher qualification at a time ──────────────────────────────────────────────


@override_settings(THIRD_ROUTE_OPEN=True)
class TestOneHigherQualificationAtATime(TestCase):
    def _save(self, profile, data):
        s = ProfileUpdateSerializer(profile, data=data, partial=True)
        self.assertTrue(s.is_valid(), s.errors)
        return s.save()

    def test_stpm_to_diploma_clears_the_stpm_entries(self):
        p = make_student(**STPM_HELD)
        # the browser resends its stored STPM CGPA on every finish — the switch must still win
        saved = self._save(p, {'exam_type': 'diploma', 'results_exam_type': 'diploma', 'higher_cgpa': 3.1,
                               'higher_institution_type': 'public', 'stpm_cgpa': 3.71,
                               'completed_qualifications': ['spm', 'diploma']})
        self.assertEqual((saved.stpm_grades, saved.stpm_cgpa), ({}, None))
        self.assertEqual(saved.completed_qualifications, ['spm', 'diploma'])
        self.assertEqual(eq.results_held(saved), 'diploma')

    def test_diploma_to_stpm_clears_the_third_route(self):
        p = make_student(**DIPLOMA_HELD)
        saved = self._save(p, {'exam_type': 'stpm', 'results_exam_type': 'stpm', 'stpm_grades': STPM,
                               'stpm_cgpa': 3.71, 'completed_qualifications': ['spm', 'stpm']})
        self.assertEqual((saved.higher_cgpa, saved.higher_koko, saved.higher_institution_type),
                         (None, None, ''))
        self.assertEqual(saved.completed_qualifications, ['spm', 'stpm'])
        self.assertEqual(eq.results_held(saved), 'stpm')

    def test_a_marker_with_no_results_behind_it_clears_nothing(self):
        p = make_student(**STPM_HELD)
        saved = self._save(p, {'results_exam_type': 'diploma'})
        self.assertEqual(saved.stpm_grades, STPM)
        self.assertEqual(eq.results_held(saved), 'stpm')
