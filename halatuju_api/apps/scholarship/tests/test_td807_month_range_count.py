"""TD-807: the counts-only dry run (``eval/td807_month_range_count``) on the TEST database only.
All values here are invented."""
import datetime
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship.eval import td807_month_range_count as m
from apps.scholarship.tests.factories import create_document, make_application

FEB_2026 = datetime.date(2026, 2, 10)


class TestFrozenOldParser(SimpleTestCase):
    def test_reproduces_the_bug_it_measures(self):
        self.assertEqual(m._old_parse('Dis 2025 - Jan 2026'), (2025, 1))
        self.assertEqual(m._old_parse('Mei 2026'), (2026, 5))
        self.assertEqual(m._old_parse('15.05.2026'), (2026, 5))
        self.assertIsNone(m._old_parse(''))


class TestCountsOnTheTestDatabase(TestCase):
    def test_counts_by_type_only(self):
        app = make_application()
        bill = {'billing_period': 'Dis 2025 - Jan 2026'}
        create_document(application=app, doc_type='water_bill', storage_path='x/w1',
                        vision_fields={'fields': bill})
        create_document(application=app, doc_type='electricity_bill', storage_path='x/e1',
                        vision_fields={'fields': {'billing_period': 'Mei 2025'}})
        create_document(application=app, doc_type='salary_slip', household_member='father', storage_path='x/s1',
                        vision_fields={'fields': {'period': 'Nov-Dis 2025'}})
        create_document(application=app, doc_type='salary_slip', household_member='father', storage_path='x/s2',
                        vision_fields={'fields': {'period': 'Dis 2025 - Jan 2026'}},
                        superseded_at=timezone.now())                        # superseded: skipped
        create_document(application=app, doc_type='epf', household_member='father', storage_path='x/p1',
                        vision_fields={'fields': {'last_contribution': 'Dis 2025 - Jan 2026'}})
        result = m.run_dry(FEB_2026, allow_sqlite=True)
        self.assertEqual(result['water_bill'], {'docs': 1, 'dated_old': 1, 'changed': 1, 'newer': 1,
                                                'older': 0, 'tier_changed': 1})  # stale -> current
        self.assertEqual(result['electricity_bill'].get('changed', 0), 0)
        self.assertEqual(result['salary_slip'], {'docs': 1, 'dated_old': 1, 'changed': 1, 'newer': 1,
                                                 'older': 0, 'tier_changed': 0})  # Nov -> Dec 2025
        self.assertEqual(result['epf']['tier_changed'], 1)                       # 13 months -> 1 month
        printed = m.render_counts(result)
        self.assertNotIn('2025', printed)                                         # counts only, no dates

    def test_runs_inside_the_read_only_rollback(self):
        seen = []

        class _Guard:
            def __init__(self, **kw):
                seen.append(kw)

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        with mock.patch('apps.scholarship.eval.offer_s4_dry_run.read_only_rollback', _Guard):
            m.run_dry(FEB_2026, allow_sqlite=True)
        self.assertEqual(seen, [{'allow_sqlite': True}])
