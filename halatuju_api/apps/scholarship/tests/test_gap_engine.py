"""Phase B interview gap-spotter: engine (mocked Gemini) + admin-on-demand endpoint."""
from unittest.mock import patch

import jwt
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.courses.models import PartnerAdmin, StudentProfile
from apps.scholarship import gap_engine
from apps.scholarship.models import ScholarshipApplication, ScholarshipCohort
from apps.scholarship.tests.factories import make_application, make_student
from django.utils import timezone

TEST_JWT_SECRET = 'test-supabase-jwt-secret'
REVIEWER, VIEWER, STUDENT = 'gap-reviewer', 'gap-viewer', 'gap-student'


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


class TestGapEngine(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)
        cls.profile = StudentProfile.objects.create(
            supabase_user_id=STUDENT, nric='030303-14-1234', name='Priya',
            student_signals={'field_interest': {'field_health': 3},
                             'work_preference_signals': {'people_helping': 3}})
        cls.app = ScholarshipApplication.objects.create(
            cohort=cls.cohort, profile=cls.profile, status='shortlisted',
            aspirations='Become a doctor', plans='Study hard', fears='Money',
            daily_life='Help at home', family_context='Single parent')

    @patch('apps.scholarship.vision._call_gemini_json')
    def test_normalises_clamps_dedupes(self, mock_call):
        mock_call.return_value = {'gaps': [
            {'code': 'Unclear Funding!', 'question': 'How will you bridge the gap?', 'why': 'Vague'},
            {'code': 'unclear_funding', 'question': 'Second q', 'why': 'dup-ish code'},   # dup slug
            {'question': 'No code here', 'why': 'ok'},                                     # missing code
            {'code': 'empty_q', 'question': '   ', 'why': 'dropped'},                       # empty question → dropped
        ] + [{'code': f'x{i}', 'question': f'q{i}', 'why': 'w'} for i in range(6)]}        # > 6 → clamp
        out = gap_engine.generate_interview_gaps(self.app)
        gaps = out['gaps']
        self.assertLessEqual(len(gaps), 6)
        codes = [g['code'] for g in gaps]
        self.assertEqual(len(codes), len(set(codes)))           # deduped
        self.assertEqual(codes[0], 'unclear_funding')           # slugified
        self.assertTrue(all(g['question'].strip() for g in gaps))   # no empties

    @patch('apps.scholarship.vision._call_gemini_json')
    def test_caps_at_three(self, mock_call):
        mock_call.return_value = {'gaps': [
            {'code': f'g{i}', 'question': f'Question {i}?', 'why': 'w'} for i in range(6)]}
        self.assertEqual(len(gap_engine.generate_interview_gaps(self.app)['gaps']), 3)

    @patch('apps.scholarship.vision._call_gemini_json')
    def test_generate_more_excludes_existing(self, mock_call):
        mock_call.return_value = {'gaps': [
            {'code': 'dup', 'question': 'Already asked?', 'why': 'repeat'},   # same as existing → dropped
            {'code': 'fresh', 'question': 'Something new?', 'why': 'ok'},
        ]}
        existing = [{'code': 'old', 'question': 'Already asked?', 'why': 'w'}]
        gaps = gap_engine.generate_interview_gaps(self.app, existing=existing)['gaps']
        questions = [g['question'] for g in gaps]
        self.assertIn('Something new?', questions)
        self.assertNotIn('Already asked?', questions)        # not repeated
        # the prompt told the model what to avoid
        prompt = mock_call.call_args.args[0]
        self.assertIn('ALREADY SUGGESTED', prompt)
        self.assertIn('Already asked?', prompt)

    # ── S4: sponsor 3-bucket framework ───────────────────────────────────────
    def test_prompt_carries_the_three_buckets(self):
        prompt = gap_engine._build_gap_prompt(self.app)
        for token in ('ACADEMIC COMMITMENT', 'FINANCIAL NEED', 'PATHWAY & ENROLMENT',
                      'academic_resilience', 'financial_need', 'pathway_confidence'):
            self.assertIn(token, prompt)

    def test_prompt_states_bursary_nature_and_forbids_bridge_the_gap(self):
        # Owner 2026-07-08: the assistance is a modest FIXED monthly bursary (~RM200/mo), NOT
        # partial cost-coverage — the AI must not ask the student to "bridge the gap" or imply the
        # sponsor covers a laptop/fees. Guards the interview-query framing so a "RM3,000 may not
        # cover a laptop, how would you bridge the gap?" question can't be generated again.
        prompt = gap_engine._build_gap_prompt(self.app)
        self.assertIn('bridge the gap', prompt)          # named as a thing to NEVER do
        self.assertIn('fixed', prompt.lower())
        self.assertIn('RM200', prompt)

    @patch('apps.scholarship.vision._call_gemini_json')
    def test_bucket_normalised(self, mock_call):
        mock_call.return_value = {'gaps': [
            {'code': 'a', 'bucket': 'financial_need', 'question': 'How will you afford it?', 'why': 'w'},
            {'code': 'b', 'bucket': 'NONSENSE', 'question': 'Tell me more?', 'why': 'w'},   # invalid → other
            {'code': 'c', 'question': 'No bucket given?', 'why': 'w'},                       # missing → other
        ]}
        gaps = gap_engine.generate_interview_gaps(self.app)['gaps']
        by_code = {g['code']: g['bucket'] for g in gaps}
        self.assertEqual(by_code['a'], 'financial_need')
        self.assertEqual(by_code['b'], 'other')
        self.assertEqual(by_code['c'], 'other')

    def test_prompt_includes_verdict_flags_and_answered(self):
        prompt = gap_engine._build_gap_prompt(self.app)
        self.assertIn('VERIFICATION VERDICT', prompt)
        self.assertIn('PRE-INTERVIEW FLAGS', prompt)
        self.assertIn('ALREADY ANSWERED', prompt)
        self.assertIn('ACADEMIC RECORD', prompt)

    def test_prompt_includes_todays_date(self):
        """Regression: the gap prompt must give the model today's date so it never flags a
        PAST date as 'in the future' (the 'AI doesn't know today's date' bug)."""
        from datetime import timedelta

        from django.utils import timezone
        prompt = gap_engine._build_gap_prompt(self.app)
        today = (timezone.now() + timedelta(hours=8)).strftime('%d %B %Y')
        self.assertIn(today, prompt)
        self.assertIn("Today's date is", prompt)
        self.assertIn('in the future', prompt)   # the past-vs-future guard instruction

    def test_prompt_feeds_quiz_for_exploratory_question(self):
        """Idea 2: the quiz signals are in the gap prompt, with an instruction to ask ONE
        exploratory (non-judgmental) question when quiz interests diverge from the pathway."""
        prompt = gap_engine._build_gap_prompt(self.app)
        self.assertIn('Interest-quiz signals', prompt)
        self.assertIn('health & care', prompt)        # field_health -> label
        self.assertIn('helping people', prompt)        # people_helping -> label
        self.assertIn('exploratory question', prompt)
        self.assertIn('NEVER as doubt', prompt)

    @patch('apps.scholarship.vision._call_gemini_json')
    def test_engine_error_returns_error(self, mock_call):
        mock_call.return_value = {'_error': 'All AI models failed: boom'}
        self.assertIn('boom', gap_engine.generate_interview_gaps(self.app)['error'])

    @override_settings(GEMINI_API_KEY='')
    def test_missing_api_key_no_call(self):
        # key guard in the shared seam → error, no SDK import/call
        self.assertIn('error', gap_engine.generate_interview_gaps(self.app))

    def test_thin_narrative_builds_prompt(self):
        thin = ScholarshipApplication.objects.create(
            cohort=self.cohort,
            profile=StudentProfile.objects.create(supabase_user_id='thin', nric='030303-14-2222'),
            status='shortlisted')
        # Should not raise even with empty narrative.
        self.assertIn('APPLICANT', gap_engine._build_gap_prompt(thin))

    def test_prompt_never_sends_the_jkm_tick(self):
        """Item D (owner, 2026-12-03): the unchecked JKM tick is not sent to the AI, and its retired
        flag cannot reach the prompt either. The STR line stays exactly as it was."""
        ticked = make_application('shortlisted', student=make_student(
            household_income=5000, household_size=4, receives_str=True, receives_jkm=True))
        prompt = gap_engine._build_gap_prompt(ticked)
        flags = prompt.split('PRE-INTERVIEW FLAGS', 1)[1].split('ALREADY ANSWERED', 1)[0]
        self.assertNotIn('(unavailable)', flags)   # the flag summary really ran
        self.assertNotIn('jkm', prompt.lower())
        self.assertIn('Receives STR: yes', prompt)

    @patch('apps.scholarship.anomaly_engine.detect_anomalies')
    def test_quiet_anomaly_never_reaches_the_prompt(self, mock_detect):
        """TD-1458 (owner, 17 Dec 2026, #1219): a bill in another person's name is information
        only. The flag and the bill holder's name never reach the AI prompt, so it cannot write a
        "whose bill is this?" interview question. A normal flag still does."""
        mock_detect.return_value = [
            {'code': 'utility_holder_unknown', 'params': {'name': 'MADE UP HOLDER'}},
            {'code': 'household_size_one', 'params': {}},
        ]
        summary = gap_engine._flags_summary(self.app)
        self.assertNotIn('utility_holder_unknown', summary)
        self.assertNotIn('MADE UP HOLDER', summary)
        self.assertIn('household_size_one', summary)
        prompt = gap_engine._build_gap_prompt(self.app)
        self.assertNotIn('utility_holder_unknown', prompt)
        self.assertNotIn('MADE UP HOLDER', prompt)

    @patch('apps.scholarship.anomaly_engine.detect_anomalies')
    def test_only_quiet_anomalies_reads_none(self, mock_detect):
        mock_detect.return_value = [{'code': 'utility_holder_unknown', 'params': {'name': 'MADE UP HOLDER'}}]
        self.assertEqual(gap_engine._flags_summary(self.app), '(none)')

    def test_answered_quiet_item_never_reaches_the_prompt(self):
        """TD-1458 review round 2: an ANSWERED quiet item is left out of ALREADY ANSWERED too (the
        student's reply may name the bill holder). An answered normal item still appears."""
        self.app.resolution_items.create(
            code='utility_holder_unknown', kind='explanation', status='resolved',
            resolved_by='student', resolution_text='The bill is in MADE UP HOLDER name')
        self.app.resolution_items.create(
            code='household_size_confirm', kind='explanation', status='resolved',
            resolved_by='student', resolution_text='We are four at home')
        prompt = gap_engine._build_gap_prompt(self.app)
        answered = prompt.split('ALREADY ANSWERED', 1)[1].split("APPLICANT'S OWN WORDS", 1)[0]
        self.assertNotIn('utility_holder_unknown', prompt)
        self.assertNotIn('MADE UP HOLDER', prompt)
        self.assertIn('household_size_confirm', answered)
        self.assertIn('We are four at home', answered)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestSuggestGapsEndpoint(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)
        cls.profile = StudentProfile.objects.create(supabase_user_id=STUDENT, nric='030303-14-1234', name='Priya')
        cls.app = ScholarshipApplication.objects.create(cohort=cls.cohort, profile=cls.profile, status='shortlisted')
        cls.reviewer = PartnerAdmin.objects.create(supabase_user_id=REVIEWER, role='reviewer', is_active=True,
                                                   name='Rev', email='r@x.com', first_seen_at=timezone.now())
        cls.app.assigned_to = cls.reviewer
        cls.app.save(update_fields=['assigned_to'])
        PartnerAdmin.objects.create(supabase_user_id=VIEWER, role='admin', is_active=True,
                                    name='Vie', email='v@x.com', first_seen_at=timezone.now())

    def setUp(self):
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    def _url(self):
        return f'/api/v1/admin/scholarship/applications/{self.app.id}/suggest-gaps/'

    @patch('apps.scholarship.gap_engine.generate_interview_gaps')
    def test_reviewer_stores_gaps(self, mock_gen):
        mock_gen.return_value = {'gaps': [{'code': 'g1', 'question': 'Q?', 'why': 'W'}]}
        self._auth(REVIEWER)
        r = self.client.post(self._url())
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertEqual(self.app.interview_gaps[0]['code'], 'g1')
        self.assertIsNotNone(self.app.interview_gaps_run_at)

    @patch('apps.scholarship.gap_engine.generate_interview_gaps')
    def test_append_extends_existing(self, mock_gen):
        self.app.interview_gaps = [{'code': 'g1', 'question': 'Q1?', 'why': 'W'}]
        self.app.save(update_fields=['interview_gaps'])
        mock_gen.return_value = {'gaps': [{'code': 'g2', 'question': 'Q2?', 'why': 'W2'}]}
        self._auth(REVIEWER)
        r = self.client.post(self._url(), {'append': True}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        codes = [g['code'] for g in self.app.interview_gaps]
        self.assertEqual(codes, ['g1', 'g2'])                      # appended, not replaced
        self.assertEqual(mock_gen.call_args.kwargs.get('existing'),
                         [{'code': 'g1', 'question': 'Q1?', 'why': 'W'}])

    @patch('apps.scholarship.gap_engine.generate_interview_gaps')
    def test_fresh_replaces_existing(self, mock_gen):
        self.app.interview_gaps = [{'code': 'old', 'question': 'Old?', 'why': 'W'}]
        self.app.save(update_fields=['interview_gaps'])
        mock_gen.return_value = {'gaps': [{'code': 'new', 'question': 'New?', 'why': 'W'}]}
        self._auth(REVIEWER)
        r = self.client.post(self._url())   # no append → replace
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertEqual([g['code'] for g in self.app.interview_gaps], ['new'])

    @patch('apps.scholarship.gap_engine.generate_interview_gaps')
    def test_viewer_forbidden(self, mock_gen):
        self._auth(VIEWER)
        r = self.client.post(self._url())
        self.assertEqual(r.status_code, 403)
        mock_gen.assert_not_called()

    @patch('apps.scholarship.gap_engine.generate_interview_gaps')
    def test_engine_error_503(self, mock_gen):
        mock_gen.return_value = {'error': 'down'}
        self._auth(REVIEWER)
        self.assertEqual(self.client.post(self._url()).status_code, 503)

    @patch('apps.scholarship.gap_engine.generate_interview_gaps')
    def test_get_detail_does_not_call_gemini(self, mock_gen):
        self.app.assigned_to = PartnerAdmin.objects.get(supabase_user_id=REVIEWER)
        self.app.save(update_fields=['assigned_to'])
        self._auth(REVIEWER)
        r = self.client.get(f'/api/v1/admin/scholarship/applications/{self.app.id}/')
        self.assertEqual(r.status_code, 200)
        mock_gen.assert_not_called()
