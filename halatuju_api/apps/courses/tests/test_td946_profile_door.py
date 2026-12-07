"""TD-946 (S6b): `admin/profile/` follows MEMBERSHIP, never the role label (owner, 6 Dec 2026: Invite > Sign-in >
Membership > Role).

- GET and PUT refuse a caller who is neither a super nor a member (`staff_permissions.may_hold_roles`): a
  never-signed-in invitee of ANY label is refused. Its first `admin/role/` call (`invitations.arrive`) makes it a
  member, and only then does the console ask for the profile, which now opens.
- The referral organisation's contact (name, phone) is written only by a super or a member holding an open
  `org_admin` membership for THAT organisation. Anyone else sending a CHANGED value gets 403
  `org_contact_not_allowed` with NOTHING written (the name included); an unchanged echo, or no value, passes.
"""
import datetime

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org

URL = '/api/v1/admin/profile/'
ROLE = '/api/v1/admin/role/'
#: Every label an invitation can leave on a row that has never signed in.
INVITEE_LABELS = ('admin', 'reviewer', 'qc', 'finance', 'org_admin', 'partner', 'source_partner', 'member')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ProfileDoorTest(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org(contact_person='Stored Contact', phone='03-1111')
        cls.other = make_org(contact_person='Other Contact', phone='03-2222')

    def _put(self, who, body):
        return authed_client(who).put(URL, body, format='json')

    def _contact(self, org):
        org.refresh_from_db()
        return org.contact_person, org.phone

    # ── the door ──────────────────────────────────────────────────────────────────────────────────
    def test_an_invitee_of_every_label_is_refused_on_get_and_put(self):
        for label in INVITEE_LABELS:
            with self.subTest(label=label):
                who = make_admin(label, org=self.org, owning_org=self.org, first_seen_at=None, joined=False)
                self.assertIsNone(PartnerAdmin.objects.get(pk=who.pk).first_seen_at)
                self.assertEqual(authed_client(who).get(URL).status_code, 403)
                r = self._put(who, {'name': 'Renamed', 'org_phone': '03-9999'})
                self.assertEqual(r.status_code, 403)
                row = PartnerAdmin.objects.get(pk=who.pk)
                self.assertNotEqual(row.name, 'Renamed')
                self.assertEqual(self._contact(self.org), ('Stored Contact', '03-1111'))

    def test_a_signed_in_member_reads_their_own_profile(self):
        who = make_admin('reviewer', owning_org=self.org)
        r = authed_client(who).get(URL)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['id'], who.pk)

    def test_an_archived_row_is_refused(self):
        who = make_admin('reviewer', owning_org=self.org)
        PartnerAdmin.objects.filter(pk=who.pk).update(archived_at=timezone.now())
        self.assertEqual(authed_client(who).get(URL).status_code, 403)

    # ── the first sign-in: admin/role/ first, then the profile ─────────────────────────────────────
    def test_a_new_staff_invitee_reads_the_profile_after_its_first_sign_in(self):
        who = make_admin('member', owning_org=self.org, first_seen_at=None, permissions=[])
        Invitation.objects.create(
            audience='staff', email=who.email, name='Waiting', role='reviewer', code='td946-staff',
            expires_at=timezone.now() + datetime.timedelta(days=7), partner_admin=who)
        self.assertEqual(authed_client(who).get(URL).status_code, 403)      # not yet a member
        self.assertEqual(authed_client(who).get(ROLE).status_code, 200)     # the sign-in: arrive
        self.assertIsNotNone(PartnerAdmin.objects.get(pk=who.pk).first_seen_at)
        self.assertEqual(authed_client(who).get(URL).status_code, 200)
        self.assertEqual(self._put(who, {'name': 'Signed In'}).status_code, 200)

    def test_a_new_partner_and_source_read_the_profile_after_their_first_sign_in(self):
        partner = make_admin('partner', org=self.org, first_seen_at=None, joined=False)
        source = make_admin('source_partner', owning_org=self.org, first_seen_at=None, joined=False)
        for who in (partner, source):
            with self.subTest(role=who.role):
                self.assertEqual(authed_client(who).get(URL).status_code, 403)
                self.assertEqual(authed_client(who).get(ROLE).status_code, 200)
                self.assertEqual(authed_client(who).get(URL).status_code, 200)
        self.assertEqual(self._put(source, {'name': 'X'}).status_code, 403)   # a source has GET only

    # ── the organisation contact ─────────────────────────────────────────────────────────────────
    def test_a_member_org_admin_of_that_org_changes_the_contact(self):
        lead = make_admin('org_admin', org=self.org, owning_org=self.org)
        r = self._put(lead, {'org_contact_person': ' New Contact ', 'org_phone': '03-3333'})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._contact(self.org), ('New Contact', '03-3333'))

    def test_an_org_admin_label_without_the_membership_may_not(self):
        lead = make_admin('org_admin', org=self.org, owning_org=self.org, joined=False)
        r = self._put(lead, {'org_phone': '03-3333'})
        self.assertEqual((r.status_code, r.json()['code']), (403, 'org_contact_not_allowed'))
        self.assertEqual(self._contact(self.org), ('Stored Contact', '03-1111'))

    def test_an_org_admin_of_another_org_may_not(self):
        lead = make_admin('org_admin', org=self.other, owning_org=self.org)
        r = self._put(lead, {'org_contact_person': 'Hijack'})
        self.assertEqual((r.status_code, r.json()['code']), (403, 'org_contact_not_allowed'))
        self.assertEqual(self._contact(self.other), ('Other Contact', '03-2222'))

    def test_a_partner_member_is_refused_a_change_and_writes_nothing(self):
        partner = make_admin('partner', org=self.org)
        before = partner.name
        r = self._put(partner, {'name': 'Renamed', 'org_contact_person': 'Changed', 'org_phone': '03-1111'})
        self.assertEqual((r.status_code, r.json()['code']), (403, 'org_contact_not_allowed'))
        self.assertEqual(PartnerAdmin.objects.get(pk=partner.pk).name, before)   # not the name either
        self.assertEqual(self._contact(self.org), ('Stored Contact', '03-1111'))

    def test_a_partner_member_echoing_the_stored_contact_saves_the_name(self):
        partner = make_admin('partner', org=self.org)
        r = self._put(partner, {'name': 'Renamed', 'org_contact_person': 'Stored Contact', 'org_phone': '03-1111 '})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(PartnerAdmin.objects.get(pk=partner.pk).name, 'Renamed')
        self.assertEqual(self._contact(self.org), ('Stored Contact', '03-1111'))

    def test_a_super_changes_the_contact(self):
        boss = make_admin('super', super_admin=True, org=self.org)
        r = self._put(boss, {'org_contact_person': 'Super Set', 'org_phone': '03-4444'})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._contact(self.org), ('Super Set', '03-4444'))
