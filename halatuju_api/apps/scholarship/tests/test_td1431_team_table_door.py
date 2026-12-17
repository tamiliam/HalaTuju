"""TD-1431 (batch 77, 17 Dec 2026): the team table door (Team -> Admins / Reviewers -> Add or Remove) answers as the
person page's GET does, the sibling of TD-1400.

`AdminTeamTableView.post` asked only `staff_tables_admin.may_act` (the plain fence for a team row). It skipped the
GET's two invitee checks: a never-signed-in invitee with a staff invitation is hidden from a caller who cannot open
Invitations (`_invitee_hidden`, the GET's 404), and a bare invitee is judged by the role it was INVITED to (TD-1017,
the GET's view-only). So a reviewer with Team Change alone could Remove a LABELLED never-signed-in invitee seated in
two tables (a real write) though the GET hides that person from them. The door now asks `_table_reachable`: 404
wherever the GET answers 404 or serves the row view-only, for the rows the GET judges (a team row; the organisation
admin's own Reviewers seat, lead ruling Q4, and a pure mentor login keep `may_act`'s own branches, untouched).

Also (TD-1431 item 3): if the invitation lookup fails, every write door refuses a bare invitee (404) instead of
judging it as a plain member; the GET keeps its fallback. Synthetic names and example.test addresses only.
"""
from unittest import mock

from django.test import TestCase, override_settings

from apps.courses import staff_membership
from apps.courses.models import PartnerAdmin
from apps.courses.staff_permissions import ORG_ADMIN_KEY
from apps.scholarship import invitations
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org

ADMINS = '/api/v1/admin/admins/'


def _set(by, who, keys):
    r = authed_client(by).patch(f'{ADMINS}{who.pk}/permissions/', {'permissions': list(keys), 'v2': True},
                                format='json')
    assert r.status_code == 200, r.content[:300]


def _invite(row, org, role, by):
    invitations.create_or_refresh(audience='staff', email=row.email, name=row.name, role=role,
                                  organisation=org, invited_by=by, partner_admin=row, credential_issued=True)
    return row


def _two_tables(row):
    """Seat ``row`` at Admins as well as Reviewers, so a Remove from either is not its last table."""
    staff_membership.join(row, 'admin')
    return PartnerAdmin.objects.get(pk=row.pk)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.super = make_admin('super', super_admin=True)
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.powerless = make_admin('org_admin', owning_org=cls.org)
        cls.powerless.permissions = [k for k in cls.powerless.permissions if k != ORG_ADMIN_KEY]
        cls.powerless.save(update_fields=['permissions'])
        cls.editor = make_admin('reviewer', owning_org=cls.org)       # review + team.view + team.edit
        cls.inviter = make_admin('reviewer', owning_org=cls.org)      # + invitations.view / .edit
        cls.viewer = make_admin('reviewer', owning_org=cls.org)       # review + team.view
        cls.theirs = _invite(make_admin(PartnerAdmin.MEMBER_ROLE, owning_org=cls.org, permissions=[],
                                        first_seen_at=None, joined=False, email='td1431.oa@example.test',
                                        name='ZZ Invitee'), cls.org, 'org_admin', cls.super)
        cls.own = _invite(make_admin(PartnerAdmin.MEMBER_ROLE, owning_org=cls.org, permissions=[],
                                     first_seen_at=None, joined=False, email='td1431.rev@example.test',
                                     name='ZZ Invitee'), cls.org, 'reviewer', cls.lead)
        # The gap's row: a LABELLED never-signed-in reviewer with a staff invitation, seated in two tables.
        cls.labelled = _two_tables(_invite(make_admin('reviewer', owning_org=cls.org, first_seen_at=None,
                                                      email='td1431.lab@example.test', name='ZZ Labelled'),
                                           cls.org, 'reviewer', cls.lead))
        # A control: a SIGNED-IN reviewer seated in two tables (every caller with Team Change still reaches it).
        cls.member = _two_tables(make_admin('reviewer', owning_org=cls.org, email='td1431.mem@example.test',
                                            name='ZZ Member'))

    def setUp(self):
        _set(self.lead, self.editor, ['review', 'team.view', 'team.edit'])
        _set(self.lead, self.inviter, ['review', 'team.view', 'team.edit', 'invitations.view', 'invitations.edit'])
        _set(self.lead, self.viewer, ['review', 'team.view'])

    def callers(self):
        return {'super': self.super, 'org admin': self.lead, 'powerless org admin': self.powerless,
                'team change alone': self.editor, 'team change and invitations': self.inviter,
                'team view only': self.viewer}

    def targets(self):
        return (self.theirs, self.own, self.labelled, self.member)

    def get(self, caller, target):
        return authed_client(caller).get(f'{ADMINS}{target.pk}/permissions/')

    def act(self, caller, target, table, action, dry_run):
        return authed_client(caller).post(f'/api/v1/admin/team/{table}/', {
            'admin_id': target.pk, 'action': action, 'dry_run': dry_run}, format='json')

    def doors(self, caller, target, dry_run=True):
        return {f'{action} {table}': self.act(caller, target, table, action, dry_run)
                for table, action in (('reviewers', 'remove'), ('admins', 'remove'), ('admins', 'add'),
                                      ('reviewers', 'add'))}

    def snapshot(self, target):
        from apps.courses import staff_tables
        row = PartnerAdmin.objects.get(pk=target.pk)
        return row.role, list(row.permissions or []), staff_tables.tables(row)


class TeamChangeAloneMeetsTheGetsNotFound(_Base):
    def test_every_invitee_is_404_on_every_table_door(self):
        for target in (self.theirs, self.own, self.labelled):
            with self.subTest(target=target.email):
                self.assertEqual(self.get(self.editor, target).status_code, 404)
                for door, r in self.doors(self.editor, target).items():
                    with self.subTest(door=door):
                        self.assertEqual((r.status_code, r.json()['code']), (404, 'not_found'), r.content[:300])

    def test_the_remove_of_a_labelled_invitee_in_two_tables_writes_nothing(self):
        """The fail-before case: this real Remove answered 200 and took the row out of Admins."""
        before = self.snapshot(self.labelled)
        r = self.act(self.editor, self.labelled, 'admins', 'remove', dry_run=False)
        self.assertEqual((r.status_code, r.json()['code']), (404, 'not_found'), r.content[:300])
        self.assertEqual(self.snapshot(self.labelled), before)

    def test_a_signed_in_member_still_reaches_the_service(self):
        r = self.act(self.editor, self.member, 'admins', 'remove', dry_run=True)
        self.assertEqual(r.status_code, 200, r.content[:300])


class InvitationsHolderStillReaches(_Base):
    def test_team_change_with_invitations_reaches_the_labelled_invitee(self):
        self.assertTrue(self.get(self.inviter, self.labelled).json()['manageable'])
        r = self.act(self.inviter, self.labelled, 'admins', 'remove', dry_run=True)
        self.assertEqual(r.status_code, 200, r.content[:300])


class OrgAdminMeetsTheGetsViewOnly(_Base):
    def test_a_supers_org_admin_invitee_is_404_where_the_get_is_view_only(self):
        page = self.get(self.lead, self.theirs)
        self.assertEqual(page.status_code, 200)
        self.assertFalse(page.json()['manageable'])
        for door, r in self.doors(self.lead, self.theirs).items():
            with self.subTest(door=door):
                self.assertEqual((r.status_code, r.json()['code']), (404, 'not_found'), r.content[:300])

    def test_their_own_seat_at_reviewers_is_unchanged(self):
        """Lead ruling Q4: the organisation admin adds and removes THEMSELVES at Reviewers, though their person page is
        view-only to them. `may_act`'s lead branch decides it; TD-1431 does not touch it."""
        lead = PartnerAdmin.objects.get(pk=self.lead.pk)
        self.assertFalse(self.get(lead, lead).json()['manageable'])
        r = self.act(lead, lead, 'reviewers', 'add', dry_run=True)
        self.assertEqual(r.status_code, 200, r.content[:300])


class NoCallerGainsATableWrite(_Base):
    """Every caller and target: the table door answers 404 where the GET is 404 or view-only, the GET's own 403 where
    the GET is refused, and is never 404 where the GET serves the row as manageable (nothing wider, nothing lost)."""

    def test_the_table_door_follows_the_get(self):
        for name, caller in self.callers().items():
            for target in self.targets():
                with self.subTest(caller=name, target=target.email):
                    page, doors = self.get(caller, target), self.doors(caller, target)
                    if page.status_code == 403:
                        self.assertEqual({r.status_code for r in doors.values()}, {403})
                    elif page.status_code == 404 or not page.json()['manageable']:
                        self.assertEqual({r.status_code for r in doors.values()}, {404})
                    else:
                        self.assertEqual(page.status_code, 200)
                        self.assertNotIn(404, {r.status_code for r in doors.values()})


def _lookup_fails():
    """The invitation preload's query raises (a database error): `_invitations_grouped` logs and gives nothing."""
    broken = mock.MagicMock()
    broken.objects.filter.side_effect = RuntimeError('lookup down')
    return mock.patch('apps.scholarship.public.Invitation', broken)


class TheWriteDoorsFailClosed(_Base):
    """TD-1431 item 3: with the lookup down, the write doors refuse a bare invitee (404) instead of reading it as a
    plain `member` (an org admin would then pass for a super's org-admin invitee). The GET keeps its fallback."""

    def writes(self, caller, target):
        perms = f'{ADMINS}{target.pk}/permissions/'
        out = {'permissions dry run': authed_client(caller).patch(
                   perms, {'permissions': ['review'], 'v2': True, 'dry_run': True}, format='json'),
               'role': authed_client(caller).patch(f'{ADMINS}{target.pk}/role/', {'role': 'admin'}, format='json')}
        out.update(self.doors(caller, target))
        return out

    def test_every_write_door_refuses_a_bare_invitee_while_the_lookup_is_down(self):
        for name, caller in (('super', self.super), ('org admin', self.lead), ('inviter', self.inviter)):
            for target in (self.theirs, self.own):
                with self.subTest(caller=name, target=target.email), _lookup_fails():
                    for door, r in self.writes(caller, target).items():
                        with self.subTest(door=door):
                            self.assertEqual(r.status_code, 404, r.content[:300])

    def test_the_get_keeps_its_fallback(self):
        """A read, chosen unchanged: the page still opens (view-only stays locked for a bare member's switches)."""
        with _lookup_fails():
            page = self.get(self.lead, self.own)
        self.assertEqual(page.status_code, 200, page.content[:300])
        self.assertFalse(page.json()['editable'])

    def test_a_signed_in_row_is_not_affected(self):
        with _lookup_fails():
            r = self.act(self.lead, self.member, 'admins', 'remove', dry_run=True)
        self.assertEqual(r.status_code, 200, r.content[:300])
