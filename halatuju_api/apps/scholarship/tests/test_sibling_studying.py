"""Check 2 pick 4a: a brother or sister on 'other' whose typed text says they study is not chased
for a salary slip, decided per sibling. Plain made-up words only; no personal data."""
import itertools
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.income_engine import household_size_accounted, household_status_gaps
from apps.scholarship.income_engine import studying
from apps.scholarship.income_engine.gaps import check2_member_occupation, member_income_status
from apps.scholarship.income_engine.informal import (
    informal_income_context, informal_income_members, member_is_informal,
)
from apps.scholarship.income_engine.studying import says_studying
from apps.scholarship.tests.test_check2_queries import _Base
from apps.scholarship.tests.test_income_engine import _app


def _sib(role, occ, text=None):
    entry = {'role': role, 'occupation': occ}
    if text is not None:
        entry['occupation_other'] = text
    return entry


def _roster(others, *, father='retired', mother='homemaker', size=4, school=0, tertiary=0):
    app = _app([], household_size=size)
    app.income_route = 'salary'
    app.father_occupation = father
    app.mother_occupation = mother
    app.other_family_members = others
    app.siblings_in_school = school
    app.siblings_in_tertiary = tertiary
    return app


def _old_gaps(app):
    """ORACLE: a copy of household_status_gaps as it stood before pick 4a (request #864 included).
    It never reads the typed text."""
    from apps.scholarship.family import NON_EARNING, _roster_occupations
    gaps = []
    for member in ('father', 'mother'):
        st = member_income_status(app, member)
        if st == 'need_proof':
            gaps.append({'member': member, 'need': 'proof'})
        elif st == 'need_status':
            gaps.append({'member': member, 'need': 'status'})
    seen = set()
    for m in (app.other_family_members or []):
        rel = m.get('role', '')
        if rel in ('guardian', 'brother', 'sister') and rel not in seen:
            seen.add(rel)
            occs = _roster_occupations(app, rel) or []
            skip = (rel in ('brother', 'sister') and 'other' in occs
                    and all(o == 'other' or o in NON_EARNING for o in occs)
                    and ((app.siblings_in_school or 0) > 0 or (app.siblings_in_tertiary or 0) > 0))
            if not skip and member_income_status(app, rel) == 'need_proof':
                gaps.append({'member': rel, 'need': 'proof'})
    return gaps


def _proof_roles(gaps):
    return {g['member'] for g in gaps if g['need'] == 'proof'}


class TestEachStudyWord(SimpleTestCase):
    def test_every_english_word(self):
        for word in studying._EN_WORDS:
            with self.subTest(word=word):
                self.assertTrue(says_studying(word))

    def test_every_malay_word(self):
        for word in studying._MS_WORDS:
            with self.subTest(word=word):
                self.assertTrue(says_studying(word))

    def test_every_tamil_stem(self):
        for stem in studying._TA_STEMS:
            with self.subTest(stem=stem):
                self.assertTrue(says_studying(stem))

    def test_every_veto_word_beats_a_study_word(self):
        for word in studying._WORK_WORDS + studying._PAST_WORDS:
            with self.subTest(word=word):
                self.assertFalse(says_studying(f'student {word}'))

    def test_every_tamil_veto_stem_beats_a_study_stem(self):
        for stem in studying._TA_VETO_STEMS:
            with self.subTest(stem=stem):
                self.assertFalse(says_studying(f'மாணவன் {stem}'))


class TestSaysStudying(SimpleTestCase):
    def test_plain_answers(self):
        cases = {
            'Student': True, '  UNIVERSITY   student ': True, 'pelajar  universiti': True,
            'Studying at college': True, 'masih bersekolah': True, 'Form 4 student': True,
            'ＳＴＵＤＥＮＴ': True,                        # full-width letters, NFKC folds them
            'studio assistant': False, 'studio': False, 'students union clerk': False,
            '': False, '   ': False, None: False, 42: False, 'factory': False, 'other': False,
        }
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(says_studying(text), want)

    def test_job_beside_a_place_is_not_studying(self):
        for text in ('school teacher', 'lecturer at university', 'kerani kolej', 'guru sekolah',
                     'college canteen worker', 'university security guard', 'பள்ளி ஆசிரியர்'):
            with self.subTest(text=text):
                self.assertFalse(says_studying(text))

    def test_negation_or_past_is_not_studying(self):
        for text in ('not studying', 'finished college', 'tamat belajar', 'bekas pelajar',
                     'graduated', 'university graduate', 'ex-student', 'sudah habis sekolah',
                     'tidak belajar', 'படிப்பு முடிந்தது', 'கல்லூரியில் படித்தவர்'):
            with self.subTest(text=text):
                self.assertFalse(says_studying(text))

    def test_works_and_studies_is_not_studying(self):
        for text in ('part-time student, works at a shop', 'belajar sambil bekerja',
                     'student and part-time driver', 'கல்லூரி மாணவர், வேலை செய்கிறார்'):
            with self.subTest(text=text):
                self.assertFalse(says_studying(text))

    def test_tamil_stems_inside_inflected_words(self):
        for text in ('மாணவன்', 'மாணவி', 'மாணவர்', 'கல்லூரியில் படிக்கிறார்', 'படிக்கின்றான்',
                     'பல்கலைக்கழகத்தில் பயில்கிறார்', 'பள்ளியில்'):
            with self.subTest(text=text):
                self.assertTrue(says_studying(text))


class TestSiblingChase(SimpleTestCase):
    def test_two_siblings_studying_one_first_or_second_working_one_still_asked(self):
        student, worker = _sib('brother', 'other', 'student'), _sib('brother', 'factory')
        for others in ([student, worker], [worker, student]):
            with self.subTest(order=[m['occupation'] for m in others]):
                app = _roster(others)
                self.assertIn('brother', _proof_roles(household_status_gaps(app)))
                self.assertEqual(check2_member_occupation(app, 'brother'), 'factory')
                self.assertFalse(member_is_informal(app, 'brother'))

    def test_studying_first_informal_second_gets_the_informal_kind(self):
        student, fisher = _sib('sister', 'other', 'pelajar'), _sib('sister', 'fisherman')
        for others in ([student, fisher], [fisher, student]):
            with self.subTest(order=[m['occupation'] for m in others]):
                app = _roster(others)
                self.assertTrue(member_is_informal(app, 'sister'))
                self.assertEqual(informal_income_members(app), ['sister'])
                self.assertEqual(informal_income_context(app)['jobs'], 'Fisherman')

    def test_three_siblings(self):
        app = _roster([_sib('brother', 'other', 'student'), _sib('brother', 'other', 'kolej'),
                       _sib('brother', 'factory')])
        self.assertIn('brother', _proof_roles(household_status_gaps(app)))
        app = _roster([_sib('brother', 'other', 'student'), _sib('brother', 'other', 'மாணவன்'),
                       _sib('brother', 'unemployed')])
        self.assertNotIn('brother', _proof_roles(household_status_gaps(app)))

    def test_all_siblings_studying_no_ask_and_the_tick_reads_right(self):
        others = [_sib('brother', 'other', 'student'), _sib('sister', 'other', 'universiti')]
        app = _roster(others, size=5)       # student + 2 parents + 2 siblings listed
        self.assertTrue(_old_gaps(app))     # before pick 4a both were chased
        self.assertEqual(household_status_gaps(app), [])
        self.assertTrue(household_size_accounted(app)['accounted'])
        self.assertEqual(check2_member_occupation(app, 'brother'), '')
        self.assertFalse(member_is_informal(app, 'brother'))

    def test_other_with_empty_text_keeps_864_unchanged(self):
        for text in (None, '', '  ', 'helping at home'):
            for school, want_ask in ((0, True), (1, False)):
                with self.subTest(text=text, school=school):
                    app = _roster([_sib('sister', 'other', text)], school=school)
                    gaps = household_status_gaps(app)
                    self.assertEqual('sister' in _proof_roles(gaps), want_ask)
                    self.assertEqual(gaps, _old_gaps(app))

    def test_guardian_with_student_text_is_still_asked(self):
        app = _roster([_sib('guardian', 'other', 'student')])
        self.assertIn('guardian', _proof_roles(household_status_gaps(app)))

    def test_parent_is_unchanged(self):
        app = _roster([], father='other')
        app.father_occupation_other = 'student'
        self.assertIn('father', _proof_roles(household_status_gaps(app)))
        self.assertEqual(household_status_gaps(app), _old_gaps(app))

    def test_a_real_job_code_is_never_read_as_studying(self):
        app = _roster([_sib('brother', 'factory', 'student')])
        self.assertIn('brother', _proof_roles(household_status_gaps(app)))

    def test_only_removes_an_ask_never_adds_one(self):
        pool = [('other', 'student'), ('other', ''), ('other', 'school teacher'), ('factory', None),
                ('fisherman', None), ('unemployed', None), ('', None)]
        checked = removed = 0
        for n in (1, 2, 3):
            for combo in itertools.product(pool, repeat=n):
                for rel, school in (('brother', 0), ('brother', 1), ('guardian', 0)):
                    others = [_sib(rel, occ, text) for occ, text in combo]
                    app = _roster(others, school=school)
                    old, new = _old_gaps(app), household_status_gaps(app)
                    self.assertLessEqual(_proof_roles(new), _proof_roles(old), (combo, rel, school))
                    if not any(occ == 'other' and text == 'student' for occ, text in combo) \
                            or rel == 'guardian':
                        self.assertEqual(new, old, (combo, rel, school))
                    checked += 1
                    removed += new != old
        self.assertEqual(checked, 3 * (7 + 49 + 343))
        self.assertGreater(removed, 0)      # the table really exercises a removal
        # Today's first-entry limit is untouched: an unemployed first sibling still hides the next.
        self.assertEqual(household_status_gaps(_roster([_sib('brother', 'unemployed'),
                                                        _sib('brother', 'factory')])), [])


class TestCheck2AsksForSiblings(_Base):
    """End to end through the Check 2 sync (the base father is satisfied; no siblings counted)."""

    def _sync(self, others):
        self.app.resolution_items.all().delete()
        self.app.other_family_members = others
        self.app.save()
        sync_check2_queries(self.app)
        return self._codes()

    def test_studying_sibling_alone_is_not_asked(self):
        self.assertIn('sister_income_proof_missing', self._sync([_sib('sister', 'other', '')]))
        self.assertNotIn('sister_income_proof_missing',
                         self._sync([_sib('sister', 'other', 'college student')]))

    def test_working_sibling_beside_a_studying_one_gets_the_proof_ask_in_either_order(self):
        student, worker = _sib('brother', 'other', 'student'), _sib('brother', 'factory')
        for others in ([student, worker], [worker, student]):
            with self.subTest(order=[m['occupation'] for m in others]):
                codes = self._sync(others)
                self.assertIn('brother_income_proof_missing', codes)
                self.assertNotIn('informal_income_detail', codes)

    def test_informal_sibling_beside_a_studying_one_gets_the_ask_first_clarify(self):
        codes = self._sync([_sib('brother', 'other', 'pelajar'), _sib('brother', 'fisherman')])
        self.assertNotIn('brother_income_proof_missing', codes)
        item = self.app.resolution_items.get(code='informal_income_detail')
        self.assertEqual((item.params.get('members'), item.params.get('jobs')),
                         (['brother'], 'Fisherman'))
