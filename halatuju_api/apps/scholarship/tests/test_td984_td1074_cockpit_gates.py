"""Batch 40: two cockpit fields served only to the seat the matching door lets in.

TD-984: `disbursements[].reference`, `actioned_by` and `note` (a payment run's name travels in
`reference`) go only to a reader of the payment runs (`payments_chain.may_read`), as the Money door
does (TD-983). Every other field of a tranche stays for every case reader.

TD-1074: `shows_reporting_date_box` is True only for a seat the save door (`reporting-date/`,
`_require_app_write` -> `may_write_case`) lets write. A reader who cannot write is not offered the box.
"""
import datetime
from decimal import Decimal
from unittest import mock

from django.test import TestCase, override_settings

from apps.scholarship import payments_chain
from apps.scholarship.models import Disbursement, ScholarshipApplication
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort,
)

APPS = '/api/v1/admin/scholarship/applications/'
LETTER = 'apps.scholarship.course_start.letter_has_date'
RUN_FIELDS = ('reference', 'actioned_by', 'note')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _World(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()
        org = cls.cohort.owning_organisation
        cls.reviewer = make_admin('reviewer', owning_org=org)
        cls.admin = make_admin('admin', owning_org=org)        # the preset: scholars + payments_prepare
        cls.super = make_admin(super_admin=True)

    def get(self, who, app):
        r = authed_client(who).get(f'{APPS}{app.id}/')
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()


class TheTrancheRunFields(_World):
    """TD-984."""

    def setUp(self):
        self.app = make_application('active', cohort=self.cohort, reviewer=self.reviewer)
        Disbursement.objects.create(application=self.app, amount=Decimal('500'), status='released',
                                    sequence=1, reference='vircle:RUN-DEC-2026', actioned_by='maker@example.org',
                                    note='Made up note.')

    def test_a_case_reader_without_the_payment_runs_read_gets_no_run_fields(self):
        self.assertFalse(payments_chain.may_read(self.reviewer))
        rows = self.get(self.reviewer, self.app)['disbursements']
        self.assertEqual(len(rows), 1)
        for key in RUN_FIELDS:
            self.assertNotIn(key, rows[0])
        # The rest of the tranche is unchanged.
        self.assertEqual((rows[0]['amount'], rows[0]['status'], rows[0]['sequence']), ('500.00', 'released', 1))

    def test_a_reader_of_the_payment_runs_still_gets_them(self):
        for seat in (self.admin, self.super):
            with self.subTest(seat=seat.role):
                self.assertTrue(payments_chain.may_read(seat))
                row = self.get(seat, self.app)['disbursements'][0]
                self.assertEqual((row['reference'], row['actioned_by'], row['note']),
                                 ('vircle:RUN-DEC-2026', 'maker@example.org', 'Made up note.'))

    def test_a_seat_that_opens_payments_only_by_the_stored_view_switch_gets_them(self):
        # `payments.view` is the stored View switch `may_read` checks (the Payments door); no `payments_*` key.
        from apps.courses.models import PartnerAdmin
        viewer = make_admin('admin', owning_org=self.cohort.owning_organisation)
        PartnerAdmin.objects.filter(pk=viewer.pk).update(permissions=[k for k in viewer.permissions if not k.startswith('payments_')] + ['payments.view'])
        viewer.refresh_from_db()
        self.assertFalse(any(viewer.has_perm(k) for k in ('payments_prepare', 'payments_check', 'payments_approve')))
        self.assertTrue(payments_chain.may_read(viewer))
        row = self.get(viewer, self.app)['disbursements'][0]
        self.assertEqual((row['reference'], row['actioned_by'], row['note']),
                         ('vircle:RUN-DEC-2026', 'maker@example.org', 'Made up note.'))

    def test_no_viewer_gets_no_run_fields(self):
        from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
        rows = AdminApplicationDetailSerializer().get_disbursements(self.app)
        self.assertTrue(rows)
        self.assertFalse(set(RUN_FIELDS) & set(rows[0]))


class TheReportingDateBox(_World):
    """TD-1074. The case is in the box's window (interviewing, no date recorded, no letter date)."""

    def setUp(self):
        self.app = make_application('interviewing', cohort=self.cohort, reviewer=self.reviewer)
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(reporting_date=None)

    def test_a_reader_who_cannot_write_is_not_offered_the_box(self):
        with mock.patch(LETTER, return_value=False):
            body = self.get(self.admin, self.app)
        self.assertIs(body['can_write'], False)
        self.assertIs(body['shows_reporting_date_box'], False)
        # The save refuses the same seat: the offer now matches the door.
        r = authed_client(self.admin).post(f'{APPS}{self.app.id}/reporting-date/',
                                           {'date': '2026-09-01'}, format='json')
        self.assertEqual(r.status_code, 403, r.content)

    def test_a_writer_is_still_offered_the_box(self):
        for seat in (self.reviewer, self.super):
            with self.subTest(seat=seat.role), mock.patch(LETTER, return_value=False):
                body = self.get(seat, self.app)
                self.assertIs(body['can_write'], True)
                self.assertIs(body['shows_reporting_date_box'], True)

    def test_the_writer_still_gets_false_outside_the_window(self):
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(reporting_date=datetime.date(2026, 9, 1))
        with mock.patch(LETTER, return_value=True):
            self.assertIs(self.get(self.reviewer, self.app)['shows_reporting_date_box'], False)
