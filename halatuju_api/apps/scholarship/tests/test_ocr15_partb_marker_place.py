"""OCR-15 part B (owner option A, 29 Nov 2026): the parentage marker must sit in the father's place.

The student's marker (their father's name, after the joiner on their own card) must be the card's
OWN name (before the joiner) on the father's card, and the card's father's name (after it) on a
brother's or sister's card. Marker on the card but in the wrong place, while today says match ->
'pending' (a reviewer looks; no student ticket, no reason shown). Part B never adds a green and
never moves anything but match. Every name here is made up.
"""
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.courses.models import StudentProfile
from apps.scholarship import income_engine
from apps.scholarship.income_engine import relationships as rel
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication, ScholarshipCohort
from apps.scholarship.vision import relationship_name_match


def _today(student, card):
    """The father rule before part B, replicated: marker anywhere on the card -> match."""
    father = rel.father_name_from_ic(student)
    if not father:
        return 'unknown'
    if not (card or '').strip():
        return 'unknown' if rel._newly_derived(student) else 'pending'
    if relationship_name_match(father, card) != 'mismatch':
        return 'match'
    return 'unknown' if rel._newly_derived(student) else 'mismatch'


class TestMarkerPlace(SimpleTestCase):
    def test_convert_child_goes_to_pending(self):
        # The owner's accepted cost: the father's own name is not the child's marker.
        student, card = 'SITI BINTI ABDULLAH', 'JOHN BIN ABDULLAH'
        self.assertEqual(_today(student, card), 'match')
        self.assertTrue(rel.marker_out_of_place('father', student, card))
        self.assertEqual(rel.father_relationship(student, card), 'pending')
        self.assertEqual(rel.member_relationship_status('father', student, card), 'pending')

    def test_brother_card_in_the_father_slot_goes_to_pending(self):
        student, card = 'KAVIN A/L MURUGESAN', 'RAVIN A/L MURUGESAN'
        self.assertEqual(_today(student, card), 'match')
        self.assertEqual(rel.member_relationship_status('father', student, card), 'pending')

    def test_real_father_card_stays_green(self):
        for student, card in (('KAVIN A/L MURUGESAN', 'MURUGESAN A/L SAMYNATHAN'),
                              ('NURUL BINTI HASSANUDIN', 'HASSANUDIN BIN OSMANALI'),
                              ('PRIYA A/P MURUGESAN', 'MURUGESAN S/O SAMYNATHAN')):
            with self.subTest(card=card):
                self.assertFalse(rel.marker_out_of_place('father', student, card))
                self.assertEqual(rel.member_relationship_status('father', student, card), 'match')

    def test_sibling_slots_expect_the_marker_after_the_joiner(self):
        student = 'KAVIN A/L MURUGESAN'
        for member in ('brother', 'sister'):
            with self.subTest(member=member):
                self.assertEqual(rel.member_relationship_status(
                    member, student, 'RAVIN A/L MURUGESAN'), 'match')
                self.assertEqual(rel.member_relationship_status(
                    member, student, 'MURUGESAN A/L SAMYNATHAN'), 'pending')

    def test_cannot_work_out_the_place_stays_as_today(self):
        student = 'KAVIN A/L MURUGESAN'
        for card in ('MURUGESAN SAMYNATHAN',          # no joiner
                     'SAMYNATHAN MURUGESAN',          # no joiner, marker last
                     'RAVIN ANAK MURUGESAN',          # a joiner outside the owner's list
                     'MURUGESAN A/L',                 # nothing after the joiner
                     '',                              # blank card
                     'RAJENDRAN A/L KANNAPPAN'):      # today's no-match
            with self.subTest(card=card):
                self.assertFalse(rel.marker_out_of_place('father', student, card))
                self.assertEqual(rel.father_relationship(student, card), _today(student, card))

    def test_todays_no_match_is_unchanged(self):
        student, card = 'KAVIN A/L MURUGESAN', 'RAJENDRAN A/L KANNAPPAN'
        self.assertEqual(rel.member_relationship_status('father', student, card), 'mismatch')

    def test_newly_derived_marker_is_never_moved(self):
        # TD-408's promise: a marker only a bare ANAK / BT gives never yields a new pending.
        for student in ('JAMES ANAK MURUGESAN', 'AISYAH BT HASSANUDIN'):
            for card in ('RAVIN A/L MURUGESAN', 'OSMAN BIN HASSANUDIN'):
                with self.subTest(student=student, card=card):
                    self.assertFalse(rel.marker_out_of_place('father', student, card))
                    self.assertEqual(rel.father_relationship(student, card), _today(student, card))

    def test_only_moves_match_to_pending(self):
        cases = [('SITI BINTI ABDULLAH', c) for c in ('JOHN BIN ABDULLAH', 'ABDULLAH BIN OSMANALI',
                                                     'ABDULLAH', '', 'YUSOF BIN KARIMAN')]
        cases += [('KAVIN A/L MURUGESAN', c) for c in ('RAVIN A/L MURUGESAN', 'RAJENDRAN A/L SAMY')]
        for student, card in cases:
            for member in ('father', 'brother', 'sister'):
                with self.subTest(student=student, card=card, member=member):
                    was = _today(student, card)
                    now = rel.father_relationship(student, card, member)
                    self.assertTrue(now == was or (was, now) == ('match', 'pending'))

    def test_other_members_are_never_position_checked(self):
        for member in ('mother', 'guardian', ''):
            self.assertFalse(rel.marker_out_of_place(member, 'SITI BINTI ABDULLAH', 'JOHN BIN ABDULLAH'))


class TestPendingReachesNoStudent(TestCase):
    """The DB path: a brother's card in the father's slot is pending, so no red, no ticket, no coach
    line, and the student payload carries exactly the keys (and chips) a green card does."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='pb', name='B40', year=2026)

    def _app(self, suffix, card_name):
        p = StudentProfile.objects.create(
            supabase_user_id=f'pb-{suffix}', name='KAVIN A/L MURUGESAN', nric='050505-05-0505',
            household_income=1500, household_size=5)
        app = ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=p, status='shortlisted',
            income_route='salary', income_working_members=['father'])
        ic = ApplicantDocument.objects.create(
            application=app, doc_type='parent_ic', household_member='father',
            storage_path=f'x/pic/{suffix}', vision_run_at=timezone.now(), vision_name=card_name)
        ApplicantDocument.objects.create(
            application=app, doc_type='salary_slip', household_member='father',
            storage_path=f'x/slip/{suffix}', vision_run_at=timezone.now(), vision_name=card_name)
        return app, ic

    def test_pending_gives_no_ticket_and_no_reason(self):
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        from apps.scholarship.services.blockers import document_red_blockers
        from apps.scholarship.verdict_engine import build_verdict
        green_app, green_ic = self._app('g', 'MURUGESAN A/L SAMYNATHAN')
        app, ic = self._app('p', 'RAVIN A/L MURUGESAN')

        self.assertEqual(income_engine.student_income_ic_check(green_ic)['name_status'], 'match')
        self.assertEqual(income_engine.student_income_ic_check(ic)['name_status'], 'pending')
        self.assertEqual(document_red_blockers(app), document_red_blockers(green_app))
        self.assertNotEqual(income_engine.income_cluster_advice(app, 'father'),
                            'income_relationship_mismatch')
        self.assertFalse(income_engine.member_cluster_complete(app, 'father'))   # never green
        codes = [i['code'] for f in build_verdict(app) for k in ('evidence', 'unresolved')
                 for i in f.get(k) or []]
        self.assertNotIn('father_patronymic_mismatch', codes)
        self.assertNotIn('relationship_confirmed', codes)

        data, green = (ApplicantDocumentSerializer(d).data for d in (ic, green_ic))
        self.assertEqual(set(data), set(green))
        self.assertEqual(set(data['income_ic_check']), set(green['income_ic_check']))
        self.assertEqual(data['chips'], green['chips'])
