"""Check 2 pick 4a: the study-word reader, studying.says_studying, is an ALLOW list (review round 1).
It reads True only for a study sign with every word known and no veto; one unknown word keeps the
ask. Plain made-up words only; no personal data. The roster tests are in
test_sibling_studying_roster.py."""
from django.test import SimpleTestCase

from apps.scholarship.income_engine import studying
from apps.scholarship.income_engine.studying import _tidy_typed_text, says_studying

TRUE_TEXTS = (
    'student', 'Student', 'STUDENT ', 'pelajar', 'masih belajar', 'study', 'studying',
    'still studying', 'studying at college', 'UiTM student', 'pelajar UPM', 'form 5',
    'tingkatan 6', 'sekolah menengah', 'SMK', 'kolej komuniti', 'university', 'full time student',
    'student (no income)', 'student, no income', 'student not working', 'pelajar tidak bekerja',
    'pelajar - tiada pendapatan',
    'மாணவர்', 'மாணவி', 'படிக்கிறான்', 'கல்லூரி மாணவி', 'பள்ளியில் படிக்கிறாள்',
    'படித்துக்கொண்டிருக்கிறார்', 'படித்து வருகிறார்', 'பல்கலைக்கழக மாணவன்', 'இன்னும் படிக்கிறான்',
    # earlier rows kept
    '  UNIVERSITY   student ', 'pelajar  universiti', 'masih bersekolah', 'Form 4 student',
    'ＳＴＵＤＥＮＴ', 'form5', 'std 6', 'darjah 4', 'standard 3', 'பல்கலைக்கழகத்தில் பயில்கிறார்',
    'கல்லூரியில் படிக்கிறார்', 'படிக்கின்றான்', 'பள்ளியில்', 'படித்துக் கொண்டிருக்கிறார்',
    'stu​dent',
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

FALSE_TEXTS = (
    '', '   ', None, 5, ['student'], {'a': 1}, 'studio', 'unicorn', 'diploma', 'spm',
    'school teacher', 'lecturer at university', 'kerani kolej', 'guru sekolah',
    'college canteen worker', 'finished college', 'tamat belajar', 'bekas pelajar', 'graduated',
    'part-time student, works at a shop', 'not studying', 'tidak belajar',
    'belum bekerja, masih menunggu', 'படிக்கவில்லை', 'படித்தவர்', 'படித்துவிட்டார்',
    'படிப்பு முடிந்தது', 'பள்ளி ஆசிரியர்', 'student nurse', 'form 9', 'form',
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


class TestRequiredRows(SimpleTestCase):
    def test_true_rows(self):
        for text in TRUE_TEXTS:
            with self.subTest(text=text):
                self.assertTrue(says_studying(text))

    def test_blocker_rows_read_false(self):
        for text in BLOCKER_TEXTS:
            with self.subTest(text=text):
                self.assertFalse(says_studying(text))

    def test_false_rows(self):
        for text in FALSE_TEXTS:
            with self.subTest(text=text):
                self.assertFalse(says_studying(text))

    def test_negations_still_veto_beside_the_phrases(self):
        for text in NEGATION_TEXTS:
            with self.subTest(text=text):
                self.assertFalse(says_studying(text))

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

    def test_a_level_needs_a_number_from_1_to_6(self):
        for level in sorted(studying._LEVEL_SIGN_WORDS):
            for n in range(0, 10):
                with self.subTest(level=level, n=n):
                    self.assertEqual(says_studying(f'{level} {n}'), 1 <= n <= 6)
                    self.assertEqual(says_studying(f'{level}{n}'), 1 <= n <= 6)

    def test_no_word_sits_in_an_allow_list_and_the_veto_list(self):
        self.assertFalse(studying._KNOWN_WORDS & studying._VETO_WORDS)
        for stem in studying._TA_STUDY_STEMS + studying._TA_FILLER_STEMS:
            for veto in studying._TA_VETO_STEMS:
                with self.subTest(stem=stem, veto=veto):
                    self.assertNotIn(veto, stem)

    def test_every_veto_word_beats_a_study_word(self):
        for word in sorted(studying._VETO_WORDS):
            with self.subTest(word=word):
                self.assertFalse(says_studying(f'student {word}'))
                self.assertFalse(says_studying(f'{word} sekolah'))

    def test_every_tamil_veto_stem_beats_a_study_stem(self):
        for stem in studying._TA_VETO_STEMS:
            with self.subTest(stem=stem):
                self.assertFalse(says_studying(f'மாணவன் {stem}'))
                self.assertFalse(says_studying(f'மாணவன்{stem}'))

    def test_every_tamil_study_stem_reads_true_and_filler_alone_false(self):
        for stem in studying._TA_STUDY_STEMS:
            with self.subTest(stem=stem):
                self.assertTrue(says_studying(stem))
        for stem in studying._TA_FILLER_STEMS:
            with self.subTest(filler=stem):
                self.assertFalse(says_studying(stem))
                self.assertTrue(says_studying(f'{stem} மாணவர்'))


class TestTamilAtCodePointLevel(SimpleTestCase):
    """Each Tamil stem really matches the words in the module comments, code point by code
    point (Tamil spelling varies)."""

    def test_study_stems(self):
        pairs = (('மாணவ', ('மாணவன்', 'மாணவி', 'மாணவர்')),
                 ('படிக்கி', ('படிக்கிறான்', 'படிக்கின்றார்')),
                 ('பயில', ('பயில்கிறார்', 'பயிலும்', 'பயிலுகிறார்')),
                 ('படித்துக்கொண்டிரு', ('படித்துக்கொண்டிருக்கிறார்',)),
                 ('பல்கலை', ('பல்கலைக்கழகம்',)))
        for stem, words in pairs:
            for word in words:
                with self.subTest(stem=stem, word=word):
                    self.assertIn(stem, word)
                    self.assertTrue(says_studying(word))

    def test_filler_stems(self):
        for stem, word in (('இப்ப', 'இப்போது'), ('இப்ப', 'இப்பொழுது'), ('தற்போ', 'தற்போது')):
            with self.subTest(word=word):
                self.assertTrue(word.startswith(stem))
                self.assertTrue(says_studying(f'{word} மாணவர்'))

    def test_the_negative_suffix_is_written_with_the_vowel_sign(self):
        self.assertIn('ல்லை', 'படிக்கவில்லை')
        self.assertNotIn('இல்லை', 'படிக்கவில்லை')        # why the old stem never matched
        self.assertFalse(says_studying('கல்லூரியில் படிக்கவில்லை'))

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
