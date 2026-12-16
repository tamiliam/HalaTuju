"""The STPM grade comparison of a higher-results read against the student's entry.

Moved out of `higher_results.py` unchanged (TD-1168, 2026-12-17: that file stood at the 600-line
limit); `higher_results` re-exports every name, so `from .higher_results import ...` still works.
`student_higher_check` (the Documents card, the gates, the Academic card) and the cockpit's per-grade
marks (`stpm_marks`) both read these, so the two can never disagree.
"""
from __future__ import annotations

from .stpm_names import stpm_key, stpm_keyed_rows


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
