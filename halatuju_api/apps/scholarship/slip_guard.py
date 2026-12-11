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
- ``orphan_grade`` — a line that is ONLY a grade ("C ( KEPUJIAN )", "C(KEPUJIAN)", the OCR-noisy
  "A ( CEMERLANG TINGG ! )": one band, at most a subject code) with no subject beside it. A legend
  line prints several bands, so it is not one.
- ``orphan_subject`` — a line that is ONLY a known subject (with at most its numeric code) and no grade,
  for a subject the read did not keep ("FIZIK", "4541 KIMIA").

The two orphan checks look only INSIDE the results table: from the first graded subject row down to
the first footer line under the LAST graded subject row (LISAN, CEFR, MLAH, SAHKAN, as whole words).
A grade legend, a "LULUS" stamp, a split oral line or a subject named in a footer sits outside it and
never trips them (review r1). A footer word between graded rows ("DISAHKAN SALINAN YANG BENAR", a
"PENULISAN SKRIP" row) never cuts the table short, so an orphan under it is still seen (review r2).

Round 3 (spm_slip 1.5.0), each only sends MORE slips to the AI read:
- Bahasa Melayu counts toward the compulsory set only when the first graded row on the slip is a real
  BM row (SPM prints BM first). A split BM row ("BAHASA" / "MELAYU B ...") left a split or glued oral
  line ("BAHASA MELAYU : KEPUJIAN", "UJIANLISAN ...") standing in for BM with the oral grade. An
  oral-shaped line (a band straight after a colon, as the oral line prints it) never counts as a subject.
- ``band_split`` — the band's modifier did not read cleanly, so the band (the authoritative grade) is
  wrong: a line in the table holding only band words or modifiers ("TERTINGGI )", the tail of a
  wrapped "A + ( CEMERLANG"), or a kept row with a modifier-shaped word after its band that the parser
  did not take ("CEMERLANG TINGG !" read as A-, not A).
- An orphan grade with a quote or dash hung on it ("C ( KEPUJIAN ) '") is still an orphan grade; a
  split total printed both ways reads as the LARGER count ("SEMBILAN ( 10 )" reads 10).

Review r1 of 1.5.0 (still spm_slip 1.5.0, unshipped), again only MORE refusals:
- Noise INSIDE a modifier word: OCR look-alikes are folded to letters (l 1 ! | to I, 5 to S, 0 to O) and
  a word within two edits of TINGGI, TERTINGGI or ATAS counts as a modifier ("TlNGGI", "T!NGGI",
  "TINCGI", "ATA5"), on a kept row and on a lone line in the table alike.
- A wrapped band tail merged into the NEXT row, left of that row's band ("BAHASA MELAYU B ( KEPUJIAN" /
  "BAHASA INGGERIS C+ ( TINGGI KEPUJIAN ATAS )" kept BM = C): a kept row is scanned from its grade
  column on, and any modifier-like word but the exact one straight after the band head refuses.
- A compulsory subject counts only when the row the parser KEEPS for it (the first per subject) is a
  real subject row, and a row whose subject part holds LISAN or UJIAN after folding ("UJIANLISAN
  BAHASA MELAYU KEPUJIAN", no colon) is an oral line.

Item 13 of 1.5.0 (still spm_slip 1.5.0, unshipped), again only MORE refusals:
- ``letter_band`` — a kept row whose printed letter and band words disagree. A band tail merged straight
  AFTER the next row's band head reads as a clean modifier ("BAHASA MELAYU B ( KEPUJIAN" / "BAHASA
  INGGERIS C ( KEPUJIAN TINGGI )" kept BM = C and BI = B); each such row prints a letter its band does
  not imply (B beside KEPUJIAN, C beside KEPUJIAN TINGGI). The letter is the one the parser reads (the
  first grade letter LEFT of the band head, a split sign joined on); the band phrase is the parser's
  own, mapped by its own table. A row with no readable letter stays as the parser reads it (the band
  decides), and a band phrase that maps to no grade ("LULUS TINGGI") never agrees with a letter. A
  letter that is only missing its sign ("A" beside CEMERLANG TERTINGGI or CEMERLANG) is a partly
  unread letter, so the band decides there too, as the parser always did; a printed sign that
  disagrees ("A- ( CEMERLANG TINGGI )", "A+ ( CEMERLANG )") refuses.

Review r2 of the follow-up (still spm_slip 1.5.0, unshipped), again only MORE refusals, as ``band_split``:
a kept row read as a bare CEMERLANG, KEPUJIAN or LULUS whose band is not shown to end there. A scrap of
the modifier ("CEMERLANG TIN )", "TI", "GGI") before the closing bracket, or an opening bracket with no
closing one after the head ("MATEMATIK A ( CEMERLANG" whose "TINGGI )" merged into the next row, so
both rows read the wrong grade), unless the next line is a lone ")".

No row is RECOVERED (owner: no joining a subject line to a neighbouring grade) and no name matching is
loosened; the guards only decide whether the local read stands. Pure, no live calls.
"""
from __future__ import annotations

import re

from .academic_compare import _COMPULSORY
from .academic_engine import (_BAND_HEADS, _BAND_MODS, _GRADE_TOKENS, _MALAY_NUM, _band_to_grade,
                              _match_known_subject, _norm_lower_alnum, _parse_grade_row)

#: A line that is the subject total alone, its JUMLAH word split away: "MATA PELAJARAN : SEMBILAN",
#: also with the other form in brackets or end punctuation ("MATA PELAJARAN SEMBILAN (9)",
#: "MATA PELAJARAN : 9 ( SEMBILAN )", "...: SEMBILAN."). The larger of the two forms is read (round 3).
_COUNT = r'DUA\s+BELAS|[A-Z]+|\d{1,2}'
_SPLIT_TOTAL = re.compile(rf'^\s*MATA\s+PELAJARAN\s*:?\s*({_COUNT})'
                          rf'\s*(?:\(\s*({_COUNT})\s*\))?\s*[.:;,]*\s*$')
#: Band words by their first four letters, so OCR noise still reads as the word ("TINGG" for TINGGI).
_HEAD_STEMS = frozenset(w[:4] for w in _BAND_HEADS | {'tidak'})
_GRADE_STEMS = frozenset(w[:4] for w in _BAND_HEADS | _BAND_MODS | {'tidak', 'hadir'})
#: An oral-test / CEFR line: never a subject row, and the first footer line under the table. Whole
#: words only (review r2): "PENULISAN SKRIP" is a subject and "DISAHKAN" a stamp inside the table.
_ORAL = re.compile(r'\bLISAN\b|\bCEFR\b')
_FOOTER = re.compile(r'\bLISAN\b|\bCEFR\b|MLAH\b|\bSAHKAN\b')
#: An oral-test line the OCR glued, misread or split ("UJIANLISAN BAHASA MELAYU : KEPUJIAN", "UJIAN LlSAN
#: ...", "BAHASA MELAYU : KEPUJIAN" under "UJIAN LISAN"): a band straight after a colon, as the oral
#: line prints it, with no letter grade. Like a LISAN line, it never counts as a subject (round 3).
_ORAL_SHAPED = re.compile(r':\s*[(\[]?\s*(?:CEMERLANG|KEPUJIAN|LULUS|GAGAL|TIDAK)\b')
#: Stripped from each word of a line: end marks (r2), and the quotes and dashes OCR hangs on a closing
#: bracket ("C ( KEPUJIAN ) '", "C ( KEPUJIAN ) —"; round 3). The r2 set is still tried as well, so a
#: line that was an orphan grade before stays one.
_R2_JUNK = '.:;,!|'
_WORD_JUNK = _R2_JUNK + '\'"‘’“”—–'
#: The modifier words by their stems: a word starting so after the band is a modifier, read or not.
_MOD_STEMS = ('TING', 'TERT', 'ATAS')
#: The modifier words whole, for the near match (two edits), and the OCR look-alikes folded to their
#: letters first (r1 of 1.5.0). Case is kept until the fold, so a lower-case l reads as I.
_MOD_WORDS = ('TINGGI', 'TERTINGGI', 'ATAS')
_LOOKALIKE = str.maketrans({'l': 'I', '1': 'I', '!': 'I', '|': 'I', '5': 'S', '0': 'O'})
_WORD_EDGE = _WORD_JUNK + '()[]'
#: The band heads that take a modifier (GAGAL and TIDAK HADIR never do), and the first closing bracket
#: or letter / digit in a word (review r2 of the follow-up).
_MOD_TAKING_HEADS = frozenset({'cemerlang', 'kepujian', 'lulus'})
_CLOSE_OR_ALNUM = re.compile(r'[)\]]|[^\W_]')


def _row_upper(row) -> str:
    return ' '.join(w['text'] for w in row).upper()


def _slip_total_value(word: str | None) -> int | None:
    word = ' '.join((word or '').split())
    if word.isdigit():
        return int(word) if 1 <= int(word) <= 15 else None   # a stray "MATA PELAJARAN 0" is no total
    return 12 if word == 'DUA BELAS' else _MALAY_NUM.get(word)


def split_line_total(lines) -> int | None:
    """The subject total from a line that holds only "MATA PELAJARAN <count>", or None. Both printed
    forms are read and the LARGEST count on any such line wins (round 3: "SEMBILAN ( 10 )" is 10), so
    a disagreement only ever asks for more rows."""
    counts = [n for m in (_SPLIT_TOTAL.match(line.upper()) for line in lines) if m
              for n in map(_slip_total_value, m.groups()) if n]
    return max(counts, default=None)


def _line_tokens(row, junk: str) -> list[str]:
    """A line's words, upper-cased, brackets split off and ``junk`` stripped; empty words dropped."""
    text = re.sub(r'[()\[\]]', ' ', ' '.join(w['text'] for w in row))
    return [t for t in (t.strip(junk).upper() for t in text.split()) if t]


def _is_grade_only(row, junk: str = _WORD_JUNK) -> bool:
    """Only a grade: exactly one band head, every word a grade letter, band word, sign or code, and
    a grade letter or a whole band head to anchor it. Inner brackets split ("C(KEPUJIAN)"); a band
    word matches on its first four letters ("A ( CEMERLANG TINGG ! )"; review r2)."""
    toks = _line_tokens(row, junk)
    stem = [t.lower()[:4] if len(t) >= 4 else '' for t in toks]
    if sum(1 for s in stem if s in _HEAD_STEMS) != 1:
        return False
    if not any(t in _GRADE_TOKENS or t.lower() in _BAND_HEADS or t == 'TIDAK' for t in toks):
        return False
    return all(t in _GRADE_TOKENS or t in ('+', '-') or t.isdigit() or s in _GRADE_STEMS
               for t, s in zip(toks, stem))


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
    if not _COMPULSORY <= _compulsory_rows_held(rows, graded):
        reasons.append('compulsory_missing')
    kept = {_norm_lower_alnum(r['subject']) for r in results}
    span = _table_span(rows, graded)
    loose = [rows[i] for i, gr in graded if not gr and i in span]
    if any(_is_grade_only(row) or _is_grade_only(row, _R2_JUNK) for row in loose):
        reasons.append('orphan_grade')
    if any(_orphan_subject(row, kept) for row in loose):
        reasons.append('orphan_subject')
    if (any(_band_words_only(row) for row in loose)
            or any(_noisy_band_tail(rows[i]) or _bare_head_left_open(rows, i)
                   for i in _kept_row_indexes(graded))):
        reasons.append('band_split')
    if any(_letter_band_clash(rows[i], graded[i][1]) for i in _kept_row_indexes(graded)):
        reasons.append('letter_band')
    return reasons


def _is_oral_line(text_upper: str) -> bool:
    return bool(_ORAL.search(text_upper) or _ORAL_SHAPED.search(text_upper))


def _oral_subject_part(row) -> bool:
    """The words left of the grade column hold LISAN or UJIAN once look-alikes are folded and the words
    run together ("UJIANLISAN BAHASA MELAYU KEPUJIAN", no colon; r1 of 1.5.0). Only the subject part is
    read, since the band word KEPUJIAN holds UJIAN."""
    norm = [w['text'].strip('()[].').strip().upper() for w in row]
    cut = next((i for i, t in enumerate(norm)
                if t in _GRADE_TOKENS or t.lower() in _BAND_HEADS or t == 'TIDAK'), len(norm))
    subject = ''.join(w['text'] for w in row[:cut]).translate(_LOOKALIKE).upper()
    return 'LISAN' in subject or 'UJIAN' in subject


def _compulsory_rows_held(rows, graded) -> set[str]:
    """The subjects held by real subject rows: never an oral line (LISAN, CEFR, oral-shaped, or LISAN /
    UJIAN in the subject part), and Bahasa Melayu only when the FIRST graded row is a real BM row (round
    3). SPM prints BM first; the parser keeps the first row per subject, so only that KEPT row counts
    (r1 of 1.5.0): an oral line above a real row would give the subject the oral grade."""
    def real(i):
        return not (_is_oral_line(_row_upper(rows[i])) or _oral_subject_part(rows[i]))
    hits = [(i, gr) for i, gr in graded if gr]
    held = {_norm_lower_alnum(graded[i][1]['subject']) for i in _kept_row_indexes(graded) if real(i)}
    bm = _norm_lower_alnum('Bahasa Melayu')
    first = hits[0] if hits else None
    if not (first and _norm_lower_alnum(first[1]['subject']) == bm and real(first[0])):
        held.discard(bm)
    return held


def _kept_row_indexes(graded) -> list[int]:
    """The rows the parser keeps: the first graded row per subject, as `parse_spm_slip` does."""
    seen, out = set(), []
    for i, gr in graded:
        if gr and _norm_lower_alnum(gr['subject']) not in seen:
            seen.add(_norm_lower_alnum(gr['subject']))
            out.append(i)
    return out


def _mod_distance(a: str, b: str) -> int:
    """The edit distance (insert, delete, substitute) between two short words."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _is_mod_like(raw: str) -> bool:
    """A word that is, or OCR-nearly is, a band modifier: it starts with a modifier stem (TING, TERT,
    ATAS) as read or once look-alikes are folded ("TlNGGI", "T!NGGI", "ATA5"), or it is within two edits
    of TINGGI, TERTINGGI or ATAS ("TINCGI"). ``raw`` keeps its case, so a lower-case l folds to I. A band
    head, TIDAK / HADIR or a grade letter is never one."""
    word = raw.strip(_WORD_EDGE)
    upper, folded = word.upper(), word.translate(_LOOKALIKE).upper()
    if upper.startswith(_MOD_STEMS) or folded.startswith(_MOD_STEMS):
        return True
    if (len(folded) < 3 or upper.lower() in _BAND_HEADS or upper in ('TIDAK', 'HADIR')
            or upper in _GRADE_TOKENS):
        return False
    return any(_mod_distance(folded, m) <= 2 for m in _MOD_WORDS)


def _band_words_only(row) -> bool:
    """A line of band words alone, at least one a modifier ("TERTINGGI )", "TINGGI", "ATAS", "( TINGG",
    "TlNGGI )"): the tail of a band wrapped off its row, so that row read the bare head (A- for A+).
    Exact heads with no modifier are `_is_grade_only`'s; a header word like KEPUTUSAN is neither."""
    text = re.sub(r'[()\[\]]', ' ', ' '.join(w['text'] for w in row))
    toks = [t for t in (t.strip(_WORD_JUNK) for t in text.split()) if t and t not in ('+', '-')]
    return (any(_is_mod_like(t) for t in toks)
            and all(_is_mod_like(t) or t.lower() in _BAND_HEADS or t.upper() in ('TIDAK', 'HADIR')
                    for t in toks))


def _noisy_band_tail(row) -> bool:
    """A kept row with a modifier-like word anywhere from its grade column on that the parser did not
    take as the modifier: "CEMERLANG TINGG !" ("tingg" is no modifier, so the band read CEMERLANG = A-),
    "TINGGI,", "CEMERLANG ) TINGGI", "CEMERLANG TlNGGI", or a wrapped tail of the row above merged LEFT
    of this row's band ("C+ ( TINGGI KEPUJIAN ATAS )"; r1 of 1.5.0). Only the exact modifier straight
    after the band head is skipped; the parser's own word cleaning is mirrored, so an exact row never
    trips."""
    toks = [w['text'].strip('()[].').strip() for w in row]
    norm = [t.upper() for t in toks]
    head = next((i for i, t in enumerate(norm) if t.lower() in _BAND_HEADS or t == 'TIDAK'), None)
    if head is None:
        return False
    start = min(next((i for i, t in enumerate(norm) if t in _GRADE_TOKENS), head), head)
    return any(_is_mod_like(toks[j]) and not (j == head + 1 and norm[j].lower() in _BAND_MODS)
               for j in range(start, len(toks)))


def _bare_head_left_open(rows, i) -> bool:
    """Kept row ``rows[i]`` read as a bare CEMERLANG, KEPUJIAN or LULUS (the parser took no modifier),
    but the band is not shown to end there (review r2 of the follow-up):
    - the first word after the head with a letter or digit comes before any closing bracket: a smudged
      modifier scrap ("CEMERLANG TIN )", "TI", "GGI", "TER"), so a true A read A-;
    - or no closing bracket follows the head, though the last bracket before it opens one
      ("MATEMATIK A ( CEMERLANG" whose "TINGGI )" wrapped into the next row, which then read A for its
      own A-), unless the next line is a lone closing bracket (the ")" wrapped alone).
    The parser's own word cleaning is mirrored; an unbracketed row with nothing after its head stands."""
    toks = [w['text'] for w in rows[i]]
    low = [t.strip('()[].').strip().lower() for t in toks]
    head = next((j for j, t in enumerate(low) if t in _BAND_HEADS or t == 'tidak'), None)
    if (head is None or low[head] not in _MOD_TAKING_HEADS
            or (head + 1 < len(low) and low[head + 1] in _BAND_MODS)
            or re.search(r'[)\]]\W*$', toks[head])):     # "CEMERLANG)": the band ends on the head
        return False
    for tok in toks[head + 1:]:
        m = _CLOSE_OR_ALNUM.search(tok)
        if m:
            return m.group() not in ')]'          # a closing bracket first: the band ends there
    before = ' '.join(toks[:head + 1])
    if max(before.rfind('('), before.rfind('[')) <= max(before.rfind(')'), before.rfind(']')):
        return False                              # no bracket open at the head (or none at all)
    nxt = ' '.join(w['text'] for w in rows[i + 1]) if i + 1 < len(rows) else ''
    return not (re.search(r'[)\]]', nxt) and not re.search(r'[^\W_]', nxt))


def _row_letter(row) -> str:
    """The letter grade the parser reads on ``row``: the first grade letter, only when it sits LEFT of
    the band head, with a split "+" / "-" straight after it joined on ("C + ( KEPUJIAN ATAS )" is C+).
    The parser's own word cleaning is mirrored (`_parse_grade_row`); '' when there is no such letter."""
    norm = [w['text'].strip('()[].').strip().upper() for w in row]
    letter_at = next((i for i, t in enumerate(norm) if t in _GRADE_TOKENS), None)
    head_at = next((i for i, t in enumerate(norm) if t.lower() in _BAND_HEADS or t == 'TIDAK'), None)
    if letter_at is None or head_at is None or letter_at > head_at:
        return ''
    letter = norm[letter_at]
    if len(letter) == 1 and letter_at + 1 < head_at and norm[letter_at + 1] in ('+', '-'):
        letter += norm[letter_at + 1]
    return letter


def _letter_band_clash(row, parsed) -> bool:
    """A kept row whose printed letter and band phrase disagree (item 13 of 1.5.0): "C ( KEPUJIAN TINGGI
    )" (the band says B), "A- ( CEMERLANG TINGGI )", "B ( KEPUJIAN )". The band phrase is the one the
    parser took (``parsed['band']``), mapped by the parser's own table; a phrase that maps to no grade
    never agrees. No letter, no clash: the band decides, as before. Nor when only the letter's sign is
    missing ("A ( CEMERLANG TERTINGGI )", "A ( CEMERLANG )"): the OCR drops a +/- often, and the parser
    lets the band decide on purpose (`test_band_is_authoritative_over_letter`, a real fixture slip)."""
    letter, band_grade = _row_letter(row), _band_to_grade(parsed['band'])
    sign_lost = len(letter) == 1 and band_grade[1:] in ('+', '-') and band_grade[0] == letter
    return bool(letter) and letter != band_grade and not sign_lost


def _table_span(rows, graded) -> range:
    """The row indexes of the results table: the first graded subject row down to (not including)
    the first footer line under the LAST one (LISAN, CEFR, MLAH, SAHKAN as whole words); to the page
    end when none. A footer word between graded rows never cuts the table short (review r2)."""
    real = [i for i, gr in graded if gr and not _ORAL.search(_row_upper(rows[i]))]
    if not real:
        return range(0)
    end = next((i for i in range(real[-1] + 1, len(rows)) if _FOOTER.search(_row_upper(rows[i]))),
               len(rows))
    return range(real[0], end)
