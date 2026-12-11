"""Check 2 pick 4a: the study-word reader, studying.says_studying, is an ALLOW list (review round 1).
It reads True only for a study sign with every word known and no veto; one unknown word keeps the
ask. Review round 2: a Tamil word matches WHOLE, a number is known only from 1 to 12, and a
qualification word needs a study word. Plain made-up words only; no personal data. The roster
tests are in test_sibling_studying_roster.py."""
import itertools

from django.test import SimpleTestCase

from apps.scholarship.income_engine import studying
from apps.scholarship.income_engine.studying import _tidy_typed_text, _typed_words, says_studying

#: The Tamil True rows of review round 2 (also used by the gluing property tests).
TAMIL_TRUE_TEXTS = (
    'மாணவர்', 'மாணவி', 'மாணவன்', 'படிக்கிறான்', 'கல்லூரி மாணவி', 'பள்ளியில் படிக்கிறாள்',
    'படித்துக்கொண்டிருக்கிறார்', 'படித்துக் கொண்டிருக்கிறார்', 'படித்து வருகிறார்',
    'பல்கலைக்கழக மாணவன்', 'இன்னும் படிக்கிறான்', 'பள்ளி', 'கல்லூரி', 'கல்லூரிப் படிப்பு',
    'student கல்லூரி',
)

TRUE_TEXTS = TAMIL_TRUE_TEXTS + (
    'student', 'Student', 'STUDENT ', 'pelajar', 'masih belajar', 'study', 'studying',
    'still studying', 'studying at college', 'UiTM student', 'pelajar UPM', 'form 5',
    'tingkatan 6', 'sekolah menengah', 'SMK', 'kolej komuniti', 'university', 'full time student',
    'student (no income)', 'student, no income', 'student not working', 'pelajar tidak bekerja',
    'pelajar - tiada pendapatan',
    # earlier rows kept
    '  UNIVERSITY   student ', 'pelajar  universiti', 'masih bersekolah', 'Form 4 student',
    'ＳＴＵＤＥＮＴ', 'form5', 'std 6', 'darjah 4', 'standard 3', 'பல்கலைக்கழகத்தில் பயில்கிறார்',
    'கல்லூரியில் படிக்கிறார்', 'படிக்கின்றான்', 'பள்ளியில்', 'stu​dent',
    'படித்து கொண்டிருக்கிறார்',
    # review round 2: numbers 1 to 12 (full-width digits become ASCII under NFKC)
    'sem 3 student', 'pelajar tahun 2', 'ｆｏｒｍ ５', 'student year 12',
    # review round 2: a qualification beside a study word
    'diploma student', 'pelajar diploma politeknik', 'degree student at university', 'pelajar stpm',
)

#: The review round 1 blocker list: each read True under the old block list.
BLOCKER_TEXTS = (
    'part time student', 'part-time student', 'pelajar sambilan', 'student, grab rider',
    'student + grab', 'student, waiter', 'pelajar, pelayan restoran', 'foodpanda rider student',
    'student shopee seller', 'studying + selling online', 'bas sekolah', 'school bus',
    'van sekolah', 'jaga sekolah', 'school janitor', 'school gardener', 'penyapu sekolah',
    'warden kolej', 'jual makanan sekolah', 'meniaga depan sekolah', 'mengajar di sekolah',
    'teaching at school', 'school principal', 'university researcher', 'hospital universiti',
    'police college', 'x sekolah', 'x belajar', 'tdk sekolah', 'tk sekolah',
    'waiting for university', 'menunggu tawaran universiti',
    'பள்ளி வாகன ஓட்டுநர்', 'பள்ளி பேருந்து ஓட்டுனர்', 'பள்ளி காவலர்', 'கல்லூரி டிரைவர்',
    'பள்ளியில் சுத்தம் செய்பவர்', 'மாணவர், கூலி', 'கடை உதவியாளர் மாணவர்',
    'படிக்கிறான் வியாபாரம் செய்கிறான்', 'பள்ளிவாசல்',
)

#: The review round 2 blocker list: each read True under the "contains a stem" Tamil rule.
TAMIL_JOINED_TEXTS = (
    'பள்ளித்தலைமையாசிரியர்', 'கல்லூரிப்பேராசிரியர்', 'பல்கலைக்கழகப்பேராசிரியர்', 'கல்லூரிஎழுத்தர்',
    'பள்ளிப்பேருந்து', 'கல்லூரிவேன்', 'மாணவனல்ல', 'மாணவரல்ல', 'படிக்கிறதில்ல', 'மாணவனில்ல',
    'driverபள்ளி', 'பள்ளிdriver', 'riderமாணவன்', 'பள்ளியில் வகுப்பெடுக்கிறார்',
)

#: Review round 2 Tamil rows that must read False (with the Tamil rows of BLOCKER_TEXTS).
TAMIL_FALSE_TEXTS = (
    'படிக்கவில்லை', 'படித்தவர்', 'படித்துவிட்டார்', 'படிப்பு முடிந்தது', 'பள்ளி ஆசிரியர்',
    'பள்ளிவாசல்', 'பள்ளி வாகன ஓட்டுநர்', 'பள்ளி பேருந்து ஓட்டுனர்', 'பள்ளி காவலர்',
    'கல்லூரி டிரைவர்', 'மாணவர், கூலி', 'கடை உதவியாளர் மாணவர்', 'படிக்கிறான் வியாபாரம் செய்கிறான்',
    '5 ஆம் வகுப்பு', 'வகுப்பு', 'இன்னும்', 'மாணவ', 'படிக்கி', 'பள்ளிக்கு வேலைக்கு செல்கிறான்',
    'படித்து', 'படித்துக் வருகிறார்', 'பள்ளி ௫',
)

#: Review round 2: a number is known only as ASCII digits from 1 to 12 (a year = finished study).
NUMBER_FALSE_TEXTS = (
    'school 2015-2020', 'uitm student 2019-2023', 'pelajar spm 2019', 'form 5 2024',
    'grade 41 sekolah', 'student 2019', 'school 13', 'student 0', 'student 007',
    'student ٥', 'student ௫',
)

#: Review round 2: a qualification word needs a study word; a place or a level is not enough.
QUALIFICATION_FALSE_TEXTS = (
    'degree university', 'diploma politeknik', 'ijazah universiti', 'spm sekolah',
    'diploma kolej komuniti', 'form 5 spm',
)

FALSE_TEXTS = (
    '', '   ', None, 5, ['student'], {'a': 1}, 'studio', 'unicorn', 'diploma', 'spm',
    'school teacher', 'lecturer at university', 'kerani kolej', 'guru sekolah',
    'college canteen worker', 'finished college', 'tamat belajar', 'bekas pelajar', 'graduated',
    'part-time student, works at a shop', 'not studying', 'tidak belajar',
    'belum bekerja, masih menunggu', 'student nurse', 'form 9', 'form',
    # earlier rows kept
    'studio assistant', 'students union clerk', 'factory', 'other', 'university security guard',
    'university graduate', 'ex-student', 'sudah habis sekolah', 'கல்லூரியில் படித்தவர்',
    'belajar sambil bekerja', 'student and part-time driver', 'கல்லூரி மாணவர், வேலை செய்கிறார்',
    'helping at home', 'UiTM', 'form 0', 'form 7', 'tahun 2',
)

#: A negation stays a veto: only the exact harmless phrases are taken out.
NEGATION_TEXTS = ('not studying', 'no longer a student', 'tidak belajar',
                  'not working, finished school', 'student no income, works at night',
                  'student no', 'student, not', 'pelajar kerja', 'pelajar tidak')

PHRASES = ('no income', 'without income', 'not working', 'not employed', 'tiada pendapatan',
           'tidak bekerja', 'tak bekerja', 'tak kerja', 'tidak kerja', 'belum bekerja',
           'belum kerja', 'full time', 'sepenuh masa')

# The closed Tamil words, spelt out here independently of the module's patterns.
_PERSON = ('ான்', 'ாள்', 'ார்', 'ார்கள்')
_PRESENT = ('ற', 'ன்ற')
_STUDYING = ('படிக்கி', 'படித்துக்கொண்டிருக்கி', 'படித்துவருகி', 'பயில்கி', 'பயிலுகி')
TA_STUDY_WORDS = (
    tuple('மாணவ' + e for e in ('ன்', 'ி', 'ர்', 'ர்கள்', 'ிகள்', 'ியர்', 'னாக', 'ியாக', 'ராக'))
    + tuple(''.join(p) for p in itertools.product(_STUDYING, _PRESENT, _PERSON))
    + ('படிக்கும்', 'பயிலும்', 'படிப்பு'))
TA_PLACE_WORDS = (
    tuple(b + s for b in ('பள்ளி', 'கல்லூரி', 'பல்கலைக்கழக') for s in ('', 'க்', 'ச்', 'த்', 'ப்'))
    + ('பள்ளியில்', 'பள்ளிக்கூடம்', 'பள்ளிக்கூடத்தில்', 'கல்லூரியில்', 'பல்கலைக்கழகம்',
       'பல்கலைக்கழகத்தில்'))
TA_FILLERS = ('இன்னும்', 'இப்போது', 'இப்பொழுது', 'தற்போது', 'முழுநேர')
GLUES = ('கடை', 'வேன்', 'driver', '5')


class TestRequiredRows(SimpleTestCase):
    def _all(self, texts, want):
        for text in texts:
            with self.subTest(text=text):
                self.assertIs(says_studying(text), want)

    def test_true_rows(self):
        self._all(TRUE_TEXTS, True)

    def test_blocker_rows_read_false(self):
        self._all(BLOCKER_TEXTS, False)

    def test_tamil_joined_words_read_false(self):
        self._all(TAMIL_JOINED_TEXTS, False)

    def test_tamil_false_rows(self):
        self._all(TAMIL_FALSE_TEXTS, False)

    def test_a_number_outside_1_to_12_reads_false(self):
        self._all(NUMBER_FALSE_TEXTS, False)

    def test_a_qualification_without_a_study_word_reads_false(self):
        self._all(QUALIFICATION_FALSE_TEXTS, False)

    def test_false_rows(self):
        self._all(FALSE_TEXTS, False)

    def test_negations_still_veto_beside_the_phrases(self):
        self._all(NEGATION_TEXTS, False)

    def test_each_harmless_phrase_alone_is_false(self):
        # Lead's call: a phrase only counts beside a study sign; alone it never drops the ask.
        self.assertEqual(len(PHRASES), len(studying._HARMLESS_PHRASES))
        for text in PHRASES:
            with self.subTest(text=text):
                self.assertFalse(says_studying(text))
                self.assertFalse(says_studying(text.upper() + '.'))

    def test_each_harmless_phrase_beside_a_study_word_is_true(self):
        for text in PHRASES:
            with self.subTest(text=text):
                self.assertTrue(says_studying(f'student {text}'))
                self.assertTrue(says_studying(f'{text}, pelajar'))

    def test_one_unknown_word_turns_every_true_row_false(self):
        for text in TRUE_TEXTS:
            with self.subTest(text=text):
                self.assertFalse(says_studying(f'{text} xyzzy'))
                self.assertFalse(says_studying(f'xyzzy {text}'))

    def test_one_unknown_tamil_word_turns_a_tamil_row_false(self):
        for text in ('மாணவர்', 'இன்னும் படிக்கிறான்'):
            with self.subTest(text=text):
                self.assertFalse(says_studying(f'{text} வீட்டில்'))       # 'at home'


class TestTamilGluing(SimpleTestCase):
    """Property tests: a Tamil True row turns False when anything is glued to one of its words or
    when the separate word 'shop' is added."""

    def test_a_glue_on_any_one_word_reads_false(self):
        for text in TAMIL_TRUE_TEXTS:
            words = text.split()
            for i, glue in itertools.product(range(len(words)), GLUES):
                for glued in (glue + words[i], words[i] + glue):
                    changed = ' '.join(words[:i] + [glued] + words[i + 1:])
                    with self.subTest(text=changed):
                        self.assertFalse(says_studying(changed))

    def test_the_separate_word_shop_reads_false(self):
        for text in TAMIL_TRUE_TEXTS:
            for changed in (f'{text} கடை', f'கடை {text}'):
                with self.subTest(text=changed):
                    self.assertFalse(says_studying(changed))


class TestTheLists(SimpleTestCase):
    def test_every_study_and_place_word_alone_is_true(self):
        for word in sorted(studying._STUDY_WORDS | studying._PLACE_WORDS):
            with self.subTest(word=word):
                self.assertTrue(says_studying(word))

    def test_a_known_word_that_is_no_study_sign_is_false_alone(self):
        no_sign = (studying._LEVEL_WORDS | studying._QUALIFICATION_WORDS
                   | studying._FILLER_WORDS | studying._INSTITUTION_WORDS)
        for word in sorted(no_sign):
            with self.subTest(word=word):
                self.assertFalse(says_studying(word))
                self.assertTrue(says_studying(f'{word} student'))

    def test_a_qualification_needs_a_study_word_not_a_place_or_a_level(self):
        for word in sorted(studying._QUALIFICATION_WORDS):
            with self.subTest(word=word):
                self.assertFalse(says_studying(f'{word} sekolah'))
                self.assertFalse(says_studying(f'form 5 {word}'))
                self.assertFalse(says_studying(f'{word} கல்லூரி'))
                self.assertTrue(says_studying(f'pelajar {word}'))
                self.assertTrue(says_studying(f'{word} மாணவர்'))

    def test_a_level_needs_a_number_from_1_to_6(self):
        for level in sorted(studying._LEVEL_SIGN_WORDS):
            for n in range(0, 10):
                with self.subTest(level=level, n=n):
                    self.assertEqual(says_studying(f'{level} {n}'), 1 <= n <= 6)
                    self.assertEqual(says_studying(f'{level}{n}'), 1 <= n <= 6)

    def test_a_number_is_known_from_1_to_12_only(self):
        for n in range(0, 40):
            with self.subTest(n=n):
                self.assertEqual(says_studying(f'student {n}'), 1 <= n <= 12)
        for text in ('student 01', 'student 012', 'student 2019', 'student 100'):
            with self.subTest(text=text):
                self.assertFalse(says_studying(text))

    def test_no_word_sits_in_an_allow_list_and_the_veto_list(self):
        self.assertFalse(studying._KNOWN_WORDS & studying._VETO_WORDS)
        for word in TA_STUDY_WORDS + TA_PLACE_WORDS + TA_FILLERS:
            for veto in studying._TA_VETO_STEMS:
                with self.subTest(word=word, veto=veto):
                    self.assertNotIn(veto, word)

    def test_every_tamil_veto_stem_beats_a_study_word(self):
        for stem in studying._TA_VETO_STEMS:
            with self.subTest(stem=stem):
                self.assertFalse(says_studying(f'மாணவன் {stem}'))
                self.assertFalse(says_studying(f'மாணவன்{stem}'))

    def test_every_closed_tamil_word_reads_true_alone(self):
        for word in TA_STUDY_WORDS:
            with self.subTest(study=word):
                self.assertTrue(studying._TA_STUDY_RE.fullmatch(word))
                self.assertIsNone(studying._TA_PLACE_RE.fullmatch(word))
                self.assertTrue(says_studying(word))
        for word in TA_PLACE_WORDS:
            with self.subTest(place=word):
                self.assertTrue(studying._TA_PLACE_RE.fullmatch(word))
                self.assertIsNone(studying._TA_STUDY_RE.fullmatch(word))
                self.assertTrue(says_studying(word))

    def test_the_fillers_are_exact_and_no_sign(self):
        self.assertEqual(studying._TA_FILLER_WORDS, frozenset(TA_FILLERS))
        for word in TA_FILLERS:
            with self.subTest(filler=word):
                self.assertFalse(says_studying(word))
                self.assertTrue(says_studying(f'{word} மாணவர்'))
                self.assertFalse(says_studying(f'{word}மாணவர்'))
        # The filler stems of round 1 are gone: 'class', 'year', 'form', the ordinal marker.
        for text in ('வகுப்பு மாணவர்', 'ஆண்டு மாணவர்', 'படிவம் மாணவர்', '5ஆம் மாணவர்'):
            with self.subTest(text=text):
                self.assertFalse(says_studying(text))


class TestTamilJoins(SimpleTestCase):
    def test_the_two_word_spellings_join_into_a_closed_word(self):
        for text, joined in (('படித்துக் கொண்டிருக்கிறார்', 'படித்துக்கொண்டிருக்கிறார்'),
                             ('படித்து கொண்டிருக்கிறார்', 'படித்துக்கொண்டிருக்கிறார்'),
                             ('படித்து வருகிறார்', 'படித்துவருகிறார்'),
                             ('படித்து வருகின்றனர்', None)):
            with self.subTest(text=text):
                words = _typed_words(text)
                if joined is None:
                    self.assertEqual(words, text.split())
                    self.assertFalse(says_studying(text))
                else:
                    self.assertEqual(words, [joined])
                    self.assertTrue(studying._TA_STUDY_RE.fullmatch(joined))

    def test_a_join_never_makes_another_word(self):
        for text in ('படித்துக் வருகிறார்', 'படித்து கொண்டிருந்தார்', 'படித்து வேலை',
                     'படித்து', 'படித்துக்', 'படித்து மாணவர்'):
            with self.subTest(text=text):
                self.assertEqual(_typed_words(text), text.split())
                self.assertFalse(says_studying(text))


class TestTamilAtCodePointLevel(SimpleTestCase):
    """The Tamil words in the module comments, code point by code point (Tamil spelling varies)."""

    def test_study_words(self):
        for word in ('மாணவன்', 'மாணவி', 'மாணவர்', 'மாணவர்கள்', 'மாணவிகள்', 'மாணவியர்',
                     'மாணவனாக', 'மாணவியாக', 'மாணவராக', 'படிக்கிறான்', 'படிக்கின்றார்',
                     'பயில்கிறார்', 'பயிலும்', 'பயிலுகிறார்', 'படிக்கும்', 'படிப்பு'):
            with self.subTest(word=word):
                self.assertIn(word, TA_STUDY_WORDS)
                self.assertTrue(says_studying(word))

    def test_place_words(self):
        for word in ('பள்ளிக்', 'கல்லூரிப்', 'பல்கலைக்கழகத்', 'பள்ளிக்கூடம்', 'பல்கலைக்கழகம்'):
            with self.subTest(word=word):
                self.assertIn(word, TA_PLACE_WORDS)
                self.assertTrue(says_studying(word))
        self.assertFalse(says_studying('பள்ளிக்கு'))                     # 'to school'

    def test_the_negative_suffix_is_written_with_the_vowel_sign(self):
        self.assertIn('ல்லை', 'படிக்கவில்லை')
        self.assertNotIn('இல்லை', 'படிக்கவில்லை')        # why the old stem never matched
        self.assertFalse(says_studying('கல்லூரியில் படிக்கவில்லை'))

    def test_the_joined_teacher_spelling_is_a_veto(self):
        for word in ('பேராசிரியர்', 'தலைமையாசிரியர்'):
            with self.subTest(word=word):
                self.assertIn('ாசிரிய', word)
                self.assertNotIn('ஆசிரிய', word)       # why the round 1 veto missed it
                self.assertFalse(says_studying(f'கல்லூரி {word}'))

    def test_no_veto_matches_inside_college(self):
        for veto in studying._TA_VETO_STEMS:
            with self.subTest(veto=veto):
                self.assertNotIn(veto, 'கல்லூரி')
                self.assertNotIn(veto, 'கல்லூரியில்')

    def test_veto_stems(self):
        for stem, word in (('ஓட்டு', 'ஓட்டுநர்'), ('ஓட்டு', 'ஓட்டுனர்'), ('படித்தவ', 'படித்தவர்'),
                           ('விட்ட', 'படித்துவிட்டார்'), ('பள்ளிவாச', 'பள்ளிவாசல்'),
                           ('காவல', 'காவலர்'), ('சுத்த', 'சுத்தம்')):
            with self.subTest(word=word):
                self.assertIn(stem, word)
                self.assertFalse(says_studying(f'மாணவர் {word}'))

    def test_continuous_is_not_a_past_form(self):
        for past in ('படித்தவ', 'படித்தார்', 'படித்தான்', 'படித்தாள்'):
            with self.subTest(past=past):
                self.assertNotIn(past, 'படித்துக்கொண்டிருக்கிறார்')

    def test_tidy_keeps_a_tamil_word_whole(self):
        for word in ('மாணவர்', 'படிக்கிறாள்', 'பல்கலைக்கழக'):
            with self.subTest(word=word):
                self.assertEqual(_tidy_typed_text(f' {word}, '), word)

    def test_tidy_drops_zero_width_and_punctuation(self):
        self.assertEqual(_tidy_typed_text('Stu‌dent﻿ (No-Income)!'), 'student no income')
