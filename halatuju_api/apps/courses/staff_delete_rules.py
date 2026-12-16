"""Sprint T2 review (N2-N4): whether a staff row may be Revoked or Deleted, as every Team screen draws it.

Three answers, served on every Team table and person page by ONE function (`delete_fields`), so a screen
never offers a button the server refuses:

  * `deletable`    - Delete is live: the caller may delete them AND they have no work on record.
  * `delete_never` - no Delete is drawn at all, because nobody can delete this row here whatever work it
                     has: a super, a source/partner/mentor login, a role outside `_DELETABLE_ROLES`, a row
                     outside the caller's remit, or the SOLE counted (active and signed-in) org admin of
                     their organisation (N4).
                     A row that is neither shows a greyed Delete with its work as the reason.
  * `revocable`    - the Revoke / Restore toggle may be drawn (N3): the caller manages them, they are not a
                     super, not the caller, and not the sole counted org admin (Revoke refuses that too).

The sole-org-admin guard (`is_sole_org_admin`: the only counted (active and signed-in, `_org_admins`)
org admin, or the last one holding
Organisation admin powers, S2 / M4a review) is the one `AdminRevokeView`, `AdminDeleteView` and Archive
enforce, with the organisation's org admins locked first (`lock_org_admins_of`). Only a super can
reach an org admin at all (`_staff_target_manageable`), so a table read by anybody else never pays
its query.

Lives in its own module because `views_admin.py` is on the oversize ledger with no room to grow.
"""
from .models import PartnerAdmin


def _live_org_admin(target):
    return (target.role == 'org_admin' and target.is_active and target.first_seen_at is not None
            and target.owning_organisation_id is not None)


def _org_admins(**where):
    """The COUNTED org admins matching ``where`` (the one place this module reads the role): active AND
    signed in at least once. Owner ruling, 25 Nov: an invitee who has not accepted (never signed in) is not
    a member, so never an organisation's admin here, whatever powers the invite pre-granted. Acceptance is
    `first_seen_at` (set once, by the first console visit's conditional UPDATE in `views_admin._touch_seen`,
    "the invitation-acceptance hook"; never cleared on an active row). That UPDATE takes no other lock, so
    the lock order below is unchanged; a sign-in landing mid-count can only make a removal refuse, never
    allow one it should not."""
    return PartnerAdmin.objects.filter(role='org_admin', is_active=True, first_seen_at__isnull=False, **where)


def lock_org_admins_of(admin_id):
    """Inside the Revoke / Delete transaction, BEFORE the target row is locked: when ``admin_id`` is a
    live org admin, lock every active org admin of that organisation, in id order (T2 review, race).

    Two supers each removing one of an organisation's two org admins at once would otherwise both
    count "one other left" and leave none. Taking the whole set first, always in the same order,
    makes the second wait for the first and then count afresh; taking it AFTER each locked its own
    target would deadlock the pair instead. A peek (no lock) finds the organisation; a non-org-admin
    target locks nothing more. `is_sole_org_admin(..., lock=True)` locks again on the count itself,
    so a target that BECAME an org admin after the peek is still covered."""
    organisation_id = (_org_admins(id=admin_id).exclude(owning_organisation_id=None)
                       .values_list('owning_organisation_id', flat=True).first())
    if organisation_id:
        list(_org_admins(owning_organisation_id=organisation_id).select_for_update().order_by('id')
             .values_list('id', flat=True))


def powers_holder_ids(organisation_id, lock=False):
    """S2 / M4a review: THE ONE COUNTING RULE for Organisation admin powers' last holder, as a set of
    ids: the organisation's counted (active, signed-in: `_org_admins`) org admins for whom `staff_permissions.holds_org_admin_powers` is
    true. The editor's untick (`staff_permissions_admin._refuse_last_powers`), Archive, Revoke and Delete
    (`is_sole_org_admin`) and the tables (`sole_org_admin_ids`) all count through it. ``lock=True``
    (inside a transaction) counts with the rows locked, in id order."""
    from .staff_permissions import holds_org_admin_powers
    rows = _org_admins(owning_organisation_id=organisation_id)
    if lock:
        rows = rows.select_for_update().order_by('id')
    return {a.id for a in rows if holds_org_admin_powers(a)}


def _last_holder(target, holders):
    """Whether ``target`` holds the powers and nobody else in ``holders`` does (zero left, never a cap)."""
    return target.id in holders and not holders - {target.id}


def is_sole_org_admin(target, lock=False):
    """Whether removing ``target`` would leave their organisation with no administrator: they are its
    ONLY counted org admin (active and signed in, `_org_admins`; an invitee never counts, nor is ever
    refused here) (matrix 2026-07-15; N4), or the last counted one holding Organisation admin
    powers (S2 / M4a review: an org admin whose powers a super unticked does not count). Archive, Revoke
    and Delete all refuse it. ``lock=True`` (inside a transaction: those doors) counts with the rows
    locked."""
    if not _live_org_admin(target):
        return False
    others = _org_admins(owning_organisation_id=target.owning_organisation_id).exclude(id=target.id)
    if lock:
        if not list(others.select_for_update().order_by('id').values_list('id', flat=True)):
            return True
    elif not others.exists():
        return True
    return _last_holder(target, powers_holder_ids(target.owning_organisation_id, lock=lock))


def sole_org_admin_ids(caller, targets, whole=False):
    """The ids among ``targets`` that `is_sole_org_admin` would refuse: ONE query for a whole table (the
    organisations' active org admins, counted and then read for the powers), and none at all unless the
    caller is a super with an active org admin listed. ``whole=True`` (the Staff list: every signed-in,
    unarchived row of whole organisations, so every counted org admin of theirs) counts from ``targets``
    themselves, with no query (S6b A2: its budget is fixed; an archived row is inactive, never counted)."""
    from .staff_permissions import holds_org_admin_powers
    live = [t for t in targets if _live_org_admin(t)]
    if caller is None or not caller.is_super or not live:
        return set()
    rows, holders = {}, set()
    for a in (live if whole else _org_admins(owning_organisation_id__in={t.owning_organisation_id for t in live})):
        rows.setdefault(a.owning_organisation_id, set()).add(a.id)
        if holds_org_admin_powers(a):
            holders.add(a.id)
    return {t.id for t in live
            if rows.get(t.owning_organisation_id, set()) <= {t.id}
            or _last_holder(t, holders & rows.get(t.owning_organisation_id, set()))}


def delete_fields(caller, target, work=None, sole=None, invitations=None):
    """`work`, `deletable`, `delete_never` and `revocable` for one row. ``work`` is the row's entry of
    `staff_footprint.footprints` (a table) or None to read this one person's; ``sole`` is the table's
    `sole_org_admin_ids`, or None to ask for this one person. TD-616 (sprint S1): not `deletable` while
    in a group (`staff_tables.groups_to_leave`, the `in_a_group` refusal of every Delete door).
    S6b-2c: ``invitations`` (the target's preloaded rows, a list; a table passes them so no query is made per
    row) judges a bare invitee by its INTENDED role (`staff_fence.manageable_as_invited`); None = the plain fence.
    TD-1017: Delete too (`delete_never`), as the Delete door refuses it; with None this adds nothing, since
    `_deletable_now` asks the plain fence itself."""
    from . import staff_tables
    from .staff_fence import manageable_as_invited, may_suspend_or_delete
    from .views_admin import _deletable_now, _staff_target_manageable, scholarship_staff
    if work is None:
        staff_footprint, _ = scholarship_staff()
        work = staff_footprint.footprint(target)
    manageable = (_staff_target_manageable(caller, target) if invitations is None
                  else manageable_as_invited(caller, target, invitations))
    alone = manageable and (target.id in sole if sole is not None else is_sole_org_admin(target))
    # `_deletable_now` with NO work answers the rule alone: may this caller ever delete this row?
    never = (alone or target.pk == caller.pk   # M1a: never yourself; TD-965 R2: Team Change, a roleless member only
             or not manageable or not _deletable_now(caller, target, work={}, invitations=invitations))
    deletable = not never and not work and not staff_tables.groups_to_leave(target)
    return {'work': work, 'deletable': deletable, 'delete_never': never,
            'revocable': bool(manageable and not target.is_super and target.pk != caller.pk and not alone
                              and may_suspend_or_delete(caller, target, invitations))}
