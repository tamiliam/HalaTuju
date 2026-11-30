"""Which Gemini model the four genuineness checks ask, and the checked 3.8 call (OCR-16).

The four checks (IC fingerprint `ic.ic_genuineness`, the results slip's QR + crest read
`results_doc.results_visual_markers`, the holistic supporting-document read
`supporting_doc.doc_genuineness`, the SAMPLE-stamp read `sample_stamp._ask_model`) all ask
Gemini through `ask` here, behind ONE setting:

  * `GENUINENESS_MODEL` — a Django setting when one is set, else the env var of that name (read on
    every call, kept out of `settings/base.py`, which is in the frozen oversize-file ledger — the
    `offer_reader.retry_model` precedent). EMPTY (the default) keeps today's call exactly: the 2.5
    Flash cascade (`profile_engine.FLASH_25_CASCADE`), one call, no retry.
  * set to a 3.8 Flash name (the slip read's allow-list, `slip_read.is_slip_model`) → that ONE
    model, sent as its stripped lower-case name, every answer CHECKED against the schema (each
    required key present with its JSON type, a verdict one of the known words), one retry on a
    malformed answer or a document refusal (DOCUMENT_FAILED), no retry on a service error (our
    side). Still malformed after the retry → a DOCUMENT_FAILED error marked MALFORMED; refused twice
    → the refusal itself. Every caller already turns either into "no signal" (never a penalty).
    The free-text `reason` is soft (review r1): missing, null or not text, it reads '' and the
    verdict stands — a fake must not slip to no signal because the model gave no reason. The
    OCR-16-fix `defect_code` is soft the same way (the caller then stores `DEFECT_UNSPECIFIED`).
  * any other value (a 2.5 name, a typo, a Lite variant, a non-text value) is refused with a
    warning; a refused Django setting falls back to the env var, then to the 2.5 cascade — never an
    unvetted model on a document verdict.

`ask` only picks the model; it sends the prompt and schema it is given. The OCR-16 fix wording (the
IC and supporting-document prompts, with `defect_code`) is chosen by those two CALLERS, and only on
the 3.8 path (`resolved_model` + `on_38`, the same resolution `ask` makes). With the setting unset
they send the f14b3835a prompt and schema byte for byte (pinned by
`test_genuineness_suspect_definition.TestTheDefaultPathIsByteForByte`).

The paid eval (`manage.py eval_genuineness_38`) forces the 3.8 path per call with `model=`.
"""
import logging
import os

from ..gemini import cascade_failure, document_failure
from ..read_errors import DOCUMENT_FAILED

logger = logging.getLogger(__name__)

SETTING = 'GENUINENESS_MODEL'
#: How many times a 3.8 genuineness question is asked in all: the first ask and at most one retry.
MAX_CALLS = 2
#: The reason stored with a 3.8 answer that failed the check (the retry's too).
MALFORMED = 'MALFORMED_GENUINENESS_ANSWER'

#: Keys a 3.8 answer may leave out, null or mistype: read as '' and the verdict stands. `defect_code`
#: (OCR-16 fix) is a diagnostic, never a verdict input, so a missing one must not turn a fake into no signal.
SOFT_KEYS = ('reason', 'defect_code')

#: OCR-16 fix: the closed, PII-free list of WHY a document read as not genuine, asked of the IC and the
#: supporting-document reads beside the free-text `reason` ON THE 3.8 PATH ONLY (the default 2.5 path asks
#: none). It never moves a verdict; it is stored and counted (`eval_genuineness_38 --codes`) so a run can say
#: which kind of sign drove each change. It is never served on a page (`serializers/documents.py`).
#: Round 3: `not_official_copy` = the right type, but not official under the prompt's copy rule (for STR and EPF,
#: the official-copy rule).
DEFECT_CODES = ('none', 'edited_values', 'font_or_layout_mismatch', 'pasted_or_overlaid', 'imitation_of_issuer',
                'wrong_document', 'not_official_copy', 'unreadable', 'other')
#: What is stored when the model gave no code, or one outside `DEFECT_CODES` (never asked of the model).
DEFECT_UNSPECIFIED = 'unspecified'
DEFECT_CODE_SCHEMA = {'type': 'string', 'enum': list(DEFECT_CODES)}
DEFECT_CODE_PROMPT = (
    "defect_code — exactly one of: 'none' (genuine), 'wrong_document' (a different document), 'edited_values', "
    "'font_or_layout_mismatch', 'pasted_or_overlaid', 'imitation_of_issuer', 'not_official_copy' (the right "
    "type, but not official under the rule above), 'unreadable' (too unclear, "
    "blurred or low-resolution to judge; the verdict is then 'suspect'), 'other' (a concrete sign none of "
    "these names).")


def defect_code(answer) -> str:
    """The answer's `defect_code` if it is one of `DEFECT_CODES` (any case, spaces stripped), else
    `DEFECT_UNSPECIFIED`. Never free text, never raises."""
    raw = answer.get('defect_code') if isinstance(answer, dict) else None
    code = raw.strip().lower() if isinstance(raw, str) else ''
    return code if code in DEFECT_CODES else DEFECT_UNSPECIFIED


_JSON_TYPES = {'boolean': bool, 'string': str}


def chosen_model() -> str:
    """The 3.8 Flash model the checks ask (stripped, lower case), or '' for today's 2.5 cascade (the
    default). The Django setting first; a refused one falls back to the env var, then to ''."""
    from django.conf import settings
    from ..vision.slip_read import is_slip_model
    for where, raw in (('setting', getattr(settings, SETTING, '')), ('env', os.environ.get(SETTING, ''))):
        model = str(raw or '').strip().lower()
        if not model:
            continue
        if is_slip_model(model):
            return model
        logger.warning('%s (%s) refused: only a 3.8 Flash name may read genuineness', SETTING, where)
    return ''


def resolved_model(model=None):
    """The model `ask` uses for this `model` argument: None reads the setting (`chosen_model`), a text
    name is stripped and lower-cased ('' = the 2.5 cascade); any other value is passed on (`ask` refuses it)."""
    if model is None:
        return chosen_model()
    return model.strip().lower() if isinstance(model, str) else model


def on_38(model) -> bool:
    """True when a RESOLVED model (`resolved_model`) is a 3.8 Flash name: the only path whose callers send
    the OCR-16 fix wording. False for '' (the default 2.5 cascade) and for anything `ask` refuses."""
    from ..vision.slip_read import is_slip_model
    return isinstance(model, str) and bool(model) and bool(is_slip_model(model))


def genuineness_models() -> list:
    """The models the four checks use right now — read live, so the AI registry shows the truth."""
    from ..profile_engine import FLASH_25_CASCADE
    model = chosen_model()
    return [model] if model else list(FLASH_25_CASCADE)


def answer_problems(answer, schema, verdicts=None) -> list:
    """What is wrong with one parsed answer (empty for a good one): not an object, a required key
    missing or of the wrong JSON type, or a `verdict` that is not one of `verdicts`."""
    if not isinstance(answer, dict):
        return ['not_an_object']
    problems = []
    props = schema.get('properties', {})
    for key in schema.get('required', []):
        want = _JSON_TYPES.get(props.get(key, {}).get('type'))
        if key not in answer:
            problems.append('missing:' + key)
        elif want is not None and not isinstance(answer[key], want):
            problems.append('type:' + key)
    if verdicts is not None and isinstance(answer.get('verdict'), str):
        if answer['verdict'].strip().lower() not in verdicts:
            problems.append('verdict')
    return problems


def _with_enum(schema, verdicts):
    """The 3.8 schema: the same keys, every one still required, the verdict a closed enum."""
    if not verdicts:
        return schema
    props = dict(schema['properties'])
    props['verdict'] = {'type': 'string', 'enum': sorted(verdicts)}
    return {**schema, 'properties': props}


def _soften(answer, schema):
    """A 3.8 answer whose free-text `SOFT_KEYS` are missing, null or not text: those read ''."""
    if not isinstance(answer, dict):
        return answer
    soft = [k for k in SOFT_KEYS if k in schema.get('properties', {}) and not isinstance(answer.get(k), str)]
    return {**answer, **dict.fromkeys(soft, '')} if soft else answer


def ask(prompt, schema, *, image, mime_type, model=None, verdicts=None) -> dict:
    """Ask one genuineness question → the parsed answer, or ``{'_error': ...}``. `model=None` reads
    `GENUINENESS_MODEL`; the eval passes a 3.8 name to force that path. `verdicts` is the set of
    verdict words the caller maps (lowercase); None when the answer has no verdict."""
    from apps.scholarship import vision   # lazy: the callers' patch seam stays vision._call_gemini_json
    from ..profile_engine import FLASH_25_CASCADE
    from ..vision.slip_read import is_slip_model
    model = resolved_model(model)                           # a forced name is sent as the setting is
    if not model:                                          # today's call, byte for byte
        return vision._call_gemini_json(prompt, schema, image=image, mime_type=mime_type,
                                        models=FLASH_25_CASCADE)
    if not is_slip_model(model):                            # a forced model must be 3.8 Flash too
        return {'_error': cascade_failure([(str(model), 'refused: not a 3.8 Flash model')])}
    schema38 = _with_enum(schema, verdicts)
    last = None
    for _ in range(MAX_CALLS):
        answer = vision._call_gemini_json(prompt, schema38, image=image, mime_type=mime_type,
                                          models=[model])
        err = answer.get('_error') if isinstance(answer, dict) else None
        if err:
            if not str(err).startswith(DOCUMENT_FAILED):    # our side: not retried here
                return answer
            last = answer                                   # refused: retried; refused twice stays refused
            continue
        answer = _soften(answer, schema)
        problems = answer_problems(answer, schema, verdicts)
        if not problems:
            return answer
        last = {'_error': document_failure([(model, f"{MALFORMED}: {', '.join(problems)}")])}
    return last
