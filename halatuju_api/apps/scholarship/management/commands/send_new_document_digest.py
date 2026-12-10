"""Daily 'new-document-digest' (request #74): the "New on your cases" email to each case holder.

Chained after `results-overdue-flag` (Scheduler 08:00 MYT) by `CronRunView.AFTER`; no Scheduler entry of
its own. Safe to run any time: before 08:00 MYT, or a second time the same Malaysian day, it sends nothing
(`new_document_digest.send_daily`).
"""
from django.core.management.base import BaseCommand

from apps.scholarship import new_document_digest


class Command(BaseCommand):
    help = 'Send each case holder the daily "New on your cases" digest (once a Malaysian day, from 08:00).'

    def handle(self, *args, **options):
        result = new_document_digest.send_daily()
        self.stdout.write('new-document digest: ' + ', '.join(f'{k}={v}' for k, v in result.items()))
