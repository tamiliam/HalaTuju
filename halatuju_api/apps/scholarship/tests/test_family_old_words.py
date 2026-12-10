"""Old cases show the OLD job words on officer screens (owner ruling S4 = A, 9 Dec 2026).

The job-list split kept three stored codes (``retired``, ``unemployed``, ``unable``) and gave them new
words. On a case first submitted before the cut-off the new words would be false (such a member may
be an earner with a pension there), so the officer screens, the stored parents-job summary and the
pension question show the old words. A new case, a draft and the student's Profile list stay on the
new words. Words only: nothing here changes who earns or what counts.

Sample data only; the cut-off is patched as in ``test_family_old_ticks_kept``.
"""
from django.test import SimpleTestCase

from apps.scholarship import family
from apps.scholarship.family_earners import before_job_split, submitted_before_cut_off
from apps.scholarship.family_old_words import (
    OLD_PROFESSION_LABELS, case_occupation_label, old_occupation_label, shows_old_job_words,
    stored_parents_summary)
from apps.scholarship.income_engine import pension_context
from apps.scholarship.serializers.application_read import ApplicationReadSerializer
from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
from apps.scholarship.services.details import save_application_details
from apps.scholarship.services.offer_sync import revert_if_profile_incomplete
from apps.scholarship.tests.test_family_old_ticks_kept import NEW, OLD, _CutOff, _case, _fresh

#: The live English words before the split (commit 068754c55), typed out here on purpose: the test
#: must not read them back from the module it checks.
OLD_WORDS = {
    'retired': 'Retired / pensioner',
    'unemployed': 'Unemployed',
    'unable': 'Unable to work (illness / disability)',
}
NEW_WORDS = {
    'retired': 'Retired, no pension',
    'unemployed': 'Unemployed for more than 12 months, no income',
    'unable': 'Unable to work, no allowance',
}


class TestTheOldWords(SimpleTestCase):
    def test_the_three_old_words_are_the_live_ones(self):
        self.assertEqual(OLD_PROFESSION_LABELS, OLD_WORDS)

    def test_the_new_words_are_still_the_profile_list_words(self):
        for code, words in NEW_WORDS.items():
            with self.subTest(code=code):
                self.assertEqual(family.occupation_label(code), words)

    def test_old_label_swaps_only_the_three_codes(self):
        for code, words in OLD_WORDS.items():
            with self.subTest(code=code):
                self.assertEqual(old_occupation_label(code), words)
        for code in ('retired_pension', 'unable_allowance', 'unemployed_recent', 'homemaker',
                     'driver', 'deceased', ''):
            with self.subTest(code=code):
                self.assertEqual(old_occupation_label(code), family.occupation_label(code))

    def test_other_free_text_is_unchanged(self):
        self.assertEqual(old_occupation_label('other', ' Sample job '), 'Sample job')
        self.assertEqual(old_occupation_label('other', ''), 'Other')


class TestTheCaseLabel(_CutOff):
    def test_an_old_case_shows_the_old_words(self):
        app = _case(OLD)
        self.assertTrue(shows_old_job_words(app))
        for code, words in OLD_WORDS.items():
            with self.subTest(code=code):
                self.assertEqual(case_occupation_label(app, code), words)

    def test_a_new_case_and_a_draft_show_the_new_words(self):
        for label, app in (('new case', _case(NEW)), ('draft', _case(None, stage='shortlisted'))):
            with self.subTest(case=label):
                self.assertFalse(shows_old_job_words(app))
                for code, words in NEW_WORDS.items():
                    self.assertEqual(case_occupation_label(app, code), words)

    def test_other_codes_and_free_text_are_the_same_on_both(self):
        old, new = _case(OLD), _case(NEW)
        for code, other in (('driver', ''), ('homemaker', ''), ('retired_pension', ''),
                            ('other', 'Sample job')):
            with self.subTest(code=code):
                self.assertEqual(case_occupation_label(old, code, other),
                                 family.occupation_label(code, other))
                self.assertEqual(case_occupation_label(new, code, other),
                                 family.occupation_label(code, other))


def _save_roster(app, father='retired', mother='unable', others=(('brother', 'unemployed'),)):
    save_application_details(app, {
        'father_occupation': father, 'mother_occupation': mother,
        'other_family_members': [{'role': r, 'occupation': o, 'name': 'Sample Name B'}
                                 for r, o in others],
    })
    return _fresh(app)


_OLD_SUMMARY = ('Father: Retired / pensioner; Mother: Unable to work (illness / disability); '
                'Brother: Unemployed')
_NEW_SUMMARY = ('Father: Retired, no pension; Mother: Unable to work, no allowance; '
                'Brother: Unemployed for more than 12 months, no income')


class TestTheStoredSummary(_CutOff):
    def test_an_old_case_saved_after_go_live_keeps_the_old_words(self):
        row = _save_roster(_case(OLD))
        self.assertEqual(row.parents_occupation, _OLD_SUMMARY)
        row = _save_roster(row)                                   # a second save does not rewrite it
        self.assertEqual(row.parents_occupation, _OLD_SUMMARY)

    def test_a_new_case_and_a_draft_get_the_new_words(self):
        for label, app in (('new case', _case(NEW)), ('draft', _case(None, stage='shortlisted'))):
            with self.subTest(case=label):
                self.assertEqual(_save_roster(app).parents_occupation, _NEW_SUMMARY)

    def test_an_old_case_sent_back_by_the_students_edit_keeps_the_old_words(self):
        app = _case(OLD)
        self.assertTrue(revert_if_profile_incomplete(app))      # the real send-back
        row = _fresh(app)
        self.assertEqual((row.status, row.profile_completed_at, row.first_submitted_at),
                         ('shortlisted', None, OLD))
        self.assertEqual(_save_roster(row).parents_occupation, _OLD_SUMMARY)

    def test_other_jobs_read_the_same_on_both(self):
        for label, when in (('old case', OLD), ('new case', NEW)):   # a str label: xdist cannot send a datetime
            with self.subTest(case=label):
                row = _save_roster(_case(when), father='driver', mother='homemaker',
                                   others=(('sister', 'other'),))
                self.assertEqual(row.parents_occupation,
                                 'Father: Driver (taxi / bus / lorry); Mother: Homemaker; Sister: Other')

    def test_the_summary_helper_matches_the_family_one_on_a_new_case(self):
        app = _case(NEW, father='retired', mother='unable')
        self.assertEqual(stored_parents_summary(app), family.parents_occupation_summary(app))


class TestThePensionQuestion(_CutOff):
    def test_an_old_case_names_the_old_words(self):
        app = _case(OLD, father='retired', mother='unable')
        self.assertEqual(pension_context(app),
                         {'members': ['father', 'mother'],
                          'jobs': 'Retired / pensioner; Unable to work (illness / disability)'})

    def test_the_dry_runs_before_reading_names_the_old_words(self):
        app = _case(NEW, father='retired')
        self.assertIsNone(pension_context(app))                    # no question on a new case
        with before_job_split():
            self.assertEqual(pension_context(app)['jobs'], 'Retired / pensioner')


class TestThePayloads(_CutOff):
    def test_the_officer_payload_carries_the_flag(self):
        for label, app, want in (('old case', _case(OLD), True), ('new case', _case(NEW), False),
                                 ('never-sent draft', _case(None, stage='shortlisted'), False)):
            with self.subTest(case=label):
                self.assertEqual(submitted_before_cut_off(app), want)
                self.assertIs(AdminApplicationDetailSerializer(app).data['family_old_words'], want)

    def test_the_student_payload_does_not(self):
        self.assertNotIn('family_old_words', ApplicationReadSerializer(_case(OLD)).data)
