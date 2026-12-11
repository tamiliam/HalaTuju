"""Supporting-document genuineness (STR / birth cert / EPF) — moved here from vision.py
(behaviour unchanged).

The same idea as the IC, generalised to the OTHER standardised documents — but the "what
counts as official" rule is doc-type-specific (validated on our real files):
  * STR — a genuine MySTR app SCREENSHOT (Semakan Status / Dashboard) IS legitimate evidence
    (the owner's call; it's the preferred, harder-to-fake source). Only a typed or fabricated
    version is suspect. The existing STR currency/source-type logic still decides whether it's
    an APPROVAL — genuineness here is mainly WRONG-TYPE.
  * results slip / birth cert / EPF statement — a typed sheet / screenshot of text / printout
    is NOT official; we expect a photo or scan of the real document.
  * OCR-16 fix (1.2.0), on the 3.8 PATH ONLY (`GENUINENESS_MODEL` names a 3.8 Flash model, or the
    eval forces one): STR and EPF, both issued from an official portal, take an issuer-system copy
    (e-statement, portal printout, downloaded or system-generated PDF letter, official app/portal
    screenshot) as official; the birth certificate keeps the rule above. 'genuine' = CLEARLY a real
    official document; 'suspect' needs a concrete sign, or the type's official rule failed, or the
    image is too unclear to judge ('unreadable'); generic doubt on a clear image is not a reason. A
    closed, PII-free `defect_code` (`ai_model.DEFECT_CODES`) is asked and returned (the STR read does
    not store it); it never moves the status. The default path (setting unset) sends the 1.1.0 prompt
    and schema byte for byte.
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
#   1.2.0 (2026-11-30, OCR-16 fix) — the 3.8 PATH ONLY gets its own prompt and schema: STR and EPF take an
#                        issuer-system copy as official (no wet stamp needed); the birth certificate keeps its old
#                        rule; 'genuine' = clearly real; 'suspect' on a concrete sign, a failed official rule or an
#                        image too unclear to judge ('unreadable'), never on generic doubt; the STR type names the
#                        Semakan Status / Dashboard page and the Kementerian Kewangan letter, says a SALINAN
#                        (application copy) or an applicant-details page with no status line is still STR (not wrong_type, and no approval is not a reason for
#                        'suspect': approval is the STATUS field's job), and keeps SARA/MyKasih wrong_type; a
#                        document issued by a bank (statement, bank app payment/transfer screenshot, receipt) is
#                        wrong_type too, while a MySTR page or STR letter that mentions a bank account is still STR
#                        (owner rule 22 Jul 2026); the 3.8 type question no longer gives "the wrong form" as an
#                        example (a SALINAN is a copy of the application form and is STR); a closed
#                        `defect_code` is asked and returned beside `reason` (the holistic EPF / birth certificate
#                        read stores it; the STR read stores only status, reason, doc_seen and the version, as
#                        `vision/authenticity._assessed_auth` always has). The default (setting unset) path sends the
#                        1.1.0 prompt and schema byte for byte and returns no `defect_code`.
#                        Status map unchanged. The stamp moves with the code, not with the setting.
# Guarded by `tests/test_model_versions.py`: a logic change here needs a bump + a
# `model_versions/supporting_doc.json` entry.
MODEL_VERSION = '1.2.0'

# The DEFAULT (2.5) path reads `screenshot_ok` and `desc` exactly as in 1.1.0. `official_rule_38` is read on
# the 3.8 path only (OCR-16 fix): None = the old `screenshot_ok` text, unchanged.
_GENUINENESS_DOCS = {
    'str': {'screenshot_ok': True,
            'desc': 'a Malaysian STR (Sumbangan Tunai Rahmah) cash-aid document — a MySTR app '
                    'screenshot (Semakan Status / Dashboard) OR an official Kementerian Kewangan letter',
            'official_rule_38': 'portal'},
    # TD-139: results_slip dropped — it's scored by the probabilistic SIGNATURE scorer in the
    # upload path (its branch wins first), so the holistic membership was dead. (BC/EPF are kept
    # here for the holistic doc_genuineness API even though their live path is now signatures too.)
    'birth_certificate': {'screenshot_ok': False,
                          'desc': "a Malaysian birth certificate (Sijil Kelahiran) from Jabatan "
                                  "Pendaftaran Negara (JPN), with a registration number, the child "
                                  "and both parents' details and an official seal",
                          'official_rule_38': None},
    'epf': {'screenshot_ok': False,
            'desc': 'a Malaysian EPF/KWSP MEMBER STATEMENT (Penyata Ahli KWSP) — KWSP letterhead, a '
                    'member number and a contribution/savings table (NOT a withdrawal/application form)',
            'official_rule_38': 'portal'},
}
_DOC_GENUINENESS_SCHEMA = {'type': 'object', 'properties': {
    'is_official': {'type': 'boolean'}, 'is_expected_type': {'type': 'boolean'},
    'doc_seen': {'type': 'string'}, 'verdict': {'type': 'string'}, 'reason': {'type': 'string'}},
    'required': ['is_official', 'is_expected_type', 'doc_seen', 'verdict', 'reason']}
# Gemini verdict word → the CANONICAL outcome. 'wrong_type' becomes 'not_<doc_type>' (filled below).
_DOC_GENUINENESS_STATUS = {'genuine': 'genuine', 'suspect': 'suspect', 'wrong_type': 'not_type'}

# --- the 3.8 path only (OCR-16 fix, 1.2.0) ------------------------------------------------------------------
_DOC_GENUINENESS_SCHEMA_38 = {'type': 'object', 'properties': {
    **_DOC_GENUINENESS_SCHEMA['properties'], 'defect_code': DEFECT_CODE_SCHEMA},
    'required': _DOC_GENUINENESS_SCHEMA['required'] + ['defect_code']}
#: STR and EPF only (both issued from an official portal). 3.8 Flash read a downloaded e-statement, a portal
#: printout or a system-generated letter as "printed, not an official copy". Every other type keeps the old text.
OFFICIAL_COPY_RULE = (
    "This document is issued from an official portal, so a copy downloaded, printed or captured from the "
    "issuer's own system IS an official copy: an e-statement, a portal printout, a downloaded PDF or "
    "system-generated PDF letter, or a screenshot of the issuer's official app or portal. For this document, "
    "being printed, digital, a screenshot, or without a wet stamp or signature is NOT a sign of fabrication. "
    "A typed or hand-written imitation is still not official. ")
#: The STR type rule. Named pages; a SALINAN (application copy) or an applicant-details page (Maklumat Pemohon, no
#: status line) is still STR, never wrong_type and never suspect for showing no approval (owner rule, 25 Nov 2026: approval is judged by the STATUS field, not here); another aid
#: scheme is wrong_type, and so is a document issued by a bank (statement, bank app payment/transfer screenshot or
#: receipt; owner rule, 22 Jul 2026: a bank receipt is not STR proof). An STR page or letter that mentions a bank
#: account is still STR.
STR_TYPE_RULE = (
    "For STR: a MySTR app or portal page that shows the person's STR status (a Semakan Status page or a "
    "Dashboard page) IS the expected type, and so is a Kementerian Kewangan STR letter. An STR application "
    "copy (SALINAN, a copy of the application form), or a MySTR page that shows only the applicant's details "
    "(Maklumat Pemohon: name, IC, age, address and the like) with no status line, IS still an STR document of "
    "the expected type: it is NOT 'wrong_type', and showing no status or approval is NOT a reason for "
    "'suspect'. Judge only whether it is genuine; "
    "approval is checked elsewhere, not here. A page "
    "of a different aid scheme (for example SARA or MyKasih) is NOT STR: that is 'wrong_type'. A document "
    "issued by a bank (a bank statement, a bank app's payment or transfer screenshot, or a bank receipt) is "
    "NOT STR proof: that is 'wrong_type'. A MySTR page or Kementerian Kewangan STR letter that mentions a bank "
    "account is still STR. ")
#: What 'genuine' and 'suspect' mean on the 3.8 path. 'genuine' keeps "clearly"; an unclear image is 'suspect'.
VERDICT_RULE_38 = (
    "verdict — 'genuine' (clearly a real official document of the expected type), 'suspect' (the right type, "
    "but not official under the rule above, or with a concrete sign of tampering or fabrication: edited "
    "values, mismatched fonts or layout inside one field, a pasted or overlaid block, or a home-made "
    "document (typed or hand-written) imitating the issuer), or 'wrong_type' (a different document than "
    "expected). If the image is too unclear, blurred or low-resolution to judge, the verdict is 'suspect' "
    "with defect_code 'unreadable'. Generic doubt with no concrete sign (for example 'it cannot be verified' "
    "or 'it may not be authentic') on a clear image of what is clearly a real document of the expected type is "
    "NOT a reason for 'suspect'. ")


def _old_official_rule(cfg) -> str:
    """The 1.1.0 'what counts as official' sentence, byte for byte (the default path; birth cert on 3.8)."""
    return ('A genuine SCREENSHOT of the official MySTR app/portal IS acceptable as official — only a '
            'typed or fabricated text version is not. ' if cfg['screenshot_ok'] else
            'A typed sheet, a screenshot of typed text, or a hand-written/printed copy is NOT official. ')


def genuineness_prompt(doc_type: str, *, on38: bool = False) -> str:
    """The prompt for one supporting-document type ('' for a type this read does not cover). `on38=False`
    (the default path) is the 1.1.0 prompt byte for byte; `on38=True` is the OCR-16 fix prompt."""
    cfg = _GENUINENESS_DOCS.get(doc_type)
    if not cfg:
        return ''
    if not on38:
        ss = _old_official_rule(cfg)
        return (f"This image was uploaded as {cfg['desc']}. {ss}Decide: is_official — is it a genuine "
                "official document of that kind (proper letterhead/format/seal/structure of the issuing "
                "authority)? is_expected_type — is it ACTUALLY that kind of document, or a DIFFERENT "
                "document (e.g. an identity card / MyKad, a payslip, the wrong form)? doc_seen — what the "
                "document actually appears to be (short). verdict — 'genuine' (a real official document of "
                "the expected type), 'suspect' (the right type but typed/printed/fabricated, not an official "
                "copy), or 'wrong_type' (a different document than expected). reason — one sentence.")
    rule = OFFICIAL_COPY_RULE if cfg['official_rule_38'] == 'portal' else _old_official_rule(cfg)
    type_rule = STR_TYPE_RULE if doc_type == 'str' else ''
    # Round 3 should-fix: no "the wrong form" example here (a SALINAN is a copy of the application FORM and IS STR).
    return (f"This image was uploaded as {cfg['desc']}. {type_rule}{rule}Decide: is_official — is it a genuine "
            "official document of that kind (proper letterhead/format/seal/structure of the issuing "
            "authority)? is_expected_type — is it ACTUALLY that kind of document, or a DIFFERENT "
            "document (e.g. an identity card / MyKad, a payslip, or a letter about a different matter)? doc_seen — "
            "what the document actually appears to be (short). " + VERDICT_RULE_38 + DEFECT_CODE_PROMPT
            + " reason — one sentence.")


def prompt_and_schema(doc_type: str, model):
    """(prompt, schema) for a RESOLVED model (`ai_model.resolved_model`): the OCR-16 fix pair on the 3.8 path
    only; the 1.1.0 pair, byte for byte, on the default path."""
    from .ai_model import on_38
    if on_38(model):
        return genuineness_prompt(doc_type, on38=True), _DOC_GENUINENESS_SCHEMA_38
    return genuineness_prompt(doc_type), _DOC_GENUINENESS_SCHEMA


def doc_genuineness(data: bytes, content_type: str, doc_type: str, *, model=None) -> dict:
    """Soft genuineness fingerprint for a standardised supporting document →
    ``{status, doc_seen, reason, model_version}`` or ``{}``; on the 3.8 path also ``defect_code`` ∈
    ``ai_model.DEFECT_CODES`` or ``unspecified`` (missing / outside the list), which never changes
    ``status`` and is never served on a page. ``status`` ∈ canonical ``genuine`` / ``suspect`` /
    ``not_<doc_type>``. NEVER raises; an AI outage / unsupported type returns ``{}`` (no signal). The
    reviewer is the authority. `model` forces a 3.8 Flash model (the paid eval); None reads
    `GENUINENESS_MODEL` (`ai_model`)."""
    from apps.scholarship import vision   # lazy: avoids a circular import; keeps the patch seam
    cfg = _GENUINENESS_DOCS.get(doc_type)
    if not cfg:
        return {}
    img, mime = vision._as_image_for_gemini(data, content_type)
    if img is None:
        return {}
    # OCR-16: 2.5 Flash by default (the model these verdicts were validated on); 3.8 Flash only once
    # `GENUINENESS_MODEL` names it, after the paid eval and the owner's yes. The model is resolved ONCE here,
    # so the prompt chosen and the model asked always agree.
    from .ai_model import ask, on_38, resolved_model
    model = resolved_model(model)
    prompt, schema = prompt_and_schema(doc_type, model)
    r = ask(prompt, schema, image=img, mime_type=mime, model=model, verdicts=set(_DOC_GENUINENESS_STATUS))
    if not isinstance(r, dict) or r.get('_error'):
        return {}
    status = _DOC_GENUINENESS_STATUS.get((r.get('verdict') or '').strip().lower(), '')
    if status == 'not_type':                       # wrong document → not_<type> (e.g. not_str)
        status = 'not_' + doc_type
    out = {
        'status': status,
        'doc_seen': (r.get('doc_seen') or '')[:80],
        'reason': (r.get('reason') or '')[:300],
        'model_version': MODEL_VERSION,
    }
    if on_38(model):          # OCR-16 fix: a closed code, never free text; never moves status; never served
        out['defect_code'] = defect_code(r)
    return out
