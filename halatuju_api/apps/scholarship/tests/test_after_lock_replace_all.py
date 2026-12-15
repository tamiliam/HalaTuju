"""Audit fix 2.1a step 2b part 2, commit 1: replace-all after the interview lock (design A, "fits means live, with
no ranking"). A paper the stamp lets go live replaces EVERY live copy of its person and type, whatever request it
answered; STR is the household's. An in-programme results slip copy is never touched, and a newer live copy stays.
After the lock two live copies of one person and type must never exist.
"""
from datetime import timedelta

from django.utils import timezone

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.refile_lock import stamped
from apps.scholarship.results_review import SLIP_REQUEST_CODE
from apps.scholarship.tests.test_after_lock_money import AFTER, Base, slip, str_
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

    def test_a_held_paper_changes_nothing(self):
        app, client = self._household(AFTER)
        self._ask(app, 'salary_slip', 'father')
        olds = [self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC, 3), request_code=code)
                for code in ('', 'officer_9')]
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', slip('Chong Wei Ming', '000101-08-5333'))
        self.assertFalse(stamped(doc)['live'])
        self.assertEqual(sorted(d.id for d in self._live_of(app, 'salary_slip', ['father'])), sorted(o.id for o in olds))
