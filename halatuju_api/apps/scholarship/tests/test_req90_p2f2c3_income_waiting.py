"""Request #90 P2f2c3: the Income card and a document that is not read yet, or that OUR service failed on.

Key document v1.3 (halatuju_api/docs/card-points-system.html), line 95: "A document still being read gives no
colour. The card shows Waiting. It never blocks." So such a document never makes another chip red and never
makes the card Can't verify by itself. A document our reader did read and could not make out stays as lines 90
and 660 say (red), and a missing one counts as all red. Synthetic data only."""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.card_chips_income import income_card_input
from apps.scholarship.card_points_income import _weighted_rows, income_card_score, scored_entries
from apps.scholarship.fact_bands import CERTAIN, UNVERIFIABLE
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import make_application, make_cohort, make_student
from apps.scholarship.verdict_engine import build_verdict
from apps.scholarship.verdict_income_salary import NOT_ON_CERTAIN

FATHER, FATHER_NRIC = 'RAMAN A/L SIVA', '000101-14-1111'
SERVICE = '503 Service Unavailable'
ROUTES = {'STR': 'str', 'payslip': 'salary_slip', 'informal': 'income_support_doc'}
#: state -> is it ours to finish (Waiting)? ``ours`` is our service's stored error.
STATES = {'read': False, 'reading': True, 'ours': True, 'unreadable': False, 'missing': False}


def _read_fields(doc_type):
    today = timezone.localdate()
    return {
        'str': {'recipient_name': FATHER, 'recipient_nric': FATHER_NRIC, 'status': 'Lulus',
                'year': str(today.year), 'source_type': 'semakan_status'},
        'salary_slip': {'name': FATHER, 'nric': FATHER_NRIC, 'period': today.strftime('%m/%Y'),
                        'gross_income': 'RM1,500'},
        'income_support_doc': {'name': FATHER, 'nric': FATHER_NRIC, 'amount': 'RM900', 'kind': 'community_letter',
                               'issuer': 'JKKK KAMPUNG CONTOH', 'issuer_header': 'JKKK KAMPUNG CONTOH',
                               'approver_name': 'ALI BIN ABU', 'approver_title': 'KETUA KAMPUNG',
                               'has_signature': 'yes', 'has_stamp': 'yes', 'has_stamp_or_signature': 'stamp'},
    }[doc_type]


class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='wait', name='B40', year=2026, per_capita_ceiling=1584)

    def _case(self, route, proof='read', ic='read', **kw):
        student = make_student(name='ANIS A/P RAMAN', nric='030303-14-0211', household_size=4)
        app = make_application('shortlisted', cohort=self.cohort, student=student,
                               income_route='str' if route == 'STR' else 'salary', income_earner='father',
                               father_occupation='hawker' if route == 'informal' else 'clerk',
                               income_working_members=['father'], **kw)
        self._ic(app, ic)
        self._proof(app, ROUTES[route], proof)
        return app

    def _ic(self, app, state, error=None):
        if state == 'missing':
            return
        read = state == 'read'
        ApplicantDocument.objects.create(
            application=app, doc_type='parent_ic', household_member='father', storage_path=f'x/ic/{app.pk}',
            vision_run_at=None if state == 'reading' else timezone.now(), vision_name=FATHER if read else '',
            vision_nric=FATHER_NRIC if read else '', vision_error=error or (SERVICE if state == 'ours' else ''))

    def _proof(self, app, doc_type, state):
        if state == 'missing':
            return
        vision = {'read': {'fields': _read_fields(doc_type), 'student_verdict': 'ok', 'warnings': [], 'error': ''},
                  'reading': {},
                  'ours': {'fields': {}, 'student_verdict': 'review_manually', 'warnings': [], 'error': SERVICE},
                  'unreadable': {'fields': {}, 'student_verdict': 'unreadable', 'warnings': [], 'error': ''}}[state]
        ApplicantDocument.objects.create(
            application=app, doc_type=doc_type, household_member='father', storage_path=f'x/{doc_type}/{app.pk}',
            vision_run_at=None if state == 'reading' else timezone.now(), vision_fields=vision)

    def _fact(self, app):
        return next(f for f in build_verdict(app) if f['fact'] == 'income')

    def _reds(self, app):
        """The scored chips that are red: {(document, chip)}; a missing document is (document, 'missing')."""
        out = set()
        for route in income_card_input(app):
            for e in scored_entries(route):
                out |= {(e.get('doc'), 'missing')} if e['missing'] else {
                    (e.get('doc'), r[0]) for r in _weighted_rows(e) if r[1] == 'not'}
        return out


class MixSweepTests(_Base):
    def test_a_waiting_document_never_reddens_another_chip_or_blocks_the_card(self):
        seen = 0
        for route, doc_type in ROUTES.items():
            for proof, proof_waits in STATES.items():
                for ic, ic_waits in STATES.items():
                    if not (proof_waits or ic_waits):
                        continue
                    with self.subTest(route=route, proof=proof, ic=ic):
                        app = self._case(route, proof, ic)
                        # the same case with the waiting documents fully read: what is red then is another
                        # document's own red; nothing may be added by the waiting.
                        done = self._case(route, 'read' if proof_waits else proof, 'read' if ic_waits else ic)
                        self.assertLessEqual(self._reds(app), self._reds(done))
                        before, after = income_card_score(income_card_input(app)), income_card_score(
                            income_card_input(done))
                        self.assertTrue(before['waiting'])
                        if after['band'] != UNVERIFIABLE:
                            self.assertNotEqual(before['band'], UNVERIFIABLE)
                            self.assertNotEqual(self._fact(app)['status'], 'gap')
                        self.assertNotEqual(self._fact(app)['status'], 'verified')     # Waiting is never Certain
                        seen += 1
        self.assertEqual(seen, 3 * 16)

    def test_the_settled_states_keep_their_colours(self):
        for route in ROUTES:
            for proof, ic in (('unreadable', 'read'), ('missing', 'read'), ('read', 'unreadable'),
                              ('read', 'missing')):
                with self.subTest(route=route, proof=proof, ic=ic):
                    app = self._case(route, proof, ic)
                    self.assertEqual((self._fact(app)['status'], self._fact(app)['band']), ('gap', UNVERIFIABLE))


class EarnerIcOurFaultTests(_Base):
    def test_our_error_waits_and_a_bad_file_is_red(self):
        for error, waits in ((SERVICE, True), ('429 quota exceeded', True), ('pdf_render_busy', True),
                             ('Bad image data.', False), ('pdf_password', False), ('pdf_gate_refused', False)):
            with self.subTest(error=error):
                app = self._case('payslip', ic='missing')
                self._ic(app, 'ours', error)
                score = income_card_score(income_card_input(app))
                self.assertEqual((score['points'], score['band'] == UNVERIFIABLE), (0, False) if waits else (6, True))
                if waits:
                    self.assertTrue(score['waiting'])

    def test_the_identity_card_and_the_earner_card_share_one_rule(self):
        from types import SimpleNamespace
        from apps.scholarship import card_chips
        from apps.scholarship.read_errors import is_ic_service_error
        for error in ('', None, SERVICE, '429 quota exceeded', 'Bad image data.', 'InventedError'):
            with self.subTest(error=error):
                doc = SimpleNamespace(vision_error=error, vision_nric='', vision_name='', vision_run_at=None)
                self.assertEqual(bool(card_chips.ic_service_down(doc)), is_ic_service_error(error))


class CertainCardReasonTests(_Base):
    """Item 7: an open reason never argues with the points band."""

    def test_no_certain_card_carries_an_unsure_or_probable_line(self):
        certain = 0
        for route in ROUTES:
            for size in (1, 4, 8):                                 # near the line, under it, far under it
                for extra in (None, 'str', 'salary_slip'):
                    for declared in ({}, {'father': 1500}):
                        for tapped in ('str', 'salary', ''):
                            app = self._case(route, income_declared=declared)
                            app.profile.household_size = size
                            app.profile.save()
                            app.income_route = tapped
                            app.save()
                            if extra and extra != ROUTES[route]:
                                self._proof(app, extra, 'read')
                            fact = self._fact(app)
                            if fact['band'] != CERTAIN:
                                continue
                            certain += 1
                            with self.subTest(route=route, size=size, extra=extra, tapped=tapped):
                                codes = {i['code'] for i in fact['evidence'] + fact['unresolved']}
                                self.assertFalse(codes & NOT_ON_CERTAIN)
                                self.assertFalse({c for c in codes if c.endswith(('_unsure', '_probable'))})
        self.assertGreater(certain, 20)

    def test_a_declared_amount_alone_is_probable_and_says_so(self):
        fact = self._fact(self._case('informal'))
        self.assertEqual(fact['status'], 'review')
        self.assertIn('income_declared_probable', [i['code'] for i in fact['unresolved']])
