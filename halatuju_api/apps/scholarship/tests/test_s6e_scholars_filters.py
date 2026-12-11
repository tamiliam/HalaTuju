"""S6e part 1a-A (plan 3a): the Scholars list's new filters, sorts and mentoring columns, through the endpoint.

Pinned:
  * filters — Intake (`?intake=`), Results (`?standing=` each word, the organisation's own lines), Mentor
    (`?mentor=`, an admin's only: a mentor-only caller's is ignored), the meeting rhythm (`?rhythm=`
    meeting_due / first_meeting / not_met) and a mentor's Mentoring filter limited to "Asked for help";
  * sorts — year / -year and met / -met, and due for a mentor;
  * the rhythm reads the cohort's `mentor_meet_every_days`: a 30-day intake against the default 60;
  * PRIVACY (Wipe Guard): a mentor's `last_met` is their OWN meetings only — two mentors in turn prove a previous
    mentor's meeting reaches neither the row, the met sort nor the rhythm filter; an admin's follows the current
    assignment; an ended mentor sees nothing; a mentor never gets the status; an admin without the Mentoring
    read loses the columns and the met sort;
  * the mentor file serves `next_due` and their own `last_met`.
Placeholders only — no real person's details.
"""
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models import OrganisationConfiguration
from apps.scholarship import mentor_desk, mentoring, scholars_filters
from apps.scholarship.models import MentorAssignment, ResultsExpectation, SemesterResult
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_cohort, make_student
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor
from apps.scholarship.views_admin.scholars import MENTOR_ROW_DROP

API = '/api/v1/admin/scholarship/scholars/'
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


def ago(days):
    return timezone.localdate() - timedelta(days=days)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.app = _scholar(student=make_student(name='SCHOLAR AAA'))
        self.org = self.app.owning_organisation
        self.lead = make_admin('org_admin', owning_org=self.org)
        self.mine = make_mentor(self.org, 'Mentor A', email='mentor.a@example.invalid')
        self.other = make_mentor(self.org, 'Mentor B', email='mentor.b@example.invalid')
        self.login = mentoring._login(self.mine)
        self.other_login = mentoring._login(self.other)
        self.assign(self.app, self.mine, since=100)

    def assign(self, app, mentor, since=0):
        """Assign now, then move the open assignment back `since` days (meetings may not predate it)."""
        mentoring.assign(self.lead, app, mentor, email_student=False)
        if since:
            MentorAssignment.objects.filter(application=app, ended_at__isnull=True).update(
                started_at=timezone.now() - timedelta(days=since))
        mail.outbox.clear()

    def scholar(self, name, mentor=None, since=100, **over):
        app = _scholar(cohort=over.pop('cohort', self.app.cohort), student=make_student(name=name), **over)
        if mentor is not None:
            self.assign(app, mentor, since=since)
        return app

    def met(self, login, app, days_ago, **kw):
        mentor_desk.log_own_session(login, app.id, met_on=ago(days_ago), mode='video', notes='Placeholder.', **kw)

    def body(self, who, **params):
        return authed_client(who).get(API, params).json()

    def ids(self, who, **params):
        return [r['id'] for r in self.body(who, **params)['results']]

    def row(self, who, app, **params):
        return next(r for r in self.body(who, **params)['results'] if r['id'] == app.id)


class TestRhythm(_Base):
    def setUp(self):
        super().setUp()
        self.overdue = self.scholar('SCHOLAR BBB', self.mine)              # met 70 days ago: due again
        self.met(self.login, self.overdue, 70)
        self.recent = self.scholar('SCHOLAR CCC', self.mine)               # met 10 days ago: not due
        self.met(self.login, self.recent, 10)
        self.fresh = self.scholar('SCHOLAR DDD', self.mine, since=0)       # assigned today, never met
        self.unassigned = self.scholar('SCHOLAR EEE')                      # no mentor: in no rhythm list

    def test_each_rhythm_kind(self):
        # self.app: assigned 100 days ago and never met.
        expect = {'first_meeting': {self.app.id, self.fresh.id},
                  'meeting_due': {self.overdue.id},
                  'not_met': {self.app.id, self.overdue.id}}
        for kind, wanted in expect.items():
            for who in (self.lead, self.login):
                with self.subTest(kind=kind, who=who.pk):
                    self.assertEqual(set(self.ids(who, rhythm=kind)), wanted)

    def test_an_unknown_rhythm_is_ignored(self):
        self.assertEqual(len(self.ids(self.lead, rhythm='nonsense')), 5)
        with self.assertRaises(ValueError):
            scholars_filters.rhythm_q('nonsense')

    def test_a_30_day_intake_against_the_default_60(self):
        monthly = make_cohort(owning_organisation=self.org, mentor_meet_every_days=30)
        quick = self.scholar('SCHOLAR FFF', self.mine, cohort=monthly)
        slow = self.scholar('SCHOLAR GGG', self.mine)
        for app in (quick, slow):
            self.met(self.login, app, 40)
        due = set(self.ids(self.lead, rhythm='meeting_due'))
        self.assertIn(quick.id, due)                                       # 40 > 30
        self.assertNotIn(slow.id, due)                                     # 40 < 60
        self.assertEqual(self.row(self.lead, quick)['next_meeting_due'], ago(10).isoformat())
        self.assertEqual(self.row(self.lead, slow)['next_meeting_due'], ago(-20).isoformat())

    def test_the_columns(self):
        row = self.row(self.login, self.overdue)
        self.assertEqual((row['last_met'], row['next_meeting_due']), (ago(70).isoformat(), ago(10).isoformat()))
        never = self.row(self.login, self.app)                             # anchored on the assignment
        self.assertEqual((never['last_met'], never['next_meeting_due']), (None, ago(40).isoformat()))
        loose = self.row(self.lead, self.unassigned)
        self.assertEqual((loose['last_met'], loose['next_meeting_due']), (None, None))

    def test_the_met_sort(self):
        mine = [self.app.id, self.overdue.id, self.recent.id, self.fresh.id]
        self.assertEqual([i for i in self.ids(self.login, sort='met') if i in mine][:2],
                         [self.overdue.id, self.recent.id])                # oldest first, never-met last
        self.assertEqual(self.ids(self.login, sort='-met')[:2], [self.recent.id, self.overdue.id])


class TestTwoMentorsInTurn(_Base):
    """The previous mentor's meeting is theirs: it reaches the new mentor through nothing."""

    def setUp(self):
        super().setUp()
        self.handed = self.scholar('SCHOLAR BBB', self.other, since=200)
        self.met(self.other_login, self.handed, 5 + 150)                   # Mentor B met them 155 days ago
        mentoring.end(self.lead, self.handed)
        self.assign(self.handed, self.mine, since=20)                      # then Mentor A, 20 days ago
        self.kept = self.scholar('SCHOLAR CCC', self.mine)
        self.met(self.login, self.kept, 50)

    def test_the_row_the_sort_and_the_rhythm(self):
        row = self.row(self.login, self.handed)
        self.assertIsNone(row['last_met'])
        self.assertEqual(row['next_meeting_due'], ago(-40).isoformat())    # anchored on A's start
        # B's 155-day-old meeting would sort first; A has none, so it sorts last.
        self.assertEqual(self.ids(self.login, sort='met')[:2], [self.kept.id, self.app.id])
        self.assertEqual(self.ids(self.login, sort='met')[-1], self.handed.id)
        self.assertIn(self.handed.id, self.ids(self.login, rhythm='first_meeting'))
        self.assertNotIn(self.handed.id, self.ids(self.login, rhythm='meeting_due'))

    def test_the_file(self):
        body = authed_client(self.login).get(f'{API}{self.handed.id}/').json()
        self.assertIsNone(body['last_met'])
        self.met(self.login, self.handed, 3)
        body = authed_client(self.login).get(f'{API}{self.handed.id}/').json()
        self.assertEqual(body['last_met'], ago(3).isoformat())
        self.assertIn('next_due', body)
        self.assertNotIn('status', body)

    def test_the_admin_follows_the_current_assignment(self):
        self.assertIsNone(self.row(self.lead, self.handed)['last_met'])
        self.met(self.login, self.handed, 3)
        self.assertEqual(self.row(self.lead, self.handed)['last_met'], ago(3).isoformat())

    def test_the_admins_mentor_filter_reads_the_open_assignment(self):
        self.assertEqual(set(self.ids(self.lead, mentor=self.mine.id)), {self.app.id, self.handed.id, self.kept.id})
        self.assertEqual(self.ids(self.lead, mentor=self.other.id), [])    # B's assignment ended

    def test_the_ended_mentor_sees_nothing(self):
        for params in ({}, {'sort': 'met'}, {'rhythm': 'not_met'}, {'rhythm': 'first_meeting'},
                       {'standing': 'no_result_yet'}, {'mentor': str(self.other.id)}):
            with self.subTest(**params):
                self.assertEqual(self.ids(self.other_login, **params), [])


class TestMentorOnly(_Base):
    def test_a_mentors_mentor_filter_is_ignored(self):
        other = self.scholar('SCHOLAR BBB', self.other)
        self.assertEqual(self.ids(self.login, mentor=self.other.id), [self.app.id])
        self.assertNotIn(other.id, self.ids(self.login, mentor=self.other.id))

    def test_the_mentoring_filter_is_asked_for_help_only(self):
        helped = self.scholar('SCHOLAR BBB', self.mine)
        type(helped).objects.filter(pk=helped.pk).update(mentoring_candidate=True)
        self.assertEqual(self.ids(self.login, mentoring='asked_for_help'), [helped.id])
        for word in ('mentor_concerned', 'no_mentor', 'nonsense'):
            with self.subTest(word=word):
                self.assertEqual(set(self.ids(self.login, mentoring=word)), {self.app.id, helped.id})

    def test_the_due_sort_and_rows_keep_next_due_without_the_status(self):
        late = self.scholar('SCHOLAR BBB', self.mine)
        for app, due in ((self.app, ago(-90)), (late, ago(-10))):
            ResultsExpectation.objects.create(application=app, term_index=1, term_starts_on=ago(100),
                                              term_ends_on=due - timedelta(days=14), due_on=due)
        self.assertEqual(self.ids(self.login, sort='due'), [late.id, self.app.id])
        self.assertEqual(self.ids(self.login, sort='-due'), [self.app.id, late.id])
        row = self.row(self.login, late)
        self.assertEqual(row['next_due'], ago(-10).isoformat())
        self.assertFalse(set(MENTOR_ROW_DROP) & set(row), row)
        self.assertNotIn('next_due', MENTOR_ROW_DROP)
        self.assertNotIn('status', row)


class TestIntakeStandingAndYear(_Base):
    def result(self, app, cgpa, status='accepted'):
        SemesterResult.objects.create(application=app, semester='Sem 1', cgpa=Decimal(cgpa), review_status=status)

    def test_intake(self):
        later = make_cohort(owning_organisation=self.org, year=2027)
        new = self.scholar('SCHOLAR BBB', self.mine, cohort=later)
        for who in (self.lead, self.login):
            with self.subTest(who=who.pk):
                self.assertEqual(self.ids(who, intake='2027'), [new.id])
                self.assertEqual(self.ids(who, intake='2026'), [self.app.id])
                self.assertEqual(len(self.ids(who, intake='x2027')), 2)            # not a year: ignored
        self.assertEqual(self.row(self.lead, new)['intake'], 2027)

    def test_each_standing_word(self):
        apps = {'performing': self.scholar('SCHOLAR BBB', self.mine),
                'underperforming': self.scholar('SCHOLAR CCC', self.mine),
                'failing': self.scholar('SCHOLAR DDD', self.mine),
                'awaiting_review': self.scholar('SCHOLAR EEE', self.mine),
                'not_submitted': self.scholar('SCHOLAR FFF', self.mine)}
        self.result(apps['performing'], '3.50')
        self.result(apps['underperforming'], '2.50')
        self.result(apps['failing'], '1.50')
        self.result(apps['awaiting_review'], '3.90', status='pending')
        ResultsExpectation.objects.create(application=apps['not_submitted'], term_index=1, term_starts_on=ago(300),
                                          term_ends_on=ago(200), due_on=ago(180))
        apps['no_result_yet'] = self.app
        self.assertEqual(set(apps), set(scholars_filters.STANDING_FILTERS))
        for word, app in apps.items():
            for who in (self.lead, self.login):
                with self.subTest(word=word, who=who.pk):
                    self.assertEqual(self.ids(who, standing=word), [app.id])
        self.assertEqual(len(self.ids(self.lead, standing='nonsense')), 6)

    def test_the_organisations_own_failing_line(self):
        low = self.scholar('SCHOLAR BBB', self.mine)
        self.result(low, '1.50')
        OrganisationConfiguration.objects.create(organisation=self.org, values={'maintenance_failing_cgpa': 1.00})
        self.assertEqual(self.ids(self.lead, standing='failing'), [])
        self.assertEqual(self.ids(self.lead, standing='underperforming'), [low.id])

    def stamp(self, app, **fields):
        type(app).objects.filter(pk=app.pk).update(**fields)

    def test_year_and_its_sort(self):
        third = self.scholar('SCHOLAR BBB', self.mine)
        self.stamp(third, active_at=timezone.now() - timedelta(days=800))
        row = self.row(self.login, third)
        self.assertEqual(row['year']['number'], 3)
        self.assertRegex(row['year']['since'], r'^\d{4}-\d{2}$')              # month only, never the day
        self.assertEqual(self.row(self.login, self.app)['year']['number'], 1)
        loose = self.scholar('SCHOLAR CCC', self.mine)
        self.stamp(loose, active_at=None, vircle_activated_at=None, awarded_at=None)
        self.assertIsNone(self.row(self.login, loose)['year'])
        for who in (self.lead, self.login):
            with self.subTest(who=who.pk):
                self.assertEqual(self.ids(who, sort='year'), [self.app.id, third.id, loose.id])
                self.assertEqual(self.ids(who, sort='-year'), [third.id, self.app.id, loose.id])


class TestAdminWithoutTheMentoringRead(_Base):
    def viewer(self):
        viewer = make_admin('qc', owning_org=self.org, permissions=['see_all', 'qc', 'scholars'], pre_s4=True)
        self.assertFalse(mentoring.may_read_mentoring(viewer))
        return viewer

    def test_loses_the_columns_the_met_sort_and_the_rhythm(self):
        viewer = self.viewer()
        late = self.scholar('SCHOLAR ZZZ', self.mine)
        self.met(self.login, late, 5)
        row = self.row(viewer, self.app)
        self.assertNotIn('last_met', row)
        self.assertNotIn('next_meeting_due', row)
        self.assertEqual(self.ids(viewer, sort='-met'), [self.app.id, late.id])        # the name order
        self.assertEqual(self.ids(viewer, rhythm='first_meeting'), [self.app.id, late.id])
        self.assertEqual(self.ids(viewer, mentor=self.other.id), [self.app.id, late.id])
        self.assertEqual(self.row(viewer, self.app)['intake'], 2026)                  # not a mentoring column
