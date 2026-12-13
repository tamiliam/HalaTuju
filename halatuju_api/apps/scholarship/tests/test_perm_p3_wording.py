"""Permission slice P3 (TD-966, owner choice (c), 8 and 12 Dec 2026): each organisation's OWN email wording.

- A `PartnerEmailTemplate` row with no organisation is the PLATFORM DEFAULT; only a super edits it.
- An organisation reads its own copy if it has one, else the default. Its FIRST save makes its own copy
  and leaves the default as it was. A reset deletes the copy, so it reads the default again.
- Every send resolves the organisation from the thing being sent, and `enabled` comes from the row chosen.
- The INVITATION wording (Invitations -> Emails) reads on `invitations.view` and writes on `invitations.edit`,
  inside the same-organisation fence. The partner and reviewer wording keep the Sources keys (TD-965).

Each seat holds EXACTLY the keys it names (the label's preset taken away).
"""
import io

from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.courses.models import PartnerAdmin
from apps.scholarship import partner_notify, partner_templates
from apps.scholarship.emails import invitation_mail, reviewer_mail
from apps.scholarship.models import PartnerEmailTemplate as T
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_cohort, make_org, make_source,
)

LIST = '/api/v1/admin/scholarship/partner-emails/'


def detail(kind):
    return f'{LIST}{kind}/'


def exact(org, keys):
    """A `reviewer`-label member of `org` holding exactly `keys`. Not the `admin` label: a seat on the Admins
    table is granted `invitations.view` by the table itself (`TABLE_GRANTS`), so it could never be keyless."""
    person = make_admin('reviewer', owning_org=org)
    PartnerAdmin.objects.filter(pk=person.pk).update(permissions=list(keys))
    person.refresh_from_db()
    return person


def default(kind):
    return T.objects.get(kind=kind, organisation=None)


def edited(kind, marker):
    """A body the save guard accepts: the default's own wording plus a marker line."""
    return default(kind).body + f'\n\n{marker}'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, PARTNER_COMMS_ENABLED=False)
class _TwoOrganisations(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_partner_email_templates', stdout=io.StringIO())
        cls.org_a, cls.org_b = make_org(), make_org()
        for org in (cls.org_a, cls.org_b):      # each owns a programme, so each is a TENANT (a super's ?org=)
            make_cohort(owning_organisation=org)
        cls.inv_view_a = exact(cls.org_a, ['invitations.view'])
        cls.inv_edit_a = exact(cls.org_a, ['invitations.edit'])
        cls.src_a = exact(cls.org_a, ['sources.view', 'sources.edit'])
        cls.team_a = exact(cls.org_a, ['team.view', 'team.edit'])      # TD-965 A2: the reviewer wording
        cls.team_view_a = exact(cls.org_a, ['team.view'])
        cls.no_key_a = exact(cls.org_a, [])
        cls.inv_view_b = exact(cls.org_b, ['invitations.view'])
        cls.inv_edit_b = exact(cls.org_b, ['invitations.edit'])
        cls.super = make_admin(super_admin=True)

    def patch(self, who, kind, data, org=None):
        url = detail(kind) + (f'?org={org.code}' if org is not None else '')
        return authed_client(who).patch(url, data, format='json')

    def invites(self, who, org=None):
        url = LIST + '?family=invite' + (f'&org={org.code}' if org is not None else '')
        return authed_client(who).get(url)

    def tab_row(self, who, kind, org=None):
        r = self.invites(who, org)
        self.assertEqual(r.status_code, 200)
        return next(t for t in r.json()['templates'] if t['kind'] == kind)


class TestOneOrganisationsEditNeverMovesAnother(_TwoOrganisations):
    def test_organisation_b_edit_changes_neither_a_send_nor_a_tab(self):
        r = self.patch(self.inv_edit_b, 'invite_sponsor', {'body': edited('invite_sponsor', 'WORDS OF B')})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['wording'], 'own')
        # B's own send and tab carry B's words.
        _s, body_b = invitation_mail.build_sponsor_invitation_email(org_name='B', org=self.org_b.pk)
        self.assertIn('WORDS OF B', body_b)
        self.assertIn('WORDS OF B', self.tab_row(self.inv_view_b, 'invite_sponsor')['body'])
        # A's send, A's tab and the platform default do not.
        _s, body_a = invitation_mail.build_sponsor_invitation_email(org_name='A', org=self.org_a.pk)
        self.assertNotIn('WORDS OF B', body_a)
        row_a = self.tab_row(self.inv_view_a, 'invite_sponsor')
        self.assertNotIn('WORDS OF B', row_a['body'])
        self.assertEqual(row_a['wording'], 'default')
        self.assertNotIn('WORDS OF B', default('invite_sponsor').body)

    def test_a_staff_welcome_reads_the_inviting_organisations_copy(self):
        self.patch(self.inv_edit_a, 'invite_reviewer', {'body': edited('invite_reviewer', 'A WELCOMES YOU')})
        _s, own = reviewer_mail.build_partner_welcome_email('x@example.test', 'Test', 'reviewer',
                                                            temp_password='Tmp-0000-Test', org=self.org_a.pk)
        _s, other = reviewer_mail.build_partner_welcome_email('x@example.test', 'Test', 'reviewer',
                                                              temp_password='Tmp-0000-Test', org=self.org_b.pk)
        self.assertIn('A WELCOMES YOU', own)
        self.assertNotIn('A WELCOMES YOU', other)


class TestFallBackAndCopyOnFirstSave(_TwoOrganisations):
    def test_no_copy_reads_the_default(self):
        self.assertEqual(partner_templates.template_for('invite_mentor', self.org_a.pk),
                         default('invite_mentor'))
        row = self.tab_row(self.inv_view_a, 'invite_mentor')
        self.assertEqual(row['wording'], 'default')
        self.assertEqual(row['body'], default('invite_mentor').body)

    def test_the_first_save_makes_a_copy_and_leaves_the_default(self):
        before = default('invite_mentor').body
        r = self.patch(self.inv_edit_a, 'invite_mentor', {'body': edited('invite_mentor', 'COPY OF A')})
        self.assertEqual(r.status_code, 200)
        copy = T.objects.get(kind='invite_mentor', organisation=self.org_a)
        self.assertIn('COPY OF A', copy.body)
        self.assertEqual(copy.subject, default('invite_mentor').subject)     # the rest copied over
        self.assertEqual(default('invite_mentor').body, before)
        # A second save writes the same copy: still one row for A.
        self.patch(self.inv_edit_a, 'invite_mentor', {'subject': 'A new subject'})
        self.assertEqual(T.objects.filter(kind='invite_mentor', organisation=self.org_a).count(), 1)

    def test_reset_returns_to_the_default(self):
        self.patch(self.inv_edit_a, 'invite_mentor', {'body': edited('invite_mentor', 'COPY OF A')})
        r = self.patch(self.inv_edit_a, 'invite_mentor', {'reset': True})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['wording'], 'default')
        self.assertFalse(T.objects.filter(kind='invite_mentor', organisation=self.org_a).exists())
        self.assertTrue(T.objects.filter(kind='invite_mentor', organisation=None).exists())

    def test_a_reset_of_the_default_itself_is_refused(self):
        r = self.patch(self.super, 'invite_mentor', {'reset': True})
        self.assertEqual(r.status_code, 400)
        self.assertTrue(T.objects.filter(kind='invite_mentor', organisation=None).exists())

    def test_an_unknown_kind_is_404_and_makes_no_row(self):
        r = self.patch(self.src_a, 'no_such_kind', {'body': 'x'})
        self.assertEqual(r.status_code, 404)
        self.assertFalse(T.objects.filter(organisation=self.org_a).exists())


class TestOnlyASuperEditsTheDefault(_TwoOrganisations):
    def test_a_super_with_no_organisation_named_edits_the_default(self):
        r = self.patch(self.super, 'invite_source', {'body': edited('invite_source', 'PLATFORM WORDS')})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['wording'], 'platform')
        self.assertIn('PLATFORM WORDS', default('invite_source').body)
        self.assertFalse(T.objects.filter(kind='invite_source', organisation__isnull=False).exists())
        # Every organisation without a copy now reads it.
        self.assertIn('PLATFORM WORDS', self.tab_row(self.inv_view_b, 'invite_source')['body'])

    def test_a_super_naming_an_organisation_edits_that_organisations_copy(self):
        before = default('invite_source').body
        r = self.patch(self.super, 'invite_source', {'body': edited('invite_source', 'FOR A')}, org=self.org_a)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['wording'], 'own')
        self.assertIn('FOR A', T.objects.get(kind='invite_source', organisation=self.org_a).body)
        self.assertEqual(default('invite_source').body, before)

    def test_no_organisation_member_can_write_the_default(self):
        before = default('invite_source').body
        self.patch(self.inv_edit_a, 'invite_source', {'body': edited('invite_source', 'NOT THE DEFAULT')})
        self.assertEqual(default('invite_source').body, before)


class TestTheInvitationWordingGates(_TwoOrganisations):
    def test_invitations_change_in_the_same_organisation_may_edit(self):
        r = self.patch(self.inv_edit_a, 'invite_admin', {'body': edited('invite_admin', 'OK')})
        self.assertEqual(r.status_code, 200)

    def test_invitations_view_may_read(self):
        self.assertEqual(self.invites(self.inv_view_a).status_code, 200)

    def test_invitations_view_alone_may_not_edit(self):
        r = self.patch(self.inv_view_a, 'invite_admin', {'body': edited('invite_admin', 'NO')})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(T.objects.filter(organisation=self.org_a).exists())

    def test_the_old_sources_keys_alone_may_neither_read_nor_edit_it(self):
        self.assertEqual(self.invites(self.src_a).status_code, 403)
        r = self.patch(self.src_a, 'invite_admin', {'body': edited('invite_admin', 'NO')})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(T.objects.filter(organisation=self.org_a).exists())

    def test_another_organisation_is_refused(self):
        r = self.patch(self.inv_edit_b, 'invite_admin', {'body': edited('invite_admin', 'NO')}, org=self.org_a)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.invites(self.inv_view_b, org=self.org_a).status_code, 404)
        self.assertFalse(T.objects.filter(organisation=self.org_a).exists())

    def test_no_key_is_refused(self):
        self.assertEqual(self.invites(self.no_key_a).status_code, 403)
        r = self.patch(self.no_key_a, 'invite_admin', {'body': edited('invite_admin', 'NO')})
        self.assertEqual(r.status_code, 403)

    def test_the_partner_wording_keeps_the_sources_keys_and_the_reviewer_wording_is_on_team(self):
        # Invitations Change opens neither. TD-965 A2: the reviewer wording (Team -> Emails) reads on Team View
        # and writes on Team Change; Sources keys alone no longer open it.
        T.objects.filter(kind__in=('weekly_summary', 'reviewer_assigned'), organisation=None).update(enabled=True)
        for kind, writer, refused in (('weekly_summary', self.src_a, (self.inv_edit_a, self.team_a)),
                                      ('reviewer_assigned', self.team_a,
                                       (self.inv_edit_a, self.src_a, self.team_view_a))):
            with self.subTest(kind=kind):
                for who in refused:
                    self.assertEqual(self.patch(who, kind, {'enabled': False}).status_code, 403, who.pk)
                r = self.patch(writer, kind, {'enabled': False})
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()['wording'], 'own')
                self.assertTrue(T.objects.filter(kind=kind, organisation=self.org_a).exists())


class TestEnabledComesFromTheChosenRow(_TwoOrganisations):
    def test_a_reviewer_email_switched_off_by_one_organisation_still_goes_for_another(self):
        T.objects.filter(kind='reviewer_assigned', organisation=None).update(enabled=True)
        self.patch(self.team_a, 'reviewer_assigned', {'enabled': False})
        self.assertIs(reviewer_mail._reviewer_render('reviewer_assigned', 'r@example.test', {}, org=self.org_a.pk),
                      reviewer_mail._REVIEWER_STOPPED)
        self.assertIsNot(reviewer_mail._reviewer_render('reviewer_assigned', 'r@example.test', {},
                                                        org=self.org_b.pk),
                         reviewer_mail._REVIEWER_STOPPED)

    def test_an_organisation_switched_on_sends_while_the_default_is_off(self):
        T.objects.filter(kind='qc_returned', organisation=None).update(enabled=False)
        own = partner_templates.row_to_edit('qc_returned', self.org_a.pk)
        own.enabled = True
        own.save()
        self.assertIsNot(reviewer_mail._reviewer_render('qc_returned', 'r@example.test', {}, org=self.org_a.pk),
                         reviewer_mail._REVIEWER_STOPPED)
        self.assertIs(reviewer_mail._reviewer_render('qc_returned', 'r@example.test', {}, org=self.org_b.pk),
                      reviewer_mail._REVIEWER_STOPPED)

    @override_settings(PARTNER_COMMS_ENABLED=True)
    def test_the_digest_sweep_reads_each_sources_organisation_row_in_one_query(self):
        T.objects.filter(kind='weekly_summary', organisation=None).update(enabled=True)
        own = partner_templates.row_to_edit('weekly_summary', self.org_a.pk)
        own.enabled = False
        own.save()
        sources = [make_source(organisation=self.org_a), make_source(organisation=self.org_b)]
        with CaptureQueriesContext(connection) as q:
            rows = partner_notify._sendable('weekly_summary', sources)
        self.assertEqual(len(q.captured_queries), 1)
        self.assertNotIn(self.org_a.pk, rows)                   # A switched it off for itself
        self.assertEqual(rows[self.org_b.pk], default('weekly_summary'))


class TestTheLookupIsOneQuery(_TwoOrganisations):
    def test_template_for_is_one_query_and_prefers_the_copy(self):
        self.patch(self.inv_edit_a, 'invite_admin', {'body': edited('invite_admin', 'MINE')})
        with CaptureQueriesContext(connection) as q:
            row = partner_templates.template_for('invite_admin', self.org_a)
        self.assertEqual(len(q.captured_queries), 1)
        self.assertEqual(row.organisation_id, self.org_a.pk)
        self.assertIsNone(partner_templates.template_for('invite_admin', None).organisation_id)

    def test_the_database_allows_one_copy_per_organisation_and_one_default_per_kind(self):
        from django.db import IntegrityError, transaction
        T.objects.create(kind='invite_admin', organisation=self.org_a, subject='s', body='b')
        with self.assertRaises(IntegrityError), transaction.atomic():
            T.objects.create(kind='invite_admin', organisation=self.org_a, subject='s', body='b')
        with self.assertRaises(IntegrityError), transaction.atomic():
            T.objects.create(kind='invite_admin', organisation=None, subject='s', body='b')
