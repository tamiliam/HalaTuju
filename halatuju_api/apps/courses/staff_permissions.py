"""Staff permissions: the catalogue, the presets, and the one door every read goes through.

Request #39 (owner, 2026-10-19): *"Can we change all to admin and control only access permission?
So, a reviewer is someone with review permission. A QC likewise is an admin with QC permission."*
The roadmap is `docs/plans/2026-10-19-staff-permissions-roadmap.md`; read it before changing this.

THE MODEL
- **Team members** (`admin`, `finance`, `qc`, `reviewer`) hold a SET of permission keys. `role` stays on
  the row as the PRESET LABEL (where they sit on People, which letter they were sent, which Guide
  chapter they open). `PartnerAdmin.permissions` NULL means "the preset of `role`", which is every
  person alive today and every future invitee — there is NO BACKFILL, on purpose (the 0123 lesson;
  the owner's own NULL-means-default pattern for `PartnerAdmin.programme`).
- **The organisation lead** (`org_admin`): since sprint M3a (decisions.md "M3a") their keys are STORED
  like everybody's (`ORG_ADMIN_KEYS`, written by migration 0098), read strictly, plus `manage_team` BY
  ROLE (`LEAD_BY_ROLE`, owner O15). A NULL row reads as `ORG_ADMIN_KEYS` (fail-safe). Nobody edits
  them yet (M3c).
- **Platform roles** sit outside: a `super` passes every key (as `has_role` passes every role); a
  referral `partner` holds nothing.

⚠ THE PRESETS REPRODUCE TODAY, EXCEPT THE PAYMENT CHAIN. `apps/courses/tests/test_permission_presets.py`
(the golden table) proves it gate by gate. Sprint 1 converted no gate and kept the old payment chain
(`finance` = the CHECK, `org_admin` = the APPROVAL). **Sprint 2 (owner ruling, 2026-10-19, option A:
"I would like the role to be able to approve payment — the work that Sampel does today") changed
exactly two rows here:** `finance` now holds `payments_approve`, and the lead tier no longer does —
the organisation admin approves a run only under the per-run FALLBACK, when nobody else can
(`apps/scholarship/payments_chain.py`). No preset holds `payments_check`: the middle check is dormant
until somebody is given it. The payment gates read these keys since Sprint 2; the student-file,
quality-check, assignment and Spending gates (Appendix A groups A-D) since Sprint 3.

⚠ THIS IS A LEAF. It imports nothing from `apps.scholarship` (the `courses → scholarship` ratchet is
at 17), and nothing from `models*` at import time — `PartnerAdmin.has_perm` lives on the model and
delegates here, so scholarship callers write `admin.has_perm('qc')` with no new import statement.
"""

#: The eleven keys, in the order the screen will group them (Students, then Money, then the team).
CATALOGUE = (
    'review',            # can be ASSIGNED cases; works on the cases assigned to them (files included)
    'see_all',           # "Applications": reads every APPLICATION in the organisation (no writes unless
                         # assigned). Sprint S1 (2026-11-09): no longer the Scholars door.
    # Sprint S1 (owner, 2026-11-09): reads every SCHOLAR's file in the organisation — the Scholars list,
    # every per-scholar endpoint and tab — and writes on it (result review, letters, activity notes).
    # In the admin preset and the lead tier; NOT in the reviewer or qc preset; nothing implies it.
    'scholars',
    'qc',                # the QC gate + working on any case in the organisation; IMPLIES `see_all` (T5b)
    'spending',          # the Spending page: named students' spending, flags, categories
    'payments_prepare',  # create / edit / cancel runs; signs as MAKER
    'payments_check',    # the optional middle signature (armed while an active member holds it)
    'payments_approve',  # the final signature, which completes the run and releases the money
    # A1.13b (owner ruling 2026-11-08): withdrawing an award is MAKER and CHECKER. NO preset holds either
    # key; the lead tier holds only the approve seat (`award_withdrawal_chain`). Never a super.
    'award_withdraw_request',  # asks for an award to be withdrawn, with an explanation (the MAKER)
    'award_withdraw_approve',  # approves or refuses somebody else's request (the CHECKER)
    'manage_team',       # invite / resend / revoke / restore / delete / change role (lead tier only)
)

#: A key that BRINGS another key with it (Team tables T5b, owner 2026-11-03: "QC implicitly sees ALL
#: students — QC self-sufficient, no `see_all` dependency"). A stored list naming `qc` is read WITH
#: `see_all` (`clean`), so `qc` alone reads exactly what `see_all + qc` reads: every `has_perm('see_all')`
#: reader, `_b40_scope`, the R1 assignment override and the web menus (which read the resolved list off
#: `admin/role/`) open by construction, with no reader to miss. Until T5b this was `DEPENDS_ON` — a stored
#: `qc` without `see_all` was DROPPED (read fail-closed) and the editor refused it (`qc_needs_see_all`).
#: ⚠ IT NEVER SEATS ANYBODY AT ADMINS: `staff_tables.admin_keys` still drops a `see_all` held beside `qc`.
#: ⚠ The QC gate's separation of duties is NOT here: `apps/scholarship/qc_separation.py`.
IMPLIES = {'qc': ('see_all',)}


def with_implied(keys):
    """`keys` plus every key they imply (`IMPLIES`), as a set. Never removes a key."""
    held = set(keys)
    for key, brings in IMPLIES.items():
        if key in held:
            held.update(brings)
    return held

#: Keys that are never granted to a team member in #39 (owner question 3: "Manage team" stays an
#: org-admin power). A stored list naming one is read without it.
LEAD_TIER_ONLY = frozenset({'manage_team'})

#: The roles that are team members — whose `permissions` may be edited. S6c (TD-663): `finance` and `qc`
#: are retired; a money checker or approver is an Admin with the Payments switches, a QC person a Reviewer
#: with "Quality check".
TEAM_ROLES = ('admin', 'reviewer')

#: S6c: a row still carrying a RETIRED label (before the D3 data step relabels it, `retire_legacy_labels`)
#: is read as the role it became: its STORED keys, never more (a NULL list reads nothing, `on_record`), so
#: deploying before D3 is never a lock-out and never a gain. The ONE home of the two old spellings.
LEGACY_LABELS = {'finance': 'admin', 'qc': 'reviewer'}
#: What a leftover row with NO stored list (NULL) held by its retired label, frozen: read as held, so the
#: window before D3 neither gains nor loses a key. Production held none (S6 brief, count 5); D3 refuses one.
LEGACY_PRESETS = {'finance': ('payments_approve',), 'qc': ('see_all', 'qc')}


def label_of(role):
    """The team role ``role`` is read as: a retired label's successor (`LEGACY_LABELS`), else itself."""
    return LEGACY_LABELS.get(role, role)


#: Each team role's preset: exactly what that role can do TODAY (proven by the golden table).
PRESETS = {
    'reviewer': ('review',),
    'admin': ('see_all', 'scholars', 'spending', 'payments_prepare'),   # S1: + scholars
}

#: The organisation lead's bundle: what an organisation admin held before M3a, and what `preset_for`
#: answers for the role (the "preset" the person page serves). Since M3a it is no longer read as a
#: fixed tier: it is `ORG_ADMIN_KEYS` (stored) plus `LEAD_BY_ROLE` (by role). Its other lead powers
#: (configuration, gifts, contracts, sponsors' acceptance, assigning cases, billing, requests, the
#: parent's contact, creating / editing / cancelling runs without signing as maker, and approving a
#: run under the FALLBACK when nobody else can) are stored v2 keys since M3a
#: (`staff_permissions_v2.ORG_ADMIN_V2`); until M3b their gates still read `role == 'org_admin'`
#: (`is_lead_tier`).
LEAD_ROLE = 'org_admin'
LEAD_TIER = ('see_all', 'scholars', 'qc', 'spending', 'award_withdraw_approve', 'manage_team')   # Sprint 2:
# payments_approve removed; A1.13b: the withdrawal CHECKER seat added (the org admin approves, never
# requests); S1: `scholars` added

#: Sprint M3a (A2, owner O15): the old key an organisation admin holds BY ROLE — never stored, never
#: assignable (`LEAD_TIER_ONLY`). `staff_permissions_v2.LEAD_BY_ROLE_V2` holds the other two of the three.
LEAD_BY_ROLE = ('manage_team',)

#: Sprint M3a (A1): the old keys an organisation admin's row STORES (migration 0098) — `LEAD_TIER` less
#: what the role gives (`LEAD_BY_ROLE`). Their v2 part is `staff_permissions_v2.ORG_ADMIN_V2`; both
#: together are `staff_permissions_v2.ORG_ADMIN_SET`.
ORG_ADMIN_KEYS = tuple(k for k in LEAD_TIER if k not in LEAD_BY_ROLE)

#: Team tables T2 (owner ruling 5, lead ruling 2026-11-03): the ONE key an organisation admin may hold
#: beyond their bundle — `review`, so they sit at the Reviewers table and can be assigned cases. It is
#: stored in the row's `permissions` column and ONLY Team -> Reviewers -> Add / Remove writes it
#: (`apps/scholarship/staff_tables_admin.py`). M3a (A6): that writer adds or removes `review` alone and
#: keeps the rest of the stored list; the generic permission editor still refuses the lead (M3c).
LEAD_MAY_ADD = 'review'


def lead_reviews(admin):
    """Has this ORGANISATION ADMIN joined the Reviewers table (`permissions` names `review`)?"""
    if admin is None or admin.is_super or admin.role != LEAD_ROLE:
        return False
    stored = getattr(admin, 'permissions', None)
    return isinstance(stored, (list, tuple)) and LEAD_MAY_ADD in stored


def _ordered(keys):
    """`keys` in catalogue order, as a tuple. One spelling of a set for every reader."""
    held = set(keys)
    return tuple(k for k in CATALOGUE if k in held)


def clean(keys):
    """A stored list read FAIL-CLOSED: unknown keys, lead-tier-only keys and duplicates are dropped.
    Returns a tuple in catalogue order.

    ⚠ The ONE key it adds is an implied one (`IMPLIES`, T5b): `qc` brings `see_all`. Before T5b a
    list naming `qc` without `see_all` lost `qc`; it now reads as `see_all + qc`, the QC preset."""
    if not isinstance(keys, (list, tuple)):
        return ()
    held = {k for k in keys if isinstance(k, str) and k in CATALOGUE and k not in LEAD_TIER_ONLY}
    return _ordered(with_implied(held))


def preset_for(role):
    """The preset of a role, a tuple in catalogue order. `org_admin` answers the lead tier; a
    platform or unknown role answers nothing."""
    if role == LEAD_ROLE:
        return _ordered(LEAD_TIER)
    return _ordered(PRESETS.get(role, ()))


def is_lead_tier(admin):
    """The organisation lead (never a super, who is platform-level): a person holding an OPEN Organisation
    admin membership (S6c, TD-632: the stored `TeamRoleMembership` row, never the label). Costs no query on a
    row read through `staff_membership.annotate` / `prefetch` (the request's own admin is), else one."""
    if admin is None or admin.is_super:
        return False
    from . import staff_membership      # the leaf imports this module: read lazily, no cycle
    return staff_membership.ORG_ADMIN in staff_membership.roles_of(admin)


#: Sprint S2 / M4a (owner Q1, 19 Nov): "Organisation admin powers", ONE key stored on every org admin row
#: (migration 0100) and set only by a super. Its powers: `staff_permissions_v2.ORG_ADMIN_POWERS`.
ORG_ADMIN_KEY = 'organisation.admin'


def holds_org_admin_powers(admin):
    """THE ONE DOOR of `ORG_ADMIN_KEY`: `org_admin_powers_on_record`, for a MEMBER only (S6b A2: an invitee
    who never signed in, or an archived row, holds no key, `may_hold_roles`)."""
    return may_hold_roles(admin) and org_admin_powers_on_record(admin)


def org_admin_powers_on_record(admin):
    """THE ONE READER of `ORG_ADMIN_KEY` on the row, never a door (the record: the editor's switch, a save
    that keeps it, `on_record`): a non-super org admin whose stored list holds it, or whose row is NULL /
    not a list (fail-safe, as `org_admin_v2`: a role change writes NULL). Any other row: False, even one
    that somehow stores the key."""
    if not is_lead_tier(admin):
        return False
    stored = getattr(admin, 'permissions', None)
    return not isinstance(stored, (list, tuple)) or ORG_ADMIN_KEY in stored


#: S6d (owner Q6, 6 Dec; TD-919; part 3b, owner 10 Dec): the Mentor role's ONE switch, "Mentor assigned students",
#: the reviewer's "Review assigned students" (`review`) for a mentor. It acts only ON TOP OF the mentor record and a
#: current assignment: holding the key never grants anything by itself. Switched OFF, everything the mentor does
#: with assigned scholars stops (`mentor_desk.mentor_of`, the one gate every mentor door asks) and nobody can be
#: given to them (`mentoring.refusal_for_mentor`). Spelt `mentor.*`, never `mentoring.*`: `mentoring` is the staff
#: Mentoring tab's v2 PAGE, and a `mentoring.*` key would read as one of its tiers (`staff_permissions_v2.IMPLIES`
#: would bring `mentoring.view`). Outside every catalogue (`clean`, `stored_v2` and the grids drop it), like
#: `ORG_ADMIN_KEY`.
#:
#: S6d part 3c (owner, 10 Dec 2026): a SECOND key, "Super mentor" (`mentor.super`), the mentor's `qc`: it sits
#: after `mentor.assigned` as `qc` sits after `review` in the reviewer's box. In S6f it will let a person see the
#: mentoring of every scholar in the organisation and act on what mentors escalate. TODAY IT GRANTS NOTHING: no
#: scope, door, list or escalation reads it (only the Mentors door's editor, the Changes history and the
#: matrices), so it is served as NOT ACTIVE YET (`MENTOR_INACTIVE`). It implies nothing (`qc` implies `see_all`).
#: Its default is OFF: an unstored row reads it off (`MENTOR_DEFAULT_ON`), the opposite of `mentor.assigned`.
MENTOR_ASSIGNED = 'mentor.assigned'    # "Mentor assigned students"
MENTOR_SUPER = 'mentor.super'          # "Super mentor" (S6d 3c; not active yet, no powers)
MENTOR_KEYS = (MENTOR_ASSIGNED, MENTOR_SUPER)
#: THE DEFAULT READ RULE, per key (S6d 3c): what a row with NO marker reads as ON. `mentor.assigned` defaults ON
#: (what every mentor could do before S6d); `mentor.super` defaults OFF (nobody held it before). A row with the
#: marker reads exactly what is stored, either key.
MENTOR_DEFAULT_ON = (MENTOR_ASSIGNED,)
#: The keys served as "Not active yet" (the Mentor box's `inactive`): switchable and stored, but read by nothing.
MENTOR_INACTIVE = (MENTOR_SUPER,)
#: The marker that a row's Mentor switch is STORED (D4 `store_mentor_switches`, the Mentors door, a join). With it,
#: a key that is missing is OFF and stays off; without it (never stored: before D4, a NULL row, a later joiner) the
#: switch reads ON, which is what every mentor could do before S6d. So "switched off" is never mistaken for "not
#: stored".
MENTOR_STORED = 'mentor.stored'
MENTOR_ENTRIES = (MENTOR_STORED, *MENTOR_KEYS)


def mentor_switches_on_record(admin):
    """THE ONE READER of the Mentor switches on the row (S6d), never a door: the `MENTOR_KEYS` it reads as ON.
    No marker stored (or a NULL / non-list row) -> the defaults (`MENTOR_DEFAULT_ON`: `mentor.assigned` on,
    `mentor.super` OFF, S6d 3c); marker stored -> exactly the keys stored. Says nothing about whether the person
    mentors (`mentor_assigned_on`'s callers ask the mentor record)."""
    stored = getattr(admin, 'permissions', None) if admin is not None else None
    if not isinstance(stored, (list, tuple)) or MENTOR_STORED not in stored:
        return MENTOR_DEFAULT_ON
    return tuple(k for k in MENTOR_KEYS if k in stored)


def mentor_assigned_on(admin):
    """S6d part 3b: THE ONE RULE of "may this mentor act on the scholars assigned to them" (the switch
    "Mentor assigned students"). Asked by `mentor_desk.mentor_of` (every mentor door: My students, the student
    page, the scholar file and its tabs, meetings, concerns, activity notes, My pending, My programmes) and by
    `mentoring.refusal_for_mentor` (nobody is given to a mentor switched off). It only ever takes away: the mentor
    record and the assignment are the power. Reads the row in hand; no query."""
    return MENTOR_ASSIGNED in mentor_switches_on_record(admin)


def without_mentor_part(stored):
    """`stored` with every Mentor entry taken out (leaving Mentors), order kept. NULL / non-list: unchanged."""
    if not isinstance(stored, (list, tuple)):
        return stored
    return [k for k in stored if k not in MENTOR_ENTRIES]


def with_mentor_switches(stored, on, *, may_be_null):
    """`stored` with its Mentor part REPLACED: the marker plus the keys of `on` (in `MENTOR_KEYS` order). A NULL
    row stays NULL when ``on`` is what an unstored row already reads (`MENTOR_DEFAULT_ON`) and ``may_be_null`` (a
    team row's NULL is its preset: writing a list would change its keys); a mentor login's NULL becomes the
    Mentor part alone."""
    on = tuple(k for k in MENTOR_KEYS if k in set(on))
    if not isinstance(stored, (list, tuple)):
        if may_be_null and on == MENTOR_DEFAULT_ON:
            return stored
        if may_be_null:
            raise ValueError('a NULL team row cannot store Mentor switches other than the defaults')
        stored = []
    return [*without_mentor_part(stored), MENTOR_STORED, *on]


def stored_with_switches(admin, on):
    """THE ONE WRITE VALUE of a row's Mentor switches (S6d review 2; the Mentors door's change_mentor_switches, D4):
    ``admin``'s stored list with its Mentor part replaced (`with_mentor_switches`). FAILS CLOSED, ValueError:
    - a row whose keys are NULL or not a list, except a mentor login's NULL (its record holds no key): a staff
      row's NULL is its full preset (an org admin's brings Organisation admin powers and every v2 page key), and
      writing any list there would change what they can do;
    - the invariant: the result with the Mentor part taken out must equal the row's value before."""
    stored = getattr(admin, 'permissions', None)
    if isinstance(stored, (list, tuple)):
        before = without_mentor_part(stored)
    elif stored is None and admin.is_mentor and not on_record(admin):
        before = []
    else:
        raise ValueError(f'row {admin.pk}: its keys are not a stored list')
    out = with_mentor_switches(before, on, may_be_null=False)
    if without_mentor_part(out) != list(before):
        raise ValueError(f'row {admin.pk}: storing the Mentor switches would change its other keys')
    return out


def keep_mentor_part(old_stored, new_stored):
    """A writer that rebuilds a row's list from its keys (a table Add / Remove, a role relabel, a permission
    save) carries the row's stored Mentor part across UNCHANGED, so only joining or leaving Mentors (or the
    Mentor switches themselves) moves it. A NULL ``new_stored`` stays NULL when nothing is stored to carry."""
    part = [k for k in old_stored if k in MENTOR_ENTRIES] if isinstance(old_stored, (list, tuple)) else []
    if MENTOR_STORED not in part:
        part = []        # keys without the marker mean nothing: never carry them
    if not isinstance(new_stored, (list, tuple)):
        return list(part) if part else new_stored
    return [*without_mentor_part(new_stored), *part]


def may_hold_roles(admin):
    """THE MEMBER TEST, its one home (owner, 6 Dec: Invite > Sign-in > Membership > Role; only members hold
    roles or keys): a row that has SIGNED IN (`first_seen_at`), is not archived and is never a super. Whether
    the row is active is the caller's question (a suspended member is still one: `staff_tables.seated`).
    Read by `resolve` and `staff_permissions_v2.effective_v2` (S6b A2: an invitee holds no key; a super is
    exempt there), the D1 seed (`staff_membership.derived_roles`) and the Mentor role
    (`PartnerAdmin.mentors_now`), through `staff_membership.may_hold_roles`. Reads the row in hand only."""
    return (admin is not None and not admin.is_super and getattr(admin, 'archived_at', None) is None
            and getattr(admin, 'first_seen_at', None) is not None)


def resolve(admin):
    """THE ONE DOOR: the keys `admin` holds, as a tuple in catalogue order.

      super        → every key (a super passes every check; payments still lets them fill ONE slot)
      org_admin    → M3a (A2): `permissions` cleaned, STRICTLY (as a team member's, `review` included
                     when Team -> Reviewers added it), or `ORG_ADMIN_KEYS` when it is NULL or not a
                     list (fail-safe: never a lock-out); plus `manage_team` (`LEAD_BY_ROLE`) through
                     `organisation.admin` (S2: `holds_org_admin_powers`)
      team member  → `permissions` cleaned, or the preset of `role` when it is NULL
      anyone else  → nothing (a referral partner, a SOURCE user — source sign-in S1 —, an unknown
                     role, None). A source user is never a team member, whatever `permissions` says.
      not a member → nothing (S6b A2): an invitee who never signed in, or an archived row, holds no key
                     whatever its label (`may_hold_roles`), so a token alone opens no applicant data.
    """
    if admin is None:
        return ()
    if admin.is_super:
        return CATALOGUE
    return on_record(admin) if may_hold_roles(admin) else ()


def on_record(admin):
    """THE RECORD, never a door (S6b A2): the keys stored, or preset, for `admin`'s row, as `resolve` read
    them before the member gate, whatever the row's sign-in. For readers that SHOW or STORE a target's
    switches (the person page, the tables, a role change's plan and history), so an invitee's saved set is
    neither wiped nor misreported. Deciding what anyone may DO or SEE is `resolve` (or `holds`)."""
    if admin is None:
        return ()
    if admin.is_super:
        return CATALOGUE
    if admin.role == LEAD_ROLE:
        stored = getattr(admin, 'permissions', None)
        held = clean(stored) if isinstance(stored, (list, tuple)) else ORG_ADMIN_KEYS
        return _ordered((*held, *LEAD_BY_ROLE) if org_admin_powers_on_record(admin) else held)
    if label_of(admin.role) not in PRESETS:
        return ()
    stored = getattr(admin, 'permissions', None)
    if stored is None:
        # S6c: a retired label with no stored list reads what that label held (its successor's preset could gain)
        return _ordered(LEGACY_PRESETS[admin.role]) if admin.role in LEGACY_LABELS else preset_for(admin.role)
    return clean(stored)


def holds(admin, key):
    """Whether `admin` holds `key`. ⚠ An unknown key RAISES: a typo in a gate must turn a test red,
    never deny (or allow) quietly for ever."""
    if key not in CATALOGUE:
        raise KeyError(f'unknown staff permission {key!r}; the catalogue is {", ".join(CATALOGUE)}')
    return key in resolve(admin)


def is_custom(admin):
    """True when a team member's set was saved by hand: a stored list that is not the role's preset.
    S6a: every writer stores an explicit list, so a list holding exactly the preset (any order) is NOT
    custom, as NULL (the preset, still read as such) is not. Derivable, never stored.

    M2b D7: an `admin` whose OLD keys are the preset and whose stored v2 keys are exactly
    `ADMIN_PRESET_V2` holds the Admin preset (a list only because v2 keys cannot be NULL) — not custom."""
    if not (admin is not None and not admin.is_super and label_of(admin.role) in PRESETS
            and getattr(admin, 'permissions', None) is not None):
        return False
    stored, preset = without_mentor_part(admin.permissions), old_preset(admin.role)   # S6d: the Mentor part is not a preset
    if isinstance(stored, (list, tuple)) and len(stored) == len(preset) and set(stored) == set(preset):
        return False      # S6a: the preset written out as a list
    old, v2_held, v2_preset = _two_parts(admin)
    if admin.role in LEGACY_LABELS and isinstance(stored, (list, tuple)):
        old = _ordered(k for k in stored if k in CATALOGUE)   # as written, no implied key: S6b showed qc ['qc'] Custom
    return not ((admin.role == 'admin' or admin.role in LEGACY_LABELS) and old == preset and v2_held == v2_preset)


def old_preset(role):
    """The old-key preset a row is weighed against: its role's; S6c: a leftover retired label's frozen
    `LEGACY_PRESETS` (what it held, as at S6b), never its successor's — display only, no key moves. Public since
    S6c review round 1: the person page's `preset` serves it too (`views_admin/staff.py`)."""
    legacy = LEGACY_PRESETS.get(role)     # a lookup by label, as `preset_for`; the branch on it is `is_custom`'s
    return _ordered(legacy) if legacy is not None else preset_for(role)


def _two_parts(admin):
    """``(old keys, stored v2 keys, the role's v2 preset)`` — M2b compares each part to its own preset."""
    from . import staff_permissions_v2 as v2      # v2 imports this leaf: read lazily, no cycle
    return on_record(admin), v2.stored_v2(admin), {**v2.V2_PRESETS, **v2.LEGACY_V2_PRESETS}.get(admin.role, ())


def preset_diff(admin):
    """``(added, removed)``: the keys a team member holds BEYOND their preset, and the preset keys
    they do NOT hold — what People's permission chips show (Sprint 4). Both empty on the preset, and
    for anybody whose set is not editable (the lead tier, a super, a partner). M2b: the v2 part is
    compared with the role's v2 preset (`staff_permissions_v2.V2_PRESETS`), after the old."""
    if not is_custom(admin):
        return [], []
    held, v2_held, v2_preset = _two_parts(admin)
    preset = old_preset(admin.role)
    return ([k for k in held if k not in preset] + [k for k in v2_held if k not in v2_preset],
            [k for k in preset if k not in held] + [k for k in v2_preset if k not in v2_held])


def signed_in(staff=None):
    """THE ONE "has arrived" rule for every list that shows staff as WORKING staff (owner, 2026-12-01).

    A never-signed-in invitee (`first_seen_at` NULL) is never Active, never counted as working staff,
    never offered in a pick list (lead ruling B, 2026-12-02: the Reviewers table and page still list them,
    labelled "Not signed in yet"). ``signed_in()`` is the `Q` (to OR with
    another condition, e.g. a revoked row); ``signed_in(queryset)`` narrows a queryset. It IS also a
    refusal on some write paths: the Reviewers surface's actionable read (`_reviewers` without
    ``include_revoked``) applies it, so Pause and the gift save answer 404 for a pending person, and
    `assign_reviewer` refuses ``not_signed_in`` through the one-row twin below. Callers keep their own
    membership-then-role checks first and ADD this one.

    Its twin for ONE row already in hand is `apps.scholarship.staff_lifecycle.has_signed_in` (the M2d A1
    home of the same `first_seen_at` fact); this queryset form lives here because courses may not import
    from scholarship."""
    from django.db.models import Q
    cond = Q(first_seen_at__isnull=False)
    if staff is None:
        return cond
    # S6b: the listed people carry their open roles (`staff_membership.annotate`, the same query), so the
    # per-row `in_reviewers` of a pick list costs nothing; every staff list narrows through here.
    from . import staff_membership
    return staff_membership.annotate(staff.filter(cond))


def org_staff(organisation):
    """The organisation's ACTIVE staff, never a super, in id order — the ONE read `holders` filters.
    A caller asking for several keys of one organisation reads this once and passes it as `staff`."""
    from . import staff_membership
    from .models_staff import PartnerAdmin
    return list(staff_membership.annotate(PartnerAdmin.objects)   # S6b: open roles, same query
                .filter(owning_organisation=organisation, is_active=True)
                .exclude(role='super').order_by('id'))


def holders(organisation, key, staff=None):
    """The organisation's ACTIVE staff who hold `key`, as a list. `staff`, when given, is that
    organisation's `org_staff` already read (A1.13b: one read for both payment keys).

    ⚠ IN PYTHON, NOT A QUERYSET LOOKUP, and on purpose: Django's JSONField `__contains` is not
    supported on SQLite, which the test suite runs on, so a lookup would pass on one database and
    fail on the other. An organisation has tens of staff and this runs on rare operations.

    ⚠ A SUPER IS NEVER A HOLDER, even one bound to the organisation. "An active member holds
    `payments_check`" arms the payment check (`payments.finance_check_required`), and "an active
    member holds `payments_approve`" turns the organisation admin's fallback off; counting a super
    (who passes every key) would do either for every organisation a super happened to sit in.
    """
    if organisation is None:
        return []
    holds(None, key)                       # validates the key, so a typo raises here too
    if staff is None:
        staff = org_staff(organisation)
    return [a for a in staff if key in resolve(a)]


def team_holding(keys, *, with_lead=False):
    """A `Q` for the TEAM MEMBERS who hold ANY of `keys`, to narrow a `PartnerAdmin` queryset
    (Sprint 3: the Reviewers tab and the assignable list).

    ⚠ TEAM MEMBERS ONLY — never the lead tier, never a super, never a partner. The callers add a
    super themselves where today's list had one. The organisation admin is left out ON PURPOSE
    (owner, 2026-10-19: org admins stay off the Reviewers list even though the lead tier holds
    `qc`).

    Two halves, for the reason `holders` gives: a NULL row is its role's preset, which SQL can
    filter by role; a saved custom set is read in Python (one query over the custom rows, which
    are few) and joined back by id, because JSONField `__contains` does not run on SQLite.
    """
    from django.db.models import Q
    from .models_staff import PartnerAdmin
    wanted = set(keys)
    for key in wanted:
        holds(None, key)                   # validates the key, so a typo raises here too
    preset_roles = [r for r in TEAM_ROLES if wanted & set(preset_for(r))]
    # S6c: a leftover retired label with NO stored list reads what that label held (`LEGACY_PRESETS`,
    # as `on_record`), so a NULL qc row stays on the lists it was on before D3 (no lock-out).
    preset_roles += [r for r, held in LEGACY_PRESETS.items() if wanted & set(held)]
    # Team tables T2: ``with_lead`` also answers the ORGANISATION ADMINS who joined the Reviewers table
    # (`lead_reviews`) when `review` is asked — read in the SAME query (the Reviewers list's budget).
    team = (*TEAM_ROLES, *LEGACY_LABELS)   # S6c: a leftover retired label is read by its stored list
    roles = (*team, LEAD_ROLE) if with_lead and LEAD_MAY_ADD in wanted else team
    custom = (PartnerAdmin.objects.filter(role__in=roles, permissions__isnull=False)
              .only('id', 'role', 'permissions'))
    custom_ids = [a.pk for a in custom
                  if (lead_reviews(a) if a.role == LEAD_ROLE else wanted & set(on_record(a)))]
    return (Q(permissions__isnull=True, role__in=preset_roles)
            | Q(pk__in=custom_ids))

