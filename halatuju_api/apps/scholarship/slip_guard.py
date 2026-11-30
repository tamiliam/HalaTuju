"""The SPM slip parser's under-read guards (spm-slip-guard, 2026-12-01; owner decision A).

`academic_engine.parse_spm_slip` reads a slip row by row: a subject is kept only when its whole name
and its grade band sit on ONE grouped line. When the OCR splits a row (doc 6921: "BAHASA" on its own
line above "INGGERIS A ( CEMERLANG TINGGI )", "FIZIK" on one line and "E ( LULUS )" on the next), the
row is silently dropped and the read is SHORT: 6921 kept 4 of its 9 subjects. A short read is worse than
no read, so each guard here sends the slip to the AI read instead (the parser returns None):

- ``declared_short`` — fewer rows than the total the slip prints. The total is read as before
  (`_declared_subject_count`, "JUMLAH MATA PELAJARAN <word>" on one line) or, new, from a line that
  STARTS with "MATA PELAJARAN" and holds nothing but the count ("MATA PELAJARAN SEMBILAN"), the JUMLAH
  word having been split onto another line (6921 read it as "JUMLAR"). A header ("KOD MATA PELAJARAN",
  "Mata Pelajaran Gred") never ends in a count, so it never reads as one.
- ``compulsory_missing`` — Bahasa Melayu, Bahasa Inggeris, Sejarah or Matematik is not in the read.
  The set is the officer screen's own (`academic_compare._COMPULSORY`), so the two can never disagree.
- ``orphan_grade`` — a line that is ONLY a grade ("C ( KEPUJIAN )": one band, nothing else) with no
  subject beside it. A legend line prints several bands, so it is not one.
- ``orphan_subject`` — a line that is ONLY a known subject (with at most its numeric code) and no grade,
  for a subject the read did not keep ("FIZIK", "4541 KIMIA").

No row is RECOVERED (owner: no joining a subject line to a neighbouring grade) and no name matching is
loosened; the guards only decide whether the local read stands. Pure, no live calls.
"""
from __future__ import annotations

import re

from .academic_compare import _COMPULSORY
from .academic_engine import (_BAND_HEADS, _BAND_MODS, _GRADE_TOKENS, _MALAY_NUM, _match_known_subject,
                              _norm_lower_alnum, _parse_grade_row)

#: A line that is the subject total alone, its JUMLAH word split away: "MATA PELAJARAN : SEMBILAN".
_SPLIT_TOTAL = re.compile(r'^\s*MATA\s+PELAJARAN\s*:?\s*(DUA\s+BELAS|[A-Z]+|\d{1,2})\s*$')
_GRADE_ONLY_WORDS = _BAND_HEADS | _BAND_MODS | {'tidak', 'hadir'}


def split_line_total(lines) -> int | None:
    """The subject total from a line that holds only "MATA PELAJARAN <count>", or None."""
    for line in lines:
        m = _SPLIT_TOTAL.match(line.upper())
        if not m:
            continue
        word = ' '.join(m.group(1).split())
        if word.isdigit():
            n = int(word)
            return n if 1 <= n <= 15 else None
        if word == 'DUA BELAS':
            return 12
        if word in _MALAY_NUM:
            return _MALAY_NUM[word]
    return None


def _is_grade_only(row) -> bool:
    toks = [t for t in (w['text'].strip('()[].:;,!|').strip().upper() for w in row) if t]
    heads = sum(1 for t in toks if t.lower() in _BAND_HEADS) + sum(1 for t in toks if t == 'TIDAK')
    return heads == 1 and all(t in _GRADE_TOKENS or t in ('+', '-') or t.lower() in _GRADE_ONLY_WORDS
                              for t in toks)


def _orphan_subject(row, kept) -> bool:
    line = ' '.join(w['text'] for w in row)
    found = _match_known_subject(line)
    if not found or _norm_lower_alnum(found) in kept:
        return False
    extra = set(_norm_lower_alnum(line).split()) - set(_norm_lower_alnum(found).split())
    return all(t.isdigit() for t in extra)


def under_read(rows, results, declared) -> list[str]:
    """Why the positional read of ``rows`` (grouped OCR lines) is SHORT, or [] when it stands.
    ``results`` is what the parser kept; ``declared`` the one-line total (`_declared_subject_count`)."""
    reasons = []
    total = declared or split_line_total(' '.join(w['text'] for w in row) for row in rows)
    if total and len(results) < total:
        reasons.append('declared_short')
    kept = {_norm_lower_alnum(r['subject']) for r in results}
    if not _COMPULSORY <= kept:
        reasons.append('compulsory_missing')
    loose = [row for row in rows if not _parse_grade_row(row)]
    if any(_is_grade_only(row) for row in loose):
        reasons.append('orphan_grade')
    if any(_orphan_subject(row, kept) for row in loose):
        reasons.append('orphan_subject')
    return reasons
