"""Does what the results DOCUMENT shows break the gift's academic rule? Request #90 P2b1, SHADOW only.

Key document: halatuju_api/docs/card-points-system.html, key document v1.1 (request #90), Academic section:
an Academic card is Rule not met only when a value the DOCUMENT SHOWS fails ``criteria.academic_ok``
(``results_ok`` + ``merit_ok``). What the document does not show is Can't verify, never Rule not met. A typed
value that differs while the document passes is an amber ``fix_entry`` chip, never red.

``document_rule_answer`` is three-valued:

* ``True``  - Rule not met: even the BEST case, built from the values the document prints, fails.
* ``False`` - passes: the WORST case passes.
* ``None``  - cannot say (anything in between, a red Name or red Type, a refused stored tree, no intake).

It runs the gift's OWN rules (``criteria.tree_of(application.cohort)``, unchanged) on read-only stand-in
profiles (a ``SimpleNamespace``, never saved, never a model). ``criteria.py`` is not changed. The rulings
(lead, 9 Dec, the safe side = fewer Rule not met):

a. SPM grade counts: a row with no readable grade, a row the read missed (the printed subject total above
   the rows read), or an UNKNOWN printed total all count as A+ in the best case (an unknown total pads the
   best case with enough A+ rows to meet every count rule), as no credit in the worst case. A row whose
   printed letter and Malay band disagree takes the better of the two in the best case, the worse in the
   worst case.
b. The CGPA floor reads only a figure printed under a CUMULATIVE label (CGPA / PNGK / cumulative,
   ``cgpa_labels.stored_label_is_cumulative``). A semester GPA alone is not shown: best 4.00, worst none.
c. STPM is judged on the PRINTED PNGK only (``cgpa_of`` returns it), never a PNGK worked out from grades.
d. A Matriculation / Asasi co-curricular score is never printed on what we read: best 10, worst 0.
e. A merit input that is not printed is never True: it ranges best to worst. The SPM UPU merit needs the
   student's stream and co-curricular score (not printed on the slip), so it is never judged here: the
   best case leaves ``min_upu_merit`` out, the worst case fails it.

A third run, the BLANK best case (no document value at all, everything best), guards the route: when it
fails too (an SPM holder under a post-SPM-only rule), the failure is the student's route, not a value the
document shows, so the answer is None.

Stored reads only: no extraction, no Gemini, no storage or network call. Nothing is written to the profile.
Nothing live calls this module; ``card_chips`` (shadow) and the band-shift report do.
"""
from __future__ import annotations

from types import SimpleNamespace

from . import criteria
from .academic_engine import _band_to_grade, _norm_grade, _slip_key, _split_band
from .cgpa_labels import stored_label_is_cumulative
from .higher_results import _as_cgpa

#: SPM grades that are read and count for no credit rule (``criteria.GRADES`` holds the credit ones).
_NO_CREDIT = ('D', 'E', 'G', 'TH')
_BEST_GRADE, _WORST_GRADE = criteria.GRADES[0], 'G'
#: The top of the co-curricular scale (``exam_questions.overall_from`` caps at 10) and its bottom.
_KOKO_BEST, _KOKO_WORST = 10.0, 0.0
_CGPA_BEST = 4.0
#: A read that is not a read of this document's values (``student_verdict``).
_NOT_READ = ('', 'review_manually', 'wrong_doc', 'unreadable')


def _courses():
    """The course app's public face, through ``criteria`` (no new cross-app import edge)."""
    return criteria.courses_public


def _fields_of(doc):
    """``(read, fields)`` of a stored document: read = a finished read of its values."""
    vf = getattr(doc, 'vision_fields', None) if doc is not None else None
    vf = vf if isinstance(vf, dict) else {}
    f = vf.get('fields')
    return (str(vf.get('student_verdict') or '') not in _NOT_READ), (f if isinstance(f, dict) else {})


def _spm_grade_word(g):
    """An SPM grade as ``criteria`` counts it ('A-' with an ASCII hyphen), or None when it is not one."""
    w = _norm_grade(str(g or '')).replace('−', '-').replace('–', '-')
    return w if w in criteria.GRADES or w in _NO_CREDIT else None


def _rank(g):
    return criteria.GRADES.index(g) if g in criteria.GRADES else len(criteria.GRADES)


def slip_grade_rows(doc):
    """``(rows, printed_total)`` of an SPM slip as printed: one ``(best, worst)`` per subject row read (None,
    None for a row with no readable grade), and the slip's own subject total (None when not known). ``rows``
    is None when the slip is not there or not read (nothing shown)."""
    read, fields = _fields_of(doc)
    results = fields.get('results')
    if not read or not isinstance(results, list):
        return None, None
    by_key = {}
    for r in results:
        if not isinstance(r, dict):
            continue
        subject, leaked = _split_band(r.get('subject') or '')
        if not subject:
            continue
        seen = by_key.setdefault(_slip_key(subject), set())
        for g in (_band_to_grade(r.get('band') or '') or leaked, r.get('grade')):
            if (w := _spm_grade_word(g)) is not None:
                seen.add(w)
    if not by_key:
        return None, None
    from .academic_compare import printed_subject_count
    total = printed_subject_count(fields)
    rows = [(min(s, key=_rank), max(s, key=_rank)) if s else (None, None) for s in by_key.values()]
    return rows, total if isinstance(total, int) and not isinstance(total, bool) else None


def _count_pad(tree):
    """Enough A+ rows to meet every SPM count rule of the tree (ruling a, an unknown total)."""
    res = criteria.section(tree, 'results') or {}
    _mode, groups = criteria._mode(res)
    return max([t.get('at_least', 0) for g in (groups or ()) if isinstance(g, dict)
                for t in (g.get('all') or ()) if isinstance(t, dict)] or [0])


def spm_grades_case(rows, total, pad, best):
    """The stand-in SPM grades for one case. ``rows`` None: nothing shown (best: ``pad`` A+, worst: none)."""
    if rows is None:
        return {f'u{i}': _BEST_GRADE for i in range(pad)} if best else {}
    fill = _BEST_GRADE if best else _WORST_GRADE
    out = {f'r{i}': ((b if best else w) or fill) for i, (b, w) in enumerate(rows)}
    missed = pad if total is None else max(0, total - len(rows))
    if best:
        out.update({f'u{i}': _BEST_GRADE for i in range(missed)})
    return out


def printed_cumulative_cgpa(doc, held):
    """The cumulative CGPA / PNGK the higher-results document PRINTS for the kind the student holds, or None
    (not there, not read, another kind, no figure, or a figure not under a cumulative label)."""
    read, fields = _fields_of(doc)
    if not read or (fields.get('results_kind_detected') or '') != held:
        return None
    if not stored_label_is_cumulative(fields.get('cgpa_label')):
        return None
    return _as_cgpa(fields.get('cgpa'))


def _stand_in(held, spm_grades, cgpa, koko):
    """A read-only stand-in profile the criteria read (never a model, never saved). ``pngk`` is the
    printed STPM figure ``cgpa_of`` returns (ruling c); ``stpm_cgpa`` carries the STPM merit overall."""
    c = _courses()
    tertiary = c.is_tertiary(held)
    p = SimpleNamespace(results_exam_type=held, completed_qualifications=[held], exam_type=held,
                        grades={} if tertiary else dict(spm_grades),
                        spm_prereq_grades=dict(spm_grades) if tertiary else {},
                        stpm_grades={}, stpm_cgpa=None, stpm_koko=None, higher_cgpa=None, higher_koko=None,
                        stream_subjects=None, coq_score=None, higher_institution_type='', pngk=None)
    if held == 'stpm':
        p.pngk = cgpa
        p.stpm_cgpa = c.overall_from(cgpa, koko) if cgpa is not None else None
    elif tertiary:
        p.higher_cgpa, p.higher_koko = cgpa, koko
    return p


def _printed_pngk_of(profile):
    return getattr(profile, 'pngk', None)


def _merit_section(tree, best):
    """The merit section for one case: the best case leaves the SPM UPU merit out (ruling e)."""
    sec = criteria.section(tree, 'merit')
    if not sec or not best:
        return sec
    kept = [t for t in sec.get('all') or () if t.get('test') != 'min_upu_merit']
    return {**sec, 'all': kept} if kept else None


def _case_passes(tree, held, spm_grades, cgpa, koko, best):
    ok, _why = criteria.results_ok(_stand_in(held, spm_grades, cgpa, koko), criteria.section(tree, 'results'),
                                   _printed_pngk_of)
    merit_profile = _stand_in(held, {}, cgpa, koko)       # the SPM merit never reads the slip here (ruling e)
    mok, _mwhy = criteria.merit_ok(merit_profile, _merit_section(tree, best))
    return ok and mok


def _red_name_or_type(rows):
    """A red Name or a red Type on the document: its values are not this student's / not this document's."""
    return any(r[0] in ('name', 'type') and r[1] == 'not' for r in rows or () if len(r) >= 2)


def _held_of(application):
    profile = getattr(application, 'profile', None)
    return (_courses().results_held(profile) or 'spm') if profile else 'spm'


def one_group_tree(tree, group):
    """``tree`` with its results section cut down to the ONE group of ``route`` ``group`` (judged alone),
    every other section kept; None when the results section names no such group. Read-only: a new dict."""
    sec = criteria.section(tree, 'results')
    if not sec:
        return None
    _mode, groups = criteria._mode(sec)
    picked = [g for g in (groups or ()) if isinstance(g, dict) and g.get('route') == group]
    if not picked:
        return None
    return {**tree, 'all': [{'section': 'results', 'all': picked} if s is sec else s
                            for s in tree.get('all', [])]}


def document_rule_answer(application, slip_doc=None, higher_doc=None, rows=(), *, waiting=False, group=None):
    """True (Rule not met), False (passes) or None (cannot say) for the Academic card. ``rows`` are the
    card's chip rows ``(field, status, reason, capped)``; a red Name or Type among them gives None.
    ``waiting`` (any of the card's documents still being read) gives None too (review r1 nit 3): a
    document still being read never blocks, so no Rule not met is judged until every read is in.
    ``group`` ('spm' / 'post_spm'): judge that results group ALONE (an either-or route's own group, P2b2
    review r1 finding 3); None when the gift's results rule has no such group."""
    if waiting or _red_name_or_type(rows):
        return None
    cohort = getattr(application, 'cohort', None)
    if cohort is None:
        return None
    try:
        tree = criteria.tree_of(cohort)
    except criteria.StoredTreeRefused:
        return None
    if group is not None:
        tree = one_group_tree(tree, group)
        if tree is None:
            return None
    held = _held_of(application)
    pad = _count_pad(tree)
    blank = spm_grades_case(None, None, pad, best=True)
    if not _case_passes(tree, held, blank, _CGPA_BEST, _KOKO_BEST, best=True):
        return None                                   # the route fails, not a value the document shows
    rows_read, total = slip_grade_rows(slip_doc)
    cgpa = printed_cumulative_cgpa(higher_doc, held) if _courses().is_tertiary(held) else None
    best_ok = _case_passes(tree, held, spm_grades_case(rows_read, total, pad, best=True),
                           _CGPA_BEST if cgpa is None else cgpa, _KOKO_BEST, best=True)
    if not best_ok:
        return True
    if _case_passes(tree, held, spm_grades_case(rows_read, total, pad, best=False), cgpa, _KOKO_WORST,
                    best=False):
        return False
    return None
