"""Permission slice P3 (TD-966), review round 1: the fixes the review asked for, each pinned.

- H1: the Monday partner-digest sweep runs to the end over SEVERAL sources in SEVERAL organisations, for
  both weekly kinds, each source getting its own organisation's switch. (A variable reused inside the loop
  once broke it on the second source.)
- M1: the seed command's --reset touches the PLATFORM DEFAULT only, never an organisation's own copy.
- L3: two first saves at the same moment end in one copy carrying the second edit, never a 500.
- L4: a save that changes nothing makes no copy; a super's ?org= names only a tenant organisation.
"""
import io
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import partner_notify, partner_templates
from apps.scholarship.models import PartnerEmailTemplate as T
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org, make_source,
)

DETAIL = '/api/v1/admin/scholarship/partner-emails/{}/'
WEEKLY = ('weekly_summary', 'shortlisted_followup')


def waiting_student(cohort, source):
    """A shortlisted student still finishing, applied a month ago: counted by the summary and chased."""
    app = make_application('shortlisted', cohort=cohort, source=source)
    ScholarshipApplication.objects.filter(pk=app.pk).update(submitted_at=timezone.now() - timedelta(days=30))


@override_settings(PARTNER_COMMS_ENABLED=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class TestTheDigestSweepReachesEverySource(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_partner_email_templates', stdout=io.StringIO())
        T.objects.filter(organisation=None, kind__in=WEEKLY).update(enabled=True)
        cls.org_off, cls.org_on = make_org(), make_org()
        # Organisation OFF has its own copy of both weekly emails, switched off; ON reads the default (on).
        for kind in WEEKLY:
            copy = partner_templates.row_to_edit(kind, cls.org_off.pk)
            copy.enabled = False
            copy.save()
        cls.sources = {}
        for org, codes in ((cls.org_off, ('p3r1-off-a',)), (cls.org_on, ('p3r1-on-a', 'p3r1-on-b', 'p3r1-on-c'))):
            cohort = make_cohort(owning_organisation=org)
            for code in codes:
                src = make_source(organisation=org, code=code, contact_email=f'{code}@example.test')
                cls.sources[code] = src
                waiting_student(cohort, src)
                waiting_student(cohort, src)

    def setUp(self):
        mail.outbox = []

    def test_every_source_is_processed_for_both_weekly_kinds(self):
        summary = partner_notify.send_partner_digests()
        for kind in WEEKLY:
            with self.subTest(kind=kind):
                self.assertEqual(summary[kind], {'sent': 3, 'skipped': 1, 'off': False})

    def test_each_source_hears_by_its_own_organisations_switch(self):
        partner_notify.send_partner_digests()
        to = sorted(addr for m in mail.outbox for addr in m.to)
        on = sorted(f'{c}@example.test' for c in ('p3r1-on-a', 'p3r1-on-b', 'p3r1-on-c'))
        self.assertEqual(to, sorted(on * 2))                  # each ON source: a summary and a chase list
        self.assertNotIn('p3r1-off-a@example.test', to)       # its organisation switched both off
        self.assertEqual(len([m for m in mail.outbox if 'not finished' in m.subject]), 3)

    def test_a_second_run_still_chases_every_source(self):
        """The chase list repeats while nobody has moved; a sweep that died part-way would not."""
        partner_notify.send_partner_digests()
        mail.outbox = []
        summary = partner_notify.send_partner_digests()
        self.assertEqual(summary['shortlisted_followup']['sent'], 3)


class TestTheSeedResetLeavesOrganisationCopiesAlone(TestCase):
    def test_reset_rewrites_the_default_and_not_the_copy(self):
        call_command('seed_partner_email_templates', stdout=io.StringIO())
        org = make_org()
        copy = partner_templates.row_to_edit('weekly_summary', org.pk)
        copy.body = copy.body + '\n\nOUR OWN WORDS'
        copy.save()
        T.objects.filter(kind='weekly_summary', organisation=None).update(body='STALE DEFAULT')

        call_command('seed_partner_email_templates', '--reset', stdout=io.StringIO())

        self.assertIn('OUR OWN WORDS', T.objects.get(kind='weekly_summary', organisation=org).body)
        self.assertNotEqual(T.objects.get(kind='weekly_summary', organisation=None).body, 'STALE DEFAULT')
        self.assertEqual(T.objects.filter(kind='weekly_summary').count(), 2)

    def test_a_plain_seed_still_makes_the_default_when_only_a_copy_exists(self):
        org = make_org()
        T.objects.create(kind='weekly_summary', organisation=org, subject='s', body='b')
        call_command('seed_partner_email_templates', stdout=io.StringIO())
        self.assertTrue(T.objects.filter(kind='weekly_summary', organisation=None).exists())
        self.assertEqual(T.objects.get(kind='weekly_summary', organisation=org).body, 'b')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, PARTNER_COMMS_ENABLED=False)
class TestSavingACopy(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_partner_email_templates', stdout=io.StringIO())
        cls.tenant = make_org()
        make_cohort(owning_organisation=cls.tenant)            # owns a programme: a tenant
        cls.referral = make_org()                               # owns nothing: a referral partner row
        cls.editor = make_admin('reviewer', owning_org=cls.tenant)
        cls.editor.permissions = ['sources.view', 'sources.edit']
        cls.editor.save(update_fields=['permissions'])
        cls.super = make_admin(super_admin=True)

    def patch(self, who, kind, data, org=None):
        url = DETAIL.format(kind) + (f'?org={org.code}' if org is not None else '')
        return authed_client(who).patch(url, data, format='json')

    def test_a_save_that_changes_nothing_makes_no_copy(self):
        default = T.objects.get(kind='weekly_summary', organisation=None)
        r = self.patch(self.editor, 'weekly_summary',
                       {'enabled': default.enabled, 'subject': default.subject, 'body': default.body})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['wording'], 'default')
        self.assertFalse(T.objects.filter(organisation=self.tenant).exists())

    def test_a_real_change_still_makes_one_copy(self):
        default = T.objects.get(kind='weekly_summary', organisation=None)
        r = self.patch(self.editor, 'weekly_summary', {'enabled': not default.enabled})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['wording'], 'own')
        self.assertEqual(T.objects.filter(organisation=self.tenant).count(), 1)

    def test_a_super_may_name_a_tenant(self):
        default = T.objects.get(kind='weekly_summary', organisation=None)
        r = self.patch(self.super, 'weekly_summary', {'enabled': not default.enabled}, org=self.tenant)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(T.objects.filter(organisation=self.tenant).exists())

    def test_a_super_may_not_name_a_referral_partner(self):
        r = self.patch(self.super, 'weekly_summary', {'enabled': False}, org=self.referral)
        self.assertEqual(r.status_code, 404)
        get = authed_client(self.super).get(f'/api/v1/admin/scholarship/partner-emails/?org={self.referral.code}')
        self.assertEqual(get.status_code, 404)
        self.assertFalse(T.objects.filter(organisation=self.referral).exists())

    def test_two_first_saves_at_once_end_in_one_copy_with_the_second_edit(self):
        """The other save inserts its copy between this one's read and its insert."""
        real = partner_templates.row_to_edit
        calls = {'n': 0}

        def racing(kind, org):
            row = real(kind, org)
            calls['n'] += 1
            if calls['n'] == 1:                                  # the rival lands its copy first
                T.objects.create(kind=kind, organisation_id=org, enabled=row.enabled,
                                 subject='RIVAL SUBJECT', body=row.body)
            return row

        with mock.patch.object(partner_templates, 'row_to_edit', side_effect=racing):
            r = self.patch(self.editor, 'weekly_summary', {'subject': 'MY SUBJECT'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['subject'], 'MY SUBJECT')
        copies = T.objects.filter(kind='weekly_summary', organisation=self.tenant)
        self.assertEqual(copies.count(), 1)
        self.assertEqual(copies.get().subject, 'MY SUBJECT')

    def test_the_retry_applies_only_the_fields_this_save_sent(self):
        """A sends only the switch flipped; the rival's first save already wrote a new body. B's body stays."""
        real = partner_templates.row_to_edit
        calls = {'n': 0}
        flip = not T.objects.get(kind='weekly_summary', organisation=None).enabled

        def racing(kind, org):
            row = real(kind, org)
            calls['n'] += 1
            if calls['n'] == 1:
                T.objects.create(kind=kind, organisation_id=org, enabled=row.enabled,
                                 subject=row.subject, body='RIVAL BODY')
            return row

        with mock.patch.object(partner_templates, 'row_to_edit', side_effect=racing):
            r = self.patch(self.editor, 'weekly_summary', {'enabled': flip})
        self.assertEqual(r.status_code, 200)
        copy = T.objects.get(kind='weekly_summary', organisation=self.tenant)
        self.assertEqual(copy.body, 'RIVAL BODY')
        self.assertEqual(copy.enabled, flip)
        self.assertEqual(r.json()['body'], 'RIVAL BODY')

    def test_a_no_change_save_replies_from_the_default_with_its_updated_at(self):
        default = T.objects.get(kind='weekly_summary', organisation=None)
        r = self.patch(self.editor, 'weekly_summary', {'enabled': default.enabled})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['updated_at'], default.updated_at.isoformat())
        self.assertFalse(T.objects.filter(organisation=self.tenant).exists())

    def test_an_insert_failure_that_is_not_the_race_is_not_swallowed(self):
        from apps.scholarship.views_admin import org_emails
        row = partner_templates.row_to_edit('weekly_summary', self.tenant.pk)
        with mock.patch.object(T, 'save', side_effect=IntegrityError('other')), \
                self.assertRaises(IntegrityError):
            org_emails._save_wording(row, 'weekly_summary', self.tenant.pk, {'subject': 'New'}, '')
