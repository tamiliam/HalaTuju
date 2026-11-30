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
  Only a SUBJECT row counts: the oral-test line "UJIAN LISAN BAHASA MELAYU : KEPUJIAN" parses as a
  Bahasa Melayu row, so when the real BM row is split away it would stand in with the oral grade
  (review r1). A row naming LISAN or CEFR never counts toward the set.
- ``orphan_grade`` — a line that is ONLY a grade ("C ( KEPUJIAN )": one band, at most a subject code)
  with no subject beside it. A legend line prints several bands, so it is not one.
- ``orphan_subject`` — a line that is ONLY a known subject (with at most its numeric code) and no grade,
  for a subject the read did not keep ("FIZIK", "4541 KIMIA").

The two orphan checks look only INSIDE the results table: from the first graded subject row down to
the first footer line (LISAN, CEFR, MLAH, SAHKAN). A grade legend, a "LULUS" stamp, a split oral line
or a subject named in a footer sits outside it and never trips them (review r1).

No row is RECOVERED (owner: no joining a subject line to a neighbouring grade) and no name matching is
loosened; the guards only decide whether the local read stands. Pure, no live calls.
"""
from __future__ import annotations

import re

from .academic_compare import _COMPULSORY
from .academic_engine import (_BAND_HEADS, _BAND_MODS, _GRADE_TOKENS, _MALAY_NUM, _match_known_subject,
                              _norm_lower_alnum, _parse_grade_row)

#: A line that is the subject total alone, its JUMLAH word split away: "MATA PELAJARAN : SEMBILAN",
#: also with a bracketed figure or end punctuation ("MATA PELAJARAN SEMBILAN (9)", "...: SEMBILAN.").
_SPLIT_TOTAL = re.compile(r'^\s*MATA\s+PELAJARAN\s*:?\s*(DUA\s+BELAS|[A-Z]+|\d{1,2})'
                          r'\s*(?:\(\s*\d{1,2}\s*\))?\s*[.:;,]*\s*$')
_GRADE_ONLY_WORDS = _BAND_HEADS | _BAND_MODS | {'tidak', 'hadir'}
#: An oral-test / CEFR line: never a subject row, and the first footer line under the table.
_ORAL = re.compile(r'LISAN|CEFR')
_FOOTER = re.compile(r'LISAN|CEFR|MLAH|SAHKAN')


def _row_upper(row) -> str:
    return ' '.join(w['text'] for w in row).upper()


def split_line_total(lines) -> int | None:
    """The subject total from a line that holds only "MATA PELAJARAN <count>", or None."""
    for line in lines:
        m = _SPLIT_TOTAL.match(line.upper())
        if not m:
            continue
        word = ' '.join(m.group(1).split())
        if word.isdigit():
            if 1 <= int(word) <= 15:
                return int(word)
            continue                  # a stray "MATA PELAJARAN 0" never hides a later real total
        if word == 'DUA BELAS':
            return 12
        if word in _MALAY_NUM:
            return _MALAY_NUM[word]
    return None


def _is_grade_only(row) -> bool:
    toks = [t for t in (w['text'].strip('()[].:;,!|').strip().upper() for w in row) if t]
    heads = sum(1 for t in toks if t.lower() in _BAND_HEADS) + sum(1 for t in toks if t == 'TIDAK')
    return heads == 1 and all(t in _GRADE_TOKENS or t in ('+', '-') or t.isdigit()
                              or t.lower() in _GRADE_ONLY_WORDS for t in toks)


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
    total = declared or split_line_total(_row_upper(row) for row in rows)
    if total and len(results) < total:
        reasons.append('declared_short')
    graded = [(i, _parse_grade_row(row)) for i, row in enumerate(rows)]
    real = {_norm_lower_alnum(gr['subject']) for i, gr in graded if gr and not _ORAL.search(_row_upper(rows[i]))}
    if not _COMPULSORY <= real:
        reasons.append('compulsory_missing')
    kept = {_norm_lower_alnum(r['subject']) for r in results}
    span = _table_span(rows, graded)
    loose = [rows[i] for i, gr in graded if not gr and i in span]
    if any(_is_grade_only(row) for row in loose):
        reasons.append('orphan_grade')
    if any(_orphan_subject(row, kept) for row in loose):
        reasons.append('orphan_subject')
    return reasons


def _table_span(rows, graded) -> range:
    """The row indexes of the results table: the first graded subject row down to (not including)
    the first footer line under it (LISAN, CEFR, MLAH, SAHKAN); to the page end when none."""
    first = next((i for i, gr in graded if gr and not _ORAL.search(_row_upper(rows[i]))), len(rows))
    end = next((i for i in range(first + 1, len(rows)) if _FOOTER.search(_row_upper(rows[i]))), len(rows))
    return range(first, end)
