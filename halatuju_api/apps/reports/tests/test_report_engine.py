"""
Tests for the AI report engine.

All Gemini API calls are mocked — no real API keys needed.

Covers:
- Prompt formatting (BM and EN)
- Data formatting helpers (grades, signals, courses, insights)
- Model cascade behaviour (fallback on failure)
- Missing API key handling
- View integration (generate endpoint)
"""
from unittest.mock import patch, MagicMock

from django.test import TestCase

from apps.reports.report_engine import (
    generate_report,
    _format_grades,
    _format_stpm_grades,
    _format_signals,
    _format_courses,
    _format_insights,
    SIGNAL_LABELS,
    STRENGTH_LABELS,
)
from apps.reports.prompts import get_prompt


# Sample data matching real eligibility output (engine keys)
SAMPLE_GRADES = {
    'bm': 'A',
    'eng': 'B+',
    'math': 'B',
    'sci': 'A-',
    'hist': 'B+',
}

SAMPLE_COURSES = [
    {
        'course_id': 'DIP001',
        'course_name': 'Diploma Kejuruteraan Mekanikal',
        'level': 'Diploma',
        'field': 'Kejuruteraan',
        'source_type': 'poly',
        'merit_label': 'High',
    },
    {
        'course_id': 'DIP002',
        'course_name': 'Diploma Kejuruteraan Elektrik',
        'level': 'Diploma',
        'field': 'Kejuruteraan',
        'source_type': 'poly',
        'merit_label': 'Fair',
    },
    {
        'course_id': 'TVET01',
        'course_name': 'Sijil Teknologi Automotif',
        'level': 'Sijil',
        'field': 'Automotif',
        'source_type': 'tvet',
        'merit_label': None,
    },
]

SAMPLE_INSIGHTS = {
    'stream_breakdown': [
        {'source_type': 'poly', 'label': 'Politeknik', 'count': 2},
        {'source_type': 'tvet', 'label': 'TVET', 'count': 1},
    ],
    'top_fields': [
        {'field': 'Kejuruteraan', 'count': 2},
        {'field': 'Automotif', 'count': 1},
    ],
    'level_distribution': [
        {'level': 'Diploma', 'count': 2},
        {'level': 'Sijil', 'count': 1},
    ],
    'merit_summary': {'high': 1, 'fair': 1, 'low': 0, 'no_data': 1},
    'summary_text': 'Anda layak memohon 3 kursus merentasi 2 aliran.',
}

SAMPLE_SIGNALS = {
    'work_style': {'hands_on': 3, 'creative': 1},
    'environment': {'workshop_environment': 2, 'office_environment': 1},
}


class TestFormatHelpers(TestCase):
    """Test data formatting functions."""

    def test_format_grades_with_data(self):
        """Grades are formatted with Malay subject labels."""
        result = _format_grades(SAMPLE_GRADES)
        self.assertIn('Bahasa Melayu: A', result)
        self.assertIn('Matematik: B', result)
        self.assertIn('Bahasa Inggeris: B+', result)

    def test_format_grades_empty(self):
        """Empty grades return a safe default."""
        result = _format_grades({})
        self.assertIn('Tiada', result)

    def test_format_signals_with_data(self):
        """Signals are formatted into human-readable BM labels."""
        result = _format_signals(SAMPLE_SIGNALS, lang='bm')
        self.assertIn('Kerja Amali', result)
        self.assertIn('kuat', result)
        self.assertNotIn('kuiz belum', result)

    def test_format_signals_empty(self):
        """Empty signals indicate quiz not taken."""
        result = _format_signals({}, lang='bm')
        self.assertIn('kuiz belum', result)

    def test_format_signals_bm_labels(self):
        """BM output uses Malay labels and strength words."""
        result = _format_signals(SAMPLE_SIGNALS, lang='bm')
        self.assertIn('Kecenderungan pelajar:', result)
        self.assertIn('- Kerja Amali (kuat)', result)
        self.assertIn('- Kreatif (sederhana)', result)
        self.assertIn('- Persekitaran Bengkel (kuat)', result)
        self.assertIn('- Persekitaran Pejabat (sederhana)', result)

    def test_format_signals_en_labels(self):
        """EN output uses English labels and strength words."""
        result = _format_signals(SAMPLE_SIGNALS, lang='en')
        self.assertIn('Student inclinations:', result)
        self.assertIn('- Hands-on Work (strong)', result)
        self.assertIn('- Creative (moderate)', result)
        self.assertIn('- Workshop Environment (strong)', result)
        self.assertIn('- Office Environment (moderate)', result)

    def test_format_signals_empty_en(self):
        """Empty signals in EN return English message."""
        result = _format_signals({}, lang='en')
        self.assertIn('quiz not taken', result)

    def test_format_signals_none(self):
        """None signals return safe default."""
        result = _format_signals(None, lang='bm')
        self.assertIn('kuiz belum', result)

    def test_format_signals_all_zero(self):
        """All-zero signals return no dominant message."""
        signals = {'work_style': {'hands_on': 0, 'creative': 0}}
        result = _format_signals(signals, lang='bm')
        self.assertIn('Tiada kecenderungan dominan', result)

    def test_format_signals_unknown_key_is_skipped(self):
        """TD-706: an unknown signal key is skipped, never echoed raw into the prompt."""
        signals = {'misc': {'unknown_signal': 2}, 'work_style': {'hands_on': 2}}
        result = _format_signals(signals, lang='bm')
        self.assertNotIn('unknown_signal', result)
        self.assertIn('- Kerja Amali (kuat)', result)

    def test_format_signals_only_unknown_keys_is_no_dominant(self):
        """TD-706: with nothing labelled left, it reads as no dominant inclination."""
        result = _format_signals({'misc': {'unknown_signal': 2}}, lang='en')
        self.assertEqual(result, 'No dominant inclinations detected.')

    def test_format_signals_strength_threshold(self):
        """Score >= 2 is kuat/strong, score 1 is sederhana/moderate."""
        signals = {'test': {'hands_on': 2, 'creative': 1}}
        bm = _format_signals(signals, lang='bm')
        self.assertIn('Kerja Amali (kuat)', bm)
        self.assertIn('Kreatif (sederhana)', bm)
        en = _format_signals(signals, lang='en')
        self.assertIn('Hands-on Work (strong)', en)
        self.assertIn('Creative (moderate)', en)

    def test_format_courses_limits_to_five(self):
        """At most 5 courses are formatted (default limit)."""
        many_courses = SAMPLE_COURSES * 5  # 15 courses
        result = _format_courses(many_courses)
        lines = [l for l in result.strip().split('\n') if l.strip()]
        self.assertEqual(len(lines), 5)

    def test_format_insights_includes_summary(self):
        """Insights formatting includes the summary text."""
        result = _format_insights(SAMPLE_INSIGHTS)
        self.assertIn('3 kursus', result)
        self.assertIn('Kejuruteraan', result)


class TestPrompts(TestCase):
    """Test prompt template functions."""

    def test_get_prompt_bm(self):
        """BM prompt contains Malay text."""
        prompt = get_prompt('bm')
        self.assertIn('kaunselor', prompt)
        self.assertIn('{student_name}', prompt)

    def test_get_prompt_en(self):
        """EN prompt contains English text."""
        prompt = get_prompt('en')
        self.assertIn('career counselor', prompt)
        self.assertIn('{student_name}', prompt)

    def test_prompt_has_no_persona_placeholders(self):
        """Neither BM nor EN prompt contains persona placeholders."""
        bm = get_prompt('bm')
        en = get_prompt('en')
        for prompt in (bm, en):
            self.assertNotIn('{counsellor_name}', prompt)
            self.assertNotIn('{gender_context}', prompt)


class TestGenerateReport(TestCase):
    """Test the generate_report function with mocked Gemini."""

    @patch('apps.reports.report_engine.settings')
    def test_missing_api_key_returns_error(self, mock_settings):
        """Missing GEMINI_API_KEY returns an error dict."""
        mock_settings.GEMINI_API_KEY = ''

        result = generate_report(
            grades=SAMPLE_GRADES,
            eligible_courses=SAMPLE_COURSES,
            insights=SAMPLE_INSIGHTS,
        )
        self.assertIn('error', result)
        self.assertIn('API key', result['error'])

    @patch('google.genai.Client')
    @patch('apps.reports.report_engine.settings')
    def test_successful_generation(self, mock_settings, mock_client_cls):
        """Successful Gemini call returns markdown + metadata."""
        mock_settings.GEMINI_API_KEY = 'test-key'

        mock_response = MagicMock()
        mock_response.text = 'Salam sejahtera pelajar...'

        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        result = generate_report(
            grades=SAMPLE_GRADES,
            eligible_courses=SAMPLE_COURSES,
            insights=SAMPLE_INSIGHTS,
            lang='bm',
        )

        self.assertIn('markdown', result)
        self.assertIn('model_used', result)
        self.assertNotIn('counsellor_name', result)
        self.assertNotIn('error', result)

    @patch('google.genai.Client')
    @patch('apps.reports.report_engine.settings')
    def test_cascade_fallback_on_failure(self, mock_settings, mock_client_cls):
        """If first model fails, cascade tries the next one."""
        mock_settings.GEMINI_API_KEY = 'test-key'

        mock_response = MagicMock()
        mock_response.text = 'Report from fallback model.'

        call_count = [0]

        def side_effect(**kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise Exception('Rate limited')
            return mock_response

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = side_effect
        mock_client_cls.return_value = mock_client

        result = generate_report(
            grades=SAMPLE_GRADES,
            eligible_courses=SAMPLE_COURSES,
            insights=SAMPLE_INSIGHTS,
        )

        self.assertIn('markdown', result)
        self.assertNotIn('error', result)
        # Should have tried at least 2 models
        self.assertGreaterEqual(call_count[0], 2)


class TestOpenAIFallback(TestCase):
    """Test OpenAI fallback when all Gemini models fail."""

    @patch('apps.reports.report_engine.settings')
    def test_openai_fallback_skipped_when_no_key(self, mock_settings):
        """When OPENAI_API_KEY is empty, returns Gemini error without trying OpenAI."""
        mock_settings.GEMINI_API_KEY = ''
        mock_settings.OPENAI_API_KEY = ''

        result = generate_report(
            grades=SAMPLE_GRADES,
            eligible_courses=SAMPLE_COURSES,
            insights=SAMPLE_INSIGHTS,
        )
        self.assertIn('error', result)

    @patch('openai.OpenAI')
    @patch('google.genai.Client')
    @patch('apps.reports.report_engine.settings')
    def test_openai_fallback_on_gemini_failure(self, mock_settings, mock_genai_cls, mock_openai_cls):
        """When all Gemini models fail, OpenAI fallback is used."""
        mock_settings.GEMINI_API_KEY = 'test-gemini-key'
        mock_settings.OPENAI_API_KEY = 'test-openai-key'

        # Gemini always fails
        mock_genai_client = MagicMock()
        mock_genai_client.models.generate_content.side_effect = Exception('Gemini down')
        mock_genai_cls.return_value = mock_genai_client

        # OpenAI succeeds
        mock_message = MagicMock()
        mock_message.content = 'Report from OpenAI fallback.'
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_completion = MagicMock()
        mock_completion.choices = [mock_choice]

        mock_openai_client = MagicMock()
        mock_openai_client.chat.completions.create.return_value = mock_completion
        mock_openai_cls.return_value = mock_openai_client

        result = generate_report(
            grades=SAMPLE_GRADES,
            eligible_courses=SAMPLE_COURSES,
            insights=SAMPLE_INSIGHTS,
            lang='bm',
        )

        self.assertIn('markdown', result)
        self.assertEqual(result['markdown'], 'Report from OpenAI fallback.')
        self.assertEqual(result['model_used'], 'gpt-4o-mini')
        self.assertNotIn('error', result)

    @patch('openai.OpenAI')
    @patch('google.genai.Client')
    @patch('apps.reports.report_engine.settings')
    def test_both_gemini_and_openai_fail(self, mock_settings, mock_genai_cls, mock_openai_cls):
        """When both Gemini and OpenAI fail, returns error."""
        mock_settings.GEMINI_API_KEY = 'test-gemini-key'
        mock_settings.OPENAI_API_KEY = 'test-openai-key'

        mock_genai_client = MagicMock()
        mock_genai_client.models.generate_content.side_effect = Exception('Gemini down')
        mock_genai_cls.return_value = mock_genai_client

        mock_openai_client = MagicMock()
        mock_openai_client.chat.completions.create.side_effect = Exception('OpenAI down')
        mock_openai_cls.return_value = mock_openai_client

        result = generate_report(
            grades=SAMPLE_GRADES,
            eligible_courses=SAMPLE_COURSES,
            insights=SAMPLE_INSIGHTS,
        )

        self.assertIn('error', result)
        self.assertIn('All AI models failed', result['error'])
        self.assertNotIn('OpenAI down', result['error'])      # TD-869: class name only, never the raw text


class TestStpmPrompt(TestCase):
    """Test STPM prompt templates."""

    def test_get_prompt_stpm_bm(self):
        prompt = get_prompt('bm', exam_type='stpm')
        self.assertIn('{student_name}', prompt)
        self.assertIn('{academic_context}', prompt)
        self.assertIn('STPM', prompt)

    def test_get_prompt_stpm_en(self):
        prompt = get_prompt('en', exam_type='stpm')
        self.assertIn('{student_name}', prompt)
        self.assertIn('STPM', prompt)

    def test_get_prompt_defaults_to_spm(self):
        prompt = get_prompt('bm')
        self.assertIn('SPM', prompt)

    def test_stpm_prompts_have_same_placeholders_as_spm(self):
        spm_bm = get_prompt('bm', exam_type='spm')
        stpm_bm = get_prompt('bm', exam_type='stpm')
        placeholders = ['{student_name}', '{student_profile}', '{academic_context}',
                       '{recommended_courses}', '{insights_summary}']
        for p in placeholders:
            self.assertIn(p, spm_bm, f'{p} missing from SPM BM prompt')
            self.assertIn(p, stpm_bm, f'{p} missing from STPM BM prompt')

    def test_stpm_bm_has_no_persona_placeholders(self):
        prompt = get_prompt('bm', exam_type='stpm')
        self.assertNotIn('{counsellor_name}', prompt)
        self.assertNotIn('{gender_context}', prompt)

    def test_stpm_en_has_no_persona_placeholders(self):
        prompt = get_prompt('en', exam_type='stpm')
        self.assertNotIn('{counsellor_name}', prompt)
        self.assertNotIn('{gender_context}', prompt)


class TestSmartCourseSelection(TestCase):
    """Test fit_score sorting and display in course formatting."""

    def test_courses_sorted_by_fit_score(self):
        """Courses are sorted by fit_score descending."""
        courses = [
            {'course_name': 'Low', 'field': 'A', 'fit_score': 30},
            {'course_name': 'High', 'field': 'B', 'fit_score': 70},
            {'course_name': 'Mid', 'field': 'C', 'fit_score': 50},
        ]
        result = _format_courses(courses)
        lines = result.strip().split('\n')
        self.assertTrue(lines[0].startswith('1. High'))
        self.assertTrue(lines[1].startswith('2. Mid'))
        self.assertTrue(lines[2].startswith('3. Low'))

    def test_courses_limit_5(self):
        """Default limit is 5 courses."""
        courses = [{'course_name': f'C{i}', 'field': 'X', 'fit_score': i}
                   for i in range(10)]
        result = _format_courses(courses)
        lines = [l for l in result.strip().split('\n') if l.strip()]
        self.assertEqual(len(lines), 5)

    def test_courses_without_fit_score_still_work(self):
        """Courses without fit_score default to 0 and still format."""
        courses = [
            {'course_name': 'A', 'field': 'X'},
            {'course_name': 'B', 'field': 'Y'},
        ]
        result = _format_courses(courses)
        self.assertIn('A', result)
        self.assertIn('B', result)

    def test_fit_score_displayed(self):
        """fit_score is shown in the output when present."""
        courses = [{'course_name': 'Test', 'field': 'X', 'fit_score': 65}]
        result = _format_courses(courses)
        self.assertIn('Skor Kesesuaian: 65', result)

    def test_field_display_in_course_format(self):
        """field_display is used instead of raw field key when available."""
        courses = [
            {'course_name': 'Diploma Kejuruteraan', 'field': 'kejuruteraan',
             'field_display': 'Kejuruteraan Mekanikal'},
        ]
        result = _format_courses(courses)
        self.assertIn('Kejuruteraan Mekanikal', result)
        # Raw key should not appear before the display name
        self.assertNotIn('kejuruteraan', result.split('Kejuruteraan Mekanikal')[0])

    def test_field_fallback_when_no_display(self):
        """Falls back to raw field value when field_display is absent."""
        courses = [{'course_name': 'Test', 'field': 'sains'}]
        result = _format_courses(courses)
        self.assertIn('sains', result)


class TestStpmGradeFormatting(TestCase):
    """Test STPM grade formatting for report prompts."""

    def test_format_stpm_grades(self):
        stpm_grades = {'PA': 'B+', 'MATH_T': 'A-', 'PHYSICS': 'B'}
        result = _format_stpm_grades(stpm_grades, cgpa=3.33, muet_band=4)
        self.assertIn('Pengajian Am: B+', result)
        self.assertIn('Matematik T: A-', result)
        self.assertIn('Fizik: B', result)
        self.assertIn('CGPA: 3.33', result)
        self.assertIn('MUET: Band 4', result)

    def test_format_stpm_grades_empty(self):
        result = _format_stpm_grades({}, cgpa=None, muet_band=None)
        self.assertIn('Tiada', result)

    def test_format_stpm_grades_only_cgpa(self):
        result = _format_stpm_grades(None, cgpa=3.50, muet_band=None)
        self.assertIn('CGPA: 3.5', result)
        self.assertNotIn('MUET', result)

    def test_format_stpm_grades_unknown_subject(self):
        result = _format_stpm_grades({'UNKNOWN': 'A'})
        self.assertIn('UNKNOWN: A', result)


class TestExamTypeRouting(TestCase):
    """Test exam_type routing in generate_report."""

    @patch('google.genai.Client')
    @patch('apps.reports.report_engine.settings')
    def test_stpm_uses_stpm_prompt(self, mock_settings, mock_client_cls):
        """STPM exam_type routes to STPM prompt and grade formatter."""
        mock_settings.GEMINI_API_KEY = 'test-key'
        mock_response = MagicMock()
        mock_response.text = 'STPM report'
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        result = generate_report(
            grades={},
            eligible_courses=[{'course_name': 'BSc CS', 'field': 'IT'}],
            insights={},
            student_signals={},
            student_name='Ali',
            lang='bm',
            exam_type='stpm',
            stpm_grades={'PA': 'A', 'MATH_T': 'B+'},
            stpm_cgpa=3.50,
            muet_band=4,
        )
        call_args = mock_client.models.generate_content.call_args
        prompt_text = str(call_args)
        self.assertIn('STPM', prompt_text)
        self.assertIn('CGPA: 3.5', prompt_text)
        self.assertIn('MUET: Band 4', prompt_text)

    @patch('google.genai.Client')
    @patch('apps.reports.report_engine.settings')
    def test_spm_default_uses_spm_prompt(self, mock_settings, mock_client_cls):
        """Default exam_type (SPM) routes to SPM prompt and grade formatter."""
        mock_settings.GEMINI_API_KEY = 'test-key'
        mock_response = MagicMock()
        mock_response.text = 'SPM report'
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        result = generate_report(
            grades={'bm': 'A'},
            eligible_courses=[{'course_name': 'Diploma IT', 'field': 'IT'}],
            insights={},
            lang='bm',
        )
        call_args = mock_client.models.generate_content.call_args
        prompt_text = str(call_args)
        self.assertIn('SPM', prompt_text)


class TestTheThirdRouteAcademicContext(TestCase):
    """Third results route S2b: the prompt's academic block names the qualification and carries
    the CGPA as printed, the server's overall CGPA, co-curriculum, MUET and the SPM grades."""

    def test_it_names_the_qualification_and_both_cgpas(self):
        from apps.reports.report_engine import _format_higher_results
        text = _format_higher_results(
            {'label': 'Matriculation', 'cgpa': 3.5, 'overall_cgpa': 3.47, 'koko': 8.0,
             'muet_band': 4}, {'bm': 'A'})
        self.assertIn('Matriculation (STPM-equivalent)', text)
        self.assertIn('CGPA: 3.50', text)
        self.assertIn('3.47', text)
        self.assertIn('MUET: Band 4', text)
        self.assertIn('SPM', text)

    def test_a_diploma_has_no_co_curriculum_line(self):
        from apps.reports.report_engine import _format_higher_results
        text = _format_higher_results(
            {'label': 'Diploma', 'cgpa': 2.8, 'overall_cgpa': 2.8, 'koko': None, 'muet_band': 3}, {})
        self.assertIn('Diploma (STPM-equivalent)', text)
        self.assertNotIn('urikulum', text)
        self.assertNotIn('Co-curriculum', text)

    @patch('google.genai.Client')
    @patch('apps.reports.report_engine.settings')
    def test_the_third_route_prompt_carries_that_block(self, mock_settings, mock_client_cls):
        mock_settings.GEMINI_API_KEY = 'test-key'
        mock_response = MagicMock()
        mock_response.text = 'ok'
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client
        generate_report(grades={'bm': 'A'}, eligible_courses=SAMPLE_COURSES,
                        insights=SAMPLE_INSIGHTS, lang='en', exam_type='asasi',
                        higher={'label': 'Asasi', 'cgpa': 3.2, 'overall_cgpa': 3.16, 'koko': 7.0,
                                'muet_band': 4})
        prompt = mock_client.models.generate_content.call_args[1]['contents']
        self.assertIn('Asasi (STPM-equivalent)', prompt)
        self.assertNotIn('Tiada maklumat gred STPM', prompt)


# A full main-quiz (SPM-leaver) result: all six categories, as `quiz_engine` saves it.
_MAIN_QUIZ_SIGNALS = {
    'field_interest': {'field_mechanical': 4, 'field_digital': 1, 'field_oil_gas': 0},
    'work_preference_signals': {'hands_on': 3, 'people_helping': 1},
    'learning_tolerance_signals': {'learning_by_doing': 2},
    'environment_signals': {'workshop_environment': 2},
    'value_tradeoff_signals': {'stability_priority': 1},
    'energy_sensitivity_signals': {'high_stamina': 1},
}


def _real_stpm_signals():
    """A real STPM-quiz result: the STPM engine run on the API tests' science submission."""
    from apps.courses.stpm_quiz_engine import process_stpm_quiz
    from apps.courses.tests.test_stpm_quiz_api import valid_submit_payload
    p = valid_submit_payload()
    return process_stpm_quiz(p['answers'], p['subjects'], p['grades'], 'en')['student_signals']


class TestFormatSignalsQuizShapes(TestCase):
    """TD-706: a saved profile can now hold STPM-quiz signals (riasec_seed, field_key, context...).
    The report prompt must carry labels only, never raw keys, and a main-quiz report must read
    exactly as before. (The saved snapshot keeps the raw signals dict, as it always did.)"""

    def test_main_quiz_output_is_pinned(self):
        self.assertEqual(_format_signals(_MAIN_QUIZ_SIGNALS, lang='en'), '\n'.join([
            'Student inclinations:',
            '- Mechanical & Automotive (strong)',
            '- Digital Technology (moderate)',
            '- Hands-on Work (strong)',
            '- Helping People (moderate)',
            '- Learning by Doing (strong)',
            '- Workshop Environment (strong)',
            '- Stability Priority (moderate)',
            '- High Stamina (moderate)',
        ]))
        self.assertEqual(_format_signals(_MAIN_QUIZ_SIGNALS, lang='bm'), '\n'.join([
            'Kecenderungan pelajar:',
            '- Mekanikal & Automotif (kuat)',
            '- Teknologi Digital (sederhana)',
            '- Kerja Amali (kuat)',
            '- Bantu Orang (sederhana)',
            '- Belajar Sambil Buat (kuat)',
            '- Persekitaran Bengkel (kuat)',
            '- Keutamaan Kestabilan (sederhana)',
            '- Stamina Tinggi (sederhana)',
        ]))

    def test_every_main_quiz_signal_has_a_label(self):
        """So skipping unlabelled keys can never drop a main-quiz line."""
        from apps.courses.quiz_engine import SIGNAL_TAXONOMY
        for signals in SIGNAL_TAXONOMY.values():
            for sig in signals:
                self.assertIn(sig, SIGNAL_LABELS, sig)

    def test_real_stpm_result_gives_labels_only(self):
        signals = _real_stpm_signals()
        self.assertIn('riasec_seed', signals)   # the real STPM shape
        self.assertIn('crystallisation_high', signals['context'])
        en = _format_signals(signals, lang='en')
        bm = _format_signals(signals, lang='bm')
        self.assertEqual(en, 'Student inclinations:\n- Engineering (strong)')
        self.assertEqual(bm, 'Kecenderungan pelajar:\n- Kejuruteraan (kuat)')
        for raw in ('riasec_', 'field_', 'crystallisation', 'efficacy', 'resilience',
                    'motivation', 'goal_', 'family_influence'):
            self.assertNotIn(raw, en)
            self.assertNotIn(raw, bm)

    def test_every_stpm_field_signal_has_both_labels(self):
        from apps.courses.stpm_quiz_data import STPM_SIGNAL_TAXONOMY
        for sig in STPM_SIGNAL_TAXONOMY['field_interest']:
            for lang in ('en', 'bm'):
                out = _format_signals({'field_interest': {sig: 2}}, lang=lang)
                self.assertNotIn(sig, out)
                self.assertNotIn('dominan', out)
                self.assertNotIn('dominant', out)

    def test_stpm_keys_without_a_label_are_skipped(self):
        signals = {'riasec_seed': {'riasec_R': 3}, 'field_key': {'field_key_law': 2},
                   'context': {'crystallisation_high': 2}}
        self.assertEqual(_format_signals(signals, lang='en'), 'No dominant inclinations detected.')

    @patch('google.genai.Client')
    @patch('apps.reports.report_engine.settings')
    def test_stpm_prompt_carries_no_raw_keys(self, mock_settings, mock_client_cls):
        mock_settings.GEMINI_API_KEY = 'test-key'
        mock_response = MagicMock()
        mock_response.text = 'ok'
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client
        generate_report(grades={}, eligible_courses=SAMPLE_COURSES, insights=SAMPLE_INSIGHTS,
                        student_signals=_real_stpm_signals(), lang='en', exam_type='stpm',
                        stpm_grades={'PHYSICS': 'A'})
        prompt = mock_client.models.generate_content.call_args[1]['contents']
        self.assertIn('- Engineering (strong)', prompt)
        for raw in ('riasec_R', 'field_engineering', 'crystallisation_high', 'field_key_'):
            self.assertNotIn(raw, prompt)
