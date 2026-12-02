"""The Applications list's "Assigned to" FILTER: who it names (Reviewer Fix B, 2026-12-02).

Served by `assignable-admins/?for=filter[&programme=<gift code>]`, SEPARATE from the per-case assign
picker (the plain `assignable-admins/` reply; no QC picker reads it), whose body stays exactly as it was.

Two groups, nobody else:

(a) ``reviewers`` — the CURRENT reviewers who may work that gift. Membership first, then role (owner's
    rule): a member of the gift's organisation (no gift: the caller's own organisation; a super with no
    gift: every organisation), who covers the gift (no `ReviewerGift` rows = every gift of their
    organisation), and then the Team -> Reviewers role rule (`team_holding(('review', 'qc'),
    with_lead=True)`, never a super, never archived), active, and signed in at least once
    (`staff_permissions.signed_in`). A paused reviewer stays: pausing stops new cases, not old ones.

(b) ``past_assignees`` — everyone else still on record as the HOLDER of a case the caller's Applications
    list holds (the list's own fence, `_case_list_fence`: a reviewer with the 'assigned' scope reads only
    their own cases; an archived or revoked holder stays; any status), of that gift when one is chosen, and only for a case of the holder's OWN
    organisation, so the filter never names a person from another organisation. Each carries
    ``signed_in`` so the screen can label a never-signed-in holder (they stay findable). Deliberately
    the current holder, not AssignmentEvent history: a fully-reassigned person would filter to nothing.

A LIST filter only. It decides nothing about who may be given a case (`services.assign_reviewer`).
"""
from django.db.models import Exists, F, OuterRef, Q

from apps.courses import public as courses_public

staff_permissions = courses_public.staff_permissions


def current_reviewers(admin, programme, *, every_org):
    """Group (a): the current reviewers who may work ``programme`` (None = every gift the caller may see).
    ``every_org`` is True for a super, whose list is not fenced to one organisation."""
    staff = courses_public.PartnerAdmin.objects.all()
    if programme is not None:                                   # membership: the gift's own organisation
        staff = staff.filter(owning_organisation_id=programme.organisation_id)
        # no gift rows = every gift; else a row for THIS gift (reached by the relations, not the model)
        covers_this = programme.reviewer_rows.filter(partner_admin=OuterRef('pk'))
        staff = staff.filter(~Q(gift_rows__isnull=False) | Exists(covers_this))
    elif not every_org:                                         # membership: the caller's organisation
        staff = staff.filter(owning_organisation_id=admin.owning_organisation_id)
    # then role: `team_holding` answers team members (and, `with_lead`, the organisation admins on the
    # Reviewers table) ONLY — never a super, so no role test is needed here (it reads no role itself).
    staff = staff.filter(staff_permissions.team_holding(('review', 'qc'), with_lead=True))
    staff = staff.filter(is_active=True, archived_at__isnull=True)   # an archived member is not current
    return staff_permissions.signed_in(staff).order_by('name')


def past_holders(scoped_cases, programme, exclude_ids):
    """Group (b): the holders of ``scoped_cases`` (already behind the Applications list's fence),
    narrowed to ``programme`` when one is chosen, holding a case of their own organisation.
    ⚠ NO is_active / archived_at filter, ON PURPOSE: an archived or revoked holder stays, so an old
    case stays findable by the person who held it."""
    cases = scoped_cases.filter(assigned_to__isnull=False,
                                assigned_to__owning_organisation_id=F('owning_organisation_id'))
    if programme is not None:
        cases = cases.filter(Q(programme=programme) | Q(cohort__programme=programme))
    return (courses_public.PartnerAdmin.objects.filter(id__in=cases.values('assigned_to_id'))
            .exclude(id__in=exclude_ids).order_by('name'))


def filter_payload(admin, programme, scoped_cases, *, every_org):
    """The ``?for=filter`` reply: ``{reviewers: [{id, name}], past_assignees: [{id, name, signed_in}]}``."""
    reviewers = list(current_reviewers(admin, programme, every_org=every_org).only('id', 'name'))
    past = past_holders(scoped_cases, programme, [r.id for r in reviewers]).only('id', 'name', 'first_seen_at')
    return {'reviewers': [{'id': r.id, 'name': r.name} for r in reviewers],
            'past_assignees': [{'id': p.id, 'name': p.name, 'signed_in': p.first_seen_at is not None}
                               for p in past]}
