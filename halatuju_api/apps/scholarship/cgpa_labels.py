"""Which printed label names a CUMULATIVE grade average. One home, so the page reader
(`vision/higher_pages.py`), the student's compare (`higher_results.student_higher_check`), the STPM marks and the
Academic card rule cannot disagree about a figure's label (review round 1, finding 8).

A bare PNG / GPA is one semester's average and never matches. Imports nothing from the app."""
import re

#: The label counts credits or points, not an average.
_CREDIT_WORDS = r'KREDIT|CREDITS?|JAM|HOURS?|JUMLAH\s+MATA'
#: The label names a figure a student must reach or is expected to reach, not the one reached.
_TARGET_WORDS = (r'MINIM(?:UM|A|AL)|TARGETS?|SASARAN|LULUS|SYARAT|REQUIRE(?:D|MENTS?)|PREDICTED|RAMALAN|'
                 r'PASS(?:ING)?')
CREDIT_LABEL = re.compile(rf'\b(?:{_CREDIT_WORDS})\b', re.I)
TARGET_LABEL = re.compile(rf'\b(?:{_TARGET_WORDS})\b', re.I)
#: The first five words match anywhere in the label, as they always have. The words after them (added 2026-12-12)
#: do not count under a credit or a target label: "JUMLAH KREDIT KESELURUHAN" is no CGPA.
CUMULATIVE_LABEL = re.compile(
    r'PNGK|CGPA|KUMULATIF|CUMULATIVE|HIMPUNAN|'
    rf'^(?!.*\b(?:{_CREDIT_WORDS}|{_TARGET_WORDS})\b)'
    r'.*\b(?:P[.\s]*N[.\s]*G[.\s]*K|C[.\s]*G[.\s]*P[.\s]*A|H[.\s]*P[.\s]*N[.\s]*M|C[.\s]*P[.\s]*A|'
    r'OVERALL|KESELURUHAN|TERKUMPUL)\b', re.I | re.S)
#: A label that clearly names one semester's average.
SEMESTER_LABEL = re.compile(
    r'\b(?:P[.\s]*N[.\s]*G|P[.\s]*N[.\s]*M|G[.\s]*P[.\s]*A|PURATA\s+NILAI(?:AN)?\s+(?:MATA|GRED)|SEMESTER|PENGGAL)\b', re.I)


def is_cumulative(label) -> bool:
    """True for a label that names the student's own cumulative average: not a credit total, a pass mark, a
    minimum, a target or a prediction."""
    return bool(CUMULATIVE_LABEL.search(label)) and not CREDIT_LABEL.search(label) and not TARGET_LABEL.search(label)
