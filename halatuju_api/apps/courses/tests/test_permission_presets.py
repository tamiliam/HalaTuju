"""THE GOLDEN TABLE — request #39 (staff permissions), Sprint 1: every gate the arc converts, asked of
every preset (+ super, partner), against TODAY's role checks.

Roadmap: `docs/plans/2026-10-19-staff-permissions-roadmap.md` (Appendix A lists the gates).

WHAT THIS FILE PROVES, in two halves, for every row of `GOLDEN`:

1. **`test_each_gate_answers_today_s_table`** — the REAL gate (the function, or the endpoint through the
   real auth) answers exactly the table, role by role. It was written and run green on the
   UNCONVERTED code: in Sprint 1 no gate reads a permission yet. Sprints 2 and 3 convert the gates and
   must keep this half green, which is what makes the conversion a refactor and not a change.
2. **`test_the_presets_reproduce_today`** — the permission rule each gate WILL read (`rule`), asked of
   the same people through `has_perm` only, gives the same answers. Where it does not, the difference
   is written down in `diverges` with its reason — never silently absorbed. Today there is exactly
   one kind: R1 (the super's wider choice of assignee, kept as a super override, roadmap R1 —
   `services.R1_SUPER_TARGET_ROLES` from Sprint 3 until TD-622, sprint LABELS, read the target's keys).
   Sprint 1's other finding (the lead tier holds
   `qc` but an org_admin is not on the Reviewers tab) was ruled by the owner on 2026-10-19 ("yes":
   org admins stay off it) and Sprint 3 built exactly that, so its rule now says so.

⚠ SPRINT 3 CONVERTED GROUPS A-D (review, see_all, qc, spending): every probe below already called
the live gate, so after the conversion each one now reads `has_perm`, and the `today` columns did not
move. Sprint 3 ADDED the rows marked `# S3` (the file reads through `_scoped_application`, the
Spending flags and category doors, and the served `assignable` flag) — each written against the
behaviour before the conversion and green on it.

⚠ SPRINT 2 CHANGED ONLY THE ROWS MARKED `s2`, and each names the owner's ruling of 2026-10-19
("Finance role ... I would like the role to be able to approve payment — the work that Sampel does
today"): Finance APPROVES runs, the organisation admin stops countersigning and becomes the fallback
approver, and no preset holds the CHECK any more. Each `s2` row's `today` is the NEW truth and its
`was` keeps the Sprint 1 answer, so the flip stays readable. Every other row's `today` is unchanged;
`payments_read`'s RULE gained "or the lead tier" (its truth did not move), because the lead tier no
longer holds `payments_approve` and still opens Payments.

⚠ T1 (owner D7, 2026-11-09) CHANGED ONLY THE ROWS MARKED `t1`: who may be GIVEN a case is now the
Reviewers table for every caller (`services.may_assign_to`). Same shape as `s2`: `today` is the new
truth, `was` the old. The R1 rows that ask who may HOLD a case (`assignment_target`,
`propose_interview_times`, the listed sets) did not move; `pause_target` moved later, under LABELS.

⚠ LABELS (sprint LABELS review round, 2026-11-16) CHANGED ONLY THE ROW MARKED `labels`: pausing is
offered only to someone who could be HANDED a case (`services.may_pause`: in Reviewers and a review
target), so the Admin preset, an organisation admin outside Reviewers and a super are no longer
"pausable". Same shape as `s2`: `today` is the new truth, `was` the old.

⚠ S6c (TD-663, 2026-12-09) CHANGED ONLY THE ROWS MARKED `s6c`: the Finance and QC labels are retired, so the
role switch INTO them, and the two refusals that guarded it (`switch_refused_*`), are gone. Same shape as `s2`:
`today` is the new truth (nobody is refused, there is no such switch), `was` the old. The `finance` and `qc`
people below are LEFTOVER rows (a label the D3 data step `retire_legacy_labels` has not yet relabelled): every
other row's `today` did not move for them, which is the "no lock-out, no gain before D3" promise.

The reverse sweep (`ReverseSweep`) holds the vocabulary: every catalogue key reaches at least one row,
every stored role resolves, and no row names a key the catalogue does not have.
"""
import datetime
from types import SimpleNamespace
from unittest import mock

import jwt
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.courses import staff_membership
from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin, PartnerOrganisation
from apps.scholarship.tests.factories import make_admin

TEST_JWT_SECRET = 'test-supabase-jwt-secret'

#: Every person the table asks about: the presets, the two platform roles, and (S6c) the two RETIRED labels
#: as leftover rows before D3 (`staff_permissions.LEGACY_LABELS`): they must answer every gate as before.
ROLES = ('super', 'org_admin', 'admin', 'finance', 'qc', 'reviewer', 'partner')

#: Owner ruling quoted by every `s2` row.
S2_RULING = ('owner 2026-10-19 (#39 payments, option A): Admin prepares, Finance APPROVES and that '
             'completes the run; the organisation admin stops countersigning (fallback approver '
             'when nobody else can); a third signer stays one permission away')

R1 = ('R1 (roadmap): today a SUPER may assign any of reviewer/admin/qc/org_admin, while an org_admin '
      'may assign only a reviewer. The permission rule reproduces the org_admin side; the super\'s '
      'wider choice is kept as a super override (services.R1_SUPER_TARGET_ROLES, Sprint 3; '
      'the target\'s keys since TD-622), and '
      '"assignment grants write" is unchanged. '
      'Production 2026-10-19: one in-play case sits with an org_admin (awarded), none with admin/qc.')

#: T1 (owner D7, 2026-11-09). Quoted by every `t1` row: its `today` is the NEW truth, its `was` the
#: answer before T1, so the flip stays readable (the `s2` pattern).
T1_RULING = ('T1 (owner D7, 2026-11-09): a case is ASSIGNED only to someone in the Reviewers table '
             '(staff_tables.in_reviewers), whoever assigns — the R1 super override is retired for '
             'assigning (it stays for HOLDING: is_review_target). So a super no longer gives a NEW case '
             'to an admin, an org admin outside Reviewers or a super, and an org admin may now give one '
             'to an own-organisation QC person (a Reviewer by owner ruling 8).')


#: Sprint LABELS review round. Quoted by every `labels` row (the `s2` pattern).
#: S6c (TD-663). Quoted by every `s6c` row (the `s2` pattern).
S6C_RULING = ('S6c (TD-663): Finance and QC are no longer labels; the role switch into them, and the refusals '
              'that guarded it, are gone. A money checker or approver is an Admin with the Payments switches.')

LABELS_RULING = ('LABELS review round (owner: the role is only a label, permission keys decide): '
                 'pausing follows hand-a-case eligibility (services.may_pause = in Reviewers and '
                 'is_review_target), so a person nobody could hand a case to is never "pausable".')


def _in_reviewers(a):
    """The T1 rule through permissions only: a TEAM member holding `review` or `qc` (never the lead
    tier by its fixed `qc`, never a super) — the presets' reading of `staff_tables.in_reviewers`."""
    return (not sp.is_lead_tier(a) and a.role != 'super'
            and (a.has_perm('review') or a.has_perm('qc')))


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


def _t(*roles):
    """A row's `today`: True for the roles named, False for everyone else."""
    return {r: r in roles for r in ROLES}


def _scope_rule(a):
    return 'all' if a.has_perm('see_all') else 'assigned' if a.has_perm('review') else 'none'


def _any_payments(a):
    return any(a.has_perm(k) for k in ('payments_prepare', 'payments_check', 'payments_approve'))


#: gate -> {where, keys, today, rule, diverges, s2, t1}. `rule(admin, case)` is the permission reading
#: the gate will make; `case` is the test case (for the organisation and other fixtures).
GOLDEN = {
    # ── A/B. who reaches the Applications list, and how much of it ──────────────────────────────
    'b40_scope': {
        'where': 'scholarship/views_admin/base.py _b40_scope',
        'keys': ('see_all', 'review'),
        'today': {'super': 'all', 'org_admin': 'all', 'admin': 'all', 'finance': 'none',
                  'qc': 'all', 'reviewer': 'assigned', 'partner': 'none'},
        'rule': lambda a, c: _scope_rule(a),
    },
    'write_unassigned_case': {
        'where': 'base.py _can_review_app (org-wide write: org_admin, qc)',
        'keys': ('qc',),
        'today': _t('super', 'org_admin', 'qc'),
        'rule': lambda a, c: _scope_rule(a) != 'none' and a.has_perm('qc'),
    },
    'write_assigned_case': {
        'where': 'base.py _can_review_app (assignment grants write)',
        'keys': ('see_all', 'review'),
        'today': _t('super', 'org_admin', 'admin', 'qc', 'reviewer'),
        'rule': lambda a, c: _scope_rule(a) != 'none',
    },
    'ai_reliability_card': {
        'where': 'views_admin/verdict.py AdminVerdictMetricsView',
        'keys': ('see_all',),   # F4: a reviewer (`review` alone) no longer gets the AI card
        'today': _t('super', 'org_admin', 'admin', 'qc'),
        'rule': lambda a, c: a.has_perm('see_all'),
    },
    # ── C. quality check ────────────────────────────────────────────────────────────────────────
    'qc_gate': {
        'where': 'base.py _require_qc (role gate)',
        'keys': ('qc',),
        'today': _t('super', 'org_admin', 'qc'),
        'rule': lambda a, c: a.has_perm('qc'),
    },
    # ── A. who may be given a case ──────────────────────────────────────────────────────────────
    'assignment_target': {
        'where': 'services/assignment.py _can_review (is_review_target: review + R1 override)',
        'keys': ('review',),
        'today': _t('super', 'org_admin', 'admin', 'qc', 'reviewer'),
        'rule': lambda a, c: a.has_perm('review'),
        'diverges': {'org_admin': R1, 'admin': R1, 'qc': R1},
    },
    'propose_interview_times': {
        'where': 'scheduling.py _can_review (services.is_review_target)',
        'keys': ('review',),
        'today': _t('super', 'org_admin', 'admin', 'qc', 'reviewer'),
        'rule': lambda a, c: a.has_perm('review'),
        'diverges': {'org_admin': R1, 'admin': R1, 'qc': R1},
    },
    'pause_target': {
        'where': 'services/assignment.py set_paused (may_pause: in Reviewers and is_review_target)',
        'keys': ('review', 'qc'),
        'today': _t('qc', 'reviewer'),
        'was': _t('super', 'org_admin', 'admin', 'qc', 'reviewer'),
        'rule': lambda a, c: _in_reviewers(a) and (a.has_perm('review') or a.has_perm('see_all')),
        'labels': LABELS_RULING,
    },
    'assignable_list_for_super': {
        'where': 'views_admin/lifecycle.py AdminAssignableAdminsView (listed), read by a super',
        'keys': ('review',),
        'today': _t('super', 'org_admin', 'admin', 'qc', 'reviewer'),
        'rule': lambda a, c: a.has_perm('review'),
        'diverges': {'org_admin': R1, 'admin': R1, 'qc': R1},
    },
    'org_admin_may_assign_to': {
        'where': 'views_admin/verdict.py AdminAssignReviewerView (an org_admin assigns only an '
                 'own-organisation Reviewer: services.may_assign_to)',
        'keys': ('review', 'qc'),
        'today': _t('qc', 'reviewer'),
        'was': _t('reviewer'),
        'rule': lambda a, c: _in_reviewers(a) and a.owning_organisation_id == c.org.id,
        't1': T1_RULING,
    },
    'reviewers_tab_lists': {
        'where': 'views_admin/reviewers.py _reviewers (team members holding review or qc; '
                 'never a super)',
        'keys': ('review', 'qc'),
        'today': _t('qc', 'reviewer'),
        # Owner 2026-10-19 ("yes"): org admins stay OFF the Reviewers list/tab, so it stays exactly
        # as today, even though the lead tier holds qc. The rule leaves the lead tier out.
        # Owner 2026-11-07 ("I am listed as a reviewer. I am not really."): supers are off it too.
        'rule': lambda a, c: (not sp.is_lead_tier(a) and a.role != 'super'
                              and (a.has_perm('review') or a.has_perm('qc'))),
    },
    'read_assigned_file': {                                                   # S3
        'where': 'base.py _scoped_application (a case assigned to X: the cockpit, documents, '
                 'interviews, lifecycle, profiles and verdict all open through it)',
        'keys': ('see_all', 'review'),
        'today': _t('super', 'org_admin', 'admin', 'qc', 'reviewer'),
        'rule': lambda a, c: _scope_rule(a) != 'none',
    },
    'read_unassigned_file': {                                                 # S3
        'where': 'base.py _scoped_application (a same-organisation case assigned to nobody)',
        'keys': ('see_all',),
        'today': _t('super', 'org_admin', 'admin', 'qc'),
        'rule': lambda a, c: _scope_rule(a) == 'all',
    },
    'scholars_list': {                                                        # S1 (2026-11-09)
        'where': 'views_admin/scholars.py _ScholarsBase (base.scholars_scope: the Scholars door, '
                 'its own key since sprint S1; review / qc / see_all alone no longer open it)',
        'keys': ('scholars',),
        'today': _t('super', 'org_admin', 'admin'),
        'rule': lambda a, c: a.has_perm('scholars'),
    },
    # ── D. spending ─────────────────────────────────────────────────────────────────────────────
    'spending_page': {
        'where': 'views_admin/spending.py _SpendingBase (spending)',
        'keys': ('spending',),
        'today': _t('super', 'org_admin', 'admin'),
        'rule': lambda a, c: a.has_perm('spending'),
    },
    'spending_flags': {                                                       # S3
        'where': 'views_admin/spending_flags.py AdminSpendingFlagView GET (through _SpendingBase)',
        'keys': ('spending',),
        'today': _t('super', 'org_admin', 'admin'),
        'rule': lambda a, c: a.has_perm('spending'),
    },
    'spending_category_write': {                                              # S3
        'where': 'views_admin/spending.py AdminSpendingCategoryView POST (through _SpendingBase)',
        'keys': ('spending',),
        'today': _t('super', 'org_admin', 'admin'),
        'rule': lambda a, c: a.has_perm('spending'),
    },
    # ── E. payments ─────────────────────────────────────────────────────────────────────────────
    'payments_read': {
        'where': 'views_admin/payments.py _payments_admin READ (payments.may_read)',
        'keys': ('payments_prepare', 'payments_check', 'payments_approve'),
        'today': _t('super', 'org_admin', 'admin', 'finance'),
        'rule': lambda a, c: _any_payments(a) or sp.is_lead_tier(a),
    },
    'payments_write': {
        'where': 'views_admin/payments.py _payments_admin WRITE (payments.may_prepare: create / edit '
                 'item / cancel)',
        'keys': ('payments_prepare',),
        'today': _t('super', 'org_admin', 'admin'),
        'rule': lambda a, c: a.has_perm('payments_prepare') or sp.is_lead_tier(a),
    },
    'sign_as_maker': {
        'where': 'payments.py sign at draft',
        'keys': ('payments_prepare',),
        'today': _t('super', 'admin'),
        'rule': lambda a, c: a.has_perm('payments_prepare'),
    },
    'sign_the_check': {
        'where': 'payments_chain.py sign at admin_signed with the check armed (by a custom holder)',
        'keys': ('payments_check',),
        'today': _t('super'),
        'was': _t('super', 'finance'),
        'rule': lambda a, c: a.has_perm('payments_check'),
        's2': S2_RULING + ' — after S2 no preset holds payments_check (dormant until granted).',
    },
    'sign_the_approval': {
        'where': 'payments_chain.py sign at finance_checked (the approval that completes the run)',
        'keys': ('payments_approve',),
        'today': _t('super', 'finance'),
        'was': _t('super', 'org_admin'),
        'rule': lambda a, c: a.has_perm('payments_approve'),
        's2': S2_RULING + ' — after S2 finance approves; org_admin only under the fallback.',
    },
    'check_step_armed_by': {
        'where': 'payments_chain.py finance_check_required (an organisation whose only active member '
                 'is X)',
        'keys': ('payments_check',),
        'today': _t(),
        'was': _t('finance'),
        'rule': lambda a, c: c.alone(a, lambda org: bool(sp.holders(org, 'payments_check'))),
        's2': S2_RULING + ' — re-keyed to "an active member holds payments_check"; wallet credits '
                          'are armed by a payments_approve holder (credit_check_required, TD-475).',
    },
    'check_step_served_on_a_run': {
        'where': 'views_admin/payments.py _payment_run_detail finance_check_required (a run of an '
                 'organisation whose only active member is X)',
        'keys': ('payments_check',),
        'today': _t(),
        'was': _t('finance'),
        'rule': lambda a, c: c.alone(a, lambda org: bool(sp.holders(org, 'payments_check'))),
        's2': S2_RULING + ' — served as check_step_required beside it; same predicate.',
    },
    'countersign_email_goes_to': {
        'where': 'emails/payment_mail.py send_payment_countersign_email (the approvers, else the '
                 'org admins under the fallback)',
        'keys': ('payments_approve',),
        'today': _t('finance'),
        'was': _t('org_admin'),
        'rule': lambda a, c: a in sp.holders(c.org, 'payments_approve'),
        's2': S2_RULING + ' — the "ready" email goes to the approvers (Finance), else the '
                          'checkers when armed, else the org admins under the fallback.',
    },
    'check_email_goes_to': {
        'where': 'emails/payment_mail.py send_payment_finance_check_email (payments_check holders)',
        'keys': ('payments_check',),
        'today': _t(),
        'was': _t('finance'),
        'rule': lambda a, c: a in sp.holders(c.org, 'payments_check'),
        's2': S2_RULING + ' — goes to payments_check holders, when anybody holds it.',
    },
    'other_active_finance': {
        'where': 'staff_lifecycle.other_active_checker (TD-475, A1.10a; was _other_active_finance: is X '
                 'another active payments_approve holder in the target\'s organisation?)',
        'keys': ('payments_approve',),
        'today': _t('finance'),
        'was': _t('finance'),
        'rule': lambda a, c: c.alone(a, lambda org: bool(sp.holders(org, 'payments_approve'))),
        's2': S2_RULING + ' — the answer does not move: payments_approve is what both consequences '
                          'turn on (the key that APPROVES runs, and since TD-475 the credit check); '
                          'the finance preset holds it.',
    },
    'switch_refused_for_unfinished_run': {
        'where': 'staff_lifecycle.plan_role_change run_in_progress (X made / signed an unfinished '
                 'run and is switched to its role pair)',
        'keys': ('payments_approve',),
        'today': _t(),
        'was': _t('admin'),
        'rule': lambda a, c: c.pair_preset_holds(a, ('payments_approve',)),
        's2': S2_RULING + ' — "cannot check their own run" becomes "cannot approve their own run" '
                          '(the pair preset then holds payments_approve).',
        's6c': S6C_RULING,
    },
    'switch_refused_with_open_cases': {
        'where': 'staff_lifecycle.plan_role_change has_open_cases (X holds an in-play case and is '
                 'switched to its role pair) — the refusal the S4 PATCH reuses',
        'keys': ('review', 'see_all'),
        'today': _t(),
        'was': _t('admin'),
        'rule': lambda a, c: c.pair_preset_lacks(a, ('review', 'see_all')),
        's6c': S6C_RULING,
    },
    'assignable_list_for_org_admin': {
        'where': 'views_admin/lifecycle.py AdminAssignableAdminsView (listed), read by an org_admin',
        'keys': ('review',),
        'today': _t('org_admin', 'admin', 'qc', 'reviewer'),
        'rule': lambda a, c: a.has_perm('review') and a.owning_organisation_id == c.org.id,
        'diverges': {r: R1 + ' The org_admin\'s LIST is wide today (the cockpit unions the current '
                         'assignee in from it, bug #66) while its assign endpoint and the web '
                         'picker take reviewers only; S3 keeps the list and serves `assignable`.'
                     for r in ('org_admin', 'admin', 'qc')},
    },
    'assignable_flag_for_org_admin': {                                        # S3
        'where': 'views_admin/lifecycle.py AdminAssignableAdminsView served `assignable` (an '
                 'org_admin reads it; before S3 the web picker computed role == reviewer)',
        'keys': ('review', 'qc'),
        'today': _t('qc', 'reviewer'),
        'was': _t('reviewer'),
        'rule': lambda a, c: _in_reviewers(a) and a.owning_organisation_id == c.org.id,
        't1': T1_RULING,
    },
    'assignable_flag_for_super': {                                            # S3
        'where': 'views_admin/lifecycle.py AdminAssignableAdminsView served `assignable` (a super '
                 'reads it; before S3 the web picker offered a super every listed row)',
        'keys': ('review', 'qc'),
        'today': _t('qc', 'reviewer'),
        'was': _t('super', 'org_admin', 'admin', 'qc', 'reviewer'),
        'rule': lambda a, c: _in_reviewers(a),
        't1': T1_RULING,
    },
    # ── F2. the award withdrawal (A1.13b: maker and checker; NO preset holds either key, the lead
    #        tier holds the approve key only, and a super never sits in either seat) ─────────────
    'withdrawal_request_seat': {
        'where': 'scholarship/award_withdrawal_chain.py _seat_refusal(REQUEST_KEY) (who may ASK)',
        'keys': ('award_withdraw_request',),
        'today': _t(),
        'rule': lambda a, c: a.has_perm('award_withdraw_request') and not a.is_super,
    },
    'withdrawal_decide_seat': {
        'where': 'scholarship/award_withdrawal_chain.py decide_refusal (who may approve / refuse a '
                 'request somebody else made; the seat also needs case read scope all)',
        'keys': ('award_withdraw_approve',),
        'today': _t('org_admin'),
        'rule': lambda a, c: (a.has_perm('award_withdraw_approve') and not a.is_super
                              and (a.has_perm('see_all') or a.has_perm('qc'))),
    },
    # ── G. the team (lead tier: stays on role in #39, so the key maps but never converts) ────────
    'may_invite_staff': {
        'where': 'courses/views_staff.py AdminInviteView (who may invite)',
        'keys': ('manage_team',),
        'today': _t('super', 'org_admin'),
        'rule': lambda a, c: a.has_perm('manage_team'),
    },
}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class GoldenTable(TestCase):
    """One person per role in one organisation; each row's probe asks the REAL gate."""

    def setUp(self):
        self.org = PartnerOrganisation.objects.create(code='golden', name='Golden Org',
                                                      module_scholarship=True)
        self.people = {}
        for role in ROLES:
            if role == 'super':
                a = make_admin('super', super_admin=True)
            elif role == 'partner':
                a = make_admin('partner')
            else:
                a = make_admin(role, owning_org=self.org)
            self.people[role] = a
        # Everybody here USES the console (#39 S2 review fix 4: a payment signer who has never
        # signed in is not counted as eligible). The table asks about people who come to work.
        from django.utils import timezone
        PartnerAdmin.objects.filter(pk__in=[a.pk for a in self.people.values()]).update(
            first_seen_at=timezone.now())
        for a in self.people.values():
            a.refresh_from_db()
        self.client = APIClient()

    # ── probes: each calls the real code and answers like `today` ──────────────────────────────
    def _http(self, admin, method, url, data=None):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(admin.supabase_user_id)}')
        r = getattr(self.client, method)(url, data or {}, format='json')
        self.client.credentials()
        return r

    def _case(self, **kw):
        base = dict(owning_organisation_id=self.org.id, assigned_to_id=None, status='interviewed',
                    verdict_decided_by='', decision_reopened_at=None)   # an OPEN case (POST-AWARD-CUT)
        base.update(kw)
        return SimpleNamespace(**base)

    def probe_b40_scope(self, a):
        from apps.scholarship.views_admin import _AdminBase
        return _AdminBase()._b40_scope(a)

    def probe_write_unassigned_case(self, a):
        from apps.scholarship.views_admin import _AdminBase
        return _AdminBase()._can_review_app(a, self._case())

    def probe_write_assigned_case(self, a):
        from apps.scholarship.views_admin import _AdminBase
        return _AdminBase()._can_review_app(a, self._case(assigned_to_id=a.id))

    def probe_ai_reliability_card(self, a):
        return self._http(a, 'get', '/api/v1/admin/scholarship/verdict-metrics/').status_code != 403

    def _scoped(self, a, case):
        from apps.scholarship.views_admin import _AdminBase
        view = _AdminBase()
        with mock.patch.object(view, 'get_admin', return_value=a), \
                mock.patch.object(view, '_get_application', return_value=case):
            app, err = view._scoped_application(None, 1)
        return err is None and app is case

    def probe_read_assigned_file(self, a):
        return self._scoped(a, self._case(assigned_to_id=a.id,
                                          owning_organisation_id=a.owning_organisation_id))

    def probe_read_unassigned_file(self, a):
        return self._scoped(a, self._case(owning_organisation_id=a.owning_organisation_id))

    def probe_scholars_list(self, a):
        return self._http(a, 'get', '/api/v1/admin/scholarship/scholars/').status_code != 403

    def probe_qc_gate(self, a):
        from apps.scholarship.views_admin import _AdminBase
        view = _AdminBase()
        with mock.patch.object(view, 'get_admin', return_value=a), \
                mock.patch.object(view, '_get_application', return_value=self._case()):
            _, _, err = view._require_qc(None, 1)
        return err is None

    def probe_assignment_target(self, a):
        from apps.scholarship.services.assignment import _can_review
        return _can_review(a)

    def probe_propose_interview_times(self, a):
        from apps.scholarship.scheduling import _can_review
        return _can_review(a)

    def probe_pause_target(self, a):
        from apps.scholarship.services import PauseError, set_paused
        try:
            set_paused(a, True)
        except PauseError:
            return False
        set_paused(a, False)
        return True

    def probe_assignable_list_for_super(self, a):
        caller = make_admin('super', super_admin=True)
        r = self._http(caller, 'get', '/api/v1/admin/scholarship/assignable-admins/')
        self.assertEqual(r.status_code, 200)
        return a.id in {row['id'] for row in r.json()['admins']}

    def probe_org_admin_may_assign_to(self, a):
        from apps.scholarship.views_admin.verdict import AdminAssignReviewerView
        # A2.3: the assign reply is slim and reads these off the case.
        case = self._case(status='profile_complete', id=1, assigned_to=None, assigned_at=None)
        with mock.patch.object(AdminAssignReviewerView, '_scoped_application',
                               return_value=(case, None)), \
                mock.patch('apps.scholarship.views_admin.verdict.assign_reviewer'):
            r = self._http(self.people['org_admin'], 'post',
                           '/api/v1/admin/scholarship/applications/1/assign/',
                           {'reviewer_id': a.id})
        self.assertIn(r.status_code, (200, 400))
        return r.status_code == 200

    def probe_reviewers_tab_lists(self, a):
        from apps.scholarship.views_admin.reviewers import _ReviewersBase
        return a.id in set(_ReviewersBase()._reviewers(None).values_list('id', flat=True))

    def probe_spending_page(self, a):
        return self._http(a, 'get', '/api/v1/admin/scholarship/spending/').status_code != 403

    def probe_spending_flags(self, a):
        return self._http(a, 'get', '/api/v1/admin/scholarship/spending/flag/').status_code != 403

    def probe_spending_category_write(self, a):
        # No body: an admitted caller gets a 400, a refused one a 403.
        r = self._http(a, 'post', '/api/v1/admin/scholarship/spending/category/', {})
        return r.status_code != 403

    def probe_payments_read(self, a):
        return self._http(a, 'get', '/api/v1/admin/scholarship/payment-runs/').status_code != 403

    def probe_payments_write(self, a):
        # A bad date: a caller the role gate admits gets a 400, one it refuses gets a 403.
        r = self._http(a, 'post', '/api/v1/admin/scholarship/payment-runs/', {'payment_date': ''})
        return r.status_code != 403

    def _sign(self, a, status, **signed):
        from apps.scholarship import payments
        fields = dict(status=status, organisation=self.org, admin_signed_email='',
                      finance_signed_email='', org_admin_signed_email='')
        fields.update(signed)
        run = SimpleNamespace(**fields)
        run.save = lambda **kw: None
        with mock.patch('apps.scholarship.emails.send_payment_finance_check_email'), \
                mock.patch('apps.scholarship.emails.send_payment_countersign_email'), \
                mock.patch('apps.scholarship.payments.complete'):
            try:
                payments.sign(run, a, a.name)
            except payments.PaymentsError as e:
                self.assertIn(e.code, ('wrong_role', 'finance_check_required'))
                return False
        return True

    def probe_sign_as_maker(self, a):
        return self._sign(a, 'draft')

    def probe_sign_the_check(self, a):
        # Armed since Sprint 2 by a CUSTOM holder (no preset holds payments_check any more), who is
        # removed again so the other rows never see them.
        checker = make_admin('admin', owning_org=self.org)
        PartnerAdmin.objects.filter(pk=checker.pk).update(permissions=['payments_check'],
                                                          first_seen_at=self.people['admin'].first_seen_at)
        try:
            return self._sign(a, 'admin_signed', admin_signed_email='maker@elsewhere.test')
        finally:
            staff_membership.erase_history(checker)   # S6a: the membership FK is PROTECT; erase as the real path does
            checker.delete()

    def probe_sign_the_approval(self, a):
        return self._sign(a, 'finance_checked', admin_signed_email='maker@elsewhere.test',
                          finance_signed_email='checker@elsewhere.test')

    def alone(self, a, ask):
        """``ask(org)`` for an organisation whose ONLY active member is ``a``; ``a`` is put back."""
        home = a.owning_organisation
        lone = PartnerOrganisation.objects.create(
            code=f'lone-{a.role}-{PartnerOrganisation.objects.count()}', name=f'Lone {a.role}')
        a.owning_organisation = lone
        a.save(update_fields=['owning_organisation'])
        try:
            return ask(lone)
        finally:
            a.owning_organisation = home
            a.save(update_fields=['owning_organisation'])

    def probe_check_step_armed_by(self, a):
        from apps.scholarship.payments import finance_check_required
        return self.alone(a, finance_check_required)

    def probe_check_step_served_on_a_run(self, a):
        import datetime
        from apps.scholarship.models import PaymentRun
        caller = make_admin('super', super_admin=True)

        def served(org):
            run = PaymentRun.objects.create(organisation=org, payment_date=datetime.date(2026, 11, 1),
                                            reference=f'PR-GOLD-{org.code}', status='admin_signed')
            r = self._http(caller, 'get', f'/api/v1/admin/scholarship/payment-runs/{run.id}/')
            self.assertEqual(r.status_code, 200, r.content)
            return r.json()['finance_check_required']
        return self.alone(a, served)

    def _recipients(self, send):
        from django.core import mail
        run = SimpleNamespace(id=1, reference='PR-GOLD', organisation=self.org,
                              admin_signed_name='Maker', payment_date=datetime.date(2026, 11, 1),
                              admin_signed_email='maker@elsewhere.test', finance_signed_email='',
                              org_admin_signed_email='')
        mail.outbox.clear()
        with mock.patch('apps.scholarship.emails.payment_mail._run_totals', return_value=(1, 100)), \
                mock.patch('apps.scholarship.emails.payment_mail._run_month_label',
                           return_value='November 2026'):
            send(run)
        return {to for m in mail.outbox for to in m.to}

    def probe_countersign_email_goes_to(self, a):
        from apps.scholarship.emails.payment_mail import send_payment_countersign_email
        return a.email in self._recipients(send_payment_countersign_email)

    def probe_check_email_goes_to(self, a):
        from apps.scholarship.emails.payment_mail import send_payment_finance_check_email
        return a.email in self._recipients(send_payment_finance_check_email)

    def probe_other_active_finance(self, a):
        # TD-475 (A1.10a): the function is `other_active_checker` (a payments_approve holder); the gate
        # name is kept so the S2 table stays one list.
        from apps.scholarship.staff_lifecycle import other_active_checker

        def ask(org):
            target = make_admin('admin', owning_org=org)
            return other_active_checker(target)
        return self.alone(a, ask)

    def _plan_switch(self, a, open_cases, runs):
        from apps.scholarship import staff_lifecycle as sl
        to = sl.ROLE_PAIRS.get(a.role, 'finance')   # S6c: no pair but a retired label's -> not switchable
        with mock.patch.object(sl, 'open_cases', return_value=open_cases), \
                mock.patch.object(sl, 'runs_in_progress', return_value=runs):
            try:
                sl.plan_role_change(a, to)
            except sl.RoleChangeRefused as e:
                return e.code
        return None

    # S6c: the switch INTO finance is gone (before: refused first as `label_retired`, T2); the only switch
    # left is OUT of a retired label, which strands nothing, so nobody is refused for a run or a case.
    def probe_switch_refused_for_unfinished_run(self, a):
        return self._plan_switch(a, 0, 1) == 'run_in_progress'

    def probe_switch_refused_with_open_cases(self, a):
        return self._plan_switch(a, 1, 0) == 'has_open_cases'

    def probe_assignable_list_for_org_admin(self, a):
        r = self._http(self.people['org_admin'], 'get', '/api/v1/admin/scholarship/assignable-admins/')
        self.assertEqual(r.status_code, 200)
        return a.id in {row['id'] for row in r.json()['admins']}

    # ── rule helpers: the role pairs are preset-bound (R2), so the rule reads the PAIR's preset ──
    @staticmethod
    def _pair_preset(a):
        from apps.scholarship.staff_lifecycle import ROLE_PAIRS
        if a.is_super or a.role not in ROLE_PAIRS:
            return None
        return set(sp.preset_for(ROLE_PAIRS[a.role]))

    def pair_preset_holds(self, a, keys):
        preset = self._pair_preset(a)
        return preset is not None and bool(preset & set(keys))

    def pair_preset_lacks(self, a, keys):
        preset = self._pair_preset(a)
        return preset is not None and not (preset & set(keys))

    def _assignable_as_read_by(self, caller, a):
        r = self._http(caller, 'get', '/api/v1/admin/scholarship/assignable-admins/')
        self.assertEqual(r.status_code, 200)
        return any(row['id'] == a.id and row['assignable'] for row in r.json()['admins'])

    def probe_assignable_flag_for_org_admin(self, a):
        return self._assignable_as_read_by(self.people['org_admin'], a)

    def probe_assignable_flag_for_super(self, a):
        return self._assignable_as_read_by(make_admin('super', super_admin=True), a)

    def probe_withdrawal_request_seat(self, a):
        from apps.scholarship import award_withdrawal_chain as chain
        return chain._seat_refusal(a, chain.REQUEST_KEY, self.org.pk) is None

    def probe_withdrawal_decide_seat(self, a):
        from apps.scholarship import award_withdrawal_chain as chain
        row = SimpleNamespace(organisation_id=self.org.pk, requested_by_id=None,
                              requested_by_email='maker@elsewhere.test')
        return chain.decide_refusal(row, a) is None

    def probe_may_invite_staff(self, a):
        # Name and email missing: an admitted caller gets 400, a refused one 403.
        return self._http(a, 'post', '/api/v1/admin/invite/', {'role': 'reviewer'}).status_code != 403

    # ── the two halves ──────────────────────────────────────────────────────────────────────────
    def test_each_gate_answers_today_s_table(self):
        for gate, row in GOLDEN.items():
            probe = getattr(self, f'probe_{gate}')
            for role in ROLES:
                with self.subTest(gate=gate, role=role):
                    self.assertEqual(probe(self.people[role]), row['today'][role],
                                     f'{gate} ({row["where"]}) for {role}')

    def test_the_presets_reproduce_today(self):
        for gate, row in GOLDEN.items():
            with self.subTest(gate=gate):
                differs = {role for role in ROLES
                           if row['rule'](self.people[role], self) != row['today'][role]}
                self.assertEqual(differs, set(row.get('diverges', {})),
                                 f'{gate}: the permission rule and today disagree for {sorted(differs)}; '
                                 f'declared: {sorted(row.get("diverges", {}))}')

    def test_the_lone_member_probe_restores_the_organisation(self):
        # The lone-member rows move a person; the other rows must not see it. (Sprint 2: finance no
        # longer arms the check, so the probe that still answers True for them is asked instead.)
        self.assertTrue(self.probe_other_active_finance(self.people['finance']))
        self.people['finance'].refresh_from_db()
        self.assertEqual(self.people['finance'].owning_organisation_id, self.org.id)
        self.people['partner'].refresh_from_db()
        self.alone(self.people['partner'], lambda org: None)
        self.people['partner'].refresh_from_db()
        self.assertIsNone(self.people['partner'].owning_organisation_id)


class ReverseSweep(TestCase):
    """The vocabulary, from the api side (lessons.md 2026-09-19: the reverse sweep is derived)."""

    def test_every_catalogue_key_reaches_at_least_one_gate(self):
        named = {k for row in GOLDEN.values() for k in row['keys']}
        self.assertEqual(sorted(set(sp.CATALOGUE) - named), [])

    def test_no_row_names_a_key_the_catalogue_lacks(self):
        named = {k for row in GOLDEN.values() for k in row['keys']}
        self.assertEqual(sorted(named - set(sp.CATALOGUE)), [])

    def test_every_row_answers_every_role(self):
        for gate, row in GOLDEN.items():
            with self.subTest(gate=gate):
                self.assertEqual(set(row['today']), set(ROLES))
                self.assertTrue(set(row.get('diverges', {})) <= set(ROLES))

    def test_every_stored_role_resolves(self):
        roles = [r for r, _ in PartnerAdmin.ROLE_CHOICES]
        # Source sign-in S1 (2026-10-30): `source_partner` is outside this table — it reaches no
        # staff gate at all (deny by default, `test_source_user_denied_everywhere.py`) and holds
        # nothing, which is asserted here instead of in every golden row.
        # Student maintenance S7a (2026-10-31): `mentor` likewise (`test_mentor_denied_everywhere.py`).
        # Sprint M1a (2026-11-10): `member` ("No group") likewise (`test_m1a_member_access.py`).
        # S6c: `finance` / `qc` are no choice any more; ROLES still asks them as LEFTOVER rows (pinned below).
        self.assertEqual(sorted(set(roles) - {'source_partner', 'mentor', 'member'}),
                         sorted(set(ROLES) - set(sp.LEGACY_LABELS)))
        self.assertEqual(PartnerAdmin(role='source_partner').permission_set, ())
        self.assertEqual(PartnerAdmin(role='mentor').permission_set, ())
        self.assertEqual(PartnerAdmin(role='member').permission_set, ())
        for role in roles:
            with self.subTest(role=role):
                a = PartnerAdmin(role=role)
                held = a.permission_set
                self.assertTrue(set(held) <= set(sp.CATALOGUE))
        self.assertEqual(sorted(sp.PRESETS), sorted(sp.TEAM_ROLES))
        self.assertEqual(
            sorted(set(sp.TEAM_ROLES) | {'org_admin', 'super', 'partner', 'source_partner', 'mentor', 'member'}),
            sorted(roles))

    def test_the_legacy_labels_are_pinned_on_purpose(self):
        """S6c: the two retired labels, what each is read as, and what a NULL leftover row held (frozen).
        Moving either is a change to the D3 window's "no lock-out, no gain" promise, never a tidy-up."""
        self.assertEqual(sp.LEGACY_LABELS, {'finance': 'admin', 'qc': 'reviewer'})
        self.assertEqual(sp.LEGACY_PRESETS, {'finance': ('payments_approve',), 'qc': ('see_all', 'qc')})
        self.assertNotIn('finance', sp.TEAM_ROLES)
        self.assertNotIn('qc', sp.TEAM_ROLES)
        for label, held in sp.LEGACY_PRESETS.items():
            with self.subTest(label=label):
                self.assertEqual(sp.label_of(label), sp.LEGACY_LABELS[label])
                self.assertEqual(set(sp.on_record(PartnerAdmin(role=label))), set(held))
                self.assertNotIn(label, dict(PartnerAdmin.ROLE_CHOICES))

    def test_the_s6c_rows_are_exactly_the_retired_switch(self):
        self.assertEqual(sorted(g for g, row in GOLDEN.items() if 's6c' in row),
                         ['switch_refused_for_unfinished_run', 'switch_refused_with_open_cases'])
        for row in GOLDEN.values():
            if 's6c' in row:
                self.assertEqual(row['s6c'], S6C_RULING)

    def test_every_s2_row_names_the_ruling_and_keeps_what_it_was(self):
        for gate, row in GOLDEN.items():
            if 's2' not in row and 't1' not in row and 'labels' not in row and 's6c' not in row:
                self.assertNotIn('was', row, gate)
                continue
            with self.subTest(gate=gate):
                if 's6c' in row and 's2' not in row:
                    self.assertEqual(row['s6c'], S6C_RULING)
                elif 's2' in row:
                    self.assertTrue(row['s2'].startswith(S2_RULING))
                elif 't1' in row:
                    self.assertEqual(row['t1'], T1_RULING)
                else:
                    self.assertEqual(row['labels'], LABELS_RULING)
                self.assertEqual(set(row['was']), set(ROLES))

    def test_the_t1_rows_are_exactly_who_may_be_given_a_case(self):
        # T1 moved who may be ASSIGNED a case, never who may HOLD one (is_review_target's rows).
        t1 = sorted(g for g, row in GOLDEN.items() if 't1' in row)
        self.assertEqual(t1, ['assignable_flag_for_org_admin', 'assignable_flag_for_super',
                              'org_admin_may_assign_to'])

    def test_the_labels_row_is_exactly_the_pause(self):
        self.assertEqual(sorted(g for g, row in GOLDEN.items() if 'labels' in row), ['pause_target'])

    def test_the_s2_rows_are_exactly_the_payment_chain(self):
        s2 = sorted(g for g, row in GOLDEN.items() if 's2' in row)
        self.assertEqual(s2, ['check_email_goes_to', 'check_step_armed_by',
                              'check_step_served_on_a_run', 'countersign_email_goes_to',
                              'other_active_finance', 'sign_the_approval', 'sign_the_check',
                              'switch_refused_for_unfinished_run'])
