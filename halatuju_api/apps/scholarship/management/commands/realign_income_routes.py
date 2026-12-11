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
    ... --application <id> [--application <id> ...]     # any mode, limited to these ids (at most 20)
With ``--application`` the same selection and guards apply; each named id that is not selected prints
why (not found, not on str, finished or decided, has an STR, no earner).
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
consented cases are listed on their own line for the owner to check before --apply. Likewise a case
already in a reviewer's hands (status ``interviewing``, or reopened) is listed on its own line, not left out.

The student-query switch (review of request #88 fix, finding 1; the pattern of ``family_quiet_sync``):
every run first prints what ``CHECK2_STUDENT_QUERIES_ENABLED`` reads in THIS process, ON or OFF. The
release-decisions job does not carry the service's value, and with OFF the re-sync raises new asks
without clearing the notify stamp (``bump_query_notify_on_new_item``), so an already-emailed student
is never told. OFF prints a STOP line, and --apply with OFF is REFUSED before it writes anything.
``--switch-off-ok`` lets it run, only when the SERVICE itself reads OFF; it then prints a WARNING.
Runbook: docs/deployment.md, "Request #88: realign_income_routes".

--apply ends with three lists: switched, not switched on the locked re-check (refused), and errored
(the switch raised; logged with the application id and the error's type only, never its message,
which can carry row data).
"""
import logging

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.scholarship import income_route_follow as follow
from apps.scholarship.models import ScholarshipApplication

logger = logging.getLogger(__name__)

BY = 'realign_income_routes'
MOVED, REFUSED, ERROR = 'moved', 'refused', 'error'

SWITCH_LINE = 'Student query switch CHECK2_STUDENT_QUERIES_ENABLED reads {} in this process.'
SWITCH_STOP = ('STOP: the switch is OFF here. If the halatuju-api service reads ON, this job execution '
               'is missing the override (docs/deployment.md, Request #88: realign_income_routes): run it '
               'again with --update-env-vars=CHECK2_STUDENT_QUERIES_ENABLED=<service value>.')
APPLY_OFF_REFUSED = ('REFUSED: --apply does not run with the switch OFF. Nothing was switched and nothing '
                     'was written. Run it again with the override. Only if the halatuju-api service itself '
                     'reads OFF, add --switch-off-ok.')
APPLY_OFF_WARNING = ('WARNING: --apply ran with the switch OFF. A new ask this run raised did NOT clear its '
                     'notify stamp, so a student already emailed is not told about it, and the ask-email line '
                     'above is not a real bound. Stop and ask before anything else.')


def stuck_cases(queryset=None):
    """Open cases on the STR route with no STR document of any kind (by id)."""
    rows = queryset if queryset is not None else ScholarshipApplication.objects
    rows = rows.filter(income_route='str').exclude(documents__doc_type='str').order_by('id')
    return [app for app in rows if not follow._skips(app)]


def salary_members(application):
    """The members a switch to salary hands over, as the route-follow hook would ([] = none known)."""
    earners = follow._earners_if_salary(application)
    return follow._salary_members(application, earners, []) if earners else []


MAX_IDS = 20


def survey(ids=None):
    """Read-only: [(application, members)] for every selected case (only ``ids`` when given)."""
    scope = ScholarshipApplication.objects.filter(pk__in=ids) if ids else None
    return [(app, salary_members(app)) for app in stuck_cases(scope)]


def why_not(application_id):
    """Why a named id is not selected (read-only), or None when it is."""
    row = ScholarshipApplication.objects.filter(pk=application_id).first()
    if row is None:
        return 'not found'
    if (row.income_route or '').strip() != 'str':
        return 'not on str'
    if follow._skips(row):
        return 'finished or decided'
    if row.documents.filter(doc_type='str').exists():
        return 'has an STR'
    return None


def _read_only_survey(ids=None):
    """(rows, {id: reason}) for the named ids not selected; one rolled-back READ ONLY transaction."""
    with transaction.atomic():
        if connection.vendor == 'postgresql':
            with connection.cursor() as cur:
                cur.execute('SET TRANSACTION READ ONLY')
        rows = survey(ids)
        found = {app.id: members for app, members in rows}
        reasons = {i: (why_not(i) or 'no earner') for i in (ids or []) if not found.get(i)}
        transaction.set_rollback(True)
    return rows, reasons


def _may_email(application):
    """Could a re-sync on this case raise an ask the student is emailed about? (upper bound)"""
    from apps.scholarship.services import auto_queries_allowed
    return auto_queries_allowed(application)


def in_reviewer_hands(application):
    """Already with a reviewer: interviewing, or reopened (listed before --apply, never left out)."""
    return application.status == 'interviewing' or application.decision_reopened_at is not None


def switch_one(application_id):
    """Lock, re-check and switch one case: MOVED, REFUSED (the re-check says no) or ERROR. Never raises."""
    from apps.scholarship.services import assignment
    token = follow._FOLLOWING.set(True)    # the hook's own re-entry guard
    try:
        with transaction.atomic():
            fresh = stuck_cases(ScholarshipApplication.objects.select_for_update().filter(pk=application_id))
            members = salary_members(fresh[0]) if fresh else []
            if not members:
                return REFUSED
            assignment.switch_income_route(fresh[0], route='salary', members=members, by=BY)
            return MOVED
    except Exception as e:
        # The id and the error's type only: a database error's message can carry row data.
        logger.warning('realign_income_routes: could not switch app=%s (%s)', application_id, type(e).__name__)
        return ERROR
    finally:
        follow._FOLLOWING.reset(token)


def switch_is_on():
    """What ``CHECK2_STUDENT_QUERIES_ENABLED`` reads in THIS process (the job may differ from the service)."""
    from apps.scholarship.family_catch_up import switch_is_on as _on
    return _on()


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
        parser.add_argument('--application', action='append', type=int, metavar='ID',
                            help=f'Limit any mode to this application id (repeatable, at most {MAX_IDS}).')
        parser.add_argument('--switch-off-ok', action='store_true',
                            help='Let --apply run with the student-query switch OFF '
                                 '(only when the service itself reads OFF).')

    def handle(self, *args, **opts):
        ids = sorted(set(opts.get('application') or []))
        if len(ids) > MAX_IDS:
            raise CommandError(f'--application: at most {MAX_IDS} ids (got {len(ids)}).')
        rows, reasons = _read_only_survey(ids)
        moving = [app for app, members in rows if members]
        no_earner = [app.id for app, members in rows if not members]
        mode = 'APPLY' if opts['apply'] else ('DRY-RUN' if opts['dry_run'] else 'COUNT ONLY')
        say = self.stdout.write
        on = switch_is_on()
        say(SWITCH_LINE.format('ON' if on else 'OFF'))
        if not on:
            say(SWITCH_STOP)
        say(f'realign_income_routes: {mode}; selected={len(rows)} would-switch={len(moving)} '
            f'no-earner={len(no_earner)}')
        say(f'  would switch str -> salary: {[app.id for app in moving]}')
        say(f'  left on STR (no earner known): {no_earner}')
        say('  consented (a deliberate switch to STR is possible; not recorded in the database): '
            f'{[app.id for app in moving if app.profile_completed_at is not None]}')
        say("  in a reviewer's hands (interviewing, or reopened; not left out): "
            f'{[app.id for app, _ in rows if in_reviewer_hands(app)]}')
        emails = [app.id for app in moving if _may_email(app)]
        say(f'  ask emails on --apply, upper bound (at most one each, hourly query email): '
            f'{len(emails)} {emails}')
        for app_id, reason in reasons.items():
            say(f'  application {app_id}: not selected ({reason})')
        if opts['dry_run']:
            for app in moving:
                say(f'  application {app.id}: str -> salary')
        if not opts['apply']:
            say('  nothing written (read-only; --apply to write)')
            return
        if not on and not opts['switch_off_ok']:
            raise CommandError(APPLY_OFF_REFUSED)    # before the first write
        results = {app.id: switch_one(app.id) for app in moving}
        switched = [i for i, r in results.items() if r == MOVED]
        say(f'  switched={len(switched)} {switched}')
        say(f'  not switched on the locked re-check: {[i for i, r in results.items() if r == REFUSED]}')
        errored = [i for i, r in results.items() if r == ERROR]
        say(f'  errored={errored}')
        if not on:
            say(APPLY_OFF_WARNING)
        if errored:    # review round 2: a failed case fails the job execution, not only a log line
            raise CommandError(f'{len(errored)} case(s) errored: {errored}')
