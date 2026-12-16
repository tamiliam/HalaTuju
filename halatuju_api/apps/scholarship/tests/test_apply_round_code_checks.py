"""An apply that names a round code (cohort_code) gets the same checks as the default path.

TD-1244: the default path only offers a round that is itself active (`resolve_open_cohort`
filters `is_active=True`); a round code skipped that, so a switched-off round still took a NEW
application. It is now refused 409 `applications_closed`, like a closed round (TD-607 style).

TD-1245: when both a round code and a `programme_code` are sent, the round must belong to that
programme (a retired alias of it counts). A mismatch is refused 400 `cohort_programme_mismatch`
and nothing is written (lead ruling 2026-12-17).
"""
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.courses.models import PartnerOrganisation, StudentProfile
from apps.scholarship.models import (
    Programme, ProgrammeCodeAlias, ScholarshipApplication, ScholarshipCohort,
)
from apps.scholarship.tests.test_api import TEST_JWT_SECRET, _make_token

URL = '/api/v1/scholarship/applications/'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestARoundCodeGetsTheRoundsOwnChecks(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.org_a = PartnerOrganisation.objects.create(code='tenant-a', name='Tenant A')
        self.org_b = PartnerOrganisation.objects.create(code='tenant-b', name='Tenant B')
        for org, prog_code, cohort_code in (
            (self.org_a, 'tenant-a-bursary', 'a-2026'),
            (self.org_b, 'tenant-b-bursary', 'b-2026'),
        ):
            prog = Programme.objects.create(organisation=org, code=prog_code, name_en=prog_code)
            ScholarshipCohort.objects.create(
                code=cohort_code, name=f'Cohort {cohort_code}', year=2026,
                owning_organisation=org, programme=prog, is_open=True, is_active=True,
            )
        StudentProfile.objects.create(
            supabase_user_id='td1244-user', school='SMK Contoh', name='Test Student',
            nric='030303010101', contact_email='student@example.com',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_make_token("td1244-user")}')

    def _post(self, body):
        return self.client.post(URL, body, format='json')

    # ── TD-1244: the round's own is_active ──────────────────────────────────────────────────
    def test_a_round_code_for_an_inactive_round_is_refused_as_closed(self):
        ScholarshipCohort.objects.filter(code='b-2026').update(is_active=False)
        resp = self._post({'cohort_code': 'b-2026'})
        self.assertEqual((resp.status_code, resp.json().get('code')), (409, 'applications_closed'))
        self.assertFalse(ScholarshipApplication.objects.exists())

    def test_a_round_code_for_an_active_round_still_passes(self):
        ScholarshipCohort.objects.filter(code='a-2026').update(is_active=False)   # the OTHER round
        resp = self._post({'cohort_code': 'b-2026'})
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(ScholarshipApplication.objects.get().owning_organisation_id, self.org_b.id)

    # ── TD-1245: a round code and a programme code must agree ───────────────────────────────
    def test_a_round_code_under_another_programme_is_refused_400(self):
        resp = self._post({'cohort_code': 'a-2026', 'programme_code': 'tenant-b-bursary'})
        self.assertEqual((resp.status_code, resp.json().get('code')),
                         (400, 'cohort_programme_mismatch'))
        self.assertFalse(ScholarshipApplication.objects.exists())

    def test_a_round_code_with_an_unknown_programme_code_is_refused_400(self):
        resp = self._post({'cohort_code': 'a-2026', 'programme_code': 'no-such-gift'})
        self.assertEqual((resp.status_code, resp.json().get('code')),
                         (400, 'cohort_programme_mismatch'))
        self.assertFalse(ScholarshipApplication.objects.exists())

    def test_a_programme_less_round_with_a_programme_code_is_refused_400(self):
        ScholarshipCohort.objects.filter(code='a-2026').update(programme=None)
        resp = self._post({'cohort_code': 'a-2026', 'programme_code': 'tenant-a-bursary'})
        self.assertEqual((resp.status_code, resp.json().get('code')),
                         (400, 'cohort_programme_mismatch'))
        self.assertFalse(ScholarshipApplication.objects.exists())

    def test_a_round_code_and_its_own_programme_code_pass(self):
        resp = self._post({'cohort_code': 'b-2026', 'programme_code': 'tenant-b-bursary'})
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(ScholarshipApplication.objects.get().owning_organisation_id, self.org_b.id)

    def test_a_retired_alias_of_the_rounds_programme_agrees(self):
        ProgrammeCodeAlias.objects.create(
            programme=Programme.objects.get(code='tenant-b-bursary'), code='tenant-b-old')
        resp = self._post({'cohort_code': 'b-2026', 'programme_code': 'tenant-b-old'})
        self.assertEqual(resp.status_code, 201, resp.content)

    def test_a_round_code_alone_is_unchanged(self):
        resp = self._post({'cohort_code': 'a-2026'})
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(ScholarshipApplication.objects.get().owning_organisation_id, self.org_a.id)
