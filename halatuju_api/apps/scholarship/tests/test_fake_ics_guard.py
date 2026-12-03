"""TD-843 guard: IC-like numbers in these test files must be obviously fake.

A Malaysian IC is YYMMDD-SS-NNNN. An IC-shaped run (6-2-4 digits, with up to three
non-digit characters between the parts) with a month of 01-12 and a day of 01-31 is
allowed only when it is an agreed fake: birth date 030303 or 000101 (any state, any
serial). A file in EXCEPTIONS may keep up to a set count of other numbers; each has
its reason. Failures print file:line only, never the digits. Every text file in the
two test folders is guarded (fixtures too), so a new test file is covered with no list to
update.
"""
import os
import re
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent

#: Folders to guard, relative to this folder, sub-folders too (the fixtures). TD-843 chunks 1
#: to 8 cleaned every file in them.
GUARDED_DIRS = ('.', '../../courses/tests')

#: Text files only: a binary fixture cannot be read as text.
GUARDED_SUFFIXES = ('.py', '.json', '.html', '.txt', '.csv')

#: Single files outside the guarded folders that the old file list held.
EXTRA_FILES = ('../../reports/tests/test_views.py',)


def _guarded_files():
    """Every text file under the guarded folders, as a path relative to this folder."""
    out = set(EXTRA_FILES)
    for d in GUARDED_DIRS:
        base = (TESTS_DIR / d).resolve()
        for f in base.rglob('*'):
            if f.is_file() and f.suffix in GUARDED_SUFFIXES:
                out.add(os.path.relpath(f, TESTS_DIR).replace(os.sep, '/'))
    return sorted(out)


GUARDED_FILES = _guarded_files()

#: Explicit exceptions: {file: allowed count of non-fake runs}. Chunk 1 has none.
#: Chunk 2: these ICs go through the claim endpoint's age check (15-23 by calendar year), so a
#: 2003 fake stops passing on 1 January 2027 and a 2000 fake fails now. They stay until that
#: check can be given a fixed "today" in tests (TD-843 chunk 2 note).
EXCEPTIONS = {
    '../../courses/tests/test_nric_claim.py': 19,
    '../../courses/tests/test_profile_fields.py': 6,
    # Chunk 3: the minor-age cases need a birth year of 2009 or later and no agreed fake has one;
    # the birth-state files and test_criteria_readers.py push the numbers through the claim
    # endpoint's 15-23 age check.
    'test_anomaly_engine.py': 1,
    'test_birth_state.py': 2,
    'test_birth_state_followups.py': 3,
    'test_birth_state_td376_377.py': 7,
    'test_bursary_agreement.py': 1,
    'test_consent.py': 2,
    'test_criteria_readers.py': 2,
    'test_details.py': 1,
    # Chunk 4: the parent-IC rule files test the parent-older-than-the-student age rule, the bad-date
    # and leap-year rules and one-digit birth-year misreads, which no agreed fake date can carry; a
    # few other numbers must stay a minor, or keep a different distance from a neighbour.
    'test_guarantor_ic_pending.py': 1,
    'test_in_programme.py': 1,
    'test_income_evidence_homes.py': 1,
    'test_ocr15_parent_ic_rules.py': 32,
    'test_ocr15_parent_ic_rules_wiring.py': 11,
    # Chunk 5: three IC-age cases need a real age or a bad date (30 February, born 2020, born 1940), and
    # two numbers are not ICs at all (a phone number that only looks like one, a six-year-old test case).
    'test_offer_ic.py': 3,
    'test_offer_parse_ukm.py': 2,
    'test_offer_parse_umk.py': 1,
    # Chunk 6: the parent-IC files keep parents older than the student (the 15-year rule, so a 000101
    # parent cannot sit beside a 030303 student), one father's card in the name-alignment file goes
    # through the same parent read (2 hits, one person), and one number is a deliberate fullwidth copy
    # kept to test non-ASCII digits.
    'test_offer_ums_round3.py': 1,
    'test_parent_ic_dryrun.py': 6,
    'test_req59_parent_ic_second_opinion.py': 18,
    'test_req67_ic_name_alignment.py': 2,
    # Chunk 7: one number is a deliberate minor (born 2010) for the under-18 sponsorship rules, which no
    # agreed fake date can carry.
    'test_sponsorship.py': 1,
    # Chunk 8: four td390 numbers are parents read through the real parent read (the 15-75 year rule) or the
    # numbers compared with them; one vircle file tests the born-2008 edge of registering (12 hits, one
    # default number and its birth-year cases); one airtable number is a 2009 minor; one WhatsApp hit is a
    # phone number that only looks like an IC.
    'test_td390_ic_second_opinion.py': 4,
    'test_vircle.py': 12,
    'test_vircle_airtable.py': 1,
    'test_whatsapp.py': 1,
}

_RUN = re.compile(r'(?<!\d)(\d{2})(\d{2})(\d{2})\D{0,3}(\d{2})\D{0,3}(\d{4})(?!\d)')


def _is_fake(m):
    return m.group(1) + m.group(2) + m.group(3) in ('030303', '000101')


def _offenders(rel):
    out = []
    text = (TESTS_DIR / rel).read_text(encoding='utf-8')
    for n, line in enumerate(text.splitlines(), 1):
        for m in _RUN.finditer(line):
            if 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(3)) <= 31 and not _is_fake(m):
                out.append(n)
    return out


@pytest.mark.parametrize('rel', GUARDED_FILES)
def test_no_real_looking_ic(rel):
    bad = _offenders(rel)
    allowed = EXCEPTIONS.get(rel, 0)
    assert len(bad) <= allowed, (
        'IC-like number that is not an agreed fake at: '
        + ', '.join('%s:%d' % (rel, n) for n in bad))


def test_guard_files_exist():
    assert GUARDED_FILES
    for rel in GUARDED_FILES:
        assert (TESTS_DIR / rel).is_file(), rel


def test_each_guarded_folder_gives_test_files():
    # A moved or renamed folder must fail here, not pass with nothing to check.
    for d in GUARDED_DIRS:
        prefix = '' if d == '.' else d + '/'
        mine = [rel for rel in GUARDED_FILES
                if rel.startswith(prefix + 'test_') and '/' not in rel[len(prefix):]]
        assert mine, d


def test_exceptions_name_guarded_files():
    # An exception for a file that is gone (or misspelt) allows nothing; remove it.
    for rel in EXCEPTIONS:
        assert rel in GUARDED_FILES, rel
