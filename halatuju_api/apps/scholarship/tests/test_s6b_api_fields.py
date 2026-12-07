"""S6b API fields: Waiting to reply carries the invitation id and drops a cancelled invitation (Q4); the People
list carries `intended_role` for a never-signed-in invitee only, in a flat query count. example.test only."""
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.scholarship import invitations
from apps.scholarship.tests.factories import authed_client, make_admin
from apps.scholarship.tests.test_s1b_cancel_archives import _Base

WAITING = '/api/v1/admin/waiting-to-reply/'
PEOPLE = '/api/v1/admin/admins/'


class TestWaitingFields(_Base):
    def test_each_row_carries_the_invitation_id(self):
        inv, account = self.invite(email='w1@example.test', uid='u-w1')
        row, = authed_client(self.lead).get(WAITING).json()['waiting']
        self.assertEqual(row['invitation']['id'], inv.pk)

    def test_a_row_with_no_invitation_has_a_null_invitation(self):
        account = make_admin('member', owning_org=self.org, uid='u-w2', first_seen_at=None)
        by_id = {r['id']: r for r in authed_client(self.lead).get(WAITING).json()['waiting']}
        self.assertIsNone(by_id[account.pk]['invitation'])

    def test_a_cancelled_invitation_leaves_the_list_the_others_stay(self):
        gone, a = self.invite(email='w3@example.test', uid='u-w3')
        invitations.revoke(gone)
        kept, b = self.invite(email='w4@example.test', uid='u-w4')
        expired, c = self.invite(email='w5@example.test', uid='u-w5')
        type(expired).objects.filter(pk=expired.pk).update(expires_at=timezone.now() - timezone.timedelta(days=1))
        rows = {r['id']: r for r in authed_client(self.lead).get(WAITING).json()['waiting']}
        self.assertNotIn(a.pk, rows)
        self.assertIn(b.pk, rows)
        self.assertIn(c.pk, rows)
        self.assertIn(rows[c.pk]['invitation']['status'], ('expired', 'no_reply'))

    def test_the_query_count_stays_flat_with_a_cancelled_row(self):
        client = authed_client(self.lead)
        inv, _a = self.invite(email='w6@example.test', uid='u-w6')
        invitations.revoke(inv)
        self.invite(email='w7@example.test', uid='u-w7')
        client.get(WAITING)
        with CaptureQueriesContext(connection) as few:
            client.get(WAITING)
        for i in range(8, 13):
            self.invite(email=f'w{i}@example.test', uid=f'u-w{i}')
        with CaptureQueriesContext(connection) as many:
            self.assertEqual(len(client.get(WAITING).json()['waiting']), 6)
        self.assertEqual(len(many), len(few))


class TestPeopleIntendedRole(_Base):
    def rows(self, caller=None):
        r = authed_client(caller or self.lead).get(PEOPLE)
        self.assertEqual(r.status_code, 200, r.content[:200])
        return {row['id']: row for row in r.json()['admins']}

    def test_an_invitee_carries_the_invited_role_and_a_member_null(self):
        _inv, account = self.invite(role='admin', email='p1@example.test', uid='u-p1')
        rows = self.rows()
        self.assertEqual(rows[account.pk]['intended_role'], 'admin')   # never the bare 'member'
        self.assertIsNone(rows[self.colleague.pk]['intended_role'])
        self.assertIsNone(rows[self.lead.pk]['intended_role'])

    def test_an_invitee_whose_only_invitation_is_cancelled_shows_no_invited_role(self):   # F4
        inv, account = self.invite(role='admin', email='p9@example.test', uid='u-p9')
        type(inv).objects.filter(pk=inv.pk).update(revoked_at=timezone.now())
        self.assertIsNone(self.rows()[account.pk]['intended_role'])   # never "Invited as" a dead invitation

    def test_the_query_count_is_flat(self):
        client = authed_client(self.lead)
        self.invite(email='p2@example.test', uid='u-p2')
        client.get(PEOPLE)
        with CaptureQueriesContext(connection) as few:
            client.get(PEOPLE)
        for i in range(3, 8):
            self.invite(email=f'p{i}@example.test', uid=f'u-p{i}')
        with CaptureQueriesContext(connection) as many:
            r = client.get(PEOPLE)
        self.assertGreaterEqual(sum(1 for x in r.json()['admins'] if x['intended_role']), 6)
        self.assertEqual(len(many), len(few))


class TestWaitingKeepsAnOpenInvitation(_Base):
    def test_an_older_open_invitation_under_a_newer_cancelled_one_keeps_the_row(self):   # fix F3
        older, account = self.invite(email='w20@example.test', uid='u-w20')
        newer = type(older).objects.create(audience='staff', partner_admin=account, email='w20@example.test',
                                           role='reviewer', organisation=self.org, code='s6bf3newer',
                                           revoked_at=timezone.now())
        self.assertGreater(newer.created_at, older.created_at)
        rows = {r['id']: r for r in authed_client(self.lead).get(WAITING).json()['waiting']}
        self.assertIn(account.pk, rows)
        self.assertEqual(rows[account.pk]['invitation']['id'], older.pk)   # the open one, the one sign-in joins
        self.assertEqual(rows[account.pk]['invitation']['status'], 'invited')


class TestOrgLessNonSuperIsRefused(_Base):
    """Fix F1 / F2: a non-super of NO organisation is never a tenant of "no organisation"."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.loose = make_admin('org_admin', owning_org=None, first_seen_at=timezone.now())
        cls.loose_peer = make_admin('reviewer', owning_org=None, first_seen_at=timezone.now())

    def test_cancel_is_refused_and_nothing_is_deleted(self):
        inv, account = self.invite(email='f1a@example.test', uid='u-f1a')
        r = self.cancel(self.loose, inv)
        self.assertEqual(r.status_code, 403, r.content[:200])
        inv.refresh_from_db()
        self.assertIsNone(inv.revoked_at)
        self.assertTrue(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.gone.assert_not_called()
        self.killed.assert_not_called()

    def test_the_lists_are_refused(self):
        self.invite(email='f1b@example.test', uid='u-f1b')
        client = authed_client(self.loose)
        for url in ('/api/v1/admin/invitations/', '/api/v1/admin/invitations/?kind=source',
                    '/api/v1/admin/invitations/?kind=reviewers', '/api/v1/admin/reviewers/'):
            r = client.get(url)
            self.assertEqual(r.status_code, 403, (url, r.content[:200]))
            self.assertNotIn(b'f1b@example.test', r.content)

    def test_an_org_less_super_still_works(self):
        self.assertIsNone(self.super.owning_organisation_id)
        inv, account = self.invite(email='f1c@example.test', uid='u-f1c')
        client = authed_client(self.super)
        for url in ('/api/v1/admin/invitations/?kind=reviewers', '/api/v1/admin/invitations/?kind=source',
                    '/api/v1/admin/reviewers/'):
            self.assertEqual(client.get(url).status_code, 200, url)
        r = self.cancel(self.super, inv)
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertFalse(PartnerAdmin.objects.filter(pk=account.pk).exists())

    def test_an_org_admin_gets_404_on_another_organisations_invitation(self):
        inv, account = self.invite(self.foreign_lead, email='f1d@example.test', uid='u-f1d')
        r = self.cancel(self.lead, inv)
        self.assertEqual(r.status_code, 404, r.content[:200])
        self.assertTrue(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.gone.assert_not_called()

    def test_the_people_list_is_empty_never_every_org_less_row(self):   # fix F2
        r = authed_client(self.loose).get(PEOPLE)
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertEqual(r.json()['admins'], [])
        self.assertIn(self.loose_peer.pk, {a['id'] for a in authed_client(self.super).get(PEOPLE).json()['admins']})
