"""Family list P2: a READ-ONLY dry run of the earner list worked out from Your story.

Run before go-live (plan section 6, "Before go-live"; old plan section 3(c)):

    python manage.py family_earners_dry_run            # every undecided application
    python manage.py family_earners_dry_run --ids 12,40

In production it runs through the release-decisions job args override (CLAUDE.md, How a change
reaches production, item 12), run by the lead.

It prints COUNTS AND APPLICATION IDS ONLY: never a name, IC, email or phone. Roles (father, mother,
guardian, brother, sister) and ask codes are not personal data.

For each application whose list is worked out (bucket B) it prints one line: the stored ticks
against the worked-out list, who owes proof before and after, the Check 2 asks before and after,
the income verdict before and after, and the student-visible tickets before and after (the
verdict's unresolved ticketable codes in ``resolution.STUDENT_DOC_REQUEST_CODES``). "Before" is read with derivation switched off
(``family_earners.derivation_off``), which is exactly how the code read the case before this change,
and inside ``family_earners.before_job_split``, so a plain retired or unable parent's #117 pension
ask (and his EPF ask) shows in "before" as on live, and its removal shows in "after".

Owner ruling "old b" (8 Dec 2026): bucket L counts the cases submitted before
``family_asks.FAMILY_TICKS_KEPT_BEFORE`` whose retired or unable member is kept as on live
(``family_earners.kept_as_live``), and M those of them whose kept member has a tagged income paper.
Bucket N counts the ``profile_complete``, ``interviewing`` and ``interviewed`` cases that would get
a NEW student ticket that is not a family ask; an ``N id=.. new_tickets=[..]`` line names its codes. Bucket O counts the drafts
(no ``profile_completed_at``, status in ``str_route._PRE_SUBMIT_STATUSES``) whose earner list
(``effective_working_members``) changes against the derivation switched off; an ``O id=..`` line
gives the earners and the submit blocker codes (``services.blockers.income_doc_blockers``) before
and after, and bucket P counts the drafts that gain at least one new blocker code.

It writes nothing. Every reader it calls is meant to be pure, and on top of that the whole run sits
in a transaction that is always rolled back, so even a reader that wrote by mistake leaves no trace.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

#: The buckets of the old plan (section 3(a)), computed here in Python, so the real
#: ``says_studying`` rule runs (the SQL could not run it; that was bucket H's reason).
BUCKETS = (
    ('A', 'undecided applications (only these can change)'),
    ('B', 'of A: salary route with a roster, the list is worked out'),
    ('C', 'of B: the worked-out list is not the same set as the ticks'),
    ('D', 'of B: someone ticked today leaves the list (their pay stops counting)'),
    ('E', 'of B: someone not ticked today joins the list (new upload slots)'),
    ('F', 'of B: the worked-out list is empty (income_incomplete at submit)'),
    ('G', 'of B: a plain retired or unable person (no pension, no allowance) is on the list '
          '(old case, live ticks name him)'),
    ('H', 'of A: a brother or sister on "other"'),
    ('I', 'of B: papers that would be archived (n counts papers)'),
    ('J', 'of I: payslips and EPF, which move the income sum (n counts papers)'),
    ('L', 'of B: case submitted before the cut-off with a retired or unable member kept as on live '
          '(owner ruling old b)'),
    ('M', 'of L: the kept member has a tagged income paper (payslip, EPF or income support paper)'),
    ('N', 'of B: profile_complete, interviewing or interviewed cases with a NEW student ticket '
          'that is not a family ask'),
    ('O', 'of B: drafts (not submitted) whose earner list changes'),
    ('P', 'of O: drafts that gain at least one new submit blocker code'),
)
_INCOME_PAPERS = ('salary_slip', 'epf', 'income_support_doc')
_PAY_PAPERS = ('salary_slip', 'epf')
#: Bucket N: the submitted, undecided statuses whose student can be sent a new ticket (review round 2).
_SUBMITTED_STATUSES = ('profile_complete', 'interviewing', 'interviewed')


def _dry_run_ids(raw):
    try:
        return [int(x) for x in (raw or '').split(',') if x.strip()]
    except ValueError:
        raise CommandError('--ids takes whole numbers separated by commas, e.g. --ids 12,40')


def _bracketed(items):
    return '[' + ','.join(items) + ']'


def _ticks(app):
    stored = app.income_working_members
    return [m for m in stored if isinstance(m, str)] if isinstance(stored, list) else []


def _reading(app):
    """Who owes proof, the Check 2 asks, the income verdict and the student-visible tickets (the
    verdict's unresolved ticketable codes in ``STUDENT_DOC_REQUEST_CODES``), as plain codes."""
    from apps.scholarship.check2_queries import _gap_sets
    from apps.scholarship.income_engine import income_requirements
    from apps.scholarship.income_open_reason import CARD_ONLY
    from apps.scholarship.resolution import STUDENT_DOC_REQUEST_CODES, _ticketable_unresolved
    from apps.scholarship.verdict_engine import build_verdict
    owed = [b['member'] for b in income_requirements(app).get('members') or []]
    gaps, proof = _gap_sets(app)
    verdict = next((f.get('status') or '-' for f in build_verdict(app) if f.get('fact') == 'income'), '-')
    tickets = sorted(c for c, info in _ticketable_unresolved(app).items()
                     if c in STUDENT_DOC_REQUEST_CODES and not info.get(CARD_ONLY))
    return owed, sorted(gaps | proof), verdict, tickets


def _draft_change(app):
    """For a draft (no ``profile_completed_at``, status in ``_PRE_SUBMIT_STATUSES``) whose earner list
    changes against the derivation switched off: ``(earners_before, earners_after, blockers_before,
    blockers_after)`` as plain role lists and codes; else None. Each side reads a fresh row."""
    from apps.scholarship.family_earners import before_job_split, derivation_off
    from apps.scholarship.income_engine.relationships import effective_working_members
    from apps.scholarship.income_engine.str_route import _PRE_SUBMIT_STATUSES
    from apps.scholarship.models import ScholarshipApplication
    from apps.scholarship.services.blockers import income_doc_blockers
    if app.profile_completed_at is not None or app.status not in _PRE_SUBMIT_STATUSES:
        return None
    with derivation_off(), before_job_split():
        row = ScholarshipApplication.objects.get(pk=app.pk)
        earners_before = effective_working_members(row)
        blockers_before = income_doc_blockers(row)
    row = ScholarshipApplication.objects.get(pk=app.pk)
    earners_after = effective_working_members(row)
    if set(earners_before) == set(earners_after):
        return None
    return earners_before, earners_after, blockers_before, income_doc_blockers(row)


def _benefit_earner(app, derived=()):
    """True when a plain retired or unable member (``family.BENEFIT_OCC``) is on the earner list
    (``derived``). Since the job-list split (owner 9 Dec 2026) that happens only on a case submitted
    before the cut-off whose live ticks name him (owner ruling "old b"); "Retired, gets a pension"
    and "Unable to work, gets an allowance" are ordinary earners and do not mark this bucket."""
    from apps.scholarship.family_earners import _benefit_roles
    return bool(_benefit_roles(app) & set(derived))


def _sibling_on_other(app):
    return any(isinstance(m, dict) and m.get('role') in ('brother', 'sister')
               and (m.get('occupation') or '') == 'other'
               for m in (app.other_family_members or []))


class Command(BaseCommand):
    help = ('Read-only: counts and ids of the applications whose earner list the family list '
            'change would work out from Your story, with the asks and income verdict before and after.')

    def add_arguments(self, parser):
        parser.add_argument('--ids', default='', help='Only these application ids (comma list).')

    def handle(self, *args, **options):
        ids = _dry_run_ids(options['ids'])
        with transaction.atomic():
            try:
                self._run(ids)
            finally:
                transaction.set_rollback(True)

    def _run(self, ids):
        from apps.scholarship.document_snapshot import tagged_members
        from apps.scholarship.family import DECIDED_STATUSES
        from apps.scholarship.family_asks import FAMILY_ASK_CODES
        from apps.scholarship.family_earners import (
            EARNER_ROLES, archived_earners, before_job_split, derivation_off, derives, evidence_roles,
            kept_as_live)
        from apps.scholarship.models import ResolutionItem, ScholarshipApplication

        qs = ScholarshipApplication.objects.exclude(status__in=DECIDED_STATUSES).order_by('id')
        if ids:
            qs = qs.filter(id__in=ids)
        found = {key: [] for key, _label in BUCKETS}
        lines, new_tickets, drafts = [], [], []
        for app in qs.iterator():
            found['A'].append(app.id)
            if _sibling_on_other(app):
                found['H'].append(app.id)
            if not derives(app):
                continue
            found['B'].append(app.id)
            stored, derived, kept = _ticks(app), evidence_roles(app), kept_as_live(app)
            marks = []
            for key, hit in (('C', set(stored) != set(derived)), ('D', set(stored) - set(derived)),
                             ('E', set(derived) - set(stored)), ('F', not derived),
                             ('G', _benefit_earner(app, derived))):
                if hit:
                    found[key].append(app.id)
                    marks.append(key)
            if kept:
                found['L'].append(app.id)
                if kept & set(tagged_members(app, _INCOME_PAPERS)):
                    found['M'].append(app.id)
            papers = [i for row in archived_earners(app) for i in row['document_ids']]
            if papers:
                found['I'].extend(papers)
                pay = list(app.documents.filter(id__in=papers, doc_type__in=_PAY_PAPERS)
                           .values_list('id', flat=True))
                found['J'].extend(sorted(pay))
            after = _reading(app)
            with derivation_off(), before_job_split():     # review round 2 (S3): as on live today
                before = _reading(ScholarshipApplication.objects.get(pk=app.pk))
            fresh = sorted(set(after[3]) - set(before[3]) - FAMILY_ASK_CODES)
            if app.status in _SUBMITTED_STATUSES and fresh:
                found['N'].append(app.id)
                new_tickets.append(f'N id={app.id} new_tickets={_bracketed(fresh)}')
            change = _draft_change(app)
            if change:
                found['O'].append(app.id)
                if set(change[3]) - set(change[2]):
                    found['P'].append(app.id)
                drafts.append(f'O id={app.id} earners_before={_bracketed(change[0])} '
                              f'earners_after={_bracketed(change[1])} '
                              f'blockers_before={_bracketed(change[2])} blockers_after={_bracketed(change[3])}')
            # The stored ticks may hold free text (an old row, a hand edit): print roles only, never
            # a word the student typed (review round 1: counts, ids and roles only).
            shown = [m for m in stored if m in EARNER_ROLES]
            lines.append(
                f'id={app.id} buckets={_bracketed(marks)} stored={_bracketed(shown)} derived={_bracketed(derived)} '
                f'owed_before={_bracketed(before[0])} owed_after={_bracketed(after[0])} '
                f'asks_before={_bracketed(before[1])} asks_after={_bracketed(after[1])} '
                f'income_verdict={before[2]}->{after[2]} archived_papers={len(papers)} '
                f'tickets_before={_bracketed(before[3])} tickets_after={_bracketed(after[3])}')

        out = self.stdout
        out.write('Family list dry run (read-only; counts and ids only).')
        for key, label in BUCKETS:
            out.write(f'{key} n={len(found[key])} ids={_bracketed(str(i) for i in found[key])}  {label}')
        open_asks = {}
        for code, app_id in (ResolutionItem.objects.filter(
                application_id__in=found['A'], fact='income', status='open')
                .values_list('code', 'application_id').order_by('code', 'application_id')):
            open_asks.setdefault(code, []).append(app_id)
        out.write(f'K open income asks today, per code: {len(open_asks)} codes')
        for code, app_ids in open_asks.items():
            out.write(f'K {code} n={len(app_ids)} ids={_bracketed(str(i) for i in app_ids)}')
        for line in new_tickets + drafts:
            out.write(line)
        out.write('Per application (bucket B):')
        for line in lines:
            out.write(line)
