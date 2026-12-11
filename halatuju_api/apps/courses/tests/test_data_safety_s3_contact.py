"""Data Safety S3 (F5): the contact "verified" flags reset only when the normalised value changes.

`scholarship.contact_change` is asked by `PUT /profile/` and by the apply write-back
(`services/profile_sync.sync_profile_fields`). The same address or number sent again, spelt or
formatted another way, keeps "verified"; a really different one still resets it.
"""
from django.test import SimpleTestCase, TestCase, override_settings

from apps.courses.models import StudentProfile
from apps.scholarship import contact_change
from apps.scholarship.services.profile_sync import sync_profile_fields
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_student


class TestContactChange(SimpleTestCase):
    def test_the_same_email_spelt_differently_is_no_change(self):
        self.assertFalse(contact_change.email_changed('ali@mail.com', ' Ali@Mail.COM '))

    def test_a_different_email_is_a_change(self):
        self.assertTrue(contact_change.email_changed('ali@mail.com', 'abu@mail.com'))
        self.assertTrue(contact_change.email_changed('', 'abu@mail.com'))

    def test_the_same_number_formatted_differently_is_no_change(self):
        for spelt in ('012-345 6789', '+60123456789', '60123456789', '0060123456789'):
            self.assertFalse(contact_change.phone_changed('0123456789', spelt), spelt)

    def test_a_different_number_is_a_change(self):
        self.assertTrue(contact_change.phone_changed('0123456789', '0123456788'))
        self.assertTrue(contact_change.phone_changed('', '0123456789'))
        self.assertTrue(contact_change.phone_changed('12', '13'))        # unreadable: digits decide


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestProfilePutKeepsVerified(TestCase):
    def _put(self, student, **data):
        r = authed_client(student).put('/api/v1/profile/', data, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        return StudentProfile.objects.get(pk=student.pk)

    def test_the_same_email_resent_keeps_verified(self):
        student = make_student(contact_email='ali@mail.com', contact_email_verified=True)
        self.assertTrue(self._put(student, contact_email='Ali@Mail.com ').contact_email_verified)

    def test_a_different_email_still_resets(self):
        student = make_student(contact_email='ali@mail.com', contact_email_verified=True)
        self.assertFalse(self._put(student, contact_email='abu@mail.com').contact_email_verified)

    def test_the_same_phone_resent_keeps_verified(self):
        student = make_student(contact_phone='0123456789', contact_phone_verified=True)
        self.assertTrue(self._put(student, contact_phone='012-345 6789').contact_phone_verified)

    def test_a_different_phone_still_resets(self):
        student = make_student(contact_phone='0123456789', contact_phone_verified=True)
        self.assertFalse(self._put(student, contact_phone='0198765432').contact_phone_verified)


class TestApplyWriteBackKeepsVerified(TestCase):
    def test_the_same_phone_formatted_differently_keeps_verified(self):
        student = make_student(contact_phone='0123456789', contact_phone_verified=True)
        sync_profile_fields(student, {'contact_phone': '+60123456789'})
        student.refresh_from_db()
        self.assertEqual(student.contact_phone, '+60123456789')
        self.assertTrue(student.contact_phone_verified)

    def test_a_different_phone_still_resets(self):
        student = make_student(contact_phone='0123456789', contact_phone_verified=True)
        sync_profile_fields(student, {'contact_phone': '0198765432'})
        student.refresh_from_db()
        self.assertFalse(student.contact_phone_verified)
