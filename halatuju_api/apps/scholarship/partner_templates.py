"""Which stored wording a partner-family email uses: the ONE lookup (TD-966, owner choice (c)).

`PartnerEmailTemplate` holds the platform defaults (organisation NULL; only a super edits them) and
each organisation's own copies (one per kind, made on that organisation's first save). An email
uses the SENDING organisation's copy if it has one, else the platform default, and its `enabled`
switch is read from the SAME row that was chosen. Every sender and every edit screen asks here;
nothing looks a template up by kind alone.

The organisation is always the one the thing being sent belongs to (the invitation, the
application, the source), never the request user: most of these go out from background jobs.
`org` may be a `PartnerOrganisation`, its id, or None (None = the platform default only).
"""
from django.db.models import F, Q


def _pk_of(org):
    return getattr(org, 'pk', org)


def _scope(org_ids):
    """The rows a set of organisations may read: their own copies and the platform defaults."""
    ids = [i for i in org_ids if i is not None]
    return Q(organisation__isnull=True) | Q(organisation_id__in=ids) if ids else Q(organisation__isnull=True)


def template_for(kind, org):
    """The row this organisation sends for `kind` (its copy, else the default), or None. One query."""
    from .models import PartnerEmailTemplate
    return (PartnerEmailTemplate.objects.filter(_scope([_pk_of(org)]), kind=kind)
            .order_by(F('organisation_id').asc(nulls_last=True)).first())


def templates_for(org):
    """`{kind: row}` — every kind as this organisation sees it (an edit screen). One query."""
    from .models import PartnerEmailTemplate
    out = {}
    for row in PartnerEmailTemplate.objects.filter(_scope([_pk_of(org)])):
        if row.kind not in out or row.organisation_id is not None:
            out[row.kind] = row
    return out


def templates_by_org(kind, orgs):
    """`{organisation id: row or None}` of one kind for many organisations (a sweep). One query."""
    from .models import PartnerEmailTemplate
    ids = {_pk_of(o) for o in orgs}
    rows = list(PartnerEmailTemplate.objects.filter(_scope(ids), kind=kind))
    default = next((r for r in rows if r.organisation_id is None), None)
    own = {r.organisation_id: r for r in rows if r.organisation_id is not None}
    return {i: own.get(i, default) for i in ids}


def row_to_edit(kind, org):
    """The row a save writes, or None when the kind has no platform default (unknown kind).

    For an organisation: its own copy; on its FIRST save a new, unsaved copy of the text it was
    reading (the default's wording and switch), so the platform row is never written. For None (a
    super with no organisation named): the platform default itself."""
    from .models import PartnerEmailTemplate
    current = template_for(kind, org)
    org_id = _pk_of(org)
    if current is None or org_id is None or current.organisation_id == org_id:
        return current
    return PartnerEmailTemplate(organisation_id=org_id, kind=kind, enabled=current.enabled,
                                subject=current.subject, body=current.body)


def reset_to_default(kind, org):
    """Delete this organisation's own copy, so it reads the platform default again. Never touches a
    platform row. Returns how many rows went (0 or 1)."""
    from .models import PartnerEmailTemplate
    org_id = _pk_of(org)
    if org_id is None:
        return 0
    return PartnerEmailTemplate.objects.filter(organisation_id=org_id, kind=kind).delete()[0]
