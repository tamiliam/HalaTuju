"""The age rule for opening an account (owner ruling Q2, 14 Dec 2026; TD-870).

The cases are in `fixtures/ic_age_cases.json`, which the web test `icAgeParity.test.ts` reads
too: that is what proves the browser and the server give the same answer.
"""
import json
from datetime import date, datetime, timezone as dt_timezone
from pathlib import Path
from unittest import mock

import pytest

from apps.courses.ic_age import age_refusal, birth_date
from apps.courses.profile_claim import validate_nric

CASES = json.loads(
    (Path(__file__).parent / 'fixtures' / 'ic_age_cases.json').read_text(encoding='utf-8'))['cases']

AGE_MESSAGE = 'IC number must belong to a student aged 15-25'
MESSAGES = {
    'ok': '', 'too_young': AGE_MESSAGE, 'too_old': AGE_MESSAGE,
    'bad_date': 'Invalid NRIC: date portion is not valid',
}


def _ic(birth):
    return f'{birth}-14-0001'


@pytest.mark.parametrize('case', CASES, ids=lambda c: f"{c['birth']}@{c['today']}")
def test_the_shared_table(case):
    today = date.fromisoformat(case['today'])
    assert (age_refusal(case['birth'], today) or 'ok') == case['answer'], case['why']
    assert validate_nric(_ic(case['birth']), today) == MESSAGES[case['answer']], case['why']


def test_a_2012_birth_is_never_1912():
    for year in (2026, 2027, 2035):
        assert birth_date('120601', date(year, 1, 1)) == date(2012, 6, 1)


#: TD-1240: the same digits in full-width and Arabic-Indic, built at run time from the agreed fake
#: (000101) so this file holds only ASCII.
_FULL_WIDTH = str.maketrans('0123456789', ''.join(chr(0xFF10 + i) for i in range(10)))
_ARABIC_INDIC = str.maketrans('0123456789', ''.join(chr(0x0660 + i) for i in range(10)))


@pytest.mark.parametrize('table', [_FULL_WIDTH, _ARABIC_INDIC], ids=['full-width', 'arabic-indic'])
def test_only_ascii_digits_make_an_ic(table):
    """TD-1240: `\\d` also took full-width and Arabic-Indic digits. Only ASCII 0-9 is an IC."""
    fake, today = '000101-14-0000', date(2020, 6, 1)     # born 2000-01-01, aged 20 that day
    typed = fake.translate(table)
    assert typed != fake
    assert validate_nric(typed, today) == 'Invalid NRIC format'
    assert validate_nric(fake, today) == ''               # the same number in ASCII is fine


@pytest.mark.parametrize('now, answer', [
    (datetime(2029, 3, 2, 15, 59, 59, tzinfo=dt_timezone.utc), ''),          # 23:59:59 in Malaysia
    (datetime(2029, 3, 2, 16, 0, 0, tzinfo=dt_timezone.utc), AGE_MESSAGE),   # 00:00 on the birthday
])
def test_the_rule_turns_at_midnight_in_malaysia(now, answer):
    with mock.patch('django.utils.timezone.now', return_value=now):
        assert validate_nric(_ic('030303')) == answer
