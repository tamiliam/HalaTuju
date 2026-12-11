"""IC (MyKad) genuineness fingerprint — moved here from vision.py (behaviour unchanged).

A soft, multimodal "does this look like a real MyKad?" read: report a handful of independent
markers and call it 'likely_genuine' or not. SOFT: never blocks; the reviewer is the authority.
Validated on real ICs 2026-06-12 (genuine = all 8 markers; a typed fake carried only the words
someone typed and failed every physical one → 'suspect').

The Gemini seam is reached via ``vision._call_gemini_json`` (imported lazily inside the function
so the module-level import isn't circular and the test patch target stays valid).
"""
from .ai_model import DEFECT_CODE_PROMPT, DEFECT_CODE_SCHEMA, defect_code

# Version of the IC genuineness model, stored on every result as ``model_version``. History:
#   1.0.0 (2026-11-19, LL3) — first stamped version; the behaviour in use since 2026-06-12 (8 markers,
#                        2.5 Flash first). Results stored before this carry no version (no back-fill).
#   1.1.0 (2026-11-28, OCR-16) — the read goes through `ai_model.ask`: behind `GENUINENESS_MODEL` (default
#                        empty = the 2.5 call exactly as before), or on 3.8 Flash with the answer checked, the
#                        verdict a closed enum and one retry. Prompt, markers and the status map unchanged.
#   1.2.0 (2026-11-30, OCR-16 fix) — the 3.8 PATH ONLY gets its own prompt and schema: 'genuine' = clearly a real
#                        MyKad; generic doubt with no concrete sign on a clear photo/scan of a real card is not a
#                        reason for 'suspect' (missing key physical features still is; the old stance on typed
#                        documents, screenshots of text and printouts is kept); too unclear to judge = 'suspect' /
#                        'unreadable'; a closed `defect_code` asked and stored beside `reason`. The default (setting
#                        unset) path sends the 1.1.0 prompt and schema byte for byte and stores no `defect_code`.
#                        Markers and the status map unchanged. The stamp moves with the code, not with the setting.
# Guarded by `tests/test_model_versions.py`: a logic change here needs a bump + a `model_versions/ic.json` entry.
MODEL_VERSION = '1.2.0'

_IC_GENUINENESS_MARKERS = ('has_kad_pengenalan', 'has_malaysia', 'has_identity_card',
                           'has_mykad', 'has_warganegara', 'has_face_photo', 'has_chip',
                           'looks_like_physical_card')
# The DEFAULT (2.5) path: exactly as in 1.1.0 — do not edit (pinned byte for byte by
# `test_genuineness_suspect_definition.TestTheDefaultPathIsByteForByte`).
_IC_GENUINENESS_SCHEMA = {'type': 'object', 'properties': {
    **{m: {'type': 'boolean'} for m in _IC_GENUINENESS_MARKERS},
    'verdict': {'type': 'string'}, 'reason': {'type': 'string'}},
    'required': list(_IC_GENUINENESS_MARKERS) + ['verdict', 'reason']}

_IC_GENUINENESS_PROMPT = (
    'Inspect this image. It was uploaded as a Malaysian MyKad (national identity card). '
    'Decide if it is a genuine PHOTO or SCAN of a physical MyKad, NOT a typed document, a '
    'screenshot of text, or a printout. Report which standard MyKad features are present: the '
    "header text 'KAD PENGENALAN', 'MALAYSIA', 'IDENTITY CARD'; the 'MyKad' wordmark; the "
    "'WARGANEGARA' field; a portrait FACE PHOTO of a person; an embedded gold CHIP; and whether "
    'the overall image looks like a photograph/scan of a physical plastic card (colour, layout, '
    "design) rather than plain text on white. verdict = 'genuine' (clearly a real MyKad), "
    "'suspect' (missing key physical features - likely typed/printed/screenshot), or 'not_an_ic' "
    '(not an identity card at all). reason = one short sentence.')

# The 3.8 PATH ONLY (OCR-16 fix, 1.2.0). 3.8 Flash read clear photos of real cards as 'suspect' on generic doubt.
# Kept from the old prompt: the copy stance (a genuine PHOTO or SCAN of the card, NOT a typed document, a
# screenshot of text or a printout) and missing key physical features = 'suspect'. Added: 'genuine' still means
# CLEARLY a real MyKad; too unclear to judge = 'suspect' / 'unreadable'; generic doubt with no concrete sign on a
# clear photo or scan of a real card is not a reason for 'suspect'; the closed `defect_code`.
_IC_GENUINENESS_SCHEMA_38 = {'type': 'object', 'properties': {
    **_IC_GENUINENESS_SCHEMA['properties'], 'defect_code': DEFECT_CODE_SCHEMA},
    'required': _IC_GENUINENESS_SCHEMA['required'] + ['defect_code']}

_IC_GENUINENESS_PROMPT_38 = (
    'Inspect this image. It was uploaded as a Malaysian MyKad (national identity card). '
    'Decide if it is a genuine PHOTO or SCAN of a physical MyKad, NOT a typed document, a '
    'screenshot of text, or a printout. Report which standard MyKad features are present: the '
    "header text 'KAD PENGENALAN', 'MALAYSIA', 'IDENTITY CARD'; the 'MyKad' wordmark; the "
    "'WARGANEGARA' field; a portrait FACE PHOTO of a person; an embedded gold CHIP; and whether "
    'the overall image looks like a photograph/scan of a physical plastic card (colour, layout, '
    "design) rather than plain text on white. verdict = 'genuine' (clearly a real MyKad), "
    "'suspect' (missing key physical features - likely typed/printed/screenshot; or a concrete sign of "
    'tampering or fabrication: edited values, mismatched fonts or layout inside one field, a pasted or '
    "overlaid photo or block, or a home-made imitation of the card), or 'not_an_ic' (not an identity card "
    "at all). If the image is too unclear, blurred or low-resolution to judge, the verdict is 'suspect' "
    "with defect_code 'unreadable'. Generic doubt with no concrete sign (for example 'it cannot be "
    "verified' or 'it may not be authentic') on a clear photo or scan of a real card is NOT a reason for "
    "'suspect'. " + DEFECT_CODE_PROMPT + ' reason = one short sentence.')

# Gemini verdict word → the CANONICAL genuineness outcome (genuine / suspect / not_<type>).
_GENUINENESS_STATUS = {'genuine': 'genuine', 'suspect': 'suspect', 'not_an_ic': 'not_ic'}


def prompt_and_schema(model):
    """(prompt, schema) for a RESOLVED model (`ai_model.resolved_model`): the OCR-16 fix pair on the 3.8 path
    only; the 1.1.0 pair, byte for byte, on the default path."""
    from .ai_model import on_38
    if on_38(model):
        return _IC_GENUINENESS_PROMPT_38, _IC_GENUINENESS_SCHEMA_38
    return _IC_GENUINENESS_PROMPT, _IC_GENUINENESS_SCHEMA


def ic_genuineness(data: bytes, content_type: str = '', *, model=None) -> dict:
    """Soft genuineness fingerprint for an IC image → ``{status, markers, reason, model_version}``
    (on the 3.8 path also ``defect_code``: see ``supporting_doc.doc_genuineness``) or ``{}``.
    ``status`` ∈ canonical ``genuine`` / ``suspect`` / ``not_ic`` (or '' if unclassified).
    NEVER raises; an AI outage / unreadable image returns ``{}`` — NO signal, because we must not
    penalise a student for OUR failure. This only informs the Identity prediction + a pre-interview
    flag; the reviewer is the authority (verification-assurance roadmap). `model` forces a 3.8
    Flash model (the paid eval); None reads `GENUINENESS_MODEL` (`ai_model`)."""
    from apps.scholarship import vision   # lazy: avoids a circular import; keeps the patch seam
    from .ai_model import ask, on_38, resolved_model
    img, mime = vision._as_image_for_gemini(data, content_type)
    if img is None:
        return {}
    # OCR-16: 2.5 Flash by default (the model these verdicts were validated on); 3.8 Flash only once
    # `GENUINENESS_MODEL` names it, after the paid eval and the owner's yes. The model is resolved ONCE here,
    # so the prompt chosen and the model asked always agree.
    model = resolved_model(model)
    prompt, schema = prompt_and_schema(model)
    r = ask(prompt, schema, image=img, mime_type=mime, model=model, verdicts=set(_GENUINENESS_STATUS))
    if not isinstance(r, dict) or r.get('_error'):
        return {}
    out = {
        'status': _GENUINENESS_STATUS.get((r.get('verdict') or '').strip().lower(), ''),
        'markers': {m: bool(r.get(m)) for m in _IC_GENUINENESS_MARKERS},
        'reason': (r.get('reason') or '')[:300],
        'model_version': MODEL_VERSION,
    }
    if on_38(model):          # OCR-16 fix: a closed code, never free text; never moves status; never served
        out['defect_code'] = defect_code(r)
    return out
