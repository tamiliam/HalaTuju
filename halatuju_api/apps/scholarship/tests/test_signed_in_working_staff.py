"""2026-12-01 (owner): a never-signed-in invitee is not working staff.

Lead ruling B (2026-12-02, keeping the owner's 23 Nov ruling): they stay LISTED on the Reviewers table
and page, labelled "Not signed in yet" (`signed_in` False), and are never pickable. They are never Active, never counted as working staff, never offered in a pick list.
Some writes DO refuse them: Pause and the gift save answer 404 (the Reviewers actionable read applies the
filter), and assigning them a new case is refused with not_signed_in. ONE rule serves every list: `staff_permissions.signed_in` for a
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
from apps.scholarship.staff_notifications import logger as notifications_logger

ASSIGNABLE = '/api/v1/admin/scholarship/assignable-admins/'
REVIEWERS = '/api/v1/admin/reviewers/'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class SignedInWorkingStaffTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.get(code='brightpath')
        cls.lead = make_admin('org_admin', owning_org=cls.org, uid='si-lead', first_seen_at=timezone.now())
        cls.here = make_admin('reviewer', owning_org=cls.org, uid='si-here', first_seen_at=timezone.now())
        cls.pending = make_admin('reviewer', owning_org=cls.org, uid='si-pending', first_seen_at=None)   # never signed in
        cls.gone = make_admin('reviewer', owning_org=cls.org, uid='si-gone', is_active=False, first_seen_at=None)  # revoked, never in

    def ids(self, path, key):
        return {r['id'] for r in authed_client(self.lead).get(path).json()[key]}

    def test_the_helper_is_one_rule(self):
        qs = PartnerAdmin.objects.filter(pk__in=[self.here.pk, self.pending.pk])
        self.assertEqual(set(staff_permissions.signed_in(qs)), {self.here})
        self.assertTrue(staff_lifecycle.has_signed_in(self.here))
        self.assertFalse(staff_lifecycle.has_signed_in(self.pending))
        self.assertFalse(hasattr(staff_permissions, 'has_signed_in'))   # one row rule, one home

    def test_the_reviewers_list_labels_a_pending_invitee_and_keeps_a_signed_in_one(self):
        # Lead ruling B (2026-12-02): the pending invitee is LISTED, with `signed_in` False (the web's
        # "Not signed in yet" in place of Active); a signed-in reviewer carries True.
        rows = {r['id']: r for r in authed_client(self.lead).get(REVIEWERS).json()['reviewers']}
        self.assertIs(rows[self.here.pk]['signed_in'], True)
        self.assertIs(rows[self.pending.pk]['signed_in'], False)
        self.assertIn(self.gone.pk, rows)   # a revoked row stays listed, with Restore

    def test_the_reviewer_page_opens_for_a_pending_invitee_with_the_same_signal(self):
        client = authed_client(self.lead)
        for who, seen in ((self.pending, False), (self.here, True)):
            r = client.get(f'{REVIEWERS}{who.pk}/')
            self.assertEqual(r.status_code, 200, r.content[:200])
            body = r.json()
            self.assertEqual((body['signed_in'], body['person']['signed_in']), (seen, seen))
            self.assertIs(body['pausable'], seen)   # Pause is for working staff only (endpoint below)

    def test_a_listed_pending_invitee_is_still_never_picked(self):
        from unittest.mock import patch
        self.assertIn(self.pending.pk, self.ids(REVIEWERS, 'reviewers'))
        self.assertNotIn(self.pending.pk, self.ids(ASSIGNABLE, 'admins'))
        case = make_application('profile_complete', cohort=make_cohort(owning_organisation=self.org))
        with patch('apps.scholarship.services.assignment.is_ready_for_assignment', return_value=True):
            r = authed_client(self.lead).post(f'/api/v1/admin/scholarship/applications/{case.pk}/assign/',
                                              {'reviewer_id': self.pending.pk}, format='json')
        self.assertEqual((r.status_code, r.json().get('code')), (400, 'not_signed_in'), r.content[:200])
        case.refresh_from_db()
        self.assertIsNone(case.assigned_to_id)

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
        # The Reviewers list keeps the pending holder (lead ruling B) without tripping on the case they hold.
        self.assertIn(self.pending.pk, self.ids(REVIEWERS, 'reviewers'))

    def test_the_gift_report_leaves_a_pending_invitee_out_and_keeps_a_signed_in_one(self):
        ids = set(staff_gift.unchosen_rows().values_list('pk', flat=True))
        self.assertIn(self.here.pk, ids)
        self.assertNotIn(self.pending.pk, ids)

    def test_case_note_alerts_go_to_signed_in_staff_only(self):
        case = make_application('assigned', reviewer=self.here, cohort=make_cohort(owning_organisation=self.org))
        people = {a.pk for a in staff_notifications.org_admin_side(case)}
        self.assertIn(self.lead.pk, people)
        pending_lead = make_admin('org_admin', owning_org=self.org, uid='si-lead2', first_seen_at=None)   # never signed in
        self.assertNotIn(pending_lead.pk, {a.pk for a in staff_notifications.org_admin_side(case)})

    def test_the_case_note_alert_warns_once_with_ids_only_when_it_reaches_nobody(self):
        # An org with no signed-in staff who may work students: the note reaches nobody.
        empty_org = PartnerOrganisation.objects.create(code='si-empty-org', name='Empty Org')
        make_admin('org_admin', owning_org=empty_org, uid='si-empty-lead', first_seen_at=None)   # never signed in
        case = make_application('assigned', cohort=make_cohort(owning_organisation=empty_org))
        with self.assertLogs(notifications_logger, level='WARNING') as caught:
            self.assertEqual(staff_notifications.org_admin_side(case), [])
        self.assertEqual(len(caught.records), 1)
        line = caught.records[0].getMessage()
        self.assertNotIn('@', line)
        self.assertIn(str(case.pk), line)
        # Somebody found: no warning at all.
        found_case = make_application('assigned', reviewer=self.here, cohort=make_cohort(owning_organisation=self.org))
        with self.assertNoLogs(notifications_logger, level='WARNING'):
            self.assertTrue(staff_notifications.org_admin_side(found_case))

    def test_a_listed_pending_invitee_stays_fenced_to_their_own_organisation(self):
        # Lead ruling B lists a pending invitee; the org-fence still holds. Another organisation's admin
        # never sees them on the list and gets 404 (never 403) on their page; their own admin sees them.
        other_org = PartnerOrganisation.objects.create(code='si-fence-org', name='Fence Org')
        stranger = make_admin('org_admin', owning_org=other_org, uid='si-fence-lead', first_seen_at=timezone.now())
        stranger_client = authed_client(stranger)
        reply = stranger_client.get(REVIEWERS)
        self.assertEqual(reply.status_code, 200, reply.content[:200])   # their own list opens
        self.assertNotIn(self.pending.pk, {r['id'] for r in reply.json()['reviewers']})
        r = stranger_client.get(f'{REVIEWERS}{self.pending.pk}/')
        self.assertEqual(r.status_code, 404, r.content[:200])
        own = {r['id']: r for r in authed_client(self.lead).get(REVIEWERS).json()['reviewers']}
        self.assertIs(own[self.pending.pk]['signed_in'], False)

    def test_a_pending_invitee_reviewer_is_404_on_pause_and_programme_but_a_signed_in_one_is_not(self):
        # Lead ruling B (2026-12-02): the detail page now opens for them (test above); these two writes
        # stay working-staff only.
        client = authed_client(self.lead)
        for who, expected_404 in ((self.pending, True), (self.here, False)):
            base = f'{REVIEWERS}{who.pk}/'
            replies = [client.post(base + 'pause/', {'paused': True}, format='json'),
                       client.post(base + 'programme/', {'programme_ids': []}, format='json')]
            for r in replies:
                if expected_404:
                    self.assertEqual(r.status_code, 404, r.content[:200])
                else:
                    self.assertNotEqual(r.status_code, 404, r.content[:200])
