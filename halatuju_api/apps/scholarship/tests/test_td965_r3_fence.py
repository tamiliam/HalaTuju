"""TD-965 review round 3 (owner, 13 Dec 2026): Team Change never pauses or re-gifts an organisation admin or its own
row; invitee pages stay on Invitations. Both ways, through real requests.

- Reviewers -> Pause and gift coverage: a Team Change holder WITHOUT Organisation admin powers is refused (404, the
  doors' own "not yours") on an organisation admin and on their own row, and allowed on a plain reviewer. An
  organisation admin keeps pausing a fellow organisation admin and themselves, as before. Another organisation: 404.
- `admin/mentors/<id>/` for a never-signed-in mentor and `admin/admins/<id>/permissions/` for a never-signed-in
  invitee: 404 without the Invitations page, 200 for the organisation admin and an Invitations reader.
- `staff_fence.holds_no_role`: a never-signed-in member with no invitation is not roleless (Team Change may not
  revoke it).
- The Staff list's `delete_never`: Team Change on a seated row reads `in_a_group`, not `not_manageable`.
- `admin/mentors/<id>/` PATCH, gifts and switches on a never-signed-in mentor: Invitations only (see the class).
example.test addresses only; every Supabase call is mocked.
"""
from unittest.mock import patch

from django.core import mail
from django.test import override_settings

from apps.courses import staff_fence
from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin
from apps.courses.public import staff_gift
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import authed_client, make_admin, make_programme, unique_suffix
from apps.scholarship.tests.test_mentoring import make_mentor
from apps.scholarship.tests.test_td965_r2_fence import ADMINS, MENTORS, STAFF, _Fence, _set

PAUSE = '/api/v1/admin/reviewers/{}/pause/'
GIFTS = '/api/v1/admin/reviewers/{}/programme/'


class _Reviewers(_Fence):
    def setUp(self):
        super().setUp()
        # An organisation admin who joined Reviewers (pausable), and a plain signed-in reviewer.
        self.lead_reviewing = make_admin('org_admin', owning_org=self.org, permissions=['review'])
        self.plain = make_admin('reviewer', owning_org=self.org)
        self.gift = make_programme(organisation=self.org)

    def pause(self, caller, target, paused=True):
        return authed_client(caller).post(PAUSE.format(target.pk), {'paused': paused}, format='json')

    def gifts(self, caller, target, ids):
        return authed_client(caller).post(GIFTS.format(target.pk), {'programme_ids': ids}, format='json')

    def paused(self, target):
        return PartnerAdmin.objects.get(pk=target.pk).paused_at is not None


class TeamChangeNeverReachesAnOrgAdminOrItself(_Reviewers):
    def test_pausing_the_org_admin_is_refused(self):
        self.assertEqual(self.pause(self.editor, self.lead_reviewing).status_code, 404)
        self.assertFalse(self.paused(self.lead_reviewing))

    def test_pausing_itself_is_refused(self):
        self.assertEqual(self.pause(self.editor, self.editor).status_code, 404)
        self.assertFalse(self.paused(self.editor))

    def test_the_org_admins_gift_coverage_is_refused(self):
        r = self.gifts(self.editor, self.lead_reviewing, [self.gift.pk])
        self.assertEqual(r.status_code, 404)
        self.assertEqual(staff_gift.gifts_payload(PartnerAdmin.objects.get(pk=self.lead_reviewing.pk)), [])

    def test_its_own_gift_coverage_is_refused(self):
        self.assertEqual(self.gifts(self.editor, self.editor, [self.gift.pk]).status_code, 404)

    def test_the_rule_itself(self):
        editor = PartnerAdmin.objects.get(pk=self.editor.pk)    # its keys as `_set` saved them
        self.assertFalse(staff_fence.team_change_reaches(editor, self.lead_reviewing))
        self.assertFalse(staff_fence.team_change_reaches(editor, editor))
        self.assertTrue(staff_fence.team_change_reaches(editor, self.plain))
        self.assertTrue(staff_fence.team_change_reaches(self.lead, self.lead_reviewing))
        self.assertTrue(staff_fence.team_change_reaches(self.lead_reviewing, self.lead_reviewing))


class TeamChangeOnAPlainReviewer(_Reviewers):
    def test_pauses_and_unpauses(self):
        self.assertEqual(self.pause(self.editor, self.plain).status_code, 200)
        self.assertTrue(self.paused(self.plain))
        self.assertEqual(self.pause(self.editor, self.plain, False).status_code, 200)
        self.assertFalse(self.paused(self.plain))

    def test_sets_the_gift_coverage(self):
        r = self.gifts(self.editor, self.plain, [self.gift.pk])
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual([g['id'] for g in r.json()['gifts']], [self.gift.pk])


class OrganisationAdminStillReaches(_Reviewers):
    def test_pauses_a_fellow_org_admin_and_itself(self):
        self.assertEqual(self.pause(self.lead, self.lead_reviewing).status_code, 200)
        self.assertTrue(self.paused(self.lead_reviewing))
        self.assertEqual(self.pause(self.lead_reviewing, self.lead_reviewing, False).status_code, 200)
        self.assertFalse(self.paused(self.lead_reviewing))
        self.assertEqual(self.pause(self.lead_reviewing, self.lead_reviewing).status_code, 200)
        self.assertTrue(self.paused(self.lead_reviewing))

    def test_sets_a_fellow_org_admins_and_its_own_gifts(self):
        for caller in (self.lead, self.lead_reviewing):
            with self.subTest(caller=caller.pk):
                r = self.gifts(caller, self.lead_reviewing, [self.gift.pk])
                self.assertEqual(r.status_code, 200, r.content[:300])

    def test_pauses_a_plain_reviewer(self):
        self.assertEqual(self.pause(self.lead, self.plain).status_code, 200)


class AnotherOrganisationRefused(_Reviewers):
    def test_pause_and_gifts(self):
        for caller in (self.other_editor, self.other_lead):
            with self.subTest(caller=caller.pk):
                self.assertEqual(self.pause(caller, self.plain).status_code, 404)
                self.assertEqual(self.gifts(caller, self.plain, []).status_code, 404)
        self.assertFalse(self.paused(self.plain))


class InviteePagesStayOnInvitations(_Fence):
    def setUp(self):
        super().setUp()
        self.mentor_invitee = make_mentor(self.org, 'R3 Invited Mentor', email='td965r3-minv@example.test',
                                          first_seen_at=None)
        PartnerAdmin.objects.filter(mentor=self.mentor_invitee).update(supabase_user_id=None)   # never used
        self.signed_mentor = make_mentor(self.org, 'R3 Mentor', email='td965r3-mentor@example.test')
        self.pending = self.invitee('reviewer', 'td965r3-pending@example.test')

    def test_the_mentor_invitee_page(self):
        self.assertEqual(authed_client(self.viewer).get(f'{MENTORS}{self.mentor_invitee.pk}/').status_code, 404)
        self.assertEqual(authed_client(self.editor).get(f'{MENTORS}{self.mentor_invitee.pk}/').status_code, 404)
        for caller in (self.lead, self.inviter):
            with self.subTest(caller=caller.pk):
                r = authed_client(caller).get(f'{MENTORS}{self.mentor_invitee.pk}/')
                self.assertEqual(r.status_code, 200, r.content[:300])
                self.assertEqual(r.json()['mentor']['status'], 'invited')

    def test_a_signed_in_mentor_still_opens_to_team_view(self):
        r = authed_client(self.viewer).get(f'{MENTORS}{self.signed_mentor.pk}/')
        self.assertEqual(r.status_code, 200, r.content[:300])

    def test_the_invitee_permissions_page(self):
        r = authed_client(self.editor).get(f'{ADMINS}{self.pending.pk}/permissions/')
        self.assertEqual(r.status_code, 404)
        self.assertNotIn(b'td965r3-pending', r.content)
        r = authed_client(self.lead).get(f'{ADMINS}{self.pending.pk}/permissions/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(r.json()['email'], 'td965r3-pending@example.test')

    def test_the_invitee_permissions_save(self):
        # TD-992: the PATCH keeps the GET's invitee rule; Team Change alone saves nothing. An editable
        # (reviewer) row, never signed in, with an open staff invitation.
        invited = make_admin('reviewer', owning_org=self.org, first_seen_at=None, email='td965r3-rev@example.test')
        Invitation.objects.create(audience='staff', partner_admin=invited, email=invited.email, role='reviewer',
                                  organisation=self.org, code=unique_suffix('td992'))
        url, body = f'{ADMINS}{invited.pk}/permissions/', {'permissions': ['review', 'team.view'], 'v2': True}
        before = sp.on_record(PartnerAdmin.objects.get(pk=invited.pk))
        r = authed_client(self.editor).patch(url, body, format='json')
        self.assertEqual(r.status_code, 404, r.content[:300])
        self.assertNotIn(b'td965r3-rev', r.content)
        self.assertEqual(sp.on_record(PartnerAdmin.objects.get(pk=invited.pk)), before)
        r = authed_client(self.lead).patch(url, body, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertTrue(r.json()['changed'])

    def test_team_change_with_invitations_view_opens_it(self):
        _set(self.lead, self.editor, ['review', 'team.view', 'team.edit', 'invitations.view'])
        r = authed_client(self.editor).get(f'{ADMINS}{self.pending.pk}/permissions/')
        self.assertEqual(r.status_code, 200, r.content[:300])

    def test_a_signed_in_member_still_opens_to_team_change(self):
        r = authed_client(self.editor).get(f'{ADMINS}{self.member.pk}/permissions/')
        self.assertEqual(r.status_code, 200, r.content[:300])


class NoInvitationMemberIsNotRoleless(_Fence):
    def setUp(self):
        super().setUp()
        self.bare = make_admin('member', owning_org=self.org, first_seen_at=None, email='td965r3-bare@example.test')

    def test_the_rule(self):
        self.assertFalse(staff_fence.holds_no_role(self.bare))
        self.assertTrue(staff_fence.holds_no_role(self.member))

    def test_team_change_may_not_revoke_or_delete_it(self):
        self.assertEqual(self.revoke(self.editor, self.bare).status_code, 404)
        self.assertEqual(self.delete(self.editor, self.bare).status_code, 404)
        self.assertTrue(PartnerAdmin.objects.get(pk=self.bare.pk).is_active)

    def test_the_organisation_admin_still_may(self):
        self.assertEqual(self.revoke(self.lead, self.bare).status_code, 200)
        self.assertFalse(PartnerAdmin.objects.get(pk=self.bare.pk).is_active)


class StaffListNeverOrder(_Fence):
    def rows(self, caller):
        return {r['id']: r for r in authed_client(caller).get(STAFF).json()['staff']}

    def test_team_change_on_a_seated_row_reads_in_a_group(self):
        rows = self.rows(self.editor)
        self.assertEqual(rows[self.seated.pk]['delete_never'], 'in_a_group')
        self.assertFalse(rows[self.seated.pk]['deletable'])
        self.assertEqual(rows[self.admin.pk]['delete_never'], 'not_manageable')   # not seated: unchanged
        self.assertEqual(rows[self.lead.pk]['delete_never'], 'not_manageable')    # an org admin: not its to manage

    def test_the_organisation_admin_is_unchanged(self):
        lead_reviewing = make_admin('org_admin', owning_org=self.org, permissions=['review'])
        rows = self.rows(self.lead)
        self.assertEqual(rows[self.seated.pk]['delete_never'], 'in_a_group')
        self.assertEqual(rows[lead_reviewing.pk]['delete_never'], 'not_manageable')   # a fellow org admin
        self.assertIsNone(rows[self.member.pk]['delete_never'])


SUPABASE = dict(SUPABASE_SERVICE_ROLE_KEY='svc-key', SUPABASE_URL='https://x.supabase.co')
NEW_LOGIN = 'apps.courses.staff_reinvite._new_login'
INVITATIONS_CHANGE = ['review', 'team.view', 'team.edit', 'invitations.view', 'invitations.edit']


@override_settings(**SUPABASE)
class MentorInviteeEditedOnlyFromInvitations(_Fence):
    """`admin/mentors/<id>/` PATCH, `.../gifts/` POST and `.../switches/` PATCH on a never-signed-in mentor: Team
    Change alone gets the unknown id's 404 (no row, no 409-against-200 tell, no mail); Team Change + Invitations
    Change and the organisation admin still act. A signed-in mentor is unchanged."""

    def setUp(self):
        super().setUp()
        self.invitee = make_mentor(self.org, 'R4 Invited Mentor', email='td965r4-minv@example.test',
                                   first_seen_at=None)
        PartnerAdmin.objects.filter(mentor=self.invitee).update(supabase_user_id=None)   # never used
        self.signed = make_mentor(self.org, 'R4 Mentor', email='td965r4-mentor@example.test')
        self.gift = make_programme(organisation=self.org)
        mail.outbox.clear()

    def doors(self, caller, mentor):
        c = authed_client(caller)
        with patch(NEW_LOGIN, return_value=('uid-r4', False, None)) as made:
            out = {'patch {}': c.patch(f'{MENTORS}{mentor.pk}/', {}, format='json'),
                   'patch email': c.patch(f'{MENTORS}{mentor.pk}/', {'email': 'td965r4-moved@example.test'},
                                          format='json'),
                   'gifts': c.post(f'{MENTORS}{mentor.pk}/gifts/', {'programme_ids': [self.gift.pk]}, format='json'),
                   'switches': c.patch(f'{MENTORS}{mentor.pk}/switches/', {'mentor_switches': [], 'dry_run': True},
                                       format='json')}
        return out, made

    def assert_reached(self, r):
        """Past the fence: the switches door's own rules answer (the mentor's keys), never the 404."""
        self.assertNotEqual(r.status_code, 404, r.content[:300])
        self.assertNotEqual(r.json().get('code'), 'not_found')

    def test_team_change_alone_gets_the_unknown_ids_404(self):
        unknown = authed_client(self.editor).patch(f'{MENTORS}999999/', {}, format='json')
        self.assertEqual(unknown.status_code, 404)
        out, made = self.doors(self.editor, self.invitee)
        for door, r in out.items():
            with self.subTest(door=door):
                self.assertEqual(r.status_code, 404, r.content[:300])
                self.assertEqual(r.json(), unknown.json())
                self.assertNotIn(b'td965r4', r.content)
        made.assert_not_called()
        self.assertEqual(mail.outbox, [])
        login = PartnerAdmin.objects.get(mentor=self.invitee)
        self.assertEqual(login.email, 'td965r4-minv@example.test')

    def test_invitations_view_without_change_may_not_edit_the_invitation(self):
        _set(self.lead, self.editor, ['review', 'team.view', 'team.edit', 'invitations.view'])
        out, made = self.doors(self.editor, self.invitee)
        self.assertEqual(out['patch {}'].status_code, 404)
        self.assertEqual(out['patch email'].status_code, 404)
        self.assertEqual(out['gifts'].status_code, 200, out['gifts'].content[:300])   # the read rule
        made.assert_not_called()
        self.assertEqual(mail.outbox, [])

    def test_team_change_with_invitations_change_and_the_org_admin_still_act(self):
        _set(self.lead, self.editor, INVITATIONS_CHANGE)
        for caller in (self.editor, self.lead):
            with self.subTest(caller=caller.pk):
                mail.outbox.clear()
                PartnerAdmin.objects.filter(mentor=self.invitee).update(email='td965r4-minv@example.test',
                                                                        supabase_user_id=None)
                out, made = self.doors(caller, self.invitee)
                for door in ('patch {}', 'patch email', 'gifts'):
                    self.assertEqual(out[door].status_code, 200, (door, out[door].content[:300]))
                self.assert_reached(out['switches'])
                self.assertEqual(out['patch {}'].json()['status'], 'invited')
                made.assert_called_once()
                self.assertEqual([m.to for m in mail.outbox], [['td965r4-moved@example.test']])

    def test_a_signed_in_mentor_is_unchanged_for_team_change(self):
        out, made = self.doors(self.editor, self.signed)
        self.assertEqual((out['patch {}'].status_code, out['patch {}'].json()['code']), (409, 'managed_by_mentor'))
        self.assertEqual(out['patch email'].status_code, 409)
        self.assertEqual(out['gifts'].status_code, 200, out['gifts'].content[:300])
        self.assert_reached(out['switches'])
        made.assert_not_called()
        self.assertEqual(mail.outbox, [])

    def test_another_organisation_is_refused(self):
        _set(self.other_lead, self.other_editor, INVITATIONS_CHANGE)
        for caller in (self.other_editor, self.other_lead):
            for mentor in (self.invitee, self.signed):
                with self.subTest(caller=caller.pk, mentor=mentor.pk):
                    out, made = self.doors(caller, mentor)
                    for door, r in out.items():
                        self.assertEqual(r.status_code, 404, (door, r.content[:300]))
                    made.assert_not_called()
        self.assertEqual(mail.outbox, [])
