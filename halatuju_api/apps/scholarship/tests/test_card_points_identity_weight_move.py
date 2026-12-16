"""Owner decision idA (11 Dec, request #90): the IC No weight moves onto Name ONLY when no IC number is
printed or the tie cannot be checked (key document v1.2, "Name 2 when no IC is printed"; "a tie we cannot
check is not a tie"): the IC row absent, or grey with reason 'not_printed' or ``SLIP_IC_NOT_CAPTURED``,
or a Matric / Asasi / Diploma result grey 'not_read' (its IC No chip does not read the IC yet; a slip or
higher read can now keep a stamped IC, TD-1044 part A), or an offer letter from an ``ISSUER_PRINTS_NO_IC``
issuer (the entry flag ``issuer_prints_no_ic``), or an own IC whose IC No second opinion is deferred
(TD-390, the entry flag ``ic_no_deferred``). A grey IC No that was simply not checked
yet keeps its own weight (Name amber costs 1, not 2). Synthetic rows for the rule itself; the deferred
own IC and the Diploma result run on stored documents with no mocks of the chip path (review r2).
"""
import io
import sys
import time
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import card_chips, card_points as C
from apps.scholarship.doc_chips_academic import SLIP_IC_NOT_CAPTURED
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, UNSURE, UNVERIFIABLE
from apps.scholarship.management.commands import band_shift_report as R
from apps.scholarship.read_errors import IC_SECOND_OPINION_ERROR, IC_SECOND_OPINION_UNTIL
from apps.scholarship.tests.factories import create_document, make_application, make_student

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
        # Review r1 blocker 1: a Matric / Asasi / Diploma IC No chip does not read the IC (a stamped read
        # may keep one, TD-1044 part A), so 'not_read' is a tie we cannot check (key document v1.2): Name
        # takes weight 2, as live did before idA.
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


#: Synthetic profile values; the stored read's name is a strict subset (partial), its number another's.
STUDENT_NAME, STUDENT_NRIC = 'Arun Kumar A/L Muthu', '030303-14-5671'
PARTIAL_NAME, OTHER_NAME, OTHER_NRIC = 'ARUN A/L MUTHU', 'LIM AH KOW', '000101-14-5682'


def _stored_ic(name, nric, window=None):
    """An application with a stored, read own IC (no mocks of doc_payload / ic_entry). ``window``: the
    TD-390 deferral mark, its end this many seconds from now (negative: expired); None: no mark."""
    app = make_application('shortlisted', student=make_student(name=STUDENT_NAME, nric=STUDENT_NRIC))
    vf = {} if window is None else {IC_SECOND_OPINION_ERROR: 'gemini_down',
                                    IC_SECOND_OPINION_UNTIL: time.time() + window}
    create_document(app, 'ic', storage_path='test/ic.jpg', vision_run_at=timezone.now(), vision_name=name,
                    vision_nric=nric, vision_fields=vf)
    entry = card_chips.card_inputs(app)['identity']['routes'][0][0]
    return entry, card_chips.card_scores(app)['identity']


def _rows(entry):
    return {r[0]: r[:3] for r in entry['rows']}


class DeferredIcNoSecondOpinionTests(TestCase):
    """Review r1 should-fix 1 and r2 should-fix 2 (TD-390), on the REAL path: a stored own IC, the
    serializer words, ``card_chips.ic_entry`` and ``card_scores``. Inside the deferral window the
    serializer blanks a not-matching IC No (and Name) word; the IC No is then grey with no reason and,
    "a deferred IC must not pass identity" / "a tie we cannot check is not a tie", its weight moves onto
    Name, as live did before idA. Once the window has passed the stored mismatch shows red again."""

    def test_preconditions_name_is_partial_and_the_number_another(self):
        from apps.scholarship.vision import name_match, nric_match
        self.assertEqual(name_match(PARTIAL_NAME, STUDENT_NAME), 'partial')
        self.assertFalse(nric_match(OTHER_NRIC, STUDENT_NRIC))

    def test_deferred_name_partial_ic_no_not_matching_is_2_probable(self):
        entry, score = _stored_ic(PARTIAL_NAME, OTHER_NRIC, window=3600)
        self.assertEqual(_rows(entry)['name'], ('name', A, 'partial'))
        self.assertEqual(_rows(entry)['ic_no'], ('ic_no', N, ''))        # blanked by the serializer
        self.assertIs(entry['ic_no_deferred'], True)
        self.assertEqual((score['points'], score['band'], score['waiting']), (2, PROBABLE, False))

    def test_expired_window_ic_no_is_red_name_amber_1_plus_3_is_unsure(self):
        """Key document: the Identity combinations table (Name amber, IC No red, Type green: 1 + 3 + 0 = 4,
        Unsure) and "What changes from today" (the points replace the 'IC number rescues the name' rule)."""
        entry, score = _stored_ic(PARTIAL_NAME, OTHER_NRIC, window=-60)
        self.assertEqual(_rows(entry)['ic_no'], ('ic_no', RED, 'mismatch'))
        self.assertIs(entry['ic_no_deferred'], False)
        self.assertEqual((score['points'], score['band']), (4, UNSURE))

    def test_deferred_name_and_ic_no_both_not_matching_is_a_waiting_card(self):
        """Replaces the synthetic 'Name red beside a deferred IC No' case: the serializer blanks a Name
        mismatch too while deferred, so that state cannot happen. Both words blank: Waiting, 0 points."""
        entry, score = _stored_ic(OTHER_NAME, OTHER_NRIC, window=3600)
        self.assertEqual(entry['rows'], [])
        self.assertIs(entry['ic_no_deferred'], False)
        self.assertEqual((score['points'], score['band'], score['waiting']), (0, CERTAIN, True))

    def test_deferred_name_green_stays_certain(self):
        entry, score = _stored_ic(STUDENT_NAME.upper(), OTHER_NRIC, window=3600)
        self.assertIs(entry['ic_no_deferred'], True)
        self.assertEqual((score['points'], score['band']), (0, CERTAIN))

    def test_a_matched_ic_no_on_a_deferred_read_keeps_its_weight(self):
        entry, score = _stored_ic(PARTIAL_NAME, STUDENT_NRIC, window=3600)
        self.assertEqual(_rows(entry)['ic_no'], ('ic_no', G, 'match'))
        self.assertIs(entry['ic_no_deferred'], False)
        self.assertEqual((score['points'], score['band']), (1, CERTAIN))

    def test_not_deferred_the_own_ic_no_is_never_grey(self):
        """Why idA moves no own-IC band on real data: once read and not deferred, the IC No word is
        'match' / 'mismatch' / 'unreadable', never blank, so it is never a grey 'not checked' chip."""
        for nric, ic_no, points in ((OTHER_NRIC, ('ic_no', RED, 'mismatch'), 4),
                                    ('', ('ic_no', RED, 'unreadable'), 4)):
            with self.subTest(nric=nric):
                entry, score = _stored_ic(PARTIAL_NAME, nric)
                self.assertEqual(_rows(entry)['ic_no'], ic_no)
                self.assertIs(entry['ic_no_deferred'], False)
                self.assertEqual((score['points'], score['band']), (points, UNSURE))

    def test_the_flag_is_read_off_the_same_payload_as_the_row(self):
        """Review r2 nit 3: ONE check. The window ending between the serializer word and the flag can no
        longer give a grey row with the flag False: the flag IS the payload's blank IC No word."""
        app = make_application('shortlisted', student=make_student(name=STUDENT_NAME, nric=STUDENT_NRIC))
        doc = create_document(app, 'ic', storage_path='test/ic.jpg', vision_run_at=timezone.now(),
                              vision_name=PARTIAL_NAME, vision_nric=OTHER_NRIC,
                              vision_fields={IC_SECOND_OPINION_ERROR: 'gemini_down',
                                             IC_SECOND_OPINION_UNTIL: time.time() + 3600})

        def window_ends_after_the_serializer(_doc):
            # Open for the serializer's word, closed for any later check (the race the old code had).
            return sys._getframe(1).f_code.co_name in ('get_vision_nric_verdict', 'get_vision_name_verdict')

        with mock.patch('apps.scholarship.read_errors.ic_second_opinion_deferred',
                        new=window_ends_after_the_serializer):
            entry = card_chips.ic_entry(doc, card_chips._serializer())
        self.assertEqual(_rows(entry)['ic_no'], ('ic_no', N, ''))
        self.assertIs(entry['ic_no_deferred'], True)
        self.assertFalse(hasattr(card_chips, 'ic_second_opinion_deferred'))     # no second check of its own

    def test_the_old_rule_patch_still_moves_a_deferred_ic_no(self):
        e = _entry('ic', 'ic_no', A, N, '', ic_no_deferred=True)
        with mock.patch.object(C, '_no_ic_number', R._pre_ida_no_ic_number):
            self.assertEqual(C.entry_points(e), 2)
        self.assertEqual(C.entry_points(e), 2)


class RealDiplomaHigherEntryTests(TestCase):
    """Review r2 should-fix 2c: a stored Diploma result, its real ``higher_check`` (the serializer's
    ``student_higher_check``) and ``v11_higher_rows`` through ``card_chips.higher_entry``, no mocks: its IC
    No chip does not read the IC, so it is grey 'not_read' and Name carries the whole tie (weight 2)."""

    def test_a_real_diploma_entry_moves_the_weight(self):
        app = make_application('shortlisted', student=make_student(name=STUDENT_NAME, nric=STUDENT_NRIC))
        doc = create_document(app, 'higher_results', results_kind='diploma', storage_path='test/hr.jpg',
                              vision_run_at=timezone.now(),
                              vision_fields={'fields': {'candidate_name': OTHER_NAME, 'cgpa': '3.50',
                                                        'cgpa_label': 'PNGK', 'results_kind_detected': 'diploma'},
                                             'warnings': [], 'student_verdict': 'name_mismatch', 'error': ''})
        entry = card_chips.higher_entry(doc, card_chips._serializer())
        self.assertEqual(entry['track'], 'higher')
        self.assertFalse(entry['waiting'])
        rows = _rows(entry)
        self.assertEqual(rows['ic'], ('ic', N, 'not_read'))
        weights = C.effective_weights(entry['rows'], 'higher')
        self.assertEqual((weights['name'], 'ic' in weights), (2, False))
        self.assertEqual(rows['name'][1], RED)           # another person's name on the result
        green_name = dict(entry, rows=[(r[0], G) + tuple(r[2:]) if r[0] == 'name' else r for r in entry['rows']])
        self.assertEqual(C.entry_points(entry) - C.entry_points(green_name), 6)     # Name red: 3 x 2


#: TD-1044 part B: the name a slip read shows. One look-alike letter off hers ('U' read as 'V', on a slip
#: scored genuine or not at all) is the engine's 'partial', an amber Name; another person's is red.
AMBER_SLIP_NAME = 'ARVN KUMAR A/L MUTHU'
#: Synthetic typed results and the slip / STPM rows that match them, so every other chip is green and the
#: card's points are the identity tie's alone (the grades of test_slip_check_matrix).
_SPM_TYPED = {'bm': 'A', 'eng': 'A', 'math': 'A', 'hist': 'B', 'phy': 'A'}
_SPM_ROWS = [{'subject': s, 'grade': g} for s, g in (('BAHASA MELAYU', 'A'), ('BAHASA INGGERIS', 'A'),
                                                      ('MATEMATIK', 'A'), ('SEJARAH', 'B'), ('FIZIK', 'A'))]
_STPM_ROWS = [{'subject': s, 'grade': g} for s, g in (('PENGAJIAN AM', 'A'), ('MATEMATIK (T)', 'A-'),
                                                       ('FIZIK', 'A-'), ('KIMIA', 'B+'))]
_HELD = {'spm_slip': dict(exam_type='spm', results_exam_type='spm', grades=_SPM_TYPED),
         'stpm': dict(exam_type='stpm', results_exam_type='stpm', grades=_SPM_TYPED, stpm_cgpa=3.67,
                      stpm_grades={'PA': 'A', 'MATH_T': 'A-', 'PHYSICS': 'A-', 'CHEMISTRY': 'B+'},
                      completed_qualifications=['spm', 'stpm'])}
_READ = {'spm_slip': dict(exam='SIJIL PELAJARAN MALAYSIA 2024', results=_SPM_ROWS),
         'stpm': dict(exam='SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2025', cgpa='3.67', cgpa_label='PNGK',
                      results_kind_detected='stpm', results=_STPM_ROWS)}


def _stamped_vf(candidate, nric, source='label', stamped=True, **fields):
    """A stored slip / STPM read; ``stamped``: the slip IC reader (TD-1044 part A) took part in it."""
    from apps.scholarship.slip_ic import SLIP_IC_READER_VERSION, SOURCE_KEY, STAMP_KEY
    vf = {'fields': dict({'candidate_name': candidate, 'nric': nric}, **fields), 'warnings': [], 'error': '',
          'student_verdict': 'ok' if candidate == STUDENT_NAME.upper() else 'name_mismatch',
          'authenticity': {'status': 'genuine'}}
    if stamped:
        vf.update({STAMP_KEY: SLIP_IC_READER_VERSION, SOURCE_KEY: source})
    return vf


class RealSlipIcBandTests(TestCase):
    """TD-1044 part B on the REAL path, no mocks of the chip path: a stored SPM slip / STPM result read
    stamped by the slip IC reader, the serializer's ``student_slip_check`` / ``student_higher_check``,
    ``card_chips.slip_entry`` / ``higher_entry`` and ``card_points``. A green IC No keeps its own weight, so
    Name red costs 3 (Probable) where it cost 6 (Can't verify) while the IC was not captured; a grey IC No
    (here an unstamped older read) still moves its weight onto Name, as today. Her typed results match the
    read, so every other chip is green and the card's points are the Name and IC No chips'."""

    def _entry(self, kind, candidate, nric, **kw):
        student = make_student(name=STUDENT_NAME, nric=STUDENT_NRIC, **_HELD[kind])
        app = make_application('shortlisted', student=student)
        vf = _stamped_vf(candidate, nric, **kw, **_READ[kind])
        if kind == 'spm_slip':
            doc = create_document(app, 'results_slip', storage_path='test/slip.jpg',
                                  vision_run_at=timezone.now(), vision_fields=vf)
            return card_chips.slip_entry(doc, card_chips._serializer())
        doc = create_document(app, 'higher_results', results_kind='stpm', storage_path='test/hr.jpg',
                              vision_run_at=timezone.now(), vision_fields=vf)
        return card_chips.higher_entry(doc, card_chips._serializer())

    def _tie(self, entry):
        """``(Name row, IC No row, points, band)`` of the whole card (one document), after checking every
        chip other than Name and IC No is green."""
        rows = _rows(entry)
        others = {f: r[1] for f, r in rows.items() if f not in ('name', 'ic')}
        self.assertTrue(others and set(others.values()) == {G}, others)
        score = C.card_score([[entry]])
        return rows['name'][:2], rows['ic'], score['points'], score['band']

    def test_ic_green_name_red_is_3_probable(self):
        for kind in ('spm_slip', 'stpm'):
            with self.subTest(kind=kind):
                entry = self._entry(kind, OTHER_NAME, STUDENT_NRIC)
                self.assertEqual(entry['track'], kind)
                self.assertEqual(self._tie(entry), (('name', RED), ('ic', G, 'match'), 3, PROBABLE))

    def test_ic_green_name_amber_is_1_certain(self):
        for kind in ('spm_slip', 'stpm'):
            with self.subTest(kind=kind):
                entry = self._entry(kind, AMBER_SLIP_NAME, STUDENT_NRIC.replace('-', ''), source='parser')
                self.assertEqual(self._tie(entry), (('name', A), ('ic', G, 'match'), 1, CERTAIN))

    def test_ic_red_name_red_is_6_cant_verify(self):
        for kind in ('spm_slip', 'stpm'):
            with self.subTest(kind=kind):
                entry = self._entry(kind, OTHER_NAME, OTHER_NRIC)
                self.assertEqual(self._tie(entry), (('name', RED), ('ic', RED, 'mismatch'), 6, UNVERIFIABLE))

    def test_ic_red_name_green_is_3_probable(self):
        """Review 1.9 round 3: a wrong IC on the slip beside her own name costs the IC No's 3 alone."""
        for kind in ('spm_slip', 'stpm'):
            with self.subTest(kind=kind):
                entry = self._entry(kind, STUDENT_NAME.upper(), OTHER_NRIC)
                self.assertEqual(self._tie(entry), (('name', G), ('ic', RED, 'mismatch'), 3, PROBABLE))

    def test_ic_red_name_amber_is_4_unsure(self):
        """Review 1.9 round 3: a wrong IC beside a look-alike name: 3 + 1 = 4."""
        for kind in ('spm_slip', 'stpm'):
            with self.subTest(kind=kind):
                entry = self._entry(kind, AMBER_SLIP_NAME, OTHER_NRIC)
                self.assertEqual(self._tie(entry), (('name', A), ('ic', RED, 'mismatch'), 4, UNSURE))

    def test_grey_ic_name_red_is_6_as_today(self):
        """An unstamped (older) read holding her own IC, and a stamped read with an unlabelled number
        that differs: grey slip_ic_not_captured, the weight moves onto Name (2 x 3 = 6)."""
        for kind in ('spm_slip', 'stpm'):
            for nric, kw in ((STUDENT_NRIC, {'stamped': False}), (OTHER_NRIC, {'source': 'only'})):
                with self.subTest(kind=kind, **kw):
                    entry = self._entry(kind, OTHER_NAME, nric, **kw)
                    self.assertEqual(self._tie(entry),
                                     (('name', RED), ('ic', N, SLIP_IC_NOT_CAPTURED), 6, UNVERIFIABLE))


def _pre_ida_effective_weights(rows, track):
    """A LITERAL copy of card_points.effective_weights before idA (f0ffcb74c^), kept here so the report's
    old-rule patch is checked against the real old code, not against hand-written answers."""
    weights = dict(C.WEIGHTS[track])
    status = {r[0]: r[1] for r in rows}
    ic_key = next((k for k in C._IC_KEYS if k in weights), None)
    if ic_key and 'name' in weights and status.get(ic_key, 'unknown') == 'unknown':
        weights['name'] += weights.pop(ic_key)
    return weights


def _pre_ida_doc_points(rows, track):
    """card_points.doc_points before idA (f0ffcb74c^), on the literal copy above."""
    weights = _pre_ida_effective_weights(rows, track)
    return sum(C.chip_cost(r[1], weights.get(r[0], 0)) for r in rows)


class BandShiftIcWeightMoveTests(SimpleTestCase):
    def test_the_old_rule_moves_for_any_grey_ic_no(self):
        e = _entry('ic', 'ic_no', A, N)
        with mock.patch.object(C, '_no_ic_number', R._pre_ida_no_ic_number):
            self.assertEqual(C.entry_points(e), 2)
        self.assertEqual(C.entry_points(e), 1)

    def test_the_old_rule_matches_pre_ida_on_every_track(self):
        """Review r2 nit 4: the patched-in old rule against a LITERAL copy of the pre-idA rule
        (git show f0ffcb74c^:halatuju_api/apps/scholarship/card_points.py, effective_weights), over every
        row shape: IC No absent, grey with each reason, coloured, with and without each entry flag."""
        reasons = ('', 'not_read', 'not_printed', SLIP_IC_NOT_CAPTURED, 'unreadable', 'mismatch', 'match')
        flag_sets = ({},) + tuple({f: True} for f in C.NO_IC_FLAGS) + ({f: True for f in C.NO_IC_FLAGS},)
        for track, ic_key in (('ic', 'ic_no'), ('spm_slip', 'ic'), ('stpm', 'ic'), ('higher', 'ic'),
                              ('offer', 'ic_no')):
            shapes = [_entry(track, ic_key, name, None) for name in (G, A, RED, N)]
            shapes += [_entry(track, ic_key, name, ic, reason) for name in (G, A, RED, N)
                       for ic in (G, A, RED, N) for reason in reasons]
            for shape in shapes:
                for flags in flag_sets:
                    e = dict(shape, **flags)
                    no_ic_flag = any(e.get(f) for f in C.NO_IC_FLAGS)
                    with self.subTest(track=track, rows=e['rows'], flags=flags), \
                            mock.patch.object(C, '_no_ic_number', R._pre_ida_no_ic_number):
                        self.assertEqual(C.effective_weights(e['rows'], track, no_ic_flag),
                                         _pre_ida_effective_weights(e['rows'], track))
                        self.assertEqual(C.entry_points(e), _pre_ida_doc_points(e['rows'], track))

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
