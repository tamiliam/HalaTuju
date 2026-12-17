"""TD-1104: the question about a parent's IC is one row per case, and it follows its people.

It names whoever the income check flags now; a closed one opens again for a person it never named; and only the IC
on file for every person it names closes it or replaces her decline. Made-up files and people only.
"""
from django.utils import timezone

from apps.scholarship import optional_asks
from apps.scholarship.ic_question_people import ASKED_MEMBERS, follow_ic_people
from apps.scholarship.income_open_reason import CARD_ONLY
from apps.scholarship.models import ApplicantDocument, ResolutionItem, ScholarshipApplication
from apps.scholarship.resolution import after_document_deleted, resolve_doc_items_for_upload, sync_resolution_items
from apps.scholarship.services.queries_sla import open_student_tasks
from apps.scholarship.tests.factories import create_document
from apps.scholarship.tests.test_ic_busy_income import UNREADABLE
from apps.scholarship.tests.test_ic_busy_questions import CARDS, _card, _Questions
from apps.scholarship.tests.test_ic_render_codes import GOOGLE

MISSING = 'earner_ic_missing'
BAD = 'Bad image data.'
TEXT = {'father': CARDS['parent_ic'], 'mother': _card('DEVI A/P MANI', '000101-14-2222')}
#: The tries and the "our team is checking" hold an ask earns (made up).
HELD = {'attempts': 3, 'attempt_same_file': True, 'attempt_rejected': True, 'needs_officer_eye': True,
        'escalated_at': '2026-12-01T00:00:00+00:00', 'held_by': 'not_checked_offer'}


class _People(_Questions):
    def _parents(self, **cards):
        """A salary case where both parents earn; ``cards`` = {member: 'good' | 'bad'} (a member left out has none)."""
        app = self._case('payslip', ic='missing')
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            profile_completed_at=timezone.now(), status='profile_complete',
            income_working_members=['father', 'mother'], mother_occupation='clerk')
        docs = {m: self._card_for(app, m, state) for m, state in cards.items()}
        return self._sync(app), docs

    def _card_for(self, app, member, state):
        """A new card for ``member``, read good or bad."""
        doc = create_document(application=app, doc_type='parent_ic', household_member=member, vision_error=BAD,
                              content_type='application/pdf', vision_run_at=timezone.now())
        if state == 'good':
            self._read(doc, TEXT[member])
        return doc

    def _replace(self, app, old, member, state):
        """She sends a new card in place of ``old``."""
        ApplicantDocument.objects.filter(pk=old.pk).update(superseded_at=timezone.now())
        return self._card_for(app, member, state)

    def _spoil(self, doc):
        """The card's read proves bad."""
        ApplicantDocument.objects.filter(pk=doc.pk).update(vision_name='', vision_nric='', vision_error=BAD)

    def _sync(self, app):
        app = ScholarshipApplication.objects.get(pk=app.pk)
        sync_resolution_items(app)
        return ScholarshipApplication.objects.get(pk=app.pk)

    def _emailed(self, app):
        ScholarshipApplication.objects.filter(pk=app.pk).update(query_raised_notified_at=timezone.now())

    def _item(self, app, code=UNREADABLE):
        item = app.resolution_items.get(code=code, source='system')
        return item.status, (item.params or {}).get('members')

    def _row(self, app, code=UNREADABLE):
        return app.resolution_items.get(code=code, source='system')

    def _google_card(self, app, old, member):
        """She sends a new card in place of ``old``, and our read service fails on it (not her fault)."""
        doc = self._replace(app, old, member, 'bad')
        self._read(doc, '', GOOGLE)
        return doc

    def _hold(self, app, members, code=UNREADABLE):
        """The question has earned tries and the "our team is checking" hold about ``members``."""
        app.resolution_items.filter(code=code).update(params={'members': members, **HELD})


class TheOpenQuestionFollowsItsPeople(_People):
    def test_the_father_is_added_to_an_open_question_about_the_mother(self):
        app, docs = self._parents(mother='bad', father='good')
        self.assertEqual(self._item(app), ('open', ['mother']))
        self._emailed(app)
        self._spoil(docs['father'])
        app = self._sync(app)
        self.assertEqual(self._item(app), ('open', ['mother', 'father']))
        self.assertIsNone(app.query_raised_notified_at)                  # she is told again
        item = app.resolution_items.get(code=UNREADABLE)
        self.assertEqual(item.params[ASKED_MEMBERS], ['mother', 'father'])

    def test_the_mothers_good_card_does_not_close_the_fathers_question(self):
        app, docs = self._parents(mother='bad', father='bad')
        self.assertEqual(self._item(app), ('open', ['father', 'mother']))
        good = self._replace(app, docs['mother'], 'mother', 'good')
        app = self._sync(app)                                             # what an upload does: sync, then match
        self.assertEqual(resolve_doc_items_for_upload(app, good), 'ok')
        self.assertEqual(self._item(app), ('open', ['father']))
        his = self._replace(app, docs['father'], 'father', 'good')        # his own good card closes it
        app = self._sync(app)
        resolve_doc_items_for_upload(app, his)
        self.assertEqual(self._item(app)[0], 'resolved')


class TheClosedQuestion(_People):
    def _closed_about_the_mother(self):
        app, docs = self._parents(mother='bad', father='good')
        self._read(docs['mother'], TEXT['mother'])
        app = self._sync(app)
        self.assertEqual(self._item(app), ('resolved', ['mother']))
        self._emailed(app)
        return app, docs

    def test_it_opens_again_for_a_person_it_never_named(self):
        app, docs = self._closed_about_the_mother()
        self._spoil(docs['father'])
        app = self._sync(app)
        item = app.resolution_items.get(code=UNREADABLE)
        self.assertEqual((item.status, item.resolved_by, item.resolved_at, item.params['members'],
                          item.params[ASKED_MEMBERS]), ('open', '', None, ['father'], ['mother', 'father']))
        self.assertIsNone(app.query_raised_notified_at)
        self._emailed(app)
        app = self._sync(app)                                             # once only
        self.assertEqual(self._item(app), ('open', ['father']))
        self.assertIsNotNone(app.query_raised_notified_at)

    def test_it_stays_closed_when_declined_waived_closed_by_an_officer_or_past_the_asking_stage(self):
        for how in ('declined', 'waived', 'officer', 'interviewing'):
            with self.subTest(how):
                app, docs = self._parents(mother='bad', father='good')
                item = app.resolution_items.get(code=UNREADABLE)
                if how == 'declined':
                    self.assertIsNone(optional_asks.decline(item, 'cannot_get_now'))
                elif how in ('waived', 'officer'):
                    app.resolution_items.filter(pk=item.pk).update(
                        status='waived' if how == 'waived' else 'resolved', resolved_by='officer@example.org',
                        resolved_at=timezone.now())
                else:
                    self._read(docs['mother'], TEXT['mother'])
                    app = self._sync(app)
                    ScholarshipApplication.objects.filter(pk=app.pk).update(status='interviewing')
                before = app.resolution_items.get(code=UNREADABLE)
                self._spoil(docs['father'])
                app = self._sync(app)
                after = app.resolution_items.get(code=UNREADABLE)
                self.assertNotEqual(after.status, 'open')
                self.assertEqual((after.status, after.resolved_by, after.params), (before.status, before.resolved_by,
                                                                                  before.params))

    def test_a_deletion_asks_again_about_the_right_person(self):
        app, docs = self._parents(father='good')
        self.assertEqual(self._item(app, MISSING), ('open', ['mother']))
        self._card_for(app, 'mother', 'good')
        app = self._sync(app)
        self.assertEqual(self._item(app, MISSING), ('resolved', ['mother']))
        ApplicantDocument.objects.filter(pk=docs['father'].pk).delete()
        after_document_deleted(ScholarshipApplication.objects.get(pk=app.pk), 'parent_ic')
        self.assertEqual(self._item(app, MISSING), ('open', ['father']))


class TheDecline(_People):
    def test_the_mothers_untagged_str_card_does_not_replace_a_decline_about_the_father(self):
        for named, replaced in ((['father'], False), (['mother'], True)):
            with self.subTest(named=named):
                app, _docs = self._parents()
                app.resolution_items.filter(code=MISSING).delete()
                item = ResolutionItem.objects.create(application=app, code=UNREADABLE, kind='doc', source='system',
                                                     fact='income', doc_type='parent_ic', params={'members': named})
                self.assertIsNone(optional_asks.decline(item, 'cannot_get_now'))
                ScholarshipApplication.objects.filter(pk=app.pk).update(income_route='str', income_earner='mother')
                card = create_document(application=app, doc_type='parent_ic', household_member='', vision_error=BAD,
                                       content_type='application/pdf', vision_run_at=timezone.now())
                self._read(card, TEXT['mother'])
                app = self._sync(app)
                self.assertEqual(resolve_doc_items_for_upload(app, card), 'ok')
                item.refresh_from_db()
                self.assertEqual((item.resolution_doc_id == card.pk, 'declined_reason' not in item.params),
                                 (replaced, replaced))


class ANewPersonIsAskedForReal(_People):
    """Lead ruling, 17 Dec 2026: adding a person drops the tries and the hold the people before her earned."""

    def test_adding_him_drops_her_tries_and_hold(self):
        app, docs = self._parents(mother='bad', father='good')
        self._hold(app, ['mother'])
        self.assertNotIn(self._row(app), open_student_tasks(app))              # held for our team: no wait
        self._spoil(docs['father'])
        app = self._sync(app)
        item = self._row(app)
        self.assertEqual((item.status, item.params),
                         ('open', {'members': ['mother', 'father'], ASKED_MEMBERS: ['mother', 'father']}))
        self.assertIn(item, open_student_tasks(app))                          # she owes it again: the case waits

    def test_opening_again_for_him_drops_them_too(self):
        app, docs = self._parents(mother='bad', father='good')
        self._read(docs['mother'], TEXT['mother'])
        app = self._sync(app)
        self.assertEqual(self._item(app), ('resolved', ['mother']))
        self._hold(app, ['mother'])
        self._spoil(docs['father'])
        app = self._sync(app)
        item = self._row(app)
        self.assertEqual((item.status, item.params), ('open', {'members': ['father'],
                                                               ASKED_MEMBERS: ['mother', 'father']}))

    def test_letting_one_go_keeps_them(self):
        app, docs = self._parents(mother='bad', father='bad')
        self._hold(app, ['father', 'mother'])
        self._replace(app, docs['mother'], 'mother', 'good')
        app = self._sync(app)
        self.assertEqual(self._row(app).params, {'members': ['father'], ASKED_MEMBERS: ['father', 'mother'], **HELD})


class TheReopenAsksOnlyTheNew(_People):
    def test_she_answered_so_only_he_is_asked_and_she_is_not_added_later(self):
        app, docs = self._parents(mother='bad', father='good')
        self._read(docs['mother'], TEXT['mother'])
        app = self._sync(app)
        self.assertEqual(self._item(app), ('resolved', ['mother']))
        self._spoil(docs['mother'])
        self._spoil(docs['father'])
        app = self._sync(app)
        self.assertEqual(self._item(app), ('open', ['father']))
        app = self._sync(app)
        self.assertEqual(self._item(app), ('open', ['father']))


class OnlyWhileTheRowIsAsItWasRead(_People):
    """Every write holds only while the row is as the sync read it (the check2_confirms pattern)."""
    WANTED = {UNREADABLE: {'fact': 'income', 'params': {'members': ['mother', 'father']}}}

    def test_an_open_question_she_declined_in_between_is_left(self):
        for wanted in (self.WANTED, {}):                               # adds a person / closes it
            with self.subTest(adds=bool(wanted)):
                app, _docs = self._parents(mother='bad', father='good')
                stale = self._row(app)
                self.assertIsNone(optional_asks.decline(self._row(app), 'cannot_get_now'))
                before = self._row(app)
                self.assertEqual(follow_ic_people(app, {UNREADABLE: stale}, wanted, True), set())
                after = self._row(app)
                self.assertEqual((after.status, after.resolved_by, after.params),
                                 (before.status, before.resolved_by, before.params))

    def test_a_closed_question_an_officer_or_she_answered_in_between_is_not_opened(self):
        for how in ('officer', 'declined'):
            with self.subTest(how):
                app, docs = self._parents(mother='bad', father='good')
                self._read(docs['mother'], TEXT['mother'])
                app = self._sync(app)
                stale = self._row(app)
                self.assertEqual((stale.status, stale.resolved_by), ('resolved', 'system'))
                if how == 'officer':
                    app.resolution_items.filter(pk=stale.pk).update(resolved_by='officer@example.org')
                else:
                    app.resolution_items.filter(pk=stale.pk).update(
                        params={**stale.params, 'declined_reason': 'cannot_get_now'})
                self.assertEqual(follow_ic_people(app, {UNREADABLE: stale}, self.WANTED, True), set())
                self.assertEqual(self._row(app).status, 'resolved')


class TheSyncCloseHoldsOnlyWhileOpen(_People):
    """Round 3 L1: the sync's general close writes only while the row is still open. A decline made between the
    sync's read and its close keeps who closed it and when (with the parent-IC follow, or without it)."""

    def test_a_decline_in_between_is_kept(self):
        from unittest import mock

        from apps.scholarship import resolution
        real = resolution.follow_ic_people
        for follows in (True, False):
            with self.subTest(follows=follows):
                app, docs = self._parents(mother='bad', father='good')
                self._read(docs['mother'], TEXT['mother'])                # her card is good: the gap clears
                declined = {}

                def decline_first(*args, follows=follows, app=app, declined=declined):
                    self.assertIsNone(optional_asks.decline(self._row(app), 'cannot_get_now'))
                    row = self._row(app)
                    declined['state'] = (row.status, row.resolved_by, row.resolved_at, row.params)
                    return real(*args) if follows else set()

                with mock.patch.object(resolution, 'follow_ic_people', side_effect=decline_first):
                    sync_resolution_items(ScholarshipApplication.objects.get(pk=app.pk))
                after = self._row(app)
                self.assertEqual(declined['state'][:2], ('resolved', 'student'))
                self.assertEqual((after.status, after.resolved_by, after.resolved_at, after.params),
                                 declined['state'])


class TheCardOnlyLine(_People):
    def test_it_never_adds_a_person(self):
        wanted = {UNREADABLE: {'fact': 'income', 'params': {'members': ['mother', 'father']}, CARD_ONLY: True}}
        for closed in (False, True):
            with self.subTest(closed=closed):
                app, docs = self._parents(mother='bad', father='good')
                if closed:
                    self._read(docs['mother'], TEXT['mother'])
                    app = self._sync(app)
                before = self._row(app)
                self.assertEqual(follow_ic_people(app, {UNREADABLE: before}, wanted, True), set())
                after = self._row(app)
                self.assertEqual((after.status, after.params), (before.status, before.params))


class SheIsToldOnce(_People):
    def test_a_second_sync_sends_no_second_email(self):
        app, docs = self._parents(mother='bad', father='good')
        self._emailed(app)
        self._spoil(docs['father'])
        app = self._sync(app)
        self.assertIsNone(app.query_raised_notified_at)
        self._emailed(app)
        app = self._sync(app)
        self.assertEqual(self._item(app), ('open', ['mother', 'father']))
        self.assertIsNotNone(app.query_raised_notified_at)


class TwoPeopleAndAGoogleFailure(_People):
    """Our read service failing is not her fault: it never adds a person, and it lets that person go."""

    def test_it_lets_him_go_and_her_good_card_closes_it(self):
        app, docs = self._parents(mother='bad', father='bad')
        self._hold(app, ['father', 'mother'])
        self._emailed(app)
        his = self._google_card(app, docs['father'], 'father')
        app = self._sync(app)
        self.assertEqual(resolve_doc_items_for_upload(app, his), 'ok')
        app = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertEqual(self._row(app).params, {'members': ['mother'], ASKED_MEMBERS: ['mother'], **HELD})
        app = self._sync(app)                                              # he is not added back
        self.assertEqual(self._item(app), ('open', ['mother']))
        self.assertIsNotNone(app.query_raised_notified_at)
        hers = self._replace(app, docs['mother'], 'mother', 'good')
        app = self._sync(app)
        resolve_doc_items_for_upload(app, hers)
        self.assertEqual(self._item(app), ('resolved', ['mother']))

    def test_it_never_adds_him_to_her_question(self):
        app, docs = self._parents(mother='bad', father='good')
        self._hold(app, ['mother'])
        self._emailed(app)
        self._google_card(app, docs['father'], 'father')
        app = self._sync(app)
        self.assertEqual(self._row(app).params, {'members': ['mother'], **HELD})
        self.assertIsNotNone(app.query_raised_notified_at)


class AGoogleFailureIsNotAnAnswer(_People):
    """Round 3 M1 (probe P1): a person a Google failure lets go leaves ``asked_members`` too, so once the hourly
    re-read finds the card bad, the open question adds him or the closed one opens again for him."""

    def _he_leaves_on_a_google_failure(self):
        app, docs = self._parents(mother='bad', father='bad')
        self.assertEqual(self._item(app), ('open', ['father', 'mother']))
        his = self._google_card(app, docs['father'], 'father')
        app = self._sync(app)
        self.assertEqual(resolve_doc_items_for_upload(app, his), 'ok')
        app = self._sync(app)                                              # not added while the failure stands
        item = self._row(app)
        self.assertEqual((item.status, item.params['members'], item.params[ASKED_MEMBERS]),
                         ('open', ['mother'], ['mother']))
        self._emailed(app)
        return app, docs, his

    def test_a_bad_reread_adds_him_to_the_open_question(self):
        app, docs, his = self._he_leaves_on_a_google_failure()
        self._spoil(his)                                                   # the hourly re-read finds it bad
        app = self._sync(app)
        self.assertEqual(self._item(app), ('open', ['mother', 'father']))
        self.assertIsNone(app.query_raised_notified_at)                   # she is told again
        hers = self._replace(app, docs['mother'], 'mother', 'good')
        app = self._sync(app)
        resolve_doc_items_for_upload(app, hers)
        self.assertEqual(self._item(app), ('open', ['father']))           # her good card does not close his

    def test_a_bad_reread_opens_the_closed_question_for_him(self):
        app, docs, his = self._he_leaves_on_a_google_failure()
        hers = self._replace(app, docs['mother'], 'mother', 'good')
        app = self._sync(app)
        resolve_doc_items_for_upload(app, hers)
        self.assertEqual(self._item(app), ('resolved', ['mother']))
        self._spoil(his)
        app = self._sync(app)
        item = self._row(app)
        self.assertEqual((item.status, item.resolved_by, item.params['members'], item.params[ASKED_MEMBERS]),
                         ('open', '', ['father'], ['mother', 'father']))
        self.assertIsNone(app.query_raised_notified_at)

    def test_alone_a_google_close_opens_again_on_a_bad_reread(self):
        app, docs = self._parents(mother='good', father='bad')
        self.assertEqual(self._item(app), ('open', ['father']))
        his = self._google_card(app, docs['father'], 'father')
        app = self._sync(app)
        resolve_doc_items_for_upload(app, his)
        app = self._sync(app)
        item = self._row(app)
        self.assertEqual((item.status, item.params['members'], item.params[ASKED_MEMBERS]),
                         ('resolved', ['father'], []))
        self._spoil(his)
        app = self._sync(app)
        self.assertEqual(self._item(app), ('open', ['father']))

    def test_the_sync_letting_him_go_does_not_count_him_as_answered(self):
        """The check no longer flags him (say his card waits for our second read): he leaves without answering."""
        for wanted, status in (({UNREADABLE: {'fact': 'income', 'params': {'members': ['mother']}}}, 'open'),
                               ({}, 'resolved')):
            with self.subTest(status):
                app, docs = self._parents(mother='bad', father='bad')
                self._google_card(app, docs['father'], 'father')
                follow_ic_people(app, {UNREADABLE: self._row(app)}, wanted, True)
                item = self._row(app)
                self.assertEqual((item.status, item.params[ASKED_MEMBERS]), (status, ['mother']))


class TheDeletionOfAnAnsweredCard(_People):
    def test_it_asks_again_about_the_one_who_had_answered(self):
        app, _docs = self._parents()
        self.assertEqual(sorted(self._item(app, MISSING)[1]), ['father', 'mother'])
        his = self._card_for(app, 'father', 'good')
        app = self._sync(app)
        self._card_for(app, 'mother', 'good')
        app = self._sync(app)
        self.assertEqual(self._item(app, MISSING), ('resolved', ['mother']))
        self.assertEqual(sorted(self._row(app, MISSING).params[ASKED_MEMBERS]), ['father', 'mother'])
        ApplicantDocument.objects.filter(pk=his.pk).delete()
        after_document_deleted(ScholarshipApplication.objects.get(pk=app.pk), 'parent_ic')
        self.assertEqual(self._item(app, MISSING), ('open', ['father']))
