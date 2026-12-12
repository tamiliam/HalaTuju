"""The languages a mentor speaks, as codes and as words (moved out of `mentoring.py` in S6e, moves only:
that file was at the 600-line standard). `mentoring` imports both names back, so nothing else changes."""

_FLUENT = ('conversational', 'fluent')


def languages_of(profile):
    """The en / ms / ta codes this person speaks conversationally or better (the Mentors page rule)."""
    if profile is None:
        return []
    pairs = (('en', profile.english_fluency), ('ms', profile.bm_fluency), ('ta', profile.tamil_fluency))
    return [code for code, level in pairs if level in _FLUENT]


#: Language names in the student's language, for the email (the web words its own).
LANGUAGE_WORDS = {
    'en': {'en': 'English', 'ms': 'Malay', 'ta': 'Tamil'},
    'ms': {'en': 'Bahasa Inggeris', 'ms': 'Bahasa Melayu', 'ta': 'Bahasa Tamil'},
    'ta': {'en': 'ஆங்கிலம்', 'ms': 'மலாய்', 'ta': 'தமிழ்'},
}


def languages_words(codes, other, lang):
    words = [LANGUAGE_WORDS.get(lang, LANGUAGE_WORDS['en'])[c] for c in codes]
    if other:
        words.append(other)
    return ', '.join(words)
