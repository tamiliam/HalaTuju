"""Request #90 W1 (owner ruling 2026-12-13: "Stranger can be caught by Check 2 or reviewer").

BEFORE submit, when the student's name carries no father's name (no A/L, A/P, BIN, BINTI ...), nobody can judge
the father's link from the names: his Relationship chip is GREY, costs 0 and blocks nothing, at the sign step and
at the submit step. A clear mismatch stays red and blocks. AFTER submit the link is red, as before. A birth
certificate that does not prove the link never makes it worse before submit. Synthetic people only."""
from unittest import mock

from django.utils import timezone

from apps.scholarship import card_chips
from apps.scholarship.card_chips_income import _officer_serializer, income_card_input
from apps.scholarship.card_notes import card_notes
from apps.scholarship.card_points_income import income_route
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, UNVERIFIABLE
from apps.scholarship.income_open_reason import without_unjudged_father_link
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services.completeness import application_completeness
from apps.scholarship.services.confirmation import confirm_profile
from apps.scholarship.services.consent_blockers import IC_SERVICE_DOWN
from apps.scholarship.services.errors import IncompleteProfileError
from apps.scholarship.tests.test_req90_check1_one_earner import OneEarnerBase, OTHER, WHO
from apps.scholarship.tests.test_req90_p2f2d_income_gate import UNVERIFIED

NO_MARKER, MISMATCH = 'ANIS MEERA', 'father_patronymic_mismatch'
GREY, RED, GREEN = ('unknown', 'unknown'), ('not', 'mismatch'), ('verified', 'match')
ROUTES = ('salary', 'str')
#: Child on the certificate, father on the certificate.
SIBLING = (('ARJUN MEERA', '030303-14-9999'), WHO['father'])
STRANGERS = (('ARJUN MEERA', '030303-14-9999'), OTHER)
#: The student's OWN certificate, and it names a different father from the one who sent his papers.
OTHER_FATHER = ((NO_MARKER, '030303-14-0211'), OTHER)


class UnjudgedFatherBase(OneEarnerBase):
    def family(self, name=NO_MARKER, route='salary', submitted=False, bc=None, earner='father', state=1000):
        """The earner's IC and payslip (and, on the STR route, the earner's STR), the student's name as given."""
        app = self.household(submitted=submitted, certificate=False, earner=earner, route=route, **{earner: state})
        app.profile.name = name
        app.profile.save()
        if route == 'str':
            self.str_(app, earner, *WHO[earner])
        if bc:
            (child, child_nric), (father, father_nric) = bc
            self.doc(app, 'birth_certificate', '', {'bc_child_name': child, 'bc_child_nric': child_nric,
                                                    'bc_father_name': father, 'bc_father_nric': father_nric})
        return type(app).objects.get(pk=app.pk)

    def scored(self, app):
        """The father's Relationship chip as the card scores it: (paper, (status, reason))."""
        rows = [(e['doc'], tuple(r[1:3])) for e in income_route(income_card_input(app))['entries']
                for r in e.get('rows') or () if r[0] == 'relationship']
        self.assertEqual(len(rows), 1, rows)
        return rows[0]

    def panel(self, app):
        """The same chip on the father's IC in the Documents panel."""
        ic = ApplicantDocument.objects.get(application=app, doc_type='parent_ic', household_member='father')
        return [(r['status'], r['reason']) for r in card_chips.served_card_chips(ic, _officer_serializer())['rows']
                if r['key'] == 'relationship']

    def note(self, app):
        return next((n for n in card_notes(app, with_income=True) if n['card'] == 'income'), None)

    def submit(self, app):
        """The real submit step, the other sections (story, family, address ...) taken as done."""
        done = application_completeness(app)
        with mock.patch('apps.scholarship.services.confirmation.application_completeness',
                        return_value=dict(done, complete=done['documents_done'])):
            return confirm_profile(app)

    def assertMayGoOn(self, app):
        """The sign step names no income code, and the submit step takes her."""
        self.assertEqual(self.income_codes(app), [])
        self.assertTrue(self.submit(app))
        self.assertEqual(app.status, 'profile_complete')

    def assertHeld(self, app):
        self.assertEqual(self.income_codes(app), [UNVERIFIED])
        with self.assertRaises(IncompleteProfileError):
            self.submit(app)
        self.assertEqual(app.status, 'shortlisted')


class BeforeSubmitTests(UnjudgedFatherBase):
    def test_no_certificate_is_grey_costs_nothing_and_may_go_on(self):
        for route in ROUTES:
            with self.subTest(route=route):
                app = self.family(route=route)
                self.assertEqual(self.codes(self.assertCard(app, CERTAIN, 0)), [])
                self.assertEqual(self.scored(app), ('parent_ic', GREY))
                self.assertEqual(self.panel(app), [GREY])
                self.assertIsNone(self.note(app))
                self.assertMayGoOn(app)

    def test_another_childs_certificate_changes_nothing_and_leaves_no_reason(self):
        """An extra paper never penalises: the same card as with no certificate, and no leftover reason."""
        for route in ROUTES:
            for bc in (SIBLING, STRANGERS):
                with self.subTest(route=route, bc=bc[1][0]):
                    app = self.family(route=route, bc=bc)
                    self.assertEqual(self.codes(self.assertCard(app, CERTAIN, 0)), [])
                    self.assertEqual((self.scored(app), self.panel(app)), (('parent_ic', GREY), [GREY]))
                    self.assertIsNone(self.note(app))
                    self.assertMayGoOn(app)

    def test_her_own_certificate_naming_another_father_is_still_grey(self):
        """Lead ruling A, 2026-12-13: her name has no marker, so the link stays one nobody can judge from it."""
        for route in ROUTES:
            with self.subTest(route=route):
                app = self.family(route=route, bc=OTHER_FATHER)
                self.assertEqual(self.codes(self.assertCard(app, CERTAIN, 0)), [])
                self.assertEqual((self.scored(app), self.panel(app)), (('parent_ic', GREY), [GREY]))
                self.assertIsNone(self.note(app))
                self.assertMayGoOn(app)

    def test_her_own_certificate_still_proves_the_link(self):
        for route in ROUTES:
            with self.subTest(route=route):
                app = self.family(route=route, bc=((NO_MARKER, '030303-14-0211'), WHO['father']))
                self.assertCard(app, CERTAIN, 0)
                self.assertEqual(self.scored(app), ('birth_certificate', GREEN))

    def test_a_clear_mismatch_is_red_and_blocks(self):
        for route in ROUTES:
            for bc in (None, SIBLING):
                with self.subTest(route=route, bc=bool(bc)):
                    app = self.family(name='ANIS A/P GOPAL', route=route, bc=bc)
                    self.assertIn(MISMATCH, self.codes(self.assertCard(app, UNVERIFIABLE, 6)))
                    self.assertEqual((self.scored(app), self.panel(app)), (('parent_ic', RED), [RED]))
                    note = self.note(app)
                    self.assertEqual((note['blocks'], [(i['chip'], i['state']) for i in note['found']]),
                                     (True, [('relationship', 'red')]))
                    self.assertHeld(app)

    def test_a_father_name_from_anak_or_bt_that_does_not_fit_is_grey(self):
        """TD-408: such a name answers 'match' or 'unknown', never a mismatch."""
        for joiner in ('ANAK', 'AK', 'BT', 'BTE'):
            with self.subTest(joiner=joiner):
                app = self.family(name=f'ANIS {joiner} GOPAL')
                self.assertCard(app, CERTAIN, 0)
                self.assertEqual(self.scored(app), ('parent_ic', GREY))
                self.assertMayGoOn(app)
                self.assertEqual(self.scored(self.family(name=f'ANIS {joiner} RAMAN')), ('parent_ic', GREEN))

    def test_his_card_still_being_read_waits_and_is_never_her_fault(self):
        """The card waits and gives no income block. Our own unfinished read still holds the sign step in our
        name, as for every earner's IC (lead ruling a, 2026-12-12)."""
        app = self.family()
        ApplicantDocument.objects.filter(application=app, doc_type='parent_ic').update(
            vision_run_at=None, vision_name='', vision_nric='')
        app = type(app).objects.get(pk=app.pk)
        fact = self.fact(app)
        self.assertEqual((fact['waiting'], fact['status']), (True, 'review'))        # Waiting, not a green card
        self.assertEqual(self.scored(app), ('parent_ic', ('unknown', 'pending')))
        self.assertEqual(self.income_codes(app), [IC_SERVICE_DOWN])
        self.assertNotIn(MISMATCH, self.codes(fact))

    def test_a_grey_link_hides_no_other_fault(self):
        """Only the link is free: his missing income paper costs what it costs a student whose name links him."""
        linked = self.fact(self.family(name='ANIS A/P RAMAN', state='ic'))['points']
        app = self.family(state='ic', bc=SIBLING)
        self.assertCard(app, UNVERIFIABLE, linked)
        self.assertHeld(app)


class AfterSubmitTests(UnjudgedFatherBase):
    def test_a_link_nobody_can_judge_is_red(self):
        for route in ROUTES:
            for bc, code in ((None, 'income_unverified_needs_interview'), (SIBLING, MISMATCH), (STRANGERS, MISMATCH)):
                with self.subTest(route=route, bc=bool(bc)):
                    app = self.family(route=route, bc=bc, submitted=True)
                    self.assertEqual(self.codes(self.assertCard(app, UNVERIFIABLE, 6)), [code])
                    self.assertEqual((self.scored(app), self.panel(app)), (('parent_ic', RED), [RED]))
                    self.assertEqual([(i['chip'], i['state']) for i in self.note(app)['found']],
                                     [('relationship', 'red')])

    def test_her_own_certificate_naming_another_father_is_red(self):
        """Lead ruling A, 2026-12-13."""
        for route in ROUTES:
            with self.subTest(route=route):
                app = self.family(route=route, bc=OTHER_FATHER, submitted=True)
                self.assertCard(app, UNVERIFIABLE, 6)
                self.assertEqual(self.scored(app)[1][0], 'not')
                self.assertEqual([(i['chip'], i['state']) for i in self.note(app)['found']],
                                 [('relationship', 'red')])

    def test_a_father_name_from_anak_or_bt_that_does_not_fit_is_red(self):
        """Lead ruling B, 2026-12-13."""
        for joiner in ('ANAK', 'AK', 'BT', 'BTE'):
            with self.subTest(joiner=joiner):
                app = self.family(name=f'ANIS {joiner} GOPAL', submitted=True)
                self.assertCard(app, UNVERIFIABLE, 6)
                self.assertEqual(self.scored(app), ('parent_ic', RED))

    def test_the_same_student_turns_red_at_submit(self):
        for bc in (SIBLING, OTHER_FATHER):
            with self.subTest(child=bc[0][0]):
                app = self.family(bc=bc)
                self.assertCard(app, CERTAIN, 0)
                app.profile_completed_at = timezone.now()
                app.save()
                self.assertCard(type(app).objects.get(pk=app.pk), UNVERIFIABLE, 6)


class UnchangedTests(UnjudgedFatherBase):
    def test_a_marker_out_of_place_stays_amber_before_and_after(self):
        for submitted in (False, True):
            with self.subTest(submitted=submitted):
                app = self.family(name='ANIS A/P SIVA', submitted=submitted)     # his card: RAMAN A/L SIVA
                self.assertCard(app, PROBABLE, 2)
                self.assertEqual(self.scored(app), ('parent_ic', ('partial', 'uncertain')))
                self.assertEqual(self.income_codes(app), [])

    def test_a_mother_without_a_certificate_still_owes_it(self):
        for route in ROUTES:
            for submitted in (False, True):
                with self.subTest(route=route, submitted=submitted):
                    app = self.family(route=route, earner='mother', submitted=submitted)
                    self.assertIn('birth_cert_missing', self.codes(self.assertCard(app, UNVERIFIABLE)))
                    if not submitted:
                        self.assertHeld(app)

    def test_only_the_father_leaves_the_reason(self):
        """The salary builder names a guardian on the same line: her name stays, and so does the line."""
        app = self.family()
        line = {'code': MISMATCH, 'params': {'members': ['father', 'guardian']}}
        other = {'code': 'earner_ic_missing', 'params': {'members': ['father']}}
        self.assertEqual(without_unjudged_father_link(app, [line, other]),
                         [{'code': MISMATCH, 'params': {'members': ['guardian']}}, other])
        self.assertEqual(line['params']['members'], ['father', 'guardian'])          # the builder's item is not touched
        clear = self.family(name='ANIS A/P GOPAL')
        self.assertEqual(without_unjudged_father_link(clear, [line]), [line])
        self.assertEqual(without_unjudged_father_link(self.family(submitted=True), [line]), [line])
