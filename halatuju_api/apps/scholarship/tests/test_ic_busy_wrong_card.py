"""Audit fix sprint 1: a WRONG person's card in the mother's slot, read late, ends as an ordinary upload of it does.

The late read (our PDF renderer was too busy, the hourly command read the file again) has its own judge,
``upload_read._judge_late_ic``. Each test walks one card twice through the real doors, from the same starting case:
read at once, and read late. Made-up files and people only.
"""
from django.core.cache import cache
from django.db import transaction

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests import test_ic_busy_end_to_end as walk      # the module: its test classes stay there

STRANGER, STRANGER_NRIC = 'LETCHUMI A/P GOPAL', '000202-14-6004'
A_STRANGERS = walk._reads(STRANGER, STRANGER_NRIC)


class _WrongCard(walk._Walk):
    _asks = walk.ANewCopyTheOfficerAskedFor._asks

    def setUp(self):
        cache.clear()                                   # the upload limits count in the cache
        super().setUp()

    def _others_on_file(self):
        """What else the case holds before the walk."""

    def _ends(self, card, *, late):
        """Her good card, the officer's question, then this card sent to answer it: how the case ends."""
        self._others_on_file()
        good = self._send(walk.HERS)
        self.assertEqual(self._live(), [good.pk])
        ask = self._asks()
        new = self._send(walk.BUSY if late else card, request_code=ask.code)
        if late:
            self.assertEqual((self._live(), new.vision_error), ([good.pk], walk.PDF_RENDER_BUSY))
            self._sweep(card)
        for row in (good, ask, new):
            row.refresh_from_db()
        called = {good.pk: 'good', new.pk: 'new'}
        return {'live': [called[pk] for pk in self._live()], 'good replaced': good.superseded_at is not None,
                'good replaced by': called.get(good.superseded_by_id), 'new live': new.superseded_at is None,
                'member': new.household_member, 'name': new.vision_name, 'error': new.vision_error,
                'question': (ask.status, ask.resolved_by, called.get(ask.resolution_doc_id))}

    def _ends_the_same(self, card, name):
        with transaction.atomic():
            at_once = self._ends(card, late=False)
            transaction.set_rollback(True)              # the second walk starts from the same case
        cache.clear()
        self.app.refresh_from_db()
        self.student.refresh_from_db()
        self.assertFalse(ApplicantDocument.objects.filter(application=self.app).exists())
        late = self._ends(card, late=True)
        self.assertEqual((at_once['name'], at_once['error']), (name, ''))       # the card was read
        self.assertEqual(late, at_once)


class HerCardOnly(_WrongCard):
    def test_the_fathers_card(self):
        # It takes her place both ways: an older gap of the ordinary upload too, not one of the late read.
        self._ends_the_same(walk.HIS, walk.FATHER)

    def test_the_students_card(self):
        self._ends_the_same(walk.THE_STUDENTS, walk.STUDENT)

    def test_a_strangers_card(self):
        self._ends_the_same(A_STRANGERS, STRANGER)


class HisCardAndTheBirthCertificateToo(_WrongCard):
    def _others_on_file(self):
        self._send(walk.HIS, member='father')
        ApplicantDocument.objects.create(
            application=self.app, doc_type='birth_certificate', storage_path='x/bc', vision_fields={
                'student_verdict': 'ok', 'error': '', 'fields': {
                    'child_name': walk.STUDENT, 'child_nric': walk.STUDENT_NRIC, 'father_name': walk.FATHER,
                    'father_nric': walk.FATHER_NRIC, 'mother_name': walk.MOTHER, 'mother_nric': walk.MOTHER_NRIC}})

    def test_the_fathers_card_read_late_changes_nothing(self):
        """The one difference, and on purpose (lead ruling): an ordinary upload is moved to the father, a late read is
        not moved. Her good card stays and the question stays open."""
        self.assertEqual(self._ends(walk.HIS, late=True), {
            'live': ['good'], 'good replaced': False, 'good replaced by': None, 'new live': False,
            'member': 'mother', 'name': walk.FATHER, 'error': '', 'question': ('open', '', None)})

    def test_the_students_card(self):
        self._ends_the_same(walk.THE_STUDENTS, walk.STUDENT)

    def test_a_strangers_card(self):
        self._ends_the_same(A_STRANGERS, STRANGER)
