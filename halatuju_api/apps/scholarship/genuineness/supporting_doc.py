"""Supporting-document genuineness (STR / birth cert / EPF) — moved here from vision.py
(behaviour unchanged).

The same idea as the IC, generalised to the OTHER standardised documents — but the "what
counts as official" rule is doc-type-specific (validated on our real files):
  * STR — a genuine MySTR app SCREENSHOT (Semakan Status / Dashboard) IS legitimate evidence
    (the owner's call; it's the preferred, harder-to-fake source). Only a typed or fabricated
    version is suspect. The existing STR currency/source-type logic still decides whether it's
    an APPROVAL — genuineness here is mainly WRONG-TYPE.
  * birth cert / EPF statement — a typed or hand-written imitation is NOT official.
  * EVERY type (OCR-16 fix, 1.2.0) — a document downloaded, printed or captured from the issuer's
    own system (an e-statement, a portal printout, a system-generated PDF letter, a screenshot of
    the official app/portal) IS an official copy. 'suspect' needs a CONCRETE sign of tampering or
    fabrication; generic doubt ("could be printed", "cannot verify") is not one. Each answer also
    carries a closed, PII-free `defect_code` (`ai_model.DEFECT_CODES`) that never moves the status.
Wrong-type (e.g. an IC uploaded as an STR, a KWSP withdrawal form instead of a statement) →
status 'wrong_type'. Soft throughout; the reviewer is the authority.

(NOTE: results_slip genuineness is moving to the probabilistic signature scorer in
``genuineness.results_doc``; this module keeps str / birth_certificate / epf.)

The Gemini seam is reached via ``vision._call_gemini_json`` (imported lazily inside the function
so the module-level import isn't circular and the test patch target stays valid).
"""
from .ai_model import DEFECT_CODE_PROMPT, DEFECT_CODE_SCHEMA, defect_code

# Version of the supporting-document (holistic) genuineness model, stored on every result as
# ``model_version``. History:
#   1.0.0 (2026-11-19, LL3) — first stamped version; the behaviour already in use (str /
#                        birth_certificate / epf, 2.5 Flash first). Older results carry no version.
#   1.1.0 (2026-11-28, OCR-16) — the read goes through `ai_model.ask`: behind `GENUINENESS_MODEL` (default
#                        empty = the 2.5 call exactly as before), or on 3.8 Flash with the answer checked, the
#                        verdict a closed enum and one retry. Prompts, doc rules and the status map unchanged.
#   1.2.0 (2026-11-30, OCR-16 fix) — the prompt: an issuer-system copy (e-statement, portal printout, downloaded
#                        PDF letter, official app/portal screenshot) IS official; 'suspect' only on a concrete sign of
#                        tampering; the STR type names a MySTR status/dashboard page and refuses SARA/MyKasih; a
#                        closed `defect_code` asked and stored beside `reason`. Status map and schema verdicts unchanged.
# Guarded by `tests/test_model_versions.py`: a logic change here needs a bump + a
# `model_versions/supporting_doc.json` entry.
MODEL_VERSION = '1.2.0'

_GENUINENESS_DOCS = {
    'str': {'desc': 'a Malaysian STR (Sumbangan Tunai Rahmah) cash-aid document — a MySTR app/portal '
                    'page (Semakan Status / Dashboard) OR an official Kementerian Kewangan letter',
            # OCR-16 fix: the type rule. A MySTR status / dashboard page IS STR; another aid scheme is not.
            'type_rule': "For STR: a page of the MySTR app or portal (Semakan Status, Dashboard or another "
                         "status page) that shows the person's STR status IS the expected type, and so is a "
                         "Kementerian Kewangan STR letter. A page of a different aid scheme (for example SARA "
                         "or MyKasih) is NOT STR: that is 'wrong_type'. "},
    # TD-139: results_slip dropped — it's scored by the probabilistic SIGNATURE scorer in the
    # upload path (its branch wins first), so the holistic membership was dead. (BC/EPF are kept
    # here for the holistic doc_genuineness API even though their live path is now signatures too.)
    'birth_certificate': {'desc': "a Malaysian birth certificate (Sijil Kelahiran) from Jabatan "
                                  "Pendaftaran Negara (JPN), with a registration number, the child "
                                  "and both parents' details and an official seal",
                          'type_rule': ''},
    'epf': {'desc': 'a Malaysian EPF/KWSP MEMBER STATEMENT (Penyata Ahli KWSP) — KWSP letterhead, a '
                    'member number and a contribution/savings table (NOT a withdrawal/application form)',
            'type_rule': ''},
}
#: OCR-16 fix: what an official copy is. 3.8 Flash read a downloaded e-statement, a portal printout or a
#: system-generated letter as "printed, not an official copy" (the old 'suspect' wording); this says plainly
#: that the issuer's own system output IS official, for every model.
OFFICIAL_COPY_RULE = (
    "A document downloaded, printed or captured from the issuer's own system IS an official copy: an "
    "e-statement, a portal printout, a downloaded PDF or system-generated PDF letter, or a screenshot of the "
    "issuer's official app or portal. Being printed, digital, a screenshot, or without a wet stamp or "
    "signature is NOT a sign of fabrication. ")
#: OCR-16 fix: 'suspect' needs a concrete sign; generic doubt is not one.
SUSPECT_RULE = (
    "'suspect' ONLY when you can point to a concrete sign of tampering or fabrication on the document: edited "
    "values, mismatched fonts or layout inside one field, a pasted or overlaid block, or a home-made document "
    "(typed or hand-written) imitating the issuer. Generic doubt (it could be printed, it is a screenshot, it "
    "cannot be verified) is NOT a reason for 'suspect'. ")
_DOC_GENUINENESS_SCHEMA = {'type': 'object', 'properties': {
    'is_official': {'type': 'boolean'}, 'is_expected_type': {'type': 'boolean'},
    'doc_seen': {'type': 'string'}, 'verdict': {'type': 'string'}, 'reason': {'type': 'string'},
    'defect_code': DEFECT_CODE_SCHEMA},
    'required': ['is_official', 'is_expected_type', 'doc_seen', 'verdict', 'reason', 'defect_code']}
# Gemini verdict word → the CANONICAL outcome. 'wrong_type' becomes 'not_<doc_type>' (filled below).
_DOC_GENUINENESS_STATUS = {'genuine': 'genuine', 'suspect': 'suspect', 'wrong_type': 'not_type'}


def genuineness_prompt(doc_type: str) -> str:
    """The prompt for one supporting-document type ('' for a type this read does not cover)."""
    cfg = _GENUINENESS_DOCS.get(doc_type)
    if not cfg:
        return ''
    return (f"This image was uploaded as {cfg['desc']}. {cfg['type_rule']}{OFFICIAL_COPY_RULE}Decide: "
            "is_official — is it an official document of that kind as its issuer produces it (the issuing "
            "authority's letterhead, format and structure), on paper or from the issuer's own system? "
            "is_expected_type — is it ACTUALLY that kind of document, or a DIFFERENT document (e.g. an identity "
            "card / MyKad, a payslip, the wrong form)? doc_seen — what the document actually appears to be "
            "(short). verdict — 'genuine' (an official document of the expected type with no concrete sign of "
            "tampering), " + SUSPECT_RULE + "'wrong_type' (a different document than expected). "
            + DEFECT_CODE_PROMPT + " reason — one sentence.")


def doc_genuineness(data: bytes, content_type: str, doc_type: str, *, model=None) -> dict:
    """Soft genuineness fingerprint for a standardised supporting document →
    ``{status, doc_seen, reason, defect_code, model_version}`` or ``{}``. ``status`` ∈ canonical
    ``genuine`` / ``suspect`` / ``not_<doc_type>``; ``defect_code`` ∈ ``ai_model.DEFECT_CODES`` or
    ``unspecified`` (missing / outside the list), and never changes ``status``. NEVER raises; an AI
    outage / unsupported type returns ``{}`` (no signal). The reviewer is the authority. `model` forces a 3.8 Flash model
    (the paid eval); None reads `GENUINENESS_MODEL` (`ai_model`)."""
    from apps.scholarship import vision   # lazy: avoids a circular import; keeps the patch seam
    cfg = _GENUINENESS_DOCS.get(doc_type)
    if not cfg:
        return {}
    img, mime = vision._as_image_for_gemini(data, content_type)
    if img is None:
        return {}
    prompt = genuineness_prompt(doc_type)
    # OCR-16: 2.5 Flash by default (the model these verdicts were validated on); 3.8 Flash only once
    # `GENUINENESS_MODEL` names it, after the paid eval and the owner's yes.
    from .ai_model import ask
    r = ask(prompt, _DOC_GENUINENESS_SCHEMA, image=img, mime_type=mime, model=model,
            verdicts=set(_DOC_GENUINENESS_STATUS))
    if not isinstance(r, dict) or r.get('_error'):
        return {}
    status = _DOC_GENUINENESS_STATUS.get((r.get('verdict') or '').strip().lower(), '')
    if status == 'not_type':                       # wrong document → not_<type> (e.g. not_str)
        status = 'not_' + doc_type
    return {
        'status': status,
        'doc_seen': (r.get('doc_seen') or '')[:80],
        'reason': (r.get('reason') or '')[:300],
        'defect_code': defect_code(r),        # OCR-16 fix: a closed code, never free text; never moves status
        'model_version': MODEL_VERSION,
    }
