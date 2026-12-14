"""Shared stand-ins for the AI-outage tests (``test_ai_outage.py``, ``test_ai_outage_sweep.py``).

Moved out of the one 884-line test file when it was split (TD-1071); nothing here changed."""
from unittest.mock import MagicMock, patch

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import create_document

#: What Google returned all day on 2026-10-23/24, per model.
_402 = ("402 RESOURCE_EXHAUSTED. {'error': {'code': 402, 'message': 'Your prepayment credits are "
        "depleted. Please go to AI Studio to manage your project and billing.', 'status': "
        "'RESOURCE_EXHAUSTED'}}")
_404 = "404 NOT_FOUND. {'error': {'code': 404, 'message': 'models/gemini-2.0-flash is not found'}}"
_IMAGE = b'\xff\xd8\xff\xe0 not a real jpeg, never decoded'


def _bad_key():
    """What Gemini answers a revoked or mistyped key with — a 400, not a 401/403."""
    from google.genai import errors as genai_errors
    return genai_errors.ClientError(400, {'error': {
        'code': 400, 'status': 'INVALID_ARGUMENT',
        'message': 'API key not valid. Please pass a valid API key.',
        'details': [{'@type': 'type.googleapis.com/google.rpc.ErrorInfo', 'reason': 'API_KEY_INVALID'}]}})


_BAD_KEY = _bad_key()
_SERVICE_READ = {'fields': {}, 'warnings': [], 'student_verdict': 'review_manually', 'capture': 'ai',
                 'error': f'All AI models failed: gemini-2.5-flash: {_402[:80]}', 'service_error': True}


def _gemini_client(errors_by_model):
    """A stand-in `genai.Client` whose every model call raises that model's own error, and which
    records the models it was asked for."""
    client = MagicMock()
    client.asked = []

    def generate_content(model, contents, config=None):
        client.asked.append(model)
        raise RuntimeError(errors_by_model[model])
    client.models.generate_content.side_effect = generate_content
    return client


def _gemini_down():
    """Patch the SDK so every model in the cascade answers 402 — the incident, at the provider."""
    client = _gemini_client({m: _402 for m in ('gemini-2.5-flash', 'gemini-2.5-flash-lite',
                                               'gemini-3.8-flash')})
    return patch('google.genai.Client', return_value=client)


def _doc(application, doc_type, **kw):
    kw.setdefault('storage_path', f'test/{doc_type}/{ApplicantDocument.objects.count()}')
    kw.setdefault('content_type', 'image/jpeg')
    return create_document(application, doc_type, **kw)    # TD-115: extra live copies take their own slot
