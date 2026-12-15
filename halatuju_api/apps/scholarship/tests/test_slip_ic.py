"""TD-1044 part A1: `slip_ic.pick_slip_ic`, the one IC number a results page prints.

Every IC here is an agreed fake (birth date 000101 or 030303, `test_fake_ics_guard`); the numbers
that are NOT a real date (month 13, day 00, day 32) are what the reader must ignore."""

from apps.scholarship.slip_ic import SLIP_IC_READER_VERSION, pick_slip_ic

ONE = '000101-08-1234'
TWO = '030303-10-5678'


def test_version():
    assert SLIP_IC_READER_VERSION == 'slip_ic 1.0.0'


def test_no_lines_no_pick():
    assert pick_slip_ic([]) == ('', '')
    assert pick_slip_ic(None) == ('', '')


def test_no_number_no_pick():
    assert pick_slip_ic(['NAMA : PRIYA', 'ANGKA GILIRAN : AB123 456', 'BAHASA MELAYU A']) == ('', '')


def test_label_on_same_line():
    assert pick_slip_ic(['NAMA : PRIYA', 'NO. KAD PENGENALAN : 000101-08-1234']) == (ONE, 'label')


def test_pengenalan_diri_label():
    assert pick_slip_ic(['NOMBOR PENGENALAN DIRI 000101-08-1234']) == (ONE, 'label')


def test_label_any_case():
    assert pick_slip_ic(['No. Kad Pengenalan : 000101-08-1234']) == (ONE, 'label')
    assert pick_slip_ic(['pengenalan   diri', '000101081234']) == (ONE, 'label')


def test_label_then_number_on_the_next_line():
    assert pick_slip_ic(['NO. KAD PENGENALAN', '000101-08-1234', 'BAHASA MELAYU A']) == (ONE, 'label')
    assert pick_slip_ic(['NO. KAD PENGENALAN :', '000101-08-1234']) == (ONE, 'label')


def test_number_on_the_line_before_the_label_is_only():
    # Review 1.9 S2: a number printed above a label is not its value.
    assert pick_slip_ic(['000101-08-1234', 'NO. KAD PENGENALAN', 'BAHASA MELAYU A']) == (ONE, 'only')


def test_serial_after_a_label_line_with_a_misread_ic_is_not_label():
    # Review 1.9 S2: the label's own line holds its (misread) number; the next line's serial is not it.
    lines = ['NO. KAD PENGENALAN : 0001O1-O8-1234', '030303105678', 'BAHASA MELAYU A']
    assert pick_slip_ic(lines) == (TWO, 'only')


def test_serial_before_a_label_line_with_a_misread_ic_is_not_label():
    lines = ['NO. SIRI 030303105678', 'NO. KAD PENGENALAN : 0001O1-O8-1234', 'BAHASA MELAYU A']
    assert pick_slip_ic(lines) == (TWO, 'only')


def test_label_and_number_on_the_next_line_with_another_on_the_label_line_no_pick():
    assert pick_slip_ic(['KAD PENGENALAN 000101-08-1234', '030303-10-5678']) == ('', '')


def test_label_two_lines_away_is_only():
    assert pick_slip_ic(['NO. KAD PENGENALAN', 'NAMA : PRIYA', '000101-08-1234']) == (ONE, 'only')


def test_no_label_is_only():
    assert pick_slip_ic(['NAMA : PRIYA', '000101-08-1234', 'BAHASA MELAYU A']) == (ONE, 'only')


def test_no_dashes_formatted():
    assert pick_slip_ic(['KAD PENGENALAN 000101081234']) == (ONE, 'label')


def test_spaced_dashes_formatted():
    assert pick_slip_ic(['KAD PENGENALAN 000101 - 08 - 1234']) == (ONE, 'label')


def test_same_digits_twice_count_as_one():
    lines = ['NAMA : PRIYA 000101081234', 'BAHASA MELAYU A', 'KAD PENGENALAN : 000101-08-1234']
    assert pick_slip_ic(lines) == (ONE, 'label')


def test_same_digits_twice_on_one_line():
    assert pick_slip_ic(['000101-08-1234 / 000101081234']) == (ONE, 'only')


def test_two_different_numbers_no_pick():
    assert pick_slip_ic(['000101-08-1234', '030303-10-5678']) == ('', '')


def test_two_different_numbers_no_pick_even_if_one_labelled():
    lines = ['KAD PENGENALAN : 000101-08-1234', 'BAHASA MELAYU A', 'BAPA 030303-10-5678']
    assert pick_slip_ic(lines) == ('', '')


def test_two_different_numbers_on_one_line_no_pick():
    assert pick_slip_ic(['KAD PENGENALAN 000101-08-1234 030303-10-5678']) == ('', '')


def test_month_13_is_not_an_ic():
    assert pick_slip_ic(['001301-08-1234']) == ('', '')


def test_day_00_and_day_32_are_not_ics():
    assert pick_slip_ic(['000100-08-1234', '000132-08-1234']) == ('', '')


def test_bad_date_ignored_beside_a_real_one():
    assert pick_slip_ic(['001301-08-1234', 'KAD PENGENALAN 030303-10-5678']) == (TWO, 'label')


def test_longer_digit_run_is_not_an_ic():
    assert pick_slip_ic(['10001010812345', '9000101081234']) == ('', '')


def test_eleven_digits_is_not_an_ic():
    assert pick_slip_ic(['00010108123']) == ('', '')


def test_none_lines_are_skipped():
    assert pick_slip_ic([None, 'KAD PENGENALAN', '030303-10-5678']) == (TWO, 'label')


def test_the_mykad_header_is_no_label():
    # Review 1.9 round 2: a MyKad photographed with the slip prints "KAD PENGENALAN MALAYSIA" over its number.
    assert pick_slip_ic(['KAD PENGENALAN MALAYSIA', '030303-10-5678', 'QUILLON A/L VARNETH']) == (TWO, 'only')
    assert pick_slip_ic(['Kad Pengenalan  Malaysia 030303-10-5678']) == (TWO, 'only')
    assert pick_slip_ic(['KAD PENGENALAN - MALAYSIA', '030303105678']) == (TWO, 'only')


def test_a_label_beside_the_mykad_header_still_counts():
    assert pick_slip_ic(['NO. KAD PENGENALAN : 000101-08-1234']) == (ONE, 'label')
    assert pick_slip_ic(['NO. KAD PENGENALAN', '000101-08-1234', 'MALAYSIA']) == (ONE, 'label')
