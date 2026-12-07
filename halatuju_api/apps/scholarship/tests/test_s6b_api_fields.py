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
