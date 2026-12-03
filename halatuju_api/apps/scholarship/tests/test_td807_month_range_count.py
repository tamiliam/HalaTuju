"""TD-807: the counts-only dry run (``eval/td807_month_range_count``) on the TEST database only.
All values here are invented."""
import datetime
from types import SimpleNamespace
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


class TestRecencyMirror(SimpleTestCase):
    """``_recency`` with the engine's parser must equal ``freshness._income_doc_recency``: same fields,
    same order, so ``recency_changed`` measures exactly what dedup and promotion read."""

    CASES = [
        ('salary_slip', {'period': 'Dis 2025 - Jan 2026'}),
        ('salary_slip', {}),
        ('water_bill', {'bill_date': '18.04.2026', 'billing_period': 'Dis 2025 - Jan 2026'}),
        ('electricity_bill', {'billing_period': 'Mei 2026'}),
        ('epf', {'statement_date': 'Dis 2025 - Jan 2026', 'last_contribution': 'Mac 2026'}),
        ('epf', {'statement_date': 'tahun 2025'}),
        ('epf', {'year': '2024'}),
        ('epf', {}),
    ]   # the four types the dry run reads; STR recency is a year only, with no month parser

    def test_mirror_equals_the_engine_with_the_new_parser(self):
        for dt, fields in self.CASES:
            with self.subTest(dt=dt, fields=fields):
                doc = SimpleNamespace(doc_type=dt, vision_fields={'fields': fields})
                self.assertEqual(m._recency(dt, fields, m._parse_billing_month), m._income_doc_recency(doc))


class TestCountsOnTheTestDatabase(TestCase):
    def test_counts_by_type_only(self):
        app = make_application()
        bill = {'billing_period': 'Dis 2025 - Jan 2026'}
        create_document(application=app, doc_type='water_bill', storage_path='x/w1',
                        vision_fields={'fields': bill})
        create_document(application=app, doc_type='electricity_bill', storage_path='x/e1',
                        vision_fields={'fields': {'billing_period': 'Mei 2025'}})
        # Review round 1: the bill date wins for currency (no change there), but dedup / promotion
        # recency reads billing_period only, so recency moves.
        create_document(application=app, doc_type='electricity_bill', storage_path='x/e2',
                        vision_fields={'fields': {'bill_date': '18.01.2026', 'billing_period': 'Dis 2025 - Jan 2026'}})
        create_document(application=app, doc_type='salary_slip', household_member='father', storage_path='x/s1',
                        vision_fields={'fields': {'period': 'Nov-Dis 2025'}})
        create_document(application=app, doc_type='salary_slip', household_member='father', storage_path='x/s2',
                        vision_fields={'fields': {'period': 'Dis 2025 - Jan 2026'}},
                        superseded_at=timezone.now())                        # superseded: skipped
        create_document(application=app, doc_type='epf', household_member='father', storage_path='x/p1',
                        vision_fields={'fields': {'last_contribution': 'Dis 2025 - Jan 2026',
                                                  'statement_date': 'Dis 2025 - Jan 2026'}})
        create_document(application=app, doc_type='epf', household_member='mother', storage_path='x/p2',
                        vision_fields={'fields': {'statement_date': 'Dis 2025 - Jan 2026'}})   # recency only
        result = m.run_dry(FEB_2026, allow_sqlite=True)
        self.assertEqual(result['water_bill'], {'docs': 1, 'dated_old': 1, 'changed': 1, 'newer': 1,
                                                'older': 0, 'tier_changed': 1,         # stale -> current
                                                'recency_changed': 1})
        self.assertEqual(result['electricity_bill'], {'docs': 2, 'dated_old': 2, 'tier_changed': 0,
                                                      'recency_changed': 1})          # the e2 bill only
        self.assertEqual(result['salary_slip'], {'docs': 1, 'dated_old': 1, 'changed': 1, 'newer': 1,
                                                 'older': 0, 'tier_changed': 0,         # Nov -> Dec 2025
                                                 'recency_changed': 1})
        self.assertEqual(result['epf']['tier_changed'], 1)                       # 13 months -> 1 month
        self.assertEqual(result['epf']['changed'], 1)                            # last_contribution: p1 only
        self.assertEqual(result['epf']['recency_changed'], 2)                    # statement_date: p1 and p2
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
