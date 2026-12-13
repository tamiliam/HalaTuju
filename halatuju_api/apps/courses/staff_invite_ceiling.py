"""Who may invite, re-send or cancel an Admin or a Reviewer (code audience `staff`), and into what (P2, TD-964).

Owner, 12 Dec 2026 (decisions.md 2026-12-12): every action on the Invitations page answers to the Invitations
permission for all five kinds. Admin and Reviewer invite, re-send and cancel move from the hidden org-admin key
`manage_team` to `invitations.edit` (the door `invitations`, as the Mentor, Source and Sponsor invites already
are), keeping the same-organisation fence (`staff_fence`, asked with ``as_inviter=True``).

THE CEILING. A holder may not invite somebody into keys they do not hold themselves: the keys an invitation
starts its invitee with (`staff_tables.join_permissions`, what the first sign-in writes) are weighed by the
permission editor's own rule, `staff_permissions_admin.not_held` (reused, never restated). A super holds every
key. An Admin invitation also needs Organisation admin powers (`POWERS_ROLES`), so only an organisation admin or
a super invites an Admin. A Reviewer invitation (`KEY_ROLES`, owner-approved plan: "an Invitations holder can
invite a Reviewer only with keys they hold") is judged on EVERY key it starts with, `review` included, which
`not_held` does not count: a holder without Organisation admin powers needs `review` themselves (a Reviewer, or
a seat given it). An organisation admin (who holds the powers) keeps the Reviewer invite as before.

ROLES ARE READ BY THEIR LABEL (P2 review round 1): an old open invitation carrying a retired label (`finance`,
`qc`) joins under its successor (`staff_permissions.label_of`), so the role rules above weigh `label_of(invited)`:
an open `finance` invitation needs Organisation admin powers exactly as an Admin one does.

Re-send and cancel are judged by the SAME ceiling, on the invitation's role (re-send: the account's open
invitation, `staff_fence.intended_role`): a holder may re-send or cancel exactly the same-organisation staff
invitations they could have sent. A re-send re-issues a credential into those keys, so it must not reach past
them; a cancel is offered for what the holder could have issued, so the page stays one rule.

UNCHANGED (TD-965): every Team-page action (remove, suspend, delete, restore, change role) and the mentor
management stay on their own gates; `manage_team` stays the key of the Team page.
"""
from . import staff_permissions, staff_tables

#: The invited roles that also need Organisation admin powers (`staff_permissions.holds_org_admin_powers`).
#: Owner, 12 Dec 2026: "in effect only an org admin or a super can invite an Admin"; lead, same day: Admin is
#: never offered to a holder without them. The key ceiling alone would not say so: a team member given
#: `invitations.edit` on top of every key an Admin starts with would pass it.
POWERS_ROLES = frozenset({'admin'})

#: The invited roles (by label) whose EVERY starting key the inviter must hold, not only the keys `not_held`
#: counts, unless the inviter holds Organisation admin powers or is a super (P2 review round 1, the owner's plan).
KEY_ROLES = frozenset({'reviewer'})


def may_invite_staff(caller):
    """Whether ``caller`` may act on the Invitations page at all: a super, or a holder of `invitations.edit`."""
    return caller is not None and (caller.is_super or staff_tables.opens_door(caller, 'invitations'))


def keys_over(caller, invited):
    """The keys an invitation into the role ``invited`` would start its invitee with that ``caller`` does not
    hold (`not_held`, in the order asked; for a `KEY_ROLES` role and a caller without Organisation admin powers,
    every starting key, `review` included), then `ORG_ADMIN_KEY` for a `POWERS_ROLES` role without those powers;
    [] = within the ceiling. The role rules read ``invited`` by its label (`label_of`: a retired `finance` is an
    Admin, `qc` a Reviewer). A super: always []."""
    if caller is not None and caller.is_super:
        return []
    from .views_admin import _scholarship_staff_modules   # the ONE courses -> scholarship door for staff rules
    starts = staff_tables.join_permissions(invited) or ()
    over = _scholarship_staff_modules()[6].not_held(starts, caller)
    successor = staff_permissions.label_of(invited)
    powers = caller is not None and staff_permissions.holds_org_admin_powers(caller)
    if successor in KEY_ROLES and not powers:
        # A Reviewer starts with old keys only (`review`; a retired `qc`: `see_all`, `qc`), read by `resolve`;
        # `test_perm_p2_staff_invites` pins that, so a v2 start key must come with its own reading here.
        held = set(staff_permissions.resolve(caller))
        over += [k for k in starts if k not in over and k not in held]
    if successor in POWERS_ROLES and not powers:
        over.append(staff_permissions.ORG_ADMIN_KEY)
    return over


def within(caller, invited):
    """Whether ``caller`` may invite (re-send, cancel) an invitation into the role ``invited`` (`keys_over`)."""
    return not keys_over(caller, invited)


def invitable(caller, roles):
    """The roles of ``roles`` ``caller`` may invite: none without the door, else those within the ceiling."""
    if not may_invite_staff(caller):
        return ()
    return tuple(r for r in roles if within(caller, r))


def refusal(caller, invited):
    """Why ``caller`` may not invite into ``invited`` (P2 review round 3, served beside `invitable_roles` so the page
    says the true reason): None = within the ceiling; 'powers' = a `POWERS_ROLES` role (by label) and the caller
    lacks Organisation admin powers (only an organisation admin invites an Admin); 'keys' = the caller lacks a
    key the role starts with (`keys_over`), e.g. an organisation admin whose stored list lost an Admin start key."""
    if not keys_over(caller, invited):
        return None
    lacks_powers = not (caller is not None and staff_permissions.holds_org_admin_powers(caller))
    return 'powers' if staff_permissions.label_of(invited) in POWERS_ROLES and lacks_powers else 'keys'
