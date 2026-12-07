"""ACCESS-BY-SWITCHES S6b-2c' (owner, 6 Dec 2026): Invite > Sign-in > Membership > Role, the gaps.

`test_s6b_invite_order` pins the main path. This closes what it left: a second sign-in writes NOTHING (no row,
no key, no history); a failure at the ACCEPT step (not only the join) rolls the whole first sign-in back; a
Resend and a second invite to a waiting address write no membership and no key; an invite made again after the
first was cancelled writes none either.
"""
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.courses.models_staff import TeamRoleMembership
from apps.courses.tests.test_m1a_archive_restore import SUPABASE, _Base
from apps.scholarship.models import Invitation, StaffPermissionChange
from apps.scholarship.tests.factories import authed_client


def _state(acct):
    row = PartnerAdmin.objects.get(pk=acct.pk)
    return {'role': row.role, 'keys': row.permissions, 'first_seen_at': row.first_seen_at,
            'rows': sorted(TeamRoleMembership.objects.filter(partner_admin=acct)
                           .values_list('id', 'role', 'left_at')),
            'changes': StaffPermissionChange.objects.filter(target_id=acct.pk).count(),
            'accepted': Invitation.objects.filter(partner_admin=acct, accepted_at__isnull=False).count()}


def _bare(case, acct):
    case.assertEqual((acct.role, acct.permissions), ('member', []))
    case.assertFalse(TeamRoleMembership.objects.filter(partner_admin=acct).exists())


@override_settings(**SUPABASE)
class InviteOrderGapsTest(_Base):
    def _invitee(self, email='gap@example.test', role='reviewer'):
        r = self.invite(self.lead, email, role=role, name='Test Invitee')
        self.assertIn(r.status_code, (200, 201), r.content[:300])
        return PartnerAdmin.objects.get(email=email)

    def test_a_second_sign_in_writes_nothing_at_all(self):
        acct = self._invitee()
        self.assertEqual(authed_client(acct).get('/api/v1/admin/role/').status_code, 200)
        first = _state(acct)
        self.assertEqual(len(first['rows']), 1)
        for _ in range(2):
            self.assertEqual(authed_client(acct).get('/api/v1/admin/role/').status_code, 200)
        self.assertEqual(_state(acct), first)           # no row, key, history, acceptance or stamp moved

    def test_a_failure_at_the_accept_step_rolls_the_whole_first_sign_in_back(self):
        acct = self._invitee('gap-accept@example.test', 'admin')
        with patch('apps.scholarship.invitations.accept_for_admin', side_effect=RuntimeError('boom')):
            r = authed_client(acct).get('/api/v1/admin/role/')
        self.assertEqual((r.status_code, r.json()['code']), (503, 'sign_in_retry'))
        acct.refresh_from_db()
        self.assertIsNone(acct.first_seen_at)
        _bare(self, acct)
        self.assertIsNone(Invitation.objects.get(partner_admin=acct).accepted_at)
        self.assertEqual(authed_client(acct).get('/api/v1/admin/role/').status_code, 200)   # the retry joins
        self.assertEqual(list(TeamRoleMembership.objects.filter(partner_admin=acct).values_list('role', flat=True)),
                         ['admin'])

    def test_a_resend_writes_no_membership_and_no_key(self):
        acct = self._invitee('gap-resend@example.test')
        before = _state(acct)
        with patch('apps.courses.staff_reinvite.reissue_credential', return_value=('pw', None)), \
                patch('apps.courses.views_staff.send_partner_welcome_email', return_value=True):
            r = authed_client(self.lead).post(f'/api/v1/admin/admins/{acct.pk}/resend/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(_state(acct), before)
        _bare(self, PartnerAdmin.objects.get(pk=acct.pk))

    def test_a_second_invite_to_a_waiting_address_writes_no_membership_and_no_key(self):
        acct = self._invitee('gap-twice@example.test')
        before = _state(acct)
        self.invite(self.lead, 'gap-twice@example.test', role='admin', name='Test Invitee')   # refused or reissued
        after = _state(acct)
        for field in ('keys', 'rows', 'first_seen_at', 'accepted'):
            self.assertEqual(after[field], before[field], field)
        _bare(self, PartnerAdmin.objects.get(pk=acct.pk))

    def test_an_invite_made_again_after_a_cancel_writes_no_membership_and_no_key(self):
        acct = self._invitee('gap-cancel@example.test')
        Invitation.objects.filter(partner_admin=acct).update(revoked_at=timezone.now())
        self.invite(self.lead, 'gap-cancel@example.test', role='reviewer', name='Test Invitee')
        row = PartnerAdmin.objects.filter(email='gap-cancel@example.test').order_by('-id').first()
        self.assertIsNone(row.first_seen_at)
        _bare(self, row)
