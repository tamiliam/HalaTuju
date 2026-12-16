"""After the interview lock a family's own paper is taken fairly (audit fix 2.1a, repair round).

1. An EPF whose name is the asked person's and whose IC number was misread goes to that person's EPF slot.
2. A KWSP paper sent for the pension ask goes there too.
3. A failed try counts on the asks for the paper's own person, never on another member's ask.
4. A stranger's genuine payslip or EPF never pushes out the family's own copy that reads as suspect.
Before the lock nothing changes. All reads are mocked; people and numbers are made up.
"""
from unittest.mock import patch

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.refile_lock import stamped
from apps.scholarship.tests.test_ask_open_no_refiling import (
    FATHER, FATHER_NRIC, MOTHER, MOTHER_NRIC, ProofAskBase, _epf, _slip)
from apps.scholarship.tests.test_ask_open_wrong_paper import AFTER, BEFORE, STRANGER, STRANGER_NRIC, WrongPaperBase
from apps.scholarship.views.document_attempts import _note_unresolved_attempts

FATHER_ONE_DIGIT_OFF = '030303-10-5117'


def _judged(vf, status, **more):
    return {**vf, 'authenticity': {'status': status, **more}}


class FairBase(ProofAskBase):
    def assertFiledAsHisEpf(self, doc, *, live=True):
        self.assertEqual((doc.doc_type, doc.household_member), ('epf', 'father'))
        self.assertNotEqual((stamped(doc) or {}).get('verdict'), 'mismatch')   # not held as another's paper
        self.assertEqual(doc.superseded_at is None, live)


class TestEpfWithAMisreadNumber(FairBase):
    def _send_his(self, vf, live_epf=None):
        app, client = self._household()
        ask = self._proof_ask(app)
        live = self._live(app, 'epf', 'father', live_epf) if live_epf else None
        doc, answer = self._send_epf(app, client, 'father', vf)
        return doc, answer, ask, live

    def test_one_digit_off_is_filed_as_his(self):
        doc, *_ = self._send_his(_epf(FATHER, FATHER_ONE_DIGIT_OFF))
        self.assertFiledAsHisEpf(doc)

    def test_one_digit_off_does_not_replace_his_clean_one(self):
        # 2b-2 ruling R4 (design A "Fits means live, with no ranking", person row 4): his name, one digit off, fits and replaces.
        doc, _, _, live = self._send_his(_epf(FATHER, FATHER_ONE_DIGIT_OFF), _epf(FATHER, FATHER_NRIC, share=''))
        self.assertFiledAsHisEpf(doc)
        self.assertEqual(ApplicantDocument.objects.get(pk=live.pk).superseded_by_id, doc.id)

    def test_every_other_clash_is_still_held(self):
        for label, vf in (
                ('another name, number off', _epf(STRANGER, FATHER_ONE_DIGIT_OFF)),
                ('no name, number off', _epf('', FATHER_ONE_DIGIT_OFF)),
                ('his name, the mothers number', _epf(FATHER, MOTHER_NRIC)),
                ('a stamped sample', _judged(_epf(FATHER, FATHER_ONE_DIGIT_OFF), 'suspect', sample=True))):
            with self.subTest(label):
                doc, answer, ask, _ = self._send_his(vf)
                self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')
        with self.subTest('another name, his number'):
            # 2b-2 lead ruling 1 (row 2, row 1 first): his card's exact number fits when the name fully matches no family member.
            doc, answer, ask, _ = self._send_his(_epf(STRANGER, FATHER_NRIC))
            self.assertMovedAndSettled(doc.application, doc, answer, ask)


class TestKwspPaperForThePensionAsk(FairBase):
    def _pension_household(self, member='father'):
        # The Check 2 pension ask lives only on a case submitted before the job-list split.
        old_case = patch('apps.scholarship.family_earners.reads_before_job_split', return_value=True)
        old_case.start()
        self.addCleanup(old_case.stop)
        app, client = self._household()
        ScholarshipApplication.objects.filter(pk=app.pk).update(**{f'{member}_occupation': 'retired'})
        app.resolution_items.create(source='check2', code='pension_amount_unknown', kind='clarify',
                                    status='resolved', params={'pension_claim': 'yes'})
        ask = self._ask(app, 'salary_slip', member, source='check2', code=f'{member}_pension_proof_missing')
        sync_check2_queries(ScholarshipApplication.objects.get(pk=app.pk))
        ask.refresh_from_db()
        self.assertEqual(ask.status, 'open')            # nothing but the paper closes it below
        return app, client, ask

    def test_the_parents_own_kwsp_paper_settles_it(self):
        for member, person in (('father', (FATHER, FATHER_NRIC)), ('mother', (MOTHER, MOTHER_NRIC))):
            with self.subTest(member):
                app, client, ask = self._pension_household(member)
                doc, answer = self._send_epf(app, client, member, _epf(*person))
                self.assertEqual((doc.doc_type, doc.household_member), ('epf', member))
                self.assertLive(doc)
                self.assertEqual(answer['match_verdict'], 'ok')
                sync_check2_queries(ScholarshipApplication.objects.get(pk=app.pk))
                ask.refresh_from_db()
                self.assertEqual(ask.status, 'resolved')

    def test_another_persons_kwsp_paper_is_held(self):
        for person in ((MOTHER, MOTHER_NRIC), (STRANGER, STRANGER_NRIC)):
            with self.subTest(person[0]):
                app, client, ask = self._pension_household()
                doc, answer = self._send_epf(app, client, 'father', _epf(*person))
                self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')

    def test_the_fathers_pension_ask_moves_nothing_of_the_mothers(self):
        app, client, _ = self._pension_household()
        ask = self._ask(app, 'salary_slip', 'mother')
        doc, answer = self._send_epf(app, client, 'mother', _epf(MOTHER, MOTHER_NRIC), 'officer_1')
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'mother')


class TestTriesCountOnThePapersOwnPerson(FairBase):
    def _tries(self, ask):
        ask.refresh_from_db()
        return (ask.params or {}).get('attempts', 0), bool((ask.params or {}).get('needs_officer_eye'))

    def _three_wrong_for_the_father(self, stage):
        app, client = self._household(stage)
        his, hers = self._proof_ask(app), self._proof_ask(app, 'mother')
        self._live(app, 'salary_slip', 'father', {**_slip(FATHER, FATHER_NRIC), 'student_verdict': 'unreadable'},
                   original_filename='b.pdf')
        for n in range(3):
            self._send(app, client, 'salary_slip', 'father', '', _slip(STRANGER, STRANGER_NRIC), name=f'x{n}')
        return his, hers

    def test_three_wrong_papers_for_him_leave_hers_alone(self):
        his, hers = self._three_wrong_for_the_father(AFTER)
        self.assertEqual(self._tries(his), (3, True))
        self.assertEqual(self._tries(hers), (0, False))

    def test_before_the_lock_both_count_as_today(self):
        his, hers = self._three_wrong_for_the_father(BEFORE)
        self.assertEqual((self._tries(his), self._tries(hers)), ((3, True), (3, True)))

    def test_her_earlier_tries_do_not_use_up_his(self):
        app, client = self._household()
        his = self._proof_ask(app)
        self._ask(app, 'salary_slip', 'mother', source='check2', code='mother_income_proof_missing',
                  params={'household_member': 'mother', 'attempts': 2})
        self._live(app, 'salary_slip', 'father', {**_slip(FATHER, FATHER_NRIC), 'student_verdict': 'unreadable'})
        self._send(app, client, 'salary_slip', 'father', '', _slip(STRANGER, STRANGER_NRIC))
        self.assertEqual(self._tries(his), (1, False))

    def _marked_by(self, member):
        """Which asks one wrong payslip of ``member`` marks, after the lock."""
        app, _ = self._household()
        asks = {'his': self._proof_ask(app),
                'hers, named by its code': self._ask(app, 'salary_slip', source='check2',
                                                     code='mother_income_proof_missing'),
                'hers, from an officer': self._ask(app, 'salary_slip', 'mother', code='officer_2'),
                'nobody': self._ask(app, 'salary_slip', source='check2', code='income_doc_stale'),
                'nobody, from an officer': self._ask(app, 'salary_slip', code='officer_3')}
        _note_unresolved_attempts(app, self._live(app, 'salary_slip', member, _slip(STRANGER)), [], False)
        return {label for label, ask in asks.items() if self._tries(ask)[0]}, set(asks)

    def test_an_ask_that_names_nobody_still_counts(self):
        self.assertEqual(self._marked_by('father')[0], {'his', 'nobody', 'nobody, from an officer'})

    def test_a_paper_that_names_nobody_still_counts_on_every_ask(self):
        marked, every = self._marked_by('')
        self.assertEqual(marked, every)


class TestAStrangersGenuineCopy(WrongPaperBase):
    READ = {'salary_slip': _slip, 'epf': _epf}

    def _send_over(self, stage, doc_type, on_file, new):
        read = self.READ[doc_type]
        return self._sent_over_a_good_one(stage, doc_type, _judged(read(*on_file[0]), on_file[1]),
                                          _judged(read(*new[0]), new[1]), good_code='officer_9')

    def test_it_does_not_push_out_his_suspect_copy(self):
        for doc_type in self.READ:
            with self.subTest(doc_type):
                self.assertHeld(*self._send_over(AFTER, doc_type, ((FATHER, FATHER_NRIC), 'suspect'),
                                                 ((STRANGER, STRANGER_NRIC), 'genuine')))

    def test_before_the_lock_genuineness_still_leads(self):
        for doc_type in self.READ:
            with self.subTest(doc_type):
                self.assertReplaced(*self._send_over(BEFORE, doc_type, ((FATHER, FATHER_NRIC), 'suspect'),
                                                     ((STRANGER, STRANGER_NRIC), 'genuine')), 'open')

    def test_his_own_genuine_copy_with_a_misread_number_still_beats_a_fake(self):
        # Application 73: a photo that names nobody must not win because one digit of his number was misread.
        for doc_type in self.READ:
            with self.subTest(doc_type):
                good, doc, _ = self._send_over(AFTER, doc_type, ((FATHER, FATHER_ONE_DIGIT_OFF), 'genuine'),
                                               (('', ''), 'suspect'))
                self.assertLive(good)
                self.assertIsNotNone(ApplicantDocument.objects.get(pk=doc.pk).superseded_at)
