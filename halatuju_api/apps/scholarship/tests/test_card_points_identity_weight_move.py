"""Owner decision idA (11 Dec, request #90): the IC No weight moves onto Name ONLY when no IC number is
printed or the tie cannot be checked (key document v1.2, "Name 2 when no IC is printed"; "a tie we cannot
check is not a tie"): the IC row absent, or grey with reason 'not_printed' or ``SLIP_IC_NOT_CAPTURED``,
or a Matric / Asasi / Diploma result grey 'not_read' (no higher read keeps an IC), or an offer letter from
an ``ISSUER_PRINTS_NO_IC`` issuer (the entry flag ``issuer_prints_no_ic``), or an own IC whose IC No second
opinion is deferred (TD-390, the entry flag ``ic_no_deferred``). A grey IC No that was simply not checked
yet keeps its own weight (Name amber costs 1, not 2). Synthetic rows, except the report command test.
"""
import io
import time
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import card_chips, card_points as C
from apps.scholarship.doc_chips_academic import SLIP_IC_NOT_CAPTURED
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, UNVERIFIABLE
from apps.scholarship.management.commands import band_shift_report as R
from apps.scholarship.read_errors import IC_SECOND_OPINION_ERROR, IC_SECOND_OPINION_UNTIL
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

    def test_a_higher_result_ic_not_read_moves_the_weight(self):
        # Review r1 blocker 1: no Matric / Asasi / Diploma read keeps an IC, so 'not_read' is a tie we
        # cannot check (key document v1.2): Name takes weight 2, as live did before idA.
        red = C.card_score([[_entry('higher', 'ic', RED, N, 'not_read')]])
        self.assertEqual((red['points'], red['band']), (6, UNVERIFIABLE))
        amber = C.card_score([[_entry('higher', 'ic', A, N, 'not_read')]])
        self.assertEqual((amber['points'], amber['band']), (2, PROBABLE))

    def test_not_read_moves_the_weight_on_higher_results_only(self):
        for track, ic_key in (('ic', 'ic_no'), ('spm_slip', 'ic'), ('stpm', 'ic'), ('offer', 'ic_no')):
            with self.subTest(track=track):
                self.assertEqual(C.entry_points(_entry(track, ic_key, A, N, 'not_read')), 1)

    def test_a_higher_result_with_its_ic_compared_keeps_its_weight(self):
        for ic in (G, A):
            with self.subTest(ic=ic):
                self.assertEqual(C.effective_weights(_entry('higher', 'ic', A, ic, 'not_read')['rows'], 'higher'),
                                 C.WEIGHTS['higher'])

    def test_a_real_higher_entry_moves_the_weight(self):
        """card_chips.higher_entry on a Diploma read (v11_higher_rows gives the IC No grey 'not_read')."""
        rows = [('type', G, '', False), ('name', A, 'partial', False), ('ic', N, 'not_read', False)]
        doc = SimpleNamespace(results_kind='diploma')
        with mock.patch.object(card_chips, 'doc_payload', return_value={'higher_check': {}}), \
                mock.patch.object(card_chips, 'read_check', return_value={}), \
                mock.patch.object(card_chips, 'v11_higher_rows', return_value=rows):
            entry = card_chips.higher_entry(doc, None)
        self.assertEqual(entry['track'], 'higher')
        self.assertEqual(C.card_score([[entry]])['band'], PROBABLE)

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


def _ic_doc(deferred=True):
    """A stored own IC; ``deferred``: its IC No second opinion is deferred, inside the TD-390 window."""
    vf = {IC_SECOND_OPINION_ERROR: 'gemini_down', IC_SECOND_OPINION_UNTIL: time.time() + 3600} if deferred else {}
    return SimpleNamespace(vision_run_at=timezone.now(), vision_error='', vision_fields=vf)


def _own_ic_score(name_word, nric_word, deferred=True):
    payload = {'authenticity': None, 'vision_name_verdict': name_word, 'vision_nric_verdict': nric_word}
    with mock.patch.object(card_chips, 'doc_payload', return_value=payload):
        entry = card_chips.ic_entry(_ic_doc(deferred), None)
    return entry, C.card_score([[entry]])


class DeferredIcNoSecondOpinionTests(SimpleTestCase):
    """Review r1 should-fix 1 (TD-390): inside the deferral window the IC No word is '' (grey, no reason)
    while the Name word may still be 'partial'. "A deferred IC must not pass identity" and "a tie we cannot
    check is not a tie": the IC No weight moves onto Name, exactly as live did before idA."""

    def test_name_amber_with_a_deferred_ic_no_is_probable(self):
        entry, score = _own_ic_score('partial', '')
        self.assertIs(entry['ic_no_deferred'], True)
        self.assertEqual((score['points'], score['band']), (2, PROBABLE))

    def test_name_red_with_a_deferred_ic_no_is_cant_verify(self):
        _entry_, score = _own_ic_score('mismatch', '')
        self.assertEqual((score['points'], score['band']), (6, UNVERIFIABLE))

    def test_name_green_with_a_deferred_ic_no_stays_certain(self):
        _entry_, score = _own_ic_score('match', '')
        self.assertEqual((score['points'], score['band']), (0, CERTAIN))

    def test_a_matched_ic_no_on_a_deferred_read_keeps_its_weight(self):
        _entry_, score = _own_ic_score('partial', 'match')
        self.assertEqual((score['points'], score['band']), (1, CERTAIN))

    def test_not_deferred_an_unchecked_ic_no_keeps_the_ida_result(self):
        entry, score = _own_ic_score('partial', '', deferred=False)
        self.assertIs(entry['ic_no_deferred'], False)
        self.assertEqual((score['points'], score['band']), (1, CERTAIN))
        _entry_, red = _own_ic_score('mismatch', '', deferred=False)
        self.assertEqual((red['points'], red['band']), (3, PROBABLE))

    def test_an_expired_deferral_keeps_the_ida_result(self):
        doc = _ic_doc()
        doc.vision_fields[IC_SECOND_OPINION_UNTIL] = time.time() - 60
        payload = {'authenticity': None, 'vision_name_verdict': 'partial', 'vision_nric_verdict': ''}
        with mock.patch.object(card_chips, 'doc_payload', return_value=payload):
            entry = card_chips.ic_entry(doc, None)
        self.assertIs(entry['ic_no_deferred'], False)
        self.assertEqual(C.card_score([[entry]])['band'], CERTAIN)

    def test_the_old_rule_patch_still_moves_a_deferred_ic_no(self):
        e = _entry('ic', 'ic_no', A, N, '', ic_no_deferred=True)
        with mock.patch.object(C, '_no_ic_number', R._pre_ida_no_ic_number):
            self.assertEqual(C.entry_points(e), 2)
        self.assertEqual(C.entry_points(e), 2)


class BandShiftIcWeightMoveTests(SimpleTestCase):
    def test_the_old_rule_moves_for_any_grey_ic_no(self):
        e = _entry('ic', 'ic_no', A, N)
        with mock.patch.object(C, '_no_ic_number', R._pre_ida_no_ic_number):
            self.assertEqual(C.entry_points(e), 2)
        self.assertEqual(C.entry_points(e), 1)

    def test_the_old_rule_matches_pre_ida_on_every_track(self):
        """The patched-in old rule ignores the track, the reason and the flags: any grey IC No moved."""
        for track, ic_key in (('ic', 'ic_no'), ('spm_slip', 'ic'), ('stpm', 'ic'), ('higher', 'ic'),
                              ('offer', 'ic_no')):
            for reason in ('', 'not_read', 'not_printed'):
                with self.subTest(track=track, reason=reason), \
                        mock.patch.object(C, '_no_ic_number', R._pre_ida_no_ic_number):
                    self.assertEqual(C.entry_points(_entry(track, ic_key, A, N, reason)), 2)
                    self.assertEqual(C.entry_points(_entry(track, ic_key, A, G, reason)), 1)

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
