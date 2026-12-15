"""The scholarship side of the courses app's Gemini usage door (TD-584).

`ScholarshipConfig.ready` registers `record_gemini` in `apps.courses.gemini_usage_hook`, so the
courses management commands meter their Gemini calls without importing this app.
"""
from . import usage


def record_gemini(response, model, source):
    """Log one call's tokens against ``source``; platform-side, so no organisation."""
    in_tokens, out_tokens = usage.gemini_tokens(response)
    usage.record_usage(usage.GEMINI, model=model, source=source,
                       input_tokens=in_tokens, output_tokens=out_tokens,
                       organisation_id=None)
