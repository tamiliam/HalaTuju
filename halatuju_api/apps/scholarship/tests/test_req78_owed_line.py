"""Request #78, Part C: a red parent IC's three person keys, read by the Action Centre.

A parent IC's check carries three person keys (`doc_red_keys.PERSON_RED_KEYS['parent_ic']`):
`name_status` is the LINK to the student (the birth certificate, the guardianship letter, or the
father's name in the student's own name); `proof_name_status` / `proof_nric_status` compare the card
with the income proof. Each one red alone, and both together, hold the card's task open ('mismatch').

#90 Sprint 3 removed the direct gate that owed a different line per key (`parent_link_mismatch`,
`parent_name_link_mismatch`, `parent_ic_person_mismatch`; the helper `_parent_ic_red_code`). Before submit the
Income card stops her with one code, `income_unverifiable` (pinned in test_req90_p2f2d_income_gate). The
owed-line tests and the "a link code opens the link documents" slot test went with it: the slot side is held
by `test_document_replace_blocker.TestEveryGateCodeOpensASlot` (card codes open the card's documents; any code
the map cannot tie opens every slot). What stays here is the Action Centre half.
"""
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.scholarship import income_engine, resolution
from apps.scholarship.tests.package_patch import patch_engine

KEYS = ('name_status', 'proof_name_status', 'proof_nric_status')


def _doc(member, doc_type='parent_ic', doc_id=1):
    return SimpleNamespace(
        id=doc_id, doc_type=doc_type, household_member=member, request_code='', vision_run_at='2026-11-23',
        vision_error='', vision_fields={'student_verdict': 'ok'}, vision_nric='', vision_name='',
        application=SimpleNamespace(profile=None))


def _check(member, *red):
    return {**{k: 'match' for k in KEYS}, **{k: 'mismatch' for k in red}, 'member': member, 'readable': True}


def _verdict(member, *red):
    """The Action Centre's verdict for one parent IC of `member` red on the keys `red`."""
    doc = _doc(member)
    with patch_engine(income_engine, 'student_income_ic_check', return_value=_check(member, *red)):
        return resolution.doc_match_verdict(doc)


class TestEveryPersonKeyHoldsTheCardsTask(SimpleTestCase):

    def test_each_key_red_alone_holds_it_for_every_member(self):
        for member in ('mother', 'father', 'guardian', 'brother', 'sister'):
            for key in KEYS:
                with self.subTest(member=member, key=key):
                    self.assertEqual(_verdict(member, key), 'mismatch')

    def test_link_and_proof_both_red_hold_it(self):
        for member in ('mother', 'father', 'guardian'):
            for key in ('proof_name_status', 'proof_nric_status'):
                with self.subTest(member=member, key=key):
                    self.assertEqual(_verdict(member, 'name_status', key), 'mismatch')

    def test_a_clean_card_holds_nothing(self):
        self.assertEqual(_verdict('mother'), 'ok')
