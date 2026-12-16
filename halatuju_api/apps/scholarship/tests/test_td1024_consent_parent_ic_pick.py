"""TD-1024: a minor's consent holds the guardian's typed name and NRIC against ONE parent IC, and a brother's or
sister's earner IC is not that IC while a parent's is on file.

Before, the view took the first readable ``parent_ic`` in the model's order (newest upload first). The salary route
tags a sibling's IC ``parent_ic`` too, so when the brother's was the newest he could type his own name and NRIC,
call himself the father, and pass.
"""
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.scholarship.models import ApplicantDocument, Consent
from apps.scholarship.tests import test_consent as base
from apps.scholarship.tests.factories import TEST_JWT_SECRET, make_application, make_cohort, make_student

MINOR = 'td1024-minor'
CONSENT = '/api/v1/scholarship/consent/'
BROTHER_NRIC = '030303-14-0003'


def _consent_parent_ic(docs):
    """Imported here, so the wire tests below still run (and fail) against a view without the helper."""
    from apps.scholarship.views.consent import _consent_parent_ic as pick
    return pick(docs)


def _ic(pk, member='', *, read=True, error=''):
    """An unsaved parent IC row for the pick itself (no database)."""
    return ApplicantDocument(pk=pk, doc_type='parent_ic', household_member=member,
                             vision_run_at=timezone.now() if read else None, vision_error=error)


class ThePick(TestCase):
    def test_a_siblings_ic_is_not_picked_while_a_parents_is_on_file(self):
        for member in ('brother', 'sister'):
            for parent in ('', 'father', 'mother', 'guardian'):
                docs = [_ic(2, member), _ic(1, parent)]          # the sibling's is the newer upload
                self.assertEqual(_consent_parent_ic(docs).pk, 1, (member, parent))

    def test_among_the_rest_the_first_in_the_models_order_still_wins(self):
        """Unchanged: the rows come newest first (SNAPSHOT_ORDER) and the first readable one wins."""
        self.assertEqual(_consent_parent_ic([_ic(3, 'mother'), _ic(2, 'father'), _ic(1, '')]).pk, 3)
        self.assertEqual(_consent_parent_ic([_ic(4, 'sister'), _ic(3, 'brother'), _ic(2, 'father'),
                                             _ic(1, 'mother')]).pk, 2)
        self.assertEqual(_consent_parent_ic([_ic(2, 'sister'), _ic(1, 'brother')]).pk, 2)

    def test_a_siblings_ic_alone_is_still_read_and_an_unread_one_never(self):
        self.assertEqual(_consent_parent_ic([_ic(1, 'brother')]).pk, 1)
        self.assertEqual(_consent_parent_ic([_ic(1, 'brother'), _ic(2, 'father', read=False)]).pk, 1)
        self.assertEqual(_consent_parent_ic([_ic(1, 'brother'), _ic(2, 'father', error='x')]).pk, 1)
        self.assertIsNone(_consent_parent_ic([_ic(1, 'father', read=False)]))
        self.assertIsNone(_consent_parent_ic([]))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class OverTheWire(TestCase):
    """The consent page and the consent itself, a brother's IC uploaded AFTER the father's (so it is the
    newest row, the one the old read took)."""
    _make_ready = base.TestConsentApi._make_ready
    _str_fields = staticmethod(base.TestConsentApi._str_fields)
    _add_parent_ic_with_ocr = base.TestConsentApi._add_parent_ic_with_ocr

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='td1024', name='B40', year=2026)
        ten_years_ago = (timezone.localdate().year - 10) % 100       # a minor on any run date (no agreed fake is one)
        cls.minor = make_student(supabase_user_id=MINOR, nric=f'{ten_years_ago:02d}0101-14-5678')
        cls.app_minor = make_application('shortlisted', cohort=cls.cohort, student=cls.minor)

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {base._token(MINOR)}')
        self._make_ready(self.app_minor, self.minor, parent_ic=False)
        self._add_parent_ic_with_ocr(nric='000101-14-1234', name='Parent Name')
        self.brother = ApplicantDocument.objects.create(
            application=self.app_minor, doc_type='parent_ic', storage_path='x/pb', household_member='brother',
            vision_nric=BROTHER_NRIC, vision_name='Kumar Aroon', vision_run_at=timezone.now(), vision_error='')

    def _sign(self, name, nric, relationship):
        return self.client.post(CONSENT, {'granted_by': 'guardian', 'guardian_name': name,
                                          'guardian_nric': nric, 'guardian_relationship': relationship},
                                format='json')

    def test_the_page_shows_the_fathers_ic_not_the_brothers(self):
        body = self.client.get(CONSENT).json()
        self.assertEqual((body['parent_ic_vision_name'], body['parent_ic_vision_nric']),
                         ('Parent Name', '000101-14-1234'))

    def test_a_brother_cannot_sign_as_the_father_with_his_own_ic(self):
        r = self._sign('Kumar Aroon', BROTHER_NRIC, 'father')
        self.assertEqual(r.status_code, 400, r.json())
        self.assertIn(r.json()['error'], ('parent_ic_name_mismatch', 'parent_ic_nric_mismatch'))
        self.assertFalse(Consent.objects.filter(application=self.app_minor).exists())

    def test_the_father_still_signs(self):
        r = self._sign('Parent Name', '000101-14-1234', 'father')
        self.assertEqual(r.status_code, 201, r.json())
