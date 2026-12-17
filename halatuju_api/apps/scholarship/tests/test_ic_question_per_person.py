"""TD-1104: the question about a parent's IC is one row per case, and it follows its people.

It names whoever the income check flags now; a closed one opens again for a person it never named; and only the IC
on file for every person it names closes it or replaces her decline. Made-up files and people only.
"""
from django.utils import timezone

from apps.scholarship import optional_asks
from apps.scholarship.ic_question_people import ASKED_MEMBERS
from apps.scholarship.models import ApplicantDocument, ResolutionItem, ScholarshipApplication
from apps.scholarship.resolution import after_document_deleted, resolve_doc_items_for_upload, sync_resolution_items
from apps.scholarship.tests.factories import create_document
from apps.scholarship.tests.test_ic_busy_income import UNREADABLE
from apps.scholarship.tests.test_ic_busy_questions import CARDS, _card, _Questions

MISSING = 'earner_ic_missing'
BAD = 'Bad image data.'
TEXT = {'father': CARDS['parent_ic'], 'mother': _card('DEVI A/P MANI', '000101-14-2222')}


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
