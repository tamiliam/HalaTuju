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
and the income verdict before and after. "Before" is read with derivation switched off
(``family_earners.derivation_off``), which is exactly how the code read the case before this change.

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
    ('G', 'of B: a retired or unable person is on the list (an earner like any other)'),
    ('H', 'of A: a brother or sister on "other"'),
    ('I', 'of B: papers that would be archived (n counts papers)'),
    ('J', 'of I: payslips and EPF, which move the income sum (n counts papers)'),
)
_PAY_PAPERS = ('salary_slip', 'epf')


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
    """Who owes proof, the Check 2 asks and the income verdict, as plain codes."""
    from apps.scholarship.check2_queries import _gap_sets
    from apps.scholarship.income_engine import income_requirements
    from apps.scholarship.verdict_engine import build_verdict
    owed = [b['member'] for b in income_requirements(app).get('members') or []]
    gaps, proof = _gap_sets(app)
    verdict = next((f.get('status') or '-' for f in build_verdict(app) if f.get('fact') == 'income'), '-')
    return owed, sorted(gaps | proof), verdict


def _benefit_earner(app):
    """True when a retired or unable member (``family.BENEFIT_OCC``) is on the roster. Every such
    member is on the earner list (owner ruling 8 Dec 2026)."""
    from apps.scholarship.family import BENEFIT_OCC
    codes = [app.father_occupation, app.mother_occupation] + [
        m.get('occupation') for m in (app.other_family_members or [])
        if isinstance(m, dict) and m.get('role') in ('guardian', 'brother', 'sister')]
    return any(isinstance(c, str) and c.strip() in BENEFIT_OCC for c in codes)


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
        from apps.scholarship.family import DECIDED_STATUSES
        from apps.scholarship.family_earners import (
            EARNER_ROLES, archived_earners, derivation_off, derives, evidence_roles)
        from apps.scholarship.models import ResolutionItem, ScholarshipApplication

        qs = ScholarshipApplication.objects.exclude(status__in=DECIDED_STATUSES).order_by('id')
        if ids:
            qs = qs.filter(id__in=ids)
        found = {key: [] for key, _label in BUCKETS}
        lines = []
        for app in qs.iterator():
            found['A'].append(app.id)
            if _sibling_on_other(app):
                found['H'].append(app.id)
            if not derives(app):
                continue
            found['B'].append(app.id)
            stored, derived = _ticks(app), evidence_roles(app)
            marks = []
            for key, hit in (('C', set(stored) != set(derived)), ('D', set(stored) - set(derived)),
                             ('E', set(derived) - set(stored)), ('F', not derived),
                             ('G', _benefit_earner(app))):
                if hit:
                    found[key].append(app.id)
                    marks.append(key)
            papers = [i for row in archived_earners(app) for i in row['document_ids']]
            if papers:
                found['I'].extend(papers)
                pay = list(app.documents.filter(id__in=papers, doc_type__in=_PAY_PAPERS)
                           .values_list('id', flat=True))
                found['J'].extend(sorted(pay))
            after = _reading(app)
            with derivation_off():
                before = _reading(ScholarshipApplication.objects.get(pk=app.pk))
            # The stored ticks may hold free text (an old row, a hand edit): print roles only, never
            # a word the student typed (review round 1: counts, ids and roles only).
            shown = [m for m in stored if m in EARNER_ROLES]
            lines.append(
                f'id={app.id} buckets={_bracketed(marks)} stored={_bracketed(shown)} derived={_bracketed(derived)} '
                f'owed_before={_bracketed(before[0])} owed_after={_bracketed(after[0])} '
                f'asks_before={_bracketed(before[1])} asks_after={_bracketed(after[1])} '
                f'income_verdict={before[2]}->{after[2]} archived_papers={len(papers)}')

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
        out.write('Per application (bucket B):')
        for line in lines:
            out.write(line)
