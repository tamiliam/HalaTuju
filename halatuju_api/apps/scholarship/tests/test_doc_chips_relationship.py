"""Chip S6 Relationship: the birth certificate's and guardianship letter's chips, both audiences.

Display only. Every value is invented. The rules live in ``apps/scholarship/doc_chips_relationship.py``.
"""
import pytest

from apps.scholarship import doc_chips, doc_chips_relationship as R, doc_chips_student


def _bc(**over):
    c = {'child_name': 'SAMPLE CHILD', 'child_status': 'match', 'mother_name': 'SAMPLE MOTHER',
         'mother_nric': '000000-00-0000', 'mother_status': 'match', 'father_name': 'SAMPLE FATHER',
         'father_status': 'match', 'unreadable': False}
    c.update(over)
    return c


def _doc(check=None, auth=None, dt='birth_certificate'):
    field = 'bc_check' if dt == 'birth_certificate' else 'guardianship_check'
    d = {'doc_type': dt, field: check if check is not None else _bc()}
    if auth is not None:
        d['authenticity'] = {'status': auth}
    return d


def _officer(doc):
    return {c['key']: c for c in doc_chips.fact_chips(doc)}


def _student(doc):
    return {c['key']: c for c in doc_chips_student.chips_for(doc) if c.get('kind') != 'note'}


@pytest.mark.parametrize('word,status,state,action', [
    ('match', 'verified', 'green', 'none'),
    ('mismatch', 'not', 'red', 'fix_entry'),
    ('check', 'partial', 'amber', 'we_check'),
    ('check_near', 'partial', 'amber', 'we_check'),
    ('check_name', 'partial', 'amber', 'we_check'),
    ('check_both', 'partial', 'amber', 'we_check'),
    ('check_one', 'partial', 'amber', 'we_check'),
    ('no_ref', 'unknown', 'grey', 'none'),
])
def test_mother_word_both_screens(word, status, state, action):
    doc = _doc(_bc(mother_status=word))
    o, s = _officer(doc)['mother'], _student(doc)['mother']
    assert (o['status'], o['state'], o['reason']) == (status, state, word)
    assert (s['status'], s['state'], s['student_action']) == (status, state, action)
    assert s['label'] == 'scholarship.docs.relCheck.mother'


def test_display_mother_status_read_first():
    doc = _doc(_bc(mother_status='check', display_mother_status='match'))
    assert _officer(doc)['mother']['state'] == 'green'
    assert _student(doc)['mother']['state'] == 'green'


def test_unreadable_turns_every_name_chip_amber_and_retires_the_old_chip():
    doc = _doc(_bc(unreadable=True, child_status='no_ref', mother_status='no_ref', father_name=''))
    o, s = _officer(doc), _student(doc)
    assert 'unreadable' not in o and 'unreadable' not in s
    for k in ('child', 'mother', 'father'):
        assert (o[k]['state'], o[k]['reason']) == ('amber', 'unreadable')
        assert (s[k]['state'], s[k]['student_action']) == ('amber', 'reupload')


def test_no_father_name_is_grey_on_both_screens():
    doc = _doc(_bc(father_name='', father_status='no_ref'))
    o, s = _officer(doc)['father'], _student(doc)['father']
    assert (o['state'], o['reason']) == ('grey', R.NO_FATHER_REASON)
    assert (s['state'], s['student_action']) == ('grey', 'none')


def test_father_shows_on_the_student_screen():
    assert 'father' in _student(_doc())


def test_wrong_type_caps_the_names_red():
    doc = _doc(_bc(), auth='not_birth_certificate')
    o, s = doc_chips.fact_chips(doc), doc_chips_student.chips_for(doc)
    assert [c['key'] for c in o] == ['type', 'child', 'mother', 'father']
    assert all(c['state'] == 'red' for c in o)
    assert {c['reason'] for c in o} == {'not_birth_certificate'}
    chips = [c for c in s if c.get('kind') != 'note']
    assert all(c['student_action'] == 'reupload' for c in chips)


def test_suspect_type_is_amber_we_check_and_does_not_cap():
    doc = _doc(_bc(), auth='suspect')
    o, s = _officer(doc), _student(doc)
    assert (o['type']['state'], o['type']['reason']) == ('amber', 'suspect')
    assert s['type']['student_action'] == 'we_check'
    assert o['child']['state'] == 'green'


def test_genuine_shows_no_type_chip():
    assert 'type' not in _officer(_doc(_bc(), auth='genuine'))


def test_guardianship_has_no_type_chip_even_when_flagged():
    g = {'guardian_name': 'SAMPLE GUARDIAN', 'guardian_status': 'mismatch', 'ward_name': 'SAMPLE CHILD',
         'ward_status': 'match', 'unreadable': False}
    doc = _doc(g, auth='not_guardianship_letter', dt='guardianship_letter')
    o, s = _officer(doc), _student(doc)
    assert list(o) == ['guardian', 'ward']
    assert (o['guardian']['state'], o['ward']['state']) == ('red', 'green')
    assert s['guardian']['student_action'] == 'fix_entry'


def test_guardianship_unreadable_amber():
    doc = _doc({'unreadable': True}, dt='guardianship_letter')
    assert {c['state'] for c in doc_chips.fact_chips(doc)} == {'amber'}
    assert {c['student_action'] for c in _student(doc).values()} == {'reupload'}


@pytest.mark.parametrize('doc', [
    _doc(_bc(mother_status=w, child_status='mismatch')) for w in ('check', 'check_both', 'mismatch')
] + [_doc(_bc(unreadable=True)), _doc(_bc(), auth='not_birth_certificate'), _doc(_bc(), auth='suspect'),
     _doc({'guardian_status': 'check', 'ward_status': 'mismatch'}, dt='guardianship_letter')])
def test_every_amber_or_red_student_chip_has_an_action(doc):
    for c in _student(doc).values():
        if c['state'] in ('amber', 'red'):
            assert c['student_action'] != 'none', c
        else:
            assert c['student_action'] == 'none', c
