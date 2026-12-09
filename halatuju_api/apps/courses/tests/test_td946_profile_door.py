"""TD-946 (S6b): `admin/profile/` and `admin/source/profile/` open only to a SIGNED-IN person (owner, 6 Dec 2026:
Invite > Sign-in > Membership > Role), and each partner edits only its OWN contact (round 2, owner option 1,
8 Dec 2026).

- Both doors refuse a never-signed-in invitee of ANY kind (team, referral partner, source), GET and write. Its
  first `admin/role/` call (`invitations.arrive`) stamps the sign-in; only then does the console ask for the
  profile, which now opens.
- The referral organisation's contact (name, phone) is written only by a super, or by a REFERRAL PARTNER login for
  its own referral organisation (`PartnerAdmin.org`, an active platform referral partner, never a tenant). An
  organisation admin may not (round 1's arm is dropped). Anyone else sending a CHANGED value gets 403
  `org_contact_not_allowed` with NOTHING written (the name included); an unchanged echo, or no value, passes.
- A source user edits its own source on `admin/source/profile/` and no other; a super is refused there.
"""
import datetime
from unittest import mock

from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models import PartnerAdmin, PartnerOrganisation
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_org, make_source)

URL = '/api/v1/admin/profile/'
SOURCE_URL = '/api/v1/admin/source/profile/'
ROLE = '/api/v1/admin/role/'
#: Every label an invitation can leave on a row that has never signed in.
INVITEE_LABELS = ('admin', 'reviewer', 'qc', 'finance', 'org_admin', 'partner', 'source_partner', 'member')
NOT_TEXT = (5, ['x'], {'a': 'b'}, True)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ProfileDoorTest(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.tenant = make_org()
        # The stored phone carries a trailing space: an unchanged echo must still not count as a change.
        cls.ref = make_org(is_referral_partner=True, contact_person='Stored Contact', phone='03-1111 ')
        cls.other = make_org(is_referral_partner=True, contact_person='Other Contact', phone='03-2222')

    def _put(self, who, body):
        return authed_client(who).put(URL, body, format='json')

    def _contact(self, org):
        org.refresh_from_db()
        return org.contact_person, org.phone

    def _untouched(self):
        self.assertEqual(self._contact(self.ref), ('Stored Contact', '03-1111 '))
        self.assertEqual(self._contact(self.other), ('Other Contact', '03-2222'))

    def _refused(self, r):
        self.assertEqual((r.status_code, r.json()['code']), (403, 'org_contact_not_allowed'))
        self.assertEqual(r.json()['error'], 'Only the partner itself or a platform admin can change this contact.')

    # ── the door: signed in ───────────────────────────────────────────────────────────────────────
    def test_an_invitee_of_every_label_is_refused_on_get_and_put(self):
        for label in INVITEE_LABELS:
            with self.subTest(label=label):
                who = make_admin(label, org=self.ref, owning_org=self.tenant, first_seen_at=None, joined=False)
                self.assertIsNone(PartnerAdmin.objects.get(pk=who.pk).first_seen_at)
                self.assertEqual(authed_client(who).get(URL).status_code, 403)
                r = self._put(who, {'name': 'Renamed', 'org_phone': '03-9999'})
                self.assertEqual(r.status_code, 403)
                self.assertNotEqual(PartnerAdmin.objects.get(pk=who.pk).name, 'Renamed')
                self._untouched()

    def test_an_invitee_of_every_kind_is_refused_on_the_source_door(self):
        source = make_source(organisation=self.tenant, contact_person='Src Contact')
        bare = {'team': make_admin('reviewer', owning_org=self.tenant, first_seen_at=None, joined=False),
                'referral': make_admin('partner', org=self.ref, first_seen_at=None, joined=False),
                'source': make_admin('source_partner', owning_org=self.tenant, source=source, first_seen_at=None)}
        for kind, who in bare.items():
            with self.subTest(kind=kind):
                self.assertEqual(authed_client(who).get(SOURCE_URL).status_code, 403)
                r = authed_client(who).patch(SOURCE_URL, {'source': {'contact_person': 'Hijack'}}, format='json')
                self.assertEqual(r.status_code, 403)
        source.refresh_from_db()
        self.assertEqual(source.contact_person, 'Src Contact')

    def test_a_signed_in_member_reads_their_own_profile(self):
        who = make_admin('reviewer', owning_org=self.tenant)
        r = authed_client(who).get(URL)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['id'], who.pk)

    def test_an_archived_row_is_refused(self):
        who = make_admin('reviewer', owning_org=self.tenant)
        PartnerAdmin.objects.filter(pk=who.pk).update(archived_at=timezone.now())
        self.assertEqual(authed_client(who).get(URL).status_code, 403)

    # ── the first sign-in: admin/role/ first, then the profile ─────────────────────────────────────
    def test_a_new_staff_invitee_reads_the_profile_after_its_first_sign_in(self):
        who = make_admin('member', owning_org=self.tenant, first_seen_at=None, permissions=[])
        Invitation.objects.create(
            audience='staff', email=who.email, name='Waiting', role='reviewer', code='td946-staff',
            expires_at=timezone.now() + datetime.timedelta(days=7), partner_admin=who)
        self.assertEqual(authed_client(who).get(URL).status_code, 403)      # not yet signed in
        self.assertEqual(authed_client(who).get(ROLE).status_code, 200)     # the sign-in: arrive
        self.assertIsNotNone(PartnerAdmin.objects.get(pk=who.pk).first_seen_at)
        self.assertEqual(authed_client(who).get(URL).status_code, 200)
        self.assertEqual(self._put(who, {'name': 'Signed In'}).status_code, 200)

    def test_a_new_referral_partner_and_source_user_open_their_profiles_after_their_first_sign_in(self):
        partner = make_admin('partner', org=self.ref, first_seen_at=None, joined=False)
        source = make_admin('source_partner', owning_org=self.tenant, first_seen_at=None, joined=False,
                            source=make_source(organisation=self.tenant))
        for who, door in ((partner, URL), (source, URL), (source, SOURCE_URL)):
            with self.subTest(role=who.role, door=door):
                PartnerAdmin.objects.filter(pk=who.pk).update(first_seen_at=None)
                self.assertEqual(authed_client(who).get(door).status_code, 403)
                self.assertEqual(authed_client(who).get(ROLE).status_code, 200)
                self.assertEqual(authed_client(who).get(door).status_code, 200)
        self.assertEqual(self._put(source, {'name': 'X'}).status_code, 403)   # a source has GET only here
        r = self._put(partner, {'org_contact_person': 'First Day'})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._contact(self.ref)[0], 'First Day')

    # ── the referral contact: the partner itself or a super, nobody else ─────────────────────────
    def test_a_referral_partner_edits_its_own_contact(self):
        partner = make_admin('partner', org=self.ref)
        self.assertIs(authed_client(partner).get(URL).json()['may_edit_org_contact'], True)
        r = self._put(partner, {'org_contact_person': ' New Contact ', 'org_phone': '03-3333'})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._contact(self.ref), ('New Contact', '03-3333'))
        self.assertEqual(self._contact(self.other), ('Other Contact', '03-2222'))

    def test_a_referral_partner_never_reaches_another_organisation_whatever_it_sends(self):
        partner = make_admin('partner', org=self.ref)
        for extra in ({'org': self.other.pk}, {'org_id': self.other.pk}, {'id': self.other.pk},
                      {'organisation': self.other.pk}, {'org_name': self.other.name}):
            with self.subTest(extra=extra):
                r = self._put(partner, {'org_contact_person': 'Mine Only', **extra})
                self.assertEqual(r.status_code, 200, r.content)
                self.assertEqual(self._contact(self.other), ('Other Contact', '03-2222'))
        self.assertEqual(self._contact(self.ref)[0], 'Mine Only')

    def test_a_partner_on_an_organisation_that_is_not_a_referral_partner_may_not(self):
        for org in (make_org(contact_person='Unmarked'), self.tenant):
            with self.subTest(org=org.pk):
                partner = make_admin('partner', org=org)
                self.assertIs(authed_client(partner).get(URL).json()['may_edit_org_contact'], False)
                self._refused(self._put(partner, {'org_contact_person': 'Changed'}))
        PartnerOrganisation.objects.filter(pk=self.ref.pk).update(is_active=False)
        self._refused(self._put(make_admin('partner', org=self.ref), {'org_phone': '03-7777'}))
        self._untouched()

    def test_an_organisation_admin_may_not_change_a_referral_contact(self):
        for org in (self.ref, self.tenant):
            with self.subTest(org=org.pk):
                lead = make_admin('org_admin', org=org, owning_org=self.tenant)
                before = lead.name
                self.assertIs(authed_client(lead).get(URL).json()['may_edit_org_contact'], False)
                self._refused(self._put(lead, {'name': 'Renamed', 'org_contact_person': 'Hijack'}))
                self.assertEqual(PartnerAdmin.objects.get(pk=lead.pk).name, before)   # not the name either
        self._untouched()
        lead = make_admin('org_admin', org=self.ref, owning_org=self.tenant)
        r = self._put(lead, {'name': 'Echoed', 'org_contact_person': 'Stored Contact', 'org_phone': '03-1111'})
        self.assertEqual(r.status_code, 200, r.content)   # an unchanged echo (stored stripped) passes

    def test_a_super_changes_the_contact(self):
        boss = make_admin('super', super_admin=True, org=self.ref)
        self.assertIs(authed_client(boss).get(URL).json()['may_edit_org_contact'], True)
        r = self._put(boss, {'org_contact_person': 'Super Set', 'org_phone': '03-4444'})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._contact(self.ref), ('Super Set', '03-4444'))

    def test_a_person_with_no_organisation(self):
        for who in (make_admin('reviewer', owning_org=self.tenant), make_admin('partner')):
            with self.subTest(role=who.role):
                self.assertIs(authed_client(who).get(URL).json()['may_edit_org_contact'], False)
                self._refused(self._put(who, {'name': 'Renamed', 'org_phone': '03-9999'}))
                self.assertNotEqual(PartnerAdmin.objects.get(pk=who.pk).name, 'Renamed')
                for body in ({'name': 'Renamed'}, {'name': 'Renamed', 'org_contact_person': '', 'org_phone': ' '}):
                    self.assertEqual(self._put(who, body).status_code, 200)
                self.assertEqual(PartnerAdmin.objects.get(pk=who.pk).name, 'Renamed')
        self._untouched()

    # ── round 1's hardening ─────────────────────────────────────────────────────────────────────
    def test_an_echo_of_a_stored_value_with_spaces_is_not_a_change(self):
        member = make_admin('reviewer', org=self.ref, owning_org=self.tenant)
        r = self._put(member, {'org_contact_person': 'Stored Contact ', 'org_phone': ' 03-1111'})
        self.assertEqual(r.status_code, 200, r.content)
        self._untouched()

    def test_a_value_that_is_not_text_is_400(self):
        partner = make_admin('partner', org=self.ref)
        for key in ('name', 'org_contact_person', 'org_phone'):
            for value in NOT_TEXT:
                with self.subTest(key=key, value=value):
                    r = self._put(partner, {key: value})
                    self.assertEqual((r.status_code, r.json()['code']), (400, 'bad_request'))
        self.assertEqual(self._put(partner, ['not', 'an', 'object']).status_code, 400)
        self._untouched()

    def test_a_null_name_is_400(self):
        partner = make_admin('partner', org=self.ref)
        r = self._put(partner, {'name': None, 'org_phone': '03-5555'})
        self.assertEqual((r.status_code, r.json()['code']), (400, 'bad_request'))
        self._untouched()

    def test_too_long_for_the_column_is_400_before_any_save(self):
        partner = make_admin('partner', org=self.ref)
        before = partner.name
        phone_w = PartnerOrganisation._meta.get_field('phone').max_length
        person_w = PartnerOrganisation._meta.get_field('contact_person').max_length
        name_w = PartnerAdmin._meta.get_field('name').max_length
        for body, code in (({'name': 'Renamed', 'org_phone': '1' * (phone_w + 1)}, 'phone_too_long'),
                           ({'name': 'Renamed', 'org_contact_person': 'x' * (person_w + 1)},
                            'contact_person_too_long'),
                           ({'name': 'n' * (name_w + 1), 'org_phone': '03-5555'}, 'name_too_long')):
            with self.subTest(code=code):
                r = self._put(partner, body)
                self.assertEqual((r.status_code, r.json()['code']), (400, code))
                self.assertEqual(PartnerAdmin.objects.get(pk=partner.pk).name, before)
        self._untouched()
        self.assertEqual(self._put(partner, {'org_phone': '1' * phone_w}).status_code, 200)   # the width fits

    def test_a_non_writer_sending_a_too_long_org_field_gets_403_not_the_length_400(self):
        # S6b review r2: the permission refusal comes first, whatever the values.
        org_admin = make_admin('org_admin', org=self.ref)
        phone_w = PartnerOrganisation._meta.get_field('phone').max_length
        self._refused(self._put(org_admin, {'org_phone': '1' * (phone_w + 1)}))
        self._untouched()

    def test_the_name_and_the_contact_save_together_or_not_at_all(self):
        partner = make_admin('partner', org=self.ref)
        before = partner.name
        client = authed_client(partner)
        client.raise_request_exception = False
        with mock.patch.object(PartnerOrganisation, 'save', side_effect=DatabaseError('down')):
            r = client.put(URL, {'name': 'Renamed', 'org_phone': '03-6666'}, format='json')
        self.assertEqual(r.status_code, 500)
        self.assertEqual(PartnerAdmin.objects.get(pk=partner.pk).name, before)
        self._untouched()

    # ── the source contact: its own source only, on the source console ───────────────────────────
    def test_a_source_user_edits_its_own_source_and_never_another(self):
        mine = make_source(organisation=self.tenant, contact_person='Mine')
        theirs = make_source(organisation=self.tenant, contact_person='Theirs', phone='03-8888')
        user = make_admin('source_partner', owning_org=self.tenant, source=mine)
        r = authed_client(user).patch(SOURCE_URL, {'source': {'contact_person': 'Mine Changed'}}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        for body in ({'source': {'id': theirs.pk, 'contact_person': 'Hijack'}},
                     {'source_id': theirs.pk, 'source': {'contact_person': 'Hijack'}},
                     {'source': {'code': theirs.code, 'phone': '03-0000'}}):
            with self.subTest(body=body):
                self.assertEqual(authed_client(user).patch(SOURCE_URL, body, format='json').status_code, 400)
        mine.refresh_from_db()
        theirs.refresh_from_db()
        self.assertEqual((mine.contact_person, theirs.contact_person, theirs.phone),
                         ('Mine Changed', 'Theirs', '03-8888'))

    def test_a_super_is_refused_on_the_source_console(self):
        boss = make_admin('super', super_admin=True)
        self.assertEqual(authed_client(boss).get(SOURCE_URL).status_code, 403)
        r = authed_client(boss).patch(SOURCE_URL, {'source': {'contact_person': 'X'}}, format='json')
        self.assertEqual(r.status_code, 403)
