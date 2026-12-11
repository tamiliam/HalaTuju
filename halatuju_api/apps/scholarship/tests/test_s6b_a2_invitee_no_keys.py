"""S6b review A2 (7 Dec 2026): an INVITEE holds no keys (owner: Invite > Sign-in > Membership > Role).

A labelled row that has never signed in (`first_seen_at` NULL: a pre-S6b invitee, never seeded by D1) used
to read its label's preset through `staff_permissions.resolve`, so with a valid token it could call the
application endpoints directly and never load `admin/role` (where `invitations.arrive` runs). Now both
doors, `resolve` (the old keys `has_perm` and the B40 scope read) and `staff_permissions_v2.effective_v2`
(the page doors), answer nothing unless the row is a MEMBER (`staff_permissions.may_hold_roles`: signed in,
not archived). A super is exempt and keeps everything. Synthetic "ZZ" names and example.test only.
"""
import datetime

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_membership, staff_permissions as sp, staff_permissions_v2 as sp2
from apps.courses.models import PartnerAdmin
from apps.scholarship import invitations
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort,
)

LIST = '/api/v1/admin/scholarship/applications/'
#: The labelled roles whose keys reach the Applications list (`see_all`), one per kind of door.
READERS = ('admin', 'qc', 'org_admin')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class AnInviteeHoldsNoKeysTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()
        cls.org = cls.cohort.owning_organisation
        cls.case = make_application('submitted', cohort=cls.cohort)

    def person(self, role, **kw):
        n = PartnerAdmin.objects.count()
        return make_admin(role, owning_org=self.org, joined=False, name=f'ZZ {role} {n}',
                          email=f'zz.{role}.{n}@example.test', **kw)

    def invitee(self, role):
        """A pre-S6b invitee: labelled, its preset keys NULL (the label's preset), never signed in."""
        row = self.person(role, first_seen_at=None)
        PartnerAdmin.objects.filter(pk=row.pk).update(permissions=None)
        # S6c (TD-632): with its open invitation, as a real one has: the first sign-in joins through it (D1's
        # rule, `staff_membership.join_invited`), and the lead tier is that membership row, not the label.
        Invitation.objects.create(audience='staff', email=row.email, name=row.name, role=role, partner_admin=row,
                                  organisation=self.org, code=f'a2-{row.pk}',
                                  expires_at=timezone.now() + datetime.timedelta(days=7))
        return PartnerAdmin.objects.get(pk=row.pk)

    def test_a_labelled_invitee_is_refused_the_applications_and_holds_no_keys(self):
        for role in READERS + ('reviewer', 'finance'):
            with self.subTest(role=role):
                row = self.invitee(role)
                self.assertIsNone(row.first_seen_at)
                self.assertEqual(sp.resolve(row), ())
                self.assertEqual(sp2.effective_v2(row), ())
                self.assertFalse(row.has_perm('see_all'))
                if role in READERS:
                    client = authed_client(row)
                    self.assertEqual(client.get(LIST).status_code, 403)
                    self.assertEqual(client.get(f'{LIST}{self.case.pk}/').status_code, 403)

    def test_after_the_first_sign_in_the_same_row_holds_its_keys(self):
        for role in READERS:
            with self.subTest(role=role):
                row = self.invitee(role)
                self.assertTrue(invitations.arrive(row))
                row = PartnerAdmin.objects.get(pk=row.pk)
                self.assertIsNotNone(row.first_seen_at)
                self.assertIn('see_all', sp.resolve(row))
                self.assertNotEqual(sp2.effective_v2(row), ())
                self.assertEqual(authed_client(row).get(LIST).status_code, 200)

    def test_an_archived_member_holds_no_keys(self):
        for role in READERS:
            with self.subTest(role=role):
                row = self.person(role, archived_at=timezone.now())
                self.assertIsNotNone(row.first_seen_at)            # signed in once: archived all the same
                self.assertEqual(sp.resolve(row), ())
                self.assertEqual(sp2.effective_v2(row), ())

    def test_a_super_is_unaffected_signed_in_or_not(self):
        for seen in (None, timezone.now()):
            with self.subTest(signed_in=seen is not None):
                row = make_admin(super_admin=True, first_seen_at=seen, email=f'zz.super.{bool(seen)}@example.test')
                self.assertEqual(sp.resolve(row), sp.CATALOGUE)
                self.assertEqual(sp2.effective_v2(row), sp2.V2_KEYS)
                self.assertEqual(authed_client(row).get(LIST).status_code, 200)

    def test_the_record_keeps_an_invitees_keys_while_every_door_stays_shut(self):
        """The door is split from the record: `on_record` (the person page, the tables, a role change's
        plan and history) still reads the label's preset, so nothing is wiped or misreported; Organisation
        admin powers follow the same split, so an invited org admin approves no credit and no money."""
        from apps.scholarship import credit_steps, payments_chain, surface_gates
        for role in READERS:
            with self.subTest(role=role):
                row = self.invitee(role)
                self.assertIn('see_all', sp.on_record(row))
                self.assertEqual(sp.resolve(row), ())
        row = self.invitee('org_admin')
        # S6c (TD-632): the lead tier is the open Organisation admin membership, which an invitee has not got
        # until the first sign-in joins it, so the record shows no powers yet (before S6c: the label, True).
        # Every door is shut as before; the sign-in brings the powers, on the record and at the door.
        self.assertFalse(sp.org_admin_powers_on_record(row))
        self.assertFalse(sp.holds_org_admin_powers(row))
        self.assertFalse(credit_steps.may_approve(row))
        self.assertFalse(payments_chain.may_prepare(row))
        self.assertFalse(surface_gates.may_correct_vircle_id(row))
        self.assertTrue(invitations.arrive(row))
        row = PartnerAdmin.objects.get(pk=row.pk)
        self.assertTrue(sp.org_admin_powers_on_record(row))
        self.assertTrue(sp.holds_org_admin_powers(row))

    def test_the_member_test_has_one_home(self):
        self.assertIs(staff_membership.may_hold_roles, sp.may_hold_roles)
