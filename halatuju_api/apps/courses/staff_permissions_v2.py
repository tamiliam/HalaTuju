"""Team tables T5a (2026-11-03): the permission vocabulary v2 — one key per PAGE x TIER, in four groups —
the alias table from today's keys, and a READ-ONLY answer to "which v2 keys does this person effectively
hold today?".

Roadmap `docs/plans/2026-11-01-team-tables-roadmap.md` (T5, owner "approve all", rulings 1-8); evidence
pack: the lead's T5 investigation, sections A (page inventory) and F (catalogue + live shapes).

⚠ A GATE FOR THE ORGANISATION / ADMIN-WORK PAGE DOORS SINCE T5c (P1): `staff_tables.opens` reads
`effective_v2` (decisions.md "Team tables T5c", the door -> key table). Only the allowlisted modules
import this one (`test_permission_catalogue_v2.V2Importers`); a door module asks
`staff_tables.opens_door(admin, '<door>')`, whose keys are `staff_tables.DOOR_KEYS` (T5c P4a). The rest
(review / QC / payments / spending / the lead-only pages) still opens through `staff_permissions.resolve`
/ `has_perm` and role checks.

Sprint M2b (2026-11-12, decisions.md "M2b"): the GRANTABLE v2 page keys are STORED in the same
`permissions` list as today's keys (`stored_v2`), saved by the editor (`staff_permissions_admin.asked_set`)
and seeded by migration 0097. The `admin` role LABEL no longer grants anything by itself (`LABEL_GRANTS`
is gone). `staff_permissions.clean` still drops every v2 key, so the old-key readers (`resolve`,
`holders`, the payment chain) never see one.

⚠ THIS IS A LEAF, like `staff_permissions` and `staff_tables`: it imports nothing from `apps.scholarship`.
The role-label grants below that live in scholarship code (the wallet-credit chain) are restated as
data, each with its source line, and `test_permission_catalogue_v2` asks the real code they restate.
"""
from . import staff_permissions as sp
from . import staff_tables

ORGANISATION, PROGRAMME, ENGAGEMENT, MONEY = 'organisation', 'programme', 'engagement', 'money'
#: In the order the Permissions tab will show them (owner ruling 1: per page, shown in groups).
GROUPS = (ORGANISATION, PROGRAMME, ENGAGEMENT, MONEY)
VIEW, EDIT, PREPARE, CHECK, APPROVE = 'view', 'edit', 'prepare', 'check', 'approve'
#: TD-921 (owner "921 ok", 6 Dec): a fifth tier for "Manage applications" (`students.manage`): no existing
#: tier fits, since `approve` is Reject on the Applications page. Appended, so no tier moves.
MANAGE = 'manage'
#: TD-965 (owner 12 Dec): a sixth tier for "Approve sponsors from the HalaTuju platform"
#: (`sponsors.platform_approve`): `approve` on the Sponsors page is the credits' approval. Appended.
PLATFORM_APPROVE = 'platform_approve'
TIERS = (VIEW, EDIT, PREPARE, CHECK, APPROVE, MANAGE, PLATFORM_APPROVE)

#: Owner ruling 3: the organisation admin's lead-only powers become keys, but NO PRESET GRANTS THEM —
#: only the org admin ticks them (T5g). Marked per row below. Since M3c (A9) the flag is data only: an
#: org admin may give a lead-only key to a team member (`staff_permissions_admin.asked_set`), but only
#: one they hold themselves (A12, `not_held`).
LEAD_ONLY = True

#: key -> (group, page, tier, lead_only). In display order: group, then page, then tier.
#: TD-965 (owner rulings 12 Dec 2026, decisions.md "TD-965"): the org admin's powers become keys that can be
#: given (`POWER_KEYS_V2`): `team.edit`, `billing.approve`, `requests.approve`, `sponsors.platform_approve`.
CATALOGUE_V2 = {
    # ── Organisation ─────────────────────────────────────────────────────────────────────────────
    'invitations.view':      (ORGANISATION, 'invitations', VIEW, False),
    'invitations.edit':      (ORGANISATION, 'invitations', EDIT, LEAD_ONLY),
    'team.view':             (ORGANISATION, 'team', VIEW, False),       # Team tables + Mentors list
    # TD-965: the Team page's actions (remove, suspend, delete, change role, mentor management) and the
    # reviewer email wording — today the `manage_team` power. The doors move to it in Phase A2.
    'team.edit':             (ORGANISATION, 'team', EDIT, LEAD_ONLY),
    'sources.view':          (ORGANISATION, 'sources', VIEW, False),
    'sources.edit':          (ORGANISATION, 'sources', EDIT, False),
    'sponsors.view':         (ORGANISATION, 'sponsors', VIEW, False),
    'sponsors.edit':         (ORGANISATION, 'sponsors', EDIT, False),   # terms, emails, record a credit
    'sponsors.check':        (ORGANISATION, 'sponsors', CHECK, False),  # the credit's middle check
    'sponsors.approve':      (ORGANISATION, 'sponsors', APPROVE, LEAD_ONLY),
    # TD-965: approve sponsors from the HalaTuju platform (vet a sponsor account, publish sponsor terms) —
    # today the `platform_sponsors` power (`surface_gates.may_approve_platform_sponsors`).
    'sponsors.platform_approve': (ORGANISATION, 'sponsors', PLATFORM_APPROVE, LEAD_ONLY),
    'billing.view':          (ORGANISATION, 'billing', VIEW, LEAD_ONLY),
    'billing.edit':          (ORGANISATION, 'billing', EDIT, LEAD_ONLY),    # TD-965 A2: the bill-to details (`billing_details`)
    'billing.approve':       (ORGANISATION, 'billing', APPROVE, LEAD_ONLY),  # TD-965: pay the bill (`pay_bill`)
    'requests.view':         (ORGANISATION, 'requests', VIEW, LEAD_ONLY),
    'requests.edit':         (ORGANISATION, 'requests', EDIT, LEAD_ONLY),
    'requests.approve':      (ORGANISATION, 'requests', APPROVE, LEAD_ONLY),
    'settings.view':         (ORGANISATION, 'settings', VIEW, LEAD_ONLY),   # TD-965 (courses 0107 data step)
    'settings.edit':         (ORGANISATION, 'settings', EDIT, LEAD_ONLY),
    # ── Programme ────────────────────────────────────────────────────────────────────────────────
    'students.view':         (PROGRAMME, 'students', VIEW, False),      # Applications (S1: not Scholars)
    # Sprint S1 (owner 2026-11-09): the Scholars page and every scholar's file — `scholars` (`ALIASES`).
    'scholars.view':         (PROGRAMME, 'scholars', VIEW, False),
    # S4 (owner Q3, 25 Nov): "Manage scholar files" — every write on a scholar's file, every letter included
    # (door `scholar_files`, `views_admin.base.may_write_file`). 0099 stored it for the organisation admins,
    # 0101 for every View scholars holder. Not in `ADMIN_PRESET_V2` (Q-E: a member newly invited to Admins
    # starts with it off). Not lead-only (S4): 0101 stores it on team rows; the flag is data only since M3c.
    'scholars.approve':      (PROGRAMME, 'scholars', APPROVE, False),
    'students.edit':         (PROGRAMME, 'students', EDIT, LEAD_ONLY),  # assign (never self), nudge
    'students.approve':      (PROGRAMME, 'students', APPROVE, LEAD_ONLY),  # TD-921: Reject applications only
    # TD-921 (owner rule, "921 ok" 6 Dec): "Manage applications" — close an application before or after the
    # award, reopen a recorded decision and cancel that reopen (door `manage_applications`,
    # `surface_gates.may_manage_applications`). Lead-only like Reject; data step courses 0106 gave it to every
    # `students.approve` holder, so nobody lost close.
    'students.manage':       (PROGRAMME, 'students', MANAGE, LEAD_ONLY),
    'contracts.view':        (PROGRAMME, 'contracts', VIEW, LEAD_ONLY),
    'contracts.edit':        (PROGRAMME, 'contracts', EDIT, LEAD_ONLY),
    # Ruling 2: gift configuration stays under Programme, with each gift ("Programme Settings").
    'programmes.view':       (PROGRAMME, 'programme_settings', VIEW, LEAD_ONLY),   # TD-965 (courses 0107)
    'programmes.edit':       (PROGRAMME, 'programme_settings', EDIT, LEAD_ONLY),
    # ── Engagement (each names every scholar: ruling 7, needs `students.view`) ──────────────────
    'announcements.view':    (ENGAGEMENT, 'announcements', VIEW, False),
    'announcements.edit':    (ENGAGEMENT, 'announcements', EDIT, False),
    'surveys.view':          (ENGAGEMENT, 'surveys', VIEW, False),
    'surveys.edit':          (ENGAGEMENT, 'surveys', EDIT, False),
    'development.view':      (ENGAGEMENT, 'development', VIEW, False),
    'development.edit':      (ENGAGEMENT, 'development', EDIT, False),
    # Lead ruling 2026-11-03 (T5a): the scholar MENTORING tab names scholars, so `team.view` must never
    # cover it — its own Engagement key.
    'mentoring.view':        (ENGAGEMENT, 'mentoring', VIEW, False),
    'mentoring.edit':        (ENGAGEMENT, 'mentoring', EDIT, False),
    # ── Money ────────────────────────────────────────────────────────────────────────────────────
    'payments.view':         (MONEY, 'payments', VIEW, False),
    'payments.prepare':      (MONEY, 'payments', PREPARE, False),
    'payments.check':        (MONEY, 'payments', CHECK, False),
    'payments.approve':      (MONEY, 'payments', APPROVE, False),
    'spending.view':         (MONEY, 'spending', VIEW, False),
    'spending.edit':         (MONEY, 'spending', EDIT, False),
}

#: The Reviewer-table hats keep today's names and meaning in v2 (`review` = assigned cases, `qc` = the
#: QC gate). They are both vocabularies at once; T5b made `qc` self-sufficient (`HAT_IMPLIES`).
HATS = ('review', 'qc')

#: S2 / M4a (owner Q1, 19 Nov): "Organisation admin powers" — ONE key, outside `CATALOGUE_V2` (so no
#: grid, alias or grantable set ever picks it up), stored only on org admin rows and set only by a super.
#: Defined in the leaf (`staff_permissions.ORG_ADMIN_KEY`); its one reader is `holds_org_admin_powers`.
ORG_ADMIN_KEY = sp.ORG_ADMIN_KEY

#: Every v2 key, in display order: the page keys, then the hats, then Organisation admin powers.
V2_KEYS = (*CATALOGUE_V2, *HATS, ORG_ADMIN_KEY)


def _page_view(key):
    tier = CATALOGUE_V2[key][2]
    view = f'{key.rsplit(".", 1)[0]}.view'
    return view if tier != VIEW and view in CATALOGUE_V2 else None


#: Rules as data: every non-view tier implies its page's view, where the page has one (`edit`,
#: `prepare`, `check`, `approve`, `manage` => `view`). ⚠ `approve` NEVER implies `edit` (nor `check`).
IMPLIES = {k: (_page_view(k),) for k in CATALOGUE_V2 if _page_view(k)}

#: Team tables T5b (owner 2026-11-03, "QC is self-sufficient"): the `qc` HAT implies `students.view` —
#: the v2 spelling of `staff_permissions.IMPLIES` (`qc` brings `see_all`). Kept apart from `IMPLIES`, whose
#: rows are page tiers. ⚠ STILL NOT A GATE: QC opens through `resolve` / `_b40_scope`, as before.
HAT_IMPLIES = {'qc': ('students.view',)}

#: Dependencies as data (ruling 7): the Engagement pages name every scholar (survey answers, module
#: progress, mentoring), so each needs the key that reads every scholar's file. Since sprint S1 that is
#: `scholars.view`; `students.view` is Applications only. Data, not a gate (`dependency_gaps`; T5d).
DEPENDS_ON_V2 = {k: ('scholars.view',) for k, row in CATALOGUE_V2.items() if row[0] == ENGAGEMENT}

#: Old key -> the v2 keys it MEANS. `manage_team` maps to nothing: it is lead-tier only, and the lead
#: holds every v2 key anyway.
ALIASES = {
    'review':           ('review',),
    'see_all':          ('students.view',),
    'scholars':         ('scholars.view',),     # S1
    'qc':               ('qc',),
    'spending':         ('spending.view', 'spending.edit'),
    'payments_prepare': ('payments.view', 'payments.prepare'),
    'payments_check':   ('payments.view', 'payments.check'),
    # TD-475 (A1.10a): `payments_approve` IS the wallet credit's checker seat (S3: the door `credits_check`,
    # `credit_steps.holds_checker_seat`), so it means the credit's middle check too (was the `finance` LABEL's grant).
    'payments_approve': ('payments.view', 'payments.approve', 'sponsors.check'),
    'manage_team':      (),
    # A1.13b: the award-withdrawal seats have no v2 key yet (like `manage_team`).
    'award_withdraw_request': (),
    'award_withdraw_approve': (),
}

#: The organisation READ pages (Organisation, Invitations, Team, Sponsors + credits ledger). A team
#: member at the ADMINS table (`staff_tables.in_admins`: an admin key, or since M2b a stored v2 key)
#: holds them (`TABLE_GRANTS`); `staff_tables.may_read_org` opens on all of them (T5c).
#: T5c P4a: the one spelling is `staff_tables.DOOR_KEYS` (the door -> key table); read from there.
ORG_READ_V2 = staff_tables.DOOR_KEYS['org_read']

#: The organisation WORK pages, never finance: Sources and the witness override, Mentors read and the
#: roster, Announcements, Surveys, Development, sponsor terms and sponsor / partner emails, and on a
#: scholar the mentoring tab (`mentoring.py`), scholar growth (`development.py`) and scholar surveys
#: (`surveys.py`). Since M2b a person holds them by STORED keys (`ADMIN_PRESET_V2`, migration 0097);
#: `staff_tables.may_do_admin_work` opens on all.
ADMIN_WORK_V2 = staff_tables.DOOR_KEYS['admin_work']

#: What a TABLE seat grants (T1 derivation, `staff_tables`). Only the Admins table grants page keys.
TABLE_GRANTS = {staff_tables.ADMINS: ORG_READ_V2}

#: M2b D4: the v2 page keys an Admin starts with — what the `admin` LABEL and its Admins seat opened
#: before M2b, derived from the two door sets (never retyped), in `CATALOGUE_V2` order. No money key, no
#: lead-only key (`test_m2b_stored_v2`).
ADMIN_PRESET_V2 = tuple(k for k in CATALOGUE_V2 if k in {*ORG_READ_V2, *ADMIN_WORK_V2})

#: M2b: each label's v2 part — what migration 0097 stored for it, what `preset_diff` / `table_presets`
#: compare a stored v2 part with. S6c: `finance` is retired (TD-663); a leftover row is read as `admin`.
V2_PRESETS = {'admin': ADMIN_PRESET_V2}
#: S6c: a leftover retired label's v2 part, frozen (what 0097 stored for it): a leftover row is weighed against
#: what its own label held (`staff_permissions.is_custom` / `preset_diff`), as at S6b — display only.
LEGACY_V2_PRESETS = {'finance': ORG_READ_V2}

#: M2b D3: never offered to anyone but the lead tier, not even after M3 (refused with its own code).
#: `manage_team` (an old key) is lead-tier only already (`staff_permissions.LEAD_TIER_ONLY`).
#: TD-965 (owner 12 Dec: "Org Admin by default would have these powers, but he could choose to give them
#: away"): EMPTY. `billing.edit` and `requests.approve` are givable; what stays with the org admin alone
#: (the payment fallback, inviting an Admin) is no page key.
NEVER_GRANTABLE = ()

#: TD-965: the page keys an organisation admin holds THROUGH Organisation admin powers (never stored on
#: their row: `ORG_ADMIN_V2` leaves them out, `effective_v2_on_record` adds them with the powers) and a team
#: member holds when given (stored, `GRANTABLE_V2`). Giving one never takes it from the org admin.
POWER_KEYS_V2 = ('team.edit', 'billing.edit', 'billing.approve', 'requests.approve', 'sponsors.platform_approve')

#: The v2 keys an old key already MEANS (`ALIASES`): money, Applications, Scholars and the credit check.
#: They are ticked through the old key, so the editor never stores their v2 spelling (M2b): a stored
#: alias would do nothing today and silently start to count when M4 converts those gates.
ALIAS_V2 = tuple(k for k in CATALOGUE_V2 if any(k in keys for keys in ALIASES.values()))

#: The v2 page keys the editor may STORE: neither never-grantable nor an alias. M2b also left out the
#: lead-only keys; M3c (A9) lets an org admin give those too. S2 / M4a: plus `payments.view`, the team's
#: Payments View switch (an alias of the three old money keys, stored by itself when none is held), so
#: this is `ORG_ADMIN_V2` plus `payments.view` (`test_m2b_stored_v2` pins it).
PAYMENTS_VIEW = 'payments.view'
#: TD-965 A3 (owner 12 Dec: every page is No access / View / View and change): the Spending page's View,
#: stored by itself (as `payments.view`) when its old key is not held. The old key `spending` stays the
#: stored form of "View and change" (`ALIASES`: both keys), so nobody holding it changes and the presets,
#: the Admins seat and the old image read it as before.
SPENDING_VIEW, SPENDING_EDIT = 'spending.view', 'spending.edit'
#: An alias VIEW stored by itself -> the old keys that already mean it (stored only when none is held).
VIEW_ALONE = {PAYMENTS_VIEW: ('payments_prepare', 'payments_check', 'payments_approve'),
              SPENDING_VIEW: ('spending',)}
#: TD-965 A3: an alias CHANGE the editor accepts and stores through the one old key that means it (the web
#: ticks `spending.edit`; the row stores `spending`, never the v2 spelling).
EDIT_ALIAS_OLD = {SPENDING_EDIT: 'spending'}
GRANTABLE_V2 = tuple(k for k in CATALOGUE_V2
                     if k in VIEW_ALONE or (k not in NEVER_GRANTABLE and k not in ALIAS_V2))

#: M3c: an alias VIEW and the one old key that means it (`ALIASES`: `students.view` <- `see_all`,
#: `scholars.view` <- `scholars`). A ticked `students.edit` / `scholars.approve` implies its page's view
#: (`IMPLIES`); the editor stores that view through its old key, never its v2 spelling.
VIEW_ALIAS_OLD = {keys[0]: old for old, keys in ALIASES.items()
                  if len(keys) == 1 and keys[0] in CATALOGUE_V2 and CATALOGUE_V2[keys[0]][2] == VIEW}

# ── Sprint M3a (2026-11-14, decisions.md "M3a"): the organisation admin's powers as STORED keys. ──────
#: A1: the v2 page keys an organisation admin's row stores (migration 0098): every catalogue key that is
#: neither NEVER_GRANTABLE (held by role, below) nor an alias (held through the old keys they store, or
#: by role until M4, below). In `CATALOGUE_V2` order. The lead-only keys are among them; since M3c an
#: org admin may give each one they hold to a team member (A9, A12).
ORG_ADMIN_V2 = tuple(k for k in CATALOGUE_V2
                     if k not in NEVER_GRANTABLE and k not in ALIAS_V2 and k not in POWER_KEYS_V2)

#: The whole list an organisation admin's row stores (`review` comes on top only through Team ->
#: Reviewers): the old part (`staff_permissions.ORG_ADMIN_KEYS`), then the v2 part. Migration 0098 holds
#: a frozen copy (`test_m3_migration_0098`). It lives here, not in `staff_permissions`, because that leaf
#: cannot import this one at load time.
ORG_ADMIN_SET = (*sp.ORG_ADMIN_KEYS, *ORG_ADMIN_V2)

#: S2 / M4a: what a NEW organisation admin's row stores (`staff_tables.invite_permissions`) and what a
#: NULL org admin row reads as when a list is written for it (`org_admin_list`): `ORG_ADMIN_SET` plus
#: Organisation admin powers (migration 0100 appends the key to every stored org admin list).
ORG_ADMIN_FULL = (*ORG_ADMIN_SET, ORG_ADMIN_KEY)

#: A2 (owner O15): the two v2 keys an active organisation admin holds — never stored, never assignable
#: (`NEVER_GRANTABLE`). S2 / M4a: through Organisation admin powers (`holds_org_admin_powers`), no longer
#: by role. The third of the O15 three is the old key `manage_team` (`staff_permissions.LEAD_BY_ROLE`).
LEAD_BY_ROLE_V2 = POWER_KEYS_V2      # TD-965: was NEVER_GRANTABLE (billing.edit, requests.approve)

#: S2 / M4a (owner Q1): what Organisation admin powers grants — the plain list the Permissions card shows
#: (`v2_editor` serves the codes; the web words them) — and, for each, the gate(s) that read the key
#: through `holds_org_admin_powers`. `test_m4a_org_admin_powers` fails when a gate calls the helper and
#: is not named here, or a name here calls it no more. S3 / M4b: + the credit approver and the Vircle ID
#: (owner Q-C, 23 Nov: each also opens to the Payments Approve switch).
#: (A3's money carry-over by role, `LEAD_MONEY_UNTIL_M4`, is gone: TD-620.)
ORG_ADMIN_POWERS = (
    # the door is `resolve` (S6b A2); TD-965 A2: every Team action asks `staff_tables.may_manage_team`, which
    # also opens on `team.edit` (`POWER_GIVEN_AS`); P2 (TD-964): inviting an Admin (and a Reviewer without
    # `review`) asks the powers in the inviter's ceiling. TD-965 (owner, 12 Dec 2026): without the powers a Team
    # Change holder also takes away only keys they hold (`removals_capped`).
    ('manage_team', ('courses/staff_permissions.py::on_record', 'courses/staff_tables.py::may_manage_team',
                     'courses/staff_invite_ceiling.py::keys_over', 'courses/staff_invite_ceiling.py::refusal',
                     'scholarship/staff_permissions_admin.py::removals_capped')),
    ('pay_bill', ('courses/staff_permissions_v2.py::effective_v2_on_record',)),   # door: `effective_v2`
    ('approve_requests', ('courses/staff_permissions_v2.py::effective_v2_on_record',)),
    ('payment_runs', ('scholarship/payments_chain.py::may_read', 'scholarship/payments_chain.py::may_prepare')),
    ('payment_fallback', ('scholarship/payments_chain.py::_fallback_may',)),
    ('platform_sponsors', ('scholarship/surface_gates.py::may_approve_platform_sponsors',)),
    ('credit_approve', ('scholarship/credit_steps.py::may_approve',)),
    ('vircle_id', ('scholarship/surface_gates.py::may_correct_vircle_id',)),
)

#: TD-965 (owner 12 Dec): each power -> the key(s) that GIVE it to somebody else (served on the org admin
#: card, `v2_editor`). The gate reads "Organisation admin powers OR the key" (`effective_v2` adds the
#: `POWER_KEYS_V2` with the powers; the money gates read the old keys beside the helper). `()` = stays with
#: the organisation admin alone: the payment fallback (and inviting an Admin, which is no power here).
#: `test_td965_givable_powers` pins it to `ORG_ADMIN_POWERS`.
POWER_GIVEN_AS = {
    'manage_team': ('team.edit',),
    'pay_bill': ('billing.approve',),
    'approve_requests': ('requests.approve',),
    'payment_runs': ('payments.view', 'payments_prepare'),
    'payment_fallback': (),
    'platform_sponsors': ('sponsors.platform_approve',),
    'credit_approve': ('payments_approve',),
    'vircle_id': ('payments_approve',),
}


def refusal_reason(key):
    """Why the editor may not store the v2 page key `key`: 'never_grantable', 'alias', or None when it
    may (`GRANTABLE_V2`). M3c (A9): 'lead_only' is gone; whether the EDITOR holds the key is asked per
    save (`staff_permissions_admin`, A12 `not_held`)."""
    if key in NEVER_GRANTABLE:
        return 'never_grantable'
    if key in ALIAS_V2 and key not in GRANTABLE_V2 and key not in EDIT_ALIAS_OLD:   # S2, A3: both
        return 'alias'
    return None


def stored_v2(admin):
    """M2b D2: the GRANTABLE v2 page keys stored in `admin.permissions`, in `V2_KEYS` order. A NULL
    (or non-list) value stores none. A key the editor can never store (lead-only, never-grantable, an
    alias, unknown) is ignored, as `staff_permissions.clean` ignores an unknown old key; the hats
    `review` / `qc` are old keys and are read by `resolve`, never here. Says nothing about `is_active`
    (the callers do).

    M3a: an organisation admin's row answers NONE here: their stored v2 keys are read by
    `org_admin_v2` (strictly, NULL = the full set). Since M3c the editor reads them through
    `staff_permissions_admin.stored_page_keys`, which asks that one."""
    stored = getattr(admin, 'permissions', None) if admin is not None else None
    if not isinstance(stored, (list, tuple)) or sp.is_lead_tier(admin):
        return ()
    held = {k for k in stored if isinstance(k, str)}
    return tuple(k for k in GRANTABLE_V2 if k in held)


def v2_order(keys):
    """`keys` in `V2_KEYS` order, as a tuple. Raises on a key v2 does not have."""
    held = set(keys)
    unknown = held - set(V2_KEYS)
    if unknown:
        raise KeyError(f'unknown v2 permission(s) {sorted(unknown)!r}')
    return tuple(k for k in V2_KEYS if k in held)


def with_implied_views(keys):
    """`keys` plus every view an `edit` / `prepare` / `check` / `approve` implies (never the reverse),
    and `students.view` for the `qc` hat (`HAT_IMPLIES`, T5b)."""
    held = set(keys)
    for key in list(held):
        held.update(IMPLIES.get(key, ()))
        held.update(HAT_IMPLIES.get(key, ()))
    return v2_order(held)


def dependency_gaps(keys):
    """``{key: missing}`` for each held key whose ruling-7 dependency is not held. Empty = consistent."""
    held = set(keys)
    return {k: tuple(n for n in needs if n not in held)
            for k, needs in DEPENDS_ON_V2.items() if k in held and not all(n in held for n in needs)}


def through_aliases(old_keys):
    """Today's keys read through `ALIASES`, as a v2 tuple."""
    return v2_order(k for old in old_keys for k in ALIASES[old])


def org_admin_v2(admin):
    """M3a (A1, A2): the v2 page keys an organisation admin's row STORES, in `V2_KEYS` order — read
    strictly (only `ORG_ADMIN_V2` keys count), or all of `ORG_ADMIN_V2` when the row is NULL or not a
    list (fail-safe: an invitation the old image wrote, read as the set migration 0098 writes)."""
    stored = getattr(admin, 'permissions', None)
    if not isinstance(stored, (list, tuple)):
        return ORG_ADMIN_V2
    held = {k for k in stored if isinstance(k, str)}
    # TD-965 A3: an organisation admin set to Spending View only stores `spending.view` (no `spending`).
    return tuple(k for k in (*ORG_ADMIN_V2, SPENDING_VIEW) if k in held)


def org_admin_list(admin, *, review):
    """M3a (A6): the list an organisation admin's row stores after Team -> Reviewers Add (``review``
    True) or Remove (False): their stored list — `ORG_ADMIN_FULL` when NULL or not a list — with `review`
    put first or taken out, and every other entry KEPT as it stands, in its order."""
    stored = getattr(admin, 'permissions', None)
    base = list(stored) if isinstance(stored, (list, tuple)) else list(ORG_ADMIN_FULL)
    rest = [k for k in base if k != sp.LEAD_MAY_ADD]
    return [sp.LEAD_MAY_ADD, *rest] if review else rest


def effective_v2(admin):
    """The v2 keys `admin` EFFECTIVELY holds: their resolved old keys through `ALIASES`, what their T1
    table opens (`TABLE_GRANTS`) and, since M2b, their STORED v2 keys (`stored_v2`). The role label
    grants nothing by itself any more (M2b D5; migration 0097 stored what it gave).

      super            -> every v2 key (as `resolve` answers every old key)
      inactive row     -> nothing (sign-in refuses it: `views_admin.get_admin` reads `is_active=True`)
      org_admin        -> M3a (A2, A3): as a team member — `resolve` through `ALIASES`, the Admins
                          table (their seat is by role, A4) and their stored v2 keys (`org_admin_v2`)
                          — plus, through Organisation admin powers (S2 / M4a, `holds_org_admin_powers`),
                          the key itself, `LEAD_BY_ROLE_V2` (O15) and `payments.view` (Payments opens;
                          the run's steps read the old keys and the helper, `payments_chain`)
      team member      -> as above
      anyone else      -> nothing (a referral partner, a source user, a mentor login)
      not a member     -> nothing (S6b A2: never signed in, or archived: `sp.may_hold_roles`)

    ⚠ A GATE SINCE T5c (P1): `staff_tables.opens` reads it for the page doors. So it must NEVER ask a
    door (`staff_tables.may_*`) — it reads the tables and keys those doors were built from. It does NOT
    drop a key whose ruling-7 dependency is missing (`dependency_gaps` reports that; T5d decides)."""
    if admin is None:
        return ()
    if admin.is_super:
        return V2_KEYS
    return effective_v2_on_record(admin) if sp.may_hold_roles(admin) else ()


def effective_v2_on_record(admin):
    """THE RECORD, never a door (S6b A2, as `sp.on_record` is to `resolve`): the v2 keys `effective_v2`
    answers, computed here alone, before the member gate, whatever the row's sign-in. For readers that
    SHOW a target's switches (the Permissions tab's ``held``), so an invitee's stored set shows as stored
    and a save never wipes it. What anyone may DO or SEE is `effective_v2`."""
    if admin is None:
        return ()
    if admin.is_super:
        return V2_KEYS
    if not getattr(admin, 'is_active', True):
        return ()
    lead = sp.is_lead_tier(admin)
    if not lead and sp.label_of(admin.role) not in sp.TEAM_ROLES:   # S6c: a leftover retired label
        return ()
    held = set(through_aliases(sp.on_record(admin)))
    if staff_tables.in_admins(admin):     # the one table that grants page keys (no mentor query)
        held.update(TABLE_GRANTS[staff_tables.ADMINS])
    if lead:
        held.update(org_admin_v2(admin))
        if sp.org_admin_powers_on_record(admin):
            held.update((ORG_ADMIN_KEY, *LEAD_BY_ROLE_V2, PAYMENTS_VIEW))
    else:
        held.update(stored_v2(admin))
    return with_implied_views(held)
