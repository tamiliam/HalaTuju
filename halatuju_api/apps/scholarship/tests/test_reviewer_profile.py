"""Tests for the reviewer-profile API (F6, Phase E/F Sprint 5).

A reviewer edits their OWN credentials + contact profile via a self-scoped
endpoint. Reviewer + super only; a viewer (read-only staff) is denied. The
sensitive PII (phone/address) lives in its own table and is reachable by no
outward (student/sponsor) serializer.
"""
from unittest.mock import patch

import jwt
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import PartnerAdmin
from apps.scholarship.models import ReviewerProfile

TEST_JWT_SECRET = 'test-supabase-jwt-secret'


def _token(uid):
    return jwt.encode(
        {'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
        TEST_JWT_SECRET, algorithm='HS256',
    )


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestReviewerProfile(TestCase):
    URL = '/api/v1/admin/reviewer-profile/'

    @classmethod
    def setUpTestData(cls):
        # Working staff, so signed in: a never-signed-in invitee is not on the assignable list
        # (owner, 2026-12-01).
        seen = timezone.now()
        cls.reviewer = PartnerAdmin.objects.create(
            supabase_user_id='reviewer-uid', role='reviewer', is_active=True,
            name='Reviewer One', email='reviewer1@example.com', first_seen_at=seen,
        )
        cls.other = PartnerAdmin.objects.create(
            supabase_user_id='reviewer2-uid', role='reviewer', is_active=True,
            name='Reviewer Two', email='reviewer2@example.com', first_seen_at=seen,
        )
        cls.viewer = PartnerAdmin.objects.create(
            supabase_user_id='viewer-uid', role='admin', is_active=True,
            name='Viewer', email='viewer@example.com', first_seen_at=seen,
        )
        cls.superadmin = PartnerAdmin.objects.create(
            supabase_user_id='super-uid', role='super', is_active=True,
            name='Super', email='super@example.com', first_seen_at=seen,
        )

    def setUp(self):
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    # --- auth / role gating ---------------------------------------------------

    def test_requires_auth(self):
        self.assertEqual(self.client.get(self.URL).status_code, 401)

    def test_non_admin_forbidden(self):
        self._auth('not-an-admin')
        self.assertEqual(self.client.get(self.URL).status_code, 403)

    def test_viewer_forbidden(self):
        """A read-only viewer has no reviewer profile to edit."""
        self._auth('viewer-uid')
        self.assertEqual(self.client.get(self.URL).status_code, 403)
        self.assertEqual(self.client.patch(self.URL, {'phone': '012'}, format='json').status_code, 403)
        self.assertFalse(ReviewerProfile.objects.filter(partner_admin=self.viewer).exists())

    def test_super_allowed(self):
        self._auth('super-uid')
        self.assertEqual(self.client.get(self.URL).status_code, 200)

    # --- GET get-or-create ----------------------------------------------------

    def test_get_creates_own_blank_profile(self):
        self._auth('reviewer-uid')
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['highest_qualification'], '')
        self.assertIsNone(r.json()['graduation_year'])
        self.assertTrue(ReviewerProfile.objects.filter(partner_admin=self.reviewer).exists())

    # --- PATCH self-edit ------------------------------------------------------

    def test_patch_updates_own(self):
        self._auth('reviewer-uid')
        payload = {
            'highest_qualification': 'PhD', 'university': 'Universiti Malaya',
            'graduation_year': 2015, 'field_of_study': 'Education',
            'address': '1 Jalan Ilmu, KL',
        }
        r = self.client.patch(self.URL, payload, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['university'], 'Universiti Malaya')
        prof = ReviewerProfile.objects.get(partner_admin=self.reviewer)
        self.assertEqual(prof.address, '1 Jalan Ilmu, KL')
        self.assertEqual(prof.graduation_year, 2015)

    def test_patch_language_fluency(self):
        self._auth('reviewer-uid')
        r = self.client.patch(self.URL, {
            'english_fluency': 'fluent', 'bm_fluency': 'conversational', 'tamil_fluency': '',
        }, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['english_fluency'], 'fluent')
        self.assertEqual(r.json()['bm_fluency'], 'conversational')
        prof = ReviewerProfile.objects.get(partner_admin=self.reviewer)
        self.assertEqual(prof.english_fluency, 'fluent')
        self.assertEqual(prof.tamil_fluency, '')

    def test_assignable_admins_includes_languages(self):
        # A reviewer's conversational+ languages surface on the assignment endpoint for matching.
        ReviewerProfile.objects.create(
            partner_admin=self.reviewer, english_fluency='fluent',
            tamil_fluency='conversational', bm_fluency='')
        self._auth('super-uid')
        r = self.client.get('/api/v1/admin/scholarship/assignable-admins/')
        self.assertEqual(r.status_code, 200)
        me = next(a for a in r.json()['admins'] if a['id'] == self.reviewer.id)
        self.assertEqual(sorted(me['languages']), ['en', 'ta'])   # bm omitted (None)
        other = next(a for a in r.json()['admins'] if a['id'] == self.other.id)
        self.assertEqual(other['languages'], [])                  # no profile → none

    def test_assignable_admins_include_reviewers_admins_supers_not_partner(self):
        # The dropdown lists assignable roles: reviewer, admin (2026-07: assignable for
        # selective review), and super — never a 'partner'. Mirrors services._can_review.
        partner = PartnerAdmin.objects.create(
            supabase_user_id='partner-uid', role='partner', is_active=True,
            name='Partner', email='partner@example.com',
            first_seen_at=timezone.now())   # signed in: the ROLE keeps them off, not the sign-in
        self._auth('super-uid')
        r = self.client.get('/api/v1/admin/scholarship/assignable-admins/')
        self.assertEqual(r.status_code, 200)
        ids = {a['id'] for a in r.json()['admins']}
        self.assertIn(self.reviewer.id, ids)        # reviewer ✓
        self.assertIn(self.superadmin.id, ids)      # super ✓
        self.assertIn(self.viewer.id, ids)          # role 'admin' now assignable ✓
        self.assertNotIn(partner.id, ids)           # partner ✗

    def test_patch_structured_address(self):
        self._auth('reviewer-uid')
        r = self.client.patch(self.URL, {
            'street_address': '12 Jalan Ilmu', 'postcode': '50480',
            'city': 'Kuala Lumpur', 'state': 'W.P. Kuala Lumpur',
        }, format='json')
        self.assertEqual(r.status_code, 200)
        prof = ReviewerProfile.objects.get(partner_admin=self.reviewer)
        self.assertEqual((prof.street_address, prof.postcode, prof.city, prof.state),
                         ('12 Jalan Ilmu', '50480', 'Kuala Lumpur', 'W.P. Kuala Lumpur'))

    def test_patch_is_partial(self):
        ReviewerProfile.objects.create(partner_admin=self.reviewer, address='OLD', university='UM')
        self._auth('reviewer-uid')
        r = self.client.patch(self.URL, {'address': 'NEW'}, format='json')
        self.assertEqual(r.status_code, 200)
        prof = ReviewerProfile.objects.get(partner_admin=self.reviewer)
        self.assertEqual(prof.address, 'NEW')
        self.assertEqual(prof.university, 'UM')  # untouched

    def test_patch_rejects_implausible_year(self):
        self._auth('reviewer-uid')
        r = self.client.patch(self.URL, {'graduation_year': 1850}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_fk_is_not_writable(self):
        """A reviewer cannot reassign their profile to another admin via the payload."""
        self._auth('reviewer-uid')
        r = self.client.patch(self.URL, {'partner_admin': self.other.id, 'university': 'x'},
                              format='json')
        self.assertEqual(r.status_code, 200)
        prof = ReviewerProfile.objects.get(university='x')
        self.assertEqual(prof.partner_admin_id, self.reviewer.id)

    # --- isolation: one reviewer never touches another's row ------------------

    def test_self_scoped_isolation(self):
        ReviewerProfile.objects.create(partner_admin=self.other, phone='OTHER-PHONE', address='OTHER-HOME')
        self._auth('reviewer-uid')
        # GET returns my (blank) row, never the other reviewer's
        r = self.client.get(self.URL)
        self.assertEqual(r.json()['phone'], '')
        # PATCH writes only my row; the other reviewer's PII is untouched
        self.client.patch(self.URL, {'address': 'MINE'}, format='json')
        self.assertEqual(ReviewerProfile.objects.get(partner_admin=self.other).address, 'OTHER-HOME')
        self.assertEqual(ReviewerProfile.objects.get(partner_admin=self.reviewer).address, 'MINE')

    # --- TD-439 (owner 2026-10-31): the phone has ONE writer, admin/me/ --------

    def test_td439_a_patch_cannot_change_the_phone_or_the_share_switch(self):
        ReviewerProfile.objects.create(partner_admin=self.reviewer, phone='012-000 0000',
                                       share_phone_with_students=True)
        self._auth('reviewer-uid')
        r = self.client.patch(self.URL, {'phone': '019-999 9999', 'share_phone_with_students': False,
                                         'university': 'UM'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()['phone'], r.json()['share_phone_with_students']), ('012-000 0000', True))
        prof = ReviewerProfile.objects.get(partner_admin=self.reviewer)
        self.assertEqual((prof.phone, prof.share_phone_with_students, prof.university),
                         ('012-000 0000', True, 'UM'))

    def test_td439_a_review_holder_saves_other_fields_with_or_without_a_stored_phone(self):
        # The S2 blank-phone refusal is gone from this route: a phone it does not write is never refused.
        self._auth('reviewer-uid')
        for body in ({'university': 'UM'}, {'university': 'UKM', 'phone': ''}):
            self.assertEqual(self.client.patch(self.URL, body, format='json').status_code, 200, body)
        self.assertEqual(ReviewerProfile.objects.get(partner_admin=self.reviewer).phone, '')
        ReviewerProfile.objects.filter(partner_admin=self.reviewer).update(phone='012-000 0000')
        r = self.client.patch(self.URL, {'field_of_study': 'Law', 'phone': '  '}, format='json')
        self.assertEqual(r.status_code, 200)
        prof = ReviewerProfile.objects.get(partner_admin=self.reviewer)
        self.assertEqual((prof.phone, prof.field_of_study, prof.university), ('012-000 0000', 'Law', 'UKM'))

    def test_td439_the_get_still_serves_the_phone_and_the_share_switch(self):
        ReviewerProfile.objects.create(partner_admin=self.reviewer, phone='012-345 6789',
                                       share_phone_with_students=False)
        self._auth('reviewer-uid')
        r = self.client.get(self.URL)
        self.assertEqual((r.json()['phone'], r.json()['share_phone_with_students']), ('012-345 6789', False))
