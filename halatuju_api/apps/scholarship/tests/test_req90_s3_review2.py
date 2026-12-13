"""Request #90 Sprint 3, adversarial review round 2: the faults it found, each with its own test.

Key document halatuju_api/docs/card-points-system.html (STR ownership; "Extra proof can only help"; principle
10, a document still being read gives no colour). Synthetic people only.
"""
from unittest import mock

from django.utils import timezone

from apps.scholarship.card_chips_income import _officer_serializer, _str_holder, served_income_chips
from apps.scholarship.card_notes import NOT_COMPARED, card_notes, student_notes
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services.consent_blockers import IC_SERVICE_DOWN
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.services.income_gate import STR_OF_SIBLING, income_gate
from apps.scholarship.services.read_retry import run_service_retries, service_error_documents
from apps.scholarship.tests.test_req90_check1_one_earner import OTHER, WHO, OneEarnerBase
from apps.scholarship.tests.test_req90_s3_review1 import OUTAGE, fresh


def income_row(app, **kw):
    return next(n for n in card_notes(app, with_income=True, **kw) if n['card'] == 'income')


class AShortNameOnAnIcTests(OneEarnerBase):
    """An IC that shows one name only also "matches" every page that prints that name as somebody's father."""

    def case(self, father_name, holder, submitted=False):
        app = self.household(route='str', earner='', submitted=submitted, **{holder: 'ic'})
        self.ic(app, 'father', father_name, WHO['father'][1])
        self.str_(app, '', *WHO[holder])
        return fresh(app)

    def test_the_parent_who_matches_on_name_and_number_holds_the_str(self):
        for submitted in (False, True):
            for father_name, holder in (('MANIAM', 'mother'), ('MUTHU', 'guardian')):
                with self.subTest(holder=holder, submitted=submitted):
                    app = self.case(father_name, holder, submitted)
                    self.assertEqual(_str_holder(app, app.documents.get(doc_type='str')), holder)
                    self.assertIn(self.fact(app)['band'], (CERTAIN, PROBABLE))
                    self.assertEqual(self.income_codes(app), [])

    def test_nobody_matches_on_both_so_the_person_named_stays(self):
        """The father's name with the mother's number: two half matches, as before."""
        app = self.household(route='str', earner='father', father='ic', mother='ic')
        self.str_(app, 'father', WHO['father'][0], WHO['mother'][1])
        app = fresh(app)
        self.assertEqual(_str_holder(app, app.documents.get(doc_type='str')), 'father')


class AnotherEarnerClearsOurHoldTests(OneEarnerBase):
    """Any one good earner is enough (owner, 2026-12-13), also while another earner's IC waits on our service."""

    def test_a_parent_a_guardian_or_a_sibling_clears_it(self):
        for who in ('guardian', 'brother', 'sister'):
            with self.subTest(who=who):
                app = self.household(father=9000, mother='ic ours', **{who: 1500})
                self.assertEqual(self.income_codes(app), [])

    def test_nobody_good_keeps_it(self):
        app = self.household(father=9000, mother='ic ours', brother=9000)
        self.assertEqual(self.income_codes(app), [IC_SERVICE_DOWN])


class ASiblingsStrTests(OneEarnerBase):
    def siblings(self, who='brother'):
        app = self.household(route='str', father='ic')
        self.ic(app, who, *WHO['brother'])
        self.str_(app, who, *WHO['brother'])
        return fresh(app)

    def rows(self, app):
        return served_income_chips(app.documents.get(doc_type='str'), None)['rows']

    def test_the_drawer_shows_the_cards_red_chip(self):
        for who in ('brother', 'sister'):
            with self.subTest(who=who):
                app = self.siblings(who)
                row = next(r for r in self.rows(app) if r['key'] == 'relationship')
                self.assertEqual((row['status'], row['reason']), ('not', 'mismatch'))

    def test_a_parents_str_has_no_such_chip(self):
        app = self.household(route='str', father='ic')
        self.str_(app, 'father', *WHO['father'])
        self.assertNotIn('relationship', {r['key'] for r in self.rows(fresh(app))})

    def test_the_student_is_told_why(self):
        self.assertEqual(income_gate(self.siblings())['reasons'],
                         [{'code': STR_OF_SIBLING, 'member': 'brother', 'doc_type': 'str'}])


class ARedFatherRowTests(OneEarnerBase):
    """BrightPath #23 (owner 2026-09-08): a red father row on the birth certificate never stops a student whose
    mother is the earner. Asked of the sign step and the submit step (both read ``document_codes``)."""

    def test_it_does_not_hold_the_mothers_payslip(self):
        app = self.household(mother=1000, father='ic', earner='mother')
        self.assertEqual(self.income_codes(app), [])
        bc = app.documents.get(doc_type='birth_certificate')
        fields = dict(bc.vision_fields['fields'], bc_father_name=OTHER[0], bc_father_nric=OTHER[1])
        bc.vision_fields = dict(bc.vision_fields, fields=fields)
        bc.save(update_fields=['vision_fields'])
        app = fresh(app)
        certificate = app.documents.get(doc_type='birth_certificate')
        chips = served_income_chips(certificate, _officer_serializer())['rows']
        self.assertEqual({c['earner']: c['status'] for c in chips if c['key'] == 'relationship'},
                         {'mother': 'verified', 'father': 'not'})
        self.assertFollows(app, 'mother', CERTAIN)
        self.assertEqual(document_codes(app), [])


class TheNoteTests(OneEarnerBase):
    def test_a_probable_card_with_nothing_found_says_which_check_is_not_done(self):
        app = self.household(earner='guardian', guardian=1000)
        row = income_row(app)
        self.assertEqual((row['band'], row['found'], row['needed']), (PROBABLE, [], []))
        self.assertEqual(row['held'], [{'code': NOT_COMPARED, 'params': {'members': ['guardian']}}])

    def test_the_students_copy_has_no_points_and_no_band(self):
        notes = card_notes(self.household(father='wrong'), with_income=True)
        self.assertTrue(any(n['found'] for n in notes))
        copy = student_notes(notes)
        for old, new in zip(notes, copy):
            self.assertEqual(set(old) - set(new), {'points', 'band'})
            for i, j in zip(old['found'], new['found']):
                self.assertEqual(set(i) - set(j), {'points'})


class ATypedAmountBesideAPayslipBeingReadTests(OneEarnerBase):
    def test_it_does_not_count_because_an_str_is_on_file(self):
        """The STR is approved, so it is valid for the household, but its holder's IC is missing."""
        for typed in (900, 9000):
            with self.subTest(typed=typed):
                app = self.household(father='reading', typed={'father': typed})
                with mock.patch('apps.scholarship.income_engine.amounts.has_valid_str', return_value=True):
                    fact = self.fact(app)
                    self.assertTrue(fact['waiting'])
                    self.assertNotEqual(fact['band'], RULE_NOT_MET)
                    self.assertEqual(self.income_codes(app), [])


class TheSweepAndAFailingVisionTests(OneEarnerBase):
    def unread(self, **states):
        app = self.household(**(states or {'father': 1000}))
        ApplicantDocument.objects.filter(application=app, doc_type='parent_ic').update(
            vision_name='', vision_nric='', vision_error=OUTAGE, vision_run_at=timezone.now())
        return app, [d for d in service_error_documents(50) if d.application_id == app.pk]

    def run_with(self, picked, read):
        with mock.patch('apps.scholarship.vision.run_vision_for_document', side_effect=read) as asked, \
                mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False):
            return run_service_retries(picked), asked.call_count

    def test_the_marker_is_on_the_row_while_it_is_read_and_comes_off_after(self):
        _app, (ic,) = self.unread()
        seen = []

        def read(doc, *a, **kw):
            seen.append(ApplicantDocument.objects.get(pk=doc.pk).vision_error)
            return {'error': OUTAGE}
        self.assertEqual(self.run_with([ic], read)[0], (1, 0, 1))
        self.assertEqual(seen, ['reprocess_attempted'])
        self.assertEqual(ApplicantDocument.objects.get(pk=ic.pk).vision_error, OUTAGE)

    def test_a_read_that_crashes_is_tried_again_and_one_that_kills_the_process_is_not(self):
        app, (ic,) = self.unread()
        self.run_with([ic], RuntimeError('x'))
        self.assertEqual(ApplicantDocument.objects.get(pk=ic.pk).vision_error, 'reprocess_failed')
        mine = [d for d in service_error_documents(50) if d.application_id == app.pk]
        self.assertEqual([d.pk for d in mine], [ic.pk])
        with self.assertRaises(KeyboardInterrupt):
            self.run_with(mine, KeyboardInterrupt())
        self.assertEqual([d for d in service_error_documents(50) if d.application_id == app.pk], [])

    def test_it_stops_at_the_first_failure_of_our_vision_and_not_at_a_bad_file(self):
        _app, picked = self.unread(father=1000, mother=1000)
        self.assertEqual(len(picked), 2)
        self.assertEqual(self.run_with(picked, lambda d, *a, **k: {'error': OUTAGE}), ((1, 0, 1), 1))
        _app, picked = self.unread(father=1000, mother=1000)
        self.assertEqual(self.run_with(picked, lambda d, *a, **k: {'error': 'Bad image data.'}), ((2, 0, 2), 2))
