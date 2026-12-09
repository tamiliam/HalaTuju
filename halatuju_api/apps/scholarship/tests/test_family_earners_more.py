"""Family list P2: the plan's test list (section 5) items that ``test_family_earners.py`` and
``test_family_earners_freeze.py`` do not already cover. Invented names only.

* a retired member on a pension reaches the salary blocks like any earner (owner ruling 8 Dec
  2026; 'retired_pension' since the job-list split of 9 Dec 2026); a plain retired one does not;
* the STR route reads exactly as before, end to end;
* archive and re-list: a person taken off Your story has their papers archived; put back, the
  papers count again;
* the verdict fingerprint moves on a roster edit (and not on a decided case);
* an old web client that still SENDS ticks on a worked-out case changes nothing.
"""
from django.test import TestCase, override_settings

from apps.scholarship.check2_queries import _gap_sets
from apps.scholarship.family_earners import archived_earners, derivation_off, evidence_roles
from apps.scholarship.income_engine import income_requirements
from apps.scholarship.income_engine.household import _income_earning_members
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, create_document, make_application, make_student)
from apps.scholarship.verdict_context import (
    _live_document_rows, declared_values, evidence_fingerprint, intake_values, profile_values)
from apps.scholarship.verdict_engine import build_verdict


def _case(stage='interviewing', **kw):
    fields = dict(income_route='salary', income_working_members=['father', 'mother'],
                  father_name='Sample Name A', father_occupation='factory',
                  mother_name='Sample Name B', mother_occupation='homemaker')
    fields.update(kw)
    return make_application(stage, **fields)


def _owed(app):
    return [b['member'] for b in income_requirements(app)['members']]


def _income_fact(app):
    return [f for f in build_verdict(app) if f.get('fact') == 'income']


def _hash(app):
    return evidence_fingerprint(_live_document_rows(app), declared_values(app), profile_values(app),
                                intake_values(app), app.status)


class TestARetiredParentAndTheSalaryBlocks(TestCase):
    def test_a_retired_parent_with_a_pension_is_asked_like_any_earner(self):
        # owner ruling 8 Dec 2026: a retired parent has the normal earner card and slots. Since the
        # job-list split (owner 9 Dec 2026) that is "Retired, gets a pension" ('retired_pension').
        app = _case(father_occupation='retired_pension', mother_occupation='clerk')
        self.assertEqual(evidence_roles(app), ['father', 'mother'])
        self.assertEqual(_owed(app), ['father', 'mother'])

    def test_a_plain_retired_parent_is_not_asked_even_when_ticked(self):
        # job-list split (owner 9 Dec 2026): plain 'retired' (no pension) has no earner card and no
        # salary block on a new case, though the stored ticks name him
        app = _case(father_occupation='retired', mother_occupation='clerk')
        self.assertEqual(evidence_roles(app), ['mother'])
        self.assertEqual(_owed(app), ['mother'])


class TestTheStrRouteIsUntouched(TestCase):
    def test_str_route_reads_the_same_with_or_without_the_change(self):
        app = _case(income_route='str', income_earner='mother', income_working_members=['mother'])
        now = (_owed(app), income_requirements(app), _gap_sets(app), _income_fact(app))
        with derivation_off():
            self.assertEqual(now, (_owed(app), income_requirements(app), _gap_sets(app), _income_fact(app)))


class TestArchiveAndRelist(TestCase):
    def test_papers_archive_when_a_person_leaves_and_count_again_when_they_return(self):
        app = _case(mother_occupation='clerk')
        slip = create_document(app, 'salary_slip', storage_path='p/1', household_member='mother')
        self.assertEqual(archived_earners(app), [])
        self.assertIn('mother', _income_earning_members(app))

        app.mother_occupation = 'unemployed'                 # taken off Your story
        app.save(update_fields=['mother_occupation'])
        self.assertEqual(archived_earners(app),
                         [{'role': 'mother', 'name': 'Sample Name B', 'document_ids': [slip.id]}])
        self.assertNotIn('mother', _income_earning_members(app))
        self.assertNotIn('mother', _owed(app))

        app.mother_occupation = 'clerk'                      # put back: the paper counts again
        app.save(update_fields=['mother_occupation'])
        self.assertEqual(archived_earners(app), [])
        self.assertIn('mother', _income_earning_members(app))
        self.assertIn('mother', _owed(app))
        slip.refresh_from_db()                               # kept, never deleted
        self.assertIsNone(slip.superseded_at)


class TestTheFingerprintMovesOnARosterEdit(TestCase):
    def test_a_roster_edit_moves_the_hash_on_a_worked_out_case(self):
        app = _case(income_working_members=['father'])
        before = _hash(app)
        app.mother_occupation = 'clerk'
        self.assertNotEqual(_hash(app), before)
        self.assertEqual(declared_values(app)['income_working_members'], ['father', 'mother'])

    def test_a_decided_case_keeps_its_stored_ticks_in_the_hash(self):
        app = _case('awarded', income_working_members=['father'])
        before = declared_values(app)['income_working_members']
        app.mother_occupation = 'clerk'
        self.assertEqual(declared_values(app)['income_working_members'], before)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestAnOldClientSendingTicks(TestCase):
    def test_ticks_sent_on_a_worked_out_case_change_nothing(self):
        uid = 'family-p2-old-client'
        app = _case('shortlisted', student=make_student(supabase_user_id=uid),
                    income_working_members=['father'])
        before = (_owed(app), _gap_sets(app), _income_fact(app), _hash(app))
        r = authed_client(uid).patch(f'/api/v1/scholarship/applications/{app.id}/',
                                     {'income_route': 'salary',
                                      'income_working_members': ['mother', 'brother']}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(r.json()['income_working_members'], ['father'])
        app.refresh_from_db()
        self.assertEqual((_owed(app), _gap_sets(app), _income_fact(app), _hash(app)), before)
