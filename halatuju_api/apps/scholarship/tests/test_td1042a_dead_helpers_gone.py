"""TD-1042 part a: three old income gate helpers had no caller but one test assert; they are gone."""
from apps.scholarship import income_declaration, income_str_ownership


def test_member_approval_state_is_gone():
    assert not hasattr(income_declaration, 'member_approval_state')


def test_str_recipient_ic_needed_and_its_constant_are_gone():
    assert not hasattr(income_str_ownership, 'str_recipient_ic_needed')
    assert not hasattr(income_str_ownership, 'STR_NEEDS_RECIPIENT_IC')


def test_the_near_miss_helper_the_check_2_asks_use_is_kept():
    assert hasattr(income_str_ownership, '_near_miss_member')
