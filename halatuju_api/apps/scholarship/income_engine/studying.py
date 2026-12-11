"""Does the typed 'other' occupation text say the person studies? (Check 2 pick 4a.)

The profession list has no 'student' code, so a brother or sister who studies lands on 'other'
and the student types what they do: "student", "pelajar", "kolej", the Tamil word, and so on.
Check 2 reads that text so it does not chase a studying sibling for a salary slip.

Pure and deterministic: no model call, no database. SAFE SIDE throughout: when in doubt the
answer is "not studying", because "not studying" only keeps today's ask.

It is an ALLOW list: a list of job words to block can never be complete, so the text must be
made ONLY of words we know. It reads True only when, after tidying, the text holds a study sign
(a study word, a place of study, or a school level followed by a number 1 to 6), no veto word,
and EVERY word is known. One unknown word ("rider", "gardener", "police") gives False. A few
harmless phrases ("no income", "not working", "full time") are taken out first, so "student (no
income)" reads True; they never make a study sign, so alone they read False.

Latin words (English and Malay) are known when they are a study, place, level, filler or
institution word; a number made of the ASCII digits 0-9 with a value from 1 to 12 (no leading
zero, so "2019", "13", "0" and "007" are unknown: a past year means finished study); or a
qualification word ("diploma", "spm", ...) but only when the text also holds a STUDY word
("diploma student" is True, "diploma politeknik" is False).

Tamil words (review round 2) match WHOLE: every word holding a Tamil-script character must
fullmatch one of the closed study or place patterns below, or be one of five exact filler words.
Nothing matches by "contains" or "starts with", so a joined word ("பள்ளித்தலைமையாசிரியர்") or a
word mixing Tamil with Latin letters or digits ("driverபள்ளி", "பள்ளி5") is unknown and gives
False. The two-word spellings of "is studying" are joined first, and only when the joined word is
one of the closed study words. Tamil veto stems are a second line of defence: any one anywhere in
the text gives False.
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
#: Known only beside a study word (review round 2): "degree university" is not enough.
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
#: A known number: ASCII digits only, 1 to 12, no leading zero (a year such as 2019 is unknown).
_KNOWN_NUMBER_RE = re.compile('[1-9]|1[0-2]')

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

# ── Tamil words, matched WHOLE (re.fullmatch on the whole word) ──────────────────────────────
# Each pattern is an alternation of whole strings; no character classes (a consonant with its
# pulli is two code points).
#: Person endings: -aan (he), -aal (she), -aar (polite), -aargal (they).
_TA_PERSON = '(?:ான்|ாள்|ார்|ார்கள்)'
#: Present-tense marker after -ki: -kiR- (padikkiRaan) or -kinR- (padikkinRaan).
_TA_PRESENT = '(?:ற|ன்ற)'
#: Tamil STUDY words; each is a study sign.
_TA_STUDY_RE = re.compile('(?:' + '|'.join((
    # student: maanavan (he), maanavi (she), maanavar (polite), maanavargal and maanavigal (they),
    # maanaviyar (they, f), maanavanaaga / maanaviyaaga / maanavaraaga (as a student)
    'மாணவ(?:ன்|ி|ர்|ர்கள்|ிகள்|ியர்|னாக|ியாக|ராக)',
    # is studying: padikki-; padiththukkondirukki- (continuous); padiththuvarugi- (keeps on
    # studying); payilgi- and payilugi- (studies); then the tense marker and a person ending
    '(?:படிக்கி|படித்துக்கொண்டிருக்கி|படித்துவருகி|பயில்கி|பயிலுகி)' + _TA_PRESENT + _TA_PERSON,
    # who studies (padikkum, payilum); studies, the noun (padippu)
    'படிக்கும்', 'பயிலும்', 'படிப்பு',
)) + ')')
#: Tamil PLACE words; each is a study sign.
_TA_PLACE_RE = re.compile('(?:' + '|'.join((
    # school (palli), college (kalloori), university (palkalaikkazhaga, the joining form); each
    # may end in a sandhi consonant: -k, -ch, -th, -p (kalloorip padippu)
    '(?:பள்ளி|கல்லூரி|பல்கலைக்கழக)(?:க்|ச்|த்|ப்)?',
    # at school; school (pallikkoodam); at school (pallikkoodaththil); at college
    'பள்ளியில்', 'பள்ளிக்கூடம்', 'பள்ளிக்கூடத்தில்', 'கல்லூரியில்',
    # university; at university
    'பல்கலைக்கழகம்', 'பல்கலைக்கழகத்தில்',
)) + ')')
#: Tamil FILLER words, exact, never a sign: still, now (ippodhu, ippozhudhu), at present,
#: full-time.
_TA_FILLER_WORDS = frozenset({'இன்னும்', 'இப்போது', 'இப்பொழுது', 'தற்போது', 'முழுநேர'})
#: First words of the two-word spellings of "is studying": padiththu(k) kondirukkiRaar,
#: padiththu varugiRaar. Joined only when the joined word fullmatches _TA_STUDY_RE.
_TA_JOIN_HEADS = frozenset({'படித்துக்', 'படித்து'})
#: Veto stems (substring of the whole text): teacher (and the joined spelling inside
#: peraasiriyar / thalaimaiyaasiriyar), lecturer, work, service, employee, labourer, salary; the
#: negative suffix -illai (written with the vowel SIGN after a consonant, as in padikkavillai),
#: is-not, finished, stopped, former, studied (past: padiththavar, -aar, -aan, -aal), has finished
#: (-vittaar); mosque (pallivaasal); drive (ottunar / ottunar), driver, guard, cooking, shop,
#: trade, daily wage, helper, cleaning (suththam, thuppuravu), sales, part-time.
_TA_VETO_STEMS = (
    'ஆசிரிய', 'ாசிரிய', 'விரிவுரையாள', 'வேலை', 'பணி', 'ஊழிய', 'தொழிலாள', 'சம்பள',
    'ல்லை', 'அல்ல', 'முடி', 'நிறுத்த', 'முன்னாள்',
    'படித்தவ', 'படித்தார்', 'படித்தான்', 'படித்தாள்', 'விட்ட',
    'பள்ளிவாச', 'ஓட்டு', 'டிரைவர்', 'காவல', 'சமையல', 'கடை', 'வியாபார', 'கூலி', 'உதவியாள',
    'சுத்த', 'துப்புரவு', 'விற்பனை', 'பகுதிநேர',
)

_ZERO_WIDTH_RE = re.compile('[​-‍﻿]')
_TAMIL_RE = re.compile('[஀-௿]')
_LEVEL_NUMBER_RE = re.compile('^([a-z]+)([0-9]+)$')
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


def _join_tamil_pairs(tokens):
    """Join a two-word spelling of "is studying" into its one-word form, only when the joined
    word fullmatches a closed study word (so a join never makes any other word)."""
    out, i = [], 0
    while i < len(tokens):
        if tokens[i] in _TA_JOIN_HEADS and i + 1 < len(tokens):
            for joined in (tokens[i] + tokens[i + 1], tokens[i] + 'க்' + tokens[i + 1]):
                if _TA_STUDY_RE.fullmatch(joined):
                    out.append(joined)
                    i += 2
                    break
            else:
                out.append(tokens[i])
                i += 1
        else:
            out.append(tokens[i])
            i += 1
    return out


def _typed_words(tidy):
    """Words of the tidied text, with 'form5' split into 'form', '5' for a level word and the
    two-word Tamil spellings joined."""
    out = []
    for tok in tidy.split():
        m = _LEVEL_NUMBER_RE.match(tok)
        out.extend(m.groups() if m and m.group(1) in _LEVEL_WORDS else (tok,))
    return _join_tamil_pairs(out)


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


def _is_study_word(tok):
    if _TAMIL_RE.search(tok):
        return bool(_TA_STUDY_RE.fullmatch(tok))
    return tok in _STUDY_WORDS


def _is_place_word(tok):
    if _TAMIL_RE.search(tok):
        return bool(_TA_PLACE_RE.fullmatch(tok))
    return tok in _PLACE_WORDS


def _word_known(tok, has_study_word):
    if _TAMIL_RE.search(tok):
        return _is_study_word(tok) or _is_place_word(tok) or tok in _TA_FILLER_WORDS
    if tok in _QUALIFICATION_WORDS:
        return has_study_word
    return tok in _KNOWN_WORDS or bool(_KNOWN_NUMBER_RE.fullmatch(tok))


def _has_study_sign(tokens):
    for i, tok in enumerate(tokens):
        if _is_study_word(tok) or _is_place_word(tok):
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
    has_study_word = any(_is_study_word(tok) for tok in tokens)
    return all(_word_known(tok, has_study_word) for tok in tokens)
