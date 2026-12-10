"""TD-921 (owner "921 ok", 6 Dec 2026): "Manage applications" (`students.manage`) — who closes, reopens and
writes a case that ended before the award, by caller. Every caller is made through the factory, so each holds
exactly what courses 0106 leaves it (the key goes to every `students.approve` holder).

The rulings this pins:
  * a close needs the key at EVERY stage, on top of today's write rule: before the award the callers are the
    same as before (the `students.approve` holders who write the case); past the award the file manager
    WITHOUT the key (the `admin` preset) loses the close — a narrowing, never a widening;
  * reopen and cancel-reopen (super only before) open to the key's holders who READ the case, in their own
    organisation; another organisation's lead gets 404, the fence first;
  * Reject stays `students.approve` (`may_decide`); the PRE_AWARD_END writes keep the same callers;
  * the case detail serves `can_close_pre_award` and `can_reopen_decision` from the doors' own rules, and the
    scholar file's `controls.close_reasons` is non-empty only for a caller the close door lets through.
"""
from django.db import transaction
from django.test import TestCase, override_settings

from apps.courses.models import PartnerAdmin
from apps.scholarship import reopen, surface_gates
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org,
)
from apps.scholarship.views_admin.base import may_write_case

APPS = '/api/v1/admin/scholarship/applications/'
SCHOLARS = '/api/v1/admin/scholarship/scholars/'
KEY = 'students.manage'
REFUSED = (401, 403, 404)

#: Who passes each door (a caller not named is refused; `outsider` is refused 404).
CLOSE_BEFORE_THE_AWARD = {'super', 'org_admin', 'org_admin_null', 'approve_qc'}
CLOSE_PAST_THE_AWARD = {'super', 'org_admin', 'org_admin_null'}
REOPEN = {'super', 'org_admin', 'org_admin_null', 'approve_qc'}
REJECT = {'super', 'org_admin', 'org_admin_null', 'approve_qc', 'approve_only'}
PRE_AWARD_END_WRITE = {'super', 'org_admin', 'org_admin_null', 'approve_qc'}
#: The callers who read the case detail, so are served its flags.
READERS = {'super', 'org_admin', 'org_admin_null', 'approve_qc', 'qc', 'reviewer', 'file_manager'}
#: The callers who read a scholar's file.
FILE_READERS = {'super', 'org_admin', 'org_admin_null', 'file_manager'}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TheManageApplicationsKey(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = make_org()
        cls.cohort = make_cohort(owning_organisation=org)
        cls.reviewer = make_admin('reviewer', owning_org=org)
        null_lead = make_admin('org_admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=null_lead.pk).update(permissions=None)
        null_lead.refresh_from_db()
        cls.who = {
            'super': make_admin('admin', super_admin=True),
            'org_admin': make_admin('org_admin', owning_org=org),
            'org_admin_null': null_lead,
            'approve_qc': make_admin('reviewer', owning_org=org,
                                     permissions=['review', 'see_all', 'qc', 'students.approve']),
            'approve_only': make_admin('admin', owning_org=org, permissions=['students.approve']),
            'manage_only': make_admin('admin', owning_org=org, permissions=[KEY]),
            'qc': make_admin('qc', owning_org=org),
            'reviewer': cls.reviewer,
            'file_manager': make_admin('admin', owning_org=org),
            'finance': make_admin('finance', owning_org=org),
            'outsider': make_admin('org_admin', owning_org=make_org()),
        }

    def case(self, stage, outcome=None, **kw):
        return make_application(stage, outcome=outcome, cohort=self.cohort, reviewer=self.reviewer, **kw)

    def codes(self, make_app, send):
        """Each caller's status code, each on a fresh case inside a rolled-back block."""
        got = {}
        for name, admin in self.who.items():
            with transaction.atomic():
                got[name] = send(authed_client(admin), make_app()).status_code
                transaction.set_rollback(True)
        return got

    def assert_passes(self, got, allowed):
        wrong = {n: c for n, c in got.items() if (c != 200 if n in allowed else c not in REFUSED)}
        self.assertFalse(wrong, f'allowed {sorted(allowed)}; wrong: {wrong}')
        self.assertEqual(got['outsider'], 404, 'another organisation is fenced first')

    def test_the_callers_hold_what_0106_leaves_them(self):
        held = {n: KEY in (a.permissions or ()) for n, a in self.who.items() if n != 'super'}
        self.assertEqual({n for n, h in held.items() if h},
                         {'org_admin', 'approve_qc', 'approve_only', 'manage_only', 'outsider'})
        # Ruling (e): the file manager (`admin` preset after 0101) holds Manage scholar files, not the key.
        self.assertIn('scholars.approve', self.who['file_manager'].permissions)
        self.assertNotIn(KEY, self.who['file_manager'].permissions)
        self.assertIsNone(self.who['org_admin_null'].permissions)

    def test_a_close_before_the_award_keeps_its_callers(self):
        got = self.codes(lambda: self.case('submitted'), lambda c, app: c.post(
            f'{APPS}{app.id}/close/', {'closure_reason': 'stalled'}, format='json'))
        self.assert_passes(got, CLOSE_BEFORE_THE_AWARD)

    def test_a_close_past_the_award_needs_the_key_too(self):
        got = self.codes(lambda: self.case('active'), lambda c, app: c.post(
            f'{APPS}{app.id}/close/', {'closure_reason': 'graduated'}, format='json'))
        self.assert_passes(got, CLOSE_PAST_THE_AWARD)
        self.assertEqual(got['file_manager'], 403, 'Manage scholar files alone no longer closes')

    def test_reopen_opens_to_the_key_inside_the_fence(self):
        got = self.codes(lambda: self.case('awaiting_qc', 'decline'), lambda c, app: c.post(
            f'{APPS}{app.id}/reopen-decision/', {'reason': 'a second look'}, format='json'))
        self.assert_passes(got, REOPEN)

    def test_cancel_reopen_opens_to_the_same_callers(self):
        def reopened():
            app = self.case('awaiting_qc', 'decline')
            reopen.reopen_decision(app, by_admin=self.who['super'], reason='x')
            return app
        got = self.codes(reopened, lambda c, app: c.post(f'{APPS}{app.id}/cancel-reopen/', {}, format='json'))
        self.assert_passes(got, REOPEN)

    def test_reject_is_unchanged(self):
        self.assertEqual({n for n, a in self.who.items() if surface_gates.may_decide(a)} - {'outsider'},
                         REJECT)

    def test_a_case_ended_before_the_award_keeps_its_writers(self):
        for stage in ('rejected', 'expired'):
            app = self.case(stage)
            with self.subTest(stage=stage):
                self.assertEqual({n for n, a in self.who.items() if may_write_case(a, app)}, PRE_AWARD_END_WRITE)

    def test_the_served_flags_follow_the_doors(self):
        open_case, decided = self.case('submitted'), self.case('awaiting_qc', 'decline')
        for name in READERS:
            client = authed_client(self.who[name])
            with self.subTest(who=name):
                body = client.get(f'{APPS}{open_case.id}/').json()
                self.assertIs(body['can_close_pre_award'], name in CLOSE_BEFORE_THE_AWARD)
                body = client.get(f'{APPS}{decided.id}/').json()
                self.assertIs(body['can_reopen_decision'], name in REOPEN)

    def test_close_reasons_are_served_only_to_a_caller_who_may_close(self):
        app = self.case('active')
        for name in FILE_READERS:
            r = authed_client(self.who[name]).get(f'{SCHOLARS}{app.id}/')
            with self.subTest(who=name):
                self.assertEqual(r.status_code, 200, r.content[:200])
                self.assertEqual(bool(r.json()['controls']['close_reasons']), name in CLOSE_PAST_THE_AWARD)
