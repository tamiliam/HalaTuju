"""Throwaway adversarial review of audit fix 2.1a, the IC part. Made-up people and numbers only."""
import unittest
from unittest import mock

from django.core.cache import cache

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.models import ApplicantDocument, DocumentSlotReplaces, ScholarshipApplication
from apps.scholarship.resolution import sync_resolution_items
from apps.scholarship.tests import test_ic_busy_end_to_end as walk

R = walk._reads
DOWN = {'page': b'PNG', 'text': '', 'error': '503 The service is currently unavailable.'}
STRANGER = R('LETCHUMI A/P GOPAL', '000101-14-6004')
GUARDIAN, SISTER, BROTHER = 'MUNIANDY A/L KRISHNAN', 'PRIYA A/P RAMAN', 'KUMAR A/L RAMAN'
PEOPLE = {
    'mother': (walk.MOTHER, walk.MOTHER_NRIC), 'father': (walk.FATHER, walk.FATHER_NRIC),
    'guardian': (GUARDIAN, '600101-14-5551'), 'sister': (SISTER, '990101-14-5552'),
    'brother': (BROTHER, '980101-14-5553'),
}
HELD, REPLACED = (['good'], 'open'), (['new'], 'resolved')


class Base(walk._Walk):
    locked_status = 'interviewed'

    def setUp(self):
        cache.clear()
        super().setUp()
        self._app(other_family_members=[
            {'role': 'guardian', 'name': GUARDIAN, 'occupation': 'clerk'},
            {'role': 'sister', 'name': SISTER, 'occupation': 'clerk'},
            {'role': 'brother', 'name': BROTHER, 'occupation': 'clerk'}])

    def _app(self, **fields):
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(**fields)

    def _ask_for(self, member):
        answer = walk.authed_client(self.officer).post(
            f'/api/v1/admin/scholarship/applications/{self.app.pk}/resolution-items/',
            {'kind': 'doc', 'doc_type': 'parent_ic', 'household_member': member, 'prompt': 'A new copy, please'},
            format='json')
        self.assertEqual(answer.status_code, 200, answer.content)
        return self.app.resolution_items.filter(source='officer').latest('id')

    def _lock(self):
        self._app(status=self.locked_status)

    def _rerun(self, doc, how):
        with self._outside(**how):
            answer = walk.authed_client(self.officer).post(
                f'/api/v1/admin/scholarship/applications/{self.app.pk}/documents/{doc.pk}/re-run-vision/', {},
                format='json')
        self.assertEqual(answer.status_code, 200, answer.content)
        doc.refresh_from_db()
        return answer.json()

    def _state(self, names, member='mother', ask=None):
        app = ScholarshipApplication.objects.get(pk=self.app.pk)
        sync_resolution_items(app)
        sync_check2_queries(app)
        ask = ask or self.ask
        ask.refresh_from_db()
        by_pk = {doc.pk: name for name, doc in names.items() if doc}
        return sorted(by_pk.get(pk, '?') for pk in self._live(member=member)), ask.status

    def _go(self, card, good, member='mother', code=True, lock=True):
        """``card`` sent over ``good`` for an open ask about ``member``."""
        self.good = self._send(good, member=member) if good else None
        self.ask = self._ask_for(member)
        if lock:
            self._lock()
        self.new = self._send(card, member=member, request_code=self.ask.code if code else '')
        return self._state({'good': self.good, 'new': self.new}, member)

    def _wipe(self):
        cache.clear()
        DocumentSlotReplaces.objects.all().delete()
        ApplicantDocument.objects.filter(application=self.app).delete()
        self.app.resolution_items.all().delete()
        self._app(status='interviewing')


class T1People(Base):
    def test_every_person_wrong_cards_held(self):
        for member, (name, nric) in PEOPLE.items():
            for what, card in (('stranger', STRANGER), ('student', walk.THE_STUDENTS), ('down', DOWN),
                               ('no number', R(name, '')), ('no name', R('', nric)), ('nothing', R('', '')),
                               ('student no number', R(walk.STUDENT, ''))):
                with self.subTest(member=member, card=what):
                    self._wipe()
                    self.assertEqual(self._go(card, R(name, nric), member), HELD)

    def test_every_person_right_card_replaces(self):
        for member, (name, nric) in PEOPLE.items():
            with self.subTest(member):
                self._wipe()
                self.assertEqual(self._go(R(name, nric), R(name, nric), member), REPLACED)

    def test_another_member_of_the_family_is_held(self):
        for member in PEOPLE:
            for other, (oname, onric) in PEOPLE.items():
                if other != member:
                    with self.subTest(member=member, sent=other):
                        self._wipe()
                        self.assertEqual(self._go(R(oname, onric), R(*PEOPLE[member]), member), HELD)

    def test_a_guardian_the_student_is_named_after(self):
        """The wrong sister's card: she shares the father's name with the right one."""
        self.assertEqual(self._go(R('PRIYANKA A/P RAMAN', '970101-14-5554'), R(*PEOPLE['sister']), 'sister'), HELD)


@unittest.skip('step 3')        # staff Re-run after the lock (rerun_rejudge) is wired in step 3
class T2Rerun(Base):
    def test_held_google_down_then_rerun_reads_well(self):
        for member, (name, nric) in PEOPLE.items():
            with self.subTest(member):
                self._wipe()
                self.assertEqual(self._go(DOWN, R(name, nric), member), HELD)
                self._rerun(self.new, R(name, nric))
                self.assertEqual(self._state({'good': self.good, 'new': self.new}, member), REPLACED)

    def test_held_down_then_rerun_reads_a_bad_card(self):
        for what, card in (('stranger', STRANGER), ('student', walk.THE_STUDENTS), ('down', DOWN),
                           ('no number', R(walk.MOTHER, '')), ('nothing', R('', ''))):
            with self.subTest(what):
                self._wipe()
                self.assertEqual(self._go(DOWN, walk.HERS), HELD)
                self._rerun(self.new, card)
                self.assertEqual(self._state({'good': self.good, 'new': self.new}), HELD)

    def test_same_slot_held_then_rerun_reads_well(self):
        """Her good card is under the SAME request: a first answer, then a second one Google could not read."""
        self._go(walk.HERS, None)
        self._app(status='interviewing')
        first = self.new
        self.ask.status = 'open'
        self.ask.resolution_doc_id = None
        self.ask.save()
        self._lock()
        held = self._send(DOWN, request_code=self.ask.code)
        self.assertEqual(self._state({'good': first, 'new': held}), HELD)
        self._rerun(held, walk.HERS)
        got = self._state({'good': first, 'new': held})
        print('\nSAME SLOT RERUN', got)
        self.assertEqual(got, REPLACED)

    def test_busy_then_rerun_reads_well(self):
        """The same on the old commit? A busy card was held there too."""
        self.assertEqual(self._go(walk.BUSY, walk.HERS), HELD)
        self._rerun(self.new, walk.HERS)
        self.assertEqual(self._state({'good': self.good, 'new': self.new}), REPLACED)

    def test_held_unread_number_then_rerun_reads_it(self):
        self.assertEqual(self._go(R(walk.MOTHER, ''), walk.HERS), HELD)
        self._rerun(self.new, walk.HERS)
        self.assertEqual(self._state({'good': self.good, 'new': self.new}), REPLACED)

    def test_rerun_of_the_good_live_card_when_google_is_down(self):
        """Staff Re-run on the LIVE good card during an outage must not lose it."""
        self.assertEqual(self._go(STRANGER, walk.HERS), HELD)
        self._rerun(self.good, DOWN)
        self._rerun(self.new, STRANGER)
        self.assertEqual(self._state({'good': self.good, 'new': self.new}), HELD)

    def test_old_good_replaced_copy_rerun_bad(self):
        self.assertEqual(self._go(walk.HERS, walk.HERS), REPLACED)
        self._rerun(self.good, STRANGER)
        self.assertEqual(self._state({'good': self.good, 'new': self.new}), REPLACED)


class T3RightCard(Base):
    """(name on our record, name on the live card, name on the new card)."""
    NAMES = [
        ('KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH', 'KAMALA D/O SUPPIAH'),
        ('KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH', 'KAMALA AP SUPPIAH'),
        ('KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH', 'KAMALA ANAK PEREMPUAN SUPPIAH'),
        ('KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH', 'KAMALA SUPPIAH'),
        ('KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH @ DEVI'),
        ('KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH', 'KAMALA A/P'),
        ('KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH', 'SUPPIAH'),
        ('KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH', 'KAMALA A/P SUPIAH'),
        ('KAMALA A/P SUPPIAH', 'KAMALA A/P SUPPIAH', 'KAM ALA A/P SUPPIAH'),
        ('MUTHU LAKSHMI A/P RAJU', 'MUTHU LAKSHMI A/P RAJU', 'MUTHULETCHUMI A/P RAJOO'),
        ('VIJAYA A/P SUBRAMANIAM', 'VIJAYA A/P SUBRAMANIAM', 'VIJEYA A/P SUBRAMANYAM'),
        ('SITI AMINAH BINTI ABDULLAH', 'SITI AMINAH BINTI ABDULLAH', 'SITI AMINAH BT ABDULLAH'),
        ('SITI AMINAH BINTI ABDULLAH', 'SITI AMINAH BINTI ABDULLAH', 'SITI AMINAH ABDULLAH'),
        ('SITI AMINAH BINTI MOHAMED', 'SITI AMINAH BINTI MOHAMED', 'SITI AMINAH BTE MOHD'),
        ('MARY ANN A/P JOSEPH', 'MARY ANN A/P JOSEPH', 'MARY ANN D/O JOSEPH'),
        ('MARY LIM AH MOI', 'MARY LIM AH MOI', 'LIM AH MOI'),
    ]

    def test_names(self):
        for held, live, new in self.NAMES:
            with self.subTest(new):
                self._wipe()
                self._app(mother_name=held)
                self.assertEqual(self._go(R(new, walk.MOTHER_NRIC), R(live, walk.MOTHER_NRIC)), REPLACED,
                                 ApplicantDocument.objects.latest('id').vision_name)

    def test_the_form_holds_her_other_name_and_her_number_is_the_same(self):
        """Form: nickname. Live card and new card: the same woman, same number, same name."""
        self._app(mother_name='DEVI')
        got = self._go(walk.HERS, walk.HERS)
        self.ask.refresh_from_db()
        print('\nOTHER NAME', got, self.ask.params)
        self.assertEqual(got, REPLACED)

    def test_one_digit_of_the_number_is_misread(self):
        self.assertEqual(self._go(R(walk.MOTHER, '000101-14-5003'), walk.HERS), REPLACED)


class T4LiveIsWrong(Base):
    def test_the_right_card_replaces_a_wrong_live_one(self):
        for member, (name, nric) in PEOPLE.items():
            for what, live in (('stranger', STRANGER), ('student', walk.THE_STUDENTS), ('down', DOWN),
                               ('no number', R(name, '')), ('no name', R('', nric))):
                with self.subTest(member=member, live=what):
                    self._wipe()
                    self.assertEqual(self._go(R(name, nric), live, member), REPLACED)

    def test_no_name_held_a_stranger_over_her_good_card(self):
        """No name on our record, but her own card is live and says who she is."""
        self._app(mother_name='')
        self.assertEqual(self._go(STRANGER, walk.HERS), HELD)

    def test_a_nameless_sister_a_stranger_over_her_good_card(self):
        self._app(other_family_members=[{'role': 'sister', 'name': '', 'occupation': 'clerk'}])
        self.assertEqual(self._go(STRANGER, R(*PEOPLE['sister']), 'sister'), HELD)

    def test_the_student_is_held_while_a_strangers_card_is_live(self):
        self.assertEqual(self._go(walk.THE_STUDENTS, STRANGER), HELD)


class T5TwoUploads(Base):
    def _two(self, first, second, member='mother'):
        one = self._go(first, R(*PEOPLE[member]), member)
        third = self._send(second, member=member, request_code=self.ask.code)
        return one, self._state({'good': self.good, 'new': self.new, 'third': third}, member)

    def test_held_then_right(self):
        for what, bad in (('stranger', STRANGER), ('student', walk.THE_STUDENTS), ('down', DOWN),
                          ('no number', R(walk.MOTHER, ''))):
            with self.subTest(what):
                self._wipe()
                self.assertEqual(self._two(bad, walk.HERS), (HELD, (['third'], 'resolved')))

    def test_many_held_then_right(self):
        self._go(STRANGER, walk.HERS)
        for _ in range(2):
            self._send(STRANGER, request_code=self.ask.code)
        self.ask.refresh_from_db()
        print('\nAFTER 3 TRIES', self.ask.status, self.ask.params)
        third = self._send(walk.HERS, request_code=self.ask.code)
        self.assertEqual(self._state({'good': self.good, 'third': third}), (['third'], 'resolved'))

    def test_right_then_wrong(self):
        """Once the ask is settled the door is shut; with a second open ask it is not."""
        self._go(walk.HERS, walk.HERS)
        self._app(status='interviewing')
        again = self._ask_for('mother')
        self._lock()
        for what, bad in (('stranger', STRANGER), ('student', walk.THE_STUDENTS), ('down', DOWN)):
            with self.subTest(what):
                wrong = self._send(bad, request_code=again.code)
                got = self._state({'good': self.good, 'new': self.new, 'wrong': wrong}, ask=again)
                self.assertEqual(got, (['new'], 'open'))

    @unittest.skip('step 3')    # staff Re-run after the lock
    def test_held_then_rerun_after_the_right_one_is_live(self):
        self._go(DOWN, walk.HERS)
        right = self._send(walk.HERS, request_code=self.ask.code)
        self._rerun(self.new, STRANGER)
        self.assertEqual(self._state({'good': self.good, 'held': self.new, 'right': right}), (['right'], 'resolved'))


class T6Codes(Base):
    def _other_code(self, card, member='mother'):
        name, nric = PEOPLE[member]
        first = self._ask_for(member)
        self.good = self._send(R(name, nric), member=member, request_code=first.code)
        self.ask = self._ask_for(member)
        self._lock()
        self.new = self._send(card, member=member, request_code=self.ask.code)
        return self._state({'good': self.good, 'new': self.new}, member)

    def test_right_under_another_code_settles(self):
        for member, who in PEOPLE.items():
            with self.subTest(member):
                self._wipe()
                got = self._other_code(R(*who), member)
                print('\nOTHER CODE', member, got)
                self.assertEqual(got[1], 'resolved')
                self.assertIn('new', got[0])

    def test_wrong_under_another_code_is_held(self):
        for what, bad in (('stranger', STRANGER), ('student', walk.THE_STUDENTS), ('down', DOWN),
                          ('no number', R(walk.MOTHER, ''))):
            with self.subTest(what):
                self._wipe()
                self.assertEqual(self._other_code(bad), HELD)

    @unittest.skip('step 3')    # staff Re-run after the lock
    def test_held_under_another_code_then_rerun(self):
        self.assertEqual(self._other_code(DOWN), HELD)
        self._rerun(self.new, walk.HERS)
        got = self._state({'good': self.good, 'new': self.new})
        print('\nOTHER CODE RERUN', got)
        self.assertEqual(got[1], 'resolved')
        self.assertIn('new', got[0])

    def test_sent_with_no_code(self):
        for what, card, want in (('right', walk.HERS, REPLACED), ('wrong', STRANGER, HELD), ('down', DOWN, HELD)):
            with self.subTest(what):
                self._wipe()
                self.assertEqual(self._go(card, walk.HERS, code=False), want)


class T7Odd(Base):
    def test_not_an_ic(self):
        with mock.patch(walk.V + 'ic_genuineness', side_effect=lambda *a, **k: {'status': 'not_ic', 'reason': 'x'}):
            self.assertEqual(self._go({'page': b'PNG', 'text': 'RESIT KEDAI RUNCIT RM 12.00'}, None)[1], 'open')

    def test_a_receipt_over_the_good_card(self):
        self.assertEqual(self._go({'page': b'PNG', 'text': 'RESIT KEDAI RUNCIT\nJUMLAH RM 12.00'}, walk.HERS), HELD)

    def test_a_sample_over_the_good_card(self):
        good = self._send(walk.HERS)
        ask = self.ask = self._ask_for('mother')
        self._lock()
        self.sample = True
        new = self._send(walk.HERS, request_code=ask.code)
        self.assertEqual(self._state({'good': good, 'new': new}), HELD)

    def test_an_empty_place_keeps_the_ask_open_on_a_wrong_card(self):
        for member, (name, nric) in PEOPLE.items():
            for what, card in (('stranger', STRANGER), ('student', walk.THE_STUDENTS),
                               ('nothing', R('', '')), ('no name', R('', nric))):
                with self.subTest(member=member, card=what):
                    self._wipe()
                    self.assertEqual(self._go(card, None, member)[1], 'open')

    @unittest.skip('step 3')    # the hourly re-read of a held paper (needs the step-3 sweep selector)
    def test_a_busy_card_read_late_after_the_lock(self):
        for what, late, want in (('right', walk.HERS, REPLACED), ('stranger', STRANGER, HELD),
                                 ('student', walk.THE_STUDENTS, HELD), ('no number', R(walk.MOTHER, ''), HELD)):
            with self.subTest(what):
                self._wipe()
                self.assertEqual(self._go(walk.BUSY, walk.HERS), HELD)
                self._sweep(late)
                self.assertEqual(self._state({'good': self.good, 'new': self.new}), want)

    def test_the_twin_sister(self):
        self._app(other_family_members=[{'role': 'sister', 'name': 'ANITA A/P RAMAN', 'occupation': 'clerk'}])
        twin = R('ANITA A/P RAMAN', '030303-14-0213')
        self.assertEqual(self._go(twin, twin, 'sister'), REPLACED)

    def test_foreign_parent(self):
        bare = R(walk.MOTHER, '')
        self.assertEqual(self._go(bare, bare), REPLACED)
        self._wipe()
        self.assertEqual(self._go(STRANGER, bare), HELD)


@unittest.skip('step 3')        # each case ends with a staff Re-run; test_before_lock_matrix covers the reads
class T8BeforeTheLock(Base):
    """Printed, to compare with e395dbd5e."""
    def test_matrix(self):
        rows = []
        for member, (name, nric) in [(m, PEOPLE[m]) for m in ('mother', 'guardian')]:
            cards = {'right': R(name, nric), 'stranger': STRANGER, 'student': walk.THE_STUDENTS, 'down': DOWN,
                     'no number': R(name, ''), 'no name': R('', nric), 'nothing': R('', ''), 'busy': walk.BUSY}
            for live in (None, 'right', 'stranger', 'no number', 'down'):
                for what, card in cards.items():
                    for code in (True,):
                        self._wipe()
                        got = self._go(card, cards[live] if live else None, member, code=code, lock=False)
                        after = self._rerun(self.new, cards['right']) and self._state(
                            {'good': self.good, 'new': self.new}, member)
                        rows.append(f'MATRIX {member}|{live}|{what}|{code}|{got}|{(self.ask.params or {}).get("attempts")}'
                                    f'|{after}')
        print('\n' + '\n'.join(rows))


class T9SamePersonHeldForEver(Base):
    """The form spells her name one way, her card another. The live card and the new one carry the SAME number and name."""
    SPELT = [('MUTHU LAKSHMI A/P RAJU', 'MUTHU LETCHUMI A/P RAJU'), ('MUTHULAKSHMI A/P RAJU', 'MUTHU LETCHUMI A/P RAJU'),
             ('LAKSHMI A/P RAJU', 'LETCHUMI A/P RAJU'), ('LAKSHMI A/P RAJU', 'LETCHUMY A/P RAJOO'),
             ('SITI AMINAH BINTI MOHAMED', 'SITI AMINAH BINTI MOHD'), ('NUR AISYAH BINTI MUHAMMAD', 'NUR AISYAH BINTI MOHD'),
             ('SARASWATHY A/P GOVINDASAMY', 'SARASVATI A/P GOVINDASAMY'), ('MARY A/P JOSEPH', 'MARIAMMAH A/P JOSEPH'),
             ('DEVI', 'KAMALA A/P SUPPIAH')]

    def test_form_and_card_spell_her_name_differently(self):
        for form, card in self.SPELT:
            with self.subTest(form=form, card=card):
                self._wipe()
                self._app(mother_name=form)
                self.assertEqual(self._go(R(card, walk.MOTHER_NRIC), R(card, walk.MOTHER_NRIC)), REPLACED)

    def test_every_misfit_is_held_and_counted_then_an_officer_takes_it(self):
        """Lead ruling, 15 Dec 2026 (audit fix 2.1a): the design is right. A misfit is held, the old card stays live,
        the ask stays open, and the door shuts only when the ask closes. So every send is a true misfit (a name no
        family member has, and another number): each is taken (201), held and counted as a try; after the try limit
        the ask is handed to an officer (needs_officer_eye) and is still open. A send after that is still taken and
        held; it is no longer counted, as the ask is with an officer."""
        misfit = R('SUNDARI A/P VELU', '010101-14-5999')
        limit = 3                               # doc_stage_max_attempts, the default
        self._go(misfit, walk.HERS)
        sends = [self.new]
        for tries in range(1, limit + 1):
            names = {'good': self.good, **{f'misfit{n}': doc for n, doc in enumerate(sends)}}
            self.assertEqual(self._state(names), HELD, tries)
            self.assertEqual(int((self.ask.params or {}).get('attempts') or 0), tries)
            self.assertEqual(bool((self.ask.params or {}).get('needs_officer_eye')), tries == limit, tries)
            sends.append(self._send(misfit, request_code=self.ask.code))     # _send asserts the 201
        names = {'good': self.good, **{f'misfit{n}': doc for n, doc in enumerate(sends)}}
        self.assertEqual(self._state(names), HELD)
        for doc in sends:
            doc.refresh_from_db()
            self.assertIsNotNone(doc.superseded_at, doc.pk)
        self.assertEqual(int(self.ask.params.get('attempts') or 0), limit)
        self.assertTrue(self.ask.params.get('needs_officer_eye'), self.ask.params)

    def test_a_nameless_guardian_a_stranger_over_the_good_card(self):
        self._app(other_family_members=[{'role': 'guardian', 'name': '', 'occupation': 'clerk'}])
        self.assertEqual(self._go(STRANGER, R(*PEOPLE['guardian']), 'guardian'), HELD)

    def test_a_card_waiting_for_a_second_opinion(self):
        with mock.patch('apps.scholarship.read_errors.ic_second_opinion_deferred', return_value=True):
            got = self._go(walk.HERS, walk.HERS)
        self.assertEqual((got, (self.ask.params or {}).get('attempts', 0)), (HELD, 0))
