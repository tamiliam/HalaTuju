"""Does the typed 'other' occupation text say the person studies? (Check 2 pick 4a.)

The profession list has no 'student' code, so a brother or sister who studies lands on 'other'
and the student types what they do: "student", "pelajar", "kolej", the Tamil word, and so on.
Check 2 reads that text so it does not chase a studying sibling for a salary slip.

Pure and deterministic: no model call, no database. SAFE SIDE throughout: when in doubt the
answer is "not studying", because "not studying" only keeps today's ask.

It is an ALLOW list (review round 1): a list of job words to block can never be complete, so the
text must be made ONLY of words we know. It reads True only when, after tidying, the text holds
a study sign (a study word, a place of study, or a school level with a number 1 to 6), no veto
word, and EVERY word is known: study, place, level, number, qualification, a short filler, or a
Malaysian institution name. One unknown word ("rider", "gardener", "police") gives False. A few
harmless phrases ("no income", "not working", "full time") are taken out first, so "student (no
income)" reads True; they never make a study sign, so alone they read False.

Tamil words go one by one: a Tamil word must hold a study stem or start with a known filler stem,
and no Tamil veto stem may appear anywhere in the text. Stems match by substring: Tamil vowel
signs and the pulli are combining marks, so the tidy step keeps them inside their word.
"""
from __future__ import annotations

import re
import unicodedata

# ── Latin words (English and Malay), matched as whole tokens ─────────────────────────────────
_STUDY_WORDS = frozenset({
    'student', 'students', 'study', 'studies', 'studying', 'schooling', 'undergraduate',
    'pelajar', 'belajar', 'murid', 'penuntut', 'menuntut', 'mahasiswa', 'mahasiswi', 'bersekolah',
})
_PLACE_WORDS = frozenset({
    'school', 'college', 'university', 'uni', 'polytechnic', 'poly', 'matriculation',
    'sekolah', 'kolej', 'universiti', 'politeknik', 'matrikulasi', 'matrik',
    'smk', 'sk', 'sjkt', 'sjkc', 'smjk', 'mrsm',
})
#: School levels that are a study sign when a number 1 to 6 follows ("form 5", "std 6", "form5").
_LEVEL_SIGN_WORDS = frozenset({'form', 'tingkatan', 'darjah', 'standard', 'std'})
_LEVEL_WORDS = _LEVEL_SIGN_WORDS | {
    'year', 'tahun', 'sem', 'semester', 'kelas', 'class', 'grade'}
_QUALIFICATION_WORDS = frozenset({
    'spm', 'stpm', 'diploma', 'degree', 'ijazah', 'sijil', 'asasi', 'foundation'})
_FILLER_WORDS = frozenset({
    'a', 'an', 'the', 'at', 'in', 'of', 'is', 'still', 'now', 'currently', 'i', 'he', 'she',
    'di', 'masih', 'sedang', 'lagi', 'sekarang', 'kini', 'ipta', 'ipts', 'ipt', 'awam', 'menengah',
    'rendah', 'kebangsaan', 'tinggi', 'komuniti', 'vokasional', 'teknik',
})
#: Malaysian institutions, one token each. Curated and closed: never a field, a town or a name.
_INSTITUTION_WORDS = frozenset({
    'um', 'ukm', 'usm', 'upm', 'utm', 'uitm', 'uum', 'upsi', 'ums', 'unimas', 'uiam', 'iium', 'umt',
    'umpsa', 'ump', 'utem', 'unimap', 'uthm', 'umk', 'usim', 'unisza', 'upnm', 'ipg', 'kktm', 'ikm',
    'ilp', 'ikbn', 'giatmara', 'mmu', 'utar', 'taruc', 'tarumt', 'uniten', 'utp', 'unikl', 'msu',
    'aimst',
})
_KNOWN_WORDS = (_STUDY_WORDS | _PLACE_WORDS | _LEVEL_WORDS | _QUALIFICATION_WORDS
                | _FILLER_WORDS | _INSTITUTION_WORDS)

#: Harmless phrases, taken out (as whole-token runs) BEFORE the veto check, and only these.
_HARMLESS_PHRASES = tuple(tuple(p.split()) for p in (
    'no income', 'without income', 'not working', 'not employed', 'tiada pendapatan',
    'tidak bekerja', 'tak bekerja', 'tak kerja', 'tidak kerja', 'belum bekerja', 'belum kerja',
    'full time', 'sepenuh masa',
))

#: Veto words: work, negation, past, waiting. Any one gives False, even beside a study word. A
#: second line of defence: an unknown word already gives False.
_VETO_WORDS = frozenset({
    # work, English
    'work', 'works', 'worked', 'working', 'worker', 'workers', 'job', 'jobs', 'employed',
    'employee', 'employment', 'staff', 'teacher', 'lecturer', 'tutor', 'professor', 'clerk',
    'cleaner', 'guard', 'security', 'driver', 'cook', 'canteen', 'cafeteria', 'cashier',
    'assistant', 'admin', 'officer', 'manager', 'technician', 'nurse', 'librarian', 'labourer',
    'laborer', 'intern', 'internship', 'trainee', 'salary', 'wage', 'wages', 'income', 'earn',
    'earns', 'earning', 'business', 'freelance', 'freelancer', 'part', 'rider', 'grab',
    'delivery', 'waiter', 'seller', 'sell', 'selling', 'bus', 'van', 'janitor', 'warden', 'teach',
    'teaching', 'principal', 'researcher', 'research', 'hospital', 'apprentice',
    # work, Malay
    'kerja', 'bekerja', 'pekerja', 'kakitangan', 'guru', 'cikgu', 'pensyarah', 'kerani',
    'pengawal', 'pemandu', 'tukang', 'buruh', 'jurujual', 'juruteknik', 'pembantu', 'pegawai',
    'pengurus', 'operator', 'kantin', 'gaji', 'berniaga', 'peniaga', 'pelatih', 'praktikal',
    'sambil', 'sambilan', 'pelayan', 'penghantar', 'jual', 'menjual', 'meniaga', 'niaga', 'bas',
    'jaga', 'mengajar', 'pengetua', 'perantis',
    # negation, past and waiting, English
    'not', 'no', 'never', 'finished', 'completed', 'graduated', 'graduate', 'former', 'formerly',
    'ex', 'previously', 'dropped', 'dropout', 'quit', 'left', 'stopped', 'leaver', 'was',
    'alumni', 'alumnus', 'waiting',
    # negation, past and waiting, Malay (and the short forms x, tk, tdk, xde)
    'tidak', 'tak', 'bukan', 'tiada', 'tamat', 'habis', 'berhenti', 'bekas', 'pernah', 'sudah',
    'dah', 'selesai', 'telah', 'lulus', 'lulusan', 'graduan', 'siswazah', 'tunggu', 'menunggu',
    'x', 'tk', 'tdk', 'xde',
})

# ── Tamil stems ──────────────────────────────────────────────────────────────────────────────
#: Study stems (substring of the word): student (maanavan / maanavi / maanavar); is studying
#: (padikkiraan, padikkindraar; padikkum; padiththukkondirukkiraar, padiththuvarugiraar); studies
#: (padippu); studies (payil: payilgiraar, payilum, payilugiraar); college; university; school.
_TA_STUDY_STEMS = ('மாணவ', 'படிக்கி', 'படிக்கும்', 'படித்துக்கொண்டிரு', 'படித்துவருகிற',
                   'படிப்பு', 'பயில', 'கல்லூரி', 'பல்கலை', 'பள்ளி')
#: Filler stems (the word starts with one, after any digits): still, now (ippodhu, ippozhudhu),
#: at present, class, year, form, ordinal marker (5aam), full-time.
_TA_FILLER_STEMS = ('இன்னும்', 'இப்ப', 'தற்போ', 'வகுப்ப', 'ஆண்டு', 'படிவ', 'ஆம்', 'முழுநேர')
#: Veto stems (substring of the whole text): teacher, lecturer, work, service, employee, labourer,
#: salary; the negative suffix -illai (written with the vowel SIGN after a consonant, as in
#: padikkavillai), is-not, finished, stopped, former, studied (past: padiththavar, -aar, -aan,
#: -aal), has finished (-vittaar); mosque (pallivaasal); drive (ottunar / ottunar), driver,
#: guard, cooking, shop, trade, daily wage, helper, cleaning (suththam, thuppuravu), sales,
#: part-time.
_TA_VETO_STEMS = (
    'ஆசிரிய', 'விரிவுரையாள', 'வேலை', 'பணி', 'ஊழிய', 'தொழிலாள', 'சம்பள',
    'ல்லை', 'அல்ல', 'முடி', 'நிறுத்த', 'முன்னாள்',
    'படித்தவ', 'படித்தார்', 'படித்தான்', 'படித்தாள்', 'விட்ட',
    'பள்ளிவாச', 'ஓட்டு', 'டிரைவர்', 'காவல', 'சமையல', 'கடை', 'வியாபார', 'கூலி', 'உதவியாள',
    'சுத்த', 'துப்புரவு', 'விற்பனை', 'பகுதிநேர',
)
#: Two-word Tamil spellings joined into the one-word forms above, before splitting into words.
_TA_JOINS = (('படித்துக் கொண்டிரு', 'படித்துக்கொண்டிரு'),
             ('படித்து கொண்டிரு', 'படித்துக்கொண்டிரு'),
             ('படித்து வருகிற', 'படித்துவருகிற'))

_ZERO_WIDTH_RE = re.compile('[​-‍﻿]')
_TAMIL_RE = re.compile('[஀-௿]')
_LEVEL_NUMBER_RE = re.compile(r'^([a-z]+)(\d+)$')
_SIGN_NUMBERS = frozenset('123456')


def _tidy_typed_text(text):
    """NFKC, case-folded, zero-width characters removed, every character that is not a letter, a
    combining mark (Tamil vowel signs and pulli stay in their word) or a digit turned into a
    space, spaces collapsed. '' for None or a non-string."""
    if not isinstance(text, str):
        return ''
    t = _ZERO_WIDTH_RE.sub('', unicodedata.normalize('NFKC', text).casefold())
    t = ''.join(ch if unicodedata.category(ch)[0] in 'LM' or unicodedata.category(ch) == 'Nd'
                else ' ' for ch in t)
    return ' '.join(t.split())


def _typed_words(tidy):
    """Words of the tidied text, with 'form5' split into 'form', '5' for a level word."""
    for joined_from, joined_to in _TA_JOINS:
        tidy = tidy.replace(joined_from, joined_to)
    out = []
    for tok in tidy.split():
        m = _LEVEL_NUMBER_RE.match(tok)
        out.extend(m.groups() if m and m.group(1) in _LEVEL_WORDS else (tok,))
    return out


def _drop_harmless_phrases(tokens):
    out, i = [], 0
    while i < len(tokens):
        for phrase in _HARMLESS_PHRASES:
            if tuple(tokens[i:i + len(phrase)]) == phrase:
                i += len(phrase)
                break
        else:
            out.append(tokens[i])
            i += 1
    return out


def _tamil_word_ok(tok):
    if any(stem in tok for stem in _TA_STUDY_STEMS):
        return True
    return tok.lstrip('0123456789').startswith(_TA_FILLER_STEMS)


def _latin_word_ok(tok):
    return tok in _KNOWN_WORDS or tok.isdigit()


def _has_study_sign(tokens):
    for i, tok in enumerate(tokens):
        if tok in _STUDY_WORDS or tok in _PLACE_WORDS:
            return True
        if _TAMIL_RE.search(tok) and any(stem in tok for stem in _TA_STUDY_STEMS):
            return True
        if (tok in _LEVEL_SIGN_WORDS and i + 1 < len(tokens)
                and tokens[i + 1] in _SIGN_NUMBERS):
            return True
    return False


def says_studying(text):
    """True only when the typed text clearly says the person studies now (see the module text):
    a study sign, no veto, and every word known. Empty text, None, a non-string, or any word we
    do not know reads as not studying (the safe side)."""
    tokens = _drop_harmless_phrases(_typed_words(_tidy_typed_text(text)))
    if not tokens:
        return False
    if any(tok in _VETO_WORDS for tok in tokens):
        return False
    if any(stem in tok for tok in tokens for stem in _TA_VETO_STEMS):
        return False
    if not _has_study_sign(tokens):
        return False
    return all(_tamil_word_ok(tok) if _TAMIL_RE.search(tok) else _latin_word_ok(tok)
               for tok in tokens)
