"""The Overview layout — which widgets show, and in what order.

Owner ruling, 2026-09-18 ("Programme Overview phase 2"): the layout was PER ORGANISATION, set by
the org admin, read by everyone in that organisation. Request #42 (BrightPath, 2026-10-22) made
it **an organisation default plus a per-gift override**: a gift may hold its own layout
(`ProgrammeOverviewLayout`); a gift without one shows the organisation's
(`OrganisationOverviewLayout`), and with neither, `default()`. Two gifts at different stages
want different panels (`docs/decisions.md`, 2026-10-22). `for_programme` is the one place that
order of fall-back is spelled. Both live in their own tables rather than in
`courses.org_config`, because that module is a catalogue of integer settings by doctrine — "a
catalogue, not a form builder" — and an ordered list of switches is exactly the form-builder
case it refuses.

⚠⚠ **THE LAYOUT NARROWS AND ORDERS. IT NEVER WIDENS.** `apply()` takes the sections a ROLE is
entitled to (`programme_overview.sections_for`, each section's keys since TD-621) and returns the
subset the organisation has switched on, in the organisation's order. A key in the layout that the
reader may not see is dropped; nothing is ever added. Key shaping stays the second gate it always was.

⚠ **`mine` AND `qc` ARE PAGES, NOT WIDGETS.** A reviewer's Overview is their queue; a QC's is
theirs. They are outside `CUSTOMISABLE`, so an org admin cannot switch a colleague's whole page
off, and `apply()` passes them through untouched at the end.

⚠ **THE STORED LIST IS ORDERED FROM DAY ONE**, so the second sprint (drag-and-drop order) needs
no migration — it only lets people change an order that is already stored.

⚠ A layout that hides every widget a role may see leaves that role with `sections: []` and a
200: the page says "your organisation has switched every panel off". The 403 in the view stays
on `sections_for(admin)` being empty — entitlement is a different question from preference.

⚠ `ai_prediction` JOINED THE LIST LATER (AI prediction rework e11, 2026-12): before, it was a
fixed section appended last. It is still gated by its keys (`SECTION_KEYS`, see_all or qc); the
layout may only switch it off or move it. Lists stored before it joined lack it: `upgraded()`
adds it, ON and last, on the read and on the PUT — in memory, never by writing on a read.

⚠ `scholars` JOINED THE SAME WAY (S6e part 1a-C2, plan 3a, owner 11 Dec 2026): the Scholars tiles,
gated by the Scholars key (`programme_overview.SECTION_KEYS`, `overview_scholars.opens`). `ADDED_LATER`
is a tuple: `upgraded()` adds whichever of its keys a stored list lacks, ON, at the end, in that
order — still in memory only, never a migration and never a write on a read.
"""
from __future__ import annotations

#: The seven widgets an organisation may switch off or reorder, in the default order. Must equal
#: `programme_overview.FULL` — `test_overview_layout` pins the two together, and it is a literal
#: here (not an import) so this module has no dependency on the page module that reads it.
CUSTOMISABLE = ('funnel', 'money', 'attention', 'applications_series', 'money_series', 'ai_prediction',
                'scholars')
#: The widgets that joined after layouts were first stored (e11; `scholars`, S6e part 1a-C2), in the
#: order `upgraded()` appends them. See `upgraded()`.
ADDED_LATER = ('ai_prediction', 'scholars')


class OverviewLayoutError(ValueError):
    """A layout the fence refuses. `.code` names the reason, `.key` the offending section."""

    def __init__(self, code, key=None):
        super().__init__(code)
        self.code = code
        self.key = key


def default():
    """Every widget on, in the default order — what an organisation with no row sees."""
    return [{'key': key, 'on': True} for key in CUSTOMISABLE]


def validate_sections(value):
    """Refuse anything that is not an ordered permutation of `CUSTOMISABLE` with boolean flags.

    ⚠ ALL-OR-NOTHING AND EXACT: no unknown key (a typo would be silently ignored for ever), no
    duplicate (which of the two orders wins?), no missing key (a widget that vanished from the
    list would vanish from the page with nothing to switch it back on). `bool` is checked with
    `isinstance`, so `1`/`0` and `"true"` are refused — JSON from a browser is `true`/`false`.
    """
    if not isinstance(value, list):
        raise OverviewLayoutError('bad_layout')
    seen = []
    for item in value:
        if not isinstance(item, dict):
            raise OverviewLayoutError('bad_layout')
        key = item.get('key')
        if key not in CUSTOMISABLE:
            raise OverviewLayoutError('bad_section', key)
        if key in seen:
            raise OverviewLayoutError('duplicate_section', key)
        if not isinstance(item.get('on'), bool):
            raise OverviewLayoutError('bad_flag', key)
        seen.append(key)
    for key in CUSTOMISABLE:
        if key not in seen:
            raise OverviewLayoutError('missing_section', key)


def normalised(value):
    """The list as stored: only `key` and `on`, in the given order. Validates first."""
    validate_sections(value)
    return [{'key': item['key'], 'on': bool(item['on'])} for item in value]


def upgraded(value):
    """BACK-COMPAT (e11, S6e): a list saved before a widget in `ADDED_LATER` joined, with each such
    switch it lacks added ON, at the end, in `ADDED_LATER` order.

    ⚠ ONLY when the missing keys are ALL in `ADDED_LATER` and every other key is there exactly once.
    Any other list comes back untouched (the same object), so `validate_sections` refuses it exactly
    as before (another key missing, an unknown key, a duplicate, a bad flag); a complete list comes
    back untouched too, so a stored `scholars` switched OFF stays off. Pure: it never writes. The
    model's `save()` does NOT call it, so the shell still cannot store a list with a widget missing.
    """
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        return value
    keys = [item.get('key') for item in value]
    missing = [k for k in CUSTOMISABLE if k not in keys]
    if (not missing or any(k not in ADDED_LATER for k in missing)
            or sorted(keys, key=str) != sorted(k for k in CUSTOMISABLE if k not in missing)):
        return value
    return [*value, *({'key': k, 'on': True} for k in ADDED_LATER if k in missing)]


def for_org(org):
    """The organisation's stored layout, or the default when it has never saved one.

    A row the model's own fence would have refused — only reachable by a hand edit of the
    table — also falls back to the default: the page is worth more than the preference.
    """
    return for_org_with_source(org)[0]


def _stored(model, **lookup):
    """A stored list, normalised, or None when there is no row (or only a hand-broken one)."""
    # org-fence: `lookup` is one organisation or one gift, already resolved by the caller.
    stored =model.objects.filter(**lookup).values_list('sections', flat=True).first()
    if not stored:
        return None
    try:
        return normalised(upgraded(stored))   # an older list gains `ADDED_LATER`, in memory only
    except OverviewLayoutError:
        return None


def for_programme_with_source(programme):
    """`(layout, source)` for one gift: its own row (`'gift'`), else its organisation's
    (`'organisation'`), else the default (`'default'`). Request #42."""
    from .models import ProgrammeOverviewLayout

    # org-fence: `programme` was resolved inside the caller's fence (`_gift_narrowing`).
    own = _stored(ProgrammeOverviewLayout, programme=programme)
    if own is not None:
        return own, 'gift'
    return for_org_with_source(programme.organisation)


def for_programme(programme):
    """The gift's layout — its own, else its organisation's, else the default."""
    return for_programme_with_source(programme)[0]


def for_org_with_source(org):
    """`(layout, source)` for an organisation: `'organisation'` when it saved one, else
    `'default'`."""
    from .models import OrganisationOverviewLayout

    if org is None:
        return default(), 'default'
    # org-fence: reached by `organisation=org`, the caller's own tenant (or the gift's owner).
    stored = _stored(OrganisationOverviewLayout, organisation=org)
    return (stored, 'organisation') if stored is not None else (default(), 'default')


def apply(layout, role_sections):
    """The sections to build for this role under this layout, in layout order.

    ⚠ NARROWS, ORDERS, NEVER WIDENS. A layout key the role is not entitled to is dropped (so
    `ai_prediction` switched ON still never reaches a role without see_all or qc); a role
    section outside `CUSTOMISABLE` (`mine`, `qc`) is appended untouched — it is a page, not a
    widget, and no organisation may switch a colleague's page off.
    """
    allowed = tuple(role_sections)
    chosen = [item['key'] for item in layout if item['on'] and item['key'] in allowed]
    fixed = [s for s in allowed if s not in CUSTOMISABLE]
    return chosen + fixed
