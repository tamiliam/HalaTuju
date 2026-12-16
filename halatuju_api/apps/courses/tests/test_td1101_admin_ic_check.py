"""TD-1101: the Django admin's student profile form checks a changed IC number.

Before, `StudentProfileAdmin` saved any IC number, so the age rule (`ic_age.py`) and the date check
did not reach a staff edit. Its form now runs `profile_claim.validate_nric` on a CHANGED number.
Made-up numbers only (0000 serials); the ages are counted from the Malaysian date of the test run.
"""
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory, TestCase
from django.utils import timezone

from apps.courses.admin import StudentProfileAdmin
from apps.courses.models import StudentProfile


def _ic(age_years, place='14'):
    """A made-up IC for someone born on 1 January, `age_years` calendar years ago."""
    year = timezone.localdate().year - age_years
    return f'{year % 100:02d}0101-{place}-0000'


class TestAdminIcCheck(TestCase):

    def setUp(self):
        self.profile = StudentProfile.objects.create(
            supabase_user_id='td1101-made-up', name='Made Up Student', nric=_ic(20))
        model_admin = StudentProfileAdmin(StudentProfile, AdminSite())
        self.form_class = model_admin.get_form(RequestFactory().get('/'), self.profile, change=True)

    def _nric_errors(self, nric):
        form = self.form_class(data={'nric': nric}, instance=self.profile)
        form.is_valid()
        return form.errors.get('nric')

    def test_a_number_with_no_real_date_is_refused(self):
        errors = self._nric_errors('051332-14-0000')        # month 13
        self.assertEqual(errors, ['Invalid NRIC: date portion is not valid'])

    def test_a_number_outside_the_age_range_is_refused(self):
        for age in (40, 10):
            with self.subTest(age=age):
                self.assertEqual(self._nric_errors(_ic(age)),
                                 ['IC number must belong to a student aged 15-25'])

    def test_a_badly_shaped_number_is_refused(self):
        self.assertEqual(self._nric_errors('12345'), ['Invalid NRIC format'])

    def test_a_valid_number_is_accepted(self):
        self.assertIsNone(self._nric_errors(_ic(18)))

    def test_an_unchanged_number_is_not_checked_again(self):
        """A student who has since turned 26 keeps the number; staff can still edit the rest."""
        StudentProfile.objects.filter(pk=self.profile.pk).update(nric=_ic(40))
        self.profile.refresh_from_db()
        self.assertIsNone(self._nric_errors(_ic(40)))

    def test_the_form_is_wired_to_the_admin(self):
        from apps.courses.admin import StudentProfileAdminForm
        self.assertTrue(issubclass(self.form_class, StudentProfileAdminForm))
