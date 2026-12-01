"""Item 7, the race: the student's one-tap confirm checks the details its page SHOWED against the
ask's params, and the save must hold to that check. A sync on another request may move the params
(or close the ask) between the first check and the save, for example while the AI relevance judge
runs. The view re-reads the row under a lock just before the save and checks again: a move in
between is refused (409 params_changed) and nothing is stored. All data fake; the judge is mocked."""
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.scholarship.check2_queries import _sync_household_size_confirm
from apps.scholarship.models import ResolutionItem
from apps.scholarship.tests.factories import TEST_JWT_SECRET, auth_token, make_application, make_student

ON_TOPIC = {'on_topic': True, 'nudge': ''}


def _open_household_ask():
    """An over-counted case (described 1 + 2 parents + 2 siblings = 5 > stated 2) with its open ask."""
    student = make_student(household_income=2000, household_size=2, receives_str=False,
                           receives_jkm=False)
    app = make_application('profile_complete', student=student, father_occupation='driver',
                           mother_occupation='homemaker', siblings_in_school=2,
                           siblings_in_tertiary=0, other_family_members=[])
    _sync_household_size_confirm(app, {}, timezone.now())
    return app, app.resolution_items.get(code='household_size_confirm')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   CHECK2_ANSWER_RELEVANCE_ENABLED=True)
class TestTheCheckAndTheSaveAreOneStep(TestCase):

    def setUp(self):
        self.app, self.item = _open_household_ask()                       # (5, 2)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(self.app.profile)}')

    def _confirm(self, item, shown):
        return self.client.post(f'/api/v1/scholarship/resolution-items/{item.id}/resolve/',
                                {'text': 'confirmed', 'shown': shown}, format='json')

    def _sync_moves_the_numbers(self, *_args):
        """The judge's side effect: a sync on 'another request' moves the ask to (6, 2)."""
        self.app.siblings_in_school = 3
        self.app.save(update_fields=['siblings_in_school'])
        existing = {r.code: r for r in self.app.resolution_items.filter(source='check2')}
        _sync_household_size_confirm(self.app, existing, timezone.now())
        return ON_TOPIC

    def assertNothingStored(self, item):
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by, item.resolution_text, item.resolved_at),
                         ('open', '', '', None))

    def test_numbers_that_move_while_the_judge_runs_are_refused(self):
        with patch('apps.scholarship.help_engine.judge_answer_relevance',
                   side_effect=self._sync_moves_the_numbers) as judge:
            r = self._confirm(self.item, {'described': 5, 'size': 2})
        judge.assert_called_once()                       # the first check passed: the race is real
        self.assertEqual(r.status_code, 409, r.content[:300])
        self.assertEqual((r.json()['error'], r.json()['code']), ('params_changed', 'params_changed'))
        self.assertEqual((r.json()['params']['described'], r.json()['params']['size']), (6, 2))
        self.assertNothingStored(self.item)
        self.assertEqual((self.item.params['described'], self.item.params['size']), (6, 2))

    def test_an_ask_closed_while_the_judge_runs_is_not_answered(self):
        def _closes(*_args):
            ResolutionItem.objects.filter(pk=self.item.pk).update(status='waived')
            return ON_TOPIC
        with patch('apps.scholarship.help_engine.judge_answer_relevance', side_effect=_closes):
            r = self._confirm(self.item, {'described': 5, 'size': 2})
        self.assertEqual(r.status_code, 404)
        self.item.refresh_from_db()
        self.assertEqual((self.item.status, self.item.resolved_by, self.item.resolution_text),
                         ('waived', '', ''))

    def test_an_honest_confirm_still_succeeds(self):
        with patch('apps.scholarship.help_engine.judge_answer_relevance', return_value=ON_TOPIC):
            r = self._confirm(self.item, {'described': 5, 'size': 2})
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(r.json()['status'], 'resolved')
        self.item.refresh_from_db()
        self.assertEqual((self.item.status, self.item.resolved_by, self.item.resolution_text),
                         ('resolved', 'student', 'confirmed'))
        self.assertEqual((self.item.params['described'], self.item.params['size']), (5, 2))

    def test_a_pathway_confirm_whose_offer_moves_after_the_first_check_is_refused(self):
        """The pathway confirms run no judge, so the move is made by the first compare itself:
        it answers truly (unchanged), then the row's params move before the save."""
        from apps.scholarship import check2_confirms
        params = {'programme': 'Diploma ZZ', 'institution': 'Politeknik ZZ',
                  'declared_programme': 'Asasi ZZ', 'declared_institution': 'Kolej ZZ'}
        item = ResolutionItem.objects.create(application=self.app, source='check2',
                                             code='pathway_confirm', fact='pathway', kind='confirm',
                                             params=params)
        real, calls = check2_confirms.shown_params_changed, []

        def _then_moves(row, shown):
            answer = real(row, shown)
            if not calls:
                ResolutionItem.objects.filter(pk=item.pk).update(
                    params={**params, 'institution': 'Politeknik Lain ZZ'})
            calls.append(answer)
            return answer
        with patch.object(check2_confirms, 'shown_params_changed', side_effect=_then_moves):
            r = self._confirm(item, dict(params))
        self.assertEqual(calls, [False, True])
        self.assertEqual(r.status_code, 409, r.content[:300])
        self.assertEqual(r.json()['params']['institution'], 'Politeknik Lain ZZ')
        self.assertNothingStored(item)
        self.app.refresh_from_db()
        self.assertIsNone(self.app.pathway_confirmed_at)
