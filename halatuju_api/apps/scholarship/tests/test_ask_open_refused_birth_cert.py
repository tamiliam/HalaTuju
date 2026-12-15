"""A paper the system refuses as a birth certificate never closes a birth-certificate ask (audit fix 2.1b, TD-1116).

Owner ruling t1 (TD-1053): a refused birth certificate is never proof of the family link. "Refused" is the one test
TD-1053 reads through ``verdict_engine._usable_relationship_fields``: ``verdict_engine._doc_wrong_type``, a stored
type of ``not_birth_certificate`` (any ``not_*``) or the old ``wrong_type`` / ``not_an_ic``. A suspect or unscored
certificate is not refused and still closes the ask, as before. All reads are mocked; people and numbers are made up.
"""
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.resolution import doc_match_verdict, resolve_doc_items_for_upload
from apps.scholarship.tests.test_ask_open_no_refiling import FATHER, MOTHER, MOTHER_NRIC, NoRefilingBase

#: Every stored type TD-1053 refuses for a birth certificate.
REFUSED = ('not_birth_certificate', 'not_genuine', 'wrong_type', 'not_an_ic')
#: Not refused: unscored, genuine (old and new spelling) and suspect still count (TD-1053, as before).
ACCEPTED = (None, 'genuine', 'likely_genuine', 'suspect')
BEFORE = 'interviewing'          # the case is not locked yet: the fault lives here


def _bc(app, authenticity=None, *, mother=MOTHER, mother_nric=MOTHER_NRIC):
    """A clean read of the student's own birth certificate; only its stored type changes."""
    vf = {'fields': {'bc_child_name': app.profile.name, 'bc_child_nric': app.profile.nric,
                     'bc_mother_name': mother, 'bc_mother_nric': mother_nric, 'bc_father_name': FATHER},
          'student_verdict': 'ok', 'warnings': [], 'error': ''}
    if authenticity is not None:
        vf['authenticity'] = {'status': authenticity}
    return vf


class Base(NoRefilingBase):
    def _paper(self, app, authenticity, **kw):
        return self._live(app, 'birth_certificate', '', _bc(app, authenticity), **kw)


class TestTheCheck(Base):
    """``doc_match_verdict`` on a birth certificate whose names all match."""

    def test_a_refused_paper_is_a_mismatch(self):
        for status in REFUSED:
            with self.subTest(status=status):
                app, _ = self._household(BEFORE)
                self.assertEqual(doc_match_verdict(self._paper(app, status)), 'mismatch')

    def test_a_paper_not_refused_is_accepted_as_before(self):
        for status in ACCEPTED:
            with self.subTest(status=status):
                app, _ = self._household(BEFORE)
                self.assertEqual(doc_match_verdict(self._paper(app, status)), 'ok')

    def test_a_name_clash_still_wins(self):
        app, _ = self._household(BEFORE)
        doc = self._live(app, 'birth_certificate', '', _bc(app, 'not_birth_certificate',
                                                           mother='Latha A/P Gopal', mother_nric='000101-10-1111'))
        self.assertEqual(doc_match_verdict(doc), 'mismatch')

    def test_an_unread_refused_paper_is_still_held(self):
        # Refused or not, an unread paper never closes the ask.
        app, _ = self._household(BEFORE)
        vf = _bc(app, 'not_birth_certificate')
        vf['student_verdict'] = ''
        doc = self._live(app, 'birth_certificate', '', vf)
        self.assertNotEqual(doc_match_verdict(doc), 'ok')


class TestTheAskAfterTheUpload(Base):
    """``resolve_doc_items_for_upload``: an officer's ask and the system's own birth-certificate asks."""

    ASKS = (('officer', 'officer_1'), ('check2', 'birth_cert_not_genuine'), ('check2', 'birth_cert_missing'))

    def test_a_refused_paper_leaves_every_ask_open(self):
        for status in REFUSED:
            for source, code in self.ASKS:
                with self.subTest(status=status, code=code):
                    app, _ = self._household(BEFORE)
                    ask = self._ask(app, 'birth_certificate', source=source, code=code)
                    doc = self._paper(app, status, request_code='officer_1' if source == 'officer' else '')
                    self.assertEqual(resolve_doc_items_for_upload(app, doc), 'mismatch')
                    ask.refresh_from_db()
                    self.assertEqual(ask.status, 'open')

    def test_a_paper_not_refused_still_closes_the_ask(self):
        for status in ACCEPTED:
            for source, code in self.ASKS:
                with self.subTest(status=status, code=code):
                    app, _ = self._household(BEFORE)
                    ask = self._ask(app, 'birth_certificate', source=source, code=code)
                    doc = self._paper(app, status, request_code='officer_1' if source == 'officer' else '')
                    self.assertEqual(resolve_doc_items_for_upload(app, doc), 'ok')
                    ask.refresh_from_db()
                    self.assertEqual(ask.status, 'resolved')
                    self.assertEqual(ask.resolution_doc_id, doc.id)


class TestThroughTheDoor(Base):
    """The student sends a second paper for the officer's ask, through the upload door, before the lock."""

    def _second(self, first, second):
        app, client = self._household(BEFORE)
        ask = self._ask(app, 'birth_certificate')
        old = self._paper(app, first) if first != 'none' else None
        doc, answer = self._send(app, client, 'birth_certificate', '', 'officer_1', _bc(app, second))
        ask.refresh_from_db()
        return old, doc, answer, ask

    def test_a_second_refused_paper_leaves_the_ask_open(self):
        for first in ('none', 'genuine', 'not_birth_certificate'):
            for second in REFUSED:
                with self.subTest(first=first, second=second):
                    old, doc, answer, ask = self._second(first, second)
                    self.assertEqual(answer['match_verdict'], 'mismatch')
                    self.assertEqual(ask.status, 'open')

    def test_a_refused_paper_does_not_push_out_a_genuine_one(self):
        old, doc, answer, ask = self._second('genuine', 'not_birth_certificate')
        self.assertLive(old)
        self.assertIsNotNone(ApplicantDocument.objects.get(pk=doc.pk).superseded_at)

    def test_a_genuine_paper_for_the_right_person_closes_the_ask(self):
        for first in ('none', 'not_birth_certificate'):
            for second in ('genuine', None):
                with self.subTest(first=first, second=second):
                    old, doc, answer, ask = self._second(first, second)
                    self.assertEqual(answer['match_verdict'], 'ok')
                    self.assertEqual(ask.status, 'resolved')
                    self.assertLive(doc)
