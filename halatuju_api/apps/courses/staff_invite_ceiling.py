"""Who may invite, re-send or cancel an Admin or a Reviewer (code audience `staff`), and into what (P2, TD-964).

Owner, 12 Dec 2026 (decisions.md 2026-12-12): every action on the Invitations page answers to the Invitations
permission for all five kinds. Admin and Reviewer invite, re-send and cancel move from the hidden org-admin key
`manage_team` to `invitations.edit` (the door `invitations`, as the Mentor, Source and Sponsor invites already
are), keeping the same-organisation fence (`staff_fence`, asked with ``as_inviter=True``).

THE CEILING. A holder may not invite somebody into keys they do not hold themselves: the keys an invitation
starts its invitee with (`staff_tables.join_permissions`, what the first sign-in writes) are weighed by the
permission editor's own rule, `staff_permissions_admin.not_held` (reused, never restated). A super holds every
key. A Reviewer starts with `review` alone, which no holder is refused. An Admin invitation also needs
Organisation admin powers (`POWERS_ROLES`), so only an organisation admin or a super invites an Admin.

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


def may_invite_staff(caller):
    """Whether ``caller`` may act on the Invitations page at all: a super, or a holder of `invitations.edit`."""
    return caller is not None and (caller.is_super or staff_tables.opens_door(caller, 'invitations'))


def keys_over(caller, invited):
    """The keys an invitation into the role ``invited`` would start its invitee with that ``caller`` does not
    hold (`not_held`, in the order asked), then `ORG_ADMIN_KEY` for a `POWERS_ROLES` role without Organisation
    admin powers; [] = within the ceiling. A super: always []."""
    if caller is not None and caller.is_super:
        return []
    from .views_admin import _scholarship_staff_modules   # the ONE courses -> scholarship door for staff rules
    starts = staff_tables.join_permissions(invited) or ()
    over = _scholarship_staff_modules()[6].not_held(starts, caller)
    if invited in POWERS_ROLES and not (caller is not None and staff_permissions.holds_org_admin_powers(caller)):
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
