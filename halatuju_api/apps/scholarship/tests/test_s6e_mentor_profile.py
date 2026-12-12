"""S6e part 1a-B (owner widening 11 Dec 2026; Wipe Guard conditions): a mentor's scholar file serves the
sponsor profile's anonymised text ("About this scholar") ONLY while it is published, through the ONE home of
that rule, `pool.profile_published`. Nothing else from the sponsor side reaches the mentor.

Pinned through the real file endpoint:
  * a draft (written, never published) gives the mentor '';
  * a published profile gives exactly its `anon_markdown`;
  * after a reopen (`anon_published` back to False, the write `reopen.reopen_decision` makes) the mentor gets '';
  * a mentor whose assignment ended gets nothing (the file is a 404);
  * the mentor's file keys are exactly `scholars.MENTOR_FILE_KEYS` + the contact; admins are unchanged.
Placeholders only — no real person's details.
"""
from django.test import TestCase

from apps.scholarship import mentoring, pool, scholars
from apps.scholarship.models import SponsorProfile
from apps.scholarship.tests.factories import authed_client

from .test_s6e_mentor_scholars import API, _Base

TEXT = 'A placeholder write-up about a determined student.'
SPONSOR_SIDE = ('anon_blurb', 'sponsor', 'sponsors', 'ref', 'pool_ref', 'amount', 'anon_published')


class TestProfilePublishedIsTheOneHome(TestCase):
    def test_no_profile_a_draft_and_a_published_profile(self):
        class App:
            pass
        app = App()
        self.assertFalse(pool.profile_published(app))          # no sponsor profile at all
        app.sponsor_profile = SponsorProfile(anon_markdown=TEXT, anon_published=False)
        self.assertFalse(pool.profile_published(app))
        app.sponsor_profile.anon_published = True
        self.assertTrue(pool.profile_published(app))


class TestMentorAboutThisScholar(_Base):
    def file(self, who=None):
        return authed_client(who or self.login).get(f'{API}{self.app.id}/')

    def profile(self, **over):
        """The scholar's one sponsor profile (the test scholar is made with a published one), set as given."""
        sp, _ = SponsorProfile.objects.update_or_create(application=self.app,
                                                        defaults={'anon_markdown': TEXT, 'anon_blurb': '', **over})
        return sp

    def test_no_profile_gives_an_empty_text(self):
        SponsorProfile.objects.filter(application=self.app).delete()
        self.assertEqual(self.file().json()['anon_profile'], '')

    def test_a_draft_profile_is_not_served(self):
        self.profile(anon_published=False, final_markdown='A named staff write-up.')
        body = self.file().json()
        self.assertEqual(body['anon_profile'], '')
        self.assertNotIn('A named staff write-up.', str(body))

    def test_a_published_profile_gives_its_text(self):
        self.profile(anon_published=True, anon_blurb='A placeholder card blurb.')
        body = self.file().json()
        self.assertEqual(body['anon_profile'], TEXT)
        self.assertNotIn('A placeholder card blurb.', str(body))
        self.assertFalse(set(SPONSOR_SIDE) & set(body))

    def test_after_a_reopen_the_mentor_gets_nothing(self):
        sp = self.profile(anon_published=True)
        self.assertEqual(self.file().json()['anon_profile'], TEXT)
        # The write `reopen.reopen_decision` makes on a published profile.
        sp.anon_published, sp.anon_published_at = False, None
        sp.save(update_fields=['anon_published', 'anon_published_at', 'updated_at'])
        self.assertEqual(self.file().json()['anon_profile'], '')

    def test_an_ended_assignment_gets_nothing(self):
        self.profile(anon_published=True)
        mentoring.end(self.lead, self.app)
        response = self.file()
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(TEXT, response.content.decode())

    def test_another_mentors_scholar_gets_nothing(self):
        SponsorProfile.objects.update_or_create(application=self.theirs,
                                                defaults={'anon_markdown': TEXT, 'anon_published': True})
        response = authed_client(self.login).get(f'{API}{self.theirs.id}/')
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(TEXT, response.content.decode())

    def test_the_mentor_file_keys_are_pinned(self):
        self.profile(anon_published=True)
        self.assertEqual(scholars.MENTOR_FILE_KEYS, (
            'id', 'name', 'gift', 'course', 'institution', 'in_maintenance', 'has_file', 'latest_result',
            'standing', 'mentor', 'asked_for_help', 'next_due', 'last_met', 'anon_profile',
            # S6e part 1c (g, the lead's brief 12 Dec): the intake and the meeting rhythm, their own concerns.
            'intake', 'next_meeting_due', 'mentor_concerned',
            # S6e 1c round 2 (M1): the served "this seat is the current mentor" flag.
            'is_your_mentee'))
        body = self.file().json()
        self.assertEqual(set(body), set(scholars.MENTOR_FILE_KEYS) | {'email', 'phone', 'mentor_view', 'controls'})

    def test_the_admin_file_is_unchanged(self):
        self.profile(anon_published=True)
        self.assertNotIn('anon_profile', self.file(self.lead).json())
