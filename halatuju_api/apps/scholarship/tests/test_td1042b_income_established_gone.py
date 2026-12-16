"""TD-1042 part b: `income_established` had no caller but tests; it is gone from the engine and its package."""
from apps.scholarship import income_engine
from apps.scholarship.income_engine import evidence


def test_income_established_is_gone_from_evidence():
    assert not hasattr(evidence, 'income_established')


def test_income_established_is_gone_from_the_income_engine_package():
    assert not hasattr(income_engine, 'income_established')


def test_its_two_live_halves_are_kept():
    assert callable(income_engine.salary_income_satisfied)
    assert callable(income_engine.household_str_status)
