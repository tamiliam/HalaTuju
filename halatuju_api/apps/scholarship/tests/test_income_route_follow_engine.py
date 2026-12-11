"""Request #88 Part 2, Rule 3 on the REAL income engine (review R3 round 3, S3): no mocks on the STR or
the salary side. The households are TD-309's shapes (``test_str_ic_slots.SHAPES``): a private-sector
father, a homemaker mother, the STR's recipient varying. Invented names; test ICs 030303 / 000101 only.
"""
from apps.scholarship.income_engine import effective_working_members
from apps.scholarship.income_route_follow import align_route_to_documents
from apps.scholarship.models import Consent, ScholarshipApplication
from apps.scholarship.services import reconcile_income_route
from apps.scholarship.tests.factories import create_document
from apps.scholarship.tests.test_family_earners_stamp import _slip_with_pay
from apps.scholarship.tests.test_str_ic_slots import StrIcSlotsBase


def _consent(app):
    Consent.objects.create(application=app, version='t', granted_by='guardian',
                           guardian_name='Parent', is_active=True)


def _row(app):
    return ScholarshipApplication.objects.get(pk=app.pk)


class TestRouteOnTheRealEngine(StrIcSlotsBase):

    def _household(self, shape, *, consented):
        app = self.build(shape, state='shortlisted')
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        if consented:
            _consent(app)
        return _row(app)

    def test_before_consent_an_str_waiting_on_her_ic_holds_the_route(self):
        """Round 2: the mother's STR waits on her IC; before consent the route stays STR."""
        app = self._household('mother_missing', consented=False)
        self.assertEqual(align_route_to_documents(app, by='test'), 'str')
        self.assertEqual(_row(app).income_route, 'str')

    def test_from_consent_the_rule_stands_and_the_father_s_payslip_moves_it_to_salary(self):
        """Round 3, B1: a card the family never sends cannot hold the route after consent."""
        for consented, call in ((True, lambda a: align_route_to_documents(a, by='test')),
                                (False, lambda a: reconcile_income_route(a, by='auto_consent'))):
            with self.subTest(consented=consented):
                app = self._household('mother_missing', consented=consented)
                self.assertEqual(call(app), 'salary')
                row = _row(app)     # a roster case: the list is worked out, never stored
                self.assertEqual((row.income_route, effective_working_members(row), row.status),
                                 ('salary', ['father'], 'shortlisted'))

    def test_a_stranger_s_str_with_a_payslip_goes_to_salary_without_the_homemaker(self):
        """No hold (every IC on file and read); the homemaker mother on her IC alone stays out."""
        app = self._household('true_stranger', consented=False)
        self.assertEqual(align_route_to_documents(app, by='test'), 'salary')
        self.assertEqual(effective_working_members(_row(app)), ['father'])

    def test_the_family_s_own_str_keeps_the_route(self):
        app = self._household('own', consented=True)
        self.assertEqual(align_route_to_documents(app, by='test'), 'str')
        self.assertEqual(_row(app).income_route, 'str')

    def test_an_str_not_read_yet_holds_the_route_even_after_consent(self):
        """Round 3, S1: an STR whose read is still ours to finish never flips the route."""
        app = self.build(None, state='shortlisted')
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        create_document(application=app, doc_type='str', storage_path=f'fake/str/{app.id}',
                        vision_fields={})
        _consent(app)
        self.assertEqual(align_route_to_documents(_row(app), by='test'), 'str')
        self.assertEqual(_row(app).income_route, 'str')
