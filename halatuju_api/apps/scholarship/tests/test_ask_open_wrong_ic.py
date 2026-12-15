"""A wrong, unread or numberless IC sent for an open ask never pushes out the good one on file (audit fix 2.1a).

After the interview lock only (``refile_lock.fit``, stored by ``refile_lock.stamp``). Through the real upload and read doors; only Storage,
the renderer, Google and the model are mocked. People and numbers are made up.
"""
from contextlib import nullcontext
from unittest import mock

from django.core.cache import cache

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.resolution import doc_match_verdict, sync_resolution_items
from apps.scholarship.tests import test_ic_busy_end_to_end as walk

STRANGER = walk._reads('LETCHUMI A/P GOPAL', '000101-14-6004')
NO_NUMBER = walk._reads(walk.MOTHER, '')
SPELT_A_LITTLE_OFF = walk._reads('KAMALLA A/P SUPPIAH', walk.MOTHER_NRIC)
GOOGLE_DOWN = {'page': b'PNG', 'text': '', 'error': '503 The service is currently unavailable.'}
BROTHER, HIS_BROTHERS = 'KUMAR A/L RAMAN', walk._reads('KUMAR A/L RAMAN', '000101-14-3331')
HELD, REPLACED = (['good'], 'open'), (['new'], 'resolved')


class TestTheNewIcAfterTheLock(walk._Walk):
    def setUp(self):
        cache.clear()
        super().setUp()

    def _ask_for(self, member):
        answer = walk.authed_client(self.officer).post(
            f'/api/v1/admin/scholarship/applications/{self.app.pk}/resolution-items/',
            {'kind': 'doc', 'doc_type': 'parent_ic', 'household_member': member, 'prompt': 'A new copy, please'},
            format='json')
        self.assertEqual(answer.status_code, 200, answer.content)
        return self.app.resolution_items.filter(source='officer').latest('id')

    def _app(self, **fields):
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(**fields)

    def _result(self, card, good=walk.HERS, *, member='mother', good_code='', locked=True,
                during=nullcontext()):
        """Which card is live and what the ask says, after ``card`` is sent over ``good`` for an open ask."""
        first = self._send(good, member=member, request_code=good_code) if good else None
        self.ask = self._ask_for(member)
        if locked:
            self._app(status='interviewed')
        with during:
            self.new = self._send(card, member=member, request_code=self.ask.code)
        app = ScholarshipApplication.objects.get(pk=self.app.pk)
        sync_resolution_items(app)
        sync_check2_queries(app)
        self.ask.refresh_from_db()
        names = {self.new.pk: 'new', getattr(first, 'pk', None): 'good'}
        return [names[pk] for pk in self._live(member=member)], self.ask.status

    def _tries(self):
        return (self.ask.params or {}).get('attempts', 0)

    def test_a_strangers_card_is_held(self):
        self.assertEqual(self._result(STRANGER), HELD)
        self.assertEqual(self._tries(), 1)

    def test_the_students_own_card_is_held(self):
        self.assertEqual(self._result(walk.THE_STUDENTS), HELD)

    def test_the_students_own_card_is_held_when_no_name_is_held_for_her(self):
        self._app(mother_name='')
        self.assertEqual(self._result(walk.THE_STUDENTS), HELD)

    def test_a_card_with_no_number_is_held(self):
        self.assertEqual(self._result(NO_NUMBER), HELD)

    def test_a_card_google_could_not_read_is_held_and_is_no_failed_try(self):
        self.assertEqual(self._result(GOOGLE_DOWN), HELD)
        self.assertEqual(self._tries(), 0)
        self.assertNotIn('needs_officer_eye', self.ask.params or {})

    def test_a_page_the_model_says_is_not_an_ic_is_held(self):
        says_no = mock.patch(walk.V + 'ic_genuineness', side_effect=lambda *a, **k: {'status': 'not_ic', 'reason': 'x'})
        self.assertEqual(self._result(walk.HERS, during=says_no), HELD)

    def test_hers_under_another_request_is_protected_too(self):
        for name, card in (('stranger', STRANGER), ('own', walk.THE_STUDENTS), ('no number', NO_NUMBER),
                           ('google down', GOOGLE_DOWN)):
            with self.subTest(name):
                ApplicantDocument.objects.filter(application=self.app).delete()
                self._app(status='interviewing')
                earlier = self._ask_for('mother')
                self.assertEqual(self._result(card, good_code=earlier.code), HELD)

    def test_a_brothers_card_follows_the_same_rule(self):
        self._app(other_family_members=[{'role': 'brother', 'name': BROTHER, 'occupation': 'clerk'}])
        earlier = self._ask_for('brother')
        self.assertEqual(self._result(STRANGER, HIS_BROTHERS, member='brother', good_code=earlier.code), HELD)

    def test_her_right_new_card_replaces_and_closes(self):
        self.assertEqual(self._result(walk.HERS), REPLACED)

    def test_a_small_spelling_difference_is_no_clash(self):
        self.assertEqual(self._result(SPELT_A_LITTLE_OFF), REPLACED)

    def test_no_name_held_is_no_clash(self):
        self._app(mother_name='')
        # 2b-2 ruling R4 (design A, person row 9): another name and another number than her live card is held.
        self.assertEqual(self._result(STRANGER), HELD)

    def test_an_empty_place_is_as_today(self):
        self.assertEqual(self._result(walk.HERS, good=None), REPLACED)

    def test_an_empty_place_takes_a_card_google_could_not_read_as_today(self):
        # 2b-2 ruling R4 (design A "By type: An empty slot changes nothing", pending row): unread is held, the ask stays open.
        self.assertEqual(self._result(GOOGLE_DOWN, good=None), ([], 'open'))

    def test_a_foreign_parent_without_numbers_is_as_today(self):
        self.assertEqual(self._result(NO_NUMBER, NO_NUMBER), REPLACED)

    def test_a_foreign_parents_card_google_could_not_read_is_held(self):
        self.assertEqual(self._result(GOOGLE_DOWN, NO_NUMBER), HELD)
        self.assertEqual(self._tries(), 0)

    def test_before_the_lock_nothing_changes(self):
        for name, card in (('stranger', STRANGER), ('google down', GOOGLE_DOWN)):
            with self.subTest(name):
                ApplicantDocument.objects.filter(application=self.app).delete()
                self.assertEqual(self._result(card, locked=False), REPLACED)

    def test_a_card_already_live_when_the_lock_falls_is_judged_as_today(self):
        earlier = self._ask_for('mother')
        self.assertEqual(self._result(GOOGLE_DOWN, good_code=earlier.code, locked=False),
                         (['new', 'good'], 'resolved'))
        self._app(status='interviewed')
        self.assertEqual(doc_match_verdict(ApplicantDocument.objects.get(pk=self.new.pk)), 'ok')
