"""Audit fix 2.1a step 2b part 2, commit 1: replace-all after the interview lock (design A, "fits means live, with
no ranking"). A paper the stamp lets go live replaces EVERY live copy of its person and type, whatever request it
answered; STR is the household's. An in-programme results slip copy is never touched, and a newer live copy stays.
After the lock two live copies of one person and type must never exist.
"""
from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.refile_lock import stamped
from apps.scholarship.results_review import SLIP_REQUEST_CODE
from apps.scholarship.slot_writes import promote_into_slot
from apps.scholarship.tests.factories import create_document
from apps.scholarship.tests.test_after_lock_money import AFTER, J, Base, slip, str_
from apps.scholarship.tests.test_ask_open_no_refiling import FATHER, FATHER_NRIC


class ReplaceAll(Base):
    def _live_of(self, app, doc_type, members):
        return list(ApplicantDocument.objects.filter(
            application=app, doc_type=doc_type, household_member__in=members, superseded_at__isnull=True)
            .exclude(request_code=SLIP_REQUEST_CODE))

    def test_a_right_payslip_replaces_his_copies_under_every_request(self):
        app, client = self._household(AFTER)
        ask = self._ask(app, 'salary_slip', 'father')
        olds = [self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC, 3), request_code=code)
                for code in ('', 'officer_7', 'officer_9')]
        kept = self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC, 3), request_code=SLIP_REQUEST_CODE)
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', slip(FATHER, FATHER_NRIC))
        self.assertTrue(stamped(doc)['live'])
        self.assertEqual([d.id for d in self._live_of(app, 'salary_slip', ['father'])], [doc.id])
        for old in olds:
            old.refresh_from_db()
            self.assertEqual(old.superseded_by_id, doc.id)
        kept.refresh_from_db()
        self.assertIsNone(kept.superseded_at)          # the in-programme copy is never touched
        ask.refresh_from_db()
        self.assertEqual((answer['match_verdict'], answer['kept_previous'], ask.status), ('ok', False, 'resolved'))

    def test_a_right_str_replaces_the_households_copies(self):
        app, client = self._household(AFTER)
        self._ask(app, 'str', 'father')
        for member, code in (('father', ''), ('mother', 'officer_7'), ('', 'officer_9')):
            self._live(app, 'str', member, str_(FATHER, FATHER_NRIC, year=timezone.now().year - 1), request_code=code)
        doc, answer = self._send(app, client, 'str', 'father', 'officer_1', str_(FATHER, FATHER_NRIC))
        self.assertTrue(stamped(doc)['live'])
        self.assertEqual([d.id for d in self._live_of(app, 'str', ['father', 'mother', ''])], [doc.id])

    def test_a_newer_live_copy_stays(self):
        app, client = self._household(AFTER)
        self._ask(app, 'salary_slip', 'father')
        newer = self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC), request_code='officer_9')
        ApplicantDocument.objects.filter(pk=newer.pk).update(uploaded_at=timezone.now() + timedelta(hours=1))
        # The same month, so ruling 3 (an older month is held) does not apply: only the upload order decides.
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', slip(FATHER, FATHER_NRIC))
        self.assertTrue(stamped(doc)['live'])
        self.assertEqual([d.id for d in self._live_of(app, 'salary_slip', ['father'])], [newer.id])
        self.assertFalse(answer['kept_previous'])

    def test_two_offer_letters_under_two_requests_both_stay_live(self):
        """Lead ruling, gap 1: only STR and the family papers reach across request codes. An offer letter asked for
        under one request does not replace the one sent for another: they are two offers."""
        app, client = self._household(AFTER)
        self._ask(app, 'offer_letter')
        name, nric = app.profile.name, app.profile.nric

        def offer(programme):
            return J({'fields': {'candidate_name': name, 'candidate_nric': nric, 'institution': 'UNIVERSITI CONTOH',
                                 'programme': programme, 'is_official_offer': True},
                      'student_verdict': 'ok', 'error': ''})
        first = self._live(app, 'offer_letter', '', offer('DIPLOMA KEJURUTERAAN'), request_code='officer_9')
        doc, answer = self._send(app, client, 'offer_letter', '', 'officer_1', offer('IJAZAH SARJANA MUDA'))
        self.assertTrue(stamped(doc)['live'])
        first.refresh_from_db()
        self.assertIsNone(first.superseded_at)
        self.assertEqual(sorted(d.id for d in self._live_of(app, 'offer_letter', [''])), sorted([first.id, doc.id]))

    def test_rerun_of_a_held_offer_letter_that_now_fits_goes_live(self):
        """Opus review M1: a held offer letter that a staff Re-run now reads as the student's goes live, settles its
        ask and fills the pathway from it, as an upload of it would. The offer sent for another request stays."""
        from apps.scholarship.tests.test_after_lock_support_letter import staff_rerun
        app, client = self._household(AFTER)
        ask = self._ask(app, 'offer_letter')
        name, nric = app.profile.name, app.profile.nric

        def offer(who, ic, programme):
            return J({'fields': {'candidate_name': who, 'candidate_nric': ic, 'institution': 'UNIVERSITI CONTOH',
                                 'programme': programme, 'is_official_offer': True},
                      'student_verdict': 'ok', 'error': ''})
        first = self._live(app, 'offer_letter', '', offer(name, nric, 'DIPLOMA KEJURUTERAAN'), request_code='officer_9')
        doc, _answer = self._send(app, client, 'offer_letter', '', 'officer_1',
                                  offer('Chong Wei Ming', '000101-08-5333', 'IJAZAH SARJANA MUDA'))
        doc.refresh_from_db()
        self.assertFalse(stamped(doc)['live'])
        ask.refresh_from_db()
        self.assertEqual(ask.status, 'open')
        tries = (ask.params or {}).get('attempts', 0)
        live_at_fill = []

        def _fill(a):
            live_at_fill.append(ApplicantDocument.objects.get(pk=doc.pk).superseded_at is None)
        with patch('apps.scholarship.services.autofill_pathway_from_offer', side_effect=_fill):
            answer = staff_rerun(app, doc, offer(name, nric, 'IJAZAH SARJANA MUDA'))
        self.assertEqual(answer.status_code, 200, answer.content)
        doc.refresh_from_db()
        self.assertTrue(stamped(doc)['live'])
        self.assertIsNone(doc.superseded_at)
        self.assertEqual(sorted(d.id for d in self._live_of(app, 'offer_letter', [''])), sorted([first.id, doc.id]))
        self.assertEqual(live_at_fill, [True])         # the pathway is filled from the letter once it is live
        ask.refresh_from_db()
        self.assertEqual((ask.status, (ask.params or {}).get('attempts', 0)), ('resolved', tries))

    def test_a_held_paper_points_at_his_copy_under_another_request(self):
        """Lead ruling, gap 4 (accepted as correct): a held payslip whose own slot is empty is kept out in favour of
        his live copy under another request code, and says so (kept_previous)."""
        app, client = self._household(AFTER)
        self._ask(app, 'salary_slip', 'father')
        old = self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC, 1), request_code='officer_9')
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', slip('Chong Wei Ming', '000101-08-5333'))
        doc.refresh_from_db()
        self.assertFalse(stamped(doc)['live'])
        self.assertEqual((doc.superseded_by_id, answer['kept_previous']), (old.id, True))
        old.refresh_from_db()
        self.assertIsNone(old.superseded_at)

    def _staged_slip(self, app, code):
        return create_document(app, 'salary_slip', household_member='father', storage_path=f'test/staged/{code}',
                               content_type='image/jpeg', vision_fields=slip(FATHER, FATHER_NRIC),
                               vision_run_at=timezone.now(), request_code=code, superseded_at=timezone.now())

    def test_the_promotion_reads_his_copies_again_inside_its_transaction(self):
        """Lead ruling, gap 3: a copy that went live AFTER the read judged the paper is seen by the promotion. An
        older one is replaced; a newer one stays and the paper is not promoted."""
        app, _client = self._household(AFTER)
        doc = self._staged_slip(app, 'officer_1')
        older = self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC, 1), request_code='officer_9')
        ApplicantDocument.objects.filter(pk=older.pk).update(uploaded_at=timezone.now() - timedelta(hours=1))
        self.assertTrue(promote_into_slot(app, doc, [], replace_all=True))
        older.refresh_from_db()
        self.assertEqual(older.superseded_by_id, doc.id)

        app, _client = self._household(AFTER)
        doc = self._staged_slip(app, 'officer_1')
        newer = self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC), request_code='officer_9')
        ApplicantDocument.objects.filter(pk=newer.pk).update(uploaded_at=timezone.now() + timedelta(hours=1))
        self.assertFalse(promote_into_slot(app, doc, [], replace_all=True))
        doc.refresh_from_db()
        newer.refresh_from_db()
        self.assertIsNotNone(doc.superseded_at)
        self.assertIsNone(newer.superseded_at)

    def test_a_case_unlocked_before_the_promotion_promotes_nothing(self):
        """D2b race: the stamp let the paper go live while the case was locked, and the case was unlocked before the
        promotion ran. Asked again under the case row's lock, the paper stays out and the live copy stays. The sweep's
        re-judge (``after_lock_only``) of a held paper on a case unlocked since its check decides nothing either."""
        from apps.scholarship.models import ScholarshipApplication
        from apps.scholarship.upload_read import judge
        app, _client = self._household(AFTER)
        doc = self._staged_slip(app, 'officer_1')
        older = self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC, 1), request_code='officer_9')
        ScholarshipApplication.objects.filter(pk=app.pk).update(decision_reopened_at=timezone.now())
        self.assertFalse(promote_into_slot(app, doc, [], replace_all=True))
        self.assertIsNone(judge(ScholarshipApplication.objects.get(pk=app.pk), doc, staged=True, stale_ids=[],
                                existing_live=None, after_lock_only=True))
        doc.refresh_from_db()
        older.refresh_from_db()
        self.assertEqual((doc.superseded_at is not None, older.superseded_at), (True, None))

    def test_a_held_paper_changes_nothing(self):
        app, client = self._household(AFTER)
        self._ask(app, 'salary_slip', 'father')
        olds = [self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC, 3), request_code=code)
                for code in ('', 'officer_9')]
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', slip('Chong Wei Ming', '000101-08-5333'))
        self.assertFalse(stamped(doc)['live'])
        self.assertEqual(sorted(d.id for d in self._live_of(app, 'salary_slip', ['father'])), sorted(o.id for o in olds))
