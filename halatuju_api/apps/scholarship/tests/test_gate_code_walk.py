"""The walk of `gate_code_walk.py` on made-up functions (TD-660): it finds a code however it is handed on, and it
stops with an error, never in silence, at a line it cannot read. The functions are read, never run."""
import contextlib
import contextvars
import logging

import pytest

from apps.scholarship.tests.gate_code_walk import GateWalkError, returned_codes

_BY_BAND = {'red': 'made_up_red', 'grey': 'made_up_grey', 'green': None}
_KEPT = contextvars.ContextVar('made_up_kept', default=None)


_LOG = logging.getLogger(__name__)
_SHARED = ['made_up_shared']


def _made_up_add(codes):
    codes.append('made_up_added_by_helper')


def _made_up_add_in_place(app, codes):
    codes += ['made_up_plus_equals_by_helper']


def _made_up_result(app):
    result = _made_up_dict(app)
    _made_up_add_in_place(app, result['codes'])
    if result['reasons']:
        _LOG.info('made up %s', result['codes'])
    return result['codes']


def _made_up_dict(app):
    code = 'made_up_one' if app else _BY_BAND.get(app)
    return {'codes': [code], 'reasons': ['made_up_reason_not_a_code']}


def _made_up_kept(app):
    kept = _KEPT.get()
    return list(kept[1])


@contextlib.contextmanager
def _made_up_holding(app):
    codes = ['made_up_held']
    token = _KEPT.set((app, tuple(codes)))
    yield codes
    _KEPT.reset(token)


def _made_up_gate(app):
    with _made_up_holding(app) as held:
        codes = []
        if app.branch_only('made_up_never_returned'):
            codes.append('made_up_appended:father')
        codes.extend(held)
        codes += [c for c in _made_up_dict(app)['codes'] if c]
        codes.insert(0, f'made_up_f_string:{app}')
        _made_up_add(codes)
        code = _BY_BAND[app.band]
        codes.append(code)
        codes.extend([code])
    return sorted(set(codes)) + _made_up_kept(app)


def test_it_finds_a_code_however_it_is_handed_on():
    assert returned_codes(_made_up_gate) == {code: {__name__} for code in (
        'made_up_appended', 'made_up_held', 'made_up_one', 'made_up_red', 'made_up_grey', 'made_up_f_string',
        'made_up_added_by_helper')}


def test_it_reads_what_a_helper_adds_to_an_item_or_with_plus_equals():
    assert set(returned_codes(_made_up_result)) == {
        'made_up_one', 'made_up_red', 'made_up_grey', 'made_up_plus_equals_by_helper'}


def _bad_argument(code):
    return [code]


def _bad_unknown_call(app):
    return app.codes()


def _bad_f_string(app):
    return [f'{app}_missing']


def _bad_not_a_code(app):
    return ['Not a code']


def _bad_second_name(app):
    codes = ['made_up_one']
    other = codes
    other.append('made_up_two')
    return codes


def _bad_two_names_at_once(app):
    codes = other = []
    other.append('made_up_two')
    return codes


def _bad_bound_method(app):
    codes = []
    add = codes.append
    add('made_up_two')
    return codes


def _bad_item_in_place(app):
    codes = ['made_up_one']
    codes[0] = 'made_up_two'
    return codes


def _bad_unpacked(app):
    codes, _rest = _made_up_dict(app)
    return codes


def _bad_passed_out(app):
    codes = []
    app.fill(codes)
    return codes


def _bad_added_inside_a_dict(app):
    gate = _made_up_dict(app)
    gate['codes'].append('made_up_two')
    return gate['codes']


def _bad_item_second_name(app):
    result = _made_up_dict(app)
    held = result['codes']
    held.append('made_up_two')
    return result['codes']


def _bad_item_by_get(app):
    result = _made_up_dict(app)
    result.get('codes').append('made_up_two')
    return result['codes']


def _bad_item_by_values(app):
    result = _made_up_dict(app)
    for part in result.values():
        part.append('made_up_two')
    return result['codes']


def _bad_item_by_shallow_copy(app):
    result = _made_up_dict(app)
    twin = dict(result)
    twin['codes'].append('made_up_two')
    return result['codes']


def _bad_item_by_unknown_key(app):
    result = _made_up_dict(app)
    result[app.key].append('made_up_two')
    return result['codes']


def _bad_second_name_in_a_branch(app):
    codes = ['made_up_one']
    bucket = codes if app else []
    bucket.append('made_up_two')
    return codes


def _bad_second_name_with_or(app):
    codes = ['made_up_one']
    bucket = codes or []
    bucket.append('made_up_two')
    return codes


def _bad_second_name_in_a_pair(app):
    codes = ['made_up_one']
    system, _other = codes, []
    system.append('made_up_two')
    return codes


def _bad_second_name_in_a_loop(app):
    codes = ['made_up_one']
    for bucket in (codes,):
        bucket.append('made_up_two')
    return codes


def _bad_second_name_in_a_list(app):
    codes, box = ['made_up_one'], []
    box.append(codes)
    box[0].append('made_up_two')
    return codes


def _bad_list_in_a_list(app):
    codes = []
    for bucket in [['made_up_one'], []]:
        bucket.append('made_up_two')
        codes.extend(bucket)
    return codes


def _bad_second_name_by_walrus(app):
    other = (codes := ['made_up_one'])
    other.append('made_up_two')
    return codes


def _bad_second_name_with(app):
    codes = ['made_up_one']
    with contextlib.nullcontext(codes) as other:
        other.append('made_up_two')
    return codes


def _bad_second_name_on_an_object(app):
    codes = ['made_up_one']
    app.codes = codes
    app.codes.append('made_up_two')
    return codes


def _bad_handed_back(codes):
    return codes


def _made_up_uses_handed_back(app):
    codes = ['made_up_one']
    other = _bad_handed_back(codes)
    other.append('made_up_two')
    return codes


def _bad_changed_constant(app):
    _SHARED.append('made_up_two')
    return _SHARED


def _bad_changed_constant_by_second_name(app):
    other = _SHARED
    other.append('made_up_two')
    return _SHARED


def _bad_inner_function(app):
    def inner():
        return ['made_up_two']
    return inner()


def _bad_no_answer(app):
    app.save()


@pytest.mark.parametrize('func', [f for name, f in sorted(globals().items()) if name.startswith('_bad_')],
                         ids=lambda f: f.__name__)
def test_it_stops_at_a_line_it_cannot_read(func):
    with pytest.raises(GateWalkError, match=func.__name__):
        returned_codes(func)


def test_it_stops_at_a_helper_that_hands_the_list_back():
    with pytest.raises(GateWalkError, match='_bad_handed_back'):
        returned_codes(_made_up_uses_handed_back)


def _bad_unknown_name_in_a_join(app):
    codes = ['made_up_one']
    print('%s', ', '.join(codes), undefined_made_up_name)
    return codes


def _bad_comprehension_variable_with_a_local_name(app):
    codes = {'key': 'made_up_one'}
    app.names = [codes for codes in ('made_up_two',)]
    return codes['key']


def _bad_constant_copy_twice(app):
    first = dict(_SHARED_DICT)
    second = dict(_SHARED_DICT)
    return first or second


_SHARED_DICT = {'a': 'made_up_one'}


def test_td1111_the_refusals_say_what_is_wrong_and_what_fixes_it():
    """TD-1111: the three messages name the cause; the comprehension one says a rename fixes it."""
    with pytest.raises(GateWalkError, match='passed to a call the walk cannot follow'):
        returned_codes(_bad_unknown_name_in_a_join)
    with pytest.raises(GateWalkError, match='rename the loop variable'):
        returned_codes(_bad_comprehension_variable_with_a_local_name)
    with pytest.raises(GateWalkError, match='cannot rule out a change'):
        returned_codes(_bad_constant_copy_twice)
