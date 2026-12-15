"""The AI registry, and the guard that stops it going stale.

`halatuju/ai_registry.py` answers "which AI version is each job set to". It is only worth having
if it is COMPLETE, and a hand-maintained list is complete for about a month. So the load-bearing
test here is not that the list is right today — it is that a NEW AI job cannot be added without
appearing on it.
"""
import pathlib
import re

from django.test import TestCase, override_settings

from halatuju import ai_registry

API_ROOT = pathlib.Path(__file__).resolve().parents[3]

#: A file "calls AI" if it reaches a provider directly, or through one of the two shared seams.
#: Kept as separate patterns rather than one alternation so a failure message can say WHICH.
_CALLS_AI = re.compile(
    r'genai\.Client\('                     # its own provider client
    r'|_call_gemini_json\('                # the structured-read seam
    r'|_call_gemini_text\('                # the prose seam
    r'|record_usage\(\s*usage\.(GEMINI|OPENAI)'   # metered as an AI call
)

#: Files that match the pattern and are NOT jobs, each for a stated reason. A bare exclude list
#: rots as quietly as the registry would, so every entry says why it is here.
_NOT_A_JOB = {
    # Defines the constants the pattern looks for; meters everything, calls nothing.
    'apps/scholarship/usage.py',
    # TD-584: the hand-over the courses Gemini commands meter through; it records tokens, calls nothing.
    'apps/scholarship/usage_hook.py',
    # The seams themselves are named by the jobs that use them, not listed as jobs.
    # (`vision.py` and `profile_engine.py` ARE jobs as well, so they are not excluded.)
    #
    # Transport, not work. Code health H7 lifted the single-model Gemini call out of
    # `apply_copy_draft`, `sponsor_terms` and `contracts`, where it was written three times, and
    # CH-07 (2026-11-19) gave the seam one home, `contracts._gemini_generate`. All three features
    # are registered jobs; this file is the shared body it calls and starts nothing of its own. It
    # meters every call, exactly as each copy did, so nothing escapes attribution by being here.
    # Its `generate_with_fallback` (Gemini Phase 1) only calls those seams again, once per model.
    'apps/scholarship/gemini.py',
    # OCR-16: the one shared ask of the four genuineness jobs (ic_genuine, results_genuine,
    # doc_genuine, sample_stamp), each registered by its own module. It picks their model from
    # GENUINENESS_MODEL (the registry reads that live) and starts nothing of its own.
    'apps/scholarship/genuineness/ai_model.py',
}


def _source_files():
    """Every non-test, non-eval Python file under the app tree."""
    for p in API_ROOT.rglob('*.py'):
        rel = p.relative_to(API_ROOT).as_posix()
        if not rel.startswith('apps/'):
            continue
        if '/tests/' in rel or '/eval/' in rel or '/migrations/' in rel:
            continue
        yield rel, p


def _files_that_call_ai():
    out = set()
    for rel, p in _source_files():
        try:
            src = p.read_text(encoding='utf-8')
        except OSError:            # pragma: no cover — unreadable file is not a test failure
            continue
        if _CALLS_AI.search(src):
            out.add(rel)
    return out - _NOT_A_JOB


class TestTheRegistryCannotGoStale(TestCase):
    def test_every_file_that_calls_AI_is_a_registered_job(self):
        """⚠ THE POINT OF THE WHOLE SPRINT. Without this the list is a snapshot of 2026-09-11 and
        the next AI job ships invisible — which is exactly the state the sprint was called to end
        (the model name was already recorded on every call and nothing read it back).

        ⚠ COUNTED BY FILE, NOT BY NAME. A guard asking "does the registry mention gemini?" is
        satisfied by an import line (lessons.md, 2026-09-07); this asks whether each file that can
        reach a model is accounted for, which an import cannot fake.
        """
        registered = {j['module'] for j in ai_registry.JOBS}
        calling = _files_that_call_ai()
        missing = sorted(calling - registered)
        self.assertEqual(missing, [], (
            'These files reach an AI model and are not in halatuju/ai_registry.JOBS. Add an entry '
            '(or, if it genuinely is not a job, add it to _NOT_A_JOB WITH A REASON):\n  '
            + '\n  '.join(missing)))

    def test_and_the_guard_would_actually_notice(self):
        """Drive over the bump: prove the scanner finds a real seam rather than returning an
        empty set, which would make the assertion above pass for ever."""
        calling = _files_that_call_ai()
        self.assertIn('apps/scholarship/vision/gemini_read.py', calling)   # audit A3.1: was vision.py
        self.assertIn('apps/scholarship/profile_engine.py', calling)
        self.assertGreaterEqual(len(calling), 10)

    def test_the_walk_itself_still_reads_the_whole_app_tree(self):
        """THE OTHER FLOOR (TD-276, code health H16). The test above floors the files that MATCH;
        this floors the files the walk even looked at. They fail differently: if `apps/` moved,
        the matches go to zero and that test says "vision.py is missing", which reads as a deleted
        module rather than as a walk that stopped walking. ~280 source files on 2026-09-20; a
        minimum, so every new module in the app tree leaves this green."""
        walked = list(_source_files())
        self.assertGreaterEqual(len(walked), 250, (
            f'THE FLOOR: the AI-registry walk read only {len(walked)} source file(s) under '
            f'{API_ROOT}. The app tree MOVED, or the rglob stopped matching. Follow the code and '
            f're-point API_ROOT — a walk that reads nothing finds no unregistered AI job and '
            f'passes for ever.'))

    def test_no_registered_job_points_at_a_file_that_is_gone(self):
        """The other direction: a job whose module was deleted or renamed would leave the screen
        naming something that no longer exists."""
        for job in ai_registry.JOBS:
            with self.subTest(job=job['key']):
                self.assertTrue((API_ROOT / job['module']).exists(),
                                f"{job['key']} names {job['module']}, which is not there")


class TestItResolvesRatherThanRemembers(TestCase):
    def test_a_setting_backed_job_reads_the_setting_live(self):
        """⚠ THE REASON THE REGISTRY STORES NO MODEL NAMES. If it kept its own copy, this screen
        would keep saying 3.8-flash after somebody moved the setting, and the reader would have no
        way to tell. Overriding the setting must move the answer."""
        with override_settings(CONTRACT_QUIZ_MODEL='gemini-9.9-imaginary'):
            job = next(j for j in ai_registry.snapshot() if j['key'] == 'contract_quiz')
            self.assertEqual(job['model'], 'gemini-9.9-imaginary')

    def test_a_former_pro_job_lists_its_flash_fallbacks(self):
        """Gemini Phase 1 (owner, 2026-11-10): the contract quiz, sponsor terms and request triage
        fall back down the Flash cascade, so the screen shows the cascade after the setting — in
        the order `gemini.generate_with_fallback` actually tries them, without a repeat."""
        from apps.scholarship.profile_engine import MODEL_CASCADE, cascade_from
        with override_settings(CONTRACT_QUIZ_MODEL='gemini-9.9-imaginary',
                               REQUESTS_TRIAGE_MODEL=MODEL_CASCADE[0]):
            jobs = {j['key']: j for j in ai_registry.snapshot()}
        for key in ('contract_quiz', 'sponsor_terms'):
            with self.subTest(job=key):
                self.assertEqual(jobs[key]['model'], 'gemini-9.9-imaginary')
                self.assertEqual(jobs[key]['fallbacks'], list(MODEL_CASCADE))
        self.assertEqual(jobs['request_triage']['model'], MODEL_CASCADE[0])
        self.assertEqual(jobs['request_triage']['fallbacks'], list(MODEL_CASCADE[1:]))
        # Gemini Phase 2 Option A (2026-11-14): the apply-copy draft falls back too now.
        self.assertEqual([jobs['apply_copy']['model']] + jobs['apply_copy']['fallbacks'],
                         cascade_from(jobs['apply_copy']['model']))
        self.assertNotEqual(jobs['apply_copy']['fallbacks'], [])

    def test_a_cascade_backed_job_reads_the_live_list(self):
        job = next(j for j in ai_registry.snapshot() if j['key'] == 'doc_read')
        from apps.scholarship.profile_engine import MODEL_CASCADE
        self.assertEqual([job['model']] + job['fallbacks'], list(MODEL_CASCADE))

    def test_the_ordinary_flash_jobs_start_on_3_8_with_3_6_and_3_5_lite_after_it(self):
        """Gemini Phase 2 Option A (owner, 2026-11-14): every Flash job moves to 3.8 Flash first,
        then (OCR-17, 2026-11-28) 3.6 Flash and 3.5 Flash-Lite as its fallbacks; no 2.5 model."""
        jobs = {j['key']: j for j in ai_registry.snapshot()}
        for key in ('doc_read', 'offer_read', 'income_approval', 'interview_gaps', 'answer_relevance',
                    'spend_category', 'student_profile', 'profile_refine', 'doc_help',
                    'verdict_narrative', 'spend_summary', 'counsellor_report', 'apply_copy'):
            with self.subTest(job=key):
                self.assertEqual(jobs[key]['model'], 'gemini-3.8-flash')
                self.assertEqual(jobs[key]['fallbacks'], ['gemini-3.6-flash', 'gemini-3.5-flash-lite'])
        for key in ('course_careers', 'stpm_headlines'):
            with self.subTest(job=key):
                self.assertEqual(jobs[key]['model'], 'gemini-3.8-flash')
                self.assertEqual(jobs[key]['fallbacks'], ['gemini-3.6-flash', 'gemini-3.5-flash-lite'])

    def test_the_jobs_the_owner_kept_on_2_5_still_start_there(self):
        """THE EXCEPTIONS. Genuineness was not tested on 3.8: the four genuineness jobs stay on
        2.5 Flash first, exactly as before, while GENUINENESS_MODEL is unset (OCR-16 default)."""
        jobs = {j['key']: j for j in ai_registry.snapshot()}
        for key in ('ic_genuine', 'results_genuine', 'doc_genuine', 'sample_stamp'):
            with self.subTest(job=key):
                self.assertEqual(jobs[key]['model'], 'gemini-2.5-flash')
                self.assertEqual(jobs[key]['fallbacks'], ['gemini-2.5-flash-lite'])
                self.assertNotIn('gemini-3.8-flash', [jobs[key]['model']] + jobs[key]['fallbacks'])

    def test_the_genuineness_jobs_show_the_setting_live(self):
        """OCR-16: once GENUINENESS_MODEL names 3.8 Flash, the screen shows the four checks on that
        one model with no fallback; a refused value (a 2.5 name) leaves them on 2.5."""
        with override_settings(GENUINENESS_MODEL='gemini-3.8-flash'):
            jobs = {j['key']: j for j in ai_registry.snapshot()}
        with override_settings(GENUINENESS_MODEL='gemini-2.5-pro'):
            refused = {j['key']: j for j in ai_registry.snapshot()}
        for key in ('ic_genuine', 'results_genuine', 'doc_genuine', 'sample_stamp'):
            with self.subTest(job=key):
                self.assertEqual(jobs[key]['model'], 'gemini-3.8-flash')
                self.assertEqual(jobs[key]['fallbacks'], [])
                self.assertEqual(refused[key]['model'], 'gemini-2.5-flash')

    def test_the_results_slip_read_is_on_3_8_only(self):
        """OCR-first S5: the SPM slip read moved off 2.5 to 3.8 Flash ONLY — checked answers and
        one 3.8 retry (`vision/slip_read.py`), no 2.5 fallback. The screen shows exactly that."""
        job = {j['key']: j for j in ai_registry.snapshot()}['results_slip_read']
        self.assertEqual(job['model'], 'gemini-3.8-flash')
        self.assertEqual(job['fallbacks'], [])

    def test_a_fallback_list_never_repeats_the_first_model(self):
        # Otherwise the screen reads "gemini-2.5-flash, then gemini-2.5-flash" — which looks like
        # a bug in the cascade rather than a bug in the display.
        for job in ai_registry.snapshot():
            with self.subTest(job=job['key']):
                self.assertNotIn(job['model'], job['fallbacks'])

    def test_a_hardcoded_job_is_flagged_as_fixed(self):
        """⚠ NOT HIDDEN. Two batch commands write the model into the source, so changing them
        needs a deploy. That is the single most useful thing this list can tell somebody planning
        an upgrade, so it is a flag on the row rather than a footnote."""
        fixed = {j['key'] for j in ai_registry.snapshot() if j['fixed']}
        self.assertEqual(fixed, {'course_careers', 'stpm_headlines'})

    def test_the_one_job_with_a_second_provider_says_so(self):
        # The counsellor report falls through to OpenAI — a different key, a different bill. It
        # has never fired on production, which is exactly why an upgrade pass would walk past it.
        job = next(j for j in ai_registry.snapshot() if j['key'] == 'counsellor_report')
        self.assertEqual(job['fallback_provider'], 'openai')
        self.assertEqual(job['fallback_model'], 'gpt-4o-mini')

    def test_models_in_use_covers_the_fallbacks_and_the_other_provider(self):
        models = ai_registry.models_in_use()
        self.assertIn('gemini-3.8-flash', models)      # the pro cascade + three settings
        # Gemini Phase 1 (2026-11-10): 2.5 Pro answers 404 for our key; nothing may reach it.
        self.assertNotIn('gemini-2.5-pro', models)
        self.assertIn('gemini-2.5-flash-lite', models)  # bottom of the cascade; a real reachable
        # Superseded 2026-10-24: this line used to pin 'gemini-2.0-flash' as the bottom of the
        # cascade. Google retired that model (404) and it was removed from every cascade, because
        # the cascade error then reported its 404 instead of the real cause (a 402).
        self.assertNotIn('gemini-2.0-flash', models)
        self.assertIn('gpt-4o-mini', models)           # the OpenAI fallback
