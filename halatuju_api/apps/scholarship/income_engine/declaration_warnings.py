"""The payslip-only warnings on a handwritten income declaration (case 1048, owner 2026-11-27).

Moved out of `declaration_name` (section 2 of its docstring, which still holds the rule) so neither file
passes the 600-line limit; the code is unchanged. `declaration_name` re-exports every name here, and its
``shown_warnings`` (the display step that picks between the topic-coded path and the word filter) calls
``tagged_hides`` and ``payslip_only_warning`` from this module. Display only: no warning feeds a verdict,
a blocker or the money.

It sits in ``income_engine/`` so the verdict-engine fingerprint covers it: BUMP
``verdict_engine.VERDICT_ENGINE_VERSION`` on any change to the rule.
"""
from __future__ import annotations

import re

# ── 2. The payslip-only warnings ─────────────────────────────────────────────────────────────────
#: Review round 2: the rule is "NOTHING LEFT OVER". A warning splits into parts on ; , . and the whole words
#: "and" / "dan". A part is hideable only when it names the employer or the pay period (a TOPIC), says it is
#: ABSENT, and nothing else is left once the topic, the absence and the FILLER words are taken out. The
#: whole warning hides only when every part is hideable. When unsure, the warning is kept.
#:
#: The topics. A DATE is not one: a declaration should carry a date, so "date missing" is never hidden.
_EMPLOYER_TOPICS = (
    'name of the employer', 'name of employer', "employer's name", 'employers name', 'employer name',
    'name of the company', 'name of company', "company's name", 'company name', 'nama majikan',
    'nama syarikat', 'employers', 'employer', 'majikan', 'company', 'syarikat',
)
#: The pay period. Review round 3 (minor 5): only words that clearly say PAY. A bare "period", "tempoh",
#: "month/year" or "bulan/tahun" may be the declaration's own date, so it is no topic.
_PERIOD_TOPICS = (
    'pay slip period','payslip period', 'pay period', 'salary period', 'income period', 'period of pay',
    'period of salary', 'period of income', 'month/year of salary', 'month/year of pay',
    'month/year of income', 'pay month', 'salary month', 'income month', 'month of pay',
    'month of salary', 'month of income', 'tempoh gaji', 'tempoh pendapatan', 'bulan gaji',
    'bulan pendapatan',
)
_TOPICS = _EMPLOYER_TOPICS + _PERIOD_TOPICS
#: The ABSENCE words (English and Malay). A bare "not" is NOT one ("employer is not a company" stays).
#: Review round 3 (minor 6): "not visible", "blank" and "kosong" are not absences: the employer may be
#: there but covered over. They are keep words below.
_ABSENCES = (
    'not stated', 'not given', 'not shown', 'not provided', 'not specified', 'not indicated', 'not listed',
    'not mentioned', 'not included', 'not present', 'not recorded', 'not written', 'not filled in',
    'not filled', 'not available', 'not declared', 'missing', 'absent', 'none',
    'no', 'n/a', 'nil', 'omitted', 'unspecified', 'unstated', 'without', 'lack', 'lacks', 'lacking',
    'tiada', 'tidak dinyatakan', 'tidak dicatat', 'tidak dicatatkan', 'tidak tercatat', 'tidak ditulis',
    'tidak diisi', 'tidak ada', 'tidak disertakan', 'tanpa',
)
#: The FILLER words that may stand beside a topic and an absence and say nothing of their own. Review
#: round 3 (blocker 1): no document word (slip, payslip, document, form, declaration): "Employer
#: declaration missing" or "No company payslip" names a missing PAPER, which must stay. A document word
#: is dropped only inside a place phrase ("on the document", "pada borang ini": ``_PLACE``).
#: Case 1048 (2026-11-28): "specific" and "exact" describe the missing pay period or employer ("A specific
#: pay period is not stated"). "clear" is NOT filler: "No clear employer stated" may mean the employer is
#: there but unreadable, the note review round 3 keeps ("unclear", "tidak jelas").
_FILLER = frozenset({
    'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'has', 'have', 'of', 'this',
    'any', 'stated', 'shown', 'given', 'provided',
    'specified', 'indicated', 'mentioned', 'listed', 'recorded', 'ini', 'yang',
    'telah', 'dinyatakan', 'specific', 'exact',
})
#: Where the note was made: "on the document", "in this form", "pada borang ini", "di dalam dokumen".
_PLACE = re.compile(
    r"\b(?:on|in|within)\s+(?:the\s+|this\s+)?(?:document|form|slip|payslip|pay\s+slip|declaration)\b"
    r"|\b(?:pada|dalam|di\s+dalam|di)\s+(?:dokumen|borang|slip|surat\s+akuan|akuan)(?:\s+ini)?\b")


def _phrases(words) -> re.Pattern:
    alts = '|'.join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    return re.compile(rf"(?<![a-z0-9/'])(?:{alts})(?![a-z0-9/'])")


_TOPIC_RE = _phrases(_TOPICS)
_ABSENT_RE = _phrases(_ABSENCES)
#: Any of these anywhere in the warning keeps it whole, whatever else it says (substring: the safe
#: direction, so "signed", "menandatangani", "forged", "diubah", "unendorsed" all count).
_KEEP_STEMS = ('tamper', 'alter', 'forg', 'fake', 'palsu', 'ubah', 'chop', 'stamp', 'sign', 'tandatangan',
               'endorse', 'penghulu', 'overwrit', 'written over', 'correction', 'fluid', 'applicant',
               'pemohon', 'themselves', 'himself', 'herself', 'sendiri', 'name', 'nama', 'nric', 'mykad',
               'identity', 'pengenalan', 'approv', 'lulus', 'sah', 'cert', 'witness', 'saksi', 'suspicious',
               'mencurigakan', 'inconsistent', 'differ', 'berbeza', 'mismatch', 'relative', 'saudara',
               # review round 3 (minor 6): the employer may be there but covered over or unreadable
               'visib', 'unclear', 'cover', 'blank', 'cut', 'crop', 'legib', 'unread', 'obscur', 'hidden',
               'smudg', 'fade', 'jelas', 'kabur', 'tutup', 'kosong', 'potong', 'dibaca',
               # review round 4 (minor 2): "not found" may mean the employer was covered over
               'not found', 'dijumpai', 'ditemui',
               # topic-codes review round 1 (2026-11-28): a wrong code must never hide these families.
               # Signature and stamp; alteration; unreadable; mismatch; fake or context.
               'tanda tangan', 't/t', 'edit', 'modif', 'amend', 'chang', 'cross', 'white', 'tipp', 'eras',
               'manipul', 'pinda', 'padam', 'conteng', 'tindih', 'semula', 'blur', 'dark', 'gelap', 'quality',
               'faint', 'pudar', 'torn', 'koyak', 'rosak', 'damag', 'partial', 'match', 'sepadan', 'verif',
               'templat', 'sample', 'contoh', 'photocop', 'salinan', 'generat', 'invent', 'famil', 'father',
               'mother', 'bapa', 'duplicat', 'b40', 'high', 'outdat',
               # topic-codes review round 2: genuineness, family, mismatch, income level, duplicate, page
               'genuin', 'authentic', 'fabricat', 'counterfeit', 'bogus', 'ragu', 'tiru', 'husband', 'wife',
               'suami', 'isteri', 'brother', 'sister', 'daughter', 'neighbo', 'jiran', 'agree', 'tally',
               'add up', 'adds up', 'tepat', 'threshold', 'exceed', 'melebihi', 'rendah', 'twice', 'another',
               'serupa', 'dua kali', 'halaman', 'screenshot', 'original', 'typed',
               # topic-codes review round 3: corrected, incomplete, a copy of another form, an uncle
               'correct', 'incomplete', 'lengkap', 'identical', 'uncle', 'pakcik')
#: ...and these as whole words (too short to match inside other words): IC, I/C, I.C., KP, K/P, K.P., COP;
#: review round 1 of the topic codes: CAP, SAMA, IBU, LAMA ("alamat" is an address); READ and TERANG at a
#: word start only ("already", "keterangan"); OFFICIAL unless it only names the payslip the type note means.
#: Review round 2 of the topic codes: SON, ANAK, LOW whole words ("reason", "below"); ABANG, ADIK, KAKAK,
#: HALF, PAGE at a word start ("behalf"); a page only as a PLACE ("from this page") is no keep word.
_KEEP_WORDS = re.compile(r'\b(?:ic|kp|cop|cap|sama|ibu|lama|son|anak|low|i\s*/\s*c|k\s*/\s*p|i\s*\.\s*c|k\s*\.\s*p)\b'
                         r'|\b(?:read|terang|abang|adik|kakak|half|page)'
                         r'|official(?!\s+(?:pay[\s-]?slip|salary\s+slip))')
_PAGE_PLACE = re.compile(r'\b(?:on|in|from|within)\s+(?:this|the)\s+page\b')
#: "the employer's NAME" is still about the employer, not about who the earner is.
_EMPLOYER_NAME_PHRASES = ("employer's name", 'employer name', 'name of the employer', 'name of employer',
                          "company's name", 'company name', 'name of the company', 'name of company',
                          'nama majikan', 'nama syarikat')
_SPLIT = re.compile(r"[;,.]|\b(?:and|dan)\b")
#: Case 1048 (2026-11-28): the TYPE NOTE. A part that says only that the document is a declaration and
#: not a payslip ("The document is an income declaration letter rather than a standard payslip", "Dokumen
#: ini ialah surat akuan pendapatan, bukan slip gaji") tells the officer nothing new: this filter runs only
#: on a document already seen as a declaration. The WHOLE part must match: any other word keeps it, and
#: the keep words above are checked first over the whole warning. "handwritten" is no part of it: "The
#: document is handwritten" is a note review round 1 keeps.
_EN_TAIL = (r"(?:rather\s+than|instead\s+of|not)\s+(?:an?\s+)?(?:(?:standard|formal|regular|official|typical)\s+)?"
            r"(?:pay[\s-]?slip|salary\s+slip)")
_MS_TAIL = r"bukan(?:nya)?\s+(?:sebuah\s+|satu\s+)?(?:slip\s+gaji|penyata\s+gaji)"
_TYPE_NOTE = re.compile(
    r"(?:(?:(?:the|this)\s+)?(?:uploaded\s+)?(?:document|form)|this|it)\s+(?:is|appears\s+to\s+be)\s+(?:an?\s+)?"
    rf"(?:(?:income|salary)\s+)?declaration(?:\s+(?:letter|form))?\s+{_EN_TAIL}"
    r"|(?:(?:dokumen|borang)(?:\s+ini)?|ini)\s+(?:ialah|adalah|merupakan)\s+(?:sebuah\s+|satu\s+)?(?:surat\s+)?"
    rf"(?:akuan|pengakuan)(?:\s+(?:pendapatan|gaji))?\s+{_MS_TAIL}")
#: "a declaration, not a payslip" / "akuan, bukan slip gaji": the comma (or and/dan) before the tail would
#: split the type note in two, so it is joined first. A joined part can only hide as a whole type note:
#: the tail's own words (not, rather than, bukan, payslip) are neither topic, absence nor filler.
_TYPE_JOIN = re.compile(rf"(?:\s*,\s*(?:(?:and|dan)\s+)?|\s+(?:and|dan)\s+)(?=(?:{_EN_TAIL}|{_MS_TAIL})\b)")


def _type_note(part: str) -> bool:
    """One part that says only "this is a declaration, not a payslip" (the whole part, nothing else)."""
    return bool(_TYPE_NOTE.fullmatch(' '.join(re.sub(r"[^a-z0-9/' ]", ' ', part).split())))


def _hideable_part(part: str) -> bool:
    """One part: a topic, an absence, and NOTHING left over once they and the filler words are gone."""
    s = ' '.join(re.sub(r"[^a-z0-9/' ]", ' ', part).split())
    s = ' '.join(_PLACE.sub(' ', s).split())
    if not (_TOPIC_RE.search(s) and _ABSENT_RE.search(s)):
        return False
    rest = _ABSENT_RE.sub(' ', _TOPIC_RE.sub(' ', s)).split()
    return all(t in _FILLER for t in rest)


def _normalised(warning) -> str:
    """The warning lower-cased, spaces tidied, "the employer's name" read as "employer"."""
    s = ' '.join(str(warning or '').lower().replace('’', "'").split())
    for phrase in _EMPLOYER_NAME_PHRASES:
        s = s.replace(phrase, 'employer')
    return s


def _keeps(s: str) -> bool:
    return any(k in s for k in _KEEP_STEMS) or bool(_KEEP_WORDS.search(_PAGE_PLACE.sub(' ', s)))


#: Date phrases that say WHEN a paper was signed: "signing" holds the keep stem "sign", so a "the date is the
#: signing date rather than a pay period" note would always show; the tagged path drops these before the keep
#: check, but NEVER beside an absence ("signing date missing", "date signed: missing", "tiada"): a missing
#: date shows. Review round 1: "signed on" is no date phrase ("not signed on behalf of the employer").
_SIGNING_DATE_PHRASES = re.compile(r"\b(?:signing\s+date|date\s+of\s+signing|date\s+signed|signed\s+date)\b")
_AFTER_GAP = re.compile(r"\s*[:\-]?\s*(?:(?:is|are|was|were|has|have|been|being|also)\s+){0,2}")
_BEFORE_GAP = r"\s*[:\-]?\s*(?:(?:the|a|an|its)\s+)?$"
#: Topic-codes review round 2: the tagged path judges PART BY PART. Every part must name a payslip-only TOPIC
#: (the word filter's, plus the take-home, gross and payslip words the codes cover) and an ABSENCE.
_PAPER_TOPICS = ('payslip', 'pay slip', 'salary slip', 'slip gaji', 'penyata gaji')
_TAGGED_TOPIC_RE = _phrases(_TOPICS + _PAPER_TOPICS + (
    'take home', 'net pay', 'net income', 'net salary', 'gross', 'gross income', 'gross salary', 'gross pay',
    'gaji bersih', 'gaji kasar', 'pendapatan bersih', 'pendapatan kasar'))
#: Last check (2026-11-28): "amount" / "amaun" is filler ONLY when the part's topic is take-home or gross.
_AMOUNT_TOPIC_RE = _phrases(('take home', 'net pay', 'net income', 'net salary', 'gross', 'gross income',
                             'gross salary', 'gross pay', 'gaji bersih', 'gaji kasar', 'pendapatan bersih',
                             'pendapatan kasar'))
#: ...and a document word ("declaration", "letter", "form", "surat", "borang" ...) is filler ONLY inside a
#: place phrase ("on this document", "from this page", "pada borang ini"); anywhere else a note saying the
#: letter or form is missing must show. The case-1048 lead-in is the one exact exception.
_TAGGED_PLACE = re.compile(
    r"\b(?:on|in|within|from|at)\s+(?:the\s+|this\s+)?(?:document|form|slip|payslip|pay\s+slip|declaration|letter|page)\b"
    r"|\b(?:pada|dalam|di\s+dalam|di)\s+(?:dokumen|borang|slip|surat\s+akuan|akuan|surat)(?:\s+ini)?\b")
_LEAD_IN = re.compile(r"^the document shows only an? declaration (?:signingdate|date)\b")
_DECL_SIGNING = re.compile(r"\bdeclaration (?=signingdate\b)")
_SIGNING_MARK = 'signingdate'
#: The narrow absences, only beside a pay period or a payslip: "... a signing date RATHER THAN a (specific)
#: pay period", "the document SHOWS ONLY ...", "ONLY a declaration DATE". Never beside the employer ("the
#: employer is a person rather than a company" is no absence), and never with no such topic at all.
_NARROW_TOPIC = '(?:' + '|'.join(re.escape(t) for t in sorted(_PERIOD_TOPICS + _PAPER_TOPICS, key=len,
                                                               reverse=True)) + ')'
_RATHER_THAN = re.compile(rf"(?<![a-z0-9/'])rather\s+than\s+an?\s+(?:[a-z]+\s+){{0,3}}{_NARROW_TOPIC}"
                          r"(?![a-z0-9/'])")
_SHOWS_ONLY = re.compile(r"(?<![a-z0-9/'])(?:shows?\s+only|only\s+an?\s+(?:[a-z]+\s+){0,3}date)(?![a-z0-9/'])")
_NARROW_TOPIC_RE = re.compile(rf"(?<![a-z0-9/']){_NARROW_TOPIC}(?![a-z0-9/'])")
#: A part that says a DATE (or a month) is absent always shows: a declaration should carry one. The topic
#: phrases ("pay month", "bulan gaji") are taken out first; they name the pay period, not a date.
_DATE_WORDS = re.compile(r"\b(?:dated?|dates|undated|(?:ber)?tarikh|months?|bulan)\b")
#: The parts: the word filter's ; , . and/dan, plus : and the turn words (a "but ..." part is a new claim).
_TAGGED_SPLIT = re.compile(r"[;,.:]|\b(?:and|dan|but|however|although|though|whereas|while|tetapi|tapi|namun|"
                           r"walaupun|manakala)\b")
#: Topic-codes review round 3: "nothing left over". Once the topic and absence words are gone, every word
#: left in a hiding part must be one of these (no word that can carry a claim of its own). "date" is safe
#: here: a part that says a date is absent never reaches this test.
_TAGGED_FILLER = _FILLER | frozenset((
    'pay separate separately details information info figure '
    'payslip on in from for it there only shows show rather than does not page appear appears '
    'or nor either neither available filled date maklumat butiran pada dalam di atau signingdate').split())


def _beside_absence(s: str, m: re.Match) -> bool:
    """True when an absence word sits right after or right before the match (a gap of is/was/:/the only)."""
    after = s[m.end():]
    if _ABSENT_RE.match(after, _AFTER_GAP.match(after).end()):
        return True
    return bool(re.search(_ABSENT_RE.pattern + _BEFORE_GAP, s[:m.start()]))


def _tagged_part_hides(part: str) -> bool:
    """One part: a payslip-only topic AND an absence (``_ABSENT_RE``, or a narrow one beside a pay period
    or a payslip), no date said to be absent, and nothing left over but ``_TAGGED_FILLER`` words."""
    p = ' '.join(re.sub(r"[^a-z0-9/' ]", ' ', part).split())
    if not _TAGGED_TOPIC_RE.search(p):
        return False
    if _ABSENT_RE.search(p):
        if _DATE_WORDS.search(_TAGGED_TOPIC_RE.sub(' ', p)):
            return False
    elif not (_RATHER_THAN.search(p) or (_SHOWS_ONLY.search(p) and _NARROW_TOPIC_RE.search(p))):
        return False
    rest = _ABSENT_RE.sub(' ', _TAGGED_TOPIC_RE.sub(' ', _DECL_SIGNING.sub(' ', _LEAD_IN.sub(' ', p))))
    rest = _TAGGED_PLACE.sub(' ', rest).split()
    amount_ok = bool(_AMOUNT_TOPIC_RE.search(p))
    return all(t in _TAGGED_FILLER or (amount_ok and t in ('amount', 'amaun')) for t in rest)


def tagged_hides(warning) -> bool:
    """The tagged path, for a warning under a payslip-only code. A keep word anywhere (once the signing-date
    phrases, none beside an absence, are gone) SHOWS it. Then it hides only when EVERY part
    (``_TAGGED_SPLIT``) names a payslip-only topic and an absence, no part saying a date is absent; else the
    word filter decides (``payslip_only_warning``, which never hides more than before). Topic-codes review
    round 2: a keep list can never be complete, so a part about anything else shows the note."""
    s = _normalised(warning)
    if not s:
        return False
    stripped = _SIGNING_DATE_PHRASES.sub(lambda m: m.group(0) if _beside_absence(s, m) else ' ', s)
    if _keeps(stripped):
        return False
    stripped = re.sub(r'\bmonth\s*(?:and|&)\s*year\b', 'month/year', stripped)
    stripped = re.sub(r'\bbulan\s*(?:dan|&)\s*tahun\b', 'bulan/tahun', stripped)
    marked = _SIGNING_DATE_PHRASES.sub(lambda m: m.group(0) if _beside_absence(s, m) else _SIGNING_MARK, s)
    marked = re.sub(r'\bmonth\s*(?:and|&)\s*year\b', 'month/year', marked)
    marked = re.sub(r'\bbulan\s*(?:dan|&)\s*tahun\b', 'bulan/tahun', marked)
    parts = [p for p in _TAGGED_SPLIT.split(marked) if p.strip()]
    if parts and all(_tagged_part_hides(p) for p in parts):
        return True
    return payslip_only_warning(warning)


def has_keep_word(warning) -> bool:
    """True when the warning names anything that always keeps it (``_KEEP_STEMS``, ``_KEEP_WORDS``):
    tampering, a chop or signature, the applicant, a name or an IC, an unreadable or covered part, ..."""
    return _keeps(_normalised(warning))


def payslip_only_warning(warning) -> bool:
    """True only when EVERY part of the warning is a pure absence of the employer or the pay period
    (the "nothing left over" rule above) or the declaration type note. Anything else, or anything mixed,
    is kept."""
    s = _normalised(warning)
    if not s or _keeps(s):
        return False
    s = re.sub(r'\bmonth\s*(?:and|&)\s*year\b', 'month/year', s)
    s = re.sub(r'\bbulan\s*(?:dan|&)\s*tahun\b', 'bulan/tahun', s)
    s = _TYPE_JOIN.sub(' ', s)
    parts = [p for p in _SPLIT.split(s) if p.strip()]
    return bool(parts) and all(_type_note(p) or _hideable_part(p) for p in parts)
