"""The courses app's door to the Gemini usage meter (TD-584).

The meter lives in the scholarship app (`apps/scholarship/usage.py`) and the `courses -> scholarship`
import budget is full (`test_code_standards`, `counts.courses_to_scholarship_imports`). So this module
imports NOTHING from scholarship: the scholarship app REGISTERS its writer here at start-up
(`ScholarshipConfig.ready`), the same "registered, not imported" pattern as `staff_activity_hook`.

Best-effort like the meter: it never raises, and with no writer registered it records nothing.
"""
import logging

logger = logging.getLogger(__name__)

#: `apps.scholarship.usage_hook.record_gemini`, set by `ScholarshipConfig.ready`. None = not registered.
RECORDER = None


def record(response, model, source):
    """Hand one Gemini call's tokens to the registered writer (platform-side job: no organisation)."""
    try:
        if RECORDER is not None:
            RECORDER(response, model, source)
    except Exception as exc:   # the meter swallows its own faults; this guards the hand-over itself
        logger.warning('gemini usage hand-over failed for %r: %s', source, type(exc).__name__)
