"""TD-584: the two course-catalogue Gemini commands log their tokens.

Every client here is a fake: no test builds a real genai client or reaches the network.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings

from apps.courses.management.commands import generate_stpm_headlines, map_course_careers
from apps.scholarship.models import UsageEvent


def _response(text, prompt=120, candidates=30, thoughts=10):
    return SimpleNamespace(
        text=text,
        usage_metadata=SimpleNamespace(
            prompt_token_count=prompt, candidates_token_count=candidates,
            thoughts_token_count=thoughts))


def _client(*responses):
    client = MagicMock()
    client.models.generate_content.side_effect = list(responses)
    return client


class HeadlinesUsageTests(TestCase):
    def test_one_usage_row_per_call_with_model_and_tokens(self):
        client = _client(_response('{"headlines": {"C1": "x"}}'))
        out = generate_stpm_headlines._ask(client, ['sys', 'user'])
        self.assertEqual(out, {'C1': 'x'})
        row = UsageEvent.objects.get()
        self.assertEqual(row.service, 'gemini')
        self.assertEqual(row.model, generate_stpm_headlines.MODEL_CASCADE[0])
        self.assertEqual(row.source, 'stpm_headlines')
        self.assertIsNone(row.organisation_id)
        self.assertEqual((row.input_tokens, row.output_tokens), (120, 40))

    def test_a_failed_parse_still_logs_the_billed_call_and_the_next_model_logs_too(self):
        client = _client(_response('not json'), _response('{"headlines": {"C1": "x"}}'))
        generate_stpm_headlines._ask(client, ['sys', 'user'])
        models = list(UsageEvent.objects.order_by('id').values_list('model', flat=True))
        self.assertEqual(models, generate_stpm_headlines.MODEL_CASCADE[:2])

    def test_a_metering_fault_never_breaks_the_call(self):
        client = _client(_response('{"headlines": {"C1": "x"}}'))
        with patch('apps.scholarship.models.UsageEvent.objects.create',
                   side_effect=RuntimeError('db down')):
            out = generate_stpm_headlines._ask(client, ['sys', 'user'])
        self.assertEqual(out, {'C1': 'x'})


@override_settings(GEMINI_API_KEY='test-key-not-real')
class CareerMapUsageTests(TestCase):
    MASCO = [{'masco_code': '2141-01', 'job_title': 'A'},
             {'masco_code': '2141-02', 'job_title': 'B'}]

    def test_one_usage_row_with_model_and_tokens(self):
        client = _client(_response('2141-01\n2141-02'))
        with patch('google.genai.Client', return_value=client) as ctor:
            codes = map_course_careers.call_gemini('Kursus', 'mekanikal', self.MASCO)
        ctor.assert_called_once()
        self.assertEqual(codes, ['2141-01', '2141-02'])
        row = UsageEvent.objects.get()
        self.assertEqual(row.service, 'gemini')
        self.assertEqual(row.model, map_course_careers.MODEL_CASCADE[0])
        self.assertEqual(row.source, 'career_map')
        self.assertIsNone(row.organisation_id)
        self.assertEqual((row.input_tokens, row.output_tokens), (120, 40))



class HookTests(TestCase):
    def test_with_no_writer_registered_nothing_is_recorded_and_nothing_raises(self):
        from apps.courses import gemini_usage_hook
        with patch.object(gemini_usage_hook, 'RECORDER', None):
            gemini_usage_hook.record(MagicMock(), 'model-x', 'career_map')
        self.assertEqual(UsageEvent.objects.count(), 0)
