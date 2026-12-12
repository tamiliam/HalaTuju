"""Request #90: the cockpit Documents panel draws a results document's chips in the colours the Academic card
scored (key document halatuju_api/docs/card-points-system.html, "Grade and CGPA chips: colour by
consequence"). ONE source: the panel takes the rows of the card's own adapter (``served_card_chips``,
``doc_chips.in_card_colours``). Only the officer's colours move: the reason words, the document pill, the
student's chips, the Academic band and the consent gate stay as they were. Synthetic data only.
"""
import json
import pathlib
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import card_chips as C, doc_chips, doc_chips_student
from apps.scholarship.doc_chips_academic import read_check, v11_higher_rows, v11_slip_rows
from apps.scholarship.fact_bands import RULE_NOT_MET, UNVERIFIABLE
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.services import consent_blockers
from apps.scholarship.tests.factories import create_document, make_application, make_cohort, make_student
from apps.scholarship.tests.test_card_chips import FIVE_CREDITS, read_slip
from apps.scholarship.tests.test_req90_p2b2_review1 import CGPA_ONLY, _read_stpm, _stpm_holder
from apps.scholarship.verdict_engine import build_verdict

FIXTURE = pathlib.Path(__file__).resolve().parent / 'fixtures' / 'doc_chip_parity.json'
RESULTS = ('results_slip', 'higher_results')
VALUES = ('results', 'cgpa')


def _states(chips):
    return {c['key']: c['state'] for c in chips if c['kind'] == 'fact'}


def _served_rows(rows):
    return [{'key': r[0], 'status': r[1], 'reason': r[2]} for r in rows]


def _panel(payload, rule_broken=False):
    """(live chips, panel chips) of one payload, the card rows built by the card's own functions."""
    live, c = doc_chips.chips_for(payload), read_check(payload)
    if c is None:
        return live, doc_chips.in_card_colours(live, [])
    if payload['doc_type'] == 'results_slip':
        rows = v11_slip_rows(payload, c, rule_broken=rule_broken)
    else:
        rows = v11_higher_rows(payload, c, rule_broken=rule_broken, stpm=c.get('kind_held') == 'stpm')
    return live, doc_chips.in_card_colours(live, _served_rows(rows))


def _slip(**check):
    return {'doc_type': 'results_slip', 'vision_fields': {}, 'academic_check': {
        'name': 'match', 'subjects': 'match', 'results': 'match', **check}}


class ColourRuleTests(SimpleTestCase):
    """Each chip of the key document's table, through the real rows."""

    def _value(self, key, payload, **kw):
        live, panel = _panel(payload, **kw)
        self.assertEqual([c['key'] for c in live], [c['key'] for c in panel])         # no chip added or lost
        self.assertEqual([c['reason'] for c in live], [c['reason'] for c in panel])   # our words stay
        return _states(live)[key], _states(panel)[key]

    def _cases(self, reason):
        out = []
        for case in json.loads(FIXTURE.read_text(encoding='utf8'))['cases']:
            doc = case['doc']
            if doc.get('doc_type') in RESULTS:
                out += [(case['name'], doc, c['key']) for c in doc_chips.chips_for(doc)
                        if c['key'] in VALUES and c['reason'] == reason]
        self.assertTrue(out, reason)
        return out

    def test_unreadable_results_or_cgpa_is_red(self):
        keys = set()
        for name, doc, key in self._cases('unreadable'):
            with self.subTest(name):
                self.assertEqual(self._value(key, doc), ('amber', 'red'))
                keys.add((doc['doc_type'], key))
        self.assertEqual(keys, {('results_slip', 'results'), ('higher_results', 'results'),
                                ('higher_results', 'cgpa')})

    def test_a_typed_value_that_differs_is_amber_while_the_document_meets_the_rule(self):
        for name, doc, key in self._cases('mismatch'):
            with self.subTest(name):
                self.assertEqual(self._value(key, doc), ('red', 'amber'))

    def test_a_document_that_breaks_the_rule_is_red(self):
        for name, doc, key in self._cases('mismatch'):
            with self.subTest(name):
                self.assertEqual(self._value(key, doc, rule_broken=True), ('red', 'red'))

    def test_still_green_still_amber(self):
        for reason, state in (('match', 'green'), ('unknown_label', 'amber'), ('uncertain', 'amber')):
            for name, doc, key in self._cases(reason):
                with self.subTest(name):
                    self.assertEqual(self._value(key, doc), (state, state))

    def test_every_other_chip_keeps_its_colour(self):
        seen = 0
        for case in json.loads(FIXTURE.read_text(encoding='utf8'))['cases']:
            if case['doc'].get('doc_type') not in RESULTS:
                continue
            live, panel = _panel(case['doc'])
            seen += 1
            with self.subTest(case['name']):
                self.assertEqual([c for c in live if c['key'] not in VALUES],
                                 [c for c in panel if c['key'] not in VALUES])
        self.assertGreater(seen, 20)

    def test_no_rows_leaves_the_chips_as_they_are(self):
        chips = doc_chips.chips_for(_slip(results='mismatch'))
        self.assertEqual(doc_chips.in_card_colours(chips, []), chips)
        self.assertEqual(doc_chips.in_card_colours(chips, None), chips)


class PanelEqualsCardTests(TestCase):
    """End to end: the served panel chips carry the statuses of the entry the card scored."""

    def _app(self, typed='A'):
        keys = ('bm', 'eng', 'math', 'hist', 'sci', 'phy')
        student = make_student(nric='030303-14-0101', grades=dict.fromkeys(keys, typed))
        return make_application('shortlisted', student=student, cohort=make_cohort(criteria=FIVE_CREDITS))

    def _check(self, doc):
        """(panel states, the Academic band); asserts panel == the scored entry, and what must not move."""
        app = doc.application
        app._cached_verdict = build_verdict(app)
        fact = next(f for f in app._cached_verdict if f['fact'] == 'academic')
        inp = C.card_inputs(app, C.verdict_rule_codes(app._cached_verdict))['academic']
        track = 'spm_slip' if doc.doc_type == 'results_slip' else ('stpm', 'higher')
        entry = next(e for r in inp['routes'] for e in r if e['track'] in track and not e['missing'])
        scored = {('ic_no' if r[0] == 'ic' else r[0]): doc_chips.STATES[r[1]] for r in entry['rows']}
        data = AdminApplicantDocumentSerializer(doc).data
        panel = _states(data['chips'])
        self.assertTrue(panel)
        self.assertEqual(panel, {k: scored[k] for k in panel})
        self.assertEqual(set(scored) - set(panel), {'ic_no'})        # the card's own row, no panel chip
        with mock.patch.object(doc_chips, 'in_card_colours', side_effect=lambda chips, _r: chips):
            before = AdminApplicantDocumentSerializer(doc).data
        self.assertEqual(data['chip_pill'], before['chip_pill'])     # the pill keeps its old input
        self.assertEqual([c['reason'] for c in data['chips']], [c['reason'] for c in before['chips']])
        return panel, _states(before['chips']), fact['band']

    def test_a_slip_with_no_grade_read_is_red_on_both(self):
        panel, before, _band = self._check(read_slip(self._app(), []))       # read, but no subject row
        self.assertEqual((before['results'], panel['results']), ('amber', 'red'))

    def test_a_typed_grade_that_differs_is_amber_and_the_rule_still_met(self):
        panel, before, band = self._check(read_slip(self._app(), ['A', 'A', 'A', 'A', 'A', 'B']))
        self.assertEqual((before['results'], panel['results']), ('red', 'amber'))
        self.assertNotIn(band, (RULE_NOT_MET, UNVERIFIABLE))

    def test_a_slip_that_breaks_the_rule_stays_red(self):
        panel, before, band = self._check(read_slip(self._app(), ['D'] * 6))
        self.assertEqual((before['results'], panel['results'], band), ('red', 'red', RULE_NOT_MET))

    def test_a_slip_that_breaks_the_rule_is_red_even_when_she_typed_it_right(self):
        panel, before, band = self._check(read_slip(self._app(typed='D'), ['D'] * 6))
        self.assertEqual((before['results'], panel['results'], band), ('green', 'red', RULE_NOT_MET))

    def test_a_clean_slip_stays_green(self):
        panel, before, _band = self._check(read_slip(self._app(), ['A'] * 6))
        self.assertEqual((before['results'], panel['results']), ('green', 'green'))

    def test_a_failing_pngk_is_red_and_an_older_copy_is_not(self):
        app = _stpm_holder(['A'] * 6)                # the gift asks for a CGPA only, 3.00 or better
        app.cohort.criteria = CGPA_ONLY
        app.cohort.save(update_fields=['criteria'])
        old, new = _read_stpm(app, '2.00'), _read_stpm(app, '2.10')
        slip = read_slip(app, ['A'] * 6)
        app = type(app).objects.get(pk=app.pk)
        app._cached_verdict = build_verdict(app)
        if next(f for f in app._cached_verdict if f['fact'] == 'academic')['band'] != RULE_NOT_MET:
            self.fail('the synthetic case must be Rule not met')
        for doc in (old, new, slip):
            doc.application = app
        s = AdminApplicantDocumentSerializer()
        # Only the copy the card scored: not the older one, and not the slip this rule does not read.
        self.assertEqual([C.scored_rule_broken(d, s) for d in (old, new, slip)], [False, True, False])
        self.assertEqual(_states(AdminApplicantDocumentSerializer(new).data['chips'])['cgpa'], 'red')


class NothingElseMovesTests(TestCase):
    """The colour step is cut or left in: band, consent gate and the student's payload are the same."""

    def test_band_gate_and_student_payload(self):
        app = make_application('shortlisted', cohort=make_cohort(criteria=FIVE_CREDITS))
        for grades in (['A'] * 6, ['D'] * 6):
            doc = read_slip(app, grades)

            def run():
                fresh = type(app).objects.get(pk=app.pk)
                d = fresh.documents.get(pk=doc.pk)
                student = ApplicantDocumentSerializer(d).data
                return (build_verdict(fresh), list(consent_blockers(fresh)), student['chips'],
                        student['chip_pill'], 'card_chips' in student)
            with self.subTest(grades[0]):
                before = run()
                AdminApplicantDocumentSerializer(doc).data        # the officer's read changes nothing stored
                with mock.patch.object(doc_chips, 'in_card_colours', side_effect=AssertionError('officer only')):
                    self.assertEqual(run(), before)
                self.assertFalse(before[4])

    def test_the_students_chips_keep_todays_colours(self):
        chips = doc_chips_student.chips_for(_slip(results='mismatch'))
        self.assertEqual(_states(chips)['results'], 'red')

    def test_a_failed_card_read_serves_todays_chips(self):
        app = make_application('shortlisted', cohort=make_cohort(criteria=FIVE_CREDITS))
        doc = read_slip(app, ['A'] * 6)
        with mock.patch('apps.scholarship.card_chips.served_card_chips', side_effect=ValueError('x')):
            data = AdminApplicantDocumentSerializer(doc).data
        self.assertIsNone(data['card_chips'])
        self.assertTrue(data['chips'])

    def test_a_slip_not_read_yet_stays_grey(self):
        app = make_application('shortlisted', cohort=make_cohort(criteria=FIVE_CREDITS))
        doc = create_document(app, 'results_slip', storage_path='test/slip.jpg', uploaded_at=timezone.now())
        chips = AdminApplicantDocumentSerializer(doc).data['chips']
        self.assertEqual(_states(chips)['results'], 'grey')
        with mock.patch.object(doc_chips, 'in_card_colours', side_effect=lambda before, _rows: before):
            self.assertEqual(AdminApplicantDocumentSerializer(doc).data['chips'], chips)
