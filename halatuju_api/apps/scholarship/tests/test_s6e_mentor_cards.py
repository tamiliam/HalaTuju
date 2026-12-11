"""S6e part 1a-C (plan 3a "mentoring details", owner 11 Dec 2026): the mentor's to-do cards on the Overview.

A mentor's cards are Meeting due, First meeting, Asked for help and (S6e part 1a-C2) Results overdue, its
organisation's grace read off rows already loaded (`scholars.lines_of`, no extra read; the `pending-mentor`
budget is unchanged). Each counts only THEIR current scholars and their
own meetings, through the Scholars list's own rules, and carries the list filter it opens — the card's count
equals the list's. Placeholders only — no real person's details.
"""
from datetime import timedelta

from django.utils import timezone

from apps.courses.models import OrganisationConfiguration
from apps.scholarship import mentoring, my_pending
from apps.scholarship.models import MentorAssignment, MentoringSession, ResultsExpectation
from apps.scholarship.tests.factories import authed_client

from .test_s6e_mentor_scholars import API, _Base

PENDING = '/api/v1/admin/scholarship/my-pending/'


class TestMentorCards(_Base):
    def cards(self, who):
        r = authed_client(who).get(PENDING)
        self.assertEqual(r.status_code, 200, r.content)
        return {c['key']: c for c in r.json()['cards']}

    def met(self, app, mentor, days_ago):
        a = MentorAssignment.objects.filter(application=app, ended_at__isnull=True).first()
        MentoringSession.objects.create(application=app, mentor=mentor, assignment=a, mode='video', minutes=30,
                                        met_on=timezone.localdate() - timedelta(days=days_ago),
                                        notes='Placeholder.', logged_by_mentor=True,
                                        logged_by_email='m@example.invalid')

    def counts(self, who):
        return {k: c['count'] for k, c in self.cards(who).items() if k in my_pending.MENTOR_CARDS}

    def test_only_the_to_do_cards_each_opening_the_list_filtered_to_the_same_count(self):
        self.second()
        self.met(self.app, self.mine, 70)
        cards = self.cards(self.login)
        self.assertEqual(set(cards), set(my_pending.MENTOR_CARDS))
        self.assertEqual({k: c['count'] for k, c in cards.items()},
                         {'meeting_due': 1, 'first_meeting': 1, 'asked_help': 0, 'results_overdue': 0})
        client = authed_client(self.login)
        for key, card in cards.items():
            with self.subTest(card=key):
                self.assertEqual(card['filter'], {**my_pending.MENTOR_CARDS[key], 'mentor': self.mine.pk})
                self.assertEqual(client.get(API, card['filter']).json()['count'], card['count'])

    def test_two_mentors_in_turn_count_only_their_own_meetings(self):
        self.met(self.app, self.mine, 10)                       # Mentor A met recently
        self.assertEqual(self.counts(self.login),
                         {'meeting_due': 0, 'first_meeting': 0, 'asked_help': 0, 'results_overdue': 0})
        mentoring.end(self.lead, self.app)
        mentoring.assign(self.lead, self.app, self.other, email_student=False)
        # Mentor B: A's meeting is not theirs, so this scholar is a first meeting for them.
        self.assertEqual(self.counts(self.other_login),
                         {'meeting_due': 0, 'first_meeting': 2, 'asked_help': 0, 'results_overdue': 0})
        self.met(self.app, self.other, 70)
        self.assertEqual(self.counts(self.other_login)['meeting_due'], 1)

    def test_an_ended_mentor_gets_no_cards(self):
        mentoring.end(self.lead, self.app)
        self.assertFalse(set(my_pending.MENTOR_CARDS) & set(self.cards(self.login)))

    def test_the_cohort_rhythm_30_against_the_default_60(self):
        self.met(self.app, self.mine, 45)
        self.assertEqual(self.counts(self.login)['meeting_due'], 0)          # 45 days < 60
        cohort = self.app.cohort
        cohort.mentor_meet_every_days = 30
        cohort.save(update_fields=['mentor_meet_every_days'])
        self.assertEqual(self.counts(self.login)['meeting_due'], 1)          # 45 days >= 30

    def test_results_overdue_follows_the_organisations_grace_and_equals_the_list(self):
        # Due 20 days ago: past the default grace (14), inside a 30-day grace the organisation set.
        due = timezone.localdate() - timedelta(days=20)
        ResultsExpectation.objects.create(application=self.app, term_index=1, term_starts_on=due - timedelta(days=200),
                                          term_ends_on=due - timedelta(days=14), due_on=due)
        card = self.cards(self.login)['results_overdue']
        self.assertEqual((card['count'], card['filter']), (1, {'standing': 'results_overdue', 'mentor': self.mine.pk}))
        self.assertEqual(authed_client(self.login).get(API, card['filter']).json()['count'], 1)
        OrganisationConfiguration.objects.create(organisation=self.org, values={'results_overdue_grace_days': 30})
        card = self.cards(self.login)['results_overdue']
        self.assertEqual(card['count'], 0)
        self.assertEqual(authed_client(self.login).get(API, card['filter']).json()['count'], 0)
