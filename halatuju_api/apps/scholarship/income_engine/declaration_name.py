"""Case 1048 (owner 2026-11-27): a HANDWRITTEN income declaration in the salary-slip slot.

A "Surat Akuan Pengesahan Pendapatan" is filled in by hand and uploaded where a payslip goes. Two
things went wrong on it, and this module holds the fix for both.

**1. A near-miss name is 'close', not red.** The AI misreads a handwritten name by a letter or two
(and often reads the "A/L" as a short stray word such as "ALE"), so the earner's own form failed the
tolerant matcher (`vision._tokens_close`: five letters or more, one edit) and the Name chip went red
as if the form named a stranger. The owner ruled:

* a near miss on a declaration SHOWS its own word, ``CLOSE`` (amber: a person must look);
* review round 1 (owner rule): 'close' must NEVER count as clean or ok anywhere. So it is a DISPLAY word
  only. ``soften`` is called by `link_display.income_proof_display` alone, on ``display_name_status``.
  The decision field ``student_income_proof_check()['name_status']`` stays 'mismatch', so every gate,
  resolution, promotion, income-satisfaction, verdict band, route switch, coach and blocker treats the
  form exactly as before (``for_decisions`` is the mapping for any future caller that holds a shown
  word). The stored student verdict is not changed either: it stays 'name_mismatch';
* the matcher is NOT loosened anywhere else. A typed or printed payslip one letter off still says
  'mismatch'. The change is scoped to a salary-slip-slot document the read saw as a declaration
  (``income_declaration.is_declaration``: ``doc_seen == 'declaration'``), which is our only proxy for
  "handwritten" — no stored handwriting flag exists.

The near miss is deliberately narrow. First the patronymic connectors drop out on BOTH sides (A/L,
A/P, S/O, D/O, BIN, BINTI, BT as `vision._canonical_name_seq` already drops them, plus BN). Then:

* **same number of parts** (two or more): part by part IN PRINTED ORDER, every part agrees under the
  tolerant matcher but at most ONE, and that odd pair is at least ``MIN_PART_LETTERS`` long on both
  sides, shares its first letter and is at most ``MAX_EDITS`` apart (no odd pair at all — an exact
  match once the connectors are gone — is a near miss too);
* **one part more on one side**: that extra part is the ONLY inner part (never the first or the last
  word) that is on the allowlist of misread connectors (ALE, AIL, NL for A/L; AIP, NP for A/P; and the
  exact BNT only when the other name prints a connector; SO and DO only when it prints S/O, D/O, A/L or
  A/P of the same sex — review round 4). It drops, and the rest must agree in printed order as above. Two
  extra parts, or any other extra part, are never close.

Review round 3: the order is fixed (own name first, father's after), and a reversal is judged with this
module's own allowance too ("RAJAN A/L KUMARIM" is not "KUMARAN A/L RAJAN"). A connector GLUED onto a
part ("KUMARIAL", "KUMARANAP", "APARUMUGAM") never agrees with the bare part: its sex would go unread
(TD-778, below: it may split off and be read instead, beside a printed connector of its own sex).
Only the allowlisted words drop: real short name parts (AH, HO, LO, SOO, SOH, BAN, BUN, BEN, AN, AI, DOO,
SIN, LIN) never do.

TD-778 (OCR reading sprint 1): a glued connector is now READ, not only refused. When one name prints a
SLASH connector (A/L, S/O, A/P, D/O; all of one sex) and the other prints none, a connector glued onto the
END of a name part on the other side (AL, ALL, ALE, AIL, NL, SO for A/L or S/O; AP, AIP, NP, DO for A/P or
D/O) splits off, as the connector printed at that very place, and the pair is judged by the rule above
("KUMARANAL RAJAN", "KUMARANALE RAJAN", "KAVITHAP RAJAN" where the AP took the last letter, all against
"... A/L ..." or "... A/P ..." of the same sex). It never splits against the other sex (a glued AP beside
A/L), beside a name that prints no connector, at the front of a part, after the last part, nor for BIN,
BINTI, BT, BNT or BN; the stem keeps ``MIN_PART_LETTERS`` letters; one split only, and the part counts
must then be equal. Review round 2: the stem gets NO edit allowance (it must equal the other side's
part after folding, or be the "AP/AL took the last letter" overlap); only the parts that did not split
keep the usual allowance. "ALL" as a word drops like ALE.

A reversed patronymic (a father and a son) is never close. A different given name is still 'mismatch'.
Review round 1: opposite-sex connectors (A/L or S/O or BIN against A/P or D/O or BINTI/BT) are never
close, even though both drop out of the comparison; a misread connector counts as the one sex it is
within one edit of (ALE, AIL, NL are A/L). Review round 2: the slash-less exact forms (SO, AL, BN male;
DO, AP, BT, BNT female) and a connector glued on both sides ("KUMARANA/PRAJAN") carry their sex too; a
misread word one edit from BOTH sexes (ALP, BO) facing a clear sex is never close; and "AH" (a real
Chinese name part) never drops as a misread connector.

**2. The payslip-only warnings do not show on a declaration.** The read's free-text ``warnings`` (the
AI's notes, stored at read time and shown to the officer) say "no employer" and "no pay period" on
almost every declaration — a declaration has neither, by design. ``shown_warnings`` hides exactly those
two kinds at DISPLAY time (the serializer); the stored read is never edited, and no warning feeds a
verdict, a blocker or the money. Review round 2: the rule is "NOTHING LEFT OVER". The warning splits on
; , . and the words "and" / "dan"; a part is hideable only when, after its employer or pay-period words,
its absence words and its filler words are taken out, nothing is left ("employer not stated", "tiada
majikan", "tempoh gaji tidak dinyatakan"). Every part must be hideable. Anything about tampering, forgery,
a chop, stamp, signature, endorsement, the penghulu, a correction, the applicant, a name or an IC/KP keeps
the whole warning; so does any left-over word ("figure crossed out", "tiada tarikh": a missing DATE is
not payslip-only). When unsure, the warning is kept. Review round 3: a document word is no filler
("Employer declaration missing" stays), a bare "period", "tempoh", "month/year" or "bulan/tahun" is no
pay period (it may be the declaration's own date), and "not visible", "blank", "unclear", "covered",
"cut", "tidak jelas", "kabur", "ditutup", "kosong", "terpotong" and the like keep the warning.

**3. 'close' is not served yet.** ``SHOW_CLOSE`` (below) is False until NRIC chip Sprint 3 gives the web
an amber pill for it; until then ``soften`` changes nothing and the API shows 'mismatch' as before.

**4. Topic codes first (owner 2026-11-28).** The word list kept failing because the AI words each note
differently on every Re-run. The salary-slip read now tags each warning with a topic code
(`vision/warning_topics.py`); ``shown_warnings`` hides the payslip-only TOPICS when every warning carries
a valid code, still never a warning with a keep word. An untagged or older read falls back to the word
filter for the whole list. Review round 1: under a payslip-only code a warning hides only when it also names
an absence; no keep word (widened: signature, alteration, unreadable, mismatch, fake and family words) and
no missing date. When in doubt it SHOWS. Review round 2: a keep list is never complete, so the note hides
only when EVERY part names a payslip-only topic and an absence (``tagged_hides``); else the word filter decides.

It sits in ``income_engine/`` so the verdict-engine fingerprint covers it: BUMP
``verdict_engine.VERDICT_ENGINE_VERSION`` on any change to the rule.
"""
from __future__ import annotations

import re

#: Section 2's word filters live in `declaration_warnings` (moved there whole, unchanged, for the
#: line limit); every name is re-exported so callers and tests keep importing them from here.
from .declaration_warnings import (
    _EMPLOYER_TOPICS, _PERIOD_TOPICS, _TOPICS, _ABSENCES, _FILLER, _PLACE, _phrases, _TOPIC_RE, _ABSENT_RE,
    _KEEP_STEMS, _KEEP_WORDS, _PAGE_PLACE, _EMPLOYER_NAME_PHRASES, _SPLIT, _EN_TAIL, _MS_TAIL, _TYPE_NOTE,
    _TYPE_JOIN, _type_note, _hideable_part, _normalised, _keeps, _SIGNING_DATE_PHRASES, _AFTER_GAP,
    _BEFORE_GAP, _PAPER_TOPICS, _TAGGED_TOPIC_RE, _AMOUNT_TOPIC_RE, _TAGGED_PLACE, _LEAD_IN, _DECL_SIGNING,
    _SIGNING_MARK, _NARROW_TOPIC, _RATHER_THAN, _SHOWS_ONLY, _NARROW_TOPIC_RE, _DATE_WORDS, _TAGGED_SPLIT,
    _TAGGED_FILLER, _beside_absence, _tagged_part_hides, tagged_hides, has_keep_word, payslip_only_warning,
)

#: The SHOWN status word (``display_name_status`` only). Never a decision value.
CLOSE = 'close'

#: Review round 2 (owner rule): the API must not SERVE 'close' until the web can draw it. Today the web
#: turns an unknown word into 'unknown' and the officer drawer then shows a green "verified", so while this
#: is False ``soften`` returns every status unchanged and ``display_name_status`` is exactly what it was
#: before case 1048 ('mismatch'). NRIC chip Sprint 3 (the web amber pill and label for 'close') is the
#: change that turns it on — in code, here, never from an env var. ``shown_warnings`` does not read it.
SHOW_CLOSE = False


def for_decisions(status: str) -> str:
    """The decision value of a name status: 'close' is 'mismatch' for every gate and decision (owner
    rule, review round 1). Every other status is returned unchanged."""
    return 'mismatch' if status == CLOSE else status

MIN_PART_LETTERS = 4
MAX_EDITS = 2

#: `_canonical_name_seq` keeps BN (it is not in `vision._NAME_NOISE`); it is a connector here.
_ALSO_DROPPED = frozenset({'bn'})

#: The connectors that may be GLUED onto a name part: ``_GLUED_CONNECTORS``, built below from the same
#: sets as the sex signs and the droppable-misread allowlist, so the lists can never drift apart.


def _parts(name: str) -> list:
    from ..vision import _canonical_name_seq
    return [t for t in _canonical_name_seq(name or '') if t not in _ALSO_DROPPED]


def _swallows_glued_connector(x: str, y: str) -> bool:
    """Review round 3 (blocker 2): True when one part ends (or starts) with a connector that the other
    part does not, and taking that connector off brings the two parts no further apart: the agreement
    may then come from swallowing glued connector letters, whose sex is never read ("KUMARIAL" against
    "KUMARI", "KUMARANAP" against "KUMARAN", "APARUMUGAM" against "ARUMUGAM"). Review round 4: "no
    further apart", not only "closer", so "KUMARANP" (KUMARA + a glued NP) against "KUMARAN" counts too.
    Such a pair never agrees, whatever the sex. Checked on every pair before any edit allowance (the
    tolerant matcher's too)."""
    from ..vision import _levenshtein
    for p, q in ((x, y), (y, x)):
        base = _levenshtein(p, q)
        for c in _GLUED_CONNECTORS:
            if len(p) - len(c) >= 2 and p.endswith(c) and not q.endswith(c) \
                    and _levenshtein(p[:-len(c)], q) <= base:
                return True
            if len(p) - len(c) >= 2 and p.startswith(c) and not q.startswith(c) \
                    and _levenshtein(p[len(c):], q) <= base:
                return True
    return False


def _one_part_off(x: str, y: str) -> bool:
    """The near-miss edit allowance for ONE pair of parts (owner C1: 4+ letters, same first letter, at
    most 2 edits), never over glued connector letters."""
    from ..vision import _fold_name_token, _levenshtein
    if _swallows_glued_connector(x, y):
        return False
    x, y = _fold_name_token(x), _fold_name_token(y)
    return min(len(x), len(y)) >= MIN_PART_LETTERS and x[:1] == y[:1] and _levenshtein(x, y) <= MAX_EDITS


def _agree(a: list, b: list, min_parts: int = 2) -> bool:
    """Part by part IN PRINTED ORDER (review round 3, should-fix 3: own name first, father's after; never
    any order): every pair agrees under the tolerant matcher but at most ONE, which is within the
    near-miss allowance. No pair may agree by swallowing a glued connector."""
    from ..vision import _tokens_close
    if len(a) != len(b) or len(a) < min_parts:
        return False
    if any(_swallows_glued_connector(x, y) for x, y in zip(a, b)):
        return False
    odd = [(x, y) for x, y in zip(a, b) if not _tokens_close(x, y)]
    return not odd or (len(odd) == 1 and _one_part_off(*odd[0]))


#: Review round 3 (should-fix 4): an ALLOWLIST of the extra short words that may drop as a misread
#: connector, with the sex each one is. Not "any short word near a connector": that dropped real Chinese
#: name parts (AH, HO, LO, SOO, SOH, BAN, BUN, BEN, AN, AI, DOO, and SIN, LIN, KIN, YIN one edit from
#: BIN). Only these drop, and nothing else ever does:
#:   * the misreads of A/L seen on handwritten forms (ALE, AIL, NL) and their A/P twins (AIP, NP) —
#:     none of them is a name part; they drop even when the other name prints no connector;
#:   * the slash-less exact connectors that ``_parts`` keeps (SO, DO, BNT) — SO and DO are also real
#:     Chinese/Vietnamese name parts, so they drop ONLY when the other name prints a connector itself.
#: TD-778: "ALL" (a handwritten A/L read as a word; not a name part) drops like ALE.
_MISREAD_CONNECTORS = {'ale': 'm', 'ail': 'm', 'nl': 'm', 'all': 'm', 'aip': 'f', 'np': 'f'}
_EXACT_CONNECTORS = {'so': 'm', 'do': 'f', 'bnt': 'f'}


def _without_misread_connector(longer: list, other_has_connector: bool, other_slash_signs=frozenset()):
    """``(longer without its ONE droppable inner part, that part's sex)``, or ``(None, '')`` when there is
    not exactly one (never the first or the last word). BNT drops beside any printed connector; SO and DO
    only beside a printed slash connector of their own sex (review round 4: never beside BIN or BINTI)."""
    droppable = dict(_MISREAD_CONNECTORS)
    if other_has_connector:
        droppable.update({w: s for w, s in _EXACT_CONNECTORS.items()
                          if w not in ('so', 'do') or s in other_slash_signs})
    hits = [i for i in range(1, len(longer) - 1) if longer[i] in droppable]
    if len(hits) != 1:
        return None, ''
    return longer[:hits[0]] + longer[hits[0] + 1:], droppable[longer[hits[0]]]


#: Review round 1 (should-fix 4): the connectors carry a sex. A son (A/L, S/O, BIN) is never 'close' to a
#: daughter (A/P, D/O, BINTI), even though both connectors drop out of the comparison. Review round 2: the
#: slash-less EXACT forms carry their sex too (SO, AL, BN are male; DO, AP, BT, BNT are female), and they
#: are read BEFORE any misread logic, so an exact SO is never "one edit from DO".
_MALE = frozenset({'a/l', 'al', 's/o', 'so', 'bin', 'bn'})
_FEMALE = frozenset({'a/p', 'ap', 'd/o', 'do', 'binti', 'bt', 'bte', 'bnt'})
#: Review round 3 (blocker 2), round 4 (blocker 1): the slash-less connector forms that may be GLUED onto
#: a name part ("KUMARIAL" = KUMARI + AL, "KUMARANAP", "APARUMUGAM", "DEVINL", "KUMARANNP"): every exact
#: slash-less sex sign above, and every word the allowlist lets drop as a misread connector.
_GLUED_CONNECTORS = tuple(sorted(
    {c for c in _MALE | _FEMALE if '/' not in c} | set(_MISREAD_CONNECTORS) | set(_EXACT_CONNECTORS),
    key=lambda c: (-len(c), c)))
#: SO and DO are real Chinese/Vietnamese name parts too: they drop only beside a printed SLASH connector
#: of the same sex (review round 4, minor 3), never beside BIN, BINTI, BT or BNT.
_SLASH_SIGNS = {'a/l': 'm', 's/o': 'm', 'a/p': 'f', 'd/o': 'f'}
#: A slash connector glued on BOTH sides ("KUMARANA/PRAJAN"), which `vision._split_glued_markers` (one
#: side only) leaves whole. Slash forms only, as there: a '/' never occurs inside a real name.
_GLUED_BOTH_SIDES = re.compile(r'([a-z])(a/[lp]|[ds]/o)([a-z])')


def _name_words(name: str) -> list:
    """The name's words, slash spacing and glue tidied (so "A / L" and "KUMARANA/PRAJAN" read A/L)."""
    from ..vision import _split_glued_markers
    tidy = re.sub(r'\s*/\s*', '/', str(name or '').lower())
    tidy = _split_glued_markers(_GLUED_BOTH_SIDES.sub(r'\1 \2 \3', tidy))
    return re.findall(r'[a-z]+(?:/[a-z]+)?', tidy)


def _slash_signs(name: str) -> set:
    """'m' and/or 'f' for each SLASH connector (A/L, S/O, A/P, D/O) the name prints."""
    return {_SLASH_SIGNS[t] for t in _name_words(name) if t in _SLASH_SIGNS}


def _gender_signs(name: str) -> set:
    """'m' and/or 'f' for each connector the name prints (slash spacing and glue tidied first)."""
    signs = set()
    for tok in _name_words(name):
        if tok in _MALE:
            signs.add('m')
        elif tok in _FEMALE:
            signs.add('f')
    return signs


def _opposite_sex(sa: set, sb: set) -> bool:
    return bool(sa) and bool(sb) and sa.isdisjoint(sb)


def _reversed_within_allowance(extracted, reference) -> bool:
    """Review round 3 (should-fix 3): `name_order.patronymic_reversed` judged with THIS module's own
    allowance on each side of the connector (the same ``_agree`` the close check uses, one part or
    more), so a father and a son with a 2-edit misread ("RAJAN A/L KUMARIM" / "KUMARAN A/L RAJAN") is a
    reversal too."""
    from ..name_order import patronymic_reversed

    def matcher(x, y):
        return 'match' if _agree(_parts(x), _parts(y), min_parts=1) else 'mismatch'
    return patronymic_reversed(extracted, reference, matcher)


#: TD-778 (OCR reading sprint 1): a connector GLUED onto the end of a name part ("KUMARANAL RAJAN",
#: "KAVITHAP RAJAN" for "KAVITHA A/P", "KUMARANALE RAJAN") is split off and READ, with its sex, but only
#: beside a printed slash connector of that same sex at the same place (``_glued_near_miss``).
_GLUED_SEX = {'al': 'm', 'all': 'm', 'ale': 'm', 'ail': 'm', 'nl': 'm', 'so': 'm',
              'ap': 'f', 'aip': 'f', 'np': 'f', 'do': 'f'}
#: Longest first, so "KUMARANALL" reads ALL and "KAVITHAAIP" reads AIP.
_GLUED_SPLIT_ORDER = tuple(sorted(_GLUED_SEX, key=lambda c: (-len(c), c)))


def _slash_slots(words: list) -> list:
    """``(parts before it, slash connector)`` for each SLASH connector (A/L, S/O, A/P, D/O) in ``words``."""
    out, n = [], 0
    for w in words:
        if w in _SLASH_SIGNS:
            out.append((n, w))
        else:
            n += len(_parts(w))
    return out


def _glued_splits(words: list):
    """``(sex, slot, stem, new words)`` for each single split: a glued form off the END of a name part
    that is not the last part, the stem keeping ``MIN_PART_LETTERS`` letters or more. ``slot`` is the
    number of parts before the connector the split puts in. A form glued at the FRONT never splits."""
    total = sum(len(_parts(w)) for w in words)
    n = 0
    for i, w in enumerate(words):
        p = _parts(w)
        if p != [w]:
            n += len(p)
            continue
        if n < total - 1:
            for c in _GLUED_SPLIT_ORDER:
                if w.endswith(c) and len(w) - len(c) >= MIN_PART_LETTERS:
                    yield _GLUED_SEX[c], n + 1, w[:-len(c)], i
                    break
        n += 1


def _glued_near_miss(extracted, reference) -> bool:
    """TD-778: True when ONE glued connector, split off and read as the slash connector the other name
    prints at that very place, makes the pair a near miss under the rule before TD-778. Only when:
    the split side prints no connector of its own; the other side prints one or more SLASH connectors,
    all of one sex, and every connector it prints is that sex; the glued form is that sex (a glued AL
    against a printed A/P, or an AP against an A/L, never splits); the split leaves exactly as many parts
    as the other side. BIN, BINTI, BT, BNT and BN never split; nor does anything beside a name with no
    printed connector (its sex would go unread).

    Review round 2 (strict stem): the stem a split leaves gets NO edit allowance. After folding it must
    equal the other side's part at that place, or be the overlap where the glued AP/AL took the last
    letter (stem + the connector's first letter equals that part; the split then reads that word). Only
    the parts that did not split keep the usual allowance (``_near_miss_before_glue``)."""
    from ..vision import _fold_name_token
    names = (extracted, reference)
    for side in (0, 1):
        this, other = names[side], names[1 - side]
        if _gender_signs(this):
            continue
        slots = _slash_slots(_name_words(other))
        sexes = {_SLASH_SIGNS[c] for _, c in slots}
        if len(sexes) != 1 or _gender_signs(other) != sexes:
            continue
        at = dict(slots)
        words = _name_words(this)
        other_parts = _parts(other)
        for sex, slot, stem, i in _glued_splits(words):
            if slot not in at or _SLASH_SIGNS[at[slot]] != sex:
                continue
            glued = words[i][len(stem):]
            for word in (stem, stem + glued[0]):           # exact, or the connector took the last letter
                split = ' '.join(words[:i] + [word, at[slot]] + words[i + 1:])
                split_parts = _parts(split)
                if len(split_parts) != len(other_parts):
                    continue
                if _fold_name_token(split_parts[slot - 1]) != _fold_name_token(other_parts[slot - 1]):
                    continue                               # the stem gets no edit allowance
                if _near_miss_before_glue(*((split, other) if side == 0 else (other, split))):
                    return True
    return False


def near_miss(extracted, reference) -> bool:
    """True when the two names differ only by a small misread (the rule above), or by a glued
    connector of the printed sex (TD-778, ``_glued_near_miss``)."""
    from .buckets import _near_miss_reversal
    if _near_miss_before_glue(extracted, reference):
        return True
    if _near_miss_reversal(extracted, reference) or _reversed_within_allowance(extracted, reference):
        return False
    return _glued_near_miss(extracted, reference)


def _near_miss_before_glue(extracted, reference) -> bool:
    """The near-miss rule before TD-778 (review rounds 1 to 4)."""
    from .buckets import _near_miss_reversal
    a, b = _parts(extracted), _parts(reference)
    if _near_miss_reversal(extracted, reference) or _reversed_within_allowance(extracted, reference):
        return False
    sa, sb = _gender_signs(extracted), _gender_signs(reference)
    if _opposite_sex(sa, sb):
        return False                                  # A/L against A/P, S/O against D/O, BIN against BINTI
    if len(a) == len(b):
        return _agree(a, b)
    if abs(len(a) - len(b)) != 1:
        return False
    other = reference
    if len(a) < len(b):
        a, b, sa, sb = b, a, sb, sa                   # `a` is the side with the extra word
        other = extracted
    a, sex = _without_misread_connector(a, other_has_connector=bool(sb),
                                        other_slash_signs=_slash_signs(other))
    if a is None:
        return False
    if _opposite_sex({sex}, sb) or _opposite_sex({sex}, sa):
        return False                                  # a misread A/L against a printed A/P
    return _agree(a, b)


def soften(doc, status: str, extracted: str, reference: str) -> str:
    """The SHOWN name status: ``CLOSE`` in place of 'mismatch' for a near-miss name on a declaration in
    the salary-slip slot; every other status, document type or name is returned unchanged. DISPLAY
    ONLY (`link_display.income_proof_display`): never call it on a decision field. While ``SHOW_CLOSE`` is
    False it returns ``status`` unchanged for every document."""
    if not SHOW_CLOSE or status != 'mismatch' or getattr(doc, 'doc_type', '') != 'salary_slip':
        return status
    if not near_miss(extracted, reference):
        return status
    from ..income_declaration import is_declaration
    return CLOSE if is_declaration(doc) else status


# ── 2. The payslip-only warnings ─────────────────────────────────────────────────────────────────
#: The word filters (``tagged_hides``, ``payslip_only_warning``, ``has_keep_word`` and their lists) are
#: in `declaration_warnings`, imported at the top of this file.


def shown_warnings(doc, warnings):
    """The warnings to SHOW for ``doc``: a declaration in the salary-slip slot loses its payslip-only
    ones; any other document gets ``warnings`` back unchanged (the same object). Display only.

    Topic-coded (owner 2026-11-28): when the read tagged its warnings (``vision_fields['warning_topics']``,
    `vision.warning_topics.valid_topics`), warning i hides only when its topic is payslip-only AND
    `tagged_hides` (no keep word; every part a payslip-only absence). When in doubt it SHOWS: a wrong
    code must never hide a note the reviewer needs. Topics missing, of the wrong length or with an unknown
    code: the word filter above, for the WHOLE list. The two are never mixed."""
    if getattr(doc, 'doc_type', '') != 'salary_slip' or not isinstance(warnings, list) or not warnings:
        return warnings
    from ..income_declaration import is_declaration
    if not is_declaration(doc):
        return warnings
    from ..vision.warning_topics import KEY, PAYSLIP_ONLY_TOPICS, valid_topics
    stored = getattr(doc, 'vision_fields', None)
    topics = stored.get(KEY) if isinstance(stored, dict) else None
    if valid_topics(warnings, topics):
        return [w for w, t in zip(warnings, topics) if t not in PAYSLIP_ONLY_TOPICS or not tagged_hides(w)]
    return [w for w in warnings if not payslip_only_warning(w)]
