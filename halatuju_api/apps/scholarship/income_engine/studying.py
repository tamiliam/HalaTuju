"""Does the typed 'other' occupation text say the person studies? (Check 2 pick 4a.)

The profession list has no 'student' code, so a brother or sister who studies lands on 'other'
and the student types what they do: "student", "pelajar", "kolej", the Tamil word, and so on.
Check 2 reads that text so it does not chase a studying sibling for a salary slip.

Pure and deterministic: no model call, no database. SAFE SIDE throughout: when in doubt the
answer is "not studying", because "not studying" only keeps today's ask. So any work word, any
negation and any past form vetoes the answer, even when a study word is also present
("school teacher", "finished college", "part-time student, works at a shop").

Latin words match on word boundaries ("study" never matches "studio"). Tamil matches on stems
by plain substring, never with a regex word boundary: Tamil vowel signs are combining marks, so
a regex boundary can fall inside a Tamil word.
"""
from __future__ import annotations

import re
import unicodedata

#: English words that say the person studies.
_EN_WORDS = (
    'student', 'students', 'study', 'studies', 'studying', 'schooling', 'school',
    'college', 'university', 'uni', 'undergraduate', 'polytechnic', 'matriculation',
)

#: Malay words that say the person studies.
_MS_WORDS = (
    'pelajar', 'belajar', 'murid', 'penuntut', 'menuntut', 'mahasiswa', 'mahasiswi',
    'sekolah', 'bersekolah', 'tingkatan', 'kolej', 'universiti', 'politeknik', 'matrikulasi',
)

#: Tamil stems that say the person studies, matched by substring so inflected forms count.
#: student (maanavan / maanavi / maanavar), studying (padikkiraar, padikkindraan), studies
#: (payilgiraar), college, university (palkalaikkazhagam), school (palli).
_TA_STEMS = ('மாணவ', 'படிக்கி', 'பயில்', 'கல்லூரி', 'பல்கலை', 'பள்ளி')

#: Work words, English and Malay (word boundary). Any one of them vetoes: a person who works,
#: or works AT a school or college, is not treated as studying.
_WORK_WORDS = (
    # English
    'work', 'works', 'worked', 'working', 'worker', 'workers', 'job', 'jobs', 'employed',
    'employee', 'employment', 'staff', 'teacher', 'lecturer', 'tutor', 'professor', 'clerk',
    'cleaner', 'guard', 'security', 'driver', 'cook', 'canteen', 'cafeteria', 'cashier',
    'assistant', 'admin', 'officer', 'manager', 'technician', 'nurse', 'librarian', 'labourer',
    'laborer', 'intern', 'internship', 'trainee', 'salary', 'wage', 'wages', 'income', 'earn',
    'earns', 'earning', 'business', 'freelance', 'freelancer',
    # Malay
    'kerja', 'bekerja', 'pekerja', 'kakitangan', 'guru', 'cikgu', 'pensyarah', 'kerani',
    'pengawal', 'pemandu', 'tukang', 'buruh', 'jurujual', 'juruteknik', 'pembantu', 'pegawai',
    'pengurus', 'operator', 'kantin', 'gaji', 'berniaga', 'peniaga', 'pelatih', 'praktikal',
)

#: Negations and past forms, English and Malay (word boundary). Any one of them vetoes.
_PAST_WORDS = (
    # English
    'not', 'no', 'never', 'finished', 'completed', 'graduated', 'graduate', 'former', 'formerly',
    'ex', 'previously', 'dropped', 'dropout', 'quit', 'left', 'stopped', 'leaver', 'was',
    'alumni', 'alumnus',
    # Malay
    'tidak', 'tak', 'bukan', 'tiada', 'tamat', 'habis', 'berhenti', 'bekas', 'pernah', 'sudah',
    'dah', 'selesai', 'telah', 'lulus', 'lulusan', 'graduan', 'siswazah',
)

#: Tamil veto stems (substring): teacher, lecturer, work, service/job, employee, labourer,
#: salary; not, is-not, finished, stopped, former, studied (past).
_TA_VETO_STEMS = (
    'ஆசிரிய', 'விரிவுரையாள', 'வேலை', 'பணி', 'ஊழிய', 'தொழிலாள', 'சம்பள',
    'இல்லை', 'அல்ல', 'முடி', 'நிறுத்த', 'முன்னாள்', 'படித்த',
)


def _whole_word_pattern(words):
    return re.compile(r'\b(?:' + '|'.join(re.escape(w) for w in words) + r')\b')


_STUDY_RE = _whole_word_pattern(_EN_WORDS + _MS_WORDS)
_VETO_RE = _whole_word_pattern(_WORK_WORDS + _PAST_WORDS)


def _tidy_typed_text(text):
    """NFKC, case-folded, trimmed, inner spaces collapsed. '' for None or a non-string."""
    if not isinstance(text, str):
        return ''
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split())


def says_studying(text):
    """True only when the typed text clearly says the person studies now: a study word (English,
    Malay or a Tamil stem) and no veto (a work word, a negation or a past form). Empty text, None
    or anything unclear reads as not studying (the safe side)."""
    t = _tidy_typed_text(text)
    if not t:
        return False
    if _VETO_RE.search(t) or any(stem in t for stem in _TA_VETO_STEMS):
        return False
    return bool(_STUDY_RE.search(t)) or any(stem in t for stem in _TA_STEMS)
