"""Code health H8 — CHARACTERISATION of every api home of one question:

    "has this household shown what it earns?"

TD-235 says the income rule has four homes and only one of them is ever updated. This file is
the table that proves it, ONE SCENARIO AT A TIME, against the UNCHANGED tree. Nothing here
asserts what the code *should* do — every expected value was read off the code as it stands on
2026-09-19 and is pinned so a later unification cannot move it without saying so.

⚠ THIS IS AN ELIGIBILITY PATH. "Income evidenced?" decides whether a student may submit
(the card gate, ``document_codes``), whether an already-submitted student reads complete on her
page, in the officer lists and at the hand-off check (``services.application_completeness``; it no
longer moves a case, owner ruling 13 Dec 2026), what the officer is asked to chase (``income_engine.household_status_gaps``), and what the verdict paints
(``verdict_engine._verdict_income``). No expected value in this file may be EDITED to make a
refactor green. If a home's answer moves, that is a behaviour change in an eligibility path and
it stops the sprint.

THE HOMES CHARACTERISED HERE (see the sprint report for the full map with file:line)

  H-A  ``income_engine.member_income_evidenced``     — the SERVED answer (owner 2026-07-25:
       income is shown ANY ONE way — a usable payslip, a readable EPF, a declared amount + a
       supporting letter, or a non-breached household STR).
  H-B  the card gate ``document_codes``                 — may a NOT-YET-SUBMITTED student submit?
       Reads H-A. (Also short-circuits on ``household_str_status`` / ``salary_income_satisfied``.)
  H-C  ``services.application_completeness``         — does an ALREADY-SUBMITTED student still
       read complete? The FROZEN GATE: a 5-June-2026 set of three DOCUMENT TYPES, OR-ed with
       ``any_member_income_evidenced`` since BrightPath #21.
  H-D  ``income_engine.income_requirements`` / ``salary_member_blocks`` — what shall we DRAW?
       A private list of doc-type literals; knows nothing of the fourth way.
  H-E  ``verdict_engine._verdict_income``            — what does the VERDICT say? Re-derives
       "financial evidence present" from ``salary_slip`` / ``epf`` document PRESENCE plus
       ``earner_monthly_income``'s source — it does NOT call H-A.
  H-F  ``income_engine._member_income_documented`` / ``member_income_status`` — what does the
       officer CHASE? Re-derives from ``salary_slip`` / ``epf`` presence. Its blindness to the
       STR is DELIBERATE and documented (owner 2026-07-16, the salary-picture asks).

Every ``# H8-FINDING:`` comment below marks a scenario where two homes disagree TODAY, in
production, on the same household. Those are reported, never silently reconciled.

Fixtures come from the H5 factory (``apps.scholarship.tests.factories``); personal data is
obviously fake.
"""
from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.scholarship import family_asks, income_engine, services, verdict_engine
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.verdict_income_salary import verdict_income_salary
from apps.scholarship.tests.factories import (APPROVED_INFORMAL_FIELDS, make_application, make_cohort,
                                              make_student)
from apps.scholarship.tests.factories import create_document

# ── Document builders ───────────────────────────────────────────────────────────────────────
#: A salary slip whose OCR read a clean monthly gross. No authenticity signal → the
#: ``_salary_slip_not_wrongtype`` fail-open treats it as a real payslip (a legacy/unscored slip
#: must keep counting — that is the documented behaviour, not an oversight).
_SLIP_FIELDS = {'gross': 'RM 1,800.00', 'net': 'RM 1,650.00', 'period': '08/2026'}
#: An EPF statement from which ``_epf_monthly_salary`` CAN derive a figure (employee share ÷ 11%).
_EPF_READABLE = {'employee_contribution_total': 'RM 1,188.00', 'months_counted': '6',
                 'statement_date': '07/2026'}
#: An EPF statement nothing can be read off — present, but it documents nothing.
_EPF_BLANK = {'statement_date': ''}


def _doc(app, doc_type, member='', *, fields=None, authenticity=None, superseded=False,
         name='', nric=''):
    """One stored document. ``fields`` lands under ``vision_fields['fields']`` exactly as the
    extractor writes it; ``authenticity`` under ``vision_fields['authenticity']['status']``."""
    vf = {}
    if fields is not None:
        vf['fields'] = dict(fields)
        # Read and clean, as the extractor stores a paper the student may keep (#90 card gate).
        vf.update(warnings=[], student_verdict='ok', error='')
        if doc_type == 'epf' and fields.get('employee_contribution_total'):
            vf['fields'].setdefault('name', FATHER_NAME)
            vf['fields'].setdefault('nric', FATHER_NRIC)
        if doc_type == 'salary_slip':   # the card reads the name, the NRIC and the pay period of the slip
            today = timezone.localdate()
            vf['fields'].setdefault('name', FATHER_NAME)
            vf['fields'].setdefault('nric', FATHER_NRIC)
            vf['fields'].setdefault('gross_income', vf['fields'].get('gross', 'RM 1,800.00'))
            vf['fields']['period'] = today.replace(day=1).strftime('%B %Y')
    if authenticity is not None:
        vf['authenticity'] = {'status': authenticity}
    d = create_document(
        application=app, doc_type=doc_type, household_member=member,
        storage_path=f'fake/{doc_type}/{member or "household"}/{app.id}',
        vision_fields=vf, vision_name=name, vision_nric=nric,
        vision_run_at=timezone.now() if (name or nric or fields is not None) else None)
    if superseded:
        ApplicantDocument.objects.filter(id=d.id).update(superseded_at=timezone.now())
        d.refresh_from_db()
    return d


def _str_doc(app, *, status='Lulus', year='2026', source_type='semakan_status',
             recipient_name='', recipient_nric='', authenticity=None, member=''):
    return _doc(app, 'str', member, authenticity=authenticity, fields={
        'status': status, 'year': year, 'source_type': source_type,
        'recipient_name': recipient_name, 'recipient_nric': recipient_nric})


# ── The scenario table ──────────────────────────────────────────────────────────────────────
#: Obviously-fake household. The father's patronymic links him to the student so the
#: relationship arm of ``member_cluster_complete`` is not what any scenario is measuring.
STUDENT_NAME = 'Anbu A/L Devaraj'
FATHER_NAME = 'Devaraj A/L Munusamy'
FATHER_NRIC = '030303-14-5001'



def income_gate_codes(app):
    """The income codes the card gate would hold this household on before submit (#90 sprint 3).

    The gate is silent on a submitted row, so read it on an in-memory copy with the stamp cleared."""
    app.profile_completed_at = None
    return sorted(c for c in document_codes(app) if c.startswith(('income', 'ic_service')))

class IncomeHomesBase(TestCase):
    """Builds a household at a named income state and asks EVERY home about it."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(year=2026)

    def _app(self, *, route='salary', members=('father',), earner='',
             submitted=False, declared=None, father_occupation='private',
             mother_occupation='homemaker', other_family_members=None):
        """An application at the income state a scenario needs.

        ``submitted=True`` walks the factory to ``profile_complete`` — the state that makes
        ``application_completeness`` take its GRANDFATHERED branch (``profile_completed_at``
        is set). ``submitted=False`` leaves it on the live, strict branch.
        """
        student = make_student(name=STUDENT_NAME)
        app = make_application(
            'profile_complete' if submitted else 'submitted',
            cohort=self.cohort, student=student,
            income_route=route,
            income_earner=earner,
            income_working_members=list(members),
            income_declared=dict(declared or {}),
            father_name=FATHER_NAME, father_occupation=father_occupation,
            mother_name='Kamala A/P Suppiah', mother_occupation=mother_occupation,
            other_family_members=list(other_family_members or []),
            siblings_in_school=0, siblings_in_tertiary=0)
        if not submitted:
            # `submitted` stage sets profile_completed_at nowhere, but be explicit: the live
            # branch is keyed on it being NULL and that is what this fixture means.
            self.assertIsNone(app.profile_completed_at)
        return app

    def _ic(self, app, member='father'):
        """The earner's IC, read cleanly and carrying the patronymic that links him."""
        return _doc(app, 'parent_ic', member, name=FATHER_NAME, nric=FATHER_NRIC)

    # ── The six readings, taken the same way for every scenario ─────────────────────────
    def served(self, app, member='father'):
        """H-A — the served answer for one earner."""
        return income_engine.member_income_evidenced(app, member)

    def served_household(self, app):
        """H-A' — the household arm (the one the frozen gate already reads)."""
        return income_engine.any_member_income_evidenced(app)

    def live_gate(self, app, member='father'):
        """H-B — does the LIVE submission gate still want this earner's income evidence?"""
        return 'income_unverifiable' in income_gate_codes(app)

    def frozen_gate(self, app):
        """H-C — the already-submitted student's ``documents_done``, with every NON-income
        prerequisite of that branch satisfied, so the reading is about income and nothing else."""
        present = set(app.documents.filter(superseded_at__isnull=True)
                      .values_list('doc_type', flat=True))
        for needed in ('ic', 'results_slip'):
            if needed not in present:
                _doc(app, needed)
        if 'parent_ic' not in present:
            self._ic(app)
        return services.application_completeness(app)['documents_done']

    def drawn(self, app, member='father'):
        """H-D — the doc types the requirement engine tells the student to see for this earner,
        as ``(compulsory, optional)`` doc-type tuples."""
        reqs = income_engine.income_requirements(app)
        for block in reqs['members']:
            if block['member'] == member:
                return ([dt for dt, _tag in block['compulsory']],
                        [dt for dt, _tag in block['optional']])
        return (list(reqs['compulsory']), list(reqs['optional']))

    def verdict(self, app):
        """H-E — the income fact's band plus its unresolved codes."""
        fact = verdict_engine._verdict_income(app)
        return fact['status'], sorted(i['code'] for i in fact['unresolved'])

    def chased(self, app, member='father'):
        """H-F — what the officer-side completeness engine says about this member."""
        return (income_engine._member_income_documented(app, member),
                income_engine.member_income_status(app, member))


# ════════════════════════════════════════════════════════════════════════════════════════════
# 1. THE FOUR WAYS, EACH ALONE  (owner 2026-07-25 — income may be shown ANY ONE way)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestEachWayAlone(IncomeHomesBase):

    def test_way1_usable_payslip(self):
        app = self._app()
        self._ic(app)
        _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS)
        self.assertIs(self.served(app), True)
        self.assertIs(self.served_household(app), True)
        self.assertIs(self.live_gate(app), False)          # nothing more wanted
        self.assertEqual(self.chased(app), (True, 'satisfied'))
        self.assertEqual(self.drawn(app),
                         (['parent_ic'], ['salary_slip', 'epf']))

    def test_way2_readable_epf(self):
        app = self._app()
        self._ic(app)
        _doc(app, 'epf', 'father', fields=_EPF_READABLE)
        self.assertIs(self.served(app), True)
        self.assertIs(self.live_gate(app), False)
        self.assertEqual(self.chased(app), (True, 'satisfied'))

    def test_way3_declared_amount_plus_supporting_letter(self):
        app = self._app(declared={'father': 1200})
        self._ic(app)
        _doc(app, 'income_support_doc', 'father', fields={'employer': 'Kedai Runcit Aman'})
        # The letter must have READ — `has_income_support_doc` requires student_verdict == 'ok'.
        d = app.documents.get(doc_type='income_support_doc')
        d.vision_fields = {'fields': {'employer': 'Kedai Runcit Aman', 'name': FATHER_NAME, 'nric': FATHER_NRIC,
                                      'amount': 'RM1200', **APPROVED_INFORMAL_FIELDS}, 'student_verdict': 'ok'}
        d.save(update_fields=['vision_fields'])
        self.assertIs(self.served(app), True)
        self.assertIs(self.live_gate(app), False)
        # F1 FIXED (TD-262 chunks 2+3). It used to read (False, 'need_proof'): the served answer
        # said her income IS shown while the officer-side completeness engine said it was NOT and
        # kept chasing the father for a payslip, because the owner's third way has no document
        # TYPE and `_member_income_documented` read document types. Real student: one applicant's
        # household (TD-235 incident 2) — a ketua-kampung letter clears the submission gate, then
        # Check 2 chased a payslip she cannot get. Both homes now read `income_shown`.
        self.assertEqual(self.chased(app), (True, 'satisfied'))
        # H8-FINDING (F2): the requirement engine still draws only a payslip and an EPF as
        # this earner's optional documents. There is no slot for the letter that actually
        # satisfied the gate — the api-side face of TD-235 incident 2.
        self.assertEqual(self.drawn(app), (['parent_ic'], ['salary_slip', 'epf']))

    def test_way4_non_breached_household_str(self):
        app = self._app()
        self._ic(app)
        _str_doc(app, recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC)
        self.assertIs(self.served(app), True)
        self.assertIs(self.live_gate(app), False)
        # H8-FINDING (F3): the served answer says her income IS shown and lets her submit;
        # the officer-side engine records `need_proof` and keeps chasing the father's payslip.
        # This one is DELIBERATE and documented (owner 2026-07-16) — an STR proves the
        # HOUSEHOLD's welfare status and quantifies nobody's pay, so the salary-picture asks
        # must survive it. Pinned here so a unification cannot erase a difference the owner
        # asked for. (Note the STR arm of `_parent_has_income_evidence` fires only on the STR
        # ROUTE for the DECLARED earner, so on the salary route it cannot apply at all.)
        self.assertEqual(self.chased(app), (False, 'need_proof'))
        self.assertIs(income_engine._member_income_documented(app, 'father'), False)


# ════════════════════════════════════════════════════════════════════════════════════════════
# 2. THE NEAR-MISSES  (each is one ingredient short of a way)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestNearMisses(IncomeHomesBase):

    def test_declared_amount_without_its_letter_is_not_evidence(self):
        app = self._app(declared={'father': 1200})
        self._ic(app)
        self.assertIs(self.served(app), False)
        self.assertIs(self.live_gate(app), True)
        self.assertEqual(self.chased(app), (False, 'need_proof'))

    def test_letter_without_a_declared_amount_is_not_evidence(self):
        app = self._app()
        self._ic(app)
        d = _doc(app, 'income_support_doc', 'father', fields={'employer': 'Kedai Runcit Aman'})
        d.vision_fields = {'fields': {'employer': 'Kedai Runcit Aman', **APPROVED_INFORMAL_FIELDS}, 'student_verdict': 'ok'}
        d.save(update_fields=['vision_fields'])
        self.assertIs(self.served(app), False)
        self.assertIs(self.live_gate(app), True)

    def test_unreadable_epf_is_not_evidence(self):
        app = self._app()
        self._ic(app)
        _doc(app, 'epf', 'father', fields=_EPF_BLANK)
        self.assertIs(self.served(app), False)
        self.assertIs(self.live_gate(app), True)
        # F4 FIXED (TD-262 chunks 2+3). It used to read (True, 'satisfied'): the officer-side
        # engine counted a BLANK EPF as documented income and stopped asking while the gate went
        # on refusing it, because `_member_income_documented` tested PRESENCE
        # (`_cluster_docs(...).exists()`) where the served answer tests READABILITY. Real student:
        # anyone who uploads a black/cropped KWSP page — she was blocked from submitting while the
        # officer's chase list had gone quiet about her father.
        self.assertEqual(self.chased(app), (False, 'need_proof'))

    def test_not_salary_photo_in_the_payslip_slot_is_not_evidence(self):
        app = self._app()
        self._ic(app)
        _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS, authenticity='not_salary')
        self.assertIs(self.served(app), False)
        self.assertIs(self.live_gate(app), True)
        # F5 FIXED (TD-262 chunks 2+3). It used to read (True, 'satisfied') — the same split as
        # F4, and this is the one BrightPath #20 is about: a `not_salary` photo. The served answer
        # always refused it (`usable_salary_slip`, the #47 fix); the officer-side engine counted it
        # and marked the father satisfied. One answer now, and it is the gate's.
        self.assertEqual(self.chased(app), (False, 'need_proof'))

    def test_superseded_payslip_is_not_evidence_anywhere(self):
        app = self._app()
        self._ic(app)
        _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS, superseded=True)
        self.assertIs(self.served(app), False)
        self.assertIs(self.live_gate(app), True)
        self.assertEqual(self.chased(app), (False, 'need_proof'))

    def test_untagged_payslip_on_the_salary_route_is_not_this_earners_evidence(self):
        # The salary route reads the member TAG only — a blank tag is ambiguous, never
        # attributed (`_cluster_docs`). This is the legacy state BrightPath #20's sweep repairs.
        app = self._app()
        self._ic(app)
        _doc(app, 'salary_slip', '', fields=_SLIP_FIELDS)
        self.assertIs(self.served(app), False)
        self.assertIs(self.live_gate(app), True)
        # NOT a finding — the homes AGREE here, and it is worth saying why: the officer-side
        # engine reaches the document through the SAME `_cluster_docs` attribution, so a blank
        # tag is invisible to it too. Attribution has one home already; only READABILITY does
        # not (see F4 / F5).
        self.assertEqual(self.chased(app), (False, 'need_proof'))

    def test_nothing_at_all(self):
        app = self._app()
        self._ic(app)
        self.assertIs(self.served(app), False)
        self.assertIs(self.served_household(app), False)
        self.assertIs(self.live_gate(app), True)
        self.assertEqual(self.chased(app), (False, 'need_proof'))


# ════════════════════════════════════════════════════════════════════════════════════════════
# 3. THE STR LADDER  (a non-breached STR is the fourth way; a breached one is not)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestStrLadder(IncomeHomesBase):

    def _with_str(self, **kw):
        app = self._app()
        self._ic(app)
        _str_doc(app, recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC, **kw)
        return app

    def test_current_str_evidences_income(self):
        app = self._with_str(status='Lulus', year='2026')
        self.assertIs(self.served(app), True)

    def test_unconfirmed_str_still_evidences_income(self):
        # Approved but dateless → 'unconfirmed'. NOT breached, so it is the fourth way.
        app = self._with_str(status='Lulus', year='')
        self.assertIs(self.served(app), True)
        self.assertIs(income_engine.str_not_breached(app), True)
        self.assertIs(income_engine.str_confirmed_current(app), False)

    def test_stale_str_no_longer_evidences_income(self):
        # A prior-year approval is STALE. Until TD-403 stale was NOT breached, so it cleared the
        # submission gate while `household_str_status` refused it (H8-FINDING F7: two bars one
        # function apart). The owner's ruling of 2026-10-26 — an STR counts only if it is from THIS
        # year — closes that: stale is breached now, and both bars refuse it.
        app = self._with_str(status='Lulus', year='2024')
        self.assertIs(income_engine.str_not_breached(app), False)
        self.assertIs(self.served(app), False)
        self.assertIs(income_engine.has_valid_str(app), False)
        self.assertEqual(income_engine.household_str_status(app), (None, None))

    def test_unreadable_str_still_evidences_income(self):
        app = self._with_str(status='', year='')
        self.assertIs(income_engine.str_not_breached(app), True)
        self.assertIs(self.served(app), True)

    def test_rejected_str_does_not_evidence_income(self):
        app = self._with_str(status='Permohonan Ditolak', year='2026')
        self.assertIs(self.served(app), False)
        self.assertIs(self.live_gate(app), True)

    def test_wrong_type_str_does_not_evidence_income(self):
        app = self._with_str(status='Lulus', year='2026', source_type='unknown')
        self.assertIs(self.served(app), False)
        self.assertIs(self.live_gate(app), True)

    def test_non_genuine_str_does_not_evidence_income(self):
        app = self._with_str(authenticity='not_str')
        self.assertIs(self.served(app), False)

    def test_str_matching_no_household_member_still_clears_the_gate(self):
        # `str_not_breached` never asks WHO the recipient is; `household_str_status` does.
        app = self._app()
        self._ic(app)
        _str_doc(app, recipient_name='Someone Else Bin Nobody', recipient_nric='999999-14-9999')
        # H8-FINDING (F8): a stranger's STR — a document that proves nothing about this
        # household — satisfies the served income answer, because `str_not_breached` is
        # recipient-agnostic by design (it asks "is the household's STR failed?", not "whose
        # STR is it?"). The verdict's `household_str_status` correctly refuses it. Real
        # student: anybody who uploads a relative's or neighbour's STR screenshot; she
        # submits, and the officer sees an income fact with no STR behind it.
        self.assertIs(self.served(app), True)
        self.assertEqual(income_engine.household_str_status(app), (None, None))


# ════════════════════════════════════════════════════════════════════════════════════════════
# 4. THE FROZEN GATE  (grandfathering: a submitted student is held to the bar in force then)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestFrozenGate(IncomeHomesBase):
    """``application_completeness`` takes a DIFFERENT income bar once ``profile_completed_at``
    is set. Both arms are pinned here, because the whole of TD-235 incident 1 is that the
    frozen arm could not see a way the live rule had gained."""

    def test_legacy_three_types_still_pass_the_frozen_bar(self):
        # The 5-June set: any one of str / salary_slip / epf, by TYPE. A blank EPF is not
        # readable and so is NOT the served fourth way — but it IS in the legacy set, so the
        # frozen bar passes it. That is the grandfather working as designed: a student judged
        # complete in June must not read incomplete now.
        app = self._app(submitted=True)
        self._ic(app)
        _doc(app, 'epf', 'father', fields=_EPF_BLANK)
        self.assertIs(self.served_household(app), False)     # the modern rule says no
        self.assertIs(self.frozen_gate(app), True)           # the frozen rule says yes
        # H8-FINDING (F9): THE GRANDFATHER CUTS BOTH WAYS, and this is the direction nobody
        # has written down. The frozen arm is STRICTLY MORE PERMISSIVE than the live rule for
        # a document set of {epf-that-reads-nothing}, {salary_slip scored not_salary},
        # {rejected str} and {wrong-type str} — each is in the legacy TYPE set and each fails
        # the modern reading. Replacing the frozen arm with the served answer would NEWLY FAIL
        # these households (an "incomplete" page and a held hand-off, never a status move). The OR
        # in `application_completeness` is therefore load-bearing in BOTH directions and
        # must not be "tidied into one call".

    def test_not_salary_photo_passes_the_frozen_bar_but_not_the_modern_rule(self):
        app = self._app(submitted=True)
        self._ic(app)
        _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS, authenticity='not_salary')
        self.assertIs(self.served_household(app), False)
        self.assertIs(self.frozen_gate(app), True)

    def test_rejected_str_passes_the_frozen_bar_but_not_the_modern_rule(self):
        app = self._app(submitted=True)
        self._ic(app)
        _str_doc(app, status='Permohonan Ditolak', year='2026')
        self.assertIs(self.served_household(app), False)
        self.assertIs(self.frozen_gate(app), True)

    def test_the_fourth_way_passes_only_through_the_served_arm(self):
        # TD-235 incident 1, application 144: a declared amount + a supporting letter. NO
        # document of a legacy type is on file, so the frozen set is empty and ONLY
        # `any_member_income_evidenced` can carry her.
        app = self._app(submitted=True, declared={'father': 1200})
        self._ic(app)
        d = _doc(app, 'income_support_doc', 'father')
        d.vision_fields = {'fields': {'employer': 'Kedai Runcit Aman', **APPROVED_INFORMAL_FIELDS}, 'student_verdict': 'ok'}
        d.save(update_fields=['vision_fields'])
        present = set(app.documents.filter(superseded_at__isnull=True)
                      .values_list('doc_type', flat=True))
        self.assertFalse(present & {'str', 'salary_slip', 'epf'})    # the frozen set is blind
        self.assertIs(self.served_household(app), True)
        self.assertIs(self.frozen_gate(app), True)

    def test_a_submitted_student_with_nothing_fails_both_arms(self):
        app = self._app(submitted=True)
        self._ic(app)
        self.assertIs(self.served_household(app), False)
        self.assertIs(self.frozen_gate(app), False)


# ════════════════════════════════════════════════════════════════════════════════════════════
# 5. HOUSEHOLD SHAPES  (single earner / two earners / guardian / non-salary routes)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestHouseholdShapes(IncomeHomesBase):

    def test_two_earners_one_evidenced(self):
        app = self._app(members=('father', 'mother'), mother_occupation='odd_jobs')
        self._ic(app)
        _doc(app, 'parent_ic', 'mother', name='Kamala A/P Suppiah', nric='000101-14-5002')
        _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS)
        self.assertIs(self.served(app, 'father'), True)
        self.assertIs(self.served(app, 'mother'), False)
        # The HOUSEHOLD arm is satisfied by one earner...
        self.assertIs(self.served_household(app), True)
        # ...but the LIVE gate is per-member until one cluster is COMPLETE. The father's
        # cluster is complete here (IC reads, name links, income shown), so the gate clears
        # and the mother's gap becomes a soft Check-2 follow-up (owner 2026-07-08).
        self.assertEqual(income_gate_codes(app), [])

    def test_two_earners_neither_evidenced_names_both(self):
        app = self._app(members=('father', 'mother'), mother_occupation='odd_jobs')
        self._ic(app)
        _doc(app, 'parent_ic', 'mother', name='Kamala A/P Suppiah', nric='000101-14-5002')
        blockers = income_gate_codes(app)
        # Key doc: the card takes the BEST single earner, so two earners with nothing shown is one red card.
        self.assertEqual(blockers, ['income_unverifiable'])

    def test_guardian_route_adds_the_guardianship_letter(self):
        app = self._app(members=('guardian',),
                        other_family_members=[{'role': 'guardian', 'occupation': 'private'}])
        _doc(app, 'parent_ic', 'guardian', name='Rajan A/L Perumal', nric='000101-14-5003')
        _doc(app, 'salary_slip', 'guardian', fields=_SLIP_FIELDS)
        self.assertIs(self.served(app, 'guardian'), True)
        self.assertEqual(self.drawn(app, 'guardian'),
                         (['parent_ic', 'guardianship_letter'], ['salary_slip', 'epf']))
        # Income is shown, but the guardian's relationship paper is still missing: the card stays red.
        self.assertEqual(income_gate_codes(app), ['income_unverifiable'])

    def test_str_route_draws_the_str_triplet_and_never_the_letter(self):
        app = self._app(route='str', members=(), earner='father')
        reqs = income_engine.income_requirements(app)
        self.assertEqual(reqs['route'], 'str')
        self.assertEqual(reqs['compulsory'], ['parent_ic', 'str'])
        self.assertEqual(reqs['optional'],
                         ['water_bill', 'electricity_bill', 'salary_slip', 'epf'])
        self.assertEqual(reqs['members'], [])
        # H8-FINDING (F2, STR face): `income_support_doc` appears in NO branch of the
        # requirement engine, on either route. The one document that carries the owner's
        # fourth way is undrawable — a student can only ever reach it through an Action-Centre
        # request, never through the documents screen.
        self.assertNotIn('income_support_doc', reqs['compulsory'] + reqs['optional'])

    def test_blank_wizard_asks_for_the_earner_ic_only(self):
        app = self._app(route='', members=(), earner='')
        reqs = income_engine.income_requirements(app)
        self.assertEqual(reqs, {'route': '', 'members': [],
                                'compulsory': ['parent_ic'], 'optional': []})
        self.assertEqual(income_gate_codes(app), ['income_incomplete'])

    def test_unemployed_member_is_satisfied_without_any_income_document(self):
        app = self._app(members=('father',), father_occupation='unemployed')
        self._ic(app)
        # The served answer is about EVIDENCE and knows nothing of occupation...
        self.assertIs(self.served(app), False)
        # ...while the officer-side engine reads the roster and is satisfied. Two questions
        # wearing one name: "has she shown what he earns" vs "do we know his economic status".
        self.assertEqual(income_engine.member_income_status(app, 'father'), 'satisfied')

    def test_pensioner_route_reuses_the_payslip_slot(self):
        # ⚠ THE CODE WROTE THIS CODE, NOT THE BRIEF: the occupation is `retired`
        # (`family.BENEFIT_OCC`), and there is no 'pensioner' code at all. Owner ruling 9 Dec 2026:
        # the #117 pension ask runs only on a case submitted before the cut-off, so this reads one
        # (the cut-off patched to the day after the case's stamp).
        app = self._app(members=('father',), father_occupation='retired', submitted=True)
        cut = app.profile_completed_at + timedelta(days=1)
        with mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', cut):
            self._ic(app)
            self.assertIn('father', income_engine.pension_members(app))
            # No pension document TYPE exists — the pension statement reuses `salary_slip`
            # (check2_queries: father_pension_proof_missing → doc_type 'salary_slip'), so a
            # pension statement is income evidence through way 1 and no other.
            _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS)
            self.assertIs(self.served(app), True)

    def test_informal_earner_reaches_evidence_only_through_the_letter(self):
        app = self._app(members=('father',), father_occupation='odd_jobs',
                        declared={'father': 900})
        self._ic(app)
        self.assertIs(income_engine.member_is_informal(app, 'father'), True)
        self.assertIs(self.served(app), False)
        d = _doc(app, 'income_support_doc', 'father')
        d.vision_fields = {'fields': {'employer': 'Pasar Malam', **APPROVED_INFORMAL_FIELDS}, 'student_verdict': 'ok'}
        d.save(update_fields=['vision_fields'])
        self.assertIs(self.served(app), True)


# ════════════════════════════════════════════════════════════════════════════════════════════
# 6. THE VERDICT  (H-E re-derives, and this is where it lands differently)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestVerdictHome(IncomeHomesBase):

    def test_not_salary_photo_counts_as_financial_evidence_for_the_verdict(self):
        app = self._app()
        self._ic(app)
        _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS, authenticity='not_salary')
        self.assertIs(self.served(app), False)
        status, codes = self.verdict(app)
        # F10 FIXED (TD-262 chunk 3). The verdict's `any_financial` was document PRESENCE
        # (`_latest_doc_for_member(application, 'salary_slip', m)`), with no `usable_salary_slip`
        # filter — so a MyKad photographed into the payslip slot read as financial evidence to the
        # verdict while the gate refused it, and this household (father's IC reads and links, slip
        # reads RM1,800 gross, household of five) came out 'verified' — a GREEN income fact off a
        # document the system has judged is not a payslip. Real student: application 73.
        #
        # ⚠ THE BAND MOVED DOWN, AND ONLY DOWN. 'verified' → 'recommend': the cluster is confirmed
        # but nothing shows what he earns, so a human places it. The `income_above_b40_line` RED is
        # deliberately still reachable without `any_financial` (see `_verdict_income_salary`), so
        # no household loses a red by this change.
        self.assertEqual(status, 'recommend')
        self.assertNotIn('income_declared_needs_evidence', codes)
        self.assertNotIn('income_proof_present',
                         [i['code'] for i in verdict_engine._verdict_income(app)['evidence']])

    def test_declared_without_a_letter_reaches_the_verdict_as_amber(self):
        app = self._app(declared={'father': 1200})
        self._ic(app)
        status, codes = self.verdict(app)
        self.assertEqual(status, 'recommend')
        self.assertIn('income_declared_needs_evidence', codes)

    def test_declared_with_a_letter_is_accepted_by_the_verdict(self):
        app = self._app(declared={'father': 1200})
        self._ic(app)
        d = _doc(app, 'income_support_doc', 'father')
        d.vision_fields = {'fields': {'employer': 'Kedai Runcit Aman', **APPROVED_INFORMAL_FIELDS}, 'student_verdict': 'ok'}
        d.save(update_fields=['vision_fields'])
        status, codes = self.verdict(app)
        self.assertNotIn('income_declared_needs_evidence', codes)


# ════════════════════════════════════════════════════════════════════════════════════════════
# 7. THE SWEEP  (H-G: "which copy is live" — a different question, pinned so it stays different)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestOneLiveCopy(IncomeHomesBase):
    """``dedupe_income_proof`` answers WHICH COPY IS LIVE, never whether income is evidenced.
    It legitimately knows document types (they carry different date fields). Pinned because
    the fifth-home guard must not be written in a way that catches it."""

    def test_a_genuine_payslip_is_never_superseded_by_a_not_salary_photo(self):
        app = self._app()
        good = _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS)
        bad = _doc(app, 'salary_slip', 'father', fields={'period': '09/2026'},
                   authenticity='not_salary')
        income_engine.dedupe_income_proof(app, 'father', 'salary_slip')
        good.refresh_from_db()
        bad.refresh_from_db()
        self.assertIsNone(good.superseded_at)
        self.assertIsNotNone(bad.superseded_at)

    def test_the_str_dedup_is_household_wide_not_per_member(self):
        app = self._app()
        old = _str_doc(app, year='2024', member='father')
        new = _str_doc(app, year='2026', member='')
        income_engine.dedupe_income_proof(app, 'mother', 'str')     # note: a DIFFERENT member
        old.refresh_from_db()
        new.refresh_from_db()
        self.assertIsNotNone(old.superseded_at)
        self.assertIsNone(new.superseded_at)
        # The kept blank-tagged copy inherits the superseded sibling's recipient attribution.
        self.assertEqual(new.household_member, 'father')


# ════════════════════════════════════════════════════════════════════════════════════════════
# 8. THE STR ROUTE'S FALL-THROUGH  (TD-262 item 1 — "the stronger proof is preferred", R4)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestStrRouteFallThrough(IncomeHomesBase):
    """The owner's rule 4 (2026-09-19, ``docs/decisions.md``): *"The stronger proof should be
    given preference."* These rows are one household — a father whose IC reads, whose patronymic
    links him to the student — seen at each STR state, with and without a payslip behind it.

    ⚠ EVERY ROW IS AN ELIGIBILITY ANSWER. Read the file header: no expectation here may be edited
    to make a refactor green. The four rows that MOVED for item 1 were edited FIRST, seen red
    against the unfixed tree, and say so at the assertion."""

    def _household(self, app):
        """Five people at home. ``make_student`` is deliberately minimal, so without a household
        size ``income_headroom`` cannot compute and EVERY salary reading bands 'unknown' — which
        would make this whole section a table of coincidences."""
        app.profile.household_size = 5
        app.profile.save(update_fields=['household_size'])
        return app

    def _str_route(self, **str_kw):
        """An STR-route household: the father declared as the STR recipient, his IC on file and
        reading, and an STR in whatever state the row is about."""
        app = self._household(self._app(route='str', members=(), earner='father'))
        self._ic(app)
        _str_doc(app, recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC, **str_kw)
        return app

    def _stranger_str_route(self):
        """The same household, but the CURRENT approved STR is in a stranger's name."""
        app = self._household(self._app(route='str', members=(), earner='father'))
        self._ic(app)
        _str_doc(app, status='Lulus', year='2026',
                 recipient_name='Someone Else Bin Nobody', recipient_nric='999999-14-9999')
        return app

    def _payslip(self, app, gross='RM 1,800.00'):
        """⚠ ``gross_income`` / ``net_income``, NOT the ``gross`` / ``net`` keys the older
        scenarios above use. Those read as a payslip (`income_shown`) but carry no FIGURE, so
        `income_headroom` bands 'unknown' and no salary reading can ever reach green — which is
        precisely what this section has to exercise."""
        return _doc(app, 'salary_slip', 'father',
                    fields={'gross_income': gross, 'net_income': gross, 'period': '08/2026'})

    # ── the three non-dispositive STR states, WITH a payslip behind them ────────────────────
    def test_stale_str_with_a_good_payslip(self):
        app = self._str_route(status='Lulus', year='2024')
        self._payslip(app)
        # ⚠ MOVED BY TD-262 ITEM 1. It read ('recommend', ['str_not_current']): the `str_unsure`
        # branch returned before the payslip was ever assessed, so a fully documented earner well
        # under the B40 line was capped at Unsure by a screenshot from last year's cycle. The STR
        # note is CARRIED ON to the raised fact — the band moves and nothing else is lost.
        self.assertEqual(self.verdict(app), ('verified', ['str_not_current']))

    def test_unreadable_str_with_a_good_payslip(self):
        app = self._str_route(status='', year='')
        self._payslip(app)
        # ⚠ MOVED BY TD-262 ITEM 1 — was ('recommend', ['str_not_current']).
        self.assertEqual(self.verdict(app), ('verified', ['str_not_current']))

    def test_recipient_mismatch_str_with_a_good_payslip(self):
        app = self._stranger_str_route()
        self._payslip(app)
        # ⚠ MOVED BY TD-262 ITEM 1 — was ('recommend', ['str_recipient_mismatch']). A STRANGER'S
        # STR proves nothing about this household, and it used to cap one that had proved itself.
        self.assertEqual(self.verdict(app), ('verified', ['str_recipient_mismatch']))

    # ── the same three with NO usable payslip: nothing to prefer, nothing moves ─────────────
    def test_stale_str_with_no_payslip_does_not_move(self):
        app = self._str_route(status='Lulus', year='2024')
        # `salary_income_satisfied` WAS true here until TD-403 (the fourth way, a non-breached
        # household STR, was this very stale STR) — which is why it was never the gate for item 1.
        # Since the owner's ruling of 2026-10-26 a stale STR is breached and carries no cluster.
        # The verdict does not move either way.
        self.assertIs(income_engine.salary_income_satisfied(app), False)
        self.assertEqual(self.verdict(app), ('recommend', ['str_not_current']))

    def test_unreadable_str_with_an_unusable_payslip_does_not_move(self):
        app = self._str_route(status='', year='')
        _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS, authenticity='not_salary')
        self.assertEqual(self.verdict(app), ('recommend', ['str_not_current']))

    def test_recipient_mismatch_str_with_no_payslip_does_not_move(self):
        app = self._stranger_str_route()
        self.assertEqual(self.verdict(app), ('recommend', ['str_recipient_mismatch']))

    # ── R1 / R2: a CURRENT genuine STR is settled upstream and payslips never touch it ──────
    def test_a_current_str_stays_green_behind_an_unusable_payslip(self):
        app = self._str_route(status='Lulus', year='2026')
        _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS, authenticity='not_salary')
        # STR PRECEDENCE settles this before the route split — rules 1 and 2, untouched by item 1.
        self.assertEqual(self.verdict(app), ('verified', []))

    # ── "stronger" means stronger ABOUT MONEY ───────────────────────────────────────────────
    def test_a_salary_reading_with_no_income_figure_never_raises(self):
        """⚠ WRITTEN BECAUSE A BITE-CHECK CAME BACK SILENT. Removing the `income_proof_present`
        gate from `_stronger_income_fact` broke nothing in the six rows above, because with no
        payslip the salary route bands 'unknown' and answers 'recommend' — the same word. It is
        NOT always the same word: a household whose second earner's IC did not read comes back
        'review' (Probable, blue) off the FIRST earner's IC and patronymic alone. That is a
        document saying nothing whatever about what the family earns, and un-gated it would lift
        a stale-STR household from Unsure to Probable on the strength of it."""
        app = self._str_route(status='Lulus', year='2024')
        _doc(app, 'parent_ic', 'mother')              # present, but nothing read off it
        # A birth certificate that READS, so the mother's relationship doc is not itself a red.
        _doc(app, 'birth_certificate',
             fields={'bc_child_name': STUDENT_NAME, 'bc_mother_name': 'Kamala A/P Suppiah'})
        present = set(app.documents.filter(superseded_at__isnull=True)
                      .values_list('doc_type', flat=True))
        salary = verdict_income_salary(
            app, income_engine.student_name_for_link(app), present, any_route=True)
        self.assertEqual(salary['status'], 'review')          # stronger by BAND...
        self.assertNotIn('income_proof_present', [i['code'] for i in salary['evidence']])
        self.assertEqual(self.verdict(app), ('recommend', ['str_not_current']))   # ...but not taken

    # ── the guard that makes "stronger" one-way ─────────────────────────────────────────────
    def test_an_over_the_line_salary_never_pulls_a_stale_str_household_down(self):
        """The salary route's own answer for this household is RED (`income_above_b40_line`).
        A household may only ever be RAISED by item 1, so the weaker reading is discarded and
        the STR's amber stands."""
        app = self._str_route(status='Lulus', year='2024')
        self._payslip(app, gross='RM 20,000.00')
        present = set(app.documents.filter(superseded_at__isnull=True)
                      .values_list('doc_type', flat=True))
        salary = verdict_income_salary(
            app, income_engine.student_name_for_link(app), present, any_route=True)
        self.assertEqual(salary['status'], 'gap')
        self.assertIn('income_above_b40_line', [i['code'] for i in salary['unresolved']])
        self.assertEqual(self.verdict(app), ('recommend', ['str_not_current']))


# ════════════════════════════════════════════════════════════════════════════════════════════
# 9. AN INCOMPLETE STR CLUSTER  (TD-262 item 1b — owner ruling, 2026-09-19)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestIncompleteStrCluster(IncomeHomesBase):
    """Owner, 2026-09-19: *"the stronger proof wins"* reaches an INCOMPLETE STR cluster too — a
    missing earner IC, a missing birth certificate. Those reds are about the STR CLUSTER; they are
    not a statement that the household has shown nothing about what it earns.

    The household in this section is one the STR route cannot finish and the salary route can: the
    MOTHER is the declared STR recipient with neither her IC nor a birth certificate on file, while
    the FATHER is documented properly. That is the real shape of the case — a family that papered
    the working parent and not the one whose name is on the STR.

    ⚠ EVERY ROW IS AN ELIGIBILITY ANSWER. Read the file header: no expectation here may be edited
    to make a refactor green. The rows that MOVED for item 1b were edited FIRST, seen red against
    the unfixed tree, and say so at the assertion."""

    #: The mother, obviously fake. Her name reaches the fixture through ``_app``'s ``mother_name``.
    MOTHER_NAME = 'Kamala A/P Suppiah'
    MOTHER_NRIC = '000101-14-5002'

    def _household(self, app):
        """Five people at home — without a household size ``income_headroom`` cannot compute and
        every salary reading bands 'unknown' (see section 8's note)."""
        app.profile.household_size = 5
        app.profile.save(update_fields=['household_size'])
        return app

    def _incomplete_cluster(self, **str_kw):
        """The STR route with the mother's half of the cluster absent: no ``parent_ic`` tagged to
        her (→ `earner_ic_missing`) and no birth certificate (→ `birth_cert_missing`). The
        FATHER's IC IS on file — the salary reading reconstructs its earners from the documents a
        student actually tagged, and this household tagged him."""
        app = self._household(self._app(route='str', members=(), earner='mother'))
        self._ic(app)                       # the FATHER's IC, patronymic-linked to the student
        _str_doc(app, recipient_name=self.MOTHER_NAME, recipient_nric=self.MOTHER_NRIC, **str_kw)
        return app

    def _payslip(self, app, gross='RM 1,800.00'):
        """⚠ ``gross_income`` / ``net_income`` — the keys ``_salary_monthly_amount`` actually
        reads. The older scenarios' ``gross`` / ``net`` read as a payslip but carry no FIGURE."""
        return _doc(app, 'salary_slip', 'father',
                    fields={'gross_income': gross, 'net_income': gross, 'period': '08/2026'})

    def _salary_reading(self, app):
        """The salary route's OWN answer for this household — the reading item 1b offers."""
        present = set(app.documents.filter(superseded_at__isnull=True)
                      .values_list('doc_type', flat=True))
        return verdict_income_salary(
            app, income_engine.student_name_for_link(app), present, any_route=True)

    # ── the row that moves: a complete salary cluster behind an unfinished STR one ───────────
    def test_an_incomplete_cluster_with_a_good_payslip_takes_the_salary_reading(self):
        app = self._incomplete_cluster(status='Lulus', year='2024')
        self._payslip(app)
        self.assertEqual(self.verdict(app),
                         ('verified', ['birth_cert_missing', 'earner_ic_missing',
                                       'str_not_current']))

    def test_the_str_clusters_asks_survive_the_raise(self):
        """⚠ THE LOAD-BEARING HALF OF THE RULING. The band moves; the officer note and the
        student's re-upload ask do NOT disappear, or a raised household silently stops being
        asked for the documents it still owes."""
        app = self._incomplete_cluster(status='Lulus', year='2024')
        self._payslip(app)
        fact = verdict_engine._verdict_income(app)
        codes = [i['code'] for i in fact['unresolved']]
        self.assertIn('earner_ic_missing', codes)
        self.assertIn('birth_cert_missing', codes)

    def test_a_current_str_with_an_unfinished_cluster_also_takes_the_salary_reading(self):
        """A CURRENT approved STR whose recipient cannot be confirmed (her IC is not on file, so
        STR PRECEDENCE declines it) is no better off than a stale one — the cluster is what is
        unfinished, and the salary reading answers past it either way."""
        app = self._incomplete_cluster(status='Lulus', year='2026')
        self._payslip(app)
        self.assertEqual(self.verdict(app),
                         ('verified', ['birth_cert_missing', 'earner_ic_missing',
                                       'str_recipient_mismatch']))

    # ── the rows that must NOT move ──────────────────────────────────────────────────────────
    def test_an_incomplete_cluster_with_no_payslip_never_raises(self):
        """⚠ THE GATE, AND THE REASON IT IS `income_proof_present` AND NOT THE BAND. With the
        father's IC alone the salary reading bands 'recommend' — STRONGER than the STR cluster's
        'gap' — off nothing but an identity document. Un-gated, a household that has shown NOTHING
        about what it earns would be lifted a band by its own MyKad."""
        app = self._incomplete_cluster(status='Lulus', year='2024')
        salary = self._salary_reading(app)
        self.assertEqual(salary['status'], 'recommend')          # stronger by BAND...
        self.assertNotIn('income_proof_present', [i['code'] for i in salary['evidence']])
        self.assertEqual(self.verdict(app),                      # ...and not taken
                         ('gap', ['birth_cert_missing', 'earner_ic_missing', 'str_not_current']))

    def test_with_no_str_at_all_item_1b_stands_aside_for_the_rule_2_gate(self):
        """⚠ THE BOUNDARY, AND IT WAS FOUND BY AN EXISTING TEST GOING RED, not by design.

        With NO STR letter at all, §6 rule 2 (2026-08-01) has ALREADY decided this household one
        screen up, on `salary_income_satisfied` — a deliberately STRICTER gate, chosen to hold §8's
        red row for a household with nothing to fall through to. Item 1b's looser
        `income_proof_present` reading must NOT be offered there as well, or it silently overrules
        that gate: `test_verdict_engine.…test_unrelated_earner_ic_does_not_open_the_fall_through`
        turned amber, lifting a household whose earner has no provable link to the student off the
        fraud floor. The owner's ruling is about an INCOMPLETE CLUSTER around an STR that exists.

        Here: an earner whose IC name contradicts the student's patronymic, a payslip, and no STR.
        The salary reading is 'review' — TWO bands above the cluster's 'gap', and carrying
        `income_proof_present` — and it is still not taken."""
        app = self._household(self._app(route='str', members=(), earner='father',
                                        father_occupation='private'))
        _doc(app, 'parent_ic', 'father', name='Tan Ah Kow', nric=FATHER_NRIC)   # no patronymic
        self._payslip(app)
        salary = self._salary_reading(app)
        self.assertEqual(salary['status'], 'review')
        self.assertIn('income_proof_present', [i['code'] for i in salary['evidence']])
        self.assertEqual(self.verdict(app),
                         ('gap', ['father_patronymic_mismatch', 'income_proof_missing']))

    def test_an_over_the_line_salary_never_raises_an_incomplete_cluster(self):
        """The salary route's own answer here is RED (`income_above_b40_line`) — equal to the
        cluster's 'gap', so nothing is stronger and nothing moves. Item 1b can only ever RAISE."""
        app = self._incomplete_cluster(status='Lulus', year='2024')
        self._payslip(app, gross='RM 20,000.00')
        salary = self._salary_reading(app)
        self.assertEqual(salary['status'], 'gap')
        self.assertIn('income_above_b40_line', [i['code'] for i in salary['unresolved']])
        self.assertEqual(self.verdict(app),
                         ('gap', ['birth_cert_missing', 'earner_ic_missing', 'str_not_current']))


# ════════════════════════════════════════════════════════════════════════════════════════════
# 10. WHOSE STR IS IT?  (TD-262 F8 — owner 2026-09-19: "only the family's own STR count")
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestWhoseStrIsIt(IncomeHomesBase):
    """The SUBMISSION gate's STR arm, asked the one question it never asked: whose STR is this?

    ``str_not_breached`` answers *has this household's STR failed?* and is recipient-agnostic by
    design, so until F8 an unrelated person's STR cleared the gate while the verdict's
    ``household_str_status`` correctly refused it — two bars, one function apart.

    ⚠ TWO LINES BOUND THIS SECTION AND NEITHER IS NEGOTIABLE.
    - **Absence is not a mismatch.** An STR nothing could be read off, or one uploaded before any
      household IC, produces ``no_ref`` — not ``mismatch``. It must never block: we do not refuse
      a family for a gap in OUR reading.
    - **Matching is exhausted first** (owner, ``feedback_str_precedence``): name OR nric,
      independently, against EVERY parent/guardian. A hit on any member, on either field, is the
      family's own STR."""

    STRANGER_NAME = 'Roslan Bin Ahmad'
    STRANGER_NRIC = '030303-10-5533'
    MOTHER_NAME = 'Kamala A/P Suppiah'
    MOTHER_NRIC = '000101-14-5002'
    GUARDIAN_NAME = 'Selvi A/P Ramasamy'
    GUARDIAN_NRIC = '681212-14-5044'

    def blockers(self, app):
        """H-B in full — every code the LIVE submission gate emits, sorted."""
        return income_gate_codes(app)

    def _mother_ic(self, app):
        return _doc(app, 'parent_ic', 'mother', name=self.MOTHER_NAME, nric=self.MOTHER_NRIC)

    # ── the family's own STR, matched every way the rule allows ─────────────────────────────
    def test_the_familys_own_str_clears_the_gate(self):
        app = self._app()
        self._ic(app)
        _str_doc(app, recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC)
        self.assertIs(self.served(app), True)
        self.assertEqual(self.blockers(app), [])

    def test_a_name_only_match_is_the_familys_own_str(self):
        # The NRIC read wrong (or the letter carries a different one); the NAME hits the father.
        # Each field settles on its own — a name hit alone is a household match.
        app = self._app()
        self._ic(app)
        _str_doc(app, recipient_name=FATHER_NAME, recipient_nric='000101-10-1111')
        sc = income_engine.student_str_check(app.documents.get(doc_type='str'))
        self.assertEqual((sc['name_status'], sc['nric_status']), ('match', 'mismatch'))
        self.assertEqual(self.blockers(app), [])

    def test_an_nric_only_match_is_the_familys_own_str(self):
        # A spelling variant the name matcher cannot see, but the NRIC is his.
        app = self._app()
        self._ic(app)
        _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=FATHER_NRIC)
        sc = income_engine.student_str_check(app.documents.get(doc_type='str'))
        self.assertEqual((sc['name_status'], sc['nric_status']), ('mismatch', 'match'))
        self.assertEqual(self.blockers(app), [])

    def test_a_name_only_match_is_the_familys_own_str_on_the_str_route(self):
        """⚠ THIS ROW EXISTS BECAUSE A BITE CAME BACK SILENT, and the silence was informative.

        Demanding BOTH fields match (``and`` instead of ``or`` in ``str_recipient_is_stranger``)
        broke nothing on the SALARY route: the card gate clears that route on
        ``household_str_status`` first, which is itself ``or``-based, so the household was rescued
        one line above the ownership test. The STR route has no such early return, so it is the
        only place where an over-strict reading of "the family's own STR" actually shows."""
        app = self._app(route='str', members=(), earner='father')
        self._ic(app)
        _str_doc(app, recipient_name=FATHER_NAME, recipient_nric='000101-10-1111')
        self.assertEqual(self.blockers(app), [])

    def test_an_nric_only_match_is_the_familys_own_str_on_the_str_route(self):
        app = self._app(route='str', members=(), earner='father')
        self._ic(app)
        _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=FATHER_NRIC)
        self.assertEqual(self.blockers(app), [])

    def test_the_mothers_str_counts_on_a_father_earner_household(self):
        # ⚠ MATCHING IS EXHAUSTED ACROSS EVERY PARENT/GUARDIAN, not read off the declared earner.
        # The father is the working member; the STR is in the MOTHER's name and her IC is on file.
        app = self._app()
        self._ic(app)
        self._mother_ic(app)
        _str_doc(app, recipient_name=self.MOTHER_NAME, recipient_nric=self.MOTHER_NRIC)
        self.assertEqual(income_engine.household_str_status(app), ('current', 'mother'))
        # Key doc: a mother links to the student through the birth certificate, so it is on file.
        _doc(app, 'birth_certificate',
             fields={'bc_child_name': STUDENT_NAME, 'bc_mother_name': 'Kamala A/P Suppiah'})
        self.assertEqual(self.blockers(app), [])

    def test_a_guardians_str_counts_on_the_str_route(self):
        app = self._app(route='str', members=(), earner='guardian')
        _doc(app, 'parent_ic', 'guardian', name=self.GUARDIAN_NAME, nric=self.GUARDIAN_NRIC)
        _doc(app, 'guardianship_letter', 'guardian')
        _str_doc(app, recipient_name=self.GUARDIAN_NAME, recipient_nric=self.GUARDIAN_NRIC,
                 member='guardian')
        self.assertEqual(self.blockers(app), [])

    # ── a stranger's STR ────────────────────────────────────────────────────────────────────
    def test_a_strangers_str_no_longer_clears_the_gate(self):
        # F8 FIXED (owner 2026-09-19). Nobody in this household is on this letter — and, since the
        # owner's F1 ruling of 2026-09-29, we KNOW that: the father's AND the mother's ICs are on
        # file and neither matches. It used to read `[]` — the gate let her submit on it while the
        # verdict refused it. Real student: anyone who uploads a relative's or a neighbour's
        # screenshot. She is told so, before she submits.
        app = self._app()
        self._ic(app)
        self._mother_ic(app)
        _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=self.STRANGER_NRIC)
        self.assertEqual(income_engine.household_str_status(app), (None, None))
        # Owner ruling 2026-10-25: nor is it the working father's income proof — he is asked too.
        self.assertEqual(self.blockers(app), ['income_unverifiable'])   # nothing of the family's own is shown

    def test_a_strangers_str_no_longer_clears_the_gate_on_the_str_route(self):
        # Used to read `[]`: the STR branch asked only whether a document of type `str` was
        # PRESENT, so a stranger's letter satisfied "the primary income proof".
        app = self._app(route='str', members=(), earner='father')
        self._ic(app)
        self._mother_ic(app)
        _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=self.STRANGER_NRIC)
        self.assertEqual(self.blockers(app), ['income_unverifiable'])

    def test_an_str_we_cannot_judge_no_longer_blocks(self):
        """⚠ OWNER'S F1 RULING, 2026-09-29: *"we cannot judge" is NOT "stranger"* — the STR COUNTS.
        The same STR, but the MOTHER — on the roster — has no IC on file, so we cannot say it is
        not hers. It used to read `['str_not_household']` (F8, and TD-285 as first built). As the
        lead reads the ruling (review F-B/F-D) it does not block: the ask for her IC is raised
        after submission, where the Action Centre can take the upload. On both routes.

        SUPERSEDED FOR THE GATE ON BOTH ROUTES (owner ruling 2026-10-25, option A): an STR is income
        proof only when a card MATCHED its recipient, so the gate asks for the IC that could settle
        it — the mother's, offered on the Documents page (TD-309). `str_not_household` never fires."""
        for route, kw, want in (('salary', {}, ['income_unverifiable']),
                                ('str', {'members': (), 'earner': 'father'}, ['income_unverifiable'])):
            with self.subTest(route=route):
                app = self._app(route=route, **kw)
                self._ic(app)
                _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=self.STRANGER_NRIC)
                self.assertEqual(self.blockers(app), want)

    def test_the_mothers_str_with_only_the_fathers_ic_counts(self):
        """The owner's own example. Her STR, his IC: it mismatches the only IC we can compare, and
        only her IC could settle it — so it is not called somebody else's, and it does not block.
        (Before the ruling: `['str_not_household']`.) Once her IC lands it simply matches.
        Owner ruling 2026-10-25 (option A, both routes): until then the unmatched STR is no income
        proof at the gate, which asks for HER IC (the Documents page offers it, TD-309); it landing
        and matching clears it."""
        from apps.scholarship.income_str_ownership import str_owner_ic_asks
        for route, kw, want in (('salary', {}, ['income_unverifiable']),
                                ('str', {'members': (), 'earner': 'father'}, ['income_unverifiable'])):
            with self.subTest(route=route):
                app = self._app(route=route, **kw)
                self._ic(app)
                _str_doc(app, recipient_name=self.MOTHER_NAME, recipient_nric=self.MOTHER_NRIC)
                self.assertEqual(self.blockers(app), want)
                self.assertEqual(str_owner_ic_asks(app), {'missing': ['mother'], 'unreadable': []})
                self._mother_ic(app)
                # Key doc: her IC matches, but a mother links through the student's birth certificate.
                self.assertEqual(self.blockers(app), ['income_unverifiable'])
                _doc(app, 'birth_certificate',
                     fields={'bc_child_name': STUDENT_NAME, 'bc_mother_name': 'Kamala A/P Suppiah'})
                # The documents decide whose STR it is (card_chips_income._str_holder): her card matches it, so
                # her complete STR takes over on both routes, though the declared earner is the father.
                self.assertEqual(self.blockers(app), [])
                self.assertEqual(str_owner_ic_asks(app), {'missing': [], 'unreadable': []})

    def test_the_matching_card_names_the_str_holder_before_a_tag_or_a_tap(self):
        """Request #90 Sprint 3: a tag or a tap naming a person whose card does not match the STR gives way to
        the family member whose card does. No card matches it: the tag, then the declared earner."""
        from apps.scholarship.card_chips_income import _str_holder
        app = self._app(route='str', members=(), earner='father')
        self._ic(app)
        doc = _str_doc(app, recipient_name=self.MOTHER_NAME, recipient_nric=self.MOTHER_NRIC)
        for tag, want in (('', 'father'), ('mother', 'mother')):           # only his card: the fallback
            doc.household_member = tag
            self.assertEqual(_str_holder(app, doc), want)
        self._mother_ic(app)
        doc = app.documents.get(pk=doc.pk)
        for tag in ('', 'father', 'mother'):
            doc.household_member = tag
            self.assertEqual(_str_holder(app, doc), 'mother')

    def test_an_nric_only_strangers_str_does_not_clear_the_gate(self):
        """TD-285 adversarial review F3: the NAME did not read, the NRIC read and is somebody
        else's. Each field settles on its own, so one positive mismatch with no match anywhere is
        a stranger's STR — on both routes. A rule reading the name alone would call it `no_ref`."""
        for route, kw in (('salary', {}), ('str', {'members': (), 'earner': 'father'})):
            with self.subTest(route=route):
                app = self._app(route=route, **kw)
                self._ic(app)
                self._mother_ic(app)
                _str_doc(app, recipient_name='', recipient_nric=self.STRANGER_NRIC)
                sc = income_engine.student_str_check(app.documents.get(doc_type='str'))
                self.assertEqual((sc['name_status'], sc['nric_status']), ('no_ref', 'mismatch'))
                self.assertEqual(self.blockers(app), ['income_unverifiable'])   # a stranger's STR proves nothing

    # ── the two things that must NEVER be read as a stranger's STR ──────────────────────────
    def test_an_unreadable_str_is_not_a_strangers_str(self):
        # ⚠ ABSENCE IS NOT A MISMATCH. Vision read no recipient at all, so there is nothing to
        # compare — `no_ref`, never `mismatch`. A family is not refused for a gap in OUR reading.
        app = self._app()
        self._ic(app)
        _str_doc(app, recipient_name='', recipient_nric='')
        sc = income_engine.student_str_check(app.documents.get(doc_type='str'))
        self.assertEqual((sc['name_status'], sc['nric_status']), ('no_ref', 'no_ref'))
        # …and (owner ruling 2026-10-25) an STR no card matched is not the working father's income
        # proof on the salary route either: he is asked for his income, not told it is a stranger's.
        self.assertEqual(self.blockers(app), ['income_unverifiable'])

    def test_a_str_uploaded_before_any_household_ic_is_not_a_strangers_str(self):
        # Nothing has been compared yet — the ICs simply are not in. The gate asks for the IC
        # (it always did); it must not ALSO call the STR somebody else's.
        app = self._app()
        _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=self.STRANGER_NRIC)
        sc = income_engine.student_str_check(app.documents.get(doc_type='str'))
        self.assertEqual((sc['name_status'], sc['nric_status']), ('no_ref', 'no_ref'))
        self.assertEqual(self.blockers(app), ['income_unverifiable'])   # no household IC to match it against

    # ── the other evidence, and the submitted student ───────────────────────────────────────
    def test_a_strangers_str_beside_a_good_salary_cluster_still_clears(self):
        # The household HAS shown what it earns — the useless STR is beside the point, and the
        # gate must not newly block a family that proved its income the salary way.
        app = self._app()
        self._ic(app)
        _doc(app, 'salary_slip', 'father', fields=_SLIP_FIELDS)
        _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=self.STRANGER_NRIC)
        self.assertEqual(self.blockers(app), [])

    def test_a_submitted_student_on_a_strangers_str_stays_complete(self):
        # ⚠ THE FROZEN GATE (F9). `application_completeness` reads a 5-June-2026 set of DOCUMENT
        # TYPES OR-ed with the served answer, and an STR is an STR by type whoever it names. A
        # student who already submitted must never read incomplete (her page, the officer lists, the
        # hand-off check) by a rule tightened after her.
        app = self._app(submitted=True)
        self._ic(app)
        _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=self.STRANGER_NRIC)
        self.assertIs(self.frozen_gate(app), True)

    # ── the predicates F8 must NOT disturb ──────────────────────────────────────────────────
    def test_the_shared_str_predicate_and_the_verdict_are_untouched_by_f8(self):
        """⚠ `str_not_breached` STAYS RECIPIENT-AGNOSTIC, and that is deliberate. It feeds
        `member_income_evidenced` → `member_cluster_complete` → `salary_income_satisfied`, which
        `verdict_engine._verdict_income` reads at §6 rule 2. Tightening it there would move a
        BAND; F8 is a gate ruling, so the ownership test lives at the gate."""
        app = self._app()
        self._ic(app)
        _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=self.STRANGER_NRIC)
        self.assertIs(income_engine.str_not_breached(app), True)
        self.assertIs(self.served(app), True)
        self.assertIs(income_engine.salary_income_satisfied(app), True)
        self.assertEqual(self.verdict(app), ('recommend', ['income_unverified_needs_interview']))

    def test_the_verdict_already_refuses_a_strangers_str_on_the_str_route(self):
        """The other half of the same pin: on the STR route the verdict has ALWAYS read the
        recipient (`str_mismatch` → §8's amber). F8 brings the gate up to that bar; it must not
        move this answer by a word."""
        app = self._app(route='str', members=(), earner='father')
        self._ic(app)
        _str_doc(app, recipient_name=self.STRANGER_NAME, recipient_nric=self.STRANGER_NRIC)
        self.assertEqual(self.verdict(app), ('recommend', ['str_recipient_mismatch']))


# ════════════════════════════════════════════════════════════════════════════════════════════
# 11. THE FALL-THROUGH'S GATE MAY NOT LEAN ON THE STR IT IS LOOKING PAST  (audit 2026-09-21)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestTheFallThroughGateStandsWithoutTheStr(IncomeHomesBase):
    """Two owner rules meet in one line of `verdict_engine._stronger_income_fact`, and until the
    audit of 2026-09-21 that line honoured neither.

    - **R5, 2026-09-19:** *"only the family's own STR count."*
    - **2026-09-20:** the cash/declared door *"is there primarily for those without STR or salary
      slip"* — it is NOT the STR route's way in.

    **What the code did.** The gate was `income_proof_present`, which
    `verdict_income_salary` appends off `found['any_financial']`. One of that flag's arms is
    `earner_monthly_income(...) == 'declared_str'` — a self-declared figure ACCEPTED because
    `has_valid_str` says an approved, in-cycle STR is on file. And `has_valid_str` then tested
    CURRENCY only; it never asked WHOSE STR it was (it does since TD-285, 2026-09-29).

    So an STR-route household with a stranger's current Lulus STR, one parent IC, a typed figure
    and no payslip, no EPF and no letter produced a salary reading that rested **entirely on the
    STR the fall-through exists to look past** — and that reading then RAISED the very verdict
    that STR had just failed to settle. Both new arms were reachable: the `str_mismatch` arm
    (item 1) and the incomplete-cluster `gap` arm (item 1b).

    **The rule now.** The salary reading may raise a failed-STR verdict only when it rests on
    evidence that stands WITHOUT that STR — `income_shown`'s three per-earner ways, which have
    no STR arm by the same ruling. A declared amount backed by a READ supporting letter still
    raises, because that letter is evidence of its own; a declared amount backed by nothing but
    the failed STR raises nothing.

    ⚠ EVERY ROW IS AN ELIGIBILITY ANSWER. The two rows that MOVED were written FIRST and seen RED
    against the unfixed tree; each says at its assertion what it read before."""

    STRANGER_NAME = 'Someone Else Bin Nobody'
    STRANGER_NRIC = '999999-14-9999'
    MOTHER_NAME = 'Kamala A/P Suppiah'
    MOTHER_NRIC = '000101-14-5002'

    #: The figure the family types into the cash door. Comfortably B40 for five people, so the
    #: salary reading bands 'verified' the moment the figure is ACCEPTED — which is exactly what
    #: makes an un-gated acceptance visible as a whole verdict, not a shade.
    DECLARED = 1500

    def _household(self, app):
        """Five at home — without a size `income_headroom` cannot compute and every salary
        reading bands 'unknown', which would make this section a table of coincidences."""
        app.profile.household_size = 5
        app.profile.save(update_fields=['household_size'])
        return app

    def _strangers_str(self, app, **str_kw):
        str_kw.setdefault('status', 'Lulus')
        str_kw.setdefault('year', '2026')
        return _str_doc(app, recipient_name=self.STRANGER_NAME,
                        recipient_nric=self.STRANGER_NRIC, **str_kw)

    def _mismatch_arm(self, declared=True):
        """ITEM 1's arm. The STR is approved and in cycle, and provably somebody else's, so
        `_verdict_income` bands 'recommend' and offers the salary reading."""
        app = self._household(self._app(
            route='str', members=(), earner='father',
            declared={'father': self.DECLARED} if declared else None))
        self._ic(app)                       # the father's IC, patronymic-linked to the student
        self._strangers_str(app)
        return app

    def _gap_arm(self, declared=True):
        """ITEM 1b's arm. The MOTHER is the declared STR recipient with neither her IC nor a
        birth certificate on file (→ `earner_ic_missing` + `birth_cert_missing`, a `gap`), while
        the father's IC is. Her name matches no IC the household has uploaded, so the recipient
        reads `mismatch` — a current STR that is nobody's, as far as this application can tell."""
        app = self._household(self._app(
            route='str', members=(), earner='mother',
            declared={'father': self.DECLARED} if declared else None))
        self._ic(app)
        _str_doc(app, status='Lulus', year='2026',
                 recipient_name=self.MOTHER_NAME, recipient_nric=self.MOTHER_NRIC)
        return app

    def _letter(self, app, member='father'):
        """A supporting income letter that READ — the third per-earner way, and the one piece of
        evidence in this section that owes the STR nothing. ⚠ `student_verdict` sits at the TOP
        of `vision_fields`, not under `fields`; `income_support_doc_read` reads it there."""
        d = _doc(app, 'income_support_doc', member)
        d.vision_fields = {'fields': {'employer': 'Kedai Runcit Aman', **APPROVED_INFORMAL_FIELDS}, 'student_verdict': 'ok'}
        d.save(update_fields=['vision_fields'])
        return d

    # ── what the defect actually was, pinned at the two predicates ───────────────────────────
    def test_a_true_strangers_current_str_no_longer_accepts_the_declared_amount(self):
        """⚠ THE DEFECT, NAMED WHERE IT LIVES — FIXED BY TD-285 (owner, 2026-09-29) FOR A TRUE
        STRANGER. With every roster IC on file (father AND mother) and neither matching, the STR
        is somebody else's and vouches for nothing: this read `True` and
        `(1500.0, 'declared_str')` until TD-285. The full matrix is
        `test_income_whose_str_vouches.py`."""
        app = self._mismatch_arm()
        _doc(app, 'parent_ic', 'mother', name=self.MOTHER_NAME, nric=self.MOTHER_NRIC)
        self.assertIs(income_engine.has_valid_str(app), False)
        self.assertEqual(income_engine.earner_monthly_income(app, 'father'),
                         (None, 'declared_unproven'))
        # …and nothing the household owns shows the father's income on its own.
        from apps.scholarship.income_shown import income_shown
        self.assertIs(income_shown(app, 'father').shown, False)

    def test_an_str_we_cannot_judge_still_accepts_the_declared_amount(self):
        """⚠ OWNER'S F1 RULING, 2026-09-29: *"we cannot judge" is NOT "stranger".* This arm has
        only the father's IC; the mother is on the roster with none, so the STR counts and the
        typed figure with it — exactly as before TD-285. That is why the audit's gate below is
        still load-bearing: it is what stops this reading raising the verdict."""
        app = self._mismatch_arm()
        self.assertIs(income_engine.has_valid_str(app), True)
        self.assertEqual(income_engine.earner_monthly_income(app, 'father'),
                         (float(self.DECLARED), 'declared_str'))

    def _salary_reading_of(self, app):
        present = set(app.documents.filter(superseded_at__isnull=True)
                      .values_list('doc_type', flat=True))
        return verdict_income_salary(
            app, income_engine.student_name_for_link(app), present, any_route=True)

    def test_the_salary_reading_still_carries_income_proof_present(self):
        """The gate's OLD test, pinned as still true on this arm (an STR we cannot judge, so the
        typed figure is accepted). The fix is not "stop appending the marker" — F10 keeps it
        one-way. The fall-through asks a second question the marker cannot answer: does this
        rest on the STR? (For a TRUE stranger the predicate refuses the figure first; see
        `test_income_whose_str_vouches.py`.)"""
        salary = self._salary_reading_of(self._mismatch_arm())
        self.assertEqual(salary['status'], 'review')   # #374: a declared amount is never Certain (was verified)
        self.assertIn('income_proof_present', [i['code'] for i in salary['evidence']])

    def test_the_gate_still_bites_where_absence_keeps_the_str_vouching(self):
        """⚠ WHY THE AUDIT'S GATE STAYS AFTER TD-285, IN ONE ROW. An STR whose recipient did NOT
        READ still vouches for a typed figure (F8 rule 1: absence is not a mismatch), so on the
        incomplete-cluster arm the salary reading still carries `income_proof_present` off the
        STR alone. `salary_evidence_stands_without_the_str` is what keeps that reading from
        raising the cluster's red. Remove the gate and this row goes red."""
        app = self._household(self._app(
            route='str', members=(), earner='mother', declared={'father': self.DECLARED}))
        self._ic(app)
        _str_doc(app, status='Lulus', year='2026', recipient_name='', recipient_nric='')
        self.assertIs(income_engine.has_valid_str(app), True)
        salary = self._salary_reading_of(app)
        self.assertEqual(salary['status'], 'review')   # #374: a declared amount is never Certain (was verified)
        self.assertIn('income_proof_present', [i['code'] for i in salary['evidence']])
        self.assertEqual(self.verdict(app)[0], 'gap')

    # ── the two rows that MOVE ───────────────────────────────────────────────────────────────
    def test_a_declared_amount_on_a_strangers_str_does_not_raise_the_mismatch_arm(self):
        """⚠ WRITTEN FIRST AND SEEN RED. Against the unfixed tree this read
        ('verified', ['str_recipient_mismatch']) — a household whose ONLY statement about money
        was a figure it typed itself, lifted to Certain by a stranger's STR after that same STR
        had been refused on the line above. It now reads what it read before 2c6dbe68 (TD-262
        item 1), which is §8's amber and a human."""
        self.assertEqual(self.verdict(self._mismatch_arm()),
                         ('recommend', ['str_recipient_mismatch']))

    def test_a_declared_amount_on_a_strangers_str_does_not_raise_the_gap_arm(self):
        """⚠ WRITTEN FIRST AND SEEN RED. Against the unfixed tree this read
        ('verified', ['birth_cert_missing', 'earner_ic_missing', 'str_recipient_mismatch']) —
        the incomplete-cluster RED turned Certain by the same non-evidence. It now reads what it
        read before item 1b: the cluster's own `gap`."""
        self.assertEqual(self.verdict(self._gap_arm()),
                         ('gap', ['birth_cert_missing', 'earner_ic_missing',
                                  'str_recipient_mismatch']))

    # ── and the rows that must NOT move, or the fix has taken the third way with it ──────────
    def test_a_declared_amount_backed_by_a_letter_still_raises_the_mismatch_arm(self):
        """THE CONTROL, and the reason the gate is `income_shown` rather than "no declared
        amounts". The third per-earner way — a typed figure plus a letter that READ — owes the
        STR nothing, so it is exactly the "stronger proof" rule 4 asks to be preferred. If this
        row ever fails, the fix has closed the cash door instead of the STR loophole."""
        app = self._mismatch_arm()
        self._letter(app)
        from apps.scholarship.income_shown import income_shown
        self.assertEqual(income_shown(app, 'father').way, 'declared_letter')
        # Still RAISED above §8's amber — but to Probable, not Certain (#374: a declared amount is
        # never Certain; this read ('verified', ['str_recipient_mismatch']) until then).
        self.assertEqual(self.verdict(app), ('review', ['income_declared_probable', 'str_recipient_mismatch']))

    def test_a_declared_amount_backed_by_a_letter_still_raises_the_gap_arm(self):
        app = self._gap_arm()
        self._letter(app)
        self.assertEqual(self.verdict(app),                  # #374: Probable, never Certain (was verified)
                         ('review', ['birth_cert_missing', 'earner_ic_missing',
                                     'income_declared_probable', 'str_recipient_mismatch']))

    def test_a_payslip_still_raises_both_arms_with_a_declared_amount_beside_it(self):
        """A real payslip is untouched by any of this — the gate's first way. Pinned WITH the
        declared amount present, because the two live in the same household and a gate that
        looked at the declaration first would answer differently."""
        for arm in (self._mismatch_arm, self._gap_arm):
            with self.subTest(arm=arm.__name__):
                app = arm()
                _doc(app, 'salary_slip', 'father',
                     fields={'gross_income': 'RM 1,800.00', 'net_income': 'RM 1,800.00',
                             'period': '08/2026'})
                self.assertEqual(verdict_engine._verdict_income(app)['status'], 'verified')

    def test_the_familys_own_current_str_is_still_settled_upstream(self):
        """R1/R2 untouched: a current genuine STR whose recipient IS the household's own is
        settled by STR PRECEDENCE before the route split, declared amount or not. The fix must
        be invisible here — it never runs."""
        app = self._household(self._app(route='str', members=(), earner='father',
                                        declared={'father': self.DECLARED}))
        self._ic(app)
        _str_doc(app, status='Lulus', year='2026',
                 recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC)
        self.assertEqual(self.verdict(app), ('verified', []))

    def test_the_submission_gate_is_untouched_by_the_verdict_fix(self):
        """⚠ THE BLAST-RADIUS PIN. The audit fix is applied in ONE function of the verdict. The
        submission gate answers this household on F8's own ownership test
        (`str_gate_reading`), and that answer may not move because a verdict band did. Pinned on
        both arms. ⚠ OWNER'S F1 RULING, 2026-09-29: both arms hold no MOTHER's IC, so the STR
        cannot be judged and does not block (the lead's reading, review F-B). Both arms are
        therefore clear on F8. Before the ruling both read `str_not_household`.

        ⚠ SUPERSEDED FOR THE GAP ARM BY TD-402 (2026-10-25, owner rule with TD-394: a money gate never
        passes on a document nobody has matched). This pin used to say the gap arm was clear too:
        the father's cluster, carried by the household-STR arm, satisfied the gate's "one complete
        cluster" early return although NO card had matched that STR — which is how a stranger's STR
        passed via a re-pointed earner. The early return now needs the STR MATCHED (or the cluster's
        income shown on its own), so the gap arm asks for what the STR route always asks: the
        earner's own IC and her relationship document. The VERDICT is still untouched (the other pins
        in this file), and the mismatch arm is still clear on F8.

        ⚠ SUPERSEDED FOR THE MISMATCH ARM BY THE OWNER'S RULING OF 2026-10-25 (option A, both routes):
        an STR no card matched is income proof on neither route, so the gate asks for the one IC that
        could settle it — the mother's, which the Documents page offers (TD-309). Still not F8's
        `str_not_household`; the verdict is still untouched."""
        # Key doc: an STR no card matched is no proof, so both arms are one red Income card.
        self.assertEqual(income_gate_codes(self._mismatch_arm()), ['income_unverifiable'])
        self.assertEqual(income_gate_codes(self._gap_arm()), ['income_unverifiable'])


# ════════════════════════════════════════════════════════════════════════════════════════════
# 12. A RAISED FACT KEEPS THE STR ROUTE'S OWN EVIDENCE LINES  (audit 2026-09-21)
# ════════════════════════════════════════════════════════════════════════════════════════════
class TestTheRaisedFactKeepsTheStrEvidence(IncomeHomesBase):
    """TD-262 item 1 was careful that the STR cluster's UNRESOLVED items survive a raise — the
    officer note and the student's re-upload ask must not disappear when the band moves. Its
    EVIDENCE was not: `_stronger_income_fact` took `salary['evidence']` wholesale, so every green
    line the STR route had earned vanished from the card the moment a salary reading won.

    **The household that shows it, and it is an ordinary one.** The MOTHER is the STR recipient
    and her IC arrived UNTAGGED — which the STR route reads as the single earner's (`_cluster_docs`
    blank fallback) and the salary route deliberately does not attribute to anybody. So the STR
    route confirms her IC and confirms her STR, and then fails on a missing birth certificate;
    the FATHER, tagged and payslipped, carries the salary reading to Certain. The raise is right.
    Losing `str_verified` and the mother's IC line on the way is not: the officer is left reading
    a card that never mentions that this family's own STR was confirmed.

    **The rule.** The salary reading's evidence comes first — it is the reading that won — then
    the STR route's own lines in their original order, minus any item the salary reading already
    states EXACTLY. Same shape and same order convention as the unresolved carry beside it.

    ⚠ EXACT ITEMS, NOT CODES, AND THE REDUNDANCY IT LEAVES IS DELIBERATE. De-duplicating by CODE
    would be tidier on a household where the STR earner and the salary earner are the same person
    — and would have dropped `earner_ic_present` for KAMALA here, because the card already
    carried one for DEVARAJ. They are two people. A rule that decides two lines are "the same
    claim" is a new matching rule, and this module is not where one gets invented; so the only
    thing dropped is what is already there verbatim, and a household whose two routes name the
    same earner carries one untagged line twice. That is the price, it is paid on the officer's
    card and not in any answer, and it is not to be "tidied" without reading this paragraph.

    ⚠ NOTHING ELSE MOVES. Same status, same band, same unresolved list."""

    MOTHER_NAME = 'Kamala A/P Suppiah'
    MOTHER_NRIC = '000101-14-5002'

    def _raised_by_the_other_parent(self, *, size=5, other_family_members=()):
        app = self._app(route='str', members=(), earner='mother',
                        mother_occupation='homemaker', father_occupation='private',
                        other_family_members=list(other_family_members))
        app.profile.household_size = size
        app.profile.save(update_fields=['household_size'])
        # ⚠ UNTAGGED, and that is the whole fixture: the STR route reads a blank-member IC as the
        # declared earner's, the salary route attributes it to nobody. So the mother is confirmed
        # on one route and invisible on the other.
        _doc(app, 'parent_ic', '', name=self.MOTHER_NAME, nric=self.MOTHER_NRIC)
        self._ic(app)                                       # the father's, tagged
        _doc(app, 'salary_slip', 'father',
             fields={'gross_income': 'RM 1,800.00', 'net_income': 'RM 1,800.00',
                     'period': '08/2026'})
        _str_doc(app, status='Lulus', year='2026',
                 recipient_name=self.MOTHER_NAME, recipient_nric=self.MOTHER_NRIC)
        return app

    def _fact(self, app):
        return verdict_engine._verdict_income(app)

    def test_the_fixture_really_is_a_raise(self):
        """A control first. If this household ever stops being raised, every assertion below is
        about something else and would go on passing while proving nothing."""
        app = self._raised_by_the_other_parent()
        self.assertEqual(self.verdict(app), ('verified', ['birth_cert_missing']))

    def test_the_str_verification_survives_the_raise(self):
        """⚠ WRITTEN FIRST AND SEEN RED. `str_verified` was dropped: the card said Certain and
        never said the family's own STR had been confirmed."""
        codes = [i['code'] for i in self._fact(self._raised_by_the_other_parent())['evidence']]
        self.assertIn('str_verified', codes)

    def test_the_str_earners_own_ic_line_survives_the_raise(self):
        """⚠ WRITTEN FIRST AND SEEN RED. Two people, two lines. The salary reading names the
        FATHER's IC; the mother's — the one the STR is addressed to — was thrown away with it."""
        evidence = self._fact(self._raised_by_the_other_parent())['evidence']
        names = [i['params'].get('name') for i in evidence if i['code'] == 'earner_ic_present']
        self.assertIn(self.MOTHER_NAME, names)
        self.assertIn(FATHER_NAME, names)

    def test_the_salary_readings_own_evidence_comes_first_and_intact(self):
        """The order is STABLE and the winning reading leads it. A carry that re-ordered the
        card would be a change to what the officer reads, which this is not."""
        app = self._raised_by_the_other_parent()
        present = set(app.documents.filter(superseded_at__isnull=True)
                      .values_list('doc_type', flat=True))
        salary = verdict_income_salary(
            app, income_engine.student_name_for_link(app), present, any_route=True)
        evidence = self._fact(app)['evidence']
        self.assertEqual(evidence[:len(salary['evidence'])], salary['evidence'])

    def test_the_carry_adds_nothing_the_salary_reading_already_says(self):
        """No item appears twice VERBATIM. (Two lines with one code and different params are two
        claims about two people — see the class docstring.)

        ⚠ THE FIXTURE CARRIES A SOFT HOUSEHOLD LINE, AND IT HAD TO BE PUT THERE. Written against
        the household above, this assertion was VACUOUS and the bite came back SILENT: carrying
        `current['evidence']` wholesale broke nothing, because on that family the two readings
        happen to share no item verbatim. The lines they really do share are
        `_utility_context`'s — BOTH `_verdict_income` and `verdict_income_salary` call it, so
        every soft household signal is computed twice and is identical both times. So the
        household here describes five people while stating a size of two, which raises
        `household_size_confirm(described=5, size=2)` on both sides and gives the de-duplication
        something to do."""
        app = self._raised_by_the_other_parent(
            size=2, other_family_members=[{'relationship': 'grandmother'},
                                          {'relationship': 'uncle'},
                                          {'relationship': 'cousin'}])
        evidence = self._fact(app)['evidence']
        # The needle is really in the data: without this the loop below asserts nothing.
        self.assertIn('household_size_confirm', [i['code'] for i in evidence],
                      'the fixture stopped producing a line both readings emit, so the '
                      'de-duplication under test has nothing to de-duplicate')
        seen = []
        for item in evidence:
            self.assertNotIn(item, seen, f'{item} is on the card twice, verbatim')
            seen.append(item)

    def test_the_band_and_the_asks_are_untouched_by_the_carry(self):
        """The whole of Fix 7's contract in one row: evidence is the only thing that changed."""
        app = self._raised_by_the_other_parent()
        fact = self._fact(app)
        self.assertEqual(fact['status'], 'verified')
        self.assertEqual([i['code'] for i in fact['unresolved']], ['birth_cert_missing'])
