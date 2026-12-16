"""T5c P3 - `role` is only a display name: the inventory guard.

Scans `apps/` (not tests, not migrations) for every place that reads a staff role label to decide something:
a comparison (`x.role ==`, `!=`, `in`, `not in`, a bare `role ==`), a queryset filter (`role=`, `role__in=` on
`filter` / `exclude` / `get` / `Q`), or `has_role(...)`. Each site must sit in an explicit allowlist, by module +
function, with a class and an owner. A NEW label gate (or a leftover after a conversion) fails here, so access
decisions move to the v2 keys (`staff_tables.opens`) and the label stays a display name.

Classes:
  DISPLAY       the label is shown, serialised, or used as the account's KIND (which table / which sign-in), not to
                grant or refuse an action.
  OVERRIDE      the super / org_admin owner override (the lead tier holds every key by design).
  GATE-LEFT     an access decision still made by a label, with the TD or sprint that owns converting it.
  GATE-UNPLANNED  a label gate with no owner (none found in P3).
Adding a site: classify it, name its owner, and add it below; do NOT add a GATE-UNPLANNED without a TD.

M3a (A10, 2026-11-14): a SECOND scan (`lead_counts`, `LEAD_READS`) reports every read of `is_lead_tier`,
`_is_lead_tier`, `lead_reviews` and `LEAD_ROLE` (a call or a reference passed on), with an exact count per
function, and the GATE-LEFT counts are pinned so they only fall as M3b converts the gates.

M3b (2026-11-14): the 37 T5e gates read keys now and their entries are gone; no T5e entry is left. The 14 that
stay (a TARGET read, or M4 / TD-613 / M3c) carry list K's reason, and `GATE_LEFT_PINNED` holds the whole set.

M3c (2026-11-15): `letters._senior` reads `scholars.approve` (D5) and its GATE-LEFT entry is gone; the
platform-level sponsor fence is the one PLATFORM lead read (see LEAD_CLASSES).

S2 / M4a (2026-11-19): the payment chain reads the Payments keys and Organisation admin powers
(`holds_org_admin_powers`, the one new DEFINITION). DELETED: the GATE-LEFT `fallback_approvers` entry (and its
pin), the five M4 lead reads in `payments_chain` and the PLATFORM sponsor fence (it reads the powers now).

S3 / M4b (2026-11-23): wallet credits and the Vircle ID correction read switches (owner Q-A to Q-C). DELETED: the
four money GATE-LEFT entries and their pins (record, cancel, the credit steps, the Vircle ID); 10 stay, all
TARGET. One new SEPARATION lead read: the maker's seat (`credit_steps.may_record`) keeps the organisation admin
out, so the approver stays free to countersign (owner Q-A).

S6b-2b (2026-12-06): Admins / Reviewers read stored membership (owner Q5, Q8), so `in_reviewers`, `mentors_now`
and `_refuse_unlisted` read no label and their entries are DELETED; the membership row's own role column is DISPLAY.
"""
import ast
import os

APPS = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

#: Family-member roles (guardian, brother, ...) and invitation kinds: not a staff label.
NOT_STAFF_ROLE_FILES = {
    'scholarship/family.py', 'scholarship/income_engine/epf_evidence.py', 'scholarship/income_engine/gaps.py',
    'scholarship/emails/reviewer_mail.py', 'scholarship/family_earners.py',
}
QUERY_FUNCS = {'filter', 'exclude', 'get', 'Q'}
CLASSES = {'DISPLAY', 'OVERRIDE', 'GATE-LEFT', 'GATE-UNPLANNED'}


#: S6c: the one reader of a leftover retired label (`staff_permissions.label_of`). `label_of(x.role) == ...` is
#: still a label read, so a comparison through it counts exactly as a bare `x.role ==` would.
LABEL_READERS = {'label_of'}


def _is_role(node):
    if (isinstance(node, ast.Call) and getattr(node.func, 'id', '') == 'getattr' and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant) and node.args[1].value == 'role'):
        return True  # getattr(x, 'role', default) is a role read too
    if isinstance(node, ast.Call) and node.args:
        fn = node.func
        if (fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, 'id', '')) in LABEL_READERS:
            return _is_role(node.args[0])   # label_of(x.role) / sp.label_of(role): the label, read through
    return ((isinstance(node, ast.Attribute) and node.attr == 'role')
            or (isinstance(node, ast.Name) and node.id == 'role'))


class _Scan(ast.NodeVisitor):
    def __init__(self, rel):
        self.rel, self.stack, self.found = rel, [], []

    def _scoped(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = _scoped

    def _hit(self, node):
        self.found.append((f"{self.rel}::{'.'.join(self.stack) or '<module>'}", node.lineno))

    def visit_Compare(self, node):
        ops = (ast.Eq, ast.NotEq, ast.In, ast.NotIn)
        if any(isinstance(o, ops) for o in node.ops) and any(_is_role(n) for n in [node.left, *node.comparators]):
            self._hit(node)
        self.generic_visit(node)

    def visit_Call(self, node):
        fn = node.func
        name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, 'id', '')
        if name in QUERY_FUNCS and any(k.arg in ('role', 'role__in') for k in node.keywords):
            self._hit(node)
        elif name == 'has_role':
            self._hit(node)
        self.generic_visit(node)


def scan(root=APPS):
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in ('tests', 'migrations', '__pycache__')]
        for fn in fns:
            if not fn.endswith('.py') or fn.startswith('test_'):
                continue
            rel = os.path.relpath(os.path.join(dp, fn), root).replace(os.sep, '/')
            if rel in NOT_STAFF_ROLE_FILES:
                continue
            with open(os.path.join(dp, fn), encoding='utf-8') as fh:
                v = _Scan(rel)
                v.visit(ast.parse(fh.read()))
            out.extend(v.found)
    return out


def site_counts(root=APPS):
    out = {}
    for key, _ in scan(root):
        out[key] = out.get(key, 0) + 1
    return out


#: module::function -> (class, owner, one-line reason)
ALLOWLIST = {
    'courses/models/organisations.py::PartnerOrganisationQuerySet.tenants': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/models_staff.py::PartnerAdmin.Meta': ('DISPLAY', 'account kind',
        'DB constraints: which kind may carry a source / mentor link'),
    'courses/models_staff.py::PartnerAdmin.is_member': ('DISPLAY', 'account kind',
        'M1a: a team member in no group; holds no key, so it is the kind of account, not a power'),
    'courses/models_staff.py::PartnerAdmin.is_mentor': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/models_staff.py::PartnerAdmin.is_source_user': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/models_staff.py::PartnerAdmin.is_staff_mentor': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/models_staff.py::PartnerAdmin.is_super': ('OVERRIDE', 'owner override',
        'the definition of a super (label or flag)'),
    'courses/models_staff.py::PartnerAdmin.source_binding_problem': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/models_staff.py::TeamRoleMembership.Meta': ('DISPLAY', 'S6a membership',
        "the membership row's OWN role column (which team role it records), not PartnerAdmin.role"),
    'courses/staff_membership.py::join_invited': ('DISPLAY', 'S6b invite order',
        "a bare account ('member') takes the invitation's intended role at first sign-in (a write, not a gate)"),
    'courses/staff_tables.py::joins_at_sign_in': ('DISPLAY', 'S6b invite order',
        'which invited roles are written bare and joined at sign-in (an invite write, not a gate)'),
    'courses/staff_membership.py::sync': ('DISPLAY', 'S6a membership',
        "closes the membership rows by their OWN role column (a write), not PartnerAdmin.role"),
    # S6b-2b (readers use stored membership): the membership row's OWN role column, not PartnerAdmin.role.
    'courses/staff_membership.py::_open_q': ('DISPLAY', 'S6b membership',
        "the open-row test by the membership row's OWN role column (Admins / Reviewers), not PartnerAdmin.role"),
    'courses/staff_membership.py::join': ('DISPLAY', 'S6b membership',
        "the writer opens a row by its OWN role column (Add / first sign-in), not PartnerAdmin.role"),
    'courses/staff_membership.py::leave': ('DISPLAY', 'S6b membership',
        "the writer closes a row by its OWN role column (Remove), not PartnerAdmin.role"),
    'courses/staff_membership.py::_derived_lead': ('DISPLAY', 'S6c lead tier',
        'the pre-S6c lead rule (the org_admin label), read ONLY by the D1 seed and the test oracle (TD-632)'),
    'courses/staff_membership.py::_derived_reviewer': ('DISPLAY', 'S6a membership',
        'the pre-S6b Reviewers rule, read ONLY by the D1 seed and the test oracle; no reader asks it (Q5)'),
    'courses/staff_tables.py::_holds': ('DISPLAY', 'S6b membership',
        "Admins / Reviewers read the person's open membership rows (a join, owner Q8), not PartnerAdmin.role"),
    'scholarship/assignee_filter.py::current_reviewers': ('DISPLAY', 'account kind',
        'the Reviewers membership decides; the label only keeps a super (an account kind) off the list'),
    'courses/admin.py::_membership_follows': ('DISPLAY', 'S6b membership',
        'the Django-admin save leaves / joins the stored roles when the label moves to the bare account (a write)'),
    'courses/admin.py::_stored_preset': ('DISPLAY', 'S6a membership',
        "a role change or a create writes the role's preset as a list, a bare account [] (a write, not a gate)"),
    'courses/admin.py::_lead_label_refused': ('DISPLAY', 'TD-1020',
        'the Django-admin save refuses to WRITE the org_admin label where no join follows (a write guard, not a gate)'),
    'courses/admin.py::_lead_label_alone': ('DISPLAY', 'TD-1020',
        'the Django-admin save refuses to leave the org_admin label without its membership (a write guard)'),
    'scholarship/management/commands/seed_role_memberships.py::null_reads_as': ('DISPLAY', 'S6a membership',
        'D1 data step: writes a NULL row out as the preset its label reads as today (a write, not a gate)'),
    'scholarship/management/commands/seed_role_memberships.py::seed': ('DISPLAY', 'S6a membership',
        "D1 dates the membership rows it opened, by the rows' OWN role column, not PartnerAdmin.role"),
    'scholarship/management/commands/prune_never_signed_in.py::_candidates': ('DISPLAY', 'account kind',
        'S6b D2 data step: picks never-signed-in TEAM rows by kind (never a super, mentor, source or partner)'),
    'scholarship/management/commands/prune_never_signed_in.py::bucket_of': ('DISPLAY', 'S6b membership',
        'S6b D2 data step: a row already bare (member, no keys) has nothing to do (a write, not a gate)'),
    'scholarship/management/commands/prune_never_signed_in.py::_apply_plan': ('DISPLAY', 'account kind',
        'S6b D2 data step: re-checks the locked row is still a team kind, then writes it bare (a write, not a gate)'),
    'scholarship/management/commands/retire_legacy_labels.py::_legacy_rows': ('DISPLAY', 'S6c D3',
        'D3 data step: finds the rows still carrying a retired label in order to relabel them (a write, not a gate)'),
    'scholarship/management/commands/retire_legacy_labels.py::_open_invitations': ('DISPLAY', 'S6c D3',
        'D3 data step: finds the open invitations carrying a retired label to report and count them (never relabelled)'),
    'scholarship/management/commands/retire_legacy_labels.py::totals': ('DISPLAY', 'S6c D3',
        'D3 data step: counts the plan by retired label for the dry run and the --expect-* check'),
    'scholarship/management/commands/retire_legacy_labels.py::_relabel': ('DISPLAY', 'S6c D3',
        'D3 data step: the guarded update matches the old label so a moved row refuses (a write, not a gate)'),
    'scholarship/management/commands/retire_legacy_labels.py::_apply_plan': ('DISPLAY', 'S6c D3',
        'D3 data step: re-checks under the lock that the label is the one planned (a write, not a gate)'),
    'courses/referral_links.py::mark_refusal': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/staff_permissions.py::org_staff': ('DISPLAY', 'T5a catalogue',
        'the staff `holders` filters by key (A1.13b: moved out of holders); never a super'),
    'courses/staff_permissions.py::is_custom': ('DISPLAY', 'T5a catalogue',
        'preset vs custom set'),
    # S6c (TD-632): `is_lead_tier` reads the open org_admin membership row, no label; its entry is DELETED.
    'courses/staff_permissions.py::lead_reviews': ('OVERRIDE', 'owner override',
        'lead tier reviewing switch'),
    'courses/staff_permissions.py::preset_for': ('DISPLAY', 'T5a catalogue',
        'label -> preset keys (the label is the preset source)'),
    'courses/staff_permissions.py::on_record': ('DISPLAY', 'T5a catalogue / S6b A2',
        'label -> v1 keys on record (`resolve` adds the member gate)'),
    'courses/staff_permissions.py::team_holding': ('DISPLAY', 'T5a catalogue',
        'queryset of staff holding a key; the label picks the preset half'),
    'courses/staff_permissions_v2.py::effective_v2_on_record': ('DISPLAY', 'T5a catalogue',
        'the v2 resolver reads the label for presets and the lead tier (S6b A2: the record; its door, '
        '`effective_v2`, asks `may_hold_roles` first)'),
    'courses/staff_delete_rules.py::_live_org_admin': ('GATE-LEFT', 'target rule',
        'T2 review N4: the sole-org-admin guard reads the TARGET (never strand an organisation without an '
        'organisation admin); list K, M3b'),
    'courses/staff_delete_rules.py::_org_admins': ('GATE-LEFT', 'target rule',
        'T2 review N4: the active org admins of an organisation, counted (and locked) by the sole-org-admin '
        'guard; a TARGET read, list K, M3b'),
    'courses/staff_gift.py::_for_invite': ('DISPLAY', 'account kind',
        'TD-501 A1.3: the invited kind says which fields the invite asks for (a reviewer names a gift); '
        'it grants or refuses no action'),
    'courses/staff_gift.py::audit_invite_gifts': ('DISPLAY', 'account kind',
        'TD-543: the audit line is written only for the kind that names gifts (a reviewer); it grants or refuses nothing'),
    'courses/staff_gift.py::unchosen_rows': ('DISPLAY', 'account kind',
        'TD-501 A1.3: a read-only report lists the rows who review with no gift chosen (a super is left out)'),
    'courses/staff_archive.py::restore': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/staff_reinvite.py::bring_back': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/staff_tables.py::_team_member': ('DISPLAY', 'T5a tables',
        'table membership (which table a person is listed on)'),
    'courses/staff_tables.py::invite_permissions': ('DISPLAY', 'M2b presets',
        'label -> the starting list an invite writes (the admin preset gains ADMIN_PRESET_V2; an organisation '
        'admin the full set, M3c D3); a write, not a gate'),
    'courses/views_admin.py::PartnerAdminMixin.get_partner_students': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/views_profile.py::may_write_org_contact': ('DISPLAY', 'account kind',
        'TD-946 round 2 (owner option 1, 8 Dec 2026; owner approved this entry): a referral partner is not a '
        'team member, so no key decides; the label says the login IS a referral partner, and only its own '
        'PartnerAdmin.org contact is written'),
    'courses/staff_fence.py::_deletable_now': ('GATE-LEFT', 'target rule',
        'which TARGET may be deleted now (a never-signed-in org admin is not an org admin\'s to remove); '
        'list K, M3b'),
    'courses/staff_fence.py::manageable_if_restored': ('GATE-LEFT', 'target rule',
        'the caller arm reads manage_team (M3b G1); the TARGET arm stays: an org admin manages only the '
        'manageable roles, never a super or a fellow org admin (list K)'),
    'courses/staff_fence.py::intended_role': ('GATE-LEFT', 'target rule',
        "S6b review R1/R5: a bare never-signed-in TARGET is judged by its invitation's intended role (Revoke, "
        'Delete, Resend, the re-invite and Cancel ask it; Resend reissues it); list K'),
    'courses/staff_fence.py::staff_target_readable': ('GATE-LEFT', 'target rule',
        'M1a O10: the caller arm reads manage_team (M3b G1); the TARGET arm stays: a fellow org admin\'s page '
        'is view-only (list K)'),
    'courses/views_referral_partners.py::AdminReferralPartnerDetailView.patch': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'courses/views_staff.py::AdminDeleteView._delete_locked': ('GATE-LEFT', 'target rule',
        'the sole-org-admin guard on the locked TARGET row; list K, M3b'),
    'courses/views_staff.py::AdminInviteView.post': ('GATE-LEFT', 'target rule',
        'the INVITED role: only a super invites an org admin, an org admin invites the team roles; the '
        'caller gate reads manage_team (M3b G1); list K'),
    'courses/views_staff.py::AdminListView.get': ('DISPLAY', 'account kind',
        'the roster lists staff kinds'),
    'courses/views_staff.py::AdminRevokeView._revoke_locked': ('GATE-LEFT', 'target rule',
        'the sole-org-admin guard on the locked TARGET row; list K, M3b'),
    'courses/views_staff.py::_listed_on_people': ('DISPLAY', 'T5a tables',
        'who is listed on People'),
    'courses/views_staff_list.py::StaffListView.get': ('DISPLAY', 'account kind',
        'the M1a Staff list lists staff kinds and mentor logins; the gate is the team_roster door'),
    'scholarship/bursary.py::foundation_notify_emails': ('DISPLAY', 'account kind',
        'recipient routing: supers receive the notice'),
    'scholarship/emails/payment_mail.py::_instruction_cc': ('DISPLAY', 'account kind',
        'recipient routing: org admins are copied'),
    'scholarship/invitations.py::for_kind': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/invitations.py::may_cancel': ('GATE-LEFT', 'target rule',
        'the Invitations Cancel fence, moved from AdminInvitationCancelView.post (S6b, one home): the invitation\'s '
        'and the account\'s role NOW (TARGET reads); the caller gate reads invitations.edit (M3b G2); list K'),
    'scholarship/invitations.py::kind_of': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/management/commands/backfill_invitations.py::Command.handle': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/management/commands/send_review_nudges.py::Command.handle.escalation_recipients': ('DISPLAY', 'account kind',
        'recipient routing: nudges escalate to the org admin'),
    'scholarship/reviewer_onboarding.py::reviewer_profile_complete': ('DISPLAY', 'account kind',
        'first-login landing: the label says which kind of account this is, not what it may do'),
    'scholarship/volunteer_positions.py::asked': ('DISPLAY', 'account kind',
        'request #69: a super, source user or referral partner is not team, so is not asked a profile question'),
    'scholarship/scheduling.py::propose_slots': ('OVERRIDE', 'owner override',
        'super bypass of the assigned-reviewer rule (getattr role == super): a super holds every key'),
    'scholarship/source_invite.py::_reactivate': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/source_invite.py::has_joined': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/source_invite.py::has_person': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/source_invite.py::people_of': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/source_invite.py::sign_in_states': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    # S3 / M4b (2026-11-23): record, cancel and every credit step read switches (`credit_steps`); their three
    # GATE-LEFT entries are DELETED, never reclassified.
    'scholarship/staff_lifecycle.py::change_role': ('DISPLAY', 'T5a tables',
        'the role change itself (guards the row it rewrites)'),
    'scholarship/staff_mentor.py::add_member': ('DISPLAY', 'M1a account kind',
        'a member joins Mentors: the UPDATE guards on the role it plans to change (concurrency)'),
    'scholarship/staff_mentor.py::candidates': ('DISPLAY', 'T5a tables',
        'who can be made a staff mentor (table rule)'),
    'scholarship/staff_mentor.py::eligible': ('DISPLAY', 'T5a tables',
        'who can be made a staff mentor (table rule)'),
    'scholarship/staff_mentor.py::mentored_before_joining': ('DISPLAY', 'T5a tables',
        'S1b 23 Nov: a staff login\'s mentor record stopped before a re-invite reads as new'),
    'scholarship/staff_mentor.py::without_mentored_before_joining': ('DISPLAY', 'T5a tables',
        'S1b 23 Nov: the Mentors list leaves out a staff login\'s record stopped before a re-invite'),
    'scholarship/staff_permissions_admin.py::_refuse_target': ('DISPLAY', 'T5a tables',
        'which rows the Permissions editor can edit (team labels)'),
    'scholarship/staff_permissions_admin.py::may_edit': ('DISPLAY', 'T5a tables',
        'editable flag: team labels, or an organisation admin\'s card for a super (M3c D1); one rule with the PATCH'),
    'scholarship/staff_permissions_admin.py::change_permissions': ('DISPLAY', 'T5a tables',
        'guards the row it rewrites'),
    'scholarship/staff_tables_admin.py::_plan_remove': ('DISPLAY', 'T5a tables',
        'table move plan: the label after a removal'),
    'scholarship/staff_tables_admin.py::_v2_part': ('DISPLAY', 'M2b presets',
        'table move plan: the label before / after picks which stored v2 keys the move writes (D8)'),
    'scholarship/staff_tables_admin.py::_refuse_basic': ('DISPLAY', 'T5a tables',
        'which rows a table move may touch'),
    'scholarship/staff_tables_admin.py::candidates': ('DISPLAY', 'T5a tables',
        'table candidates list'),
    'scholarship/staff_tables_admin.py::change': ('DISPLAY', 'T5a tables',
        'guards the row it rewrites'),
    'scholarship/staff_tables_admin.py::may_act': ('GATE-LEFT', 'target rule',
        'the caller arms read manage_team (M3b G1); the TARGET arm stays: an org admin never acts on a '
        'fellow org admin (Q4, list K)'),
    'scholarship/staff_tables_admin.py::may_become_mentor': ('DISPLAY', 'T5a tables',
        'table rule'),
    'scholarship/staff_tables_admin.py::plan_table_change': ('DISPLAY', 'T5a tables',
        'table move plan: label before / after'),
    'scholarship/views_admin/base.py::_AdminBase._intake_narrowing': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/base.py::_AdminBase._org_narrowing': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/base.py::_AdminBase._org_scoped': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/base.py::_AdminBase._programme_by_code': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/billing.py::AdminBillingCorrectionView.delete': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/billing.py::AdminBillingCorrectionView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/billing.py::AdminBillingRatesView.get': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/billing.py::AdminBillingRatesView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/billing.py::AdminPlatformCostsView.get': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/billing.py::AdminPlatformCostsView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/build_hours.py::AdminOrgBuildHoursView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/contracts.py::AdminContractDeployView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/contracts.py::AdminContractTemplateListView.get': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/contracts.py::AdminContractTemplateListView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/contracts.py::_ContractsBase._target_org': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/contracts.py::_ContractsBase._template_for': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/gift_programmes.py::_ProgrammeScopedBase._programmes_for': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/graduation.py::AdminBursaryCountersignView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/graduation.py::AdminBursaryWitnessView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/lifecycle.py::AdminAssignableAdminsView.get': ('DISPLAY', 'account kind',
        'the LISTED set; who may be picked is the served may_assign_to flag'),
    'scholarship/views_admin/lifecycle.py::AdminScopeListView.get': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/views_admin/me.py::programmes_of': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/views_admin/mentors.py::_MentorsBase._in_scope': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/org_config.py::AdminOrganisationConfigurationView._organisation_for': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/org_config.py::AdminProgrammeConfigurationView._programme_for': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/overview.py::AdminOverviewLayoutView._organisation_for': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/requests.py::AdminOrgRequestCountView.get': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/requests.py::AdminOrgRequestListView.get': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/requests.py::_OrgRequestsBase._org_request_for': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/requests.py::_OrgRequestsBase._serialize': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/reviewers.py::_ReviewersBase._reviewers': ('DISPLAY', 'T5a tables',
        'table membership: a super is listed on the Reviewers tab, and an org admin does not see supers'),
    'scholarship/views_admin/reviewers.py::_ReviewersBase._side': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/source_users.py::_SourceUserBase._target': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/views_admin/source_users.py::source_kind_extras': ('DISPLAY', 'account kind',
        'the label says which kind of account this is (table / sign-in / recipient), not what it may do'),
    'scholarship/views_admin/sources.py::AdminSourceNamesView.get': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/sources.py::_SourcesBase._new_source_owner': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/sources.py::_SourcesBase._sources_in_scope': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/sponsors.py::AdminReleaseNricLockView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/sponsors.py::AdminSponsorListView.get': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/sponsorships.py::AdminSetAwardAmountView.post': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/sponsorships.py::AdminSponsorDetailView.get': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    'scholarship/views_admin/theme.py::AdminOrganisationThemeView._organisation_for': ('OVERRIDE', 'owner override',
        'super-only action (has_role super): a super holds every key; the override stays'),
    # TD-921: AdminCancelReopenView.post and AdminReopenDecisionView.post left (they ask `manage_gates.may_reopen`).
}


def test_every_role_read_is_allowlisted():
    sites = site_counts()
    unlisted = sorted(set(sites) - set(ALLOWLIST))
    assert not unlisted, 'role-label read outside the allowlist (classify it, or use a v2 key): %s' % unlisted


def test_allowlist_has_no_stale_or_unowned_entries():
    sites = site_counts()
    assert not sorted(set(ALLOWLIST) - set(sites)), 'allowlist entry no longer in the source: remove it'
    for key, (cls, owner, reason) in ALLOWLIST.items():
        assert cls in CLASSES and owner and reason, key
        assert cls != 'GATE-UNPLANNED', f'{key}: a gate with no owner needs a TD first'


def test_scanner_catches_a_role_gate(tmp_path):
    src = ("def f(admin):\n    return admin.role == 'finance'\n"
           "def g(qs):\n    return qs.filter(role__in=['a'])\n"
           "def h(admin):\n    return admin.is_super\n")
    (tmp_path / 'm.py').write_text(src)
    assert sorted(site_counts(str(tmp_path))) == ['m.py::f', 'm.py::g']


def test_scanner_reads_a_label_through_label_of(tmp_path):
    """S6c: a comparison through `label_of` is still a label read (the allowlist keeps counting it)."""
    src = ("def f(admin):\n    return sp.label_of(admin.role) in sp.TEAM_ROLES\n"
           "def g(role):\n    return label_of(role) == 'admin'\n"
           "def h(admin):\n    return label_of(admin.name) == 'x'\n")
    (tmp_path / 'm.py').write_text(src)
    assert sorted(site_counts(str(tmp_path))) == ['m.py::f', 'm.py::g']


# ── M3a (A10): the lead-tier reads the label scan does not see ───────────────────────────────────────
# `sp.is_lead_tier(x)` / `payments_chain._is_lead_tier(x)` and a load of `LEAD_ROLE` decide by the
# organisation admin's LABEL without spelling `.role ==` on the line, so the scan above missed them (the
# brief's list S: 15 server places). This second scan reports every such read, with an EXACT count per
# function, so a new lead gate cannot ship unseen. A GATE-LEFT entry is DELETED when its gate converts
# (M3b), never reclassified to pass; the ones that stay carry list K's reason.
#: M3a review: every LOAD of these names counts, so a call (`sp.is_lead_tier(x)`) and a reference passed
#: on (`filter(sp.is_lead_tier, rows)`, `key=lead_reviews`) are both seen; `lead_reviews` asks the label too.
LEAD_NAMES = {'is_lead_tier', '_is_lead_tier', 'lead_reviews', 'LEAD_ROLE'}
#: PLATFORM (M3c): a key's power over a PLATFORM-level object (one with no organisation, so the organisation
#: fence cannot narrow it) stays with a super or an organisation admin; a granted team member's key opens it
#: only inside their organisation. An open call in decisions.md (M3c), never a quiet gate.
#: SEPARATION (S3 / M4b): the organisation admin is kept OUT of a seat by an owner ruling on separation of
#: duties, so a key they hold by role cannot put them on both sides of one sign-off (decisions.md, 23 Nov).
LEAD_CLASSES = {'DEFINITION', 'DISPLAY', 'TARGET', 'O15', 'M4', 'TD-613', 'GATE-LEFT', 'PLATFORM', 'SEPARATION'}


class _LeadScan(_Scan):
    def visit_Compare(self, node):          # the label scan's own hits are not this scan's
        self.generic_visit(node)

    visit_Call = visit_Compare              # nor are its query / `has_role` calls (the names inside count)

    def visit_Name(self, node):
        if node.id in LEAD_NAMES and isinstance(node.ctx, ast.Load):
            self._hit(node)

    def visit_Attribute(self, node):
        if node.attr in LEAD_NAMES and isinstance(node.ctx, ast.Load):
            self._hit(node)
        self.generic_visit(node)


def lead_counts(root=APPS):
    out = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in ('tests', 'migrations', '__pycache__')]
        for fn in fns:
            if not fn.endswith('.py') or fn.startswith('test_'):
                continue
            rel = os.path.relpath(os.path.join(dp, fn), root).replace(os.sep, '/')
            with open(os.path.join(dp, fn), encoding='utf-8') as fh:
                v = _LeadScan(rel)
                v.visit(ast.parse(fh.read()))
            for key, _ in v.found:
                out[key] = out.get(key, 0) + 1
    return out


#: module::function -> (exact count, class, owner, one-line reason)
LEAD_READS = {
    'courses/staff_permissions.py::lead_reviews': (1, 'DEFINITION', 'T2 Q1',
        'the organisation admin joins Reviewers by a stored `review`'),
    'courses/staff_permissions.py::org_admin_powers_on_record': (1, 'DEFINITION', 'M4a / S6b A2',
        'the ONE home of "Organisation admin powers": the lead tier holding the stored organisation.admin key '
        '(`holds_org_admin_powers` adds the member gate)'),
    'courses/staff_permissions.py::preset_for': (1, 'DEFINITION', 'M3a A2',
        'the organisation admin\'s preset: ORG_ADMIN_KEYS plus manage_team by role'),
    'courses/staff_permissions.py::on_record': (1, 'O15', 'M3a A2 / S6b A2',
        'the stored list read strictly; manage_team held BY ROLE, never stored'),
    'courses/staff_permissions.py::team_holding': (3, 'DISPLAY', 'T5a tables',
        'the Reviewers list also lists an organisation admin who joined it (lead_reviews, in the same query)'),
    'courses/staff_permissions_v2.py::stored_v2': (1, 'DISPLAY', 'M3c',
        'the editor reads no stored v2 key for an organisation admin until M3c makes the row editable'),
    'courses/staff_permissions_v2.py::effective_v2_on_record': (1, 'O15', 'M3a A2 / A3, TD-620; S6b A2',
        'billing.edit and requests.approve with the organisation admin powers (O15); the money keys are '
        'stored since M4a (TD-620)'),
    'courses/staff_tables.py::invite_permissions': (1, 'DISPLAY', 'M3c D3',
        'an organisation admin\'s invitation writes the organisation admin\'s full set (a write, not a gate)'),
    'courses/staff_tables.py::joins_at_sign_in': (1, 'DISPLAY', 'S6b invite order',
        'an organisation admin invitation is written bare and joined at sign-in (a write, not a gate)'),
    'courses/staff_membership.py::<module>': (1, 'DISPLAY', 'S6b membership',
        'OF_LABEL: a label switch to the lead tier joins the org_admin row (a write, not a gate)'),
    'courses/staff_membership.py::_derived_lead': (1, 'DISPLAY', 'S6c lead tier',
        'the pre-S6c lead rule: the D1 seed / test oracle records it as the org_admin row (never a reader)'),
    'courses/staff_membership.py::_derived_reviewer': (1, 'DISPLAY', 'S6a membership',
        'the pre-S6b rule (an organisation admin who joined Reviewers): the D1 seed / test oracle only'),
    'courses/admin.py::_stored_preset': (1, 'DISPLAY', 'S6a membership',
        'a Django-admin promotion writes the organisation admin\'s full set, as an invitation does (review F4)'),
    'courses/admin.py::_lead_label_refused': (2, 'DISPLAY', 'TD-1020',
        'a Django-admin create, un-archive or non-member switch may not write the org_admin label (a write guard)'),
    'courses/admin.py::_lead_label_alone': (2, 'DISPLAY', 'TD-1020',
        'a Django-admin save may not leave the org_admin label without its open membership (a write guard)'),
    'scholarship/management/commands/seed_role_memberships.py::null_reads_as': (1, 'DISPLAY', 'S6a membership',
        'D1 writes a NULL organisation admin row out as the full set it reads as (a write, not a gate)'),
    'courses/staff_tables.py::in_admins': (1, 'TARGET', 'M3a A4',
        'the organisation admin always sits in Admins, by role'),
    'courses/staff_tables.py::groups_to_leave': (1, 'TARGET', 'M3a A4',
        'the Admins seat is held by role, so it is never a group to leave'),
    'scholarship/staff_permissions_admin.py::stored_page_keys': (1, 'DISPLAY', 'M3c D1',
        'an organisation admin\'s stored page keys are read strictly (NULL -> the full set), a team member\'s '
        'through stored_v2'),
    'scholarship/staff_permissions_admin.py::v2_editor': (1, 'DISPLAY', 'M3c D1',
        'the editor\'s preset line: the organisation admin\'s full set for an organisation admin\'s card'),
    'scholarship/staff_permissions_admin.py::may_edit': (1, 'TARGET', 'target rule',
        'the TARGET is an organisation admin: only a super may edit that card (M3c D1)'),
    'scholarship/staff_permissions_admin.py::_refuse_target': (1, 'TARGET', 'target rule',
        'the TARGET is an organisation admin: only a super may save that card (M3c D1)'),
    'scholarship/staff_permissions_admin.py::plan_change': (1, 'TARGET', 'target rule',
        'the TARGET is an organisation admin: manage_team comes with the powers, the money keys are refused '
        '(money_through_org_admin, M4a)'),
    'scholarship/staff_person.py::on_reviewer_route': (2, 'DISPLAY', 'T3',
        'which route lists the target (an organisation admin only when they joined Reviewers)'),
    'scholarship/staff_person.py::person': (1, 'DISPLAY', 'served flag', 'the `lead` badge on the person page'),
    'scholarship/staff_list.py::list_rows': (1, 'DISPLAY', 'served flag', 'the `lead` badge on the Staff list'),
    'scholarship/staff_tables_admin.py::may_act': (1, 'TARGET', 'target rule',
        'the TARGET is an organisation admin (Q4); the caller arms read manage_team since M3b G1'),
    'scholarship/staff_tables_admin.py::_refuse_basic': (1, 'TARGET', 'target rule',
        'which rows may sit in a table (an organisation admin may)'),
    'scholarship/staff_tables_admin.py::table_keys': (2, 'DISPLAY', 'M3c',
        'the chips an organisation admin\'s row shows (review only) until M3c reads the stored set'),
    'scholarship/staff_tables_admin.py::_plan_add': (1, 'DISPLAY', 'M3a A6',
        'the writer adds `review` alone to an organisation admin\'s stored list'),
    'scholarship/staff_tables_admin.py::_plan_remove': (2, 'DISPLAY', 'M3a A6',
        'the writer takes `review` alone from an organisation admin\'s stored list'),
    'scholarship/staff_tables_admin.py::_cheap_refusal': (1, 'TARGET', 'target rule',
        'LEAD_FIXED: the organisation admin always sits in Admins (A4)'),
    'scholarship/staff_tables_admin.py::row_fields': (1, 'DISPLAY', 'served flag', 'the `lead` badge on a table row'),
    'scholarship/views_admin/staff.py::AdminTeamCandidatesView.get': (1, 'DISPLAY', 'served flag',
        'the `lead` badge on a candidate'),
    'scholarship/views_admin/mentors.py::mentor_rows': (1, 'DISPLAY', 'served flag',
        'the `lead` badge on a mentor\'s login'),
    'scholarship/credit_steps.py::may_record': (1, 'SEPARATION', 'M4b Q-A',
        'an organisation admin never records or first-signs a credit (they approve it); owner 23 Nov'),
}


def test_every_lead_tier_read_is_allowlisted_with_its_exact_count():
    sites = lead_counts()
    unlisted = sorted(set(sites) - set(LEAD_READS))
    assert not unlisted, 'lead-tier read outside LEAD_READS (classify it, or use a key): %s' % unlisted
    stale = sorted(set(LEAD_READS) - set(sites))
    assert not stale, 'LEAD_READS entry no longer in the source: remove it: %s' % stale
    wrong = {k: (sites[k], LEAD_READS[k][0]) for k in sites if sites[k] != LEAD_READS[k][0]}
    assert not wrong, 'lead-tier read count changed (found, listed): %s' % wrong
    for key, (count, cls, owner, reason) in LEAD_READS.items():
        assert count > 0 and cls in LEAD_CLASSES and owner and reason, key


#: M3b (A10): every label gate still standing, by owner. M3b converted the 37 T5e gates and DELETED their
#: entries; the 14 left read a TARGET, or wait for M4 / TD-613 / M3c (list K), and were re-labelled.
#: S3 / M4b (2026-11-23): the four money gates (credit record / cancel / steps, the Vircle ID) read switches;
#: their entries are DELETED. The 10 left all read a TARGET: no money gate stands on a label. S6b review R1
#: (2026-12-07) adds `intended_role`, a TARGET read too (a bare invitee judged by its invitation).
GATE_LEFT_PINNED = {
    'courses/staff_delete_rules.py::_live_org_admin': 'target rule',
    'courses/staff_delete_rules.py::_org_admins': 'target rule',
    'courses/staff_fence.py::_deletable_now': 'target rule',
    'courses/staff_fence.py::intended_role': 'target rule',
    'courses/staff_fence.py::manageable_if_restored': 'target rule',
    'courses/staff_fence.py::staff_target_readable': 'target rule',
    'courses/views_staff.py::AdminDeleteView._delete_locked': 'target rule',
    'courses/views_staff.py::AdminInviteView.post': 'target rule',
    'courses/views_staff.py::AdminRevokeView._revoke_locked': 'target rule',
    'scholarship/invitations.py::may_cancel': 'target rule',   # S6b: moved from AdminInvitationCancelView.post
    'scholarship/staff_tables_admin.py::may_act': 'target rule',
}


def test_the_gate_left_counts_are_pinned():
    # M3b converted the T5e gates and DELETED their entries: none is left, and the set that stays is pinned
    # by owner, so it only ever shrinks. A new label gate fails here: convert it to a key, or classify it
    # with an owner and a TD (and say why in the decisions log).
    t5e = sorted(k for k, (cls, owner, _r) in ALLOWLIST.items() if cls == 'GATE-LEFT' and owner == 'T5e')
    assert t5e == [], t5e
    gate_left = {k: owner for k, (cls, owner, _r) in ALLOWLIST.items() if cls == 'GATE-LEFT'}
    assert gate_left == GATE_LEFT_PINNED
    lead_gates = sum(count for count, cls, _o, _r in LEAD_READS.values() if cls == 'GATE-LEFT')
    assert lead_gates == 0, lead_gates


def test_scanner_catches_a_lead_tier_gate(tmp_path):
    src = ("LEAD_ROLE = 'org_admin'\n"
           "def f(admin):\n    return sp.is_lead_tier(admin)\n"
           "def g(admin):\n    return _is_lead_tier(admin) or is_lead_tier(admin)\n"
           "def h(admin):\n    return admin.role == sp.LEAD_ROLE\n"
           "def k(admin):\n    return admin.role in (LEAD_ROLE,)\n"
           "def n(admin):\n    return admin.has_perm('manage_team')\n"
           "def p(rows):\n    return list(filter(sp.is_lead_tier, rows)) + sorted(rows, key=lead_reviews)\n"
           "def q(admin):\n    return admin.role == 'reviewer' or has_role(admin, 'admin')\n")
    (tmp_path / 'm.py').write_text(src)
    assert lead_counts(str(tmp_path)) == {'m.py::f': 1, 'm.py::g': 2, 'm.py::h': 1, 'm.py::k': 1,
                                          'm.py::p': 2}


# ── S6b-2c' (owner 6 Dec: Invite > Sign-in > Membership > Role): no table is decided by a role LIST ─────────
#: The tables are stored membership (`staff_tables.in_admins` / `in_reviewers`). The old lists that once
#: decided one (`REVIEWER_ROLES`, `REVIEWERS_TAB_ROLES`: gone; `TEAM_ROLES`: the preset labels) must read no
#: table. `TEAM_ROLES` survives as the account KIND: which labels have a preset, which rows an invitation only
#: intends (`joins_at_sign_in`), who the permission editor may open. Every remaining read is pinned by function
#: with its EXACT count, so the count only ever falls; a NEW read, or a read inside a table's own rule, fails.
TABLE_LISTS = {'REVIEWER_ROLES', 'REVIEWERS_TAB_ROLES', 'TEAM_ROLES'}
#: The functions that DECIDE a table, or read the membership rows: they may name none of the lists.
TABLE_DECIDERS = ('courses/staff_tables.py::in_admins', 'courses/staff_tables.py::in_reviewers',
                  'courses/staff_tables.py::in_mentors', 'courses/staff_tables.py::tables',
                  'courses/staff_tables.py::seated', 'courses/staff_membership.py::')


class _ListScan(_LeadScan):
    def visit_Name(self, node):
        if node.id in TABLE_LISTS and isinstance(node.ctx, ast.Load):
            self._hit(node)

    def visit_Attribute(self, node):
        if node.attr in TABLE_LISTS and isinstance(node.ctx, ast.Load):
            self._hit(node)
        self.generic_visit(node)


def table_list_counts(root=APPS):
    out = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in ('tests', 'migrations', '__pycache__')]
        for fn in fns:
            if not fn.endswith('.py') or fn.startswith('test_'):
                continue
            rel = os.path.relpath(os.path.join(dp, fn), root).replace(os.sep, '/')
            with open(os.path.join(dp, fn), encoding='utf-8') as fh:
                v = _ListScan(rel)
                v.visit(ast.parse(fh.read()))
            for key, _ in v.found:
                out[key] = out.get(key, 0) + 1
    return out


#: module::function -> exact count. Each is the account KIND or a preset lookup, never a table.
TABLE_LIST_READS = {
    'courses/admin.py::_stored_preset': 1,                      # the Django admin's preset for a label
    'courses/staff_permissions.py::team_holding': 3,            # which labels hold a key (a key query, not a table)
    'courses/staff_permissions_v2.py::effective_v2_on_record': 1,   # kind: a team preset or the lead tier
    'courses/staff_tables.py::_team_member': 1,                 # kind; read only by the D1 seed (`seed_admin`)
    'courses/staff_tables.py::invite_permissions': 1,           # the preset an invitation writes
    'courses/staff_tables.py::joins_at_sign_in': 1,             # which roles an invitation only INTENDS
    'scholarship/management/commands/seed_role_memberships.py::null_reads_as': 1,   # the D1 seed (history)
    'scholarship/staff_permissions_admin.py::_refuse_target': 1,   # who the permission editor may open
    'scholarship/staff_permissions_admin.py::may_edit': 1,
    'scholarship/staff_tables_admin.py::_refuse_basic': 1,      # who may sit in a table (eligibility)
    'scholarship/staff_tables_admin.py::_v2_part': 1,           # the stored list an editor writes
}


def test_no_module_reads_a_role_list_to_decide_a_table():
    found = table_list_counts()
    assert not any('REVIEWER' in k for k in found)
    for key in found:
        assert not key.startswith(TABLE_DECIDERS), f'{key} reads a role list inside a table rule'
    for key, n in found.items():
        assert key in TABLE_LIST_READS, f'a NEW role-list read: {key} x{n} (a table is membership, not a role list)'
        assert n <= TABLE_LIST_READS[key], f'{key}: {n} reads, pinned at {TABLE_LIST_READS[key]}: counts only fall'
    assert set(TABLE_LIST_READS) == set(found), 'a pinned read is gone: delete its entry (the pin only falls)'


def test_the_table_list_scanner_catches_a_read(tmp_path):
    (tmp_path / 'm.py').write_text(
        "TEAM_ROLES = ('admin',)\n"
        "def f(a):\n    return a.role in sp.TEAM_ROLES\n"
        "def g(a):\n    return a.role in TEAM_ROLES or a.role in REVIEWER_ROLES\n"
        "def h(a):\n    return REVIEWERS_TAB_ROLES\n")
    assert table_list_counts(str(tmp_path)) == {'m.py::f': 1, 'm.py::g': 2, 'm.py::h': 1}
