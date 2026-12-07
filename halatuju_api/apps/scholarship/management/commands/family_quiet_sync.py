"""Family list P2: the first Check 2 sync after go-live, with no student notices (owner D5).

    python manage.py family_quiet_sync                 # says how many it would sync; writes nothing
    python manage.py family_quiet_sync --apply         # syncs every undecided, submitted application
    python manage.py family_quiet_sync --apply --ids 12,40

Each application goes through the normal ``sync_check2_queries`` inside
``family_asks.quiet_sync()``: asks are raised, re-opened and resolved as usual. A sync that raised
only FAMILY asks (``family_asks.FAMILY_ASK_CODES``) leaves the notify stamp alone, so the hourly
sweep does not email the student about them; a sync that also raised any other ask clears it as
always (review round 1: that ask is news). (A student who was never emailed at all is still emailed
once by the sweep, as always.) A decided application is skipped. Prints counts and ids only: the
rows synced, and with ``--apply`` the notify stamps cleared (compare it with go-live step 4).
Run it only with the owner's yes, after the dry run (``family_earners_dry_run``), through the
release-decisions job args override (CLAUDE.md, How a change reaches production, item 12).
"""
from django.core.management.base import BaseCommand, CommandError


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

    def handle(self, *args, **options):
        from apps.scholarship.check2_queries import quiet_sync, sync_check2_queries
        from apps.scholarship.family import DECIDED_STATUSES
        from apps.scholarship.models import ScholarshipApplication

        qs = (ScholarshipApplication.objects.exclude(status__in=DECIDED_STATUSES)
              .filter(profile_completed_at__isnull=False).order_by('id'))
        ids = _quiet_sync_ids(options['ids'])
        if ids:
            qs = qs.filter(id__in=ids)
        found = list(qs.values_list('id', flat=True))
        if not options['apply']:
            self.stdout.write(f'Would sync {len(found)} applications quietly (no --apply: nothing written).')
            return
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
