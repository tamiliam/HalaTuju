"""2026-12-01 (owner): a never-signed-in invitee shows ONLY under Invitations/Pending.

They are never Active, never counted as working staff, never offered in a pick list (LIST / DISPLAY
filters only: no write path refuses them). ONE rule serves every list: `staff_permissions.signed_in` for a
queryset, its twin `staff_lifecycle.has_signed_in` for one row in hand. A case they already hold keeps its
"assigned to" label. Synthetic names only.
"""
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_gift, staff_permissions
from apps.courses.models import PartnerAdmin, PartnerOrganisation
from apps.scholarship import staff_lifecycle, staff_notifications
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort,
)

ASSIGNABLE = '/api/v1/admin/scholarship/assignable-admins/'
REVIEWERS = '/api/v1/admin/reviewers/'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class SignedInWorkingStaffTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.get(code='brightpath')
        cls.lead = make_admin('org_admin', owning_org=cls.org, uid='si-lead', first_seen_at=timezone.now())
        cls.here = make_admin('reviewer', owning_org=cls.org, uid='si-here', first_seen_at=timezone.now())
        cls.pending = make_admin('reviewer', owning_org=cls.org, uid='si-pending')   # never signed in
        cls.gone = make_admin('reviewer', owning_org=cls.org, uid='si-gone', is_active=False)  # revoked, never in

    def ids(self, path, key):
        return {r['id'] for r in authed_client(self.lead).get(path).json()[key]}

    def test_the_helper_is_one_rule(self):
        qs = PartnerAdmin.objects.filter(pk__in=[self.here.pk, self.pending.pk])
        self.assertEqual(set(staff_permissions.signed_in(qs)), {self.here})
        self.assertTrue(staff_lifecycle.has_signed_in(self.here))
        self.assertFalse(staff_lifecycle.has_signed_in(self.pending))
        self.assertFalse(hasattr(staff_permissions, 'has_signed_in'))   # one row rule, one home

    def test_the_reviewers_list_leaves_a_pending_invitee_out_and_keeps_a_signed_in_one(self):
        ids = self.ids(REVIEWERS, 'reviewers')
        self.assertIn(self.here.pk, ids)
        self.assertNotIn(self.pending.pk, ids)
        self.assertIn(self.gone.pk, ids)   # a revoked row stays listed, with Restore

    def test_the_assign_picker_leaves_a_pending_invitee_out_and_keeps_a_signed_in_one(self):
        ids = self.ids(ASSIGNABLE, 'admins')
        self.assertIn(self.here.pk, ids)
        self.assertNotIn(self.pending.pk, ids)

    def test_a_case_a_pending_invitee_holds_keeps_its_label_but_they_are_not_offered(self):
        case = make_application('assigned', reviewer=self.pending,
                                cohort=make_cohort(owning_organisation=self.org))
        self.assertEqual(case.assigned_to_id, self.pending.pk)
        self.assertNotIn(self.pending.pk, self.ids(ASSIGNABLE, 'admins'))
        case.refresh_from_db()
        self.assertEqual(case.assigned_to.name, self.pending.name)   # the label the case carries
        # The Applications list and the case page still serve the holder's name, and neither crashes.
        r = authed_client(self.lead).get('/api/v1/admin/scholarship/applications/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        row = next(a for a in r.json()['applications'] if a['id'] == case.pk)
        self.assertEqual((row['assigned_to_id'], row['assigned_to_name']), (self.pending.pk, self.pending.name))
        detail = authed_client(self.lead).get(f'/api/v1/admin/scholarship/applications/{case.pk}/')
        self.assertEqual(detail.status_code, 200, detail.content[:300])
        self.assertEqual(detail.json()['assigned_to_name'], self.pending.name)
        # The Reviewers list leaves the pending holder out without tripping on the case they hold.
        self.assertNotIn(self.pending.pk, self.ids(REVIEWERS, 'reviewers'))

    def test_the_gift_report_leaves_a_pending_invitee_out_and_keeps_a_signed_in_one(self):
        ids = set(staff_gift.unchosen_rows().values_list('pk', flat=True))
        self.assertIn(self.here.pk, ids)
        self.assertNotIn(self.pending.pk, ids)

    def test_case_note_alerts_go_to_signed_in_staff_only(self):
        case = make_application('assigned', reviewer=self.here, cohort=make_cohort(owning_organisation=self.org))
        people = {a.pk for a in staff_notifications.org_admin_side(case)}
        self.assertIn(self.lead.pk, people)
        pending_lead = make_admin('org_admin', owning_org=self.org, uid='si-lead2')   # never signed in
        self.assertNotIn(pending_lead.pk, {a.pk for a in staff_notifications.org_admin_side(case)})
