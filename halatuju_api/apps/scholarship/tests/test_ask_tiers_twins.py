"""Income Sprint 2b, owner item C: a Useful ask that an open Important ask covers is not shown twice.

A reviewer who asks by hand for a document (say the father's EPF) makes an Important officer ask;
the Check 2 Useful ask for the same document may still be open. The student's list hides the
Useful twin (same doc_type, and the same member when the Important ask names one). Display only:
the twin stays open in the database, the reviewer still sees both, and holding is unchanged.
Synthetic data only.
"""
import pathlib
import re
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.scholarship import ask_tiers
from apps.scholarship.models import ResolutionItem
from apps.scholarship.resolution import add_officer_item
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET as _TEST_JWT_SECRET, auth_token as _token, make_application, make_cohort, make_student,
)


def _item(source, code, doc_type, member='', kind='doc'):
    return ResolutionItem(source=source, code=code, kind=kind, doc_type=doc_type, fact='income',
                          params={'household_member': member} if member else {})


def _codes(items):
    return [i.code for i in items]


class TestHideCoveredTwins(SimpleTestCase):
    def test_an_officer_ask_for_the_same_member_hides_the_useful_twin(self):
        items = [_item('officer', 'officer_1', 'epf', 'father'), _item('check2', 'father_epf_missing', 'epf', 'father')]
        self.assertEqual(_codes(ask_tiers.hide_covered_twins(items)), ['officer_1'])

    def test_a_different_member_keeps_the_twin(self):
        items = [_item('officer', 'officer_1', 'epf', 'mother'), _item('check2', 'father_epf_missing', 'epf', 'father')]
        self.assertEqual(_codes(ask_tiers.hide_covered_twins(items)), ['officer_1', 'father_epf_missing'])

    def test_an_ask_with_no_member_covers_every_useful_ask_of_its_type(self):
        items = [_item('check2', 'father_epf_missing', 'epf', 'father'), _item('check2', 'mother_epf_missing', 'epf', 'mother'),
                 _item('officer', 'officer_2', 'epf')]
        self.assertEqual(_codes(ask_tiers.hide_covered_twins(items)), ['officer_2'])

    def test_a_different_document_keeps_the_twin(self):
        items = [_item('officer', 'officer_1', 'salary_slip', 'father'), _item('check2', 'father_epf_missing', 'epf', 'father'),
                 _item('check2', 'water_bill_recheck', 'water_bill')]
        self.assertEqual(_codes(ask_tiers.hide_covered_twins(items)), ['officer_1', 'father_epf_missing', 'water_bill_recheck'])

    def test_an_officer_question_covers_nothing(self):
        # A typed question has no document to cover, even if it carries a doc_type by mistake.
        items = [_item('officer', 'officer_1', 'water_bill', kind='explanation'), _item('check2', 'water_bill_recheck', 'water_bill')]
        self.assertEqual(_codes(ask_tiers.hide_covered_twins(items)), ['officer_1', 'water_bill_recheck'])

    def test_an_important_ask_is_never_hidden(self):
        # Two Important asks for the same document both stay: only a Useful one can be covered.
        items = [_item('officer', 'officer_1', 'salary_slip', 'father'),
                 _item('check2', 'father_income_proof_missing', 'salary_slip', 'father')]
        self.assertEqual(_codes(ask_tiers.hide_covered_twins(items)), ['officer_1', 'father_income_proof_missing'])

    def test_a_useful_ask_alone_stays_and_order_is_kept(self):
        items = [_item('check2', 'water_bill_recheck', 'water_bill'), _item('system', 'ic_missing', 'ic'),
                 _item('check2', 'father_epf_missing', 'epf', 'father')]
        self.assertEqual(_codes(ask_tiers.hide_covered_twins(items)), ['water_bill_recheck', 'ic_missing', 'father_epf_missing'])


class TestOnlyTheStudentListHidesTwins(SimpleTestCase):
    """Tone, order and fold only: the student list view is the one caller (no verdict, hold or gate)."""

    def test_only_the_student_list_view_calls_it(self):
        root = pathlib.Path(ask_tiers.__file__).resolve().parent
        callers = set()
        for path in root.rglob('*.py'):
            if 'tests' in path.parts or 'migrations' in path.parts or path.name == 'ask_tiers.py':
                continue
            if re.search(r'\bhide_covered_twins\b', path.read_text(encoding='utf-8')):
                callers.add(path.relative_to(root).as_posix())
        self.assertEqual(callers, {'views/resolution.py'})


_NO_SYNC = ('apps.scholarship.resolution.sync_resolution_items', 'apps.scholarship.check2_queries.sync_check2_queries',
            'apps.scholarship.resolution.sync_bank_details_item', 'apps.scholarship.resolution.sync_vircle_item')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=_TEST_JWT_SECRET, CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestStudentListHidesTheTwin(TestCase):
    URL = '/api/v1/scholarship/resolution-items/'

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)

    def setUp(self):
        self.client = APIClient()
        self.profile = make_student(supabase_user_id='twin-stu', nric='030101-14-1234', name='Test Student')
        self.app = make_application('profile_complete', cohort=self.cohort, student=self.profile)
        self.app.profile_completed_at = timezone.now()
        self.app.save(update_fields=['profile_completed_at'])
        self.twin = ResolutionItem.objects.create(
            application=self.app, source='check2', code='father_epf_missing', fact='income', kind='doc',
            doc_type='epf', params={'household_member': 'father'}, status='open')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("twin-stu")}')
        for target in _NO_SYNC:
            p = patch(target)
            p.start()
            self.addCleanup(p.stop)

    def _open_codes(self):
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200)
        return [i['code'] for i in r.json()['open']]

    def test_the_useful_ask_shows_until_a_reviewer_asks_for_the_same_document(self):
        self.assertEqual(self._open_codes(), ['father_epf_missing'])
        add_officer_item(self.app, kind='doc', prompt="Please upload your father's EPF statement.",
                         admin_email='o@example.org', doc_type='epf', fact='income', household_member='father')
        self.assertEqual(self._open_codes(), ['officer_1'])
        # Display only: the twin is still open in the database.
        self.twin.refresh_from_db()
        self.assertEqual(self.twin.status, 'open')

    def test_a_request_for_another_member_keeps_the_twin(self):
        add_officer_item(self.app, kind='doc', prompt="Please upload your mother's EPF statement.",
                         admin_email='o@example.org', doc_type='epf', fact='income', household_member='mother')
        self.assertEqual(sorted(self._open_codes()), ['father_epf_missing', 'officer_1'])

    def test_a_resolved_officer_ask_covers_nothing(self):
        officer = add_officer_item(self.app, kind='doc', prompt='Please upload the EPF statement.',
                                   admin_email='o@example.org', doc_type='epf', fact='income')
        ResolutionItem.objects.filter(pk=officer.pk).update(status='resolved')
        self.assertEqual(self._open_codes(), ['father_epf_missing'])
