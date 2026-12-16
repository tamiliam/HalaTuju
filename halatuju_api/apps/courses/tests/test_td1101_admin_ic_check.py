"""TD-1101: the Django admin's student profile form checks a changed IC number.

Before, `StudentProfileAdmin` saved any IC number, bad dates included. Its form now asks a CHANGED
number to be a well-formed IC with a real birth date, saved in the stored form (YYMMDD-PB-NNNN).
Round 2 (lead's ruling, 2026-12-16): staff must never lose the ability to save a valid IC, so the
student age window is NOT applied, a number typed without dashes is accepted, and a number may not
be changed to blank. Made-up numbers only (0000 serials); the ages are counted from the Malaysian
date of the test run.
"""
from datetime import date
from unittest.mock import patch

from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory, TestCase
from django.utils import timezone

from apps.courses.admin import StudentProfileAdmin
from apps.courses.models import StudentProfile


def _ic(age_years, place='14', dashes=True):
    """A made-up IC for someone born on 1 January, `age_years` calendar years ago."""
    year = timezone.localdate().year - age_years
    sep = '-' if dashes else ''
    return f'{year % 100:02d}0101{sep}{place}{sep}0000'


class TestAdminIcCheck(TestCase):

    def setUp(self):
        self.profile = StudentProfile.objects.create(
            supabase_user_id='td1101-made-up', name='Made Up Student', nric=_ic(20))
        self.model_admin = StudentProfileAdmin(StudentProfile, AdminSite())

    def _form(self, nric, profile=None):
        profile = profile or self.profile
        form_class = self.model_admin.get_form(RequestFactory().get('/'), profile, change=True)
        return form_class(data={'nric': nric}, instance=profile)

    def _nric_errors(self, nric, profile=None):
        form = self._form(nric, profile)
        form.is_valid()
        return form.errors.get('nric')

    def test_a_number_with_no_real_date_is_refused(self):
        errors = self._nric_errors('051332-14-0000')        # month 13
        self.assertEqual(errors, ['Invalid NRIC: date portion is not valid'])

    def test_a_number_with_no_real_date_is_refused_without_dashes(self):
        errors = self._nric_errors('051332140000')          # month 13
        self.assertEqual(errors, ['Invalid NRIC: date portion is not valid'])

    def test_a_badly_shaped_number_is_refused(self):
        self.assertEqual(self._nric_errors('12345'), ['Invalid NRIC format'])

    def test_a_valid_number_is_accepted(self):
        self.assertIsNone(self._nric_errors(_ic(18)))

    def test_a_number_without_dashes_is_saved_in_the_stored_form(self):
        # Only the IC is posted, so the form's other required fields fail; the IC field itself
        # passes and is what the form writes to the instance it saves.
        form = self._form(_ic(18, dashes=False))
        form.is_valid()
        self.assertIsNone(form.errors.get('nric'))
        self.assertEqual(form.cleaned_data['nric'], _ic(18))
        self.assertEqual(form.instance.nric, _ic(18))

    def test_a_person_aged_26_or_over_is_accepted(self):
        """The student age window is not the admin's rule: staff may save any valid IC."""
        for age in (26, 40):
            with self.subTest(age=age):
                self.assertIsNone(self._nric_errors(_ic(age)))

    def test_clearing_a_number_to_blank_is_refused(self):
        self.assertEqual(self._nric_errors(''), ['An IC number cannot be cleared here'])

    def test_an_already_blank_profile_still_saves(self):
        blank = StudentProfile.objects.create(
            supabase_user_id='td1101-made-up-blank', name='Made Up Blank', nric='')
        self.assertIsNone(self._nric_errors('', profile=blank))

    def test_an_unchanged_number_is_not_checked_again(self):
        """An old value the form would now refuse (a bad date here) still lets staff save."""
        StudentProfile.objects.filter(pk=self.profile.pk).update(nric='051332-14-0000')
        self.profile.refresh_from_db()
        self.assertIsNone(self._nric_errors('051332-14-0000'))

    def test_a_number_in_non_english_digits_is_refused(self):
        """Batch 32 round 3: `\\d` also takes full-width and Arabic-Indic digits, which then saved
        as the IC. Only ASCII 0-9 is a shape the admin accepts. The numbers are built from the
        agreed fake (000101) so the source holds only ASCII."""
        fake = '000101-14-0000'
        full_width = str.maketrans('0123456789', ''.join(chr(0xFF10 + i) for i in range(10)))
        arabic_indic = str.maketrans('0123456789', ''.join(chr(0x0660 + i) for i in range(10)))
        for label, table in (('full-width', full_width), ('arabic-indic', arabic_indic)):
            for typed in (fake.translate(table), fake.replace('-', '').translate(table)):
                with self.subTest(digits=label, typed=typed):
                    self.assertNotEqual(typed, fake)
                    self.assertEqual(self._nric_errors(typed), ['Invalid NRIC format'])
        self.assertIsNone(self._nric_errors(fake))       # the same number in ASCII is fine

    def test_a_date_later_this_year_is_read_in_the_1900s(self):
        """Batch 33 (Find A). This test was changed: in batch 32 round 3 it asked for this number
        to be REFUSED as a future birth date, and the lead has since ruled that wrong. `birth_date`
        reads the 2000s once that year has started, so on 16 Dec 2026 a real IC for 31 Dec 1926
        was refused. The 1900s reading of the same digits is now tried. Same case with the agreed
        fake: today fixed at 2 Mar 2003, so 030303 is 3 Mar 1903, not 3 Mar 2003 (the next day)."""
        with patch('django.utils.timezone.localdate', return_value=date(2003, 3, 2)):
            self.assertIsNone(self._nric_errors('030303-14-0000'))
            form = self._form('030303140000')
            form.is_valid()
            self.assertIsNone(form.errors.get('nric'))
            self.assertEqual(form.cleaned_data['nric'], '030303-14-0000')   # saved with dashes
            self.assertEqual(form.instance.nric, '030303-14-0000')

    def test_a_birth_date_after_today_in_both_centuries_is_refused(self):
        """The refusal stays for a date that is in the future in the 1900s reading as well. No
        such number exists for a real today (every 1900s day has passed), so today is fixed at
        2 Mar 1903: 030303 is then 3 Mar 1903, the next day, in either reading."""
        with patch('django.utils.timezone.localdate', return_value=date(1903, 3, 2)):
            self.assertEqual(self._nric_errors('030303-14-0000'),
                             ['Invalid NRIC: birth date is in the future'])
            self.assertEqual(self._nric_errors('030303140000'),
                             ['Invalid NRIC: birth date is in the future'])

    def test_no_real_day_in_the_current_year_is_still_not_valid(self):
        """The 1900s reading is tried only for a real day after today: a day that does not exist
        keeps the not-valid error. Today 2 Mar 2003, so the digits fall in the current year."""
        with patch('django.utils.timezone.localdate', return_value=date(2003, 3, 2)):
            for typed in ('030300-14-0000', '030332-14-0000', '030332140000'):   # day 0, day 32
                with self.subTest(typed=typed):
                    self.assertEqual(self._nric_errors(typed),
                                     ['Invalid NRIC: date portion is not valid'])

    def test_a_birth_date_of_today_is_accepted(self):
        with patch('django.utils.timezone.localdate', return_value=date(2003, 3, 3)):
            self.assertIsNone(self._nric_errors('030303-14-0000'))

    def test_the_form_is_wired_to_the_admin(self):
        from apps.courses.admin import StudentProfileAdminForm
        form_class = self.model_admin.get_form(RequestFactory().get('/'), self.profile, change=True)
        self.assertTrue(issubclass(form_class, StudentProfileAdminForm))
