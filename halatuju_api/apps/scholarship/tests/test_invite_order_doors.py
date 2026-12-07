"""S6b-2c': four doors the access matrix found too open, closed (owner, 6 Dec 2026: Invite > Sign-in > Membership
> Role; Q5: a Reviewer with every switch off stays listed but is refused at every Reviewer door).

- `admin/scholarship/scopes/` and `admin/scholarship/staff-notifications/count/` refuse a never-signed-in invitee
  (`_AdminBase._member`: `staff_permissions.may_hold_roles`), whatever its label; a member still reads both.
- `admin/scholarship/my-pending/` and `admin/scholarship/my-programmes/` (the Overview landing,
  `my_programmes.lands`) admit a Reviewer only while they hold `review`; an admin's landing is unchanged.
"""
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org, make_programme

SCOPES = '/api/v1/admin/scholarship/scopes/'
COUNT = '/api/v1/admin/scholarship/staff-notifications/count/'
PENDING = '/api/v1/admin/scholarship/my-pending/'
PROGRAMMES = '/api/v1/admin/scholarship/my-programmes/'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class InviteOrderDoors(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        make_programme(cls.org, code='iod-g1')
        cls.invitee = make_admin('admin', owning_org=cls.org, first_seen_at=None, joined=False)
        cls.reviewer_off = make_admin('reviewer', owning_org=cls.org, permissions=[])
        cls.reviewer = make_admin('reviewer', owning_org=cls.org, first_seen_at=timezone.now())
        cls.org_admin = make_admin('org_admin', owning_org=cls.org, first_seen_at=timezone.now())
        cls.super = make_admin('super', super_admin=True)

    def status(self, who, url):
        return authed_client(who).get(url).status_code

    def test_the_callers_are_what_they_say(self):
        self.assertIsNone(self.invitee.first_seen_at)
        self.assertFalse(self.reviewer_off.has_perm('review'))
        self.assertTrue(self.reviewer.has_perm('review'))

    def test_scopes_refuses_an_invitee_and_serves_members(self):
        self.assertEqual(self.status(self.invitee, SCOPES), 403)
        for who in (self.reviewer_off, self.reviewer, self.org_admin, self.super):
            self.assertEqual(self.status(who, SCOPES), 200, who.role)

    def test_the_note_count_refuses_an_invitee_and_serves_members(self):
        self.assertEqual(self.status(self.invitee, COUNT), 403)
        for who in (self.reviewer_off, self.reviewer, self.org_admin, self.super):
            r = authed_client(who).get(COUNT)
            self.assertEqual(r.status_code, 200, who.role)
            self.assertEqual(set(r.json()), {'from_reviewer', 'from_org_admin'})

    def test_my_pending_admits_a_reviewer_only_with_review(self):
        self.assertEqual(self.status(self.invitee, PENDING), 403)
        self.assertEqual(self.status(self.reviewer_off, PENDING), 403)
        self.assertEqual(self.status(self.reviewer, PENDING), 200)
        self.assertEqual(self.status(self.org_admin, PENDING), 200)

    def test_my_programmes_admits_a_reviewer_only_with_review(self):
        self.assertEqual(self.status(self.invitee, PROGRAMMES), 403)
        self.assertEqual(self.status(self.reviewer_off, PROGRAMMES), 403)
        self.assertEqual(self.status(self.reviewer, PROGRAMMES), 200)
        r = authed_client(self.org_admin).get(PROGRAMMES)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['every_gift'])
