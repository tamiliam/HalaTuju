"""TD-1375: the officer's document row names its own upload slot, and the grant screen serves only slots the
grant POST takes.

* The officer's document payload (`sgd_conversion.AdminApplicantDocumentSerializer`) serves the stored
  `request_code`, so the cockpit matches an officer request's live copy (`officer_N`) and a funded student's
  semester slip (`in_programme`) to their own slots, not to the student's blank-code slot. The student's
  payload does not gain it.
* The grant GET (`upload_grants._with_can_grant`) asks the POST's own type-and-member check (`_slot_ok`): a
  slot stored with a type or member outside the allowed values is served as not open, and the POST answers
  `bad_slot` for it.
"""
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, DocumentSlotReplaces, ResolutionItem
from apps.scholarship.results_review import SLIP_REQUEST_CODE
from apps.scholarship.serializers import ApplicantDocumentSerializer
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org,
)

APPS = '/api/v1/admin/scholarship/applications/'
REASON = 'The payslip is cut off at the bottom.'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = make_org()
        cls.cohort = make_cohort(owning_organisation=org)
        cls.reviewer = make_admin('reviewer', owning_org=org)
        cls.manager = make_admin('org_admin', owning_org=org)

    def case(self, stage='interviewing'):
        return make_application(stage, cohort=self.cohort, reviewer=self.reviewer)

    def slots(self, app):
        resp = authed_client(self.manager).get(f'{APPS}{app.id}/documents/allow-more/')
        self.assertEqual(resp.status_code, 200, resp.content[:200])
        return resp.json()['slots']


class TestTheOfficerRowNamesItsRequestCode(_Base):
    def test_the_case_detail_serves_each_documents_request_code(self):
        app = self.case()
        ResolutionItem.objects.create(application=app, code='officer_3', doc_type='salary_slip', kind='doc',
                                      source='officer', status='open', prompt='The March payslip, please.',
                                      params={'household_member': 'father'})
        own = ApplicantDocument.objects.create(application=app, doc_type='salary_slip', household_member='father',
                                               storage_path='own')
        asked = ApplicantDocument.objects.create(application=app, doc_type='salary_slip',
                                                 household_member='father', request_code='officer_3',
                                                 storage_path='asked')
        resp = authed_client(self.manager).get(f'{APPS}{app.id}/')
        self.assertEqual(resp.status_code, 200, resp.content[:200])
        codes = {d['id']: d.get('request_code') for d in resp.json()['documents']}
        self.assertEqual((codes[own.id], codes[asked.id]), ('', 'officer_3'))

    def test_a_funded_students_semester_slip_serves_its_in_programme_code(self):
        app = self.case('maintenance')
        slip = ApplicantDocument.objects.create(application=app, doc_type='semester_result',
                                                request_code=SLIP_REQUEST_CODE, storage_path='slip')
        docs = authed_client(self.manager).get(f'{APPS}{app.id}/').json()['documents']
        self.assertEqual([d.get('request_code') for d in docs if d['id'] == slip.id], [SLIP_REQUEST_CODE])

    def test_the_students_own_payload_does_not_gain_it(self):
        app = self.case()
        doc = ApplicantDocument.objects.create(application=app, doc_type='salary_slip', household_member='father',
                                               request_code='officer_3', storage_path='asked')
        self.assertNotIn('request_code', ApplicantDocumentSerializer(doc).data)


class TestAStoredSlotOutsideTheAllowedValuesIsNotOpen(_Base):
    def stored(self, app, doc_type, member):
        DocumentSlotReplaces.objects.create(application=app, doc_type=doc_type, household_member=member,
                                            request_code='', uploads=4, last_upload_at=timezone.now())

    def post(self, app, doc_type, member):
        return authed_client(self.manager).post(
            f'{APPS}{app.id}/documents/allow-more/',
            {'doc_type': doc_type, 'household_member': member, 'request_code': '', 'extra': 1, 'reason': REASON},
            format='json')

    def test_an_unknown_type_is_served_not_open_and_the_post_answers_bad_slot(self):
        app = self.case()
        self.stored(app, 'not_a_type', '')
        self.stored(app, 'salary_slip', 'father')   # a good slot beside it stays open
        got = {s['doc_type']: s for s in self.slots(app)}
        self.assertEqual((got['not_a_type']['grant_open'], got['not_a_type']['can_grant']), (False, False))
        self.assertEqual((got['salary_slip']['grant_open'], got['salary_slip']['can_grant']), (True, True))
        resp = self.post(app, 'not_a_type', '')
        self.assertEqual((resp.status_code, resp.json()['code']), (400, 'bad_slot'))

    def test_an_unknown_member_is_served_not_open_and_the_post_answers_bad_slot(self):
        app = self.case()
        self.stored(app, 'salary_slip', 'cousin')
        slot = self.slots(app)[0]
        self.assertEqual((slot['household_member'], slot['grant_open'], slot['can_grant']), ('cousin', False, False))
        resp = self.post(app, 'salary_slip', 'cousin')
        self.assertEqual((resp.status_code, resp.json()['code']), (400, 'bad_slot'))
