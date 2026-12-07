"""Request #39 Sprint 4 — the staff-permission editor (People → a person → "What <name> can do").

`GET / PATCH /api/v1/admin/admins/<id>/permissions/`. The roadmap's Sprint 4 door list, a test each:
the PATCH (each refusal and each consequence), Change role (resets), revoke and restore (the set
survives), delete (the history survives), an assignment racing a `review` removal (the lock and the
re-check), granting `payments_approve` / `payments_check` mid-run (S2's live rules), and the edited
person's cached `/admin/role/` (the server refuses at once). Plus the readers: People's chips on
both lists, and the reviewer page's `pausable`.

The acceptance case is Rohini's — a Reviewer given Spending THROUGH THE ENDPOINT, then every gate
asked as `test_permission_combinations.TestReviewerPlusSpending` asks it.
"""
import datetime

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_membership, staff_tables
from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin
from apps.scholarship import payments
from apps.scholarship.models import PaymentRun, StaffPermissionChange
from apps.scholarship.services import AssignmentError, assign_reviewer, holder_can_review, needs_new_holder
from apps.scholarship.tests import test_payment_endpoints as pe
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org,
)
from apps.scholarship.views_admin import _AdminBase

API = dict(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
APPS = '/api/v1/admin/scholarship/applications/'
SPENDING = '/api/v1/admin/scholarship/spending/'
RUNS = '/api/v1/admin/scholarship/payment-runs/'
SEEN = timezone.make_aware(datetime.datetime(2026, 9, 1))


def _url(target):
    return f'/api/v1/admin/admins/{target.pk}/permissions/'


def _patch(who, target, keys, **extra):
    return authed_client(who).patch(_url(target), {'permissions': keys, **extra}, format='json')


def _fresh(admin):
    admin.refresh_from_db()
    return admin


class TestRohiniThroughTheScreen(pe._Base):
    """THE ACCEPTANCE CASE: the org admin gives the Reviewer Spending through the endpoint the screen
    calls; every gate then answers as Sprint 3's combination tests say."""

    def test_reviewer_plus_spending_made_by_the_editor(self):
        self._auth('pe-ap')                                  # the org admin of org A
        dry = self.client.patch(_url(self.reviewer), {'permissions': ['review', 'spending'],
                                                      'dry_run': True}, format='json')
        self.assertEqual(dry.status_code, 200, dry.content[:300])
        self.assertEqual((dry.json()['added'], dry.json()['removed'], dry.json()['consequences']),
                         (['spending'], [], []))
        self.assertIsNone(_fresh(self.reviewer).permissions)          # a dry run writes nothing
        r = self.client.patch(_url(self.reviewer), {'permissions': ['spending', 'review']},
                              format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual((r.json()['permissions'], r.json()['custom'], r.json()['changed']),
                         (['review', 'spending'], True, True))
        rohini = _fresh(self.reviewer)
        self.assertEqual(rohini.permissions, ['review', 'spending'])
        # Every gate, as S3's TestReviewerPlusSpending asks it.
        self._auth('pe-rv')
        self.assertEqual(self.client.get(SPENDING).status_code, 200)
        self.assertEqual(_AdminBase()._b40_scope(rohini), 'assigned')
        self.assertEqual(self.client.get(APPS).json()['applications'], [])
        self.assertEqual(self.client.get(f'{APPS}{self.app_a.id}/').status_code, 403)
        self.assertEqual(self.client.get(RUNS).status_code, 403)
        # Her own /admin/role/ now serves the set (her menu follows on her next load).
        role = self.client.get('/api/v1/admin/role/').json()
        self.assertEqual((role['permissions'], role['custom']), (['review', 'spending'], True))

    def test_her_cached_role_is_not_trusted_the_server_refuses_at_once(self):
        PartnerAdmin.objects.filter(pk=self.reviewer.pk).update(permissions=['review', 'spending'])
        self._auth('pe-rv')
        self.assertEqual(self.client.get(SPENDING).status_code, 200)
        self._auth('pe-ap')
        self.assertEqual(self.client.patch(_url(self.reviewer), {'permissions': ['review']},
                                           format='json').status_code, 200)
        self._auth('pe-rv')                                  # same browser tab, old menu
        self.assertEqual(self.client.get(SPENDING).status_code, 403)
        self.assertEqual(_fresh(self.reviewer).permissions, ['review'])  # back on the preset, as a list (S6a)


@override_settings(**API)
class TestFenceAndRefusals(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other = make_org(), make_org()
        cls.org_admin = make_admin('org_admin', owning_org=cls.org, first_seen_at=None)
        cls.colleague = make_admin('org_admin', owning_org=cls.org, first_seen_at=None)
        cls.super = make_admin('super', super_admin=True)
        cls.admin = make_admin('admin', owning_org=cls.org, first_seen_at=None)
        cls.reviewer = make_admin('reviewer', owning_org=cls.org, first_seen_at=None)
        cls.foreign = make_admin('reviewer', owning_org=cls.other, first_seen_at=None)
        cls.partner = make_admin('partner', first_seen_at=None)

    def test_get_serves_the_editor(self):
        r = authed_client(self.org_admin).get(_url(self.reviewer))
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(r.json()['preset'], ['review'])
        self.assertEqual(r.json()['permissions'], ['review'])
        self.assertFalse(r.json()['custom'])
        self.assertTrue(r.json()['editable'])
        self.assertNotIn('manage_team', r.json()['keys'])
        self.assertEqual(r.json()['keys'], [k for k in sp.CATALOGUE if k != 'manage_team'])

    def test_only_a_super_or_an_org_admin_knocks(self):
        for who in (self.admin, self.reviewer):
            self.assertEqual(authed_client(who).get(_url(self.reviewer)).status_code, 403)
            self.assertEqual(_patch(who, self.reviewer, ['review']).status_code, 403)

    def test_another_organisation_and_a_fellow_org_admin_are_404(self):
        for target in (self.foreign, self.colleague, self.org_admin, self.super, self.partner):
            self.assertEqual(_patch(self.org_admin, target, ['review']).status_code, 404)
        for target in (self.foreign, self.super, self.partner):
            self.assertEqual(authed_client(self.org_admin).get(_url(target)).status_code, 404)
        # M1a (owner O10): a fellow org admin's page, and their own, OPEN, view-only.
        for target in (self.colleague, self.org_admin):
            body = authed_client(self.org_admin).get(_url(target)).json()
            self.assertEqual((body['editable'], body['manageable']), (False, False))

    def test_a_super_still_cannot_edit_a_partner_row(self):
        r = _patch(self.super, self.partner, ['review'])
        self.assertEqual((r.status_code, r.json()['code']), (400, 'not_editable'))
        self.assertFalse(authed_client(self.super).get(_url(self.partner)).json()['editable'])

    def test_a_super_edits_an_org_admin_card_since_m3c(self):
        # M3c (D1): the organisation admin's card is editable by a super; manage_team stays by role.
        self.assertTrue(authed_client(self.super).get(_url(self.org_admin)).json()['editable'])
        r = _patch(self.super, self.org_admin, ['review'])
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.org_admin.refresh_from_db()
        # The body names no page key, so the stored ones stay (M2b); they imply the two old views.
        self.assertEqual(self.org_admin.permissions[:3], ['review', 'see_all', 'scholars'])
        self.assertEqual(sp.resolve(self.org_admin), ('review', 'see_all', 'scholars', 'manage_team'))

    def test_nobody_edits_their_own_row(self):
        r = _patch(self.super, self.super, ['review'])
        self.assertEqual((r.status_code, r.json()['code']), (403, 'own_permissions'))
        self.assertEqual(_patch(self.org_admin, self.org_admin, ['review']).status_code, 404)

    def test_each_bad_list_is_refused_and_nothing_is_written(self):
        cases = [
            (['review', 'nonsense'], 400, 'unknown_permission'),
            (['review', 'manage_team'], 400, 'lead_tier'),
            ('review', 400, 'bad_request'),
            ([1, 2], 400, 'bad_request'),
        ]
        for keys, status, code in cases:
            r = _patch(self.org_admin, self.reviewer, keys)
            self.assertEqual((r.status_code, r.json()['code']), (status, code), keys)
            r = _patch(self.org_admin, self.reviewer, keys, dry_run=True)
            self.assertEqual(r.json()['code'], code)                   # a dry run refuses alike
        r = authed_client(self.org_admin).patch(_url(self.reviewer), {'dry_run': True}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'bad_request'))
        self.assertIsNone(_fresh(self.reviewer).permissions)
        self.assertFalse(StaffPermissionChange.objects.exists())

    def test_qc_with_see_all_is_accepted(self):
        r = _patch(self.org_admin, self.reviewer, ['review', 'see_all', 'qc'])
        self.assertEqual(r.status_code, 200, r.content[:300])

    def test_qc_alone_is_saved_as_see_all_plus_qc_with_its_history_row(self):
        # Team tables T5b: `qc` is self-sufficient. Until T5b `['qc']` was 400 `qc_needs_see_all`; it is
        # now accepted and answered as what the person can really do — `see_all` + `qc` — in the dry
        # run, the stored list, the history row and the role payload alike.
        target = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        dry = _patch(self.org_admin, target, ['qc'], dry_run=True)
        self.assertEqual(dry.status_code, 200, dry.content[:300])
        self.assertEqual((dry.json()['added'], dry.json()['removed']), (['see_all', 'qc'], ['review']))
        self.assertIn('files_widened_all', dry.json()['consequences'])
        r = _patch(self.org_admin, target, ['qc'])
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual((r.json()['permissions'], r.json()['changed']), (['see_all', 'qc'], True))
        self.assertEqual(_fresh(target).permissions, ['see_all', 'qc'])
        h = StaffPermissionChange.objects.get(target=target)
        self.assertEqual((h.kind, h.before, h.after), ('edit', ['review'], ['see_all', 'qc']))
        # A QC-preset person asked for `qc` alone is ALREADY that: nothing changes, nothing is written.
        qc = make_admin('qc', owning_org=self.org, first_seen_at=None)
        same = _patch(self.org_admin, qc, ['qc'])
        self.assertEqual((same.status_code, same.json()['changed']), (200, False))
        self.assertIsNone(_fresh(qc).permissions)
        self.assertFalse(StaffPermissionChange.objects.filter(target=qc).exists())
        # And the QC hat never seats them at Admins (it is not an admin key).
        self.assertEqual(staff_tables.tables(_fresh(target)), ('reviewers',))

    def test_a_revoked_person_is_restored_first(self):
        gone = make_admin('reviewer', owning_org=self.org, is_active=False, first_seen_at=None)
        r = _patch(self.org_admin, gone, ['review', 'spending'])
        self.assertEqual((r.status_code, r.json()['code']), (400, 'not_active'))


@override_settings(**API)
class TestSavingAndHistory(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.org_admin = make_admin('org_admin', owning_org=cls.org, first_seen_at=None)

    def test_a_save_writes_the_row_a_history_line_and_an_audit_line(self):
        target = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        with self.assertLogs('apps.scholarship.views_admin', level='INFO') as logs:
            r = _patch(self.org_admin, target, ['review', 'spending'])
        self.assertEqual(r.status_code, 200)
        h = StaffPermissionChange.objects.get()
        self.assertEqual((h.target_id, h.target_email, h.kind, h.role, h.before, h.after),
                         (target.pk, target.email, 'edit', 'reviewer', ['review'],
                          ['review', 'spending']))
        self.assertEqual((h.changed_by_email, h.changed_by_role, h.organisation_id),
                         (self.org_admin.email, 'org_admin', self.org.pk))
        line = ' '.join(logs.output)
        self.assertIn(f'AUDIT staff_permissions_changed by={self.org_admin.email} target={target.pk}'
                      f' role=reviewer before=review after=review,spending', line)

    def test_the_preset_is_stored_as_a_list_and_an_unchanged_save_writes_nothing(self):
        # M2b: NULL is only for the old preset with NO v2 key, so this is an admin row before 0097.
        target = make_admin('admin', owning_org=self.org, pre_m2b=True, first_seen_at=None)
        r = _patch(self.org_admin, target, ['payments_prepare', 'see_all', 'scholars', 'spending'])
        self.assertEqual((r.json()['changed'], r.json()['custom']), (False, False))
        self.assertFalse(StaffPermissionChange.objects.exists())
        _patch(self.org_admin, target, ['see_all', 'scholars', 'payments_prepare'])   # minus Spending
        self.assertEqual(_fresh(target).permissions, ['see_all', 'scholars', 'payments_prepare'])
        r = _patch(self.org_admin, target, ['see_all', 'scholars', 'spending', 'payments_prepare'])
        self.assertEqual((r.json()['custom'], r.json()['added']), (False, ['spending']))
        self.assertEqual(_fresh(target).permissions, ['see_all', 'scholars', 'spending', 'payments_prepare'])  # S6a
        self.assertEqual(StaffPermissionChange.objects.count(), 2)

    def test_an_empty_set_is_allowed_and_holds_nothing(self):
        target = make_admin('finance', owning_org=self.org, first_seen_at=None)
        r = _patch(self.org_admin, target, [])
        self.assertEqual((r.status_code, r.json()['removed']), (200, ['payments_approve']))
        self.assertEqual(sp.resolve(_fresh(target)), ())

    def test_revoke_and_restore_keep_the_set(self):
        target = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        _patch(self.org_admin, target, ['review', 'spending'])
        client = authed_client(self.org_admin)
        for action in ('revoke', 'restore'):
            r = client.patch(f'/api/v1/admin/admins/{target.pk}/revoke/', {'action': action},
                             format='json')
            self.assertEqual(r.status_code, 200, r.content[:300])
            self.assertEqual(_fresh(target).permissions, ['review', 'spending'])
        self.assertTrue(target.is_active)
        self.assertTrue(target.has_perm('spending'))

    def test_a_delete_keeps_the_history(self):
        target = make_admin('admin', owning_org=self.org, first_seen_at=None)
        _patch(self.org_admin, target, ['see_all'])
        email = target.email
        staff_membership.erase_history(target)   # S6b: a joined Admin; the member FK is PROTECT
        target.delete()
        h = StaffPermissionChange.objects.get()
        self.assertEqual((h.target_id, h.target_email), (None, email))


@override_settings(**API)
class TestCasesAreNeverStranded(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.cohort = make_cohort(owning_organisation=cls.org)
        cls.org_admin = make_admin('org_admin', owning_org=cls.org, first_seen_at=None)

    def test_a_reviewer_holding_a_case_may_swap_review_for_qc_but_not_drop_both(self):
        # Sprint LABELS review round: the rule is the holder's (`is_review_target` on the set the edit
        # leaves). `['qc']` is stored as `see_all` + `qc`, so the case stays openable: allowed (was 409).
        target = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        make_application('assigned', reviewer=target, cohort=self.cohort)
        # Neither key: the STRANDING rule refuses (S6b, owner Q5: was 400 would_leave_people; they stay a Reviewer).
        r = _patch(self.org_admin, target, ['spending'])
        self.assertEqual((r.status_code, r.json()['code']), (409, 'has_open_cases'))
        self.assertIsNone(_fresh(target).permissions)
        for dry in (True, False):
            r = _patch(self.org_admin, target, ['qc'], dry_run=dry)
            self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(_fresh(target).permissions, ['see_all', 'qc'])

    def test_taking_both_review_and_see_all_from_somebody_holding_a_case_is_refused(self):
        # The stranding rule itself, on a label People's rule does not catch first.
        target = make_admin('admin', owning_org=self.org, permissions=['review', 'spending'], first_seen_at=None)
        before = _fresh(target).permissions
        make_application('assigned', reviewer=target, cohort=self.cohort)
        for dry in (True, False):
            r = _patch(self.org_admin, target, ['spending'], dry_run=dry)
            self.assertEqual((r.status_code, r.json()['code'], r.json()['open_cases']),
                             (409, 'has_open_cases', 1))
            self.assertIn('Review assigned students', r.json()['error'])
        self.assertEqual(_fresh(target).permissions, before)
        # Adding to the set strands nothing.
        self.assertEqual(_patch(self.org_admin, target, ['see_all', 'spending', 'review']).status_code,
                         200)

    def test_an_admin_dropping_review_but_keeping_see_all_stays_in_reviewers_and_is_allowed(self):
        """S6b (owner Q5, Q8): dropping `review` keeps them in Reviewers (was 409 has_open_cases): not stranded."""
        target = make_admin('admin', owning_org=self.org, permissions=['see_all', 'review'], first_seen_at=None)
        app = make_application('assigned', reviewer=target, cohort=self.cohort)
        r = _patch(self.org_admin, target, ['see_all'])
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(('review' in _fresh(target).permissions, staff_tables.in_reviewers(_fresh(target))), (0, 1))
        self.assertTrue(holder_can_review(_fresh(target)))
        self.assertFalse(needs_new_holder(app))

    def test_an_org_admin_dropping_review_but_keeping_see_all_stays_in_reviewers_and_is_allowed(self):
        """S6b (owner Q5, Q8): as for an Admin; the Reviewers seat is a membership (was 409 has_open_cases)."""
        lead = make_admin('org_admin', owning_org=self.org, uid='strand-lead',
                          permissions=['see_all', 'review'], first_seen_at=None)
        app = make_application('assigned', reviewer=lead, cohort=self.cohort)
        self.assertTrue(holder_can_review(_fresh(lead)))
        boss = make_admin('super', uid='strand-boss', first_seen_at=None)
        r = _patch(boss, lead, ['see_all'])
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(('review' in _fresh(lead).permissions, staff_tables.in_reviewers(_fresh(lead))), (False, True))
        self.assertTrue(holder_can_review(_fresh(lead)))
        self.assertFalse(needs_new_holder(app))

    def test_removing_see_all_from_an_admin_holding_a_case_is_refused_unless_review_stays(self):
        target = make_admin('admin', owning_org=self.org, first_seen_at=None)
        make_application('assigned', reviewer=target, cohort=self.cohort)      # a super's R1 choice
        r = _patch(self.org_admin, target, ['spending', 'payments_prepare'])
        self.assertEqual((r.status_code, r.json()['code']), (409, 'has_open_cases'))
        r = _patch(self.org_admin, target, ['review', 'spending', 'payments_prepare'])
        self.assertEqual(r.status_code, 200, r.content[:300])

    def test_a_finished_case_does_not_block(self):
        target = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        make_application('rejected', reviewer=target, cohort=self.cohort)
        self.assertEqual(_patch(self.org_admin, target, ['see_all', 'qc']).status_code, 200)

    def test_an_assignment_racing_the_removal_re_reads_the_target(self):
        """The TD-382 class: the assign service re-reads its target under the editor's row lock, so
        a page that loaded before `review` was taken away cannot hand the case over."""
        # TD-622 (sprint LABELS): the editor keeps a Reviewer-label row on `review` or `qc`, and `qc` brings
        # `see_all`, so it can no longer leave a REVIEWER unable to hold a case. It still can for an Admin
        # label holding `review` (in Reviewers by the key), so the race is driven through the editor there.
        target = make_admin('admin', owning_org=self.org, permissions=['review', 'spending'], first_seen_at=None)
        stale = PartnerAdmin.objects.get(pk=target.pk)          # holds `review` in memory
        r = _patch(self.org_admin, target, ['spending'])
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertFalse({'review', 'see_all', 'qc'} & set(_fresh(target).permissions))
        app = make_application('profile_complete', cohort=self.cohort)
        with self.assertRaises(AssignmentError) as caught:
            assign_reviewer(app, reviewer=stale, by_admin=self.org_admin)
        self.assertEqual(caught.exception.code, 'not_reviewer')
        app.refresh_from_db()
        self.assertIsNone(app.assigned_to_id)


@override_settings(**API)
class TestConsequences(TestCase):
    """Every consequence code the dry run names, from the same holders the payment chain reads."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.org_admin = make_admin('org_admin', owning_org=cls.org, first_seen_at=None)
        cls.boss = make_admin('super', super_admin=True)

    def _says(self, target, keys, by=None):
        r = _patch(by or self.org_admin, target, keys, dry_run=True)
        self.assertEqual(r.status_code, 200, r.content[:300])
        return r.json()['consequences']

    def test_the_first_approver_turns_the_fallback_off_and_the_last_turns_it_on(self):
        admin = make_admin('admin', owning_org=self.org, first_seen_at=SEEN)
        self.assertIn('approver_fallback_off',
                      self._says(admin, ['see_all', 'spending', 'payments_prepare',
                                         'payments_approve']))
        fin = make_admin('finance', owning_org=self.org, first_seen_at=SEEN)
        self.assertEqual(self._says(fin, []), ['approver_fallback_on'])
        make_admin('finance', owning_org=self.org, first_seen_at=SEEN)        # a second approver
        self.assertEqual(self._says(fin, []), [])

    def test_the_check_step_switches_on_and_off(self):
        # S2 / M4a (owner Q3): only a super gives Check; an organisation admin is refused it (`not_held`).
        target = make_admin('reviewer', owning_org=self.org, first_seen_at=SEEN)
        self.assertEqual(_patch(self.org_admin, target, ['review', 'payments_check'], dry_run=True).json()['code'],
                         'not_held')
        self.assertEqual(self._says(target, ['review', 'payments_check'], by=self.boss), ['check_on'])
        _patch(self.boss, target, ['review', 'payments_check'])
        self.assertTrue(payments.finance_check_required(self.org))            # the live rule moved
        self.assertEqual(self._says(target, ['review']), ['check_off'])

    def test_someone_who_never_signed_in_changes_nothing_until_they_do(self):
        target = make_admin('admin', owning_org=self.org, first_seen_at=None)                      # first_seen_at NULL
        # M2d: `scholars` kept, so the stored Engagement pages raise no `scholars_needed` here.
        # TD-560 (S2 / M4a): the credit check, like a run's check, counts only a signed-in holder.
        self.assertEqual(self._says(target, ['see_all', 'scholars', 'payments_approve']), ['not_signed_in'])
        target.first_seen_at = SEEN
        target.save(update_fields=['first_seen_at'])
        self.assertEqual(self._says(target, ['see_all', 'scholars', 'payments_approve']),
                         ['approver_fallback_off', 'credit_check_on'])

    def test_the_first_keyed_holder_arms_the_wallet_credit_check(self):
        """A1.10a review fix: `credit_check_required` counts every ACTIVE holder of `payments_approve`
        who has signed in (TD-560, S2 / M4a: before, signed in or not), so the first one arms it at once."""
        target = make_admin('reviewer', owning_org=self.org, first_seen_at=SEEN)
        self.assertEqual(self._says(target, ['review', 'payments_approve']),
                         ['approver_fallback_off', 'credit_check_on'])
        other = make_admin('finance', owning_org=self.org, first_seen_at=None)                     # not signed in: no holder
        self.assertEqual(self._says(target, ['review', 'payments_approve']),
                         ['approver_fallback_off', 'credit_check_on'])
        other.first_seen_at = SEEN                                             # signed in: armed already
        other.save(update_fields=['first_seen_at'])
        self.assertEqual(self._says(target, ['review', 'payments_approve']), [])
        other.is_active = False                                                # revoked: not a holder
        other.save(update_fields=['is_active'])
        self.assertIn('credit_check_on', self._says(target, ['review', 'payments_approve']))

    def test_finance_given_review_is_told_the_files_widen(self):
        fin = make_admin('finance', owning_org=self.org, first_seen_at=SEEN)
        self.assertEqual(self._says(fin, ['review', 'payments_approve']), ['files_widened_assigned'])

    def test_see_all_is_named_as_every_file_not_assigned_only(self):
        """Review fix 3: Finance or a Reviewer given See all reads EVERY student's file."""
        fin = make_admin('finance', owning_org=self.org, first_seen_at=SEEN)
        self.assertEqual(self._says(fin, ['see_all', 'payments_approve']), ['files_widened_all'])
        rev = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        self.assertEqual(self._says(rev, ['review', 'see_all']), ['files_widened_all'])
        self.assertEqual(self._says(rev, ['review', 'spending']), [])

    def test_prepare_and_approve_together_is_named(self):
        fin = make_admin('finance', owning_org=self.org, first_seen_at=SEEN)
        self.assertEqual(self._says(fin, ['payments_prepare', 'payments_approve']),
                         ['prepare_and_approve'])

    def test_the_withdrawal_approve_seat_without_all_cases_is_named(self):
        """A1.13b review fix: `award_withdraw_approve` decides nothing without case read scope 'all'."""
        fin = make_admin('finance', owning_org=self.org, first_seen_at=SEEN)
        self.assertIn('withdraw_approve_needs_view',
                      self._says(fin, ['payments_approve', 'award_withdraw_approve']))
        self.assertNotIn('withdraw_approve_needs_view',
                         self._says(fin, ['see_all', 'payments_approve', 'award_withdraw_approve']))
        admin = make_admin('admin', owning_org=self.org, first_seen_at=SEEN)
        self.assertNotIn('withdraw_approve_needs_view',
                         self._says(admin, ['see_all', 'spending', 'award_withdraw_approve']))
        self.assertIn('withdraw_approve_needs_view', self._says(admin, ['spending', 'award_withdraw_approve']))

    def test_granting_approve_mid_run_moves_the_live_rule(self):
        """S2's live rule, door list: a run already at `admin_signed` changes approver the moment
        the grant lands — nothing is stored on the run."""
        maker = make_admin('admin', owning_org=self.org, first_seen_at=SEEN)
        run = PaymentRun.objects.create(organisation=self.org, payment_date=datetime.date(2026, 11, 1),
                                        status='admin_signed', created_by=maker.email,
                                        admin_signed_email=maker.email)
        self.assertTrue(payments.approver_fallback(run))
        reviewer = make_admin('reviewer', owning_org=self.org, first_seen_at=SEEN)
        _patch(self.org_admin, reviewer, ['review', 'payments_approve'])
        self.assertFalse(payments.approver_fallback(run))
        self.assertEqual(payments.next_step_for(run, _fresh(reviewer)), 'approve')


@override_settings(**API)
class TestChangeRoleResets(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.org_admin = make_admin('org_admin', owning_org=cls.org, first_seen_at=None)

    def _role(self, target, role, **extra):
        return authed_client(self.org_admin).patch(
            f'/api/v1/admin/admins/{target.pk}/role/', {'role': role, **extra}, format='json')

    def test_a_switch_out_keeps_a_custom_set_exactly_and_records_nothing(self):
        # Team tables T2 (review 2026-11-03): a switch no longer resets the set — it KEEPS the resolved keys
        # (no gain, no loss), and there is no switch INTO qc any more.
        target = make_admin('qc', owning_org=self.org, first_seen_at=None)
        _patch(self.org_admin, target, ['see_all', 'qc', 'spending'])
        StaffPermissionChange.objects.all().delete()
        dry = self._role(target, 'reviewer', dry_run=True)
        self.assertFalse(dry.json()['permissions_reset'])
        r = self._role(target, 'reviewer')
        self.assertEqual((r.status_code, r.json()['permissions_reset']), (200, False))
        target = _fresh(target)
        self.assertEqual((target.role, target.permissions), ('reviewer', ['see_all', 'qc', 'spending']))
        self.assertFalse(StaffPermissionChange.objects.exists())

    def test_a_switch_into_qc_is_refused(self):
        target = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        r = self._role(target, 'qc')
        self.assertEqual((r.status_code, r.json()['code']), (409, 'label_retired'))
        self.assertFalse(StaffPermissionChange.objects.exists())


@override_settings(**API)
class TestPeopleChipsAndPause(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.org_admin = make_admin('org_admin', owning_org=cls.org, first_seen_at=None)
        cls.rohini = make_admin('reviewer', owning_org=cls.org, first_seen_at=SEEN,
                                permissions=['review', 'spending'])
        cls.fin = make_admin('finance', owning_org=cls.org, first_seen_at=SEEN,
                             permissions=['review', 'payments_approve'])
        cls.checker = make_admin('reviewer', owning_org=cls.org, first_seen_at=SEEN,
                                 permissions=['see_all', 'qc'])
        cls.plain = make_admin('admin', owning_org=cls.org, pre_s4=True, first_seen_at=None)   # S4: the admin preset (Q-E), not 0101's grant

    def test_the_staff_list_serves_the_chips(self):
        rows = {a['id']: a for a in
                authed_client(self.org_admin).get('/api/v1/admin/admins/').json()['admins']}
        self.assertEqual((rows[self.rohini.pk]['custom'], rows[self.rohini.pk]['permissions_added'],
                          rows[self.rohini.pk]['permissions_removed']), (True, ['spending'], []))
        self.assertEqual((rows[self.plain.pk]['custom'], rows[self.plain.pk]['permissions_added']),
                         (False, []))
        lead = rows[self.org_admin.pk]
        self.assertEqual((lead['custom'], lead['permissions_added']), (False, []))

    def test_the_reviewers_list_serves_the_same_chips(self):
        rows = {a['id']: a for a in
                authed_client(self.org_admin).get('/api/v1/admin/reviewers/').json()['reviewers']}
        self.assertEqual(rows[self.checker.pk]['permissions_added'], ['see_all', 'qc'])
        self.assertEqual(rows[self.checker.pk]['permissions_removed'], ['review'])
        self.assertEqual(rows[self.fin.pk]['permissions_added'], ['review'])

    def test_pausable_follows_the_pause_endpoint(self):
        client = authed_client(self.org_admin)
        # TD-622 (sprint LABELS, declared): `checker` holds `see_all`, so they can hold a case and are
        # pausable (was refused by the label). Everyone the Reviewers table lists holds `review` or `qc`
        # (`would_leave_people`), so every row here is pausable; `set_paused` refuses anyone who could not
        # be handed a case (`may_pause`, review round: `test_labels_key_moves`).
        for target, expect in ((self.rohini, True), (self.fin, True), (self.checker, True)):
            detail = client.get(f'/api/v1/admin/reviewers/{target.pk}/').json()
            self.assertEqual(detail['pausable'], expect, target.permissions)
            r = client.post(f'/api/v1/admin/reviewers/{target.pk}/pause/', {'paused': True},
                            format='json')
            self.assertEqual(r.status_code, 200 if expect else 400, r.content[:200])

@override_settings(**API)
class TestReviewFixes(TestCase):
    """The Sprint 4 adversarial review (2026-10-21): SHIP AFTER FIXES. One test per finding."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.cohort = make_cohort(owning_organisation=cls.org)
        cls.org_admin = make_admin('org_admin', owning_org=cls.org, first_seen_at=SEEN)

    # 1 (HIGH) — nobody vanishes from People.
    def test_a_reviewer_or_qc_with_every_reviewer_switch_off_stays_a_reviewer(self):
        """S6b (owner Q5): every switch off, they stay a Reviewer until removed (was 400 would_leave_people)."""
        rev = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        qc = make_admin('qc', owning_org=self.org, first_seen_at=None)
        for target, keys in ((rev, ['spending']), (rev, []), (qc, ['see_all', 'spending'])):
            for dry in (True, False):
                r = _patch(self.org_admin, target, keys, dry_run=dry)
                self.assertEqual(r.status_code, 200, (keys, r.content[:300]))
            self.assertTrue(staff_tables.in_reviewers(_fresh(target)), keys)
        self.assertEqual(_fresh(rev).permissions, [])
        self.assertEqual(_patch(self.org_admin, rev, ['see_all', 'qc']).status_code, 200)
        self.assertEqual(_patch(self.org_admin, qc, ['review']).status_code, 200)
        # Admin / Finance are listed by ROLE on the Admins tab, so an empty set stays reachable.
        self.assertEqual(_patch(self.org_admin, make_admin('admin', owning_org=self.org, first_seen_at=None), [])
                         .status_code, 200)

    # 2 (MEDIUM) — the creator of a run never approves or checks it.
    def _run(self, creator, maker):
        return PaymentRun.objects.create(
            organisation=self.org, payment_date=datetime.date(2026, 11, 1), status='admin_signed',
            created_by=creator.email.upper(), admin_signed_email=maker.email,
            admin_signed_name=maker.name)

    def test_the_creator_is_not_the_approver_but_may_approve_under_the_fallback(self):
        # S2 / M4a (owner Q2, 19 Nov): under the fallback anyone holding the powers or Approve who has not
        # SIGNED the run approves — the person who BUILT it included; the maker never. (Before: the
        # creator was refused `same_signer` and only the organisation admin took it.)
        author = make_admin('admin', owning_org=self.org, first_seen_at=SEEN,
                            permissions=['see_all', 'payments_prepare', 'payments_approve'])
        maker = make_admin('admin', owning_org=self.org, first_seen_at=SEEN,
                           permissions=['see_all', 'payments_prepare', 'payments_approve'])
        run = self._run(author, maker)
        self.assertEqual(payments.eligible_approvers(run), [])                 # the creator is not one
        self.assertTrue(payments.approver_fallback(run))
        self.assertEqual(payments.next_step_for(run, self.org_admin), 'approve')
        self.assertEqual(payments.next_step_for(run, author), 'approve')       # Q2: the creator may
        self.assertIsNone(payments.next_step_for(run, maker))                  # the maker never
        # Another approver who did not create it is the approver; the fallback goes off.
        other = make_admin('finance', owning_org=self.org, first_seen_at=SEEN)
        self.assertEqual(payments.eligible_approvers(run), [other])
        self.assertEqual(payments.next_step_for(run, other), 'approve')
        self.assertIsNone(payments.next_step_for(run, author))
        self.assertIsNone(payments.next_step_for(run, self.org_admin))

    def test_the_creator_cannot_check_either(self):
        author = make_admin('admin', owning_org=self.org, first_seen_at=SEEN,
                            permissions=['see_all', 'payments_prepare', 'payments_check'])
        maker = make_admin('admin', owning_org=self.org, first_seen_at=SEEN)
        run = self._run(author, maker)
        self.assertEqual(payments.eligible_checkers(run), [])
        self.assertFalse(payments.check_required_for(run))     # nobody else could: no check step
        self.assertIsNone(payments.next_step_for(run, author))

    def test_an_org_admin_who_created_a_run_still_approves_under_the_fallback(self):
        maker = make_admin('admin', owning_org=self.org, first_seen_at=SEEN)
        run = self._run(self.org_admin, maker)
        self.assertEqual(payments.next_step_for(run, self.org_admin), 'approve')

    # 4 (MEDIUM) — Change role names what the reset does to the payment chain.
    def _role(self, target, role):
        return authed_client(self.org_admin).patch(
            f'/api/v1/admin/admins/{target.pk}/role/', {'role': role, 'dry_run': True}, format='json')

    def test_change_role_moves_no_key_so_names_no_approval_change(self):
        # Team tables T2: the switch keeps the keys, so the payment chain does not move; since TD-475
        # (A1.10a) neither does the CREDIT check (the key payments_approve). Into finance is refused.
        adm = make_admin('admin', owning_org=self.org, first_seen_at=SEEN)
        self.assertEqual(self._role(adm, 'finance').json()['code'], 'label_retired')
        fin = make_admin('finance', owning_org=self.org, first_seen_at=SEEN)
        body = self._role(fin, 'admin').json()
        self.assertEqual(body['consequences'], [])
        self.assertFalse(body['permissions_reset'])

    def test_a_finance_person_without_approve_changes_no_approval_by_switching(self):
        fin = make_admin('finance', owning_org=self.org, first_seen_at=SEEN, permissions=[])
        body = self._role(fin, 'admin').json()
        self.assertEqual(body['consequences'], [])                    # no key gained (no see_all)
        self.assertFalse(body['permissions_reset'])
        # TD-475 (A1.10a): a finance LABEL without payments_approve never armed the check, so leaving
        # the label moves nothing (it said finance_check_off while the role was the rule).
        self.assertIsNone(body['consequence'])

    # 5 (LOW) — a reopened decision is a held case.
    def test_a_reopened_decision_counts_as_a_held_case(self):
        # Sprint LABELS review round: a Reviewer moved to `qc` keeps `see_all` and may still hold the case,
        # so the stranding edit is an Admin label giving up `review`.
        rev = make_admin('admin', owning_org=self.org, permissions=['review', 'spending'], first_seen_at=None)
        make_application('rejected', reviewer=rev, cohort=self.cohort,
                         decision_reopened_at=timezone.now())
        r = _patch(self.org_admin, rev, ['spending'])
        self.assertEqual((r.status_code, r.json()['code']), (409, 'has_open_cases'))

    # 7 (LOW) — the caller-aware rule, on the locked row.
    def test_an_org_admin_cannot_hand_a_case_to_a_non_review_holder_through_the_service(self):
        adm = make_admin('admin', owning_org=self.org, first_seen_at=None)          # an R1 target for a super only
        app = make_application('profile_complete', cohort=self.cohort)
        with self.assertRaises(AssignmentError) as caught:
            assign_reviewer(app, reviewer=adm, by_admin=self.org_admin)
        self.assertEqual(caught.exception.code, 'not_reviewer')

    # 8 (LOW) — a revoked person's card is not editable.
    def test_a_revoked_person_is_not_editable(self):
        gone = make_admin('reviewer', owning_org=self.org, is_active=False, first_seen_at=None)
        body = authed_client(self.org_admin).get(_url(gone)).json()
        self.assertEqual((body['editable'], body['is_active']), (False, False))

    # 10 (NIT) — only a JSON true is a dry run; a same-set save changes nothing.
    def test_only_a_boolean_true_is_a_dry_run(self):
        rev = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        r = _patch(self.org_admin, rev, ['review', 'spending'], dry_run='yes')
        self.assertEqual(r.json()['dry_run'], False)
        self.assertEqual(_fresh(rev).permissions, ['review', 'spending'])

    def test_a_reordered_same_set_writes_no_history(self):
        rev = make_admin('reviewer', owning_org=self.org, permissions=['spending', 'review'], first_seen_at=None)
        r = _patch(self.org_admin, rev, ['review', 'spending'])
        self.assertEqual((r.status_code, r.json()['changed']), (200, False))
        self.assertFalse(StaffPermissionChange.objects.exists())


@override_settings(**API)
class TestPersonPageReadsTheHistory(TestCase):
    """Team → a person → Permissions (2026-10-22): the GET also serves the header and the history."""

    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other = make_org(), make_org()
        cls.org_admin = make_admin('org_admin', owning_org=cls.org, name='Priya Lead', first_seen_at=None)
        cls.super = make_admin('super', super_admin=True)
        cls.target = make_admin('admin', owning_org=cls.org, first_seen_at=SEEN, pre_s4=True)   # S4: the admin preset (Q-E), not 0101's grant

    def _get(self, who, target=None):
        return authed_client(who).get(_url(target or self.target))

    def test_header_and_history_shape_newest_first(self):
        _patch(self.org_admin, self.target, ['see_all', 'scholars', 'payments_prepare'])   # Spending off
        _patch(self.org_admin, self.target, ['see_all', 'scholars', 'payments_prepare',
                                             'payments_approve'])
        body = self._get(self.org_admin).json()
        self.assertEqual((body['email'], body['signed_in'], body['paused']),
                         (self.target.email, True, False))
        self.assertTrue(body['created_at'])
        first, second = body['history']
        self.assertEqual((first['kind'], first['role'], first['added'], first['removed']),
                         ('edit', 'admin', ['payments_approve'], []))
        self.assertEqual((second['added'], second['removed']), ([], ['spending']))
        self.assertEqual((first['by'], first['by_super']), ('Priya Lead', False))
        self.assertTrue(first['at'] and first['before'] == ['see_all', 'scholars', 'payments_prepare',
                                                            *v2.ADMIN_PRESET_V2])   # M2b: v2 part kept

    def test_the_history_is_capped_and_an_invitee_is_not_signed_in(self):
        fresh = make_admin('finance', owning_org=self.org, first_seen_at=None)
        for i in range(25):
            StaffPermissionChange.objects.create(target=fresh, organisation=self.org, kind='edit',
                                                 role='finance',
                                                 before=[] if i % 2 else ['spending'],
                                                 after=['spending'] if i % 2 else [])   # S6a F1: each a real change
        body = self._get(self.org_admin, fresh).json()
        self.assertEqual((len(body['history']), body['signed_in']), (20, False))

    def test_a_supers_address_is_never_shown_to_an_organisation(self):
        _patch(self.super, self.target, ['see_all'])
        row = self._get(self.org_admin).json()['history'][0]
        self.assertEqual((row['by'], row['by_super']), ('', True))
        self.assertNotIn(self.super.email, str(self._get(self.org_admin).content))
        self.assertTrue(self._get(self.super).json()['history'][0]['by_super'])

    def test_another_organisations_admin_is_404_and_admin_or_finance_403(self):
        stranger = make_admin('org_admin', owning_org=self.other, first_seen_at=None)
        self.assertEqual(self._get(stranger).status_code, 404)
        for role in ('admin', 'finance'):
            self.assertEqual(self._get(make_admin(role, owning_org=self.org, first_seen_at=None)).status_code, 403)

    def test_a_person_moved_to_another_organisation_shows_none_of_the_old_ones_history(self):
        # A cancelled invite re-sent into another organisation reuses the row (`bring_back`).
        moved = make_admin('finance', owning_org=self.org, first_seen_at=None)
        _patch(self.org_admin, moved, ['spending', 'payments_approve'])
        PartnerAdmin.objects.filter(pk=moved.pk).update(owning_organisation=self.other)
        their_lead = make_admin('org_admin', owning_org=self.other, first_seen_at=None)
        res = self._get(their_lead, moved)
        self.assertEqual(res.json()['history'], [])
        self.assertNotIn(self.org_admin.email, str(res.content))

    def test_a_revoked_person_still_shows_their_history(self):
        gone = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        _patch(self.org_admin, gone, ['review', 'spending'])
        PartnerAdmin.objects.filter(pk=gone.pk).update(is_active=False)
        body = self._get(self.org_admin, gone).json()
        self.assertEqual((body['is_active'], len(body['history'])), (False, 1))
        self.assertEqual(body['history'][0]['added'], ['spending'])
