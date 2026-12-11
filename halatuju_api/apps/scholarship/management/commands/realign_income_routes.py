"""Request #88 fix (owner, 2026-12-11): a one-off for the LEGACY cases stuck on the STR route.

Before request #88 Part 1, one tap on "I have an STR" put a case on the STR route with no STR on
file. Since Part 1 the guard refuses that, and the route rule (``income_route_follow``) is unchanged:
it moves a route only on a valid STR or on complete salary papers, so a case on STR with no STR and
an incomplete salary set stays on STR for ever. This command moves those cases to the salary route.

Selected: ``income_route='str'``, NO STR document of any kind on the case (live, staged while being
read, or replaced: any STR row means "has one" and the case is left alone), and not skipped by the
route-follow hook (``income_route_follow._skips``: finished, at or past award, decided and not
reopened). A selected case with no earner the salary route would read is listed apart, not moved.

Modes (counts and application ids only: no names, NRIC, emails, amounts or document text):
    python manage.py realign_income_routes              # COUNT ONLY (read-only)
    python manage.py realign_income_routes --dry-run    # + one line per case, old -> new route
    python manage.py realign_income_routes --apply      # switch them, one locked transaction each
Count and dry-run only SELECT: they never call the switch or anything that re-syncs asks or sends
mail, and they run in one transaction marked READ ONLY on PostgreSQL (transaction-scoped, never
session-level: safe through the Supabase pooler), rolled back.

--apply: each case is locked (``select_for_update``), read fresh and re-checked, then switched through
``assignment.switch_income_route`` (by ``realign_income_routes``), with the members the route-follow
hook would hand over (``_salary_members``; a stamped or worked-out row keeps its stored list,
``family_earners.switch_members``). The switch writes the ``income_route_switch`` log line and
re-syncs the asks; it sends no email itself and never changes a status. A re-synced case that gains a
student-visible ask is announced by the hourly query email (at most one email per case, and only with
CHECK2_STUDENT_QUERIES_ENABLED on). Idempotent: a switched case is no longer on STR.

Not filtered: a student's own switch to STR after consent (the Action Centre). The database keeps no
record of who switched (the ``income_route_switch`` line lives in Cloud Logging only), so the
consented cases are listed on their own line for the owner to check before --apply.
"""
import logging

from django.core.management.base import BaseCommand
from django.db import connection, transaction

from apps.scholarship import income_route_follow as follow
from apps.scholarship.models import ScholarshipApplication

logger = logging.getLogger(__name__)

BY = 'realign_income_routes'


def stuck_cases(queryset=None):
    """Open cases on the STR route with no STR document of any kind (by id)."""
    rows = queryset if queryset is not None else ScholarshipApplication.objects
    rows = rows.filter(income_route='str').exclude(documents__doc_type='str').order_by('id')
    return [app for app in rows if not follow._skips(app)]


def salary_members(application):
    """The members a switch to salary hands over, as the route-follow hook would ([] = none known)."""
    earners = follow._earners_if_salary(application)
    return follow._salary_members(application, earners, []) if earners else []


def survey():
    """Read-only: [(application, members)] for every selected case. Writes nothing."""
    return [(app, salary_members(app)) for app in stuck_cases()]


def _read_only_survey():
    with transaction.atomic():
        if connection.vendor == 'postgresql':
            with connection.cursor() as cur:
                cur.execute('SET TRANSACTION READ ONLY')
        rows = survey()
        transaction.set_rollback(True)
    return rows


def _may_email(application):
    """Could a re-sync on this case raise an ask the student is emailed about? (upper bound)"""
    from apps.scholarship.services import auto_queries_allowed
    return auto_queries_allowed(application)


def switch_one(application_id):
    """Lock, re-check and switch one case. Returns True when it moved. Never raises."""
    from apps.scholarship.services import assignment
    token = follow._FOLLOWING.set(True)    # the hook's own re-entry guard
    try:
        with transaction.atomic():
            fresh = stuck_cases(ScholarshipApplication.objects.select_for_update().filter(pk=application_id))
            members = salary_members(fresh[0]) if fresh else []
            if not members:
                return False
            assignment.switch_income_route(fresh[0], route='salary', members=members, by=BY)
            return True
    except Exception:
        logger.exception('realign_income_routes failed app=%s', application_id)
        return False
    finally:
        follow._FOLLOWING.reset(token)


class Command(BaseCommand):
    help = ('Request #88 fix: legacy cases on the STR route with no STR document at all move to the '
            'salary route. Count only by default (read-only); --dry-run adds one line per case '
            '(read-only); --apply writes.')

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run', action='store_true',
                          help='One line per selected case, old -> new route (read-only).')
        mode.add_argument('--apply', action='store_true',
                          help='Switch them, one locked transaction per case.')

    def handle(self, *args, **opts):
        rows = _read_only_survey()
        moving = [app for app, members in rows if members]
        no_earner = [app.id for app, members in rows if not members]
        mode = 'APPLY' if opts['apply'] else ('DRY-RUN' if opts['dry_run'] else 'COUNT ONLY')
        say = self.stdout.write
        say(f'realign_income_routes: {mode}; selected={len(rows)} would-switch={len(moving)} '
            f'no-earner={len(no_earner)}')
        say(f'  would switch str -> salary: {[app.id for app in moving]}')
        say(f'  left on STR (no earner known): {no_earner}')
        say('  consented (a deliberate switch to STR is possible; not recorded in the database): '
            f'{[app.id for app in moving if app.profile_completed_at is not None]}')
        emails = [app.id for app in moving if _may_email(app)]
        say(f'  ask emails on --apply, upper bound (at most one each, hourly query email): '
            f'{len(emails)} {emails}')
        if opts['dry_run']:
            for app in moving:
                say(f'  application {app.id}: str -> salary')
        if not opts['apply']:
            say('  nothing written (read-only; --apply to write)')
            return
        switched = [app.id for app in moving if switch_one(app.id)]
        say(f'  switched={len(switched)} {switched}')
        say(f'  not switched on the locked re-check: {[a.id for a in moving if a.id not in switched]}')
