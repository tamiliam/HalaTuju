"""Owner decision idA (11 Dec, request #90): the IC No weight moves onto Name ONLY when no IC number is
printed (key document v1.1, "Name 2 when no IC number is printed"): the IC row absent, or grey with reason
'not_printed' or ``SLIP_IC_NOT_CAPTURED``, or an offer letter from an ``ISSUER_PRINTS_NO_IC`` issuer
(the entry flag ``issuer_prints_no_ic``). A grey IC No that was simply not checked yet keeps its own
weight (Name amber costs 1, not 2). Pure: synthetic rows only.
"""
import io
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import card_chips, card_points as C
from apps.scholarship.doc_chips_academic import SLIP_IC_NOT_CAPTURED
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, UNVERIFIABLE
from apps.scholarship.management.commands import band_shift_report as R
from apps.scholarship.tests.factories import create_document, make_application

G, A, RED, N = 'verified', 'partial', 'not', 'unknown'


def _entry(track, ic_key, name, ic=None, reason='', **flags):
    rows = [('type', G, '', False), ('name', name, '', False)]
    if ic is not None:
        rows.append((ic_key, ic, reason, False))
    return dict({'track': track, 'rows': rows, 'missing': False}, **flags)


def _ic(name, ic_no=None, reason=''):
    return [[_entry('ic', 'ic_no', name, ic_no, reason)]]


class IdentityWeightMoveTests(SimpleTestCase):
    def test_name_amber_with_an_unchecked_ic_no_is_certain(self):
        self.assertEqual(C.card_score(_ic(A, N))['band'], CERTAIN)

    def test_name_red_with_an_unchecked_ic_no_is_probable(self):
        self.assertEqual(C.card_score(_ic(RED, N))['band'], PROBABLE)

    def test_not_printed_still_moves_the_weight(self):
        self.assertEqual(C.card_score(_ic(A, N, 'not_printed'))['points'], 2)

    def test_no_ic_row_moves_the_weight(self):
        self.assertEqual(C.card_score(_ic(A))['points'], 2)

    def test_a_coloured_ic_no_never_moves(self):
        for ic in (G, A, RED):
            with self.subTest(ic=ic):
                self.assertEqual(C.effective_weights(_entry('ic', 'ic_no', A, ic, 'not_printed')['rows'], 'ic'),
                                 C.WEIGHTS['ic'])


class AcademicAndOfferWeightMoveTests(SimpleTestCase):
    def test_the_reason_word_is_the_chip_modules(self):
        self.assertIn(SLIP_IC_NOT_CAPTURED, C.IC_NOT_PRINTED_REASONS)

    def test_slip_ic_not_captured_still_moves_the_weight(self):
        e = _entry('spm_slip', 'ic', A, N, SLIP_IC_NOT_CAPTURED)
        self.assertEqual(C.entry_points(e), 2)

    def test_a_higher_result_ic_not_read_keeps_its_weight(self):
        e = _entry('higher', 'ic', A, N, 'not_read')
        self.assertEqual(C.entry_points(e), 1)

    def test_an_offer_from_an_issuer_that_prints_no_ic_moves_the_weight(self):
        self.assertEqual(C.entry_points(_entry('offer', 'ic_no', RED, N, '', issuer_prints_no_ic=True)), 6)
        self.assertEqual(C.entry_points(_entry('offer', 'ic_no', RED, N, '')), 3)

    def test_offer_entry_flags_only_a_not_printed_ic(self):
        rows = [('type', G, '', False), ('name', RED, 'unreadable', False), ('ic_no', N, '', False)]
        for word, flag in (('not_printed', True), ('unreadable', False), ('', False)):
            payload = {'pathway_check': {'ic': word}}
            with self.subTest(word=word), \
                    mock.patch.object(card_chips, 'doc_payload', return_value=payload), \
                    mock.patch.object(card_chips, 'v11_wholly_unreadable', return_value=False), \
                    mock.patch.object(card_chips, 'is_empty', return_value=False), \
                    mock.patch.object(card_chips, 'is_unread', return_value=False), \
                    mock.patch.object(card_chips, 'v11_offer_rows', return_value=rows):
                entry, _type_red = card_chips.offer_entry(object(), None)
                self.assertIs(entry['issuer_prints_no_ic'], flag)
                self.assertEqual(C.card_score([[entry]])['band'], UNVERIFIABLE if flag else PROBABLE)


class BandShiftIcWeightMoveTests(SimpleTestCase):
    def test_the_old_rule_moves_for_any_grey_ic_no(self):
        e = _entry('ic', 'ic_no', A, N)
        with mock.patch.object(C, '_no_ic_number', R._pre_ida_no_ic_number):
            self.assertEqual(C.entry_points(e), 2)
        self.assertEqual(C.entry_points(e), 1)

    def test_render_counts_changed_pairs_only(self):
        same = {'identity': CERTAIN, 'academic': None, 'pathway': PROBABLE}
        cases = [{'id': 3, 'submitted': False, 'old': dict(same, identity=PROBABLE), 'new': same},
                 {'id': 5, 'submitted': True, 'old': dict(same, identity=PROBABLE), 'new': same},
                 {'id': 8, 'submitted': False, 'old': same, 'new': same}]
        lines = R.render_ic_weight_move(cases)
        self.assertIn(f"[idA] identity open {PROBABLE} -> {CERTAIN}: 1 ids=3", lines)
        self.assertIn(f"[idA] identity submitted {PROBABLE} -> {CERTAIN}: 1 ids=5", lines)
        self.assertEqual(lines[-1], 'ic_weight_move_cases=3 changed=2')
        self.assertFalse(any('pathway' in ln or 'academic' in ln for ln in lines[1:]))


class BandShiftIcWeightMoveCommandTests(TestCase):
    def test_an_unchecked_ic_no_shifts_identity_and_prints_ids_only(self):
        app = make_application('shortlisted')
        create_document(app, 'ic', storage_path='test/ic.jpg', vision_run_at=timezone.now())
        out = io.StringIO()
        # Name amber, IC No grey and unchecked (synthetic rows on the stored IC).
        with mock.patch.object(card_chips, 'ic_entry', return_value=_entry('ic', 'ic_no', A, N, '', waiting=False)):
            call_command('band_shift_report', '--allow-sqlite', '--ic-weight-move', '--ids', str(app.id),
                         stdout=out)
        text = out.getvalue()
        self.assertIn(f"[idA] identity open {PROBABLE} -> {CERTAIN}: 1 ids={app.id}", text)
        self.assertIn('ic_weight_move_cases=1 changed=1', text)
        self.assertIn('ic_weight_move_failed=0', text)
        self.assertNotIn('submitted_added_blocks', text)        # the idA section only
        for value in (app.profile.name, app.profile.nric, 'ic.jpg'):
            self.assertNotIn(value, text)
