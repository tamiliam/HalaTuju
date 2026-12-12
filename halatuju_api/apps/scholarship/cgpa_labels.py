"""Which printed label names a CUMULATIVE grade average. One home for two different questions. Keep them apart:

* `stored_label_is_cumulative` is asked about a label ALREADY STORED, by the student's compare
  (`higher_results.student_higher_check`), the STPM marks and the Academic card rule. The five old words match
  anywhere in the label, exactly as they always have; a newer word matches only when the whole label is made of
  known words.
* `printed_label_kind` is the strict test of the page reader (`vision/higher_pages.py`), asked BEFORE a later
  page's figure is stored. It is a list of what is allowed, never of what is refused: one word it does not know
  makes the label 'unclear'.

Imports nothing from the app."""
import re

#: The words that have always counted, wherever they stand in a stored label.
_OLD_WORDS = re.compile(r'PNGK|CGPA|KUMULATIF|CUMULATIVE|HIMPUNAN', re.I)

#: A printed word's role: A names a cumulative average by itself, C makes an average cumulative, G names a
#: plain average, S ties it to one semester, N changes nothing, W (the current one) fits both, P is an average that
#: does not say of what, K counts credits, T only totals.
_ROLE = {word: role for role, words in {
    'A': 'CGPA PNGK HPNM CPA',
    'C': 'CUM CUMULATIVE KUMULATIF ACCUMULATED ACCUMULATIVE OVERALL KESELURUHAN TERKUMPUL HIMPUNAN',
    'G': 'GPA PNG PNM',
    'S': 'SEMESTER SEM PENGGAL INI',
    'N': 'AKHIR FINAL TERKINI LATEST',
    'W': 'SEMASA CURRENT',
    'P': 'PURATA AVERAGE',
    'K': 'KREDIT CREDIT CREDITS JAM HOUR HOURS',
    'T': 'JUMLAH TOTAL',
}.items() for word in words.split()}
#: The average written out in full. "PURATA PNGK" (the average of many students) is not one of these.
_SPELLED = re.compile(
    r'\b(?:PURATA\s+(?:NILAI(?:AN)?\s+(?:MATA|GRED)(?:\s+(?:MATA|GRED|KREDIT))?|(?:MATA|GRED)\s+(?:NILAI(?:AN)?|MATA|GRED))'
    r'|GRADE\s+POINTS?\s+AVERAGE)\b')
#: "C.G.P.A." / "P. N. G. K": single letters apart are one word.
_DOTTED = re.compile(r'\b(?:C[.\s]*G[.\s]*P[.\s]*A|P[.\s]*N[.\s]*G[.\s]*K|H[.\s]*P[.\s]*N[.\s]*M|C[.\s]*P[.\s]*A|'
                     r'G[.\s]*P[.\s]*A|P[.\s]*N[.\s]*G|P[.\s]*N[.\s]*M)\b')
#: The marks a label may hold. Any other one (a "<", a "%", a letter of another script) makes it unclear.
_PLAIN = re.compile(r'[A-Z0-9\s.,:;/|()\[\]=–—-]*')
_PARTS = re.compile(r'[,:;/|()\[\]=–—-]')
_NUMERAL = re.compile(r'\d{1,2}|I{1,3}|IV|VI{0,3}|IX|X')

#: One part of a label ("A (B)" and "A / B" have two) that names a cumulative average, and one that only adds to it.
_NAMES_CUMULATIVE = re.compile(r'[CNW]*(?:(?:C[NW]*G|G[NW]*C)[CNW]*A?|A)[CNW]*')
_ADDS_TO_IT = re.compile(r'[CNW]+')
#: "GPA", "GPA SEMESTER 5", "PNG SEMASA". Never "FINAL GPA": that may be the cumulative one.
_NAMES_SEMESTER = re.compile(r'[SDW]*G[SDW]*')


def _roles(label):
    """One string of role letters for each part of ``label``: 'D' for a small number, '?' for an unknown word."""
    text = ' '.join(str(label or '').upper().split())
    if not _PLAIN.fullmatch(text):
        return ['?']
    text = _DOTTED.sub(lambda m: re.sub(r'[.\s]', '', m.group(0)), _SPELLED.sub('GPA', text))
    parts = []
    for part in _PARTS.split(text):
        roles = ''.join(_ROLE.get(w) or ('D' if _NUMERAL.fullmatch(w) else '?')
                        for w in re.findall(r'[A-Z0-9]+', part))
        if roles:
            parts.append(roles)
    return parts


def printed_label_kind(label) -> str:
    """The strict test of the page reader: what the WHOLE label names.

    'cumulative' = the student's own cumulative average and nothing else; 'semester' = one semester's average;
    'credits' = a count of credits; 'unclear' = anything else, an empty label included."""
    parts = _roles(label)
    if any(_NAMES_CUMULATIVE.fullmatch(p) for p in parts) and all(
            _NAMES_CUMULATIVE.fullmatch(p) or _ADDS_TO_IT.fullmatch(p) for p in parts):
        return 'cumulative'
    joined = ''.join(parts)
    if _NAMES_SEMESTER.fullmatch(joined):
        return 'semester'
    if 'K' in joined and not set(joined) - set('KTCS'):
        return 'credits'
    return 'unclear'


def stored_label_is_cumulative(label) -> bool:
    """Does a STORED label name a cumulative figure? Any of the five old words, as always; or a newer word
    (HPNM, CPA, CUM, ACCUMULATED, OVERALL, KESELURUHAN, TERKUMPUL, a dotted form) in a label whose every word is
    known and none ties it to a semester, to credits or to a total."""
    text = str(label or '')
    if _OLD_WORDS.search(text):
        return True
    roles = ''.join(_roles(text))
    return bool(re.search('[AC]', roles)) and bool(re.search('[AGP]', roles)) and not set(roles) - set('ACGNPW')
