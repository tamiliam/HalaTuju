"""The walk of `gate_code_walk.py` on made-up functions (TD-660): it finds a code however it is handed on, and it
stops with an error, never in silence, at a line it cannot read. The functions are read, never run."""
import contextlib
import contextvars

import pytest

from apps.scholarship.tests.gate_code_walk import GateWalkError, returned_codes

_BY_BAND = {'red': 'made_up_red', 'grey': 'made_up_grey', 'green': None}
_KEPT = contextvars.ContextVar('made_up_kept', default=None)


def _made_up_add(codes):
    codes.append('made_up_added_by_helper')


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
    return sorted(set(codes)) + _made_up_kept(app)


def test_it_finds_a_code_however_it_is_handed_on():
    assert returned_codes(_made_up_gate) == {code: {__name__} for code in (
        'made_up_appended', 'made_up_held', 'made_up_one', 'made_up_red', 'made_up_grey', 'made_up_f_string',
        'made_up_added_by_helper')}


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
