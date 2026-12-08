"""Family list P2: the first Check 2 sync after go-live, with no student notices (owner D5), and the
day-7 catch-up (review round 3 must-fix, owner ruling A).

    python manage.py family_quiet_sync                 # says how many it would sync; writes nothing
    python manage.py family_quiet_sync --apply         # syncs every undecided, submitted application
    python manage.py family_quiet_sync --apply --ids 12,40
    python manage.py family_quiet_sync --catch-up            # the day-7 catch-up: counts and ids only
    python manage.py family_quiet_sync --catch-up --apply    # the day-7 catch-up: writes

Each application goes through the normal ``sync_check2_queries`` inside
``family_asks.quiet_sync()``: asks are raised, re-opened and resolved as usual. A sync that raised
only FAMILY asks (``family_asks.FAMILY_ASK_CODES``) leaves the notify stamp alone, so the hourly
sweep does not email the student about them; a sync that also raised any other ask clears it as
always (review round 1: that ask is news). (A student who was never emailed at all is still emailed
once by the sweep, as always.) A decided application is skipped. Prints counts and ids only: the
rows synced, and with ``--apply`` the notify stamps cleared (compare it with go-live step 5).

With ``--catch-up`` it does NOT sync. It selects the old cases whose family ask is still open on or
after the day-7 line (``family_catch_up.py`` holds the rule) and, with ``--apply``, clears each one's
notify stamp and stamps ``family_catch_up_at``, so the next hourly sweep sends the normal email once.
Before the day-7 line it selects nobody and writes nothing. It sends no mail itself. Its dry run
also splits the cases by go-live (review round 4, S1): asks first raised on or after go-live versus
only before it. The second group is NOT "already emailed" (review round 5): it also holds asks that
go-live re-opened silently in the quiet days, so leaving it out with ``--ids`` can miss an email.

Every run first prints what ``CHECK2_STUDENT_QUERIES_ENABLED`` reads in THIS process, ON or OFF
(review round 4, M1). The release-decisions job does not carry the service's value, so go-live
steps 4 and 8 set it on the execution. OFF prints a STOP line. The sync's ``--apply`` with OFF is
REFUSED before it writes anything (review round 5: with OFF a non-family ask is raised without
clearing its notify stamp, and a second run cannot repair that, because the ask then exists).
``--switch-off-ok`` lets it run, only when the SERVICE itself reads OFF; it then prints a WARNING
after the counts.

    python manage.py family_quiet_sync --apply --switch-off-ok   # only when the service reads OFF

Run each only with the owner's yes, after its dry run, through the release-decisions job args
override (CLAUDE.md, How a change reaches production, item 12), with the switch override of
docs/deployment.md, Family list go-live, steps 4 and 8.
"""
from django.core.management.base import BaseCommand, CommandError

SWITCH_LINE = 'Student query switch CHECK2_STUDENT_QUERIES_ENABLED reads {} in this process.'
SWITCH_STOP = ('STOP: the switch is OFF here. If the halatuju-api service reads ON, this job execution '
               'is missing the override (docs/deployment.md, Family list go-live, steps 4 and 8): run it '
               'again with --update-env-vars=CHECK2_STUDENT_QUERIES_ENABLED=<service value>.')
SYNC_OFF_REFUSED = ('REFUSED: --apply does not run with the switch OFF. Nothing was synced and nothing was '
                    'written. Run it again with the override. Only if the halatuju-api service itself reads '
                    'OFF, add --switch-off-ok.')
SYNC_OFF_WARNING = ('WARNING: --apply ran with the switch OFF. A non-family ask this run raised did NOT '
                    'clear its notify stamp, so the hourly sweep will not email that student about it, and the '
                    'cleared count above is not a real count. Stop and ask before anything else.')
CATCH_UP_OFF_WARNING = ('WARNING: --apply ran with the switch OFF: nobody was caught up and nothing was '
                        'written. Run it again with the override.')


def _quiet_sync_ids(raw):
    try:
        return [int(x) for x in (raw or '').split(',') if x.strip()]
    except ValueError:
        raise CommandError('--ids takes whole numbers separated by commas, e.g. --ids 12,40')


class Command(BaseCommand):
    help = 'Run the Check 2 query sync on undecided applications without re-notifying students.'

    def add_arguments(self, parser):
        parser.add_argument('--ids', default='', help='Only these application ids (comma list).')
        parser.add_argument('--apply', action='store_true', help='Really sync (else: count only).')
        parser.add_argument('--catch-up', action='store_true',
                            help='Run only the day-7 catch-up (no sync); with --apply it writes.')
        parser.add_argument('--switch-off-ok', action='store_true',
                            help='Let the sync --apply run with the student-query switch OFF '
                                 '(only when the service itself reads OFF).')

    def _say_switch(self):
        """Review round 4, M1: what the switch reads here, and a STOP line when it is OFF."""
        from apps.scholarship.family_catch_up import switch_is_on
        on = switch_is_on()
        self.stdout.write(SWITCH_LINE.format('ON' if on else 'OFF'))
        if not on:
            self.stdout.write(SWITCH_STOP)
        return on

    def handle(self, *args, **options):
        ids = _quiet_sync_ids(options['ids'])
        on = self._say_switch()
        if options['catch_up']:
            return self._catch_up(ids, options['apply'], on)
        from apps.scholarship.check2_queries import quiet_sync, sync_check2_queries
        from apps.scholarship.family import DECIDED_STATUSES
        from apps.scholarship.models import ScholarshipApplication

        qs = (ScholarshipApplication.objects.exclude(status__in=DECIDED_STATUSES)
              .filter(profile_completed_at__isnull=False).order_by('id'))
        if ids:
            qs = qs.filter(id__in=ids)
        found = list(qs.values_list('id', flat=True))
        if not options['apply']:
            self.stdout.write(f'Would sync {len(found)} applications quietly (no --apply: nothing written).')
            return
        if not on and not options['switch_off_ok']:
            # Review round 5: refuse BEFORE the first write. With the switch OFF a non-family ask is
            # raised without clearing its notify stamp; a re-run cannot repair it (the ask exists).
            raise CommandError(SYNC_OFF_REFUSED)
        synced, cleared = [], []
        with quiet_sync():
            for app in qs.iterator():
                stamped_before = app.query_raised_notified_at is not None
                sync_check2_queries(app)
                synced.append(app.id)
                if stamped_before and not qs.model.objects.filter(
                        pk=app.pk, query_raised_notified_at__isnull=False).exists():
                    cleared.append(app.id)
        # Review round 2 (fix 4): the rows really synced, and the notify stamps the run cleared (a
        # non-family ask is news, so the sweep will email those students). Ids only, never personal data.
        self.stdout.write(f'Synced {len(synced)} applications quietly; ids={",".join(map(str, synced))}')
        self.stdout.write(f'Cleared {len(cleared)} notify stamps; ids={",".join(map(str, cleared))}')
        if not on:
            self.stdout.write(SYNC_OFF_WARNING)

    def _catch_up(self, ids, apply, on):
        """Review round 3 must-fix (owner ruling A): counts and application ids only."""
        from apps.scholarship import family_catch_up as cu
        if apply:
            reason, done = cu.apply_catch_up(ids)
        else:
            reason, apps = cu.catch_up_candidates(ids)
            done = [app.id for app in apps]
        if reason == cu.NOT_YET:
            self.stdout.write(f'Catch-up: the day-7 line ({cu.day_seven_line().isoformat()}) is not reached '
                              'yet. Nobody is selected; nothing written.')
        elif reason == cu.SWITCHED_OFF:
            self.stdout.write('Catch-up: student query emails are switched off in this process '
                              '(CHECK2_STUDENT_QUERIES_ENABLED). Nobody is selected; nothing written.')
        elif apply:
            self.stdout.write(f'Caught up {len(done)} applications (notify stamp cleared, catch-up stamped); '
                              f'ids={",".join(map(str, done))}')
        else:
            self.stdout.write(f'Would catch up {len(done)} applications (no --apply: nothing written); '
                              f'ids={",".join(map(str, done))}')
            new, old = cu.by_go_live(apps)
            self.stdout.write(f'Of these, {len(new)} have a family ask first raised on or after go-live '
                              f'(most likely no email of its own yet); ids={",".join(map(str, new))}')
            self.stdout.write(f'and {len(old)} have only family asks first raised before go-live (emailed '
                              'the normal way then, OR re-opened silently in the quiet days with no email; '
                              'the code cannot tell these apart, so leaving them out with --ids can miss an '
                              f'email); ids={",".join(map(str, old))}')
        if apply and not on:
            self.stdout.write(CATCH_UP_OFF_WARNING)
