"""TD-1400 (batch 72, 17 Dec 2026): the person page's two WRITE doors answer as its GET does.

The GET (`AdminStaffPermissionsView.get`) hides a never-signed-in invitee from a caller who cannot open Invitations
(`_invitee_hidden`, 404) and judges a bare invitee by the role it was INVITED to (TD-1017, `manageable_as_invited`).
The write doors skipped both: the permissions PATCH (dry run or save) and the Role PATCH used the plain fence, then
the service refused with a 400 that told the caller the row exists. Both now share the GET's rule (`_writable`):
404 wherever the GET answers 404 or serves the row view-only (`manageable` false). Nothing became more permissive:
a pair the GET serves as manageable reaches the service exactly as before, and the service refusals stay.

Callers: a super, an org admin, an org admin whose powers a super took away, a reviewer with Team Change alone,
a reviewer with Team View only. Synthetic names and example.test addresses only.
"""
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.courses import staff_fence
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


def _bare_invitee(org, role, by, email):
    """An S6b invitee: a bare `member` row (no key, no membership) whose open staff invitation intends ``role``."""
    row = make_admin(PartnerAdmin.MEMBER_ROLE, owning_org=org, permissions=[], first_seen_at=None,
                     joined=False, email=email, name='ZZ Invitee')
    return _invite(row, org, role, by)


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
        cls.editor = make_admin('reviewer', owning_org=cls.org)      # review + team.view + team.edit
        cls.viewer = make_admin('reviewer', owning_org=cls.org)      # review + team.view
        cls.theirs = _bare_invitee(cls.org, 'org_admin', cls.super, 'td1400.oa@example.test')
        cls.own = _bare_invitee(cls.org, 'reviewer', cls.lead, 'td1400.rev@example.test')
        # A LABELLED never-signed-in reviewer with a staff invitation (its label says what it is).
        cls.labelled = _invite(make_admin('reviewer', owning_org=cls.org, first_seen_at=None, joined=False,
                                          email='td1400.lab@example.test', name='ZZ Labelled'),
                               cls.org, 'reviewer', cls.lead)

    def setUp(self):
        _set(self.lead, self.editor, ['review', 'team.view', 'team.edit'])
        _set(self.lead, self.viewer, ['review', 'team.view'])

    def get(self, caller, target):
        return authed_client(caller).get(f'{ADMINS}{target.pk}/permissions/')

    def doors(self, caller, target):
        """The three writes: the permissions dry run, the permissions save and the Role switch. The set differs from
        the labelled reviewer's own, so a save that got through would write (before the fix Team Change alone's did)."""
        perms, keys = f'{ADMINS}{target.pk}/permissions/', ['review', 'team.view']
        return {
            'dry run': authed_client(caller).patch(perms, {'permissions': keys, 'v2': True, 'dry_run': True},
                                                   format='json'),
            'save': authed_client(caller).patch(perms, {'permissions': keys, 'v2': True}, format='json'),
            'role': authed_client(caller).patch(f'{ADMINS}{target.pk}/role/', {'role': 'admin'}, format='json'),
        }

    def snapshot(self, target):
        row = PartnerAdmin.objects.get(pk=target.pk)
        return row.role, list(row.permissions or []), row.is_active

    def assertDoors(self, caller, target, expected):
        before = self.snapshot(target)
        for door, r in self.doors(caller, target).items():
            with self.subTest(door=door):
                self.assertEqual(r.status_code, expected, r.content[:300])
                if expected == 404:
                    self.assertEqual(r.json()['code'], 'not_found')
        if expected in (403, 404):
            self.assertEqual(self.snapshot(target), before)   # a refused write wrote nothing


class TeamChangeAloneMeetsTheGetsNotFound(_Base):
    """The gap itself: a caller who cannot open Invitations was 404 on the GET and 400 on the writes."""

    def test_every_invitee_is_404_on_every_door(self):
        for target in (self.theirs, self.own, self.labelled):
            with self.subTest(target=target.email):
                self.assertEqual(self.get(self.editor, target).status_code, 404)
                self.assertDoors(self.editor, target, 404)


class OrgAdminMeetsTheGetsViewOnly(_Base):
    def test_a_supers_org_admin_invitee_is_404_where_the_get_is_view_only(self):
        page = self.get(self.lead, self.theirs)
        self.assertEqual(page.status_code, 200)
        self.assertFalse(page.json()['manageable'])
        self.assertDoors(self.lead, self.theirs, 404)

    def test_their_own_reviewer_invitee_still_reaches_the_service(self):
        page = self.get(self.lead, self.own)
        self.assertEqual(page.status_code, 200)
        self.assertTrue(page.json()['manageable'])
        doors = self.doors(self.lead, self.own)
        # The service's second wall, unchanged: a bare member's switches are fixed, and Role is not for "No group".
        self.assertEqual((doors['dry run'].status_code, doors['dry run'].json()['code']), (400, 'not_editable'))
        self.assertEqual((doors['save'].status_code, doors['save'].json()['code']), (400, 'not_editable'))
        self.assertEqual((doors['role'].status_code, doors['role'].json()['code']), (400, 'not_eligible'))

    def test_their_labelled_reviewer_invitee_is_not_refused_at_the_fence(self):
        self.assertTrue(self.get(self.lead, self.labelled).json()['manageable'])
        for door, r in self.doors(self.lead, self.labelled).items():
            with self.subTest(door=door):
                self.assertNotEqual(r.status_code, 404, r.content[:300])


class SuperIsUnchanged(_Base):
    def test_the_service_still_answers_for_both_bare_invitees(self):
        for target in (self.theirs, self.own):
            with self.subTest(target=target.email):
                self.assertTrue(self.get(self.super, target).json()['manageable'])
                doors = self.doors(self.super, target)
                self.assertEqual(doors['dry run'].json()['code'], 'not_editable')
                self.assertEqual(doors['save'].json()['code'], 'not_editable')
                self.assertEqual(doors['role'].json()['code'], 'not_eligible')
                self.assertEqual({r.status_code for r in doors.values()}, {400})


class NoCallerGainsAWrite(_Base):
    """Every caller and target: each write door answers 404 where the GET is 404 or view-only, the GET's own 403 where
    the GET is refused, and is never 404 where the GET serves the row as manageable (nothing wider, nothing lost)."""

    def callers(self):
        return {'super': self.super, 'org admin': self.lead, 'powerless org admin': self.powerless,
                'team change alone': self.editor, 'team view only': self.viewer}

    def test_the_doors_follow_the_get(self):
        for name, caller in self.callers().items():
            for target in (self.theirs, self.own, self.labelled):
                with self.subTest(caller=name, target=target.email):
                    page = self.get(caller, target)
                    if page.status_code == 403:
                        self.assertDoors(caller, target, 403)
                    elif page.status_code == 404 or not page.json()['manageable']:
                        self.assertDoors(caller, target, 404)
                    else:
                        self.assertEqual(page.status_code, 200)
                        for r in self.doors(caller, target).values():
                            self.assertNotEqual(r.status_code, 404, r.content[:300])

    def test_team_view_only_is_still_refused(self):
        self.assertDoors(self.viewer, self.own, 403)


class ReviewFollowUps(_Base):
    """Batch 72 review (TD-1431 item 2): the cases the matrix above did not name."""

    def test_team_change_with_invitations_reaches_the_service_on_a_bare_invitee(self):
        inviter = make_admin('reviewer', owning_org=self.org)
        _set(self.lead, inviter, ['review', 'team.view', 'team.edit', 'invitations.view', 'invitations.edit'])
        page = self.get(inviter, self.own)
        self.assertEqual(page.status_code, 200)
        self.assertTrue(page.json()['manageable'])
        doors = self.doors(inviter, self.own)
        self.assertEqual({r.status_code for r in doors.values()}, {400})   # the service's wall, not the fence's 404
        self.assertEqual(doors['save'].json()['code'], 'not_editable')

    def test_another_organisations_admin_is_404_on_every_door(self):
        stranger = make_admin('org_admin', owning_org=make_org())
        for target in (self.theirs, self.own, self.labelled):
            with self.subTest(target=target.email):
                self.assertEqual(self.get(stranger, target).status_code, 404)
                self.assertDoors(stranger, target, 404)

    def test_a_signed_in_reviewer_is_saved(self):
        member = make_admin('reviewer', owning_org=self.org, email='td1400.in@example.test')
        r = authed_client(self.lead).patch(f'{ADMINS}{member.pk}/permissions/',
                                           {'permissions': ['review', 'team.view'], 'v2': True}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertTrue(r.json()['changed'])
        self.assertIn('team.view', PartnerAdmin.objects.get(pk=member.pk).permissions)


class OneTestForBothReads(_Base):
    """Review low 1: `intended_role` and the `invitee_invitations` preload read invitations for exactly the rows
    `judged_by_invitation` names, so the two cannot drift apart."""

    def test_the_preload_and_intended_role_read_exactly_the_judged_rows(self):
        signed_in_member = make_admin(PartnerAdmin.MEMBER_ROLE, owning_org=self.org, permissions=[], joined=False,
                                      email='td1400.mem@example.test')
        for row in (self.theirs, self.own, self.labelled, signed_in_member, self.lead):
            row = PartnerAdmin.objects.get(pk=row.pk)
            judged = staff_fence.judged_by_invitation(row)
            with self.subTest(row=row.email):
                self.assertEqual(judged, row.role == PartnerAdmin.MEMBER_ROLE and row.first_seen_at is None)
                with CaptureQueriesContext(connection) as preload:
                    loaded = staff_fence.invitee_invitations([row])
                self.assertEqual(bool(preload.captured_queries), judged)
                self.assertEqual(row.pk in loaded, judged)
                with CaptureQueriesContext(connection) as asked:
                    staff_fence.intended_role(row)
                self.assertEqual(bool(asked.captured_queries), judged)
