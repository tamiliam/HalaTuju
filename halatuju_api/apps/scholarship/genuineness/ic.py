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
#   1.2.0 (2026-11-30, OCR-16 fix) — the prompt: a photocopy / printed / black-and-white copy of a real card is not
#                        a reason for 'suspect'; 'suspect' only on a concrete sign of tampering or fabrication, generic
#                        doubt is not one; a closed `defect_code` asked and stored beside `reason`. Markers and the
#                        status map unchanged.
# Guarded by `tests/test_model_versions.py`: a logic change here needs a bump + a `model_versions/ic.json` entry.
MODEL_VERSION = '1.2.0'

_IC_GENUINENESS_MARKERS = ('has_kad_pengenalan', 'has_malaysia', 'has_identity_card',
                           'has_mykad', 'has_warganegara', 'has_face_photo', 'has_chip',
                           'looks_like_physical_card')
_IC_GENUINENESS_SCHEMA = {'type': 'object', 'properties': {
    **{m: {'type': 'boolean'} for m in _IC_GENUINENESS_MARKERS},
    'verdict': {'type': 'string'}, 'reason': {'type': 'string'}, 'defect_code': DEFECT_CODE_SCHEMA},
    'required': list(_IC_GENUINENESS_MARKERS) + ['verdict', 'reason', 'defect_code']}

# OCR-16 fix (1.2.0): 'suspect' was "missing key physical features - likely typed/printed/screenshot", and 3.8
# Flash read a photocopy or a printed scan of a real card as "printed". Now: a copy of a real card is not a
# reason; 'suspect' needs a concrete sign of tampering or fabrication; generic doubt is not one.
_IC_GENUINENESS_PROMPT = (
    'Inspect this image. It was uploaded as a Malaysian MyKad (national identity card). '
    'Decide if it shows a real physical MyKad: a photo or scan of the card, including a photocopy or a '
    'printed or black-and-white copy of the card (being a copy is NOT a sign of fabrication), as opposed to '
    'a typed document or plain text made to look like one. Report which standard MyKad features are present: the '
    "header text 'KAD PENGENALAN', 'MALAYSIA', 'IDENTITY CARD'; the 'MyKad' wordmark; the "
    "'WARGANEGARA' field; a portrait FACE PHOTO of a person; an embedded gold CHIP; and whether "
    'the overall image looks like a photograph/scan of a physical plastic card (colour, layout, '
    "design) rather than plain text on white. verdict = 'genuine' (a real MyKad with no concrete sign of "
    "tampering), 'suspect' ONLY when you can point to a concrete sign of tampering or fabrication: typed or "
    'plain text with no card, edited values, mismatched fonts or layout inside one field, a pasted or overlaid '
    "photo or block, or a home-made imitation of the card. Generic doubt (it could be a copy, a printout or a "
    "screenshot, it cannot be verified) is NOT a reason for 'suspect'. 'not_an_ic' = not an identity card at "
    'all. ' + DEFECT_CODE_PROMPT + ' reason = one short sentence.')

# Gemini verdict word → the CANONICAL genuineness outcome (genuine / suspect / not_<type>).
_GENUINENESS_STATUS = {'genuine': 'genuine', 'suspect': 'suspect', 'not_an_ic': 'not_ic'}


def ic_genuineness(data: bytes, content_type: str = '', *, model=None) -> dict:
    """Soft genuineness fingerprint for an IC image → ``{status, markers, reason, defect_code,
    model_version}`` or ``{}`` (``defect_code``: see ``supporting_doc.doc_genuineness``).
    ``status`` ∈ canonical ``genuine`` / ``suspect`` / ``not_ic`` (or '' if unclassified).
    NEVER raises; an AI outage / unreadable image returns ``{}`` — NO signal, because we must not
    penalise a student for OUR failure. This only informs the Identity prediction + a pre-interview
    flag; the reviewer is the authority (verification-assurance roadmap). `model` forces a 3.8
    Flash model (the paid eval); None reads `GENUINENESS_MODEL` (`ai_model`)."""
    from apps.scholarship import vision   # lazy: avoids a circular import; keeps the patch seam
    from .ai_model import ask
    img, mime = vision._as_image_for_gemini(data, content_type)
    if img is None:
        return {}
    # OCR-16: 2.5 Flash by default (the model these verdicts were validated on); 3.8 Flash only once
    # `GENUINENESS_MODEL` names it, after the paid eval and the owner's yes.
    r = ask(_IC_GENUINENESS_PROMPT, _IC_GENUINENESS_SCHEMA, image=img, mime_type=mime, model=model,
            verdicts=set(_GENUINENESS_STATUS))
    if not isinstance(r, dict) or r.get('_error'):
        return {}
    return {
        'status': _GENUINENESS_STATUS.get((r.get('verdict') or '').strip().lower(), ''),
        'markers': {m: bool(r.get(m)) for m in _IC_GENUINENESS_MARKERS},
        'reason': (r.get('reason') or '')[:300],
        'defect_code': defect_code(r),        # OCR-16 fix: a closed code, never free text; never moves status
        'model_version': MODEL_VERSION,
    }
