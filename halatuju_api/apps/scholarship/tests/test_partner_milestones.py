"""Partner-organisation comms — milestones + the assignment email (S3, 2026-07-26).

The load-bearing assertions here are about a milestone being told ONCE, never for a state that has
since been reverted, and never lost because the organisation had no address at the time.
"""
import jwt
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import PartnerAdmin, PartnerOrganisation, StudentProfile
from apps.scholarship import partner_comms, partner_notify
from apps.scholarship.gift_sources import submitted_source
from apps.scholarship.models import (
    PartnerEmailLog, PartnerEmailTemplate, ReferralSource, ScholarshipApplication,
    ScholarshipCohort,
)

TEST_JWT_SECRET = 'test-secret-partner-milestones'
LIVE = dict(PARTNER_COMMS_ENABLED=True,
            EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


def _tenant():
    """The seeded house organisation, which owns every source and round here (sources Sprint B)."""
    return PartnerOrganisation.objects.get(code=partner_comms.HOUSE_ORG_CODE)


def _cohort(code):
    return ScholarshipCohort.objects.create(code=code, name='PM', year=2026,
                                            owning_organisation=_tenant())


def _org(code, name=None, email='partner@example.org', owner=None):
    """A SOURCE owned by the house tenant unless told otherwise (sources Sprint B)."""
    org, _ = ReferralSource.objects.update_or_create(
        organisation=owner or _tenant(), code=code,
        defaults={'name': name or code.upper(), 'contact_email': email,
                  'contact_person': 'Partner One', 'is_active': True, 'show_in_apply': True},
    )
    return org


def _app(cohort, chip, status, n):
    prof = StudentProfile.objects.create(
        supabase_user_id=f'pm-{chip}-{status}-{n}', name=f'Student {n}', referral_source=chip)
    # Sources Sprint C: the APPLICATION's own answer attributes it (the submit's rule).
    return ScholarshipApplication.objects.create(
        cohort=cohort, profile=prof, status=status, referral_code=chip,
        source=submitted_source(cohort.owning_organisation_id, chip))


def _seed():
    from django.core.management import call_command
    call_command('seed_partner_email_templates', verbosity=0)
    PartnerEmailTemplate.objects.update(enabled=True)


@override_settings(**LIVE)
class TestMilestones(TestCase):
    @classmethod
    def setUpTestData(cls):
        _seed()
        cls.cohort = _cohort('pm-2026')

    def setUp(self):
        mail.outbox = []

    def test_awaiting_review_is_told_once_then_never_again(self):
        _org('smc')
        app = _app(self.cohort, 'smc', 'profile_complete', 1)
        partner_notify.send_partner_milestones()
        self.assertEqual(len([m for m in mail.outbox if 'completed' in m.subject]), 1)
        app.refresh_from_db()
        self.assertIsNotNone(app.partner_awaiting_notified_at)

        mail.outbox = []
        partner_notify.send_partner_milestones()
        self.assertEqual(mail.outbox, [])

    def test_a_reverted_transition_produces_no_email_at_all(self):
        """The sweep re-checks the CURRENT status. This is why milestones are not sent inline at
        the transition — `revert_if_profile_incomplete` can undo it before the sweep runs."""
        _org('smc')
        app = _app(self.cohort, 'smc', 'profile_complete', 1)
        app.status = 'shortlisted'
        app.save(update_fields=['status'])
        partner_notify.send_partner_milestones()
        self.assertEqual(mail.outbox, [])
        app.refresh_from_db()
        self.assertIsNone(app.partner_awaiting_notified_at)

    def test_an_award_reverted_to_recommended_produces_no_email(self):
        _org('smc')
        app = _app(self.cohort, 'smc', 'awarded', 1)
        app.status = 'recommended'
        app.save(update_fields=['status'])
        partner_notify.send_partner_milestones()
        self.assertEqual([m for m in mail.outbox if 'awarded' in m.subject.lower()], [])

    def test_several_students_share_one_email(self):
        _org('smc')
        for i in range(3):
            _app(self.cohort, 'smc', 'profile_complete', i)
        partner_notify.send_partner_milestones()
        msgs = [m for m in mail.outbox if 'completed' in m.subject]
        self.assertEqual(len(msgs), 1)
        for i in range(3):
            self.assertIn(f'STUDENT {i}', msgs[0].body)

    def test_each_organisation_gets_only_its_own_students(self):
        _org('smc')
        _org('pptm', email='pptm@example.org')
        _app(self.cohort, 'smc', 'profile_complete', 1)
        _app(self.cohort, 'pptm', 'profile_complete', 2)
        partner_notify.send_partner_milestones()
        by_to = {m.to[0]: m.body for m in mail.outbox if 'completed' in m.subject}
        self.assertEqual(len(by_to), 2)
        self.assertIn('STUDENT 1', by_to['partner@example.org'])
        self.assertNotIn('STUDENT 2', by_to['partner@example.org'])

    def test_an_unreachable_organisation_keeps_its_students_UNSTAMPED(self):
        """So they are told once an address exists, rather than silently skipped forever."""
        org = _org('noaddr', email='')
        app = _app(self.cohort, 'noaddr', 'profile_complete', 1)
        partner_notify.send_partner_milestones()
        app.refresh_from_db()
        self.assertIsNone(app.partner_awaiting_notified_at)
        self.assertTrue(PartnerEmailLog.objects.filter(
            organisation=org, kind='awaiting_review', note='no_recipient').exists())

    def test_adding_an_address_later_tells_them_the_backlog(self):
        org = _org('noaddr', email='')
        app = _app(self.cohort, 'noaddr', 'profile_complete', 1)
        partner_notify.send_partner_milestones()
        self.assertEqual(mail.outbox, [])
        ReferralSource.objects.filter(pk=org.pk).update(contact_email='now@example.org')
        partner_notify.send_partner_milestones()
        self.assertEqual(len([m for m in mail.outbox if 'completed' in m.subject]), 1)
        app.refresh_from_db()
        self.assertIsNotNone(app.partner_awaiting_notified_at)

    def test_a_repeated_identical_skip_is_logged_once(self):
        """An hourly sweep would otherwise write the same row 24 times a day per organisation."""
        org = _org('noaddr', email='')
        _app(self.cohort, 'noaddr', 'profile_complete', 1)
        for _ in range(3):
            partner_notify.send_partner_milestones()
        self.assertEqual(PartnerEmailLog.objects.filter(
            organisation=org, kind='awaiting_review', note='no_recipient').count(), 1)

    def test_a_house_org_student_is_never_the_subject_of_a_partner_email(self):
        _org(partner_comms.HOUSE_ORG_CODE, name='BrightPath', email='staff@example.org')
        app = _app(self.cohort, partner_comms.HOUSE_ORG_CODE, 'profile_complete', 1)
        partner_notify.send_partner_milestones()
        self.assertEqual(mail.outbox, [])
        app.refresh_from_db()
        self.assertIsNone(app.partner_awaiting_notified_at)

    def test_a_self_referred_student_is_never_the_subject_of_one_either(self):
        _org('smc')
        app = _app(self.cohort, 'halatuju', 'profile_complete', 1)   # no partner owns this chip
        partner_notify.send_partner_milestones()
        self.assertEqual(mail.outbox, [])
        app.refresh_from_db()
        self.assertIsNone(app.partner_awaiting_notified_at)

    def test_a_big_backlog_is_capped_and_the_rest_follow_next_sweep(self):
        _org('smc')
        for i in range(partner_notify.MAX_MILESTONE_STUDENTS + 3):
            _app(self.cohort, 'smc', 'profile_complete', i)
        partner_notify.send_partner_milestones()
        self.assertEqual(
            ScholarshipApplication.objects.filter(
                partner_awaiting_notified_at__isnull=False).count(),
            partner_notify.MAX_MILESTONE_STUDENTS)
        mail.outbox = []
        partner_notify.send_partner_milestones()
        self.assertEqual(len([m for m in mail.outbox if 'completed' in m.subject]), 1)
        self.assertEqual(
            ScholarshipApplication.objects.filter(
                partner_awaiting_notified_at__isnull=True).count(), 0)

    def test_awarded_covers_the_funded_states(self):
        _org('smc')
        for i, status in enumerate(('awarded', 'active', 'maintenance')):
            _app(self.cohort, 'smc', status, i)
        partner_notify.send_partner_milestones()
        msgs = [m for m in mail.outbox if 'awarded' in m.subject.lower()]
        self.assertEqual(len(msgs), 1)
        self.assertIn('as your own', msgs[0].body)   # the licence to share it as theirs

    def test_the_two_kinds_are_independently_switchable(self):
        _org('smc')
        _app(self.cohort, 'smc', 'profile_complete', 1)
        _app(self.cohort, 'smc', 'awarded', 2)
        PartnerEmailTemplate.objects.filter(kind='awaiting_review').update(enabled=False)
        partner_notify.send_partner_milestones()
        self.assertEqual([m for m in mail.outbox if 'completed' in m.subject], [])
        self.assertEqual(len([m for m in mail.outbox if 'awarded' in m.subject.lower()]), 1)

    @override_settings(PARTNER_COMMS_ENABLED=False)
    def test_platform_flag_off_stamps_nothing(self):
        _org('smc')
        app = _app(self.cohort, 'smc', 'profile_complete', 1)
        partner_notify.send_partner_milestones()
        self.assertEqual(mail.outbox, [])
        app.refresh_from_db()
        self.assertIsNone(app.partner_awaiting_notified_at)

    def test_dry_run_stamps_nothing_so_it_can_be_repeated(self):
        import io
        _org('smc')
        app = _app(self.cohort, 'smc', 'profile_complete', 1)
        out = io.StringIO()
        partner_notify.send_partner_milestones(dry_run=True, out=out)
        self.assertEqual(mail.outbox, [])
        app.refresh_from_db()
        self.assertIsNone(app.partner_awaiting_notified_at)
        self.assertIn('dry-run', out.getvalue())

    def test_a_failed_send_leaves_the_student_unstamped(self):
        from unittest import mock
        _org('smc')
        app = _app(self.cohort, 'smc', 'profile_complete', 1)
        with mock.patch('apps.scholarship.partner_notify.send_partner_email', return_value=False):
            partner_notify.send_partner_milestones()
        app.refresh_from_db()
        self.assertIsNone(app.partner_awaiting_notified_at,
                          'a failed send must be retried, not swallowed')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, **LIVE)
class TestAssignmentEmail(TestCase):
    @classmethod
    def setUpTestData(cls):
        _seed()
        cls.cohort = _cohort('pm-as')
        cls.org = _org('smc')
        cls.other = _org('pptm', email='pptm@example.org')
        cls.org_admin = PartnerAdmin.objects.create(
            supabase_user_id='pm-oa', role='org_admin', is_active=True,
            owning_organisation=_tenant(), name='OrgAdmin', email='oa@example.org', first_seen_at=timezone.now())

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("pm-oa")}')
        mail.outbox = []
        self.app = _app(self.cohort, '', 'profile_complete', 1)   # sourceless student

    def _assign(self, value):
        return self.client.patch(
            f'/api/v1/admin/scholarship/applications/{self.app.id}/witness/',
            {'witness_org': value}, format='json')

    def test_assigning_emails_that_organisation(self):
        r = self._assign('smc')
        self.assertEqual(r.status_code, 200)
        msgs = [m for m in mail.outbox if 'joined' in m.subject]
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0].to, ['partner@example.org'])
        self.assertIn('STUDENT 1', msgs[0].body)

    def test_reassigning_emails_the_NEW_organisation_only(self):
        self._assign('smc')
        mail.outbox = []
        self._assign('pptm')
        recipients = {m.to[0] for m in mail.outbox if 'joined' in m.subject}
        self.assertEqual(recipients, {'pptm@example.org'})

    def test_clearing_the_witness_emails_nobody(self):
        self._assign('smc')
        mail.outbox = []
        r = self._assign(None)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(mail.outbox, [])

    def test_an_email_failure_never_fails_the_assignment(self):
        from unittest import mock
        with mock.patch('apps.scholarship.partner_notify.send_partner_email',
                        side_effect=RuntimeError('smtp down')):
            r = self._assign('smc')
        self.assertEqual(r.status_code, 200, 'the assignment must still succeed')
        self.app.refresh_from_db()
        self.assertEqual(self.app.witness_org_id, self.org.id)

    @override_settings(PARTNER_COMMS_ENABLED=False)
    def test_flag_off_assigns_without_emailing(self):
        r = self._assign('smc')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(mail.outbox, [])

    def test_an_unreachable_organisation_is_assigned_and_logged_not_emailed(self):
        ReferralSource.objects.filter(pk=self.org.pk).update(contact_email='')
        r = self._assign('smc')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(mail.outbox, [])
        self.assertTrue(PartnerEmailLog.objects.filter(
            organisation=self.org, kind='assigned', note='no_recipient').exists())

    def test_the_log_row_names_the_application(self):
        self._assign('smc')
        row = PartnerEmailLog.objects.get(organisation=self.org, kind='assigned', ok=True)
        self.assertEqual(row.application_id, self.app.id)
        self.assertEqual(row.students, 1)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, **LIVE)
class TestTheStudentIsToldToo(TestCase):
    """Request #3, 2026-08-01. The organisation was told the moment it was assigned; the student
    was not, even though that organisation may witness their bursary contract and can see details
    of their application in order to do it. Requester: *"We DO NOT want the student's consent, but
    a notification is a must."*"""

    @classmethod
    def setUpTestData(cls):
        _seed()
        cls.cohort = _cohort('pm-st')
        cls.org = _org('smc', name='Kandaswamy Foundation')
        cls.other = _org('pptm', name='Persatuan Pendidikan Tamil', email='pptm@example.org')
        PartnerAdmin.objects.create(
            supabase_user_id='pm-st-oa', role='org_admin', is_active=True,
            owning_organisation=_tenant(), name='OrgAdmin', email='oa@example.org', first_seen_at=timezone.now())

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("pm-st-oa")}')
        mail.outbox = []
        self.app = _app(self.cohort, '', 'profile_complete', 7)     # sourceless student
        self.app.profile.contact_email = 'student@example.com'
        self.app.profile.save(update_fields=['contact_email'])

    def _assign(self, value):
        return self.client.patch(
            f'/api/v1/admin/scholarship/applications/{self.app.id}/witness/',
            {'witness_org': value}, format='json')

    def _student_mail(self):
        return [m for m in mail.outbox if m.to == ['student@example.com']]

    def test_the_student_is_emailed_and_the_email_names_the_organisation(self):
        r = self._assign('smc')
        self.assertEqual(r.status_code, 200)
        msgs = self._student_mail()
        self.assertEqual(len(msgs), 1)
        self.assertIn('Kandaswamy Foundation', msgs[0].subject)
        self.assertIn('Kandaswamy Foundation', msgs[0].body)

    def test_it_says_plainly_what_the_organisation_can_do_and_see(self):
        """The owner's call on the copy: name the access rather than only the warm half — it is
        the requester's own reason for insisting on a notification."""
        self._assign('smc')
        body = self._student_mail()[0].body
        self.assertIn('witness', body)
        self.assertIn('certain details of your application', body)
        # …and it asks for nothing: there is no consent in this flow, by design.
        self.assertIn('do not need to do anything', body)

    def test_it_comes_from_the_general_sender_not_the_interview_alias(self):
        """`_send_html` defaults to interview@ (its main caller) and stamps interview unsubscribe
        headers. Both are wrong on a message that has nothing to do with an interview."""
        self._assign('smc')
        msg = self._student_mail()[0]
        self.assertNotIn('interview@', msg.from_email)
        self.assertNotIn('interview@', ''.join(msg.reply_to))

    def test_it_is_bilingual_and_the_malay_half_is_actually_in_malay(self):
        """Flattening a bilingual email into one template body is where this quietly goes wrong:
        `programme_name` and `team_signoff` resolve to ENGLISH, so the Malay half rendered
        "Program BrightPath Bursary" signed by "The BrightPath Bursary Team" until the ms tokens
        existed. Both halves must read as their own language."""
        self._assign('smc')
        body = self._student_mail()[0].body
        self.assertIn('saksi', body)                                  # the BM mirror is present
        self.assertIn('Program Bursari BrightPath', body)             # ms programme name
        self.assertIn('Pasukan Program Bursari BrightPath', body)     # ms sign-off
        self.assertIn('The BrightPath Bursary Team', body)            # …and the en one survives

    def test_a_change_of_organisation_tells_the_student_who_holds_their_details_now(self):
        self._assign('smc')
        mail.outbox = []
        self._assign('pptm')
        msgs = self._student_mail()
        self.assertEqual(len(msgs), 1)
        self.assertIn('Persatuan Pendidikan Tamil', msgs[0].subject)

    def test_re_saving_the_same_organisation_does_not_email_again(self):
        """An administrator re-saving the form is not news; the student has been told this fact."""
        self._assign('smc')
        mail.outbox = []
        r = self._assign('smc')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._student_mail(), [])

    def test_clearing_the_assignment_emails_the_student_nothing(self):
        """"Your organisation has been removed" is a different message, and one nobody asked for."""
        self._assign('smc')
        mail.outbox = []
        r = self._assign(None)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._student_mail(), [])

    def test_a_student_with_no_address_is_still_assigned(self):
        self.app.profile.contact_email = ''
        self.app.profile.save(update_fields=['contact_email'])
        r = self._assign('smc')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertEqual(self.app.witness_org_id, self.org.id)
        self.assertEqual(self._student_mail(), [])

    def test_a_failure_in_THIS_email_never_undoes_the_assignment(self):
        """Patched at the student mailer itself, not at something upstream of it — a guard that
        swallows an error raised before the code under test proves nothing about the guard."""
        from unittest import mock
        with mock.patch('apps.scholarship.partner_notify.send_partner_email',
                        side_effect=RuntimeError('smtp down')):
            r = self._assign('smc')
        self.assertEqual(r.status_code, 200, 'the assignment must still succeed')
        self.app.refresh_from_db()
        self.assertEqual(self.app.witness_org_id, self.org.id)

    def test_the_switch_stops_the_student_email_without_touching_the_org_one(self):
        """The switch is the row on the Sources screen — a stored value the owner can see and
        change, not a deployment setting only an engineer knows about."""
        PartnerEmailTemplate.objects.filter(kind='student_assigned').update(enabled=False)
        r = self._assign('smc')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._student_mail(), [])
        self.assertEqual(len([m for m in mail.outbox if 'joined' in m.subject]), 1)

    def test_the_wording_the_owner_edits_is_the_wording_that_sends(self):
        """The row would be a lie otherwise: an editor whose text never reaches anyone."""
        PartnerEmailTemplate.objects.filter(kind='student_assigned').update(
            subject='A note about {org_name}', body='Hi {student_name},\n\nEdited copy.')
        self._assign('smc')
        msg = self._student_mail()[0]
        self.assertEqual(msg.subject, 'A note about Kandaswamy Foundation')
        self.assertIn('Edited copy.', msg.body)

    @override_settings(PARTNER_COMMS_ENABLED=False)
    def test_the_student_is_told_even_while_partner_comms_are_dark(self):
        """The two are independent gates. Partner comms being off is about what ORGANISATIONS
        receive; it must not silently withhold a notification the student is owed."""
        r = self._assign('smc')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(self._student_mail()), 1)
