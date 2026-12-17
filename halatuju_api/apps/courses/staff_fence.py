"""The staff fence: which staff rows a caller may manage, and which may be deleted (M1a, 2026-11-10).

Moved verbatim from `views_admin.py` (moves only, before M1 grows them), and re-exported there, so
every `from apps.courses.views_admin import _staff_target_manageable` keeps working. Edit HERE.
"""


from . import staff_tables
from .staff_permissions import LEGACY_LABELS

# S6c (TD-663): a leftover RETIRED label (`finance`, `qc`) is managed, listed and deletable as its successor
# until the D3 data step relabels the row (`retire_legacy_labels`); no writer gives either label any more.
_LEFTOVER = frozenset(LEGACY_LABELS)

# Programme-staff roles an org_admin may manage (invite / list / resend / revoke). Never
# partner (referral), never super, never org_admin — no privilege escalation.
# M1a (lead, 2026-11-10): + `member` ("No group"), a staff member who left their last group; it holds no key.
_ORG_ADMIN_MANAGEABLE_ROLES = {'reviewer', 'admin', 'member', *_LEFTOVER}

# Everyone who belongs to a TENANT's own staff list — what an org_admin may SEE. Wider than
# `_ORG_ADMIN_MANAGEABLE_ROLES` by exactly one role, `org_admin`, and the gap is the point: you can
# see your fellow organisation admins, you cannot revoke them. Mirrors the frontend's
# `adminStaff.PROGRAMME_STAFF_ROLES`; `super` and `partner` are platform-world and never here.
PROGRAMME_STAFF_ROLES = {'reviewer', 'admin', 'org_admin', 'member', *_LEFTOVER}   # M1a: + member

# The roles a staff account may be DELETED in. D6 (Sprint T2, 2026-11-08) REVERSES 2026-09-09's "admins,
# not reviewers": reviewers too, under the SAME no-work test (`staff_footprint` counts every case
# they held, reviewed, interviewed, QC'd or mentored). A pure mentor: `mentor_invite.delete_mentor`.
_DELETABLE_ROLES = {'admin', 'org_admin', 'reviewer', 'member', *_LEFTOVER}   # M1a: + member


def holds_no_role(target, invitations=None):
    """TD-965 review round 2: does ``target`` hold NO role? A `member` ("No group": no `admin` / `reviewer`
    membership, no Admins or Reviewers seat, not mentoring now; read as if active, `staff_tables.seated`), never a
    mentor's own login, never a super. Review round 3: never a never-signed-in row, with or without an invitation
    (``invitations``: preloaded rows, as `manageable_as_invited`). A retired leftover label (finance, qc) holds one."""
    if target is None or target.is_super or target.is_mentor:
        return False
    if target.first_seen_at is None:
        return False    # TD-965 review round 3: a never-signed-in row is never roleless (an invitee is Invitations')
    if (intended_role(target, invitations=invitations) or staff_tables.BARE_ROLE) != staff_tables.BARE_ROLE:
        return False
    return not staff_tables.tables(staff_tables.seated(target))


def may_suspend_or_delete(caller, target, invitations=None):
    """TD-965 review round 2 (owner, 12 Dec: Team Change "should be able to suspend/delete Members who do not hold
    any role"): the extra limit on Suspend, Restore and Delete, ONLY for a caller acting through `team.edit` alone
    (`staff_tables.team_edit_only`): the target must hold no role (`holds_no_role`). Organisation admins and supers:
    True (their fence is unchanged). Asked beside the fence, never inside it, so Team Change's other actions
    (a table's Add and Remove, a mentor's Remove) keep the plain fence. No query for anyone else."""
    return not staff_tables.team_edit_only(caller) or holds_no_role(target, invitations)


def team_change_reaches(caller, target):
    """TD-965 review round 3: the Reviewers tab's Pause and gift coverage (`AdminReviewerPauseView`,
    `AdminReviewerProgrammeView`), asked beside their organisation fence. A caller acting through `team.edit`
    alone (`staff_tables.team_edit_only`) must pass the manage fence (`_staff_target_manageable`: never an
    organisation admin, a super or their own row). Everyone else: True, so an organisation admin (who may pause
    a fellow organisation admin and themselves, which that fence refuses) and a super are unchanged."""
    return not staff_tables.team_edit_only(caller) or _staff_target_manageable(caller, target)


def _deletable_now(caller, target, work=None, invitations=None):
    """Whether ``caller`` may DELETE ``target`` outright, rather than only revoke them.

    Four conditions, all required, and each is refused again by `AdminDeleteView`:
      * the caller may manage them at all (`_staff_target_manageable`);
      * TD-965 review round 2: a Team Change holder only a target with no role (`may_suspend_or_delete`);
      * the role is a programme-staff one (`_DELETABLE_ROLES`; reviewers and QC since D6, 2026-11-08);
      * they have done NO recorded work (`staff_footprint`).
    """
    from .views_admin import scholarship_staff   # lazy: views_admin re-exports this module
    staff_footprint, _ = scholarship_staff()
    if not _staff_target_manageable(caller, target) or not may_suspend_or_delete(caller, target, invitations):
        return False
    if target.is_super or target.role not in _DELETABLE_ROLES:
        return False
    return not (work if work is not None else staff_footprint.footprint(target))


def _staff_target_manageable(caller, target, *, as_inviter=False):
    """Whether ``caller`` may manage (resend/revoke) the staff row ``target``. A platform
    super manages anyone; an ``org_admin`` manages ONLY non-super programme staff
    (reviewer/admin) bound to the caller's OWN owning organisation. Anyone else: no.
    Caller/target visibility failures collapse to a 404 at the call site (no existence leak).

    ⚠ M1a (lead, 2026-11-10): NEVER AN ARCHIVED ROW. Every door that finds a person by id and asks this
    answers 404 for one; the ONE way back is a re-invite of the address (`staff_archive.may_restore`,
    which asks `manageable_if_restored`)."""
    if target is None or target.is_archived:
        return False
    return manageable_if_restored(caller, target, as_inviter=as_inviter)


def _caller_arm(caller, as_inviter):
    """The key the caller arm reads; each page's actions answer to that page's own permission (owner, 12 Dec 2026).
    The Team page: `staff_tables.may_manage_team` (M3b G1; TD-965 A2: Organisation admin powers or Team Change,
    `team.edit`). The Invitations page's staff invite, re-send and cancel (``as_inviter``, P2 / TD-964):
    `invitations.edit` (`staff_invite_ceiling.may_invite_staff`); the same-organisation fence is unchanged."""
    if as_inviter:
        from .staff_invite_ceiling import may_invite_staff
        return may_invite_staff(caller)
    return staff_tables.may_manage_team(caller)


def manageable_if_restored(caller, target, *, as_inviter=False):
    """`_staff_target_manageable` without the archive refusal: the re-invite's question about an
    archived row ("would this caller manage them once they are back?"). Nothing else asks it."""
    if caller is None or target is None or target.is_source_user or target.is_mentor:
        return False        # not staff: a source user (S1; S2 has its doors), a mentor (S7a, ditto)
    if caller.is_super:
        return True
    if _caller_arm(caller, as_inviter):      # M3b G1 + TD-965 A2 (Team page) / P2 (Invitations page)
        if target.is_super or target.role not in _ORG_ADMIN_MANAGEABLE_ROLES:
            return False
        if not as_inviter and target.pk == caller.pk and staff_tables.team_edit_only(caller):
            return False    # TD-965 A2: Team Change never acts on its own row (an org admin's is never manageable)
        return (caller.owning_organisation_id is not None
                and target.owning_organisation_id == caller.owning_organisation_id)
    return False


def judged_by_invitation(target):
    """THE ONE TEST of a row whose label says nothing (TD-1400, review low 1): a never-signed-in bare `member`
    (`staff_tables.BARE_ROLE`), judged by its staff invitation. `intended_role` reads invitations for exactly these
    rows and `invitee_invitations` preloads them for exactly these, so the two ask this one home and never drift."""
    return target.role == staff_tables.BARE_ROLE and target.first_seen_at is None


def intended_role(target, *, open_only=False, invitations=None):
    """THE ROLE A NEVER-SIGNED-IN BARE ROW WAS INVITED TO (S6b review R1/R5, one home). An S6b invitee is a
    bare `member` (`staff_tables.invite_account`), so its label says nothing about who it will be: its OPEN
    staff invitation's role does, else (``open_only`` False) its latest one's. Any other row: its label.
    None = a bare invitee with no such invitation. Read by the four staff doors (`manageable_as_invited`),
    the Resend (``open_only``: a revoked or accepted invitation is never reissued) and the Invitations
    Cancel. One query for a bare never-signed-in row, none for any other.

    S6b-2c: ``invitations`` (the target's `Invitation` rows, newest first, any audience) is a list a TABLE
    preloaded in ONE query for all its rows (`views_admin._invitations_grouped`): then no query is made here."""
    if not judged_by_invitation(target):   # TD-1400 low 1: the one test, shared with `invitee_invitations`
        return target.role
    if invitations is None:
        invitations = target.invitations.filter(audience='staff').exclude(role='').order_by('-created_at', '-pk')
    staff = [i for i in invitations if i.audience == 'staff' and i.role]
    role = next((i.role for i in staff if i.accepted_at is None and i.revoked_at is None), None)
    if role or open_only:
        return role
    return staff[0].role if staff else None


def invitee_invitations(admins, *, strict=False):
    """TD-1017: `views_admin._invitations_grouped` for the rows whose label says nothing, the never-signed-in bare
    `member` rows `intended_role` reads invitations for; every other row reads its label, so ``.get(pk, [])`` is
    right for it. ONE query for a page, none when no such row is on it (the Staff list never lists one, the
    Reviewers list's budget is frozen). The Staff list, the Reviewers list and detail, the person page and (TD-1400)
    its write doors. TD-1431: ``strict`` (a write door) gives None when the lookup fails, so the door refuses
    rather than judge a bare invitee as a plain `member`; a list or the GET keeps the {} fallback."""
    bare = [a for a in admins if judged_by_invitation(a)]   # TD-1400 low 1: `intended_role`'s own test
    if not bare:
        return {}
    from .views_admin import _invitations_grouped   # lazy: views_admin re-exports this module
    return _invitations_grouped(bare, strict=strict)


def manageable_as_invited(caller, target, invitations=None, *, as_inviter=False):
    """`_staff_target_manageable`, with a bare invitee judged by its INTENDED role (`intended_role`), as the
    Invitations Cancel judges it (S6b review R1): an org admin may not revoke, delete, re-send or re-invite
    a super's org_admin invitee, whose bare row would otherwise pass the fence as a `member`. Asked by
    Revoke, Delete (both halves), Resend and the re-invite's `staff_reinvite.may_reuse`. ``invitations``:
    the target's preloaded rows (`intended_role`), so a TABLE asks it with no query per row.

    P2 (TD-964): ``as_inviter`` = asked by an Invitations-page action (staff re-send, cancel, re-invite): the
    caller arm is `invitations.edit`, and the intended role must sit within the caller's ceiling
    (`staff_invite_ceiling.within`): a holder re-sends or cancels only what they could have invited."""
    if not _staff_target_manageable(caller, target, as_inviter=as_inviter):
        return False
    if caller.is_super:
        return True
    invited_as = intended_role(target, invitations=invitations) or target.role
    if invited_as not in _ORG_ADMIN_MANAGEABLE_ROLES:
        return False
    from .staff_invite_ceiling import within
    return not as_inviter or within(caller, invited_as)


def staff_target_readable(caller, target):
    """Whether ``caller`` may OPEN ``target``'s person page (GET only; O10, M1a §6). Wider than
    `_staff_target_manageable` by exactly the fellow organisation admins and themselves: an org admin
    reads every non-archived row of their OWN organisation in a manageable role (members too) or
    `org_admin`, view-only where they may not manage (owner, 2026-11-10: a fellow org admin's page is
    view only). A super reads anyone a super manages. Never a super's page for an org admin, never a
    source user's, never a mentor login's (it keeps its own page, `admin/mentors/<id>/`). TD-965 A2: the
    fellow-org-admin read stays with the org admin's powers; Team Change alone never opens an org admin's page."""
    if _staff_target_manageable(caller, target):
        return True
    if caller is None or target is None or target.is_archived or target.is_source_user or target.is_mentor:
        return False
    return (caller.has_perm('manage_team') and not target.is_super and target.role == 'org_admin'
            and caller.owning_organisation_id is not None
            and target.owning_organisation_id == caller.owning_organisation_id)
