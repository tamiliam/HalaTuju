"""The higher-results upload (STPM / Matriculation / Asasi / Diploma), read and checked.
Third results route S3a + S3b (2026-10-26; roadmap §5 S3, owner rulings D6 D9 D12 D13).

What this module owns, in the order a document meets it:

1. **The read** (`SCHEMA`, `HINT`, `extract`) — one Gemini read of the image for the name, the
   exam title, the CGPA and (STPM) the subject grades, plus the routing detection of
   `results_kind.py` from the upload's OCR text. Genuineness (STPM exact-read S3): an STPM page is
   scored in `vision` by `genuineness.stpm_doc.stpm_higher_genuineness` (+ ruling 1A), a
   Matriculation or polytechnic transcript by `genuineness.matric_poly_doc` (M4); every other page
   has no signature family yet, so its card shows "not checked" and the TD-114 floor holds the
   fact at Probable at best — never a "suspect" it has not earned.
2. **The student's check** (`student_higher_check`) — the facts the Documents card shows and the
   ONE note it may add (D13), each with one link:
     (D) an SPM slip in this card → "This appears to be your SPM results slip …" + "Move it to SPM
         results slip" (a misfile first), with "Don't have … results?" for the rare case;
     (B) a different higher kind than the results page → "This appears to be Matriculation
         results, but your application shows STPM." + "Update your results";
     (C) subjects / grades / CGPA that differ from those entered → "Some subjects or grades on this
         slip differ from those entered." + "Correct your STPM results".
   A note is NEVER a block (D13). "Cannot tell" (no detection, nothing read) says nothing.
3. **The gate's reading** (`match_verdict`) — the Action Centre / promotion verdict.
4. **The reviewer's Academic card** (`verdict_academic`, `red_chips`) — name + kind + CGPA (+ STPM
   grades) against the profile; the SPM slip compared only when one is on file (D9).

The SPM slip itself is untouched here: `academic_engine.student_slip_check` still reads it.
"""
from __future__ import annotations

import re

from apps.courses import public as courses_public  # one SPM-grade reader (S3b)

_STR = {'type': 'string'}

#: The Gemini schema for a higher-results document (registered in `vision._FIELD_SCHEMAS`).
SCHEMA = {'type': 'object', 'properties': {
    'candidate_name': _STR, 'exam': _STR, 'cgpa': _STR, 'cgpa_label': _STR, 'institution': _STR,
    'results': {'type': 'array', 'items': {'type': 'object',
                'properties': {'subject': _STR, 'grade': _STR}}},
    'warnings': {'type': 'array', 'items': _STR},
}}

#: The extraction hint (registered in `vision._DOC_HINTS`).
HINT = (' This is a Malaysian post-SPM results document — an STPM results slip or certificate '
        '(Sijil Tinggi Persekolahan Malaysia), a Matriculation results slip (Program Matrikulasi), '
        'an Asasi / Foundation transcript, or a Diploma transcript. Read: "candidate_name" = the '
        'student\'s full name; "exam" = the document\'s own title exactly as printed (e.g. "SIJIL '
        'TINGGI PERSEKOLAHAN MALAYSIA 2025" or "KEPUTUSAN PEPERIKSAAN PROGRAM MATRIKULASI"); '
        '"cgpa" = the CUMULATIVE grade point average (PNGK / CGPA / HPNM / HIMPUNAN PURATA NILAIAN MATA) '
        'as a number like 3.67, or empty if none is printed — never a one-semester PNG / GPA, and a PNM / '
        'PURATA NILAIAN MATA without "HIMPUNAN" is one semester\'s figure, never the CGPA; when several '
        'semesters print one, take the LATEST semester that prints one; "cgpa_label" = the label '
        'printed beside that number exactly as printed (e.g. PNGK, CGPA, CUMULATIVE GPA); "institution" = the college / university, if printed; '
        '"results" = one {subject, grade} per subject row with the LETTER grade exactly as printed '
        '(A, A-, B+ …) — subject NAME only, no code. Ignore MUET lines and watermark text.')

#: The student tickets these codes raise (merged into `resolution.CODE_TO_TICKET`): a missing or
#: unreadable upload is the student's to fix in the Action Centre (the `_missing` / `_unreadable`
#: suffix puts both in `STUDENT_DOC_REQUEST_CODES`); another person's name is a doc ticket the
#: reviewer raises by hand, like the SPM slip's. The kind / CGPA / grade notes raise NO ticket —
#: the Documents card says them, the reviewer sees them, and none is a block (D13).
TICKETS = {
    'higher_results_missing': {'fact': 'academic', 'kind': 'doc', 'doc_type': 'higher_results'},
    'higher_results_unreadable': {'fact': 'academic', 'kind': 'doc', 'doc_type': 'higher_results'},
    'higher_results_name_mismatch': {'fact': 'academic', 'kind': 'doc', 'doc_type': 'higher_results'},
}

#: The results page that edits each kind (the web's `resultsEditPath`).
RESULTS_PAGE = {'stpm': '/onboarding/stpm-grades', 'matric': '/onboarding/higher-grades',
                'asasi': '/onboarding/higher-grades', 'diploma': '/onboarding/higher-grades'}

#: A label that names a CUMULATIVE figure — the only one a mismatch may be asserted against. A bare
#: PNG / GPA is one semester's (review fix 7); an unlabelled number cannot be told apart.
from .cgpa_labels import stored_label_is_cumulative
from .slip_ic_match import slip_ic_status   # TD-1044 part B: the IC it prints (stamped reads only)
#: The STPM subject names a slip prints, and the ONE matcher (typo-tolerant, 2026-11-07): `stpm_names`.
from .stpm_names import _STPM_BY_NAME, _STPM_NAMES, _squash, stpm_key, stpm_keyed_rows  # re-exported


def _fields(doc):
    vf = doc.vision_fields if isinstance(getattr(doc, 'vision_fields', None), dict) else {}
    f = vf.get('fields')
    return vf, (f if isinstance(f, dict) else {})


#: How far a slip's CGPA may sit from the one entered and still agree (review fix 7): a TYPED
#: Matriculation / Asasi / Diploma CGPA against a print that may round to one place — 0.05.
CGPA_TOLERANCE = 0.05
#: STPM (C4, owner 2026-10-28): the PNGK is worked out from the grades and the print is two-place,
#: so 0.01 (+ float slack) — the cockpit marks' figure too (`stpm_marks` imports it).
STPM_CGPA_TOLERANCE = 0.01 + 1e-9


def _as_cgpa(v):
    try:
        x = float(str(v).strip().replace(',', '.'))
    except (TypeError, ValueError):
        return None
    return x if 0 < x <= 4.0 else None


def entered_grade_value(g) -> str:
    """An ENTERED STPM grade as both readers compare it (`_compare_stpm` and the Exact reader)."""
    return (g or '').strip().upper()


def entered_lookup(grades):
    """`subject name → the student's normalised entry for it`, or None when there are no grades."""
    if not isinstance(grades, dict) or not grades:
        return None

    def lookup(subject):
        return entered_grade_value(grades.get(stpm_key(subject))) or None
    lookup.count = sum(1 for g in grades.values() if entered_grade_value(g))   # subjects entered (stpm_parse 1.2.0)
    return lookup


def _entered_grade(doc):
    """The student's own STPM grades for the Exact reader's owner rule 2: an unclear grade letter
    or point may be completed from the scale only when the value read matches the entry."""
    profile = getattr(getattr(doc, 'application', None), 'profile', None)
    return entered_lookup(getattr(profile, 'stpm_grades', None))


# ── 1. The read ───────────────────────────────────────────────────────────────────────────────

#: A Gemini note that the institution is not printed ("The institution where the candidate studied
#: is not specified."). An STPM certificate or slip never prints one and nothing checks the field,
#: so the note only confuses the reviewer; it is dropped on an STPM read. Every other warning is kept.
_ABSENT = (r'(?:(?:is|was|are)\s+)?(?:not\s+(?:specified|printed|stated|shown|provided|mentioned|'
           r'found|visible|available|given|listed|indicated|present|included|identified)|missing|'
           r'unspecified|absent|unknown|unavailable)')
_NO_INSTITUTION = re.compile(
    rf'^\W*(?:the\s+)?(?:name\s+of\s+the\s+)?institution\b[^.;]*?\b{_ABSENT}\b[^.;]*\.?\s*$'
    rf'|^\W*(?:no|missing|unspecified|unknown)\s+institution\b[^.;]*\.?\s*$', re.IGNORECASE)

#: A second clause ("..., and the name does not match"; "..., which may mean it was cropped") is kept.
_SECOND_CLAUSE = re.compile(r'[,;:]|\b(?:and|but|which|while|although|though|however|or|so)\b',
                            re.IGNORECASE)


def _is_institution_noise(warning) -> bool:
    """Only a WHOLE short warning that says the institution is absent (one sentence, one clause) —
    a warning that goes on to say anything else (a mismatch, another field, cropping) is kept."""
    w = str(warning or '').strip()
    return not _SECOND_CLAUSE.search(w) and bool(_NO_INSTITUTION.match(w))


def _exact_read(doc, text, words):
    """(fields, 'reader version') from the deterministic readers, or (None, ''). STPM first
    (`stpm_parse`, S2); then, on a page `results_kind` reads as Matriculation, `matric_parse`
    (Matric/Diploma M2); on a Diploma page that prints a polytechnic's own name,
    `poly_diploma_parse` (M3 — UiTM and other diplomas never reach it). A reader that fails or is
    unsure → (None, '') and Gemini reads it."""
    try:                     # the Exact reader must never break a read: any failure → Gemini
        from .stpm_parse import PARSER_VERSION, parse as stpm_parse
        exact = stpm_parse(text, words, entered=_entered_grade(doc))
        if exact is not None:
            return exact, f'stpm_parse {PARSER_VERSION}'
        from .results_kind import detect, prints_polytechnic
        kind = detect(text)
        if kind == 'matric':
            from .matric_parse import PARSER_VERSION as MATRIC_VERSION, parse as matric_parse
            exact = matric_parse(text, words)
            if exact is not None:
                return exact, f'matric_parse {MATRIC_VERSION}'
        elif kind == 'diploma' and prints_polytechnic(text):     # M3: a polytechnic's own transcript
            from .poly_diploma_parse import PARSER_VERSION as POLY_VERSION
            from .poly_diploma_parse import read_poly_transcript as poly_parse
            exact = poly_parse(text, words)
            if exact is not None:
                return exact, f'poly_diploma_parse {POLY_VERSION}'
    except Exception:
        pass
    return None, ''


def extract(doc, ocr, image_fn, extract_fn):
    """The higher-results read for `vision._run_field_extraction_impl`. An STPM certificate, slip
    or transcript is read EXACT first (`stpm_parse`, from the OCR text / word boxes — STPM
    exact-read S2); anything it is unsure of goes to Gemini on the IMAGE as before (a transcript's
    table, like the SPM slip's, does not survive flat OCR). Then the routing detection from the
    upload's OCR text (fallback: the read's title / institution / subjects). Returns the `ex` dict. The
    detection is stored beside the fields — `results_kind_detected` and the markers seen."""
    from .results_kind import detection, kinds_seen
    text = ((ocr or {}).get('text') if isinstance(ocr, dict) else '') or ''
    if ocr is None:          # a caller with no shared read (never the upload, which passes one)
        from .vision import ocr_document
        text = (ocr_document(doc) or {}).get('text', '') or ''
    exact, version = _exact_read(doc, text, (ocr or {}).get('words') if isinstance(ocr, dict) else None)
    if exact is not None:    # the reader's version is stored beside `capture`, never in the fields
        ex = {'fields': exact, 'warnings': [], 'error': '', 'capture': 'deterministic',
              'parser_version': version}
        if version.startswith('stpm_parse'):
            ex['stpm_rows_from_entry'] = exact.pop('_rows_from_entry', [])          # audit: rule-2 rows
            ex['stpm_rows_sign_from_point'] = exact.pop('_rows_sign_from_point', [])  # ruling B rows
    else:
        image = image_fn()
        if image is not None:
            ex = extract_fn('', doc.doc_type, image=image, content_type=doc.content_type)
        else:
            ex = extract_fn(text, doc.doc_type)
        ex['capture'] = 'ai'
    fields = ex.get('fields')
    if isinstance(fields, dict) and fields and not ex.get('error'):
        fields['results_kind_detected'], issuer = detection(text, fields)
        fields['results_kind_markers'] = kinds_seen(text)
        if issuer:           # Matric/Diploma M1: the issuer / fixed subject that decided (audit only)
            fields['results_kind_issuer'] = issuer
        if ex['capture'] == 'ai' and fields['results_kind_detected'] == 'stpm':   # STPM prints none
            ex['warnings'] = [w for w in ex.get('warnings') or [] if not _is_institution_noise(w)]
        if fields['results_kind_detected'] != 'stpm' and not _exact_stpm(ex):     # TD-735: display only,
            from .exam_years import read_transcript_year                          # beside capture, never a field
            ex['exam_year_read'] = read_transcript_year(text, fields.get('exam'))
    return ex


# ── 2. The student's check ─────────────────────────────────────────────────────────────────────


def _entered_cgpa(profile, kind):
    """The CGPA the student ENTERED for this kind, on the slip's own scale: STPM — the PNGK of the
    entered grades, Pengajian Am + the best three others (`stpm_pngk.pngk_from_grades`, CGPA sprint
    C2: the certificate's own rule; until then a plain average of every grade, which disagreed
    with every certificate of a five-subject candidate), None with fewer than PA + three; the
    third route — the CGPA as entered (`higher_cgpa`). None when nothing was entered."""
    if profile is None:
        return None
    if kind == 'stpm':
        return courses_public.pngk_from_grades(getattr(profile, 'stpm_grades', None))
    return _as_cgpa(getattr(profile, 'higher_cgpa', None))


def stpm_rows(fields):
    """(printed name, subject key, the slip's grade) for each RECOGNISED STPM row of a read — the
    one matcher (`stpm_names`, typo-tolerant since 2026-11-07) `_compare_stpm` and the cockpit's
    per-grade marks (`stpm_marks`) both walk."""
    return ((name, key, grade) for name, key, grade in stpm_keyed_rows(fields) if key is not None)


def unrecognised_stpm(fields) -> list:
    """The printed subject rows NO rule recognises (2026-11-07: never silently dropped)."""
    return [name for name, key, _grade in stpm_keyed_rows(fields) if key is None and name]


def entered_stpm(profile):
    """`{subject key: normalised entered grade}` — the profile side of every STPM comparison."""
    return {k: entered_grade_value(g) for k, g in (getattr(profile, 'stpm_grades', None) or {}).items()}


def _compare_stpm(profile, fields, unrecognised=(), exact=False):
    """(missing, mismatched, uncertain, extra, unchecked) — printed STPM subjects the student did not
    enter, and entered grades that differ from the slip's. Unrecognised printed subjects:
    `unrecognised_stpm`. F1 (owner 2026-11-13, rule table Q2-Q4), the SPM rules mirrored:
    Q2 a SHORT read (Pengajian Am not among the recognised rows, or a row no rule recognises) checked
       only what it caught: the entered subjects it did not show are `unchecked` (named, no tick);
    Q3 on a FULL read, an entered subject the slip does not print is `extra` (red, as missing is);
    Q4 a difference in the +/- only (same letter) is `uncertain` ("check by eye") unless `exact` - the
       deterministic exact read, whose letter and point agree - where it stays a mismatch.
    Q3 review (2026-11-13): only the EXACT read can tell a row the slip does not print from a row the
       reader skipped (an AI read of 3 of 4 rows still holds Pengajian Am and recognises every row it
       kept). So `extra` (red) is the exact read's alone; on an AI read an entered subject it did not
       show is `unchecked` (amber, named), whatever else the read holds."""
    from .stpm_names import stpm_label
    entered = entered_stpm(profile)
    missing, mismatched, uncertain, seen = [], [], [], set()
    for name, key, slip in stpm_rows(fields):
        seen.add(key)
        if key not in entered:
            missing.append(name)
        elif slip and slip != entered[key]:
            row = {'subject': name, 'typed': entered[key], 'slip': slip}
            pm_only = not exact and slip[:1] == str(entered[key])[:1]
            (uncertain if pm_only else mismatched).append(row)
    rest = [stpm_label(k) for k, g in entered.items() if g and k not in seen] if seen else []
    short = not exact or 'PA' not in seen or bool(unrecognised)
    return missing, mismatched, uncertain, ([] if short else rest), (rest if short else [])


def _exact_stpm(vf) -> bool:
    """F1 Q4: is this the deterministic STPM exact read (`_read_higher`: capture + parser version)?"""
    return vf.get('capture') == 'deterministic' and str(vf.get('parser_version') or '').startswith('stpm_parse')


#: An issuer printed where a college should be (TD-734, Q5): never shown as the college.
_ISSUER = re.compile(r'KEMENTERIAN|MINISTRY|MAJLIS\s+PEPERIKSAAN|LEMBAGA\s+PEPERIKSAAN|BAHAGIAN|JABATAN\s+PENDIDIKAN'
                     r'|EXAMINATIONS?\s+(?:COUNCIL|SYNDICATE)|\bKPM\b', re.IGNORECASE)


def _college_read(fields, read) -> str:
    """The college the higher-results document PRINTS (``fields.institution``), shown as read, no tick
    (TD-734). '' when unread, blank, or an issuer (Kementerian, Majlis Peperiksaan...)."""
    inst = str(fields.get('institution') or '').strip() if read else ''
    return '' if _ISSUER.search(inst) else inst


def _stpm_exam_year(fields) -> str:
    """The STPM sitting year off a read: the exact read's ``exam_year``, else a year in an STPM title."""
    year = str(fields.get('exam_year') or '').strip()
    if re.fullmatch(r'20\d{2}', year):
        return year
    exam = str(fields.get('exam') or '').upper()
    m = re.search(r'\b(20\d{2})\b', exam) if ('TINGGI PERSEKOLAHAN' in exam or 'STPM' in exam) else None
    return m.group(1) if m else ''


def _actions_open(app) -> bool:
    from .wrong_slip import actions_locked      # the doors' own lock (review round 2, finding 3)
    return app is not None and not actions_locked(app)


def student_higher_check(doc) -> dict:
    """The facts of ONE higher-results document against the student's own profile — the single
    source the Documents card, the gates and the Academic card read, so none can disagree.

    ``{name, candidate_name, exam, kind_held, kind_detected, kind_status, cgpa_slip,
    cgpa_entered, cgpa_status, grades_status, missing, mismatched, unrecognised, readable, note,
    note_kind, note_path, actions_open}``. `grades_status` 'not_compared': an undeclared upload.
    Statuses: 'match' / 'mismatch' / 'unreadable' / 'pending' ('' when not applicable).
    `kind_status`: 'match' | 'different' | 'spm' | '' (cannot tell). `readable` is None until
    read. `note`: 'spm_slip' | 'kind_differs' | 'grades_differ' | '' — the ONE note to show (D13),
    in that order; `note_kind` is the results page the note's link opens."""
    from .academic_engine import _slip_name_status
    vf, f = _fields(doc)
    sv = vf.get('student_verdict')
    read = bool(sv) and sv != 'review_manually'
    app = getattr(doc, 'application', None)
    profile = getattr(app, 'profile', None)
    held = courses_public.results_held(profile)
    kind_held = held if courses_public.is_tertiary(held) else (getattr(doc, 'results_kind', '') or '')
    # 2026-11-07 (app 278): a kind from the slot or a team split, NOT her declaration — she declared
    # no higher results (`higher_owed.declared_kind`), so there is nothing to compare: no kind tick,
    # no grade / subject claim (owner: "a tick only when documentary evidence matches it").
    from .higher_owed import declared_kind
    undeclared = bool(kind_held) and not courses_public.is_tertiary(held) and app is not None and not declared_kind(app)
    detected = (f.get('results_kind_detected') or '') if read else ''
    kind_status = ('' if not detected or not kind_held else 'spm' if detected == 'spm'
                   else '' if undeclared else 'match' if detected == kind_held else 'different')
    slip_cgpa = _as_cgpa(f.get('cgpa'))
    entered = None if undeclared else _entered_cgpa(profile, kind_held)
    if not read:
        cgpa_status = 'pending'
    elif slip_cgpa is None:
        cgpa_status = 'unreadable'
    elif entered is None:
        cgpa_status = 'pending'
    elif abs(slip_cgpa - entered) <= (STPM_CGPA_TOLERANCE if kind_held == 'stpm' else CGPA_TOLERANCE):
        cgpa_status = 'match'
    elif stored_label_is_cumulative(f.get('cgpa_label')):
        cgpa_status = 'mismatch'
    else:
        cgpa_status = 'pending'       # a figure we cannot tell is cumulative: never a note (fix 7)
    missing, mismatched, unrecognised, uncertain, extra, unchecked = [], [], [], [], [], []
    grades_status = ''
    if kind_held == 'stpm' and read and kind_status != 'spm' and undeclared:
        grades_status = 'not_compared'            # grey: nothing declared to compare against
    elif kind_held == 'stpm' and read and kind_status != 'spm':
        # No silent drop (2026-11-07): a row an STPM read prints that no name rule recognises is
        # named, and the whole slip cannot read as matching while it stands.
        unrecognised = unrecognised_stpm(f) if detected == 'stpm' else []
        missing, mismatched, uncertain, extra, unchecked = _compare_stpm(profile, f, unrecognised, _exact_stpm(vf))
        grades_status = 'mismatch' if (missing or mismatched or extra) else (     # F1 Q3: extra is red
            'match' if f.get('results') and not (unrecognised or uncertain or unchecked) else 'pending')
    readable = None if not read else bool(
        sv not in ('wrong_doc', 'unreadable') and (slip_cgpa is not None or f.get('results')
                                                   or (f.get('candidate_name') or '').strip()))
    if kind_status == 'spm':
        note, note_kind = 'spm_slip', kind_held
    elif kind_status == 'different':
        note, note_kind = 'kind_differs', detected
    elif grades_status == 'mismatch' or cgpa_status == 'mismatch':
        note, note_kind = 'grades_differ', kind_held
    else:
        note, note_kind = '', ''
    # The exam YEAR, route-aware (owner 2026-11-01, `exam_years`): STPM — the exact read's `exam_year`,
    # else the year in "SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2025"; Matriculation / Asasi / Diploma (TD-735)
    # — the session END year stored beside a readable read, else its title's; none read -> '' (bare merit).
    from .exam_years import stored_transcript_year, year_status
    kind = detected or kind_held
    exam_year = (_stpm_exam_year(f) if kind == 'stpm' else stored_transcript_year(vf, f)
                 if readable and kind in ('matric', 'asasi', 'diploma') and (not kind_held or kind == kind_held)
                 else '')
    return {
        'exam_year': exam_year,
        'exam_year_status': year_status(getattr(doc, 'application', None), kind, exam_year),
        'name': _slip_name_status(doc), 'candidate_name': f.get('candidate_name') or '',
        'exam': (f.get('exam') or '').strip(), 'institution': _college_read(f, read),
        'kind_held': kind_held, 'kind_detected': detected,
        'kind_status': kind_status, 'cgpa_slip': slip_cgpa, 'cgpa_entered': entered,
        'cgpa_status': cgpa_status, 'grades_status': grades_status, 'missing': missing,
        'mismatched': mismatched, 'unrecognised': unrecognised, 'uncertain': uncertain, 'extra': extra,
        'unchecked': unchecked, 'readable': readable, 'note': note, 'note_kind': note_kind,
        'note_path': RESULTS_PAGE.get(note_kind, ''),
        # The note's two ACTIONS (move it / SPM only) are open only while the door would take them
        # (Data Safety S3 review round 2: the person-level lock, `wrong_slip.actions_locked`).
        'actions_open': _actions_open(getattr(doc, 'application', None)),
        **slip_ic_status(vf, getattr(profile, 'nric', '')),   # TD-1044 part B: nric_status, nric_reason
    }


# ── 3. The gate's reading ──────────────────────────────────────────────────────────────────────


def match_verdict(doc) -> str:
    """`resolution.doc_match_verdict` for a higher-results upload: 'mismatch' (another person's
    name), 'unreadable' (nothing usable read), 'pending' (not read yet) or 'ok'. A kind / grades
    note is NOT a mismatch (D13: a note is never a block) — so an SPM slip filed here is still
    promoted into the card, where its note can offer to move it."""
    chk = student_higher_check(doc)
    if chk['name'] == 'mismatch':
        return 'mismatch'
    if chk['readable'] is None:
        return 'pending'
    return 'ok' if chk['readable'] else 'unreadable'


# ── 4. The reviewer's Academic card ────────────────────────────────────────────────────────────


def anchors_on_higher(application) -> bool:
    """Is the Academic fact about the higher results? When they are the REQUIRED upload (live D12
    rule, or frozen at submit) — or, for an application submitted before S3a that OWES them (#388,
    `higher_owed`), once a higher-results upload is on file. Every other application submitted
    before S3a, and every SPM route, keeps the SPM card unchanged.

    TD-617 (owner 2026-11-14): a SUBMITTED PISMP student (`results_route.is_pismp`) who declared no
    higher results (`higher_owed.declared_kind`) never anchors here, even under a snapshot frozen
    with them 'required' before the ruling: her SPM card is the Academic card. The snapshot itself
    (and every gate that reads it) is untouched."""
    from . import higher_owed, requirements, results_route
    if (getattr(application, 'profile_completed_at', None) is not None
            and results_route.is_pismp(application) and not higher_owed.declared_kind(application)):
        return False
    return (requirements.resolve(application, 'document').get('higher_results') == 'required'
            or higher_owed.late_anchor(application))


def academic_fact(application, spm_fact):
    """`verdict_engine._verdict_academic`'s card choice. `spm_fact()` builds the SPM card's own
    answer (called once). The higher card when it anchors (S3); else the SPM card — capped at
    Probable with the reason named while the higher results are owed and none is on file (#388).
    Every card leaves here with the reason for its band first (#78, `verdict_ladder.academic_red_first`)."""
    from . import higher_owed
    from .verdict_ladder import academic_red_first
    if anchors_on_higher(application):     # SPM only + an undeclared upload: at best Unsure (2026-11-07)
        fact = higher_owed.cap_undeclared(application, verdict_academic(application, spm_fact()))
    else:
        kind = higher_owed.owed_kind(application)
        fact = higher_owed.cap(spm_fact(), kind) if kind else spm_fact()
    fact['unresolved'] = academic_red_first(fact['unresolved'])
    return fact


def verdict_academic(application, spm_fact):
    """The Academic fact for a higher-results applicant. `spm_fact` is the SPM card's own answer
    (`verdict_engine._verdict_academic(spm_only=True)`), folded in ONLY when an SPM slip is on file
    (D9: optional — a missing one is no gap and asks nothing)."""
    from .verdict_engine import _fact, _item, _latest_doc
    doc = higher_doc(application)     # review SF4: a live FINAL one first, whatever came after it
    if doc is None:
        return _fact('academic', 'gap', [], [_item('higher_results_missing')])
    chk = student_higher_check(doc)
    evidence, unresolved = [], []
    if chk['name'] == 'mismatch':
        unresolved.append(_item('higher_results_name_mismatch'))
    elif chk['name'] == 'partial':       # one letter off, a likely misread (#56): check, never red
        unresolved.append(_item('higher_results_name_near'))
    elif chk['name'] == 'match':
        evidence.append(_item('higher_results_name_ok'))
    if chk['readable'] is None:
        unresolved.append(_item('higher_results_unverified'))
    elif not chk['readable']:
        unresolved.append(_item('higher_results_unreadable'))
    kind = courses_public.QUALIFICATION_LABELS.get(chk['kind_held'], chk['kind_held'])
    if chk['kind_status'] == 'spm':
        unresolved.append(_item('higher_results_is_spm', held=kind))
    elif chk['kind_status'] == 'different':
        unresolved.append(_item('higher_results_kind_differs', held=kind,
                                seen=courses_public.QUALIFICATION_LABELS.get(chk['kind_detected'], chk['kind_detected'])))
    elif chk['kind_status'] == 'match':
        evidence.append(_item('higher_results_kind_ok', held=kind))
    if chk['cgpa_status'] == 'match':
        evidence.append(_item('higher_results_cgpa_ok', cgpa=f"{chk['cgpa_slip']:.2f}"))
    elif chk['cgpa_status'] == 'mismatch':
        unresolved.append(_item('higher_results_cgpa_mismatch', entered=f"{chk['cgpa_entered']:.2f}",
                                slip=f"{chk['cgpa_slip']:.2f}"))
    elif chk['cgpa_status'] == 'unreadable':
        unresolved.append(_item('higher_results_cgpa_unread'))
    if chk['missing']:
        unresolved.append(_item('higher_results_subjects_missing', subjects=', '.join(chk['missing'])))
    if chk['unrecognised']:
        unresolved.append(_item('higher_results_subjects_unrecognised', subjects=', '.join(chk['unrecognised'])))
    for m in chk['mismatched']:
        unresolved.append(_item('higher_results_grade_mismatch', **m))
    for m in chk['uncertain']:           # F1 Q4: a +/- difference the read cannot be sure of (amber)
        unresolved.append(_item('higher_results_grade_uncertain', **m))
    if chk['extra']:                     # F1 Q3: entered, not on a full read (the SPM key, the same words)
        unresolved.append(_item('academic_extra_subjects', subjects=', '.join(chk['extra'])))
    if chk['unchecked']:                 # F1 Q2: entered, but a short read could not check it
        unresolved.append(_item('academic_grades_unchecked', subjects=', '.join(chk['unchecked'])))
    not_final = final_owed(doc)          # owner ruling B (M4b): the final transcript is still owed
    if not_final:
        unresolved.append(_item('higher_results_not_final', held=kind, kind=chk['kind_held']))
    elif not _scored(doc):     # S3: an STPM page is scored; the ladder says why when it is not genuine
        evidence.append(_item('higher_results_not_checked'))
    clean = (not not_final and chk['name'] == 'match' and chk['readable'] and chk['kind_status'] == 'match'
             and chk['cgpa_status'] == 'match' and chk['grades_status'] in ('', 'match'))
    if spm_fact is not None and _latest_doc(application, 'results_slip') is not None:
        evidence += spm_fact['evidence']
        unresolved += spm_fact['unresolved']
        # Owner 2026-11-06: nothing compared (no SPM prereq, or #62 review 3 no entered subject
        # grade-checked) = the slip neither ticks nor holds the card back (D9) - unless it raised
        # something of its own (a name mismatch).
        from .academic_compare import spm_slip_compare
        from .academic_engine import read_slip
        idle = not spm_fact['unresolved'] and not spm_slip_compare(
            application.profile, read_slip(_latest_doc(application, 'results_slip')))['compared']
        # F1 Q6 (owner 2026-11-13, rule table): a higher result in her OPTIONAL SPM slot is named, but
        # holds nothing back - her real higher-results upload is the card's evidence.
        wrong_slot = (courses_public.is_tertiary(courses_public.results_held(application.profile))
                      and {i['code'] for i in spm_fact['unresolved']} == {'results_slip_is_higher'})
        clean = clean and (spm_fact['status'] == 'verified' or idle or wrong_slot)
    return _fact('academic', 'verified' if clean else 'review', evidence, unresolved)


def final_owed(doc) -> bool:
    """Owner ruling B (2026-10-29, M4b): is this live upload NOT the final result — a semester result
    slip, a polytechnic's portal page, a transcript printing an in-progress status (`matric_poly_doc`)?
    Then it does not count: the final results read as not yet uploaded — the Academic card is
    capped at Probable with the reason named, and the final transcript is asked for (`higher_owed`)."""
    from .genuineness.bands import FINAL_OWED, shown_status, stored_authenticity
    auth = stored_authenticity(getattr(doc, 'vision_fields', None))
    return shown_status(auth.get('status'), 'higher_results', auth.get('doc_seen', '')) == FINAL_OWED


def higher_doc(application):
    """The higher-results upload the Academic card reads (review SF4, ONE rule with
    `higher_owed.final_owed_kind`, the genuineness ladder (`anchor_doc`) and the gate's
    `higher_results_unreadable` blocker): the newest LIVE upload that is explicitly FINAL
    (`final_upload`) — so a final transcript on file counts even when a semester slip or an offer
    letter came after it — else the newest (an older junk upload never outranks a newer slip)."""
    from .document_snapshot import live_docs
    docs = list(live_docs(application, 'higher_results'))
    return next((d for d in docs if final_upload(d)), docs[0] if docs else None)


def final_upload(doc) -> bool:
    """Is this upload explicitly a FINAL result (M4b re-review nit 1)? Scored genuine; or UNSCORED
    and read clean as results — readable, not an SPM slip, not a non-final page (ruling B), not an
    offer letter (ruling D). A suspect / wrong-type score (a checker page, an offer letter) is not."""
    from .genuineness.bands import canonical_status, stored_status
    st = canonical_status(stored_status(doc.vision_fields), 'higher_results')
    if st:
        return st == 'genuine'
    chk = student_higher_check(doc)
    return (chk['readable'] is True and chk['kind_status'] != 'spm' and not final_owed(doc)
            and not not_results(doc))


def anchor_doc(application, doc_type):
    """The document a card's genuineness reads for ``doc_type``: `higher_doc` for the higher
    results (SF4: the verdict and its ladder read the same upload), else the latest live one."""
    from .verdict_engine import _latest_doc
    return higher_doc(application) if doc_type == 'higher_results' else _latest_doc(application, doc_type)


def not_results(doc) -> bool:
    """Owner ruling D (M4b): is this upload ruled NOT A RESULTS DOCUMENT (a Matriculation offer letter)?"""
    from .genuineness.bands import NOT_RESULTS_SEEN, stored_authenticity
    return stored_authenticity(getattr(doc, 'vision_fields', None)).get('doc_seen', '') in NOT_RESULTS_SEEN


def answers_higher_ask(doc) -> bool:
    """Review SF3 — the ONE rule for "this higher-results upload answers an ask for higher results",
    read by an officer's request (`results_requests.answers`, so `resolution`'s closure too) and by
    Check 2's #388 / ruling-B ask (`higher_owed.answered`): not an SPM slip, and the FINAL result (a
    non-final page never closes an ask, so it can never close-then-reopen) — nor an offer letter."""
    chk = student_higher_check(doc)     # 2026-11-07: an upload of no named kind reads 'spm' only off the detection
    return ('spm' not in (chk['kind_status'], chk['kind_detected']) and not final_owed(doc)
            and not not_results(doc))


def _scored(doc) -> bool:
    """Does this upload carry a genuineness signal (STPM exact-read S3)? The same reading the ladder
    takes (`canonical_status`): a stored NOT CHECKED or no block at all is no signal."""
    from .genuineness.bands import canonical_status, stored_status
    return bool(canonical_status(stored_status(doc.vision_fields), 'higher_results'))


def red_chips(application) -> int:
    """RED academic chips for the higher card — Name, Kind (another kind / an SPM slip), Results
    (CGPA or STPM grades that differ). 0-3. Unread / cannot-tell are grey, never red."""
    doc = higher_doc(application)
    if doc is None:
        return 0
    chk = student_higher_check(doc)
    return ((1 if chk['name'] == 'mismatch' else 0)
            + (1 if chk['kind_status'] in ('spm', 'different') else 0)
            + (1 if 'mismatch' in (chk['cgpa_status'], chk['grades_status']) or chk['missing'] else 0))
