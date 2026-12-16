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

ONE list comes out of the roster (``evidence_roles``): everyone who earns. Owner ruling 8 Dec 2026:
a retired member, or one unable to work (``family.BENEFIT_OCC``), is an earner like any other: the
same card, the same slots and the same rules as a worker, exactly as when a student ticks them on
the live income step. There is no separate pension track. The list is shown to the student, decides
which papers count and which are archived, and feeds the payslip asks and the salary figures.

A paper tagged to someone NOT on the list is "archived" (``archived_earners``): kept, never deleted,
but not used.

Nothing here is imported at module level from the rest of the app, so the model can import this
file without a loop.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone as _tz

#: The five roles the income step uses, in its own order.
EARNER_ROLES = ('father', 'mother', 'guardian', 'brother', 'sister')
#: The papers that can be archived when their person leaves the earner list.
ARCHIVE_PAPER_TYPES = ('salary_slip', 'epf', 'income_support_doc', 'parent_ic')
#: The one occupation served with the display label 'pension' (the web shows "(Retired)"). A label
#: only: since the job-list split (owner 9 Dec 2026) it is "Retired, gets a pension", an earner like
#: any other. Plain 'retired' ("Retired, no pension") is not an earner.
PENSION_OCCUPATION = 'retired_pension'
#: The kind a plain retired or unable member (``family.BENEFIT_OCC``) carried before the job-list
#: split. Read only on a case submitted before go-live whose live ticks name him (owner ruling
#: "old b"), so such a case reads exactly as before.
_OLD_BENEFIT_KIND = {'retired': 'pension', 'unable': 'work'}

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


_BEFORE_JOB_SPLIT = ContextVar('family_earners_before_job_split', default=False)


@contextmanager
def before_job_split():
    """Inside this block every case reads the job-list split's gates (owner 9 Dec 2026) as live does
    today, before the split: as if submitted before the cut-off (``reads_before_job_split``). Only
    the dry run's "before" reading enters it (review round 2, S3); ``derivation_off`` alone does
    not, so the replay lens is untouched. Safe across threads."""
    token = _BEFORE_JOB_SPLIT.set(True)
    try:
        yield
    finally:
        _BEFORE_JOB_SPLIT.reset(token)


def reads_before_job_split(app):
    """True on a case submitted before the cut-off (``submitted_before_cut_off``), or inside
    ``before_job_split``: the #117 pension ask and the plain retired / unable EPF ask stay as live."""
    return _BEFORE_JOB_SPLIT.get() or submitted_before_cut_off(app)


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


def _derives_on_roster(app, route=None):
    """``derives`` without the old-case empty-ticks exception (``reads_as_live``): the case is not
    decided, not stamped, the route is salary (or ``route``) and a structured roster is filled in.
    The route switch asks this, so a switch is judged on the family details."""
    from .family import DECIDED_STATUSES
    if _DERIVATION_OFF.get() or earners_frozen(app):
        return False
    status = getattr(app, 'status', None)
    if not isinstance(status, str) or not status or status in DECIDED_STATUSES:
        return False
    return _salary_with_roster(app, route)


def derives(app, route=None):
    """True when the earner list is worked out from the roster: the case is not decided, not
    stamped (``earners_frozen``: a reopened stamped case reads its stored list), the income route
    is salary (or ``route``, for a switch about to happen) and a structured roster is filled in. A
    row without a status (a test stand-in) reads its stored ticks. An old case with a retired or
    unable member and NO stored ticks on the salary route reads exactly as live (``reads_as_live``,
    review round 2 of owner ruling "old b")."""
    return _derives_on_roster(app, route) and not reads_as_live(app)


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


def frozen_earners_as_if_salary(app):
    """Request #88 Part 2, Rule 3: a stamped row's frozen list read as if the row were on the salary
    route, in the income step's order; [] on a row that is not stamped. Read only by the route-follow
    check (``income_route_follow``), so a stamped row moved to STR can come back to salary once its
    salary papers are complete. Read-only: every other reader of a stamped STR row (``working_members``,
    ``paper_roles``, the verdict) still reads nobody (``frozen_off_salary``).

    It leaves out ``kept_as_live`` on purpose: it answers "who must have salary papers", not "whose
    papers count". It asks ``earners_frozen`` (not ``derives``), so it also reads inside
    ``derivation_off``, the same as ``frozen_off_salary``. A stored [] (the family had no earner) reads
    [], and the route-follow check never moves a row to salary on an empty list."""
    stored = getattr(app, 'income_working_members', None)
    if not earners_frozen(app) or not isinstance(stored, (list, tuple)):
        return []
    return [role for role in EARNER_ROLES if role in stored]


def no_paper_fallback(app):
    """True when an empty earner list stays empty (no fall-back to tagged papers): a worked-out
    case, or a stamped one. An old decided row (no stamp) keeps the fall-back."""
    return derives(app) or stamped(app)


def paper_roles(app):
    """The roles whose tagged papers may count, or None when the old rule applies (every tagged
    paper counts). A worked-out case: the earner list (``evidence_roles``), the same people the
    decision freezes, so a paper counts the same before and after the decision. A stamped case: its frozen
    ``income_working_members`` list, read as stored, never worked out again; off the salary route
    (``frozen_off_salary``) nobody's papers. Either way the papers of a retired or unable member
    kept as on live on an old case (``kept_as_live``, owner ruling "old b") count, as on live."""
    if derives(app):
        return set(evidence_roles(app)) | kept_as_live(app)
    if stamped(app):
        if frozen_off_salary(app):
            return set()
        stored = getattr(app, 'income_working_members', None)
        roles = {m for m in stored if m in EARNER_ROLES} if isinstance(stored, (list, tuple)) else set()
        return roles | kept_as_live(app)
    return None


def _earner_kind(code):
    """'work', 'pension' or '' (not an earner) for one occupation code. Job-list split (owner
    9 Dec 2026): every code outside ``family.NON_EARNING`` earns, the three "not working, has
    income" codes included; plain 'retired' and 'unable' (no pension, no allowance) do not. The
    kind is a display label only: 'pension' for ``retired_pension`` (the web shows "(Retired)"),
    'work' for the rest, ``unable_allowance`` and ``unemployed_recent`` included."""
    from .family import NON_EARNING
    if code == PENSION_OCCUPATION:
        return 'pension'
    if code and code not in NON_EARNING:
        return 'work'
    return ''


def _stripped(value):
    return value.strip() if isinstance(value, str) else ''


def _people(app, kept=None):
    """``(role, name, kind)`` per earner: ``_people_marked`` without its last item."""
    return [(role, name, kind) for role, name, kind, _old in _people_marked(app, kept)]


def _people_marked(app, kept=None):
    """``(role, name, kind, old_kind)`` per earner, ``old_kind`` True only when the kind came from
    the "old b" lookup (``_OLD_BENEFIT_KIND``) for a plain retired or unable member. See ``_people``.

    Every person on the roster who earns, as ``(role, name, kind)`` in the income step's order.
    A brother or sister on "other" whose own words say they study is left out
    (``gaps.check2_entries``), and so is one on "other" when the student said a sibling studies
    and the role has no real job code (``gaps._studying_sibling_on_other``, request #864): we do
    not ask a student for a payslip. Only an entry on "other" is left out that way: a retired or
    unable member never is, and neither is a worker with a payslip or EPF tagged to their role
    (``_has_pay_paper``, review round 1). On a case submitted before the cut-off, a retired or
    unable member that live does not name is left out (``kept_as_live``, owner ruling "old b"),
    and every role live names stays on (``_old_reading``: a ticked homemaker too, as on live).
    ``kept`` overrides the kept-off roles (``switch_roles`` passes every retired or unable role
    to read the workers alone); it also skips the live-named roles."""
    from .family import BENEFIT_OCC
    from .income_engine.gaps import _entry_code, _studying_sibling_on_other, check2_entries
    if kept is None:
        kept, named = _old_reading(app)
    else:
        named = set()
    def kind_of(role, code):
        # Job-list split: a plain retired or unable member is not an earner, save on an old case
        # whose live ticks name him (owner ruling "old b"): there he keeps the kind he had before.
        # Returns (kind, old_kind): old_kind True only for that lookup (review round 1, F2).
        kind = _earner_kind(code)
        if not kind and code in BENEFIT_OCC and role in named and role not in kept:
            return _OLD_BENEFIT_KIND[code], True
        return kind, False

    out = []
    for role in ('father', 'mother'):
        code = _stripped(getattr(app, f'{role}_occupation', ''))
        kind, old_kind = kind_of(role, code)
        if kind and not (code in BENEFIT_OCC and role in kept):
            out.append((role, _stripped(getattr(app, f'{role}_name', '')), kind, old_kind))
    for role in ('guardian', 'brother', 'sister'):
        entries = check2_entries(app, role)
        codes = [_entry_code(e) for e in entries]
        studies = _studying_sibling_on_other(app, role, codes)
        for entry, code in zip(entries, codes):
            kind, old_kind = kind_of(role, code)
            if code == 'other' and studies and not _has_pay_paper(app, role):
                continue
            if kind and not (code in BENEFIT_OCC and role in kept):
                out.append((role, _stripped(entry.get('name')), kind, old_kind))
    listed = {person[0] for person in out}
    added = [(role, _role_name(app, role), 'work', False) for role in EARNER_ROLES
             if role in named and role not in listed]
    if not added:
        return out
    return sorted(out + added, key=lambda person: EARNER_ROLES.index(person[0]))


def _benefit_roles(app):
    """The roles with a retired or unable member (``family.BENEFIT_OCC``) on the roster."""
    from .family import BENEFIT_OCC
    from .income_engine.gaps import _entry_code
    found = {role for role in ('father', 'mother')
             if _stripped(getattr(app, f'{role}_occupation', '')) in BENEFIT_OCC}
    for member in getattr(app, 'other_family_members', None) or []:
        if (isinstance(member, dict) and member.get('role') in ('guardian', 'brother', 'sister')
                and _entry_code(member) in BENEFIT_OCC):
            found.add(member['role'])
    return found


def submitted_before_cut_off(app):
    """True on an OLD case for owner ruling "old b": the FIRST submit date (``first_submitted_at``,
    else ``profile_completed_at``) strictly before ``family_asks.FAMILY_TICKS_KEPT_BEFORE`` (read at
    call time), or a legacy row: neither stamp but a status past ``str_route._PRE_SUBMIT_STATUSES``.
    A draft never sent (no stamp, status submitted or shortlisted) is new. A case that was
    sent back by the student's own edit (a rule removed on 13 Dec 2026; a few rows remain) kept its first
    submit date, so it stays old or new as it was first sent, and a re-submit does not move it
    (``keep_first_submit``)."""
    from . import family_asks
    from .income_engine.str_route import _PRE_SUBMIT_STATUSES
    submitted = getattr(app, 'first_submitted_at', None) or getattr(app, 'profile_completed_at', None)
    if submitted is None:
        status = getattr(app, 'status', None)
        return isinstance(status, str) and bool(status) and status not in _PRE_SUBMIT_STATUSES
    return submitted < family_asks.FAMILY_TICKS_KEPT_BEFORE


def keep_first_submit(app):
    """Copy ``profile_completed_at`` into ``first_submitted_at`` when that is empty and the stamp is
    set; return True when it wrote (the caller adds the field to ``update_fields``). The one home of
    the rule: the submit (``confirmation.confirm_profile``) calls it after stamping. Nothing ever clears the
    field."""
    if getattr(app, 'first_submitted_at', None) is not None or app.profile_completed_at is None:
        return False
    app.first_submitted_at = app.profile_completed_at
    return True


def kept_as_live(app):
    """Owner ruling "old b" (8 Dec 2026): "A case submitted before go-live keeps its stored ticks
    for retired/unable members; the new rule applies to new and draft cases only."

    The set of roles whose retired or unable member (``family.BENEFIT_OCC``) is kept exactly as live
    reads it today, because live does not name them as earners. Empty unless the case is old
    (``submitted_before_cut_off``). "Live" is the same row read with
    the derivation off (``relationships.effective_working_members``: the stored ticks, or when they
    are empty live's own fall-back to tagged papers and the roster); on a stamped row it is the
    frozen list, which holds the same retired or unable members. Such a member is left off the
    earner list (``_people``), and his tagged papers are not archived and count where live counts
    them (``paper_roles``, ``archived_earners``), before and after the decision. Role-level, like
    the ticks. Workers, drafts and new cases are never touched (the 37a8ee990 rule)."""
    return _old_reading(app)[0]


def pension_sum_roles(app, members):
    """TD-1174 (a), owner ruling "pc1" (16 Dec 2026): a pension counts as income, like a payslip. The roles
    kept as on live on an old case (``kept_as_live``: a plain retired or unable member the stored ticks leave
    out) that are not in ``members`` and hold a live payslip-slot paper tagged to them (the pension
    statement sits in that slot), or an EPF statement that is no figure for him (``pension_epf_skipped``, so
    the card's sum waits on him as the officer's total does), in the income step's order. Added into the
    after-submit household SUM only (the card's Within limit and the verdict's over-the-line test), read
    exactly like a payslip earner's amount (``earner_monthly_income``): a paper not read, or still being
    read, leaves the sum unknown or waiting, as a payslip does. No earner card, no IC or Relationship ask,
    no Check 1 route. Empty wherever ``_pension_rule_reads`` is False (not yet submitted, decided before
    ``PENSION_RULE_FROM``, ``derivation_off``); kept through a later decision and stamp. Off the salary route a role whose reading would take an untagged paper (no named earner, or the named
    earner himself: ``identity_checks._cluster_docs``) is left out, so a blank-tagged slip is never his.
    A new case or a draft has no ``kept_as_live`` role, so it reads exactly as before."""
    if not _pension_rule_reads(app):
        return []
    kept = kept_as_live(app) - set(members or ())
    earner = _stripped(getattr(app, 'income_earner', ''))
    if _stripped(getattr(app, 'income_route', '')) != 'salary':
        kept = kept - {earner} if earner else set()
    if not kept:
        return []
    from .document_snapshot import tagged_members
    from .income_engine.identity_checks import _cluster_docs
    from .income_engine.salary_figures import _doc_fields
    slips = set(tagged_members(app, ('salary_slip',)))
    return [role for role in EARNER_ROLES if role in kept and (role in slips or any(
        pension_epf_skipped(app, role, _doc_fields(e)) for e in _cluster_docs(app, role, 'epf')))]


#: TD-1174: the pension rule reads on a row decided from this time on. Read at call time (tests patch it).
#: The v3.2.0 release time (17 Dec 2026 11:00 MYT train); rows decided between this value and the deploy change once at deploy.
PENSION_RULE_FROM = datetime(2026, 12, 17, 3, 0, tzinfo=_tz.utc)
#: The marks a decision leaves on a row. Not ``verdict_decided_at``: it is set before QC.
_DECISION_STAMPS = ('earners_frozen_at', 'recommended_at', 'rejected_at', 'awarded_at', 'active_at',
                    'maintenance_at', 'closed_at', 'expired_at')


def _before_pension_rule(mark):
    """A decision mark before ``PENSION_RULE_FROM``; one that is no comparable time reads as before."""
    try:
        return not isinstance(mark, datetime) or mark < PENSION_RULE_FROM
    except TypeError:                           # a naive time
        return True


def _pension_rule_reads(app):
    """True where owner ruling "pc1" (TD-1174) moves the income figures: a case submitted
    (``profile_completed_at`` set), with a status, outside ``derivation_off``, and not decided before
    ``PENSION_RULE_FROM``. Off when any decision mark (``_DECISION_STAMPS``) falls before it, so a row
    decided before the change reads as today, even once reopened; off on a decided status with no dated
    mark. On otherwise, through QC accept and the stamp, so the decision moves neither the household sum
    nor the need band (Family ruling A)."""
    from .family import DECIDED_STATUSES
    status = getattr(app, 'status', None)
    if (_DERIVATION_OFF.get() or getattr(app, 'profile_completed_at', None) is None
            or not isinstance(status, str) or not status):
        return False
    marks = [m for m in (getattr(app, name, None) for name in _DECISION_STAMPS) if m is not None]
    if not marks:
        return status not in DECIDED_STATUSES
    return not any(_before_pension_rule(m) for m in marks)


#: The jobs whose income is a pension or an allowance (job-list split, owner 9 Dec 2026).
_PENSION_JOBS = frozenset({PENSION_OCCUPATION, 'unable_allowance'})


def pension_epf_skipped(app, member, fields):
    """TD-1174 (b), the old TD-959, owner ruling "pc1" (16 Dec 2026): True when ``fields`` (an EPF statement
    read) shows no employer ("No. Majikan 000000000", ``salary_figures.epf_no_employer``) and ``member`` is
    retired or unable to work, so the statement says nothing of his pension or allowance. Such a member is
    one whose every roster job (``family._roster_occupations``) is ``retired_pension`` or ``unable_allowance``,
    or, on a case first sent before the cut-off (``submitted_before_cut_off``), a plain ``retired`` or
    ``unable`` (``family.BENEFIT_OCC``: there the old job words read "Retired / pensioner"). Then the EPF
    gives him no income figure (``amounts.earner_monthly_income``) and shows no income
    (``income_shown``, ``evidence._member_has_epf_value``): he falls to a declared amount or unknown, and
    his pension statement is asked for. False everywhere ``_pension_rule_reads`` is False, so a draft, a
    case not yet submitted, a row decided before ``PENSION_RULE_FROM`` (even once reopened) and
    ``derivation_off`` read exactly as before; a row decided from then on keeps it through the decision
    and the stamp. A no-employer EPF still reads RM0 for every other job, ``unemployed_recent`` included."""
    from .income_engine.salary_figures import epf_no_employer
    if not epf_no_employer(fields or {}) or not _pension_rule_reads(app):
        return False
    from .family import BENEFIT_OCC, _roster_occupations
    try:
        codes = _roster_occupations(app, _stripped(member)) if _stripped(member) else None
    except (AttributeError, TypeError):        # a junk roster entry reads as before (``freshness``)
        return False
    jobs = _PENSION_JOBS | (BENEFIT_OCC if submitted_before_cut_off(app) else frozenset())
    return bool(codes) and all(code in jobs for code in codes)


def _old_case_with_benefit(app):
    """True on an old case (``submitted_before_cut_off``) with a retired or unable member."""
    return submitted_before_cut_off(app) and bool(_benefit_roles(app))


def _old_reading(app):
    """``(kept, named)`` for owner ruling "old b": ``named`` the earner roles live names on this
    row, ``kept`` the retired or unable roles live does not name (``kept_as_live``). Both empty
    unless the case is old and has a retired or unable member. "Live" is the frozen list on a
    stamped row, else ``effective_working_members`` with the derivation off."""
    if not _old_case_with_benefit(app):
        return set(), set()
    if earners_frozen(app):
        stored = getattr(app, 'income_working_members', None)
        named = set(stored) if isinstance(stored, (list, tuple)) else set()
    else:
        from .income_engine.relationships import effective_working_members
        with derivation_off():
            named = set(effective_working_members(app))
    named = {role for role in named if role in EARNER_ROLES}
    return _benefit_roles(app) - named, named


def reads_as_live(app):
    """True on an unstamped old case with a retired or unable member whose stored ticks name no
    one (review round 2, owner ruling "old b"). Live reads such a case through its own empty-ticks
    path (``relationships.working_members`` gives ``[]``), so every reader (submit blockers, the
    income shown, the STR roster, the per-capita figure) must read it the same way: ``derives`` is
    False here and the decision does not freeze it (``freeze_earners_on_save``)."""
    if earners_frozen(app) or not _old_case_with_benefit(app):
        return False
    stored = getattr(app, 'income_working_members', None)
    return not (isinstance(stored, (list, tuple)) and any(m in EARNER_ROLES for m in stored))


def _has_pay_paper(app, role):
    """True when a live payslip or EPF is tagged to ``role``: that person works, whatever the
    student said about a sibling studying. False on a stand-in without documents."""
    from .document_snapshot import tagged_members
    try:
        return role in tagged_members(app, ('salary_slip', 'epf'))
    except (AttributeError, TypeError, ValueError):
        return False


def evidence_roles(app):
    """The roles of everyone who earns (``_people``), in the income step's order. A retired or
    unable member is here like any worker (owner ruling 8 Dec 2026)."""
    found = {role for role, _name, _kind in _people(app)}
    return [role for role in EARNER_ROLES if role in found]


def household_earners(app):
    """``[{'role', 'name', 'kind'}]`` per person (name '' when not given), or None when the list is
    not worked out for this case (``derives``). ``kind`` is a display label only ('pension' for a
    retired member, 'work' for everyone else); every person here is an earner on the same rules.

    Review round 1 (F2): ``kept_label: True`` is added (and only then; absent means False) on a
    person whose kind came from the "old b" lookup, a plain retired or unable member on an old
    case whose live ticks name him. ``kind`` stays as it is (it chooses the paper asked); the web
    then shows the words live showed for him ("Retired / pensioner"), not "Retired, gets a
    pension", which his own answer ("Retired, no pension") contradicts."""
    if not derives(app):
        return None
    out = []
    for role, name, kind, old_kind in _people_marked(app):
        person = {'role': role, 'name': name, 'kind': kind}
        if old_kind:
            person['kept_label'] = True
        out.append(person)
    return out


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
    ICs tagged to a role that is NOT on the earner list (nor kept as on live, ``kept_as_live``,
    owner ruling "old b"). ``name`` is '' when unknown. Only on a
    case whose list is worked out (``derives``); else ``[]``. ``documents`` may carry rows already
    loaded (dicts or objects), so the officer payload costs no extra query."""
    if not derives(app):
        return []
    if documents is None:
        from .document_snapshot import live_docs
        documents = live_docs(app, doc_types=ARCHIVE_PAPER_TYPES)
    shown = set(evidence_roles(app)) | kept_as_live(app)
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


def switch_is_worked_out(app):
    """True when a switch to the salary route is judged on the family details (the case is
    undecided, unstamped and has a structured roster): ``derives`` for the salary route, without
    the old-case empty-ticks exception (``reads_as_live``)."""
    return _derives_on_roster(app, route='salary')


def switch_roles(app, members):
    """The earner list a switch to the salary route gives (review round 2, Fix A of owner ruling
    "old b"). A new case: the worked-out list (``evidence_roles``); the browser's ticks are not
    read. An old case with a retired or unable member: everyone the family details show working,
    plus the ticks the student sends now, limited to roles that are retired or unable in the
    family details. A tick for any other role adds no one."""
    if not _old_case_with_benefit(app):
        return evidence_roles(app)
    benefit = _benefit_roles(app)
    workers = {role for role, _name, _kind in _people(app, kept=benefit)}
    ticked = {m for m in members or [] if isinstance(m, str)} & benefit
    return [role for role in EARNER_ROLES if role in workers | ticked]


def switch_members(app, route, members):
    """The value the route switch writes to ``income_working_members``. A stamped row keeps its
    stored list on either route (review round 1: the browser's ticks are ignored). Else the STR
    route clears it. A worked-out salary case keeps the stored value, except an old case with a
    retired or unable member, which stores ``switch_roles`` (the ticks it keeps, review round 2).
    Any other salary case takes the browser's ticks."""
    if earners_frozen(app):
        return app.income_working_members
    if route == 'salary' and switch_is_worked_out(app):
        if _old_case_with_benefit(app):
            return switch_roles(app, members)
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
    if not _salary_with_roster(app) or reads_as_live(app):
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
