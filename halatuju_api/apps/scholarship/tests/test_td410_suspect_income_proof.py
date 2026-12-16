"""TD-410 — owner ruling 2026-10-27, "Suspect shouldn't count", narrowed the same day (option A):
only an income proof flagged as possibly FAKE stops counting.

`income_shown.proof_flagged` is read at every door (the per-earner answer, the gate, the cluster,
Check 2's proof ask, the verdict band, TD-409's hold). Flagged: a `not_<type>` wrong-type score, a
`suspect` payslip that names a family OTHER than `informal` (the model emits none today; a legacy or
future formal-family score), a suspect support letter. NOT flagged: an INFORMAL payslip (the model's
only `suspect` — "not a standard payslip"), no genuineness signal at all, and any EPF until TD-411.
"""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.tests.factories import (
    APPROVED_INFORMAL_FIELDS, clean_card_documents, make_application, make_student,
)

STUDENT, STUDENT_NRIC = 'THENMOZHI A/P KUMARAN', '030303-05-0132'
FATHER, FATHER_NRIC = 'KUMARAN A/L SUBRAMANIAM', '000101-05-5671'
FAKE = 'private'          # a suspect payslip naming a formal family = flagged as possibly fake


def _doc(app, doc_type, *, member='', status=None, seen=None, fields=None, verdict='ok'):
    vf = {'fields': fields or {}, 'student_verdict': verdict, 'error': ''}
    if status is not None:
        vf['authenticity'] = {'status': status, 'probability': 0.5}
        if seen is not None:
            vf['authenticity']['doc_seen'] = seen
    return ApplicantDocument.objects.create(
        application=app, doc_type=doc_type, household_member=member, vision_fields=vf,
        storage_path=f'test/{doc_type}/{ApplicantDocument.objects.count()}', vision_run_at=timezone.now())


class _Case(TestCase):

    def _app(self, stage='profile_complete', **kw):
        kw.setdefault('income_route', 'salary')
        kw.setdefault('income_working_members', ['father'])
        kw.setdefault('mother_occupation', 'homemaker')
        return make_application(
            stage, income_earner='', father_name='Kumaran', father_occupation='private',
            other_family_members=[], student=make_student(name=STUDENT, nric=STUDENT_NRIC), **kw)

    def _father_ic(self, app):
        return ApplicantDocument.objects.create(
            application=app, doc_type='parent_ic', household_member='father', vision_name=FATHER,
            vision_nric=FATHER_NRIC, storage_path=f'test/pic/{app.id}', vision_run_at=timezone.now())

    def _slip(self, app, status, seen=None, member='father'):
        # Signed and stamped: this file is about the GENUINENESS flag. An informal slip also needs its
        # approver since ruling 2A (#374) — `test_income_declarations` owns that rule.
        return _doc(app, 'salary_slip', member=member, status=status, seen=seen,
                    fields={'name': FATHER, 'nric': FATHER_NRIC, 'period': timezone.localdate().strftime('%B %Y'),
                            'gross_income': '1,450.00', **APPROVED_INFORMAL_FIELDS})


class ThePerEarnerAnswer(_Case):

    def test_a_payslip_flagged_as_possibly_fake_shows_no_income_and_says_why(self):
        from apps.scholarship.income_shown import income_shown
        app = self._app()
        slip = self._slip(app, 'suspect', FAKE)
        a = income_shown(app, 'father')
        self.assertIs(a.shown, False)
        self.assertEqual([u.as_dict() for u in a.unusable],
                         [{'doc_id': slip.id, 'doc_type': 'salary_slip', 'reason': 'suspect'}])

    def test_an_informal_payslip_still_counts(self):
        """Owner option A: every live suspect slip is the informal family — an employer's letter-slip."""
        from apps.scholarship.income_shown import income_shown
        for seen in ('informal', 'INFORMAL', None, 'payslip'):    # TD-410 review: an unknown family too
            with self.subTest(seen):
                app = self._app()
                self._slip(app, 'suspect', seen)
                self.assertIs(income_shown(app, 'father').shown, True)

    def test_a_wrong_type_payslip_keeps_its_own_reason(self):
        from apps.scholarship.income_shown import income_shown
        app = self._app()
        self._slip(app, 'not_salary')            # no doc_seen: never read as the informal family
        a = income_shown(app, 'father')
        self.assertIs(a.shown, False)
        self.assertEqual([u.reason for u in a.unusable], ['not_salary'])

    def test_no_genuineness_signal_still_counts(self):
        from apps.scholarship.income_shown import income_shown
        for status in (None, '', 'unchecked', 'genuine', 'likely_genuine'):
            with self.subTest(status):
                app = self._app()
                self._slip(app, status)
                self.assertIs(income_shown(app, 'father').shown, True)

    def test_an_epf_still_counts_whatever_its_score_until_td_411(self):
        """The EPF scorer reads `not_epf` p=0.00 on statements it names `epf` — not trusted yet."""
        from apps.scholarship.income_engine import _member_has_epf_value
        from apps.scholarship.income_shown import income_shown
        for status in ('suspect', 'not_epf', None):
            with self.subTest(status):
                app = self._app()
                _doc(app, 'epf', member='father', status=status, seen='epf',
                     fields={'monthly_contribution': '300.00'})
                self.assertIs(income_shown(app, 'father').shown, True)
                self.assertIs(_member_has_epf_value(app, 'father'), True)

    def test_a_support_letter_is_judged_by_its_approver_not_its_band(self):
        """Since ruling 2A (#374) a support letter is an INFORMAL document: its issuing body and approver
        decide (`income_declaration`), whatever genuineness band it carries; an unchecked one waits."""
        from apps.scholarship.income_engine import has_income_support_doc
        from apps.scholarship.income_shown import income_shown
        checked = {'issuer_header': '', 'approver_name': '', 'approver_title': '', 'has_stamp_or_signature': 'no'}
        for status, extra, shown in (('suspect', APPROVED_INFORMAL_FIELDS, True), ('suspect', checked, False),
                                     (None, APPROVED_INFORMAL_FIELDS, True), (None, {}, False)):
            with self.subTest(status=status, shown=shown):
                app = self._app(income_declared={'father': 1200})
                _doc(app, 'income_support_doc', member='father', status=status,
                     fields={'issuer': 'Penghulu', **extra})
                self.assertIs(income_shown(app, 'father').shown, shown)
                self.assertIs(has_income_support_doc(app, 'father'), shown)


class TheGate(_Case):

    def test_a_payslip_flagged_as_possibly_fake_does_not_clear_the_salary_route(self):
        """It is not verified income, but since #90 Sprint 3 it no longer stops her (see CHANGED below)."""
        from apps.scholarship.income_engine import (household_str_status, member_income_evidenced,
                                                    salary_income_satisfied)
        app = self._app(stage='shortlisted')
        self._father_ic(app)
        self._slip(app, 'suspect', FAKE)
        clean_card_documents(app)
        self.assertIs(member_income_evidenced(app, 'father'), False)
        # TD-1042: the deleted `income_established` was these two live halves, OR-ed.
        self.assertIs(salary_income_satisfied(app), False)
        self.assertEqual(household_str_status(app), (None, None))
        from apps.scholarship.verdict_engine import build_verdict
        income = next(f for f in build_verdict(app) if f['fact'] == 'income')
        # CHANGED: the old gate stopped her (income_evidence_missing:father). The card marks a flagged payslip amber
        # (suspect chip), the Income card is Probable (2 points), and key doc: 2-3 points is not red, so nothing holds
        # her; the officer sees the flag. The slip still counts for nothing as verified income (asserted above).
        self.assertEqual((income['band'], income['points']), ('probable', 2))
        self.assertEqual(document_codes(app), [])

    def test_an_informal_genuine_or_unscored_payslip_still_does(self):
        for status, seen in (('suspect', 'informal'), ('genuine', 'private'), (None, None)):
            with self.subTest(status):
                app = self._app(stage='shortlisted')
                self._father_ic(app)
                self._slip(app, status, seen)
                clean_card_documents(app)
                self.assertEqual(document_codes(app), [])


class CheckTwoAndTheHold(_Case):

    def test_a_flagged_payslip_is_asked_for_again_after_submission(self):
        """The per-member proof ask: the mother works and her only payslip is flagged."""
        from apps.scholarship.check2_queries import sync_check2_queries
        app = self._app(income_working_members=['father', 'mother'], mother_occupation='private',
                        mother_name='Lakshmi')
        self._father_ic(app)
        self._slip(app, 'genuine', 'private')
        self._slip(app, 'suspect', FAKE, member='mother')
        sync_check2_queries(app)
        self.assertTrue(app.resolution_items.filter(code='mother_income_proof_missing', status='open').exists())

    def test_a_flagged_payslip_no_longer_clears_an_str_request(self):
        """TD-409's hold: with only a flagged payslip beside an unmatched STR, the request stays held."""
        from apps.scholarship.models import ResolutionItem
        from apps.scholarship.resolution import sync_resolution_items
        app = self._app(income_route='str', income_working_members=[])
        app.income_earner = 'father'
        app.save(update_fields=['income_earner'])
        item = ResolutionItem.objects.create(application=app, source='system', code='income_proof_missing',
                                             fact='income', kind='doc', doc_type='str')
        self._slip(app, 'suspect', FAKE)
        _doc(app, 'str', fields={'recipient_name': 'KUMARAN A/L SUBRAMANIAM', 'status': 'Lulus',
                                 'year': '2026', 'source_type': 'semakan_status'})   # no card on file
        sync_resolution_items(app)
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')
        self.assertIs(item.params.get('needs_officer_eye'), True)


class TheVerdict(_Case):

    def test_a_salary_route_payslip_flagged_as_possibly_fake_is_not_verified_income(self):
        from apps.scholarship.verdict_engine import build_verdict
        app = self._app(stage='shortlisted')
        self._father_ic(app)
        self._slip(app, 'suspect', FAKE)
        income = next(f for f in build_verdict(app) if f['fact'] == 'income')
        self.assertNotEqual(income['status'], 'verified')
