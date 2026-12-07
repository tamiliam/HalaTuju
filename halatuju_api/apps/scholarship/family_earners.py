"""Family list P2: who earns, worked out from the family roster in "Your story".

Before this change the student ticked "who earns" boxes on the income step (stored in
``income_working_members``). Now, on an UNDECIDED case on the SALARY route with a structured
family roster, the list is worked out from the roster instead, every time it is read. The ticks
are not read on such a case. When the case moves into a decided status, the worked-out list is
written ONCE into ``income_working_members`` (``freeze_earners_on_save``), so a decided case never
moves again. The STR route is untouched, and a case decided before this change keeps its ticks.

The freeze also STAMPS the row (``earners_frozen_at``, owner ruling "Family ruling A"). A stamped
row keeps the paper rule for ever (``stamped``, ``paper_roles``): only papers of people on its frozen
list count, an archived paper never counts again, and an empty frozen list never falls back to
tagged papers. So the household income and the need band do not move at the decision. A decided
row WITHOUT the stamp (decided before the stamp existed) reads exactly as before.

Two lists come out of the roster:

* the EVIDENCE list (``evidence_roles``): people who work. Only these are asked for a payslip and
  only these feed the salary figures.
* the DISPLAY list (``display_roles``): the evidence list plus anyone retired (a pension). It is
  shown to the student and decides which papers are archived. It never reaches the payslip asks.

A paper tagged to someone NOT on the display list is "archived" (``archived_earners``): kept, never
deleted, but not used.

Nothing here is imported at module level from the rest of the app, so the model can import this
file without a loop.
"""
from contextlib import contextmanager
from contextvars import ContextVar

#: The five roles the income step uses, in its own order.
EARNER_ROLES = ('father', 'mother', 'guardian', 'brother', 'sister')
#: The papers that can be archived when their person leaves the display list.
ARCHIVE_PAPER_TYPES = ('salary_slip', 'epf', 'income_support_doc', 'parent_ic')
#: The one occupation that earns a pension rather than a wage.
PENSION_OCCUPATION = 'retired'

_DERIVATION_OFF = ContextVar('family_earners_derivation_off', default=False)


@contextmanager
def derivation_off():
    """Inside this block nothing is worked out: every reader uses the stored ticks, as before
    this change. For a dry run that wants the "before" figures. Safe across threads."""
    token = _DERIVATION_OFF.set(True)
    try:
        yield
    finally:
        _DERIVATION_OFF.reset(token)


def _has_roster(app):
    from .family import has_structured_roster
    try:
        return has_structured_roster(app)
    except AttributeError:          # a test stand-in without the roster columns
        return False


def _salary_with_roster(app, route=None):
    route = route if route is not None else getattr(app, 'income_route', '')
    return (route or '').strip() == 'salary' and _has_roster(app)


def earners_frozen(app):
    """True once the decision stamped the row (``earners_frozen_at`` set). From then on the list
    and the stamp never move again: not on a reopen, a cancelled reopen, an award revert or a
    second decision (review round 1). Read even inside ``derivation_off``."""
    return getattr(app, 'earners_frozen_at', None) is not None


def derives(app, route=None):
    """True when the earner list is worked out from the roster: the case is not decided, not
    stamped (``earners_frozen``: a reopened stamped case reads its stored list), the income route
    is salary (or ``route``, for a switch about to happen) and a structured roster is filled in. A
    row without a status (a test stand-in) reads its stored ticks."""
    from .family import DECIDED_STATUSES
    if _DERIVATION_OFF.get() or earners_frozen(app):
        return False
    status = getattr(app, 'status', None)
    if not isinstance(status, str) or not status or status in DECIDED_STATUSES:
        return False
    return _salary_with_roster(app, route)


def stamped(app):
    """True on a row the decision stamped (``earners_frozen_at`` set by the freeze). Off inside
    ``derivation_off``, like everything else here."""
    return not _DERIVATION_OFF.get() and getattr(app, 'earners_frozen_at', None) is not None


def frozen_off_salary(app):
    """True on a stamped row whose income route is not salary (review round 2, ruling Q1=A). Its
    frozen list is kept as stored, but nobody on it is read as a worker and none of their papers
    count, as before the engine fix, when the STR switch cleared the list. Back on salary, the
    frozen list reads again. Read even inside ``derivation_off``, like ``earners_frozen``."""
    return earners_frozen(app) and _stripped(getattr(app, 'income_route', '')) != 'salary'


def no_paper_fallback(app):
    """True when an empty earner list stays empty (no fall-back to tagged papers): a worked-out
    case, or a stamped one. An old decided row (no stamp) keeps the fall-back."""
    return derives(app) or stamped(app)


def paper_roles(app):
    """The roles whose tagged papers may count, or None when the old rule applies (every tagged
    paper counts). A worked-out case: the evidence list (workers only, review round 1: a
    pensioner's paper counts neither before nor after the decision). A stamped case: its frozen
    ``income_working_members`` list, read as stored, never worked out again; off the salary route
    (``frozen_off_salary``) nobody's papers."""
    if derives(app):
        return set(evidence_roles(app))
    if stamped(app):
        if frozen_off_salary(app):
            return set()
        stored = getattr(app, 'income_working_members', None)
        return {m for m in stored if m in EARNER_ROLES} if isinstance(stored, (list, tuple)) else set()
    return None


def _earner_kind(code):
    """'work', 'pension' or '' (does not earn) for one occupation code."""
    from .family import NON_EARNING
    if code == PENSION_OCCUPATION:
        return 'pension'
    if code and code not in NON_EARNING:
        return 'work'
    return ''


def _stripped(value):
    return value.strip() if isinstance(value, str) else ''


def _people(app):
    """Every person on the roster who earns, as ``(role, name, kind)`` in the income step's order.
    A brother or sister on "other" whose own words say they study is left out
    (``gaps.check2_entries``), and so is one on "other" when the student said a sibling studies
    and the role has no real job code (``gaps._studying_sibling_on_other``, request #864): we do
    not ask a student for a payslip. A pensioner is never left out that way, and neither is a
    worker with a payslip or EPF tagged to their role (``_has_pay_paper``, review round 1)."""
    from .income_engine.gaps import _entry_code, _studying_sibling_on_other, check2_entries
    out = []
    for role in ('father', 'mother'):
        kind = _earner_kind(_stripped(getattr(app, f'{role}_occupation', '')))
        if kind:
            out.append((role, _stripped(getattr(app, f'{role}_name', '')), kind))
    for role in ('guardian', 'brother', 'sister'):
        entries = check2_entries(app, role)
        codes = [_entry_code(e) for e in entries]
        studies = _studying_sibling_on_other(app, role, codes)
        for entry, code in zip(entries, codes):
            kind = _earner_kind(code)
            if kind == 'work' and studies and not _has_pay_paper(app, role):
                continue
            if kind:
                out.append((role, _stripped(entry.get('name')), kind))
    return out


def _has_pay_paper(app, role):
    """True when a live payslip or EPF is tagged to ``role``: that person works, whatever the
    student said about a sibling studying. False on a stand-in without documents."""
    from .document_snapshot import tagged_members
    try:
        return role in tagged_members(app, ('salary_slip', 'epf'))
    except (AttributeError, TypeError, ValueError):
        return False


def _roles(app, kinds):
    found = {role for role, _name, kind in _people(app) if kind in kinds}
    return [role for role in EARNER_ROLES if role in found]


def evidence_roles(app):
    """The roles who WORK, in the income step's order. Retired people are not here."""
    return _roles(app, ('work',))


def display_roles(app):
    """The evidence roles plus anyone retired, in the income step's order."""
    return _roles(app, ('work', 'pension'))


def household_earners(app):
    """``[{'role', 'name', 'kind'}]`` per person (kind 'work' or 'pension'; name '' when not
    given), or None when the list is not worked out for this case (``derives``)."""
    if not derives(app):
        return None
    return [{'role': role, 'name': name, 'kind': kind} for role, name, kind in _people(app)]


def _field(row, name):
    return row.get(name) if isinstance(row, dict) else getattr(row, name, None)


def _role_name(app, role):
    if role in ('father', 'mother'):
        return _stripped(getattr(app, f'{role}_name', ''))
    for member in getattr(app, 'other_family_members', None) or []:
        if isinstance(member, dict) and member.get('role') == role and _stripped(member.get('name')):
            return _stripped(member.get('name'))
    return ''


def archived_earners(app, documents=None):
    """``[{'role', 'name', 'document_ids'}]``: the live (not superseded) income papers and parent
    ICs tagged to a role that is NOT on the display list. ``name`` is '' when unknown. Only on a
    case whose list is worked out (``derives``); else ``[]``. ``documents`` may carry rows already
    loaded (dicts or objects), so the officer payload costs no extra query."""
    if not derives(app):
        return []
    if documents is None:
        from .document_snapshot import live_docs
        documents = live_docs(app, doc_types=ARCHIVE_PAPER_TYPES)
    shown = set(display_roles(app))
    found = {}
    for row in documents:
        role = _field(row, 'household_member') or ''
        if (role not in EARNER_ROLES or role in shown or _field(row, 'superseded_at')
                or _field(row, 'doc_type') not in ARCHIVE_PAPER_TYPES):
            continue
        found.setdefault(role, []).append(_field(row, 'id'))
    return [{'role': role, 'name': _role_name(app, role), 'document_ids': sorted(found[role])}
            for role in EARNER_ROLES if role in found]


def same_set(stored, derived):
    """True when the stored ticks hold the same people as ``derived`` (order and repeats aside).
    Then the stored value is kept as it is, so a fingerprint taken on it does not move."""
    if not isinstance(stored, (list, tuple)):
        return False
    return {m for m in stored if isinstance(m, str)} == set(derived)


def hashed_earners(app, stored):
    """What the verdict fingerprint hashes for ``income_working_members``: the stored value, or on
    a worked-out case the worked-out list (the stored value when it is the same set)."""
    if not derives(app):
        return stored
    derived = evidence_roles(app)
    return stored if same_set(stored, derived) else derived


def switch_members(app, route, members):
    """The value the route switch writes to ``income_working_members``. A stamped row keeps its
    stored list on either route (review round 1: the browser's ticks are ignored). Else the STR
    route clears it, a worked-out salary case keeps the stored value, and any other salary case
    takes the browser's ticks."""
    if earners_frozen(app) or (route == 'salary' and derives(app)):
        return app.income_working_members
    return list(members) if route == 'salary' else []


def freeze_earners_on_save(app, save_kwargs):
    """Called by ``ScholarshipApplication.save()`` just before it writes. When the save moves an
    undecided salary-route case with a roster into a decided status, write the worked-out evidence
    list into ``income_working_members`` (kept as it is when it is the same set) and stamp
    ``earners_frozen_at`` (now). Mutates ``save_kwargs``: when the caller passed ``update_fields``
    both columns are added to it, or the write would be lost. A new row, a save that does not
    write the status, a row that was already decided, or a row already stamped (a reopened case
    decided again) is left alone, so the stamp and the list never move again. Costs one query,
    and only on a save into a decided status."""
    from django.utils import timezone
    from .family import DECIDED_STATUSES
    if (app._state.adding or app.pk is None or earners_frozen(app)
            or (app.status or '') not in DECIDED_STATUSES):
        return
    fields = save_kwargs.get('update_fields')
    if fields is not None and 'status' not in fields:
        return
    if not _salary_with_roster(app):
        return
    old = type(app).objects.filter(pk=app.pk).values_list('status', flat=True).first()
    if old is None or old in DECIDED_STATUSES:
        return
    derived = evidence_roles(app)
    if not same_set(app.income_working_members, derived):
        app.income_working_members = derived
    app.earners_frozen_at = timezone.now()
    if fields is not None:
        added = [f for f in ('income_working_members', 'earners_frozen_at') if f not in fields]
        save_kwargs['update_fields'] = list(fields) + added
