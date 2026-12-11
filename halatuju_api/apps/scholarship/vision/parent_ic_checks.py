"""OCR-15 phase 2 (part A): the free checks on a PARENT's MyKad read.

A parent's card has no typed number to compare with (the student types only their own), so the old
gate measured it against the STUDENT's profile and sent almost every parent card to the paid second
opinion. These checks replace that comparison for ``parent_ic`` only. Each one can only REFUSE: any
failed check, or a check that cannot run (no student number, no reference name), sends the card to
the AI second opinion exactly as before. Only a read that passes EVERY check stands without it.

The checks, in order (the first failure is the answer, a short code, never personal data):

* ``no_number`` / ``bad_digits``: the read must give exactly 12 digits.
* ``several_numbers``: the card's text must hold one IC number only (two cards in one photo, or a
  student's card beside the parent's, could put the wrong number first).
* ``bad_date``: the first six digits must be a real YYMMDD date.
* ``bad_place``: the 7th and 8th digits must be a place-of-birth code the JPN issues.
* ``same_as_student``: the number must not be the student's own.
* ``no_student_date``: the student's own number must give a real birth date (else age cannot run).
* ``parent_age``: the holder must be born 15 to 75 years before the student. An elder brother or
  sister (usually under 15 years older) fails this and goes to the AI (today's path). A grandparent
  guardian (typically 40 to 70 years older) is INSIDE the window and does not fail it; only the
  other checks (name against the roster, sex against the tag) can send that card to the AI.
* ``sex_vs_marker``: where the card's name carries a parentage marker (A/L, BIN, S/O are male; A/P,
  BINTI, D/O are female), the last digit must agree (odd male, even female).
* ``sex_vs_member``: a card tagged father or brother must end odd; mother or sister, even.
* ``no_name`` / ``no_reference`` / ``name_mismatch`` / ``name_short``: the read name must agree with
  one of that parent's reference names (``income_engine.parent_ic_reference``: the roster, then the
  parent's own income proof) on ``names.name_match`` (the owner's NRIC words, unchanged), and must
  not be a strict subset of any agreeing reference (a lost name line, as D4 on the student's card).
* ``no_corroboration`` / ``corroboration_mismatch`` (1.1.0, the 29 Nov census gate): the read's 12
  digits must EQUAL, exactly, the number a SEPARATE document of that same member carries, read
  separately (``income_engine.parent_ic_corroboration``: the student's birth certificate for a
  father or mother, the member's own income proof). One misread birth-year digit passes every check
  above (one live card did); it cannot also match a second document. No such number = the check
  cannot run; any such number that differs (even one of two) = they disagree. Both go to the AI.
  Never a number the applicant or a reviewer typed, never a near match. 1.2.0 (part A review): a
  source counts only when it is a SEPARATE, GENUINE document: its stored Layer-1 verdict is exactly
  'genuine' (none yet = not), it is not the card's own file (same size and content type, or an
  unknown size), and its kept OCR text is neither the card's own text nor a page showing a MyKad
  face (``card_face_markers``: the same photo, or a combined IC + payslip scan, filed as a proof).
  1.2.1 (final review): a salary slip or EPF source with NO kept text is dropped too
  (``needs_kept_text``): kept text exists only since S0b, and a write can be lost, so the text
  guard could not run on it; a combined IC + payslip scan reads genuine on its wage fields. Its
  number still VETOES (``veto_numbers``): one that differs from the read = they disagree, so
  1.2.1 only ever refuses more than 1.2.0; one that agrees never counts as a source.
  1.2.2 (OCR-15 part B review): kept text that folds to nothing (punctuation or spaces only)
  counts as NO kept text (the kept-text store's ``or_none`` reading), so such a slip or
  EPF is dropped as above. It only ever refuses more than 1.2.1.

Pure: no database, no network, never raises (a fault reads as a failed check)."""

import re
from datetime import date

from .mykad import _NRIC_REGEX, _trailing_marker_canonical
from .names import _canonical_nric, canonical_name_tokens, name_match

#: Recorded with each parent card's outcome (``vision_fields['parent_ic_rules']``) so a decision
#: can always be traced to the rules that made it. Bump on any change to the checks below.
PARENT_IC_RULES_VERSION = '1.2.2'

#: 1.2.0: words printed on a MyKad's own face (the same list the salary slip, water and electricity
#: scorers reject a card photo by; 'KAD PENGENALAN' and 'MYKAD' are left out because a real payslip,
#: EPF statement or STR page prints them as a label). A corroborating document whose kept text holds
#: any of them, as whole words, may be the card's own photo and is not counted.
CARD_FACE_MARKERS = ('WARGANEGARA', 'PENGARAH PENDAFTARAN', 'PENDAFTARAN NEGARA')

#: A birth certificate and an STR print 'WARGANEGARA' themselves (a parent's citizenship; local
#: corpus 43 of 44 birth certificates, 14 of 49 STRs) and a birth certificate also 'PENDAFTARAN
#: NEGARA', so on those two only the card's back-face words, which neither prints, mark a MyKad.
#: Their own Layer-1 verdict (``not_birth_certificate`` / ``not_str``) already drops a card photo.
_FACE_MARKERS_BY_TYPE = {'birth_certificate': ('PENGARAH PENDAFTARAN',),
                         'str': ('PENGARAH PENDAFTARAN',)}


def card_face_markers(doc_type: str) -> tuple:
    """The MyKad face words that drop a corroborating document of ``doc_type`` (1.2.0)."""
    return _FACE_MARKERS_BY_TYPE.get(doc_type or '', CARD_FACE_MARKERS)


#: 1.2.1: the source types whose text guard MUST run: one with no kept text is dropped (fail
#: closed). A combined IC + payslip scan reads genuine as a slip or an EPF statement on its own wage
#: or contribution fields, so only its text shows the card. A birth certificate and an STR keep
#: 1.2.0's rule (no kept text, the other guards decide): their own Layer-1 type check rejects a
#: MyKad photo (``not_birth_certificate`` / ``not_str``).
KEPT_TEXT_REQUIRED = frozenset({'salary_slip', 'epf'})


def needs_kept_text(doc_type: str) -> bool:
    """1.2.1: a source of ``doc_type`` counts only when it has kept text (``KEPT_TEXT_REQUIRED``)."""
    return (doc_type or '') in KEPT_TEXT_REQUIRED

#: The gap, in whole years, between the holder's and the student's birth dates that a parent's
#: card may show. Outside it the card goes to the AI.
MIN_PARENT_GAP_YEARS = 15
MAX_PARENT_GAP_YEARS = 75

#: JPN place-of-birth codes (the 7th and 8th digits): the states (01-16, 21-59), the listed
#: countries and regions (60-68, 71-72, 74-79, 82-93) and 98 / 99. Anything else is a misread.
VALID_PLACE_CODES = frozenset(
    list(range(1, 17)) + list(range(21, 60)) + list(range(60, 69)) + [71, 72]
    + list(range(74, 80)) + list(range(82, 94)) + [98, 99])

_MALE_MARKERS = re.compile(r'\b(a\s*/\s*l|s\s*/\s*o|bin)\b', re.IGNORECASE)
_FEMALE_MARKERS = re.compile(r'\b(a\s*/\s*p|d\s*/\s*o|binti)\b', re.IGNORECASE)
_MEMBER_SEX = {'father': 'M', 'brother': 'M', 'mother': 'F', 'sister': 'F'}


def text_like(text: str, *, same_as: str = '', markers=()) -> bool:
    """1.2.0: ``text`` is ``same_as`` (both folded through the genuineness marker normaliser: case,
    accents, spacing and punctuation ignored), or holds any of ``markers`` as whole words. A blank
    ``same_as`` matches nothing. The one rule behind the kept-text reader's id filter and the dry
    run's replay of it; it returns a yes or no, never the text."""
    from ..genuineness.results_doc import _norm_fold_upper_alnum
    folded = _norm_fold_upper_alnum(text or '')
    card = _norm_fold_upper_alnum(same_as or '')
    if card and folded == card:
        return True
    padded = f' {folded} '
    return any(w and f' {w} ' in padded for w in (_norm_fold_upper_alnum(m) for m in markers))


def twelve_digits(nric: str) -> str:
    """The read's digits when there are exactly 12 of them, else ''."""
    digits = _canonical_nric(nric)
    return digits if len(digits) == 12 and digits.isdigit() else ''


def _real_date(year: int, month: int, day: int):
    try:
        return date(year, month, day)
    except ValueError:
        return None


def birth_dates(digits: str) -> list:
    """Every real date the YYMMDD can stand for (19YY and 20YY), oldest first; [] when neither."""
    if len(digits) != 12:
        return []
    yy, mm, dd = int(digits[:2]), int(digits[2:4]), int(digits[4:6])
    return [d for d in (_real_date(1900 + yy, mm, dd), _real_date(2000 + yy, mm, dd)) if d]


def student_birth_date(student_nric: str, today: date):
    """The student's birth date from their own number: the latest real reading not after today."""
    dates = [d for d in birth_dates(twelve_digits(student_nric)) if d <= today]
    return dates[-1] if dates else None


def _years_between(older: date, younger: date) -> int:
    years = younger.year - older.year
    if (younger.month, younger.day) < (older.month, older.day):
        years -= 1
    return years


def parent_birth_date(digits: str, student_born: date):
    """The holder's birth date: the ONE reading 15 to 75 years before the student, else None.
    The window is narrower than a century, so two readings can never both fit."""
    fits = [d for d in birth_dates(digits)
            if MIN_PARENT_GAP_YEARS <= _years_between(d, student_born) <= MAX_PARENT_GAP_YEARS]
    return fits[0] if len(fits) == 1 else None


def place_code_valid(digits: str) -> bool:
    return len(digits) == 12 and int(digits[6:8]) in VALID_PLACE_CODES


def sex_of_number(digits: str) -> str:
    """'M' for an odd last digit, 'F' for an even one."""
    return 'M' if int(digits[-1]) % 2 else 'F'


def marker_sex(name: str) -> str:
    """The sex the name's parentage marker states, or '' when it has none (or both kinds)."""
    text = name or ''
    trailing = _trailing_marker_canonical(text)
    male = bool(_MALE_MARKERS.search(text)) or trailing in ('A/L', 'S/O')
    female = bool(_FEMALE_MARKERS.search(text)) or trailing in ('A/P', 'D/O')
    if male == female:
        return ''
    return 'M' if male else 'F'


def distinct_numbers(text: str) -> int:
    """How many different IC-shaped numbers the card's text holds."""
    return len({_canonical_nric(m) for m in _NRIC_REGEX.findall(text or '')})


def _short_of(read: str, ref: str) -> bool:
    a, b = canonical_name_tokens(read), canonical_name_tokens(ref)
    return bool(a) and a < b


def name_failure(name: str, reference_names) -> str:
    """'' when the read name agrees with a reference name and is short of none that agrees."""
    if not (name or '').strip():
        return 'no_name'
    refs = [r for r in (reference_names or []) if (r or '').strip()]
    if not refs:
        return 'no_reference'
    agreeing = [r for r in refs if name_match(name, r) != 'mismatch']
    if not agreeing:
        return 'name_mismatch'
    if any(_short_of(name, r) for r in agreeing):
        return 'name_short'
    return ''


def number_failure(nric: str, text: str, *, student_nric: str, member: str, name: str,
                   today: date) -> str:
    """'' when the read number passes every number check (see the module docstring)."""
    if not (nric or '').strip():
        return 'no_number'
    digits = twelve_digits(nric)
    if not digits:
        return 'bad_digits'
    if text is not None and distinct_numbers(text) > 1:
        return 'several_numbers'
    if not birth_dates(digits):
        return 'bad_date'
    if not place_code_valid(digits):
        return 'bad_place'
    student = twelve_digits(student_nric)
    if student and student == digits:
        return 'same_as_student'
    student_born = student_birth_date(student_nric, today)
    if student_born is None:
        return 'no_student_date'
    if parent_birth_date(digits, student_born) is None:
        return 'parent_age'
    sex = sex_of_number(digits)
    stated = marker_sex(name)
    if stated and stated != sex:
        return 'sex_vs_marker'
    expected = _MEMBER_SEX.get((member or '').strip().lower(), '')
    if expected and expected != sex:
        return 'sex_vs_member'
    return ''


def _full_numbers(numbers) -> set:
    return {n for n in (twelve_digits(str(s or '')) for s in (numbers or [])) if n}


def corroboration_failure(nric: str, corroborating_numbers, veto_numbers=()) -> str:
    """'' only when at least one separate document's number is a full 12 digits and EVERY such
    number equals the read's 12 digits exactly. A partial number on a source (not 12 digits) is not
    evidence either way and is skipped; none left = ``no_corroboration``. 1.2.1: ``veto_numbers``
    (a slip or EPF dropped only for having no kept text) can only REFUSE: any full number there
    that differs = ``corroboration_mismatch``; one that agrees never counts as a source."""
    digits = twelve_digits(nric)
    if not digits:
        return 'no_corroboration'
    if _full_numbers(veto_numbers) - {digits}:
        return 'corroboration_mismatch'
    found = _full_numbers(corroborating_numbers)
    if not found:
        return 'no_corroboration'
    return '' if found == {digits} else 'corroboration_mismatch'


def parent_ic_failure(nric: str, name: str, text, *, student_nric: str, member: str,
                      reference_names, corroborating_numbers, veto_numbers, today: date) -> str:
    """The first failed check's code, or '' when the free read of a parent's card may stand.
    ``corroborating_numbers``: the numbers that member's OTHER, separate, genuine documents carry
    (``vision.ic._corroborating_sources``); ``veto_numbers`` (1.2.1): those of a slip or EPF dropped
    only for having no kept text, which can refuse but never corroborate. Both required, so no
    caller can forget them.
    Never raises: an unexpected fault reads as ``error`` (a failure, so the AI is asked)."""
    try:
        return (number_failure(nric, text, student_nric=student_nric, member=member, name=name,
                               today=today)
                or name_failure(name, reference_names)
                or corroboration_failure(nric, corroborating_numbers, veto_numbers))
    except Exception:       # a check that cannot run is never a pass
        return 'error'
