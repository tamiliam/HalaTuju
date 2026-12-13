"""Team tables T1 (2026-11-03): the TABLES a person sits in — Admins, Reviewers, Mentors — and the ONE
page gate that reads them.

Roadmap `docs/plans/2026-11-01-team-tables-roadmap.md` (APPROVED 2026-11-01). The owner: *"A person could
wear all three hats, or just one, or two. Once they wear a particular hat, they should sit in that table.
And each table has its own set of permissions."*

⚠ S6b (ACCESS-BY-SWITCHES, owner 6 Dec: Invite > Sign-in > Membership > Role): THE ADMINS AND REVIEWERS
TABLES ARE STORED MEMBERSHIP. `in_admins` / `in_reviewers` read the open `TeamRoleMembership` rows
(`staff_membership.roles_of`), never a label and never a switch: holding an Admin key no longer seats
anyone (owner Q8), and a Reviewer with every switch off stays a Reviewer until removed (owner Q5). An
invitee (never signed in) holds no row, so sits in no table. Only a super and the lead tier (still the
label until S6c) sit at Admins without a row. Mentors stays the mentor record (`mentors_now`).

THE PRE-S6b DERIVATION, kept for history (the D1 seed's oracle is `staff_membership.derived_roles`):
  Admins    — the lead tier (`org_admin`) or a super; or a TEAM member holding an ADMIN KEY
              (`ADMIN_KEYS`) or, since M2b, a stored v2 page key (`staff_permissions_v2.stored_v2`;
              the labels `admin` / `finance` no longer seat anyone by themselves — migration 0097
              stored what they gave). ⚠ `see_all` held ALONGSIDE `qc` is what
              `qc` itself brings (`staff_permissions.IMPLIES`, T5b; a dependency before), not an admin
              hat: the QC preset holds `see_all` + `qc`, a saved `['qc']` reads the same, and both are
              Reviewers (owner ruling 8: "a QC person is a Reviewer with qc").
  Reviewers — the preset labels `reviewer` / `qc`; or a TEAM member holding `review` or `qc`. The lead
              tier holds `qc` but is NOT a Reviewer by it (owner 2026-10-19); since T2 an organisation
              admin sits here once Team -> Reviewers -> Add gave them `review`
              (`staff_permissions.lead_reviews`, owner ruling 5).
  Mentors   — `mentors_now` (7d), unchanged.
  Nobody else: a referral `partner`, a `source_partner`, a sponsor, a revoked (inactive) row and an
  unknown role sit in NO table.

Team tables T5c (P1): the page gate is `opens(admin, *v2_keys)` — v2 page keys, read through
`staff_permissions_v2.effective_v2`. The T1 `admits` (role list, widened by an admin key) is gone; the
v2 set is DERIVED from the same tables and labels, so no access moved (`test_team_tables_t5c_doors`).
T5c P4a: every door asks `opens_door(admin, '<door>')`, its keys in `DOOR_KEYS`; `page_keys` is what
`admin/role/` serves for the menu.

⚠ THIS IS A LEAF, like `staff_permissions`: it imports nothing from `apps.scholarship`.
"""
from . import staff_permissions as sp

ADMINS = 'admins'
REVIEWERS = 'reviewers'
MENTORS = 'mentors'
#: In the order the Team page will show them (owner ruling 1).
TABLES = (ADMINS, REVIEWERS, MENTORS)

#: The keys that put a TEAM member at the Admins table (owner ruling 2). `manage_team` is lead-tier only
#: (`LEAD_TIER_ONLY`) and never resolves for a team member; it is named for completeness.
ADMIN_KEYS = ('see_all', 'scholars', 'spending', 'payments_prepare', 'payments_check', 'payments_approve',
              'award_withdraw_request', 'award_withdraw_approve', 'manage_team')   # A1.13b: + the two seats;
# S1 (2026-11-09): + `scholars`
#: The keys that put a TEAM member at the Reviewers table.
REVIEWER_KEYS = ('review', 'qc')
BARE_ROLE = 'member'   # S6b: an invitee's account (`invite_account`); `models_staff.MEMBER_ROLE`


def _team_member(admin):
    """A live team member: an active row whose role is a team preset (never a super, never the lead)."""
    return (admin is not None and getattr(admin, 'is_active', True) and not admin.is_super
            and sp.label_of(admin.role) in sp.TEAM_ROLES)   # S6c: a leftover retired label reads as its successor


#: Public name for the kind-of-account read (the Overview's personal pages are a team member's, TD-621).
team_member = _team_member


def admin_keys(admin):
    """The ADMIN keys a team member holds ON RECORD (S6b A2: `sp.on_record`, the chips and the D1 seed; a door
    adds `has_perm`), `see_all` dropped when `qc` is held (it is what `qc` brings, T5b
    `staff_permissions.IMPLIES` — so a `qc` holder can never hold it as an admin hat)."""
    held = set(sp.on_record(admin))
    if 'qc' in held:
        held.discard('see_all')
    return tuple(k for k in ADMIN_KEYS if k in held)


def _holds(admin, role):
    from . import staff_membership       # a leaf pair: it imports this module at load time
    return role in staff_membership.roles_of(admin)


def seed_admin(admin):
    """The PRE-S6b Admins rule (a team member holding an admin key or a stored v2 page key), kept ONLY for
    `staff_membership`'s D1 seed and test oracle (`_derived_admin`). No reader asks it (owner Q8)."""
    from . import staff_permissions_v2 as v2
    return _team_member(admin) and (bool(admin_keys(admin)) or bool(v2.stored_v2(admin)))


def in_admins(admin):
    """S6b: a super; the organisation admin BY ROLE (M3a A4: their seat is the lead tier, still read off
    the label until S6c) once a MEMBER (S6b review R4: `sp.may_hold_roles`, the row in hand — a never-signed-in
    org_admin invitee sits nowhere); else an open `admin` membership row — a JOIN, never a key (owner Q8)."""
    if admin is None or not getattr(admin, 'is_active', True):
        return False
    if admin.is_super:
        return True
    if sp.is_lead_tier(admin):
        return sp.may_hold_roles(admin)
    return _holds(admin, 'admin')


def in_reviewers(admin):
    """S6b: an open `reviewer` membership row (an organisation admin added to Reviewers holds one too, T2
    ruling 5). Never a label, never a switch: with every switch off they stay (owner Q5). Never a super."""
    if admin is None or not getattr(admin, 'is_active', True) or admin.is_super:
        return False
    return _holds(admin, 'reviewer')


def in_mentors(admin):
    return admin is not None and bool(admin.mentors_now)


def tables(admin):
    """The tables `admin` sits in, as a tuple in `TABLES` order (served by `admin/role/` as `tables`)."""
    return tuple(t for t, rule in ((ADMINS, in_admins), (REVIEWERS, in_reviewers), (MENTORS, in_mentors))
                 if rule(admin))


def seated(admin):
    """``admin`` as their groups read: a SUSPENDED row read as if active, so its groups are the ones a
    Restore gives back (M1a, `staff_list._groups`; M2c R3: a Remove of a suspended person). Never saved."""
    if admin is None or admin.is_active:
        return admin
    import copy
    back = copy.copy(admin)
    back.is_active = True
    return back


def groups_to_leave(admin):
    """Sprint M2c (owner R2): the groups ``admin`` must be removed from before a Delete — `seated`'s groups,
    Mentors included, less a seat their role cannot be removed from (the organisation admin's own seat at
    Admins, held by role since M3a A4), so an organisation admin stays deletable as before. Empty = "No group". Someone who never signed
    in has none to leave: they live on Invitations (owner O1), a Remove refuses them `not_arrived`, and the
    narrow "never started" Delete stays theirs."""
    if admin.first_seen_at is None:
        return []
    lead = sp.is_lead_tier(admin)
    return [t for t in tables(seated(admin)) if not (lead and t == ADMINS)]


def opens(admin, *keys):
    """THE PAGE GATE since Team tables T5c (P1): does `admin` hold EVERY v2 page key in `keys`
    (`staff_permissions_v2.effective_v2`, which reads the stored keys through the aliases, the Admins
    table and, since M2b, the stored v2 page keys)? A super holds every key. An inactive row holds none (the
    sign-in already refuses it: `views_admin.get_admin` reads `is_active=True`). The org fence stays the
    caller's (`_org_scoped` / `_org_allows`), untouched.

    ⚠ An unknown key RAISES (`v2_order`): a misspelt door must fail loudly, never stay shut quietly.
    Each door names its OWN page key (decisions.md "Team tables T5c", the door -> key table); the
    parity test `test_team_tables_t5c_doors` proves every door answers what its T1 role rule answered."""
    # Imported here, not at the top: `staff_permissions_v2` imports this module (a leaf pair, no cycle
    # at import time). Neither imports anything from `apps.scholarship`.
    from . import staff_permissions_v2 as v2
    wanted = v2.v2_order(keys)
    if admin is None or not wanted:
        return False
    held = set(v2.effective_v2(admin))
    return all(k in held for k in wanted)


# ── T5c P4a: every converted door's keys, in ONE table. ───────────────────────────────────────────────
#: door name -> the v2 keys it asks (every one held), in `V2_KEYS` order. EVERY door calls
#: `opens_door(admin, '<door>')` — no door names its keys inline — so this dict is the whole door ->
#: key table (decisions.md "Team tables T5c") and the web's drift test reads it alone. `org_read` /
#: `admin_work` are the two union sets (`may_read_org`, `may_do_admin_work`); the v2 module's
#: `ORG_READ_V2` / `ADMIN_WORK_V2` (and so `TABLE_GRANTS` / `ADMIN_PRESET_V2`) are read FROM here.
#: Keys are checked against the catalogue by `test_permission_catalogue_v2` (this leaf cannot import v2
#: at load time: v2 imports it).
DOOR_KEYS = {
    'org_read':       ('invitations.view', 'team.view', 'sponsors.view'),
    'admin_work':     ('team.view', 'sources.view', 'sources.edit', 'sponsors.view', 'sponsors.edit',
                       'announcements.view', 'announcements.edit', 'surveys.view', 'surveys.edit',
                       'development.view', 'development.edit', 'mentoring.view', 'mentoring.edit'),
    'sponsors_read':  ('sponsors.view',),                       # surface_gates.may_read_sponsors
    # TD-965 review round 1 (owner 13 Dec 2026: Team View alone opens the Team page's six tabs): Team View only
    # (was + `invitations.view`; live count: every team.view holder held it). The Invitations page keeps both.
    'team_read':      ('team.view',),                           # surface_gates.may_read_team
    'invitations_page': ('invitations.view', 'team.view'),      # surface_gates.may_read_invitations
    'announcements':  ('announcements.edit',),                  # announcements.may_post
    'surveys':        ('surveys.edit',),                        # surveys.may_make
    'development':    ('development.edit',),                    # development.may_make
    'mentoring':      ('mentoring.edit',),                      # mentoring.may_act (so may_assign)
    'invitations':    ('invitations.edit',),                    # mentor_invite / source_invite.may_invite; invitation wording (TD-966)
    'invitations_read': ('invitations.view',),                  # the invitation wording's read (TD-966)
    'sponsor_terms':  ('sponsors.edit',),                       # _SponsorTermsBase.may_author
    'sponsor_emails': ('sponsors.edit',),                       # _SponsorEmailsBase.may_open
    'sources':        ('sources.edit',),                        # _SourcesBase.may_open (P2)
    'credits_read':   ('sponsors.view',),                       # _CreditsBase.may_read (P2)
    # ── A1.10a (TD-497, RD-03): the last union-door callers, each on its own keys, same holders. ──
    # TD-965 review round 1 (owner 13 Dec 2026): Team View alone (was + `mentoring.view`; live count: nobody widens).
    'team_roster':    ('team.view',),                           # admin/admins/ and admin/staff/ (Team page reads)
    # TD-965 B2 (owner 13 Dec 2026, the page rule): the Mentors list lives on the Team page, so it reads on Team
    # View (was `mentoring.view`; live count: nobody newly sees it). Mentoring itself is one switch under Scholars.
    'mentors_read':   ('team.view',),                           # mentor_invite.may_read (the Mentors list)
    'credits_write':  ('sponsors.edit',),                       # _CreditsBase record / cancel (money)
    'credits_sign':   ('sponsors.view',),                       # _CreditsBase sign; the step is the service's
    # ── A1.10a (TD-498): each page's READ on its `.view`; its writes stay on the `.edit` door above. ──
    'announcements_read': ('announcements.view',),              # announcements.may_read_announcements
    'surveys_read':       ('surveys.view',),                    # surveys.may_read_surveys
    'development_read':   ('development.view',),                # development.may_read_development
    'mentoring_read':     ('mentoring.view',),                  # mentoring.may_read_mentoring (the scholar tab's read)
    'sources_read':       ('sources.view',),                    # _SourcesBase GET; Team -> Admin emails
    # ── M3b (A11): the organisation admin's page powers, each on its own key (surface_gates). ──
    'settings':           ('settings.edit',),                   # settings, theme, Overview layout (G3)
    'programme_settings': ('programmes.edit',),                 # a gift's settings (G4)
    'assign':             ('students.edit',),                   # give a case to a reviewer, never yourself (G5)
    'students_write':     ('students.edit',),                   # nudge, parent call, guardian, notes (G5)
    'decide':             ('students.approve',),                # turn down a shortlisted applicant (TD-921: reject only)
    'manage_applications': ('students.manage',),                # close before / after award, reopen (TD-921)
    'sponsor_vet':        ('sponsors.approve',),                # vet, accept into a gift, publish terms (G6)
    # TD-965: the platform half of vetting (a sponsor account, the sponsor terms; `may_approve_platform_sponsors`),
    # beside Organisation admin powers, which bring the key (`effective_v2`).
    'sponsors_platform':  ('sponsors.platform_approve',),
    'billing_read':       ('billing.view',),                    # usage, build hours, invoices (G7)
    # TD-965 (owner 12 Dec): paying the bill is its own switch, "Pay the HalaTuju bill" (was `billing.edit`,
    # which is now the page's general Change and opens nothing yet). Same holders: both came with the powers.
    'billing_write':      ('billing.approve',),                 # declare a payment (pay the bill; O15, NAVKEYS)
    # TD-965 A2 (owner 12 Dec: Change = the page's general changes; approvals are extra switches): writing
    # where the bill goes (`AdminOrgBillingDetailsView.post`) is the page's Change, not paying the bill.
    'billing_details':    ('billing.edit',),
    'requests_read':      ('requests.view',),                   # the Requests area's reads (G8)
    'requests_write':     ('requests.edit',),                   # raise, answer, defer, modify, comment (G8)
    'requests_decide':    ('requests.approve',),                # approve / decline a quote (G8, O15)
    'contracts_read':     ('contracts.view',),                  # contract templates, GET (G9)
    'contracts_write':    ('contracts.edit',),                  # contract templates, writes (G9)
    # ── S4 (owner Q3): "Manage scholar files", every write on a scholar's file and every letter
    # (`views_admin.base.may_write_file`; was M3c's `senior_letters`, the senior letters only). ──
    'scholar_files':      ('scholars.approve',),
    'scholars_read':      ('scholars.view',),                   # View scholars (implied by Manage)
    # ── S2 / M4a: Payments (the View switch, or Organisation admin powers; `payments_chain.may_read`). ──
    'payments_read':      ('payments.view',),
    # ── S3 / M4b: the credit's CHECK seat (Payments Approve means it), and the TD-498 remainder (owner
    # Q-D, 23 Nov): sponsor terms and sponsor emails READ on `sponsors.view`; writing stays above. ──
    'credits_check':       ('sponsors.check',),                 # credit_steps.holds_checker_seat
    'sponsor_terms_read':  ('sponsors.view',),                  # _SponsorTermsBase GETs
    'sponsor_emails_read': ('sponsors.view',),                  # AdminSponsorEmailsView.get
    # ── TD-965 A2 (owner 12 Dec): the Team page's View and Change. `team_edit` is every Team action
    # (`may_manage_team`, beside Organisation admin powers); `team_view` its reads (Team -> Emails). ──
    'team_view':           ('team.view',),
    'team_edit':           ('team.edit',),
    # ── TD-965 A3 (owner 12 Dec: every page is No access / View / View and change, each action on its own
    # page's key): the Settings pages' reads, and the Spending page split (GETs / writes). ──
    'settings_read':       ('settings.view',),                  # Organisation Settings GETs (Change implies it)
    'programme_settings_read': ('programmes.view',),            # Programme Settings GETs (Change implies it)
    'spending_read':       ('spending.view',),                  # the Spending page and its flag log, GET
    'spending_write':      ('spending.edit',),                  # correct a category, flag / note / clear a shop
}


def opens_door(admin, door):
    """`opens(admin, *DOOR_KEYS[door])`. ⚠ An unknown door name RAISES (KeyError), never stays shut."""
    return opens(admin, *DOOR_KEYS[door])


def may_manage_team(admin):
    """TD-965 A2: THE TEAM PAGE'S CHANGE, ONE HOME: Organisation admin powers (`manage_team`, `resolve`; a
    super holds every key) OR the `team_edit` door (`team.edit`, givable since A1). The same-organisation
    fence stays each caller's (`staff_fence`); a holder WITHOUT the powers is capped by `team_edit_only`."""
    return bool(admin is not None and (admin.has_perm('manage_team') or opens_door(admin, 'team_edit')))


def team_edit_only(admin):
    """TD-965 A2: may manage the team through `team.edit` ALONE (no super, no Organisation admin powers).
    Such a caller acts under the ceiling (`staff_permissions_admin.not_held`: gives only what they hold),
    never on themselves (`staff_fence`), never on an organisation admin or a super."""
    return bool(admin is not None and not admin.is_super and not admin.has_perm('manage_team')
                and opens_door(admin, 'team_edit'))


def old_keys_open(keys, door):
    """Would the OLD keys `keys` alone (an editor's before / after list, read as `clean` reads a stored
    list) open `door` through `ALIASES`? For a reader that compares two lists, so it never names the key
    that means a door (S3: the credit check, `credit_steps.opens_check`)."""
    from . import staff_permissions_v2 as v2
    held = set(v2.with_implied_views(v2.through_aliases(sp.clean(keys))))
    return all(k in held for k in DOOR_KEYS[door])


def page_keys(admin):
    """The v2 keys the menu reads (`admin/role/` serves them as `page_keys`): `effective_v2(admin)` in
    `V2_KEYS` order — the very set `opens` asks, so a menu entry shows exactly when its door opens. Each
    `.edit` / `.check` / ... comes with its page's `.view` (`effective_v2` adds the implied views). None
    or an inactive row -> () (sign-in refuses an inactive row; a menu must not list a key for one)."""
    from . import staff_permissions_v2 as v2
    if admin is None or not getattr(admin, 'is_active', True):
        return ()
    return tuple(v2.effective_v2(admin))


# ── The two UNION gates (T1), now read from v2 keys (T5c P1). ─────────────────────────────────────────
# Each opens only for someone holding EVERY key of its page set — today exactly the people the T1 role
# rule opened (org_admin / admin / finance or the Admins table by a key; org_admin / admin).
# ⚠ A1.10a (TD-497, RD-03): NO production door calls these two any more — every door asks its own
# `opens_door(admin, '<door>')`. They stay as named sets for tests and the v2 module's
# `ORG_READ_V2` / `ADMIN_WORK_V2`; `test_permission_catalogue_v2` FAILS if app code calls either again.
# ⚠ All-of, never any-of: holding ONE page key must never open a union of pages.


def may_read_org(admin):
    """The organisation READ pages (Organisation, Invitations, People, Sponsors + credits ledger):
    `DOOR_KEYS['org_read']` (= `staff_permissions_v2.ORG_READ_V2`), every one held."""
    return opens_door(admin, 'org_read')


def may_do_admin_work(admin):
    """The organisation WORK pages, never finance: `DOOR_KEYS['admin_work']` (= `ADMIN_WORK_V2`)."""
    return opens_door(admin, 'admin_work')


# ── Team tables T2: what an invitation STARTS a person at (owner ruling 4). ──────────────────────────
#: "No View-only admin and no separate Finance label: one Admin; a new admin starts at the absolute
#: minimum" — an invited Admin holds exactly `see_all` (Applications) and, since S1 (2026-11-09),
#: `scholars` (the Scholars page no longer rides on `see_all`); payment keys are ticked afterwards on
#: Team. Every other role starts at its preset (NULL). An OLD pending invitation is untouched: its row was written
#: when it was sent, so it accepts onto today's preset.
#: M2b: an invited (or restored) Admin ALSO starts with `ADMIN_PRESET_V2` — the pages the `admin` label
#: opened by itself before M2b (`invite_permissions`).
INVITE_START = {'admin': ('see_all', 'scholars')}


def joins_at_sign_in(role):
    """S6b (owner, 6 Dec: Invite > Sign-in > Membership > Role): True for a TEAM role (`admin`,
    `reviewer`; S6c: an old open invitation's retired label too, read as its successor) or the lead tier, the roles an invitation only INTENDS. Their account is
    written BARE (`invite_account`) and the role is joined at the first sign-in
    (`staff_membership.join_invited`). A mentor or source invite is the account KIND: unchanged."""
    return role == sp.LEAD_ROLE or sp.label_of(role) in sp.TEAM_ROLES


def invite_account(role):
    """S6b: ``(role, permissions)`` an invited (or re-invited, or restored) account row is written with.
    An invitee is NOT a member, so a team role's account is BARE: ``('member', [])``, no role and no
    key; the intended role lives only on the `Invitation`. Any other kind keeps its own role."""
    if joins_at_sign_in(role):
        return BARE_ROLE, []
    return role, invite_permissions(role)


def invite_permissions(role):
    """The `permissions` value a NEW invitation's row is written with: a list (S6a: a team role's preset
    too, never NULL), or None for a row that is not a team role (it holds no key).

    M3c (D3): a new organisation admin starts with the full set (`ORG_ADMIN_SET`, what migrations 0098
    and 0099 store), never NULL; S2 / M4a: plus Organisation admin powers (`ORG_ADMIN_FULL`, as 0100)."""
    from . import staff_permissions_v2 as v2
    if role == sp.LEAD_ROLE:
        return list(v2.ORG_ADMIN_FULL)
    start = INVITE_START.get(role)
    if start is None:
        return list(sp.preset_for(role)) if role in sp.TEAM_ROLES else None
    return [*start, *v2.ADMIN_PRESET_V2] if role == 'admin' else list(start)


def join_permissions(invited):
    """The `permissions` a bare invitee is written with at the first sign-in (`staff_membership.join_invited`),
    for the role their invitation names. S6c (review round 1, F2; owner Q7): an old open invitation carrying a
    RETIRED label (`staff_permissions.LEGACY_LABELS`) joins under its successor WITH THAT LABEL'S OWN STARTING
    KEYS (`LEGACY_PRESETS` plus `LEGACY_V2_PRESETS`), never the successor's: what S6b gave a finance or qc
    invitee on arrival, so the retirement changes no one's access. Any other role: `invite_permissions`."""
    if invited in sp.LEGACY_PRESETS:
        from . import staff_permissions_v2 as v2
        return [*sp.LEGACY_PRESETS[invited], *v2.LEGACY_V2_PRESETS.get(invited, ())]
    return invite_permissions(invited)
