"""Daily 'new-document-digest' (request #74): the "New on your cases" email to each case holder.

Chained after `results-overdue-flag` (Scheduler 08:00 MYT) by `CronRunView.AFTER`; no Scheduler entry of
its own. A second run the same Malaysian day sends nothing and is a good run
(`new_document_digest.send_daily`). A run BEFORE 08:00 MYT also sends nothing, but it FAILS (CommandError):
the host is a daily 08:00 job, so an earlier run means a wrong schedule, and the System health light must
show it rather than a quiet green. The host's own result never changes (`CronRunView._run_after`).
"""
from django.core.management.base import BaseCommand, CommandError

from apps.scholarship import new_document_digest

#: The failure the health row records for a run before 08:00 MYT. No personal data.
TOO_EARLY = 'new-document digest ran before 08:00 MYT: check the schedule'


class Command(BaseCommand):
    help = 'Send each case holder the daily "New on your cases" digest (once a Malaysian day, from 08:00).'

    def handle(self, *args, **options):
        result = new_document_digest.send_daily()
        if result.get('skipped') == 'before_08_00':
            raise CommandError(TOO_EARLY)
        self.stdout.write('new-document digest: ' + ', '.join(f'{k}={v}' for k, v in result.items()))
