"""The programme Overview's "Scholars" section (S6e part 1a-C2; plan 3a "Programme Overview gets a Scholars
section", owner 11 Dec 2026). The tiles left the Scholars page for the Overview.

WHO: holders of the Scholars key only (`views_admin.scopes.holds_scholars_key`), read as the section's door in
`programme_overview._opens`. A mentor-only reader holds no key and gets no Overview at all, as before.
Row 2 ("Mentoring") is served only with the Mentoring read (`mentoring.may_read_mentoring`); without it
the `mentoring` row is absent, never zeroed.

COUNTED BY THE LIST'S OWN RULES, in ONE aggregate (`scholars.summary`) over the Overview's fenced scope
(`programme_overview.application_scope`, the Applications gift pair) narrowed to the files
(`maintenance_scope.has_file_q`) and annotated by `scholars.annotate`, so every tile's count equals the
Scholars list's count for the filter the tile carries (`filter`, the list's own query keys; the web opens
`/admin/scholarship/scholars?<filter>`). Tiles linking is an approved deviation (plan 3a).

NOT MET: `scholars_filters.rhythm_q('not_met')` with the rhythms of the scope's own files (one small
read, only with the Mentoring read). `days` is that rhythm when every file in scope shares one, else None
(the web then says "Not met on time").
"""
from __future__ import annotations

from django.db.models import Q

from . import maintenance_scope, scholars, scholars_filters

#: Row 1, in the page's order: tile key -> the Scholars list's query for it (`views_admin/scholars.py`).
ROW_SCHOLARS = {
    'in_programme': {},
    'on_track': {'substate': 'on_track'},
    'probation': {'substate': 'probation'},
    'on_hold': {'on_hold': '1'},
    'ready_to_close': {'substate': 'ready_to_close'},
    'below_minimum': {'standing': 'below_minimum'},          # "Underperforming"
    'results_overdue': {'standing': 'results_overdue'},
}
#: Row 2 (the Mentoring read only).
ROW_MENTORING = {
    'no_mentor': {'mentoring': 'no_mentor'},
    'asked_for_help': {'mentoring': 'asked_for_help'},
    'mentor_concerned': {'mentoring': 'mentor_concerned'},
    'not_met': {'rhythm': 'not_met'},
}


def opens(admin):
    """The section's door: the Scholars key (`holds_scholars_key`, no mentor lookup, no query)."""
    from .views_admin.scopes import holds_scholars_key
    return holds_scholars_key(admin)


def _narrowing(programme, cohort):
    """The list's `?programme=` / `?intake=` for the gift or round the Overview names (the list's intake
    is the round's YEAR, so a named round also names its gift)."""
    gift = programme if programme is not None else getattr(cohort, 'programme', None)
    out = {'programme': gift.code} if gift is not None else {}
    return {**out, 'intake': str(cohort.year)} if cohort is not None else out


def _rhythms(files):
    """The distinct meeting rhythms of the in-maintenance files in scope (ONE read)."""
    every = scholars_filters.annotations()['meet_every']
    return set(files.filter(maintenance_scope.in_maintenance_q()).annotate(_every=every)
               .values_list('_every', flat=True).distinct())


def scholars_section(scope, admin, programme=None, cohort=None, today=None):
    """`{scholars: [tiles], mentoring: {days, tiles} (Mentoring read only)}`; each tile `{key, count, filter}`."""
    from . import mentoring
    # org-fence: `scope` is `programme_overview.application_scope`, already fenced to the caller's tenant.
    files = scope.filter(maintenance_scope.has_file_q())
    lines = scholars.custom_lines()             # ONE read: every organisation's minimum + grace
    below, overdue = scholars.below_minimum_q(lines), scholars.overdue_q(lines)
    extra = {'on_track': Q(maintenance_substate='on_track')}
    sees_mentoring = mentoring.may_read_mentoring(admin)
    every = _rhythms(files) if sees_mentoring else set()
    if sees_mentoring:
        extra['not_met'] = scholars_filters.rhythm_q('not_met', every or {scholars_filters.default_rhythm()}, today)
    counted = scholars.summary(scholars_filters.with_anchor(scholars.annotate(files)), below, overdue, **extra)
    narrow = _narrowing(programme, cohort)

    def tiles(row):
        return [{'key': k, 'count': counted[k], 'filter': {**q, **narrow}} for k, q in row.items()]

    out = {'scholars': tiles(ROW_SCHOLARS)}
    if sees_mentoring:
        out['mentoring'] = {'days': next(iter(every)) if len(every) == 1 else (
            scholars_filters.default_rhythm() if not every else None), 'tiles': tiles(ROW_MENTORING)}
    return out

