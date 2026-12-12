"""S6e part 1a-C2 (plan 3a): the programme Overview's "Scholars" section (`overview_scholars.py`).

Pinned:
  * every tile's count equals the Scholars list's `count` for the filter the tile carries (the list's own
    rules, through both endpoints);
  * the section is served only with the Scholars key; row 2 ("Mentoring") only with the Mentoring read;
    a mentor-only reader gets no Overview at all;
  * the Not met label: the scope's one rhythm (a 30-day intake against the default 60), else None;
  * a named gift or round narrows every tile's filter (`programme` code, `intake` YEAR).
Placeholders only — no real person's details.
"""
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import mentor_desk, mentoring, overview_scholars, programme_overview
from apps.scholarship.models import MentorAssignment, ResultsExpectation, ScholarshipApplication, SemesterResult
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_cohort, make_student
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor

OVERVIEW = '/api/v1/admin/scholarship/programme-overview/'
LIST = '/api/v1/admin/scholarship/scholars/'
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


def ago(days):
    return timezone.localdate() - timedelta(days=days)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.app = _scholar(student=make_student(name='SCHOLAR AAA'))      # a mentor 100 days, never met
        self.org = self.app.owning_organisation
        self.lead = make_admin('org_admin', owning_org=self.org)
        self.mine = make_mentor(self.org, 'Mentor A', email='mentor.a@example.invalid')
        self.assign(self.app, self.mine, since=100)

    def assign(self, app, mentor, since=0):
        mentoring.assign(self.lead, app, mentor, email_student=False)
        if since:
            MentorAssignment.objects.filter(application=app, ended_at__isnull=True).update(
                started_at=timezone.now() - timedelta(days=since))
        mail.outbox.clear()

    def scholar(self, name, mentor=None, **over):
        app = _scholar(cohort=over.pop('cohort', self.app.cohort), student=make_student(name=name), **over)
        if mentor is not None:
            self.assign(app, mentor, since=100)
        return app

    def section(self, who, query=''):
        r = authed_client(who).get(OVERVIEW + query)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def scope(self):
        return ScholarshipApplication.objects.filter(owning_organisation=self.org)


class TestTilesCountWhatTheListShows(_Base):
    def setUp(self):
        super().setUp()
        self.scholar('SCHOLAR BBB', self.mine, maintenance_substate='probation')
        self.scholar('SCHOLAR CCC', self.mine, maintenance_substate='on_hold')
        self.scholar('SCHOLAR DDD', maintenance_substate='ready_to_close')           # no mentor
        low = self.scholar('SCHOLAR EEE', self.mine)
        SemesterResult.objects.create(application=low, semester='Sem 1', cgpa=Decimal('1.50'),
                                      review_status='accepted')
        late = self.scholar('SCHOLAR FFF', self.mine)
        ResultsExpectation.objects.create(application=late, term_index=1, term_starts_on=ago(300),
                                          term_ends_on=ago(200), due_on=ago(180))
        recent = self.scholar('SCHOLAR GGG', self.mine)
        mentor_desk.log_own_session(mentoring._login(self.mine), recent.id, met_on=ago(10), mode='video',
                                    notes='Placeholder.')

    def test_each_tile_equals_the_filtered_lists_count(self):
        self.assertTrue(mentoring.may_read_mentoring(self.lead))
        body = self.section(self.lead)
        self.assertIn('scholars', body['sections'])
        tiles = [*body['scholars']['scholars'], *body['scholars']['mentoring']['tiles']]
        self.assertEqual([t['key'] for t in tiles], [*overview_scholars.ROW_SCHOLARS, *overview_scholars.ROW_MENTORING])
        for tile in tiles:
            with self.subTest(tile=tile['key']):
                self.assertEqual(tile['filter'], {**overview_scholars.ROW_SCHOLARS,
                                                  **overview_scholars.ROW_MENTORING}[tile['key']])
                listed = authed_client(self.lead).get(LIST, tile['filter']).json()['count']
                self.assertEqual(tile['count'], listed)
        counts = {t['key']: t['count'] for t in tiles}
        self.assertEqual(counts, {'in_programme': 7, 'on_track': 4, 'probation': 1, 'on_hold': 1,
                                  'ready_to_close': 1, 'below_minimum': 1, 'results_overdue': 1,
                                  'no_mentor': 1, 'asked_for_help': 0, 'mentor_concerned': 0, 'not_met': 5})
        self.assertEqual(body['scholars']['mentoring']['days'], 60)


class TestWhoSeesIt(_Base):
    def test_no_scholars_key_no_section(self):
        money_only = make_admin('admin', owning_org=self.org, permissions=['see_all', 'spending'])
        self.assertFalse(overview_scholars.opens(money_only))
        body = self.section(money_only)
        self.assertNotIn('scholars', body['sections'])
        self.assertNotIn('scholars', body)

    def test_without_the_mentoring_read_row_two_is_absent(self):
        viewer = make_admin('qc', owning_org=self.org, permissions=['see_all', 'qc', 'scholars'], pre_s4=True)
        self.assertFalse(mentoring.may_read_mentoring(viewer))
        section = self.section(viewer)['scholars']
        self.assertNotIn('mentoring', section)
        self.assertEqual(section['scholars'][0], {'key': 'in_programme', 'count': 1, 'filter': {}})

    def test_a_mentor_only_reader_gets_no_section(self):
        login = mentoring._login(self.mine)
        self.assertFalse(overview_scholars.opens(login))
        self.assertNotIn('scholars', programme_overview.sections_for(login))
        r = authed_client(login).get(OVERVIEW)
        self.assertTrue(r.status_code == 403 or 'scholars' not in r.json(), r.status_code)


class TestNotMetLabel(_Base):
    def days(self):
        return overview_scholars.scholars_section(self.scope(), self.lead)['mentoring']['days']

    def test_a_30_day_intake_against_the_default_60(self):
        self.assertEqual(self.days(), 60)
        monthly = make_cohort(owning_organisation=self.org, mentor_meet_every_days=30)
        type(self.app).objects.filter(pk=self.app.pk).update(cohort=monthly)
        self.assertEqual(self.days(), 30)
        # 100 days without a meeting: not met against 30 too.
        section = overview_scholars.scholars_section(self.scope(), self.lead)
        self.assertEqual(section['mentoring']['tiles'][-1]['count'], 1)
        self.scholar('SCHOLAR BBB', self.mine)                                    # the 60-day intake
        self.assertIsNone(self.days())                                            # "Not met on time"

    def test_an_empty_scope_reads_the_default(self):
        section = overview_scholars.scholars_section(ScholarshipApplication.objects.none(), self.lead)
        self.assertEqual(section['mentoring']['days'], 60)
        self.assertEqual({t['count'] for t in section['scholars'] + section['mentoring']['tiles']}, {0})


class TestNarrowing(TestCase):
    def test_a_named_gift_or_round_narrows_every_filter(self):
        gift = SimpleNamespace(code='gift-x')
        round_ = SimpleNamespace(year=2026, programme=gift)
        self.assertEqual(overview_scholars._narrowing(None, None), {})
        self.assertEqual(overview_scholars._narrowing(gift, None), {'programme': 'gift-x'})
        self.assertEqual(overview_scholars._narrowing(gift, round_), {'programme': 'gift-x', 'intake': '2026'})
        self.assertEqual(overview_scholars._narrowing(None, round_), {'programme': 'gift-x', 'intake': '2026'})
