"""Check 2 pick 4a on the roster: a brother or sister on 'other' whose typed text says they study is
set aside, per sibling, by the Check 2 asks only. Each new answer is checked against a copy of
the BASE decision (03461db32) kept here. Plain made-up words only; no personal data."""
import itertools
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.family import INFORMAL_OCC, NON_EARNING, _roster_occupations
from apps.scholarship.income_engine import household_size_accounted, household_status_gaps
from apps.scholarship.income_engine.epf_evidence import employed_epf_members
from apps.scholarship.income_engine.gaps import (
    check2_entries, check2_member_occupation, member_income_status,
)
from apps.scholarship.income_engine.informal import (
    informal_income_context, informal_income_members, member_is_informal,
)
from apps.scholarship.income_engine.occupation import _member_occupation
from apps.scholarship.income_engine.relationships import _MEMBER_ORDER
from apps.scholarship.income_engine.studying import says_studying
from apps.scholarship.tests.test_check2_queries import _Base
from apps.scholarship.tests.test_income_engine import _app, _bill

_EPF = 'apps.scholarship.income_engine.epf_evidence'


def _sib(role, occ, text=None):
    entry = {'role': role, 'occupation': occ}
    if text is not None:
        entry['occupation_other'] = text
    return entry


def _roster(others, *, father='retired', mother='homemaker', size=4, school=0, tertiary=0,
            docs=()):
    app = _app(list(docs), household_size=size)
    app.income_route = 'salary'
    app.father_occupation = father
    app.mother_occupation = mother
    app.other_family_members = others
    app.siblings_in_school = school
    app.siblings_in_tertiary = tertiary
    return app


# ── ORACLES: faithful copies of the BASE (03461db32) reads. They never read the typed text. ───
def _old_gaps(app):
    """household_status_gaps as it stood at the base (request #864 included)."""
    gaps = []
    for member in ('father', 'mother'):
        st = member_income_status(app, member)
        if st == 'need_proof':
            gaps.append({'member': member, 'need': 'proof'})
        elif st == 'need_status':
            gaps.append({'member': member, 'need': 'status'})
    seen = set()
    for m in (getattr(app, 'other_family_members', None) or []):
        if not isinstance(m, dict):
            continue
        role = m.get('role', '')
        if role in ('guardian', 'brother', 'sister') and role not in seen:
            seen.add(role)
            skip = False
            if role in ('brother', 'sister'):
                occs = _roster_occupations(app, role) or []
                skip = ('other' in occs and all(o == 'other' or o in NON_EARNING for o in occs)
                        and ((getattr(app, 'siblings_in_school', None) or 0) > 0
                             or (getattr(app, 'siblings_in_tertiary', None) or 0) > 0))
            if not skip and member_income_status(app, role) == 'need_proof':
                gaps.append({'member': role, 'need': 'proof'})
    return gaps


def _old_is_informal(app, member):
    """member_is_informal as it stood at the base."""
    return _member_occupation(app, member) in INFORMAL_OCC


def _old_epf(app):
    """employed_epf_members as it stood at the base: the only lines pick 4a changed are its
    occupation read and member_is_informal, so put the base reads back."""
    with mock.patch(f'{_EPF}.check2_member_occupation', _member_occupation), \
            mock.patch(f'{_EPF}.member_is_informal', _old_is_informal):
        return employed_epf_members(app)


_RAISED = object()


def _base_or_raised(fn, app):
    try:
        return fn(app)
    except (AttributeError, TypeError):
        return _RAISED


def _proof_roles(gaps):
    return {g['member'] for g in gaps if g['need'] == 'proof'}


def _sets_aside(entry):
    """True when pick 4a sets this entry aside (a sibling on 'other' whose text says they study)."""
    return (isinstance(entry, dict) and entry.get('role') in ('brother', 'sister')
            and entry.get('occupation') == 'other' and says_studying(entry.get('occupation_other')))


# The pool of entries the tables combine: a True text and a blocker text in each language, blank
# text, real job codes, informal codes, a guardian, missing keys and non-dict entries.
_POOL = (
    _sib('brother', 'other', 'student'), _sib('brother', 'other', 'மாணவர்'),
    _sib('brother', 'other', 'school bus'), _sib('brother', 'other', ''),
    _sib('brother', 'factory'), _sib('brother', 'fisherman'),
    _sib('sister', 'other', 'pelajar'), _sib('sister', 'other', 'பள்ளி வாகன ஓட்டுநர்'),
    _sib('sister', 'other', 'pelajar sambilan'), _sib('sister', 'other'),
    _sib('sister', 'unemployed'), _sib('sister', ''), _sib('sister', 'hawker'),
    _sib('guardian', 'other', 'student'), _sib('guardian', 'factory'),
    {'role': 'brother'}, {'occupation': 'other', 'occupation_other': 'student'}, 'junk',
)
_SHORT_POOL = (_POOL[0], _POOL[1], _POOL[4], _POOL[5], _POOL[6], _POOL[8], _POOL[12], _POOL[13])
_COUNTS = ((0, 0), (1, 0), (0, 2))


def _table():
    rosters = [list(c) for n in (1, 2) for c in itertools.product(_POOL, repeat=n)]
    rosters += [list(c) for c in itertools.product(_SHORT_POOL, repeat=3)]
    for others in rosters:
        for school, tertiary in _COUNTS:
            yield others, school, tertiary


class TestOnlyRemoves(SimpleTestCase):
    def test_gaps_only_lose_an_ask_and_only_where_a_sibling_is_set_aside(self):
        checked = removed = 0
        for others, school, tertiary in _table():
            app = _roster(others, school=school, tertiary=tertiary)
            old, new = _old_gaps(app), household_status_gaps(app)
            case = (others, school, tertiary)
            self.assertTrue(all(g in old for g in new), case)
            if not any(_sets_aside(e) for e in others):
                self.assertEqual(new, old, case)
            checked += 1
            removed += new != old
        self.assertEqual(checked, 3 * (18 + 18 ** 2 + 8 ** 3))
        self.assertGreater(removed, 0)      # the table really exercises a removal

    def test_epf_ask_only_loses_a_member(self):
        slip = _bill('salary_slip', {'gross_income': 'RM1500'})
        for others, school, tertiary in _table():
            if len(others) > 2:
                continue
            app = _roster(others, father='', mother='', school=school, tertiary=tertiary,
                          docs=[slip])
            old, new = _old_epf(app), employed_epf_members(app)
            self.assertLessEqual(set(new), set(old), others)
            if not any(_sets_aside(e) for e in others):
                self.assertEqual(new, old, others)

    def test_informal_differs_only_for_a_set_aside_sibling_before_an_informal_one(self):
        differences = 0
        for others, _school, _tertiary in _table():
            app = _roster(others)
            for member in _MEMBER_ORDER:
                old, new = _old_is_informal(app, member), member_is_informal(app, member)
                if old == new:
                    continue
                differences += 1
                mine = [e for e in others if isinstance(e, dict) and e.get('role') == member]
                case = (others, member)
                self.assertIn(member, ('brother', 'sister'), case)
                self.assertTrue(new and not old, case)
                self.assertTrue(_sets_aside(mine[0]), case)          # a studying sibling first,
                left = [e for e in mine if not _sets_aside(e)]
                self.assertIn(left[0]['occupation'], INFORMAL_OCC, case)   # then an informal one
        self.assertGreater(differences, 0)


class TestJunkEntries(SimpleTestCase):
    """A non-string occupation, typed text or role never crashes the Check 2 reads, and reads as
    the base read it wherever the base answered (the base raised on a non-empty non-string
    occupation; the new reads take it as blank)."""

    _JUNK = (5, ['student'], {'a': 1}, None, 0, [])

    def _rosters(self):
        for field in ('occupation', 'occupation_other', 'role'):
            for junk in self._JUNK:
                for role in ('brother', 'guardian'):
                    bad = {'role': role, 'occupation': 'other', 'occupation_other': 'x'}
                    bad[field] = junk
                    for others in ([bad], [bad, _sib(role, 'factory')],
                                   [_sib(role, 'factory'), bad]):
                        yield others
        yield from (None, 'brother', {'role': 'brother'}, [None, 5, 'x', ['brother'], {}])

    def test_no_crash_and_base_answer_kept(self):
        slip = _bill('salary_slip', {'gross_income': 'RM1500'})
        for others in self._rosters():
            with self.subTest(others=others):
                app = _roster(others, father='', mother='', docs=[slip])
                for new_fn, old_fn in ((household_status_gaps, _old_gaps),
                                       (employed_epf_members, _old_epf)):
                    old, new = _base_or_raised(old_fn, app), new_fn(app)
                    if old is not _RAISED:
                        self.assertEqual(new, old)
                for member in _MEMBER_ORDER:
                    old = _base_or_raised(lambda a: _member_occupation(a, member), app)
                    new = check2_member_occupation(app, member)
                    if old is not _RAISED:
                        self.assertEqual(new, old)
                    self.assertIsInstance(check2_entries(app, member), list)
                informal_income_context(app)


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

    def test_other_with_unhelpful_text_keeps_864_unchanged(self):
        for text in (None, '', '  ', 'helping at home', 'school bus', 'no income'):
            for school, want_ask in ((0, True), (1, False)):
                with self.subTest(text=text, school=school):
                    app = _roster([_sib('sister', 'other', text)], school=school)
                    gaps = household_status_gaps(app)
                    self.assertEqual('sister' in _proof_roles(gaps), want_ask)
                    self.assertEqual(gaps, _old_gaps(app))

    def test_no_income_alone_keeps_the_payslip_ask(self):
        # Lead's call: a harmless phrase with no study sign never drops the ask (counts at 0, so
        # the #864 rule does not apply either).
        app = _roster([_sib('brother', 'other', 'no income')])
        self.assertIn('brother', _proof_roles(household_status_gaps(app)))
        self.assertEqual(household_status_gaps(app), _old_gaps(app))

    def test_working_tick_is_not_read(self):
        # Pins today's behaviour. The lead's call decides it (no guard: the wizard pre-ticks an
        # 'other' sibling, so the tick is not a real signal). Role ticked as working, and its only
        # entry is a studying 'other' sibling: no payslip ask.
        app = _roster([_sib('brother', 'other', 'student')])
        app.income_working_members = ['brother']
        self.assertIn('brother', _proof_roles(_old_gaps(app)))
        self.assertNotIn('brother', _proof_roles(household_status_gaps(app)))

    def test_guardian_with_student_text_is_still_asked(self):
        app = _roster([_sib('guardian', 'other', 'student')])
        self.assertIn('guardian', _proof_roles(household_status_gaps(app)))
        self.assertEqual(check2_member_occupation(app, 'guardian'), 'other')

    def test_parent_is_unchanged(self):
        app = _roster([], father='other')
        app.father_occupation_other = 'student'
        self.assertIn('father', _proof_roles(household_status_gaps(app)))
        self.assertEqual(household_status_gaps(app), _old_gaps(app))

    def test_a_real_job_code_is_never_read_as_studying(self):
        app = _roster([_sib('brother', 'factory', 'student')])
        self.assertIn('brother', _proof_roles(household_status_gaps(app)))

    def test_first_entry_limit_is_untouched(self):
        # Today's first-entry limit: an unemployed first sibling still hides the next.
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

    def test_a_work_text_is_still_asked(self):
        self.assertIn('sister_income_proof_missing',
                      self._sync([_sib('sister', 'other', 'student, grab rider')]))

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
