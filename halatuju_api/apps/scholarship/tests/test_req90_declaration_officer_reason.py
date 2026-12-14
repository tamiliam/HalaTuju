"""Request #90: a father's letter in the payslip slot that says the person has no work (read as a declaration,
stored authenticity 'suspect', no amount, no period, no employer, signed and stamped). What the officer's drawer
is told. Synthetic data only."""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.income_shown import income_shown
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import make_application, make_student


class DeclarationReasonTests(TestCase):
    def _case(self, **approval):
        app = make_application('shortlisted', student=make_student(name='ANIS A/P RAMAN', household_size=5),
                               income_route='salary', income_earner='father', income_working_members=['father'])
        fields = {'gross_income': '', 'net_income': '', 'employer': '', 'period': '', **approval}
        doc = ApplicantDocument.objects.create(
            application=app, doc_type='salary_slip', household_member='father', vision_run_at=timezone.now(),
            storage_path=f'{app.id}/salary_slip/x',
            vision_fields={'fields': fields, 'warnings': [], 'student_verdict': 'ok', 'error': '',
                           'authenticity': {'status': 'suspect', 'doc_seen': 'declaration'}})
        return app, doc

    def _reasons(self, **approval):
        app, doc = self._case(**approval)
        return income_shown(app, 'father'), doc

    def test_a_signed_stamped_declaration_without_a_named_signer_reads_as_the_approver_rule_not_suspect(self):
        shown, doc = self._reasons(has_stamp='yes', has_signature='yes')
        self.assertFalse(shown.shown)
        self.assertEqual([(u.doc_id, u.reason) for u in shown.unusable], [(doc.id, 'approval_no_header_approver')])

    def test_a_declaration_not_yet_checked_reads_as_unchecked_not_suspect(self):
        shown, doc = self._reasons()
        self.assertEqual([u.reason for u in shown.unusable], ['approval_unchecked'])

    def test_a_declaration_that_carries_both_is_shown_and_names_no_reason(self):
        shown, _doc = self._reasons(has_stamp='yes', has_signature='yes', approver_name='X', issuer_header='Y')
        self.assertTrue(shown.shown)
        self.assertEqual(shown.unusable, ())

    def test_no_declaration_ever_gets_the_suspect_reason(self):
        """income_shown's `suspect` is for a flagged payslip family / EPF / letter only: the officer drawer's
        red line 'its genuineness check flagged it' can never print for a declaration (it is informal, so the
        approver rule speaks for it first)."""
        for ap in ({}, {'has_stamp': 'yes'}, {'has_stamp': 'yes', 'has_signature': 'yes'},
                   {'has_stamp': 'no', 'has_signature': 'no'}):
            shown, _doc = self._reasons(**ap)
            self.assertNotIn('suspect', [u.reason for u in shown.unusable], ap)
