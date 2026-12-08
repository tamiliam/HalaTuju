"""ACCESS-BY-SWITCHES S6b, review round 3 (7 Dec 2026). Synthetic names and example.test addresses only.

R1  An S6b invitee is a bare `member` row, so the staff fence alone let an org admin manage a SUPER's org_admin
    invitee (revoke, delete, re-send, re-invite as a reviewer). Each door now asks `staff_fence.
    manageable_as_invited`, which judges the bare row by its open (else latest) invitation's role, the way the
    Invitations Cancel always judged it (`staff_fence.intended_role`, one home).
R2  `backfill_admin_seen`'s report judges the invitation at the STAMP, as its --apply does (`arrive`'s own
    `joinable_invitation`), so the two never disagree.
R4  A never-signed-in org_admin invitee sits in no table: `staff_tables.in_admins`' lead arm asks
    `may_hold_roles`, so the Overview landing (`my-programmes`) lists none of the organisation's gifts.
A-fix (owner, 8 Dec 2026) `backfill_admin_seen` skips a row whose Supabase sign-in is older than the row or its
    newest open staff invitation (the login pool is shared with students and sponsors): nothing stamped,
    accepted or joined; the live first staff sign-in joins later as normal.
R6  The Staff list counts its sole org admins from the rows it loaded (`sole_org_admin_ids(whole=True)`),
    sound only while it loads every counted org admin of each organisation it lists: pinned here.
"""
import datetime
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_fence, staff_membership as sm, staff_reinvite, staff_tables
from apps.courses.models import PartnerAdmin
from apps.courses.models_staff import TeamRoleMembership
from apps.courses.tests.test_m1a_archive_restore import ARCHIVE, SUPABASE, _Base
from apps.scholarship import invitations
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_org, make_programme,
)

RESET = 'apps.courses.staff_reinvite.reissue_credential'
MAIL = 'apps.courses.views_staff.send_partner_welcome_email'


def _bare_invitee(org, role, by, email, **kw):
    """An S6b invitee: a bare `member` row (no key, no membership) whose open staff invitation intends ``role``."""
    row = make_admin(PartnerAdmin.MEMBER_ROLE, owning_org=org, permissions=[], first_seen_at=None,
                     joined=False, email=email, name='ZZ Invitee', **kw)
    inv = invitations.create_or_refresh(audience='staff', email=row.email, name=row.name, role=role,
                                        organisation=org, invited_by=by, partner_admin=row, credential_issued=True)
    return row, inv


@override_settings(**SUPABASE)
class R1AnOrgAdminCannotManageASupersOrgAdminInviteeTest(_Base):
    def setUp(self):
        self.theirs, self.theirs_inv = _bare_invitee(self.org, 'org_admin', self.super, 'r1.oa@example.test')
        self.own, _ = _bare_invitee(self.org, 'reviewer', self.lead, 'r1.rev@example.test')

    def _untouched(self):
        row = PartnerAdmin.objects.get(pk=self.theirs.pk)
        inv = Invitation.objects.get(pk=self.theirs_inv.pk)
        self.assertEqual((row.is_active, row.archived_at, row.role), (True, None, PartnerAdmin.MEMBER_ROLE))
        self.assertEqual((inv.role, inv.invited_by_id, inv.revoked_at), ('org_admin', self.super.pk, None))

    def _revoke(self, target):
        with patch('apps.courses.supabase_admin.read_auth_user', side_effect=lambda uid: {'id': uid, 'last_sign_in_at': None, 'identities': [{'provider': 'email'}],
                                                                'app_metadata': {'must_change_password': True}}), \
                patch('apps.courses.supabase_admin.delete_auth_user', return_value='deleted'):
            return authed_client(self.lead).patch(f'/api/v1/admin/admins/{target.pk}/revoke/',
                                                  {'action': 'revoke'}, format='json')

    def _resend(self, target):
        with patch(RESET, return_value=('pw', None)) as reset, patch(MAIL, return_value=True):
            r = authed_client(self.lead).post(f'/api/v1/admin/admins/{target.pk}/resend/')
        return r, reset

    def test_the_intended_role_is_the_open_invitations_else_the_latest(self):
        self.assertEqual(staff_fence.intended_role(self.theirs), 'org_admin')
        Invitation.objects.filter(pk=self.theirs_inv.pk).update(revoked_at=timezone.now())
        self.assertEqual(staff_fence.intended_role(self.theirs), 'org_admin')        # the latest, still judged
        self.assertIsNone(staff_fence.intended_role(self.theirs, open_only=True))    # never reissued (R5)
        signed = make_admin('reviewer', owning_org=self.org, email='r1.signed@example.test')
        self.assertEqual(staff_fence.intended_role(signed), 'reviewer')              # a member: its label

    def test_revoke_refused_for_theirs_allowed_for_own(self):
        self.assertEqual(self._revoke(self.theirs).status_code, 404)
        self._untouched()
        self.assertEqual(self._revoke(self.own).status_code, 200)
        self.assertFalse(PartnerAdmin.objects.filter(pk=self.own.pk).exists())   # S6b-2c: an invitee is deleted

    def test_delete_refused_for_theirs_either_way_allowed_for_own(self):
        self.assertEqual(self.delete(self.lead, self.theirs).status_code, 404)
        self.assertEqual(self.delete(self.lead, self.theirs, ARCHIVE).status_code, 404)
        self._untouched()
        r = self.delete(self.lead, self.own)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(PartnerAdmin.objects.filter(pk=self.own.pk).exists())

    def test_resend_refused_for_theirs_allowed_for_own(self):
        r, reset = self._resend(self.theirs)
        self.assertEqual(r.status_code, 404)
        reset.assert_not_called()
        self._untouched()
        r, reset = self._resend(self.own)
        self.assertEqual(r.status_code, 200, r.content)
        reset.assert_called_once()

    def test_a_reinvite_never_rewrites_a_supers_invitation(self):
        PartnerAdmin.objects.filter(pk__in=(self.theirs.pk, self.own.pk)).update(is_active=False)  # a super's revoke
        theirs, own = PartnerAdmin.objects.get(pk=self.theirs.pk), PartnerAdmin.objects.get(pk=self.own.pk)
        self.assertFalse(staff_reinvite.may_reuse(self.lead, theirs))
        self.assertTrue(staff_reinvite.may_reuse(self.super, theirs))
        self.assertTrue(staff_reinvite.may_reuse(self.lead, own))
        r = self.invite(self.lead, theirs.email, role='reviewer', name='ZZ Invitee')
        self.assertEqual(r.status_code, 409, r.content)
        inv = Invitation.objects.get(pk=self.theirs_inv.pk)
        self.assertEqual((inv.role, inv.invited_by_id), ('org_admin', self.super.pk))
        self.assertFalse(PartnerAdmin.objects.get(pk=theirs.pk).is_active)

    def test_a_super_still_manages_the_invitee(self):
        self.assertTrue(staff_fence.manageable_as_invited(self.super, self.theirs))
        self.assertFalse(staff_fence.manageable_as_invited(self.lead, self.theirs))
        self.assertTrue(staff_fence.manageable_as_invited(self.lead, self.own))


@override_settings(**SUPABASE)
class R2BackfillReportAgreesWithApplyTest(_Base):
    STAMP = '2026-01-02T03:04:05+00:00'

    def _run(self, *args):
        resp = patch('requests.get').start()
        self.addCleanup(patch.stopall)
        resp.return_value.status_code = 200
        resp.return_value.json.return_value = {'last_sign_in_at': self.STAMP}
        out = StringIO()
        call_command('backfill_admin_seen', *args, stdout=out)
        return out.getvalue()

    def _invitee(self, expires_at, email):
        row, inv = _bare_invitee(self.org, 'reviewer', self.lead, email)
        made = datetime.datetime(2025, 12, 1, tzinfo=datetime.timezone.utc)   # A-fix: before the stamp
        PartnerAdmin.objects.filter(pk=row.pk).update(supabase_user_id='00000000-0000-0000-0000-0000000000a2',
                                                      created_at=made)
        Invitation.objects.filter(pk=inv.pk).update(expires_at=expires_at, created_at=made)
        return row, inv

    def test_an_invitation_expiring_between_the_stamp_and_now_joins_in_both(self):
        row, inv = self._invitee(timezone.now() - datetime.timedelta(days=1), 'r2.late@example.test')
        report = self._run()
        self.assertIn(f'partner admin #{row.pk}: {self.STAMP} · invitation {inv.pk} · joins reviewer', report)
        self._run('--apply')
        self.assertEqual(sm.open_roles(row), {sm.REVIEWER})
        inv.refresh_from_db()
        self.assertIsNotNone(inv.accepted_at)

    def test_an_invitation_expired_before_the_stamp_joins_nothing_in_both(self):
        row, _inv = self._invitee(datetime.datetime(2025, 12, 31, tzinfo=datetime.timezone.utc), 'r2.old@example.test')
        report = self._run()
        self.assertIn(f'partner admin #{row.pk}: {self.STAMP} · invitation none · joins nothing', report)
        self._run('--apply')
        self.assertEqual(sm.open_roles(row), set())
        self.assertIsNotNone(PartnerAdmin.objects.get(pk=row.pk).first_seen_at)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class R4AnOrgAdminInviteeSitsNowhereTest(TestCase):
    LANDING = '/api/v1/admin/scholarship/my-programmes/'

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.gift = make_programme(cls.org, code='r4-gift')

    def test_the_invitee_is_not_in_admins_and_lists_no_programme_until_they_arrive(self):
        row = make_admin('org_admin', owning_org=self.org, first_seen_at=None, joined=False,
                         email='r4.oa@example.test', name='ZZ Lead Invitee')
        self.assertFalse(staff_tables.in_admins(row))
        self.assertEqual(staff_tables.tables(row), ())
        r = authed_client(row).get(self.LANDING)
        self.assertTrue(r.status_code == 403 or not r.json().get('programmes'), r.content[:300])
        self.assertIsNone(PartnerAdmin.objects.get(pk=row.pk).first_seen_at)        # the read stamped nothing
        self.assertTrue(invitations.arrive(row))
        row = PartnerAdmin.objects.get(pk=row.pk)
        self.assertTrue(staff_tables.in_admins(row))
        r = authed_client(row).get(self.LANDING)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertIn('r4-gift', [p['code'] for p in r.json()['programmes']])

    def test_a_super_sits_in_admins_signed_in_or_not(self):
        self.assertTrue(staff_tables.in_admins(make_admin(super_admin=True, first_seen_at=None)))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class R6TheStaffListLoadsWholeOrganisationsTest(TestCase):
    """`sole_org_admin_ids(whole=True)` reads no rows of its own: if the Staff list ever narrows its rows
    (a search, a group filter, paging), an org admin filtered out would make the one listed look sole."""

    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other = make_org(), make_org()
        cls.super = make_admin('super', super_admin=True)
        for org in (cls.org, cls.other):
            make_admin('org_admin', owning_org=org)
            make_admin('org_admin', owning_org=org)
            make_admin('reviewer', owning_org=org)

    def _seen_by_sole(self, url):
        from apps.courses import public
        real, seen = public.sole_org_admin_ids, []

        def spy(caller, targets, whole=False):
            targets = list(targets)
            if whole:
                seen.append(targets)
            return real(caller, targets, whole=whole)

        with patch.object(public, 'sole_org_admin_ids', spy):
            r = authed_client(self.super).get(url)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(len(seen), 1)
        return r.json()['staff'], seen[0]

    def test_every_counted_org_admin_of_each_listed_organisation_is_loaded(self):
        for url in ('/api/v1/admin/staff/', f'/api/v1/admin/staff/?organisation={self.org.pk}'):
            with self.subTest(url=url):
                rows, loaded = self._seen_by_sole(url)
                orgs = {a.owning_organisation_id for a in loaded}
                counted = set(PartnerAdmin.objects.filter(
                    role='org_admin', is_active=True, first_seen_at__isnull=False,
                    owning_organisation_id__in=orgs).values_list('id', flat=True))
                self.assertLessEqual(counted, {a.id for a in loaded})
                # two org admins each: neither is ever the sole one, so both stay revocable
                for row in rows:
                    if row['lead']:
                        self.assertTrue(row['revocable'], row)


_UTC = datetime.timezone.utc
_BEFORE_STAMP = datetime.datetime(2025, 12, 1, tzinfo=_UTC)
_AFTER_STAMP = datetime.datetime(2026, 2, 1, tzinfo=_UTC)
_SKIPPED = 'sign-in before invitation'


class AFixTheRuleIsPureTest(SimpleTestCase):
    """S6b A-fix: `signed_in_before_invitation` judges the stamp against the row's own `created_at` and its
    newest open staff invitation's, and reads nothing else."""

    def test_the_rule(self):
        from types import SimpleNamespace as NS

        from apps.courses.management.commands.backfill_admin_seen import signed_in_before_invitation as rule
        stamp = datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=_UTC)
        row, inv = NS(created_at=_BEFORE_STAMP), NS(created_at=_AFTER_STAMP)
        self.assertTrue(rule(NS(created_at=_AFTER_STAMP), stamp, None))        # before the row itself
        self.assertTrue(rule(row, stamp, inv))                                  # before the invitation
        self.assertFalse(rule(row, stamp, NS(created_at=_BEFORE_STAMP)))        # after both: a sign-in
        self.assertFalse(rule(row, stamp, None))                                # no invitation, after the row
        self.assertFalse(rule(row, _AFTER_STAMP, inv))                          # the same instant is not before
        self.assertTrue(rule(row, stamp.replace(tzinfo=None), inv))             # a naive stamp reads as UTC


@override_settings(**SUPABASE)
class AFixASignInBeforeTheInvitationJoinsNothingTest(_Base):
    """S6b A-fix (owner, 8 Dec 2026): one Supabase login pool is shared with students and sponsors, so a
    `last_sign_in_at` earlier than the row or its invitation is another app's. The backfill skips the row
    (report and --apply alike): it stays an invitee and joins on its own first staff sign-in."""
    STAMP = R2BackfillReportAgreesWithApplyTest.STAMP
    _run = R2BackfillReportAgreesWithApplyTest._run

    def _made(self, row, inv=None, *, row_at=_BEFORE_STAMP, inv_at=_AFTER_STAMP, expires_at=None):
        PartnerAdmin.objects.filter(pk=row.pk).update(supabase_user_id=f'00000000-0000-0000-0000-{row.pk:012d}',
                                                      created_at=row_at)
        if inv is not None:
            Invitation.objects.filter(pk=inv.pk).update(
                created_at=inv_at, **({'expires_at': expires_at} if expires_at else {}))
        return PartnerAdmin.objects.get(pk=row.pk)

    def _skipped_ids(self, text):
        return sorted(int(line.split('#')[1].split(':')[0]) for line in text.splitlines() if line.endswith(_SKIPPED))

    def _nothing_written(self, row, inv=None):
        fresh = PartnerAdmin.objects.get(pk=row.pk)
        self.assertEqual((fresh.first_seen_at, fresh.last_seen_at, fresh.role, fresh.permissions),
                         (None, None, PartnerAdmin.MEMBER_ROLE, []))
        self.assertFalse(TeamRoleMembership.objects.filter(partner_admin_id=row.pk).exists())    # no membership row
        if inv is not None:
            inv.refresh_from_db()
            self.assertEqual((inv.accepted_at, inv.revoked_at), (None, None))

    def _both(self, *rows):
        report, applied = self._run(), self._run('--apply')
        ids = sorted(r.pk for r in rows)
        self.assertEqual(self._skipped_ids(report), ids)
        self.assertEqual(self._skipped_ids(applied), ids)                  # report and --apply agree
        for text in (report, applied):
            self.assertIn(f'{_SKIPPED}: {len(ids)} ', text)
        return report, applied

    def _role(self, row):
        r = authed_client(PartnerAdmin.objects.get(pk=row.pk)).get('/api/v1/admin/role/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        return PartnerAdmin.objects.get(pk=row.pk)

    def test_an_open_invitation_made_after_the_last_sign_in_is_left_open_then_joins_live(self):
        row, inv = _bare_invitee(self.org, 'reviewer', self.lead, 'afix.open@example.test')
        row = self._made(row, inv)
        report, _ = self._both(row)
        self.assertNotIn(f'#{row.pk}: {self.STAMP}', report)                # no stamp printed for it
        self._nothing_written(row, inv)
        fresh = self._role(row)                                            # the real first staff sign-in, now
        self.assertGreater(fresh.first_seen_at, _AFTER_STAMP)
        self.assertEqual(sm.open_roles(row), {sm.REVIEWER})
        inv.refresh_from_db()
        self.assertIsNotNone(inv.accepted_at)

    def test_pin_an_expired_invitation_and_an_older_login_join_nothing(self):
        row, inv = _bare_invitee(self.org, 'reviewer', self.lead, 'afix.expired@example.test')
        row = self._made(row, inv, expires_at=timezone.now() - datetime.timedelta(days=1))
        self._both(row)
        self._nothing_written(row, inv)
        fresh = self._role(row)                                            # live: run out at the real moment
        self.assertIsNotNone(fresh.first_seen_at)                          # signed in, as a bare member
        self.assertEqual((fresh.role, sm.open_roles(row)), (PartnerAdmin.MEMBER_ROLE, set()))   # joins nothing

    def test_a_stamp_before_the_rows_own_creation_is_skipped(self):
        row = make_admin('reviewer', owning_org=self.org, first_seen_at=None, joined=False,
                         email='afix.legacy@example.test', name='ZZ Legacy')
        row = self._made(row, row_at=_AFTER_STAMP)
        self._both(row)
        fresh = PartnerAdmin.objects.get(pk=row.pk)
        self.assertEqual((fresh.first_seen_at, fresh.last_seen_at), (None, None))
        self.assertEqual(sm.open_roles(row), set())

    def test_a_sign_in_after_the_invitation_and_before_it_ran_out_still_joins(self):
        skipped, skipped_inv = _bare_invitee(self.org, 'reviewer', self.lead, 'afix.mixed@example.test')
        skipped = self._made(skipped, skipped_inv)
        row, inv = _bare_invitee(self.org, 'reviewer', self.lead, 'afix.normal@example.test')
        row = self._made(row, inv, inv_at=_BEFORE_STAMP)
        report, applied = self._both(skipped)                              # only the other row is skipped
        self.assertIn(f'partner admin #{row.pk}: {self.STAMP} · invitation {inv.pk} · joins reviewer', report)
        self.assertIn(f'partner admin #{row.pk}: {self.STAMP}', applied)
        fresh = PartnerAdmin.objects.get(pk=row.pk)
        self.assertEqual(fresh.first_seen_at.isoformat(), self.STAMP)
        self.assertEqual(sm.open_roles(row), {sm.REVIEWER})
        inv.refresh_from_db()
        self.assertIsNotNone(inv.accepted_at)
        self._nothing_written(skipped, skipped_inv)
        for secret in ('example.test', 'ZZ Invitee'):
            self.assertNotIn(secret, report + applied)
