"""Tests for the deterministic Verification Verdict engine (Sprint 1).

Real-ORM fixtures (not SimpleNamespace) so every attribute the engine reads
resolves to a real value — lesson #55. One+ case per fact status, the two
design rules that bite (name-truncation auto-resolve; STR-gated income), plus a
full Sheela-shaped integration check.
"""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, FundingNeed
from apps.scholarship.tests.factories import (APPROVED_INFORMAL_FIELDS, make_application, make_cohort,
                                              make_student)
from apps.scholarship.verdict_engine import build_verdict


def _facts(app):
    """{fact_name: fact_dict} for easy assertions."""
    return {f['fact']: f for f in build_verdict(app)}


def _codes(items):
    return [i['code'] for i in items]


class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'verdict-{self.id()}',
            name='SHEELA MARY GRACE A/P S.XAVIER',
            nric='030303-05-0132',
            preferred_state='Melaka',
            household_income=1800,
            household_size=4,
            receives_str=False,
            receives_jkm=False,
        )
        self.app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            chosen_pathway='Matriculation',
        )


def _add_ic(app, *, nric='', name='', address='', error='', run=True):
    return ApplicantDocument.objects.create(
        application=app, doc_type='ic', storage_path=f'{app.id}/ic/x',
        vision_nric=nric, vision_name=name, vision_address=address,
        vision_run_at=timezone.now() if run else None, vision_error=error,
    )


def _add_doc(app, doc_type, *, student_verdict='', fields=None,
             name_match='', address_match='', member=''):
    """A supporting document with doc-assist + match fields populated. ``member``
    tags a salary-route income doc to a household member."""
    vf = {}
    if student_verdict or fields is not None:
        vf = {'fields': fields or {}, 'warnings': [],
              'student_verdict': student_verdict, 'error': ''}
    return ApplicantDocument.objects.create(
        application=app, doc_type=doc_type, storage_path=f'{app.id}/{doc_type}/{member}x',
        household_member=member,
        vision_fields=vf, vision_name_match=name_match,
        vision_address_match=address_match, vision_run_at=timezone.now(),
    )


# ── Identity ─────────────────────────────────────────────────────────────────

class TestIdentity(_Base):
    def test_missing_ic_is_gap(self):
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('ic_missing', _codes(f['unresolved']))

    def test_nric_and_name_match_is_verified(self):
        _add_ic(self.app, nric=self.profile.nric, name=self.profile.name)
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'verified')
        self.assertEqual(f['unresolved'], [])
        self.assertIn('nric_match', _codes(f['evidence']))
        self.assertIn('name_match', _codes(f['evidence']))

    def test_name_truncation_auto_resolves_to_verified(self):
        # The key rule: OCR read only line 1 of the name (patronymic on line 2
        # dropped). The typed name is a SUPERSET → resolved, NOT a mismatch.
        _add_ic(self.app, nric=self.profile.nric, name='SHEELA MARY GRACE A/P')
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'verified')
        self.assertEqual(f['unresolved'], [])
        self.assertIn('name_resolved_truncation', _codes(f['evidence']))

    def test_nric_mismatch_is_review_never_fail(self):
        _add_ic(self.app, nric='000101-02-5709', name=self.profile.name)
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'review')
        self.assertIn('nric_mismatch', _codes(f['unresolved']))

    def test_disjoint_name_is_review(self):
        _add_ic(self.app, nric=self.profile.nric, name='AHMAD BIN ALI')
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'review')
        self.assertIn('name_mismatch', _codes(f['unresolved']))

    def test_unreadable_ic_is_gap(self):
        _add_ic(self.app, nric='', name='', error='empty image')
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('ic_unreadable', _codes(f['unresolved']))

    def test_service_down_waits_and_is_never_a_red_card(self):
        # Key document (card-points-system.html), principles "A document still being read gives no
        # colour. The card shows Waiting" and "What blocks consent": our own IC check service being down
        # is a system block (ic_service_down), no card shows it. Lead ruling 1 (#90 P2b2, 10 Dec): the
        # IC costs 0 and the card waits; never Can't verify on our outage.
        _add_ic(self.app, nric='', name='', error='Vision API quota exceeded')
        f = _facts(self.app)['identity']
        self.assertTrue(f['waiting'])
        self.assertEqual(f['points'], 0)
        self.assertEqual(f['band'], 'certain')
        self.assertEqual(f['status'], 'review')          # review r1 finding 1: Waiting is never 'verified'
        self.assertIn('ic_service_down', _codes(f['unresolved']))

    def test_address_state_divergence_does_not_downgrade_identity(self):
        # A different STATE on the IC must NOT make identity amber. The MyKad's
        # registered address is the least-current address on file (relocation; the IC
        # isn't reissued) and is not an identity key — name + NRIC are. The divergence
        # stays a pre-interview flag ("ask which is current"), not a verdict caveat, so
        # identity reads green — matching the Documents panel + the student's IC card.
        _add_ic(self.app, nric=self.profile.nric, name=self.profile.name,
                address='NO 12 JALAN ABC, 08000 SUNGAI PETANI, KEDAH')
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'verified')
        self.assertEqual(f['unresolved'], [])
        self.assertNotIn('address_state_mismatch', _codes(f['unresolved']))

    def test_substate_postcode_drift_is_noise(self):
        # Same state (Melaka), different postcode/town → still verified (never flagged).
        _add_ic(self.app, nric=self.profile.nric, name=self.profile.name,
                address='TB 456 JALAN CONTOH 4, 76460 ALOR GAJAH, MELAKA')
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'verified')
        self.assertEqual(f['unresolved'], [])


# ── Academic ─────────────────────────────────────────────────────────────────

class TestAcademic(_Base):
    def test_missing_slip_is_gap(self):
        f = _facts(self.app)['academic']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('results_slip_missing', _codes(f['unresolved']))

    def test_slip_with_no_grade_read_is_cant_verify(self):
        _add_doc(self.app, 'results_slip', student_verdict='ok', name_match='found')
        f = _facts(self.app)['academic']
        # Key doc v1.2, Academic "Results red (no grade on the slip can be read) 6 Can't verify":
        # Results red 6 + Subjects amber 1 (Name green, slip IC not captured) = 7.
        self.assertEqual(f['status'], 'gap')
        self.assertEqual((f['band'], f['points']), ('unverifiable', 7))
        self.assertIn('results_slip_name_ok', _codes(f['evidence']))
        self.assertIn('grades_unverified', _codes(f['unresolved']))

    def test_slip_name_mismatch_is_a_red_name_chip_cant_verify(self):
        # A slip in a different name is a RED Name chip. Key doc v1.2 ("Until our reads capture the slip's
        # IC number"): slip IC No grey, Name weight 2, so Name red 6; with Results red (no grade read) 6 and
        # Subjects amber 1 = 13, Can't verify. (Still an application_completeness blocker, a separate gate.)
        _add_doc(self.app, 'results_slip', student_verdict='name_mismatch')
        f = _facts(self.app)['academic']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual((f['band'], f['points']), ('unverifiable', 13))
        self.assertIn('results_slip_name_mismatch', _codes(f['unresolved']))


class TestAcademicGrades(_Base):
    """S2: grade extraction → completeness + accuracy."""

    def _slip(self, results):
        return _add_doc(self.app, 'results_slip', student_verdict='ok',
                        name_match='found', fields={'results': results})

    def test_complete_and_accurate_is_verified(self):
        # F1 review: a read without all four compulsory subjects is SHORT, never complete.
        self.profile.grades = {'bm': 'A-', 'eng': 'A+', 'math': 'A', 'hist': 'B+'}
        self.profile.save()
        self._slip([{'subject': 'Bahasa Melayu', 'grade': 'A-'},
                    {'subject': 'Bahasa Inggeris', 'grade': 'A+'},
                    {'subject': 'Matematik', 'grade': 'A'},
                    {'subject': 'Sejarah', 'grade': 'B+'}])
        f = _facts(self.app)['academic']
        self.assertEqual(f['status'], 'verified')
        self.assertIn('grades_verified', _codes(f['evidence']))

    def test_missing_subjects_is_review(self):
        self.profile.grades = {'bm': 'A-'}
        self.profile.save()
        self._slip([{'subject': 'Bahasa Melayu', 'grade': 'A-'},
                    {'subject': 'Pendidikan Moral', 'grade': 'A'}])
        f = _facts(self.app)['academic']
        self.assertEqual(f['status'], 'review')
        self.assertIn('academic_missing_subjects', _codes(f['unresolved']))

    def test_hash71_band_confirmed_mismatch_gets_confident_copy(self):
        # #71 (owner 2026-07-08): slip reads A + 'Cemerlang Tinggi' (letter+band agree, and A-
        # could not degrade INTO 'cemerlang tinggi'), student typed A- -> the verdict emits the
        # CONFIDENT academic_grade_band_mismatch copy ("the typed grade is wrong"), not the
        # "check by eye" academic_grade_uncertain. Band stays review (Probable).
        self.profile.grades = {'b_tamil': 'A-'}
        self.profile.save()
        _add_doc(self.app, 'results_slip', student_verdict='ok', name_match='found',
                 fields={'results': [{'subject': 'Bahasa Tamil', 'grade': 'A',
                                      'band': 'Cemerlang Tinggi'}]})
        f = _facts(self.app)['academic']
        self.assertEqual(f['status'], 'review')
        codes = _codes(f['unresolved'])
        self.assertIn('academic_grade_band_mismatch', codes)
        self.assertNotIn('academic_grade_uncertain', codes)

    def test_grade_mismatch_is_review(self):
        self.profile.grades = {'bm': 'A-', 'math': 'B+'}
        self.profile.save()
        self._slip([{'subject': 'Bahasa Melayu', 'grade': 'A-'},
                    {'subject': 'Matematik', 'grade': 'A'}])
        f = _facts(self.app)['academic']
        self.assertEqual(f['status'], 'review')
        self.assertIn('academic_grade_mismatch', _codes(f['unresolved']))

    def test_clean_slip_with_not_found_name_match_is_not_unreadable(self):
        # Regression (Elara): a perfectly-read slip (sv='ok') whose supporting-doc
        # vision_name_match happens to be 'not_found' must NOT be flagged "could not be
        # read". The slip's OWN sv-authoritative name check governs → verified.
        self.profile.grades = {'bm': 'A-', 'eng': 'A+', 'math': 'A', 'hist': 'B+'}
        self.profile.save()
        _add_doc(self.app, 'results_slip', student_verdict='ok', name_match='not_found',
                 fields={'results': [{'subject': 'Bahasa Melayu', 'grade': 'A-'},
                                     {'subject': 'Bahasa Inggeris', 'grade': 'A+'},
                                     {'subject': 'Matematik', 'grade': 'A'},
                                     {'subject': 'Sejarah', 'grade': 'B+'}]})
        f = _facts(self.app)['academic']
        self.assertNotIn('results_slip_unreadable', _codes(f['unresolved']))
        self.assertIn('results_slip_name_ok', _codes(f['evidence']))
        self.assertEqual(f['status'], 'verified')

    def test_not_found_name_with_missing_subject_is_review_not_unreadable(self):
        # Elara exactly: clean read + one subject not entered → review with the
        # missing-subjects nudge ONLY; never the contradictory "could not be read".
        self.profile.grades = {'bm': 'A-'}
        self.profile.save()
        _add_doc(self.app, 'results_slip', student_verdict='ok', name_match='not_found',
                 fields={'results': [{'subject': 'Bahasa Melayu', 'grade': 'A-'},
                                     {'subject': 'Matematik Tambahan', 'grade': 'G'}]})
        f = _facts(self.app)['academic']
        codes = _codes(f['unresolved'])
        self.assertNotIn('results_slip_unreadable', codes)
        self.assertIn('academic_missing_subjects', codes)
        self.assertIn('results_slip_name_ok', _codes(f['evidence']))
        self.assertEqual(f['status'], 'review')


# ── Income (Check-1 item 3: wizard-driven earner identity + relationship) ─────

def _parent_ic(app, name, member='', nric=''):
    """The income earner's IC (parent_ic), OCR'd name on the vision_name column.
    ``member`` tags it to a salary-route household member."""
    return ApplicantDocument.objects.create(
        application=app, doc_type='parent_ic', storage_path=f'{app.id}/parent_ic/{member}x',
        household_member=member, vision_name=name, vision_nric=nric, vision_run_at=timezone.now())


# Request #90 P2f2c2: the Income card is scored from the card points (docs/card-points-system.html v1.3),
# so a fixture that means "the whole cluster is clean" must hold every tie the key document counts: the
# parent IC's IC No (Name 1 + IC No 1; none printed = Name 2, line 660) and a dated, named payslip or EPF
# statement (Date weight 1, lines 437-454). These carry them, whatever day the suite runs.
IC_NO = '000101-01-1111'
IC_NO_MOTHER = '000101-43-5610'


def _recent_period():
    """The pay period of last month, written as the payslip prints it (a green Date, <= 3 months old)."""
    import calendar
    import datetime
    t = datetime.date.today()
    y, m = (t.year, t.month - 1) if t.month > 1 else (t.year - 1, 12)
    return f'{calendar.month_name[m]} {y}'


class TestIncome(_Base):
    def _wizard(self, route='', earner='', members=None):
        # Father derivable from the student-IC patronymic 'THENMOZHI A/P KUMARAN' → KUMARAN.
        self.profile.name = 'THENMOZHI A/P KUMARAN'
        self.profile.save()
        self.app.income_route = route
        self.app.income_earner = earner
        self.app.income_working_members = members or []
        self.app.save()

    def test_str_pre_wizard_is_gap_not_green(self):
        # Income green needs the whole cluster (STR + earner IC + relationship); a bare STR
        # before the wizard is walked is "no income info yet" → red (can't verify).
        _add_doc(self.app, 'str', name_match='found')
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_earner_undeclared', _codes(f['unresolved']))

    def test_wizard_not_walked_is_gap_undeclared(self):
        # Nothing provided (no route/earner) → red, like a missing IC / slip / offer.
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_earner_undeclared', _codes(f['unresolved']))

    def test_str_father_complete_is_verified(self):
        # Whole cluster adds up: current STR whose recipient = the father IC + patronymic.
        self._wizard(route='str', earner='father')
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', nric=IC_NO)
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KUMARAN A/L KANNIAH', 'recipient_nric': IC_NO, 'status': 'Lulus', 'year': '2026'})
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'verified')
        self.assertIn('str_verified', _codes(f['evidence']))
        self.assertIn('relationship_confirmed', _codes(f['evidence']))
        self.assertIn('earner_ic_present', _codes(f['evidence']))

    def test_str_salinan_without_approval_is_unsure_not_verified(self):
        # A SALINAN / application record: recipient + current year read, but NO approval status
        # ('Lulus'/'Diluluskan') and no payment. Approval can't be confirmed → unreadable → the
        # band matrix puts it at Unsure (recommend/amber), NOT verified and NOT a blue review.
        self._wizard(route='str', earner='father')
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', nric=IC_NO)
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KUMARAN A/L KANNIAH', 'recipient_nric': IC_NO,
                         'year': '2026'})   # no status
        f = _facts(self.app)['income']
        # Key document v1.3, line 548: an STR that is not approved (here no status printed) = Status red,
        # 6 points = Can't verify (was Unsure under the old ladder).
        self.assertEqual(f['status'], 'gap')
        self.assertIn('str_not_current', _codes(f['unresolved']))
        self.assertNotIn('str_verified', _codes(f['evidence']))

    def test_str_stale_year_is_unsure(self):
        # Lulus but a PRIOR-year date (stale): Status green, Current amber → Unsure (recommend),
        # not a blue review off the verified earner IC (str-proof-spec.md band matrix).
        self._wizard(route='str', earner='father')
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', nric=IC_NO)
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KUMARAN A/L KANNIAH', 'recipient_nric': IC_NO,
                         'status': 'Lulus', 'year': '2023'})
        f = _facts(self.app)['income']
        # Key document v1.3, line 546: STR Year red (an old year) costs 3 = Probable, and it must not block
        # (was Unsure under the old ladder).
        self.assertEqual(f['status'], 'review')
        self.assertIn('str_not_current', _codes(f['unresolved']))

    def test_misread_status_no_longer_rescued_by_amount(self):
        # Owner 2026-07-07: the paid-AMOUNT rescue is retired. #23's misread "Lulus"→"STR" status,
        # even with an amount on the page, no longer greens — approval needs a readable "Lulus"
        # (a genuine STR shows it), so a misread status reads 'unreadable' → Unsure (amber), which
        # the student/officer settles with a clean re-read, never off a number.
        self._wizard(route='str', earner='father')
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', nric=IC_NO)
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KUMARAN A/L KANNIAH', 'recipient_nric': IC_NO,
                         'status': 'STR',
                         'source_type': 'semakan_status', 'amount': 'RM850'})
        f = _facts(self.app)['income']
        # Key document v1.3, line 548 + 660: a must-have value that cannot be read (the STR Status) is red,
        # 6 points = Can't verify (was amber / Unsure).
        self.assertEqual(f['status'], 'gap')
        self.assertIn('str_not_current', _codes(f['unresolved']))  # unreadable — needs a clean re-read

    def test_str_wrong_type_no_salary_is_unsure_not_double_flagged_genuine(self):
        # A genuine payslip / SARA letter in the STR slot (source_type='unknown') → wrong_type. With
        # NO salary docs to assess, the failed STR → Unsure (recommend/amber). The income fact raises
        # str_not_current(wrong_type) but NOT document_not_genuine — wrong KIND, not a forgery (#13/SARA).
        self._wizard(route='str', earner='father')
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', nric=IC_NO)
        d = _add_doc(self.app, 'str', student_verdict='ok',
                     fields={'recipient_name': 'KUMARAN A/L KANNIAH', 'recipient_nric': IC_NO,
                             'status': 'approved',
                             'source_type': 'unknown'})
        d.vision_fields['authenticity'] = {'status': 'suspect', 'reason': 'no STR signatures'}
        d.save(update_fields=['vision_fields'])
        f = _facts(self.app)['income']
        # Key document v1.3, lines 437-454 + 660: the STR slot holds a wrong-type document (Type red) and
        # there is no payslip or EPF (a required document missing = all red): Can't verify.
        self.assertEqual(f['status'], 'gap')
        codes = _codes(f['unresolved'])
        self.assertIn('str_not_current', codes)
        self.assertNotIn('document_not_genuine', codes)

    def _str_route_with_ceiling(self, size):
        # STR route, father earner (IC present + patronymic match via _wizard's name), cohort gross
        # ceiling set, household size given — the setup the salary fall-through reads.
        self._wizard(route='str', earner='father')
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', nric=IC_NO)
        self.cohort.income_ceiling = 5860
        self.cohort.save()
        self.profile.household_size = size
        self.profile.save()

    def test_wrong_type_str_falls_through_to_salary_certain(self):
        # #13: a payslip in the STR slot (wrong_type) → assess salary. Annualised ~RM7,064 (YTD ÷ 12)
        # for household 5 is under the line, so the card stands on the payslip: Certain. The verdict still
        # says "not an STR" too.
        self._str_route_with_ceiling(5)
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KUMARAN A/L KANNIAH', 'status': 'approved', 'source_type': 'unknown'})
        _add_doc(self.app, 'salary_slip', member='father',
                 fields={'name': 'KUMARAN A/L KANNIAH', 'nric': IC_NO, 'period': _recent_period(),
                         'gross_income': 'RM3,800', 'gross_income_ytd': 'RM84,774.59'})
        f = _facts(self.app)['income']
        # Key document v1.3, line 477: Within limit is green or red only; the 'near the line' steps are gone.
        # The payslip (named, dated, matching the parent IC) is the cheaper route (principle 7) and the sum
        # keeps the household under the line: 0 = Certain.
        self.assertEqual(f['status'], 'verified')
        codes = _codes(f['unresolved'])
        self.assertIn('str_not_current', codes)

    def test_wrong_type_str_falls_through_to_salary_probable(self):
        # SARA-like: a pension RM687.50 in the STR slot (wrong_type) → assess salary. Far under the
        # line for a large household (big breach-room) → Probable (review + green salary evidence).
        self._str_route_with_ceiling(6)
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KUMARAN A/L KANNIAH', 'status': 'approved', 'source_type': 'unknown'})
        _add_doc(self.app, 'salary_slip', member='father', fields={'name': 'KUMARAN A/L KANNIAH', 'nric': IC_NO,
                         'period': _recent_period(), 'gross_income': 'RM687.50'})
        f = _facts(self.app)['income']
        # Key document v1.3, line 477: no 'far under the line' step any more; a clean payslip route with the
        # sum under the line is 0 points = Certain (was Probable).
        self.assertEqual(f['status'], 'verified')

    def test_wrong_type_str_salary_over_b40_fails(self):
        # STR fails → salary route → the salary clearly exceeds the B40 line → income fact FAILS
        # (gap / RED). Advisory only (officer still places the verdict), but the tile is red.
        self._str_route_with_ceiling(3)
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KUMARAN A/L KANNIAH', 'status': 'approved', 'source_type': 'unknown'})
        _add_doc(self.app, 'salary_slip', member='father', fields={'gross_income': 'RM12,000'})
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')                       # red / Fail
        codes = _codes(f['unresolved'])
        self.assertIn('income_above_b40_line', codes)
        self.assertIn('str_not_current', codes)

    def test_str_recipient_not_earner_is_recommend_amber(self):
        # V5 (#10): a POSITIVE recipient mismatch bands Unsure (amber) per spec §8 — never a
        # blue 'review' read off the verified earner-IC green (the STR provably belongs to
        # someone else, so nothing about THIS household's income is probable).
        self._wizard(route='str', earner='father')
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', nric=IC_NO)
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'SOMEONE ELSE BIN OTHER', 'status': 'Lulus', 'year': '2026'})
        f = _facts(self.app)['income']
        # Key document v1.3, line 553: the parent IC against someone else's STR (Name red + IC No grey so
        # Name takes 2: 6 points) = Can't verify, unless route 2 or 3 does better (was Unsure).
        self.assertEqual(f['status'], 'gap')
        self.assertIn('str_recipient_mismatch', _codes(f['unresolved']))

    def test_earner_ic_missing_is_gap(self):
        self._wizard(route='str', earner='father')
        _add_doc(self.app, 'str', name_match='found')          # no parent_ic
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('earner_ic_missing', _codes(f['unresolved']))

    def test_father_relationship_mismatch_is_review(self):
        self._wizard(route='str', earner='father')
        _parent_ic(self.app, 'RAJU A/L SAMY', nric=IC_NO)                   # not the student's father
        # A clean CURRENT STR whose recipient IS the earner, so the STR itself doesn't drive the
        # band — the only concern is the father patronymic mismatch → review.
        _add_doc(self.app, 'str', student_verdict='ok', name_match='found',
                 fields={'recipient_name': 'RAJU A/L SAMY', 'recipient_nric': IC_NO, 'status': 'Lulus',
                         'year': '2026', 'source_type': 'letter'})
        f = _facts(self.app)['income']
        # Key document v1.3, lines 483-536: the father's name link is a weight-2 Relationship chip (he can
        # upload a birth certificate instead); a name that does not sit in the student's name is red = 6 =
        # Can't verify (was a blue review).
        self.assertEqual(f['status'], 'gap')
        self.assertIn('father_patronymic_mismatch', _codes(f['unresolved']))

    def test_mother_route_bc_missing_is_gap(self):
        self._wizard(route='str', earner='mother')
        _parent_ic(self.app, 'KAMALA A/P RAMAN')
        _add_doc(self.app, 'str', name_match='found')           # no birth_certificate
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('birth_cert_missing', _codes(f['unresolved']))

    def test_mother_route_bc_match_is_verified(self):
        self._wizard(route='str', earner='mother')
        _parent_ic(self.app, 'KAMALA A/P RAMAN', nric=IC_NO_MOTHER)
        _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                 fields={'bc_child_name': 'THENMOZHI A/P KUMARAN', 'bc_mother_name': 'KAMALA A/P RAMAN'})
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KAMALA A/P RAMAN', 'recipient_nric': IC_NO_MOTHER, 'status': 'Lulus', 'year': '2026'})
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'verified')
        self.assertIn('relationship_confirmed', _codes(f['evidence']))

    def test_mother_route_wrong_type_bc_is_gap_with_reupload_ticket(self):
        # #27 (owner 2026-07-08): a genuine CURRENT STR matching the mother's IC, but the doc in
        # the birth-certificate slot is NOT a birth certificate (genuineness not_birth_certificate,
        # child/father fields empty). The mother↔student link is unprovable → gap with the SPECIFIC
        # birth_cert_not_genuine re-upload ticket (resolution-mapped, student-facing), and the
        # generic officer-only document_not_genuine caveat is suppressed (no double flag).
        self._wizard(route='str', earner='mother')
        _parent_ic(self.app, 'KAMALA A/P RAMAN', nric='000101-43-5610')
        d = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                     fields={'bc_child_name': '', 'bc_mother_name': 'KAMALA A/P RAMAN',
                             'bc_mother_nric': '000101-43-5610'})
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'not_birth_certificate',
                                                              'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KAMALA A/P RAMAN', 'recipient_nric': '000101-43-5610',
                         'status': 'Lulus', 'year': '2026', 'source_type': 'letter'})
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        codes = _codes(f['unresolved'])
        self.assertIn('birth_cert_not_genuine', codes)
        self.assertNotIn('document_not_genuine', codes)

    def test_wrong_type_bc_fields_never_confirm_relationship(self):
        # Guard: even if the wrong-type doc's extracted fields look COMPLETE and matching (child =
        # student, mother = earner IC), they prove nothing — the fields are blanked, so neither the
        # STR precedence nor the route logic can green off a document that isn't a birth certificate.
        self._wizard(route='str', earner='mother')
        _parent_ic(self.app, 'KAMALA A/P RAMAN')
        d = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                     fields={'bc_child_name': 'THENMOZHI A/P KUMARAN',
                             'bc_mother_name': 'KAMALA A/P RAMAN'})
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'not_birth_certificate',
                                                              'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KAMALA A/P RAMAN', 'status': 'Lulus', 'year': '2026'})
        f = _facts(self.app)['income']
        self.assertNotEqual(f['status'], 'verified')
        self.assertIn('birth_cert_not_genuine', _codes(f['unresolved']))

    def test_mother_route_unreadable_bc_asks_for_a_clearer_copy(self):
        """#23 (owner 2026-09-08): the doc IS a birth certificate and IS on file, but NOTHING
        could be read off it. Every row buckets to `no_ref`, which used to score exactly like a
        certificate that checked out — no gap, no ask, silence. It must now ask for a clearer
        copy, in WORDS THAT FIT: never `birth_cert_not_genuine`, which tells a family with a poor
        scan that their certificate is not genuine."""
        self._wizard(route='str', earner='mother')
        _parent_ic(self.app, 'KAMALA A/P RAMAN', nric='000101-43-5610')
        _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                 fields={'bc_child_name': '', 'bc_mother_name': '', 'bc_father_name': '',
                         'bc_child_nric': '', 'bc_mother_nric': '', 'bc_father_nric': ''})
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KAMALA A/P RAMAN', 'recipient_nric': '000101-43-5610',
                         'status': 'Lulus', 'year': '2026', 'source_type': 'letter'})
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        codes = _codes(f['unresolved'])
        self.assertIn('birth_cert_unreadable', codes)
        self.assertNotIn('birth_cert_not_genuine', codes)     # the WRONG message for this case
        self.assertNotIn('document_not_genuine', codes)       # specific ticket already explains it

    def test_a_partly_read_certificate_is_not_unreadable(self):
        # The rule is DOCUMENT-level. A certificate that named the mother told us something, so a
        # blank child row is a row-level fact for the normal checks — never a re-upload demand.
        self._wizard(route='str', earner='mother')
        _parent_ic(self.app, 'KAMALA A/P RAMAN')
        _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                 fields={'bc_child_name': '', 'bc_mother_name': 'KAMALA A/P RAMAN'})
        _add_doc(self.app, 'str', student_verdict='ok',
                 fields={'recipient_name': 'KAMALA A/P RAMAN', 'status': 'Lulus', 'year': '2026'})
        self.assertNotIn('birth_cert_unreadable', _codes(_facts(self.app)['income']['unresolved']))

    def test_the_student_is_actually_asked(self):
        # The `_unreadable` suffix is what puts a code in STUDENT_DOC_REQUEST_CODES — i.e. what
        # turns the finding into an Action-Centre re-upload the form-locked student can act on.
        from apps.scholarship.resolution import STUDENT_DOC_REQUEST_CODES
        self.assertIn('birth_cert_unreadable', STUDENT_DOC_REQUEST_CODES)
        self.assertIn('guardianship_letter_unreadable', STUDENT_DOC_REQUEST_CODES)

    def test_guardian_letter_missing_is_gap(self):
        self._wizard(route='str', earner='guardian')
        _parent_ic(self.app, 'RAJA A/L KUMAR')
        _add_doc(self.app, 'str', name_match='found')           # no guardianship_letter
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('guardianship_letter_missing', _codes(f['unresolved']))


# ── Income — salary (non-STR) multi-earner route ─────────────────────────────

class TestIncomeSalary(_Base):
    def _wizard(self, members):
        self.profile.name = 'THENMOZHI A/P KUMARAN'   # patronymic → KUMARAN
        self.profile.save()
        self.app.income_route = 'salary'
        self.app.income_working_members = members
        self.app.save()

    def test_no_members_is_gap_undeclared(self):
        # Salary route with no member declared → no income info → red (see STR route).
        self._wizard([])
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_earner_undeclared', _codes(f['unresolved']))

    def test_father_ic_plus_payslip_is_verified(self):
        # IC present + patronymic match + payslip whose per-capita clears the B40 line
        # (RM2,000 / household 4 = RM500 < RM1,584) → verified.
        self._wizard(['father'])
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father', nric=IC_NO)
        _add_doc(self.app, 'salary_slip', student_verdict='ok', member='father',
                 fields={'name': 'KUMARAN A/L KANNIAH', 'nric': IC_NO, 'gross_income': 'RM2,000',
                         'period': _recent_period()})
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'verified')
        self.assertIn('relationship_confirmed', _codes(f['evidence']))
        self.assertIn('income_proof_present', _codes(f['evidence']))
        self.assertIn('income_per_capita_ok', _codes(f['evidence']))

    def test_sibling_only_with_payslip_is_verified(self):
        # The borrowed-payslip hole is closed: a brother's IC carries the SAME father's
        # name, so a lone working sibling is still machine-verifiable. EPF contribution
        # RM480 ≈ 24% of ~RM2,000 → per-capita RM500 < RM1,584 → verified.
        self._wizard(['brother'])
        _parent_ic(self.app, 'RAJESH A/L KUMARAN', member='brother', nric=IC_NO)
        _add_doc(self.app, 'epf', student_verdict='ok', member='brother',
                 fields={'name': 'RAJESH A/L KUMARAN', 'nric': IC_NO, 'monthly_contribution': 'RM480',
                         'statement_date': _recent_period()})
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'verified')
        self.assertIn('relationship_confirmed', _codes(f['evidence']))

    def test_sibling_patronymic_mismatch_is_review(self):
        self._wizard(['sister'])
        _parent_ic(self.app, 'PRIYA A/P STRANGER', member='sister', nric=IC_NO)
        _add_doc(self.app, 'salary_slip', student_verdict='ok', member='sister',
                 fields={'name': 'PRIYA A/P STRANGER', 'nric': IC_NO, 'gross_income': 'RM2,000',
                         'period': _recent_period()})
        f = _facts(self.app)['income']
        # Key document v1.3, lines 483-536: a brother's or sister's name link shows but scores 0, so the
        # mismatch costs nothing and the clean payslip route is 0 = Certain (was a blue review). The finding
        # itself still shows.
        self.assertEqual(f['status'], 'verified')
        self.assertIn('father_patronymic_mismatch', _codes(f['unresolved']))

    def test_ic_present_no_financial_is_recommend_interview(self):
        # Never blocks: IC present, relationship fine, but no payslip/EPF (informal).
        self._wizard(['father'])
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father', nric=IC_NO)
        f = _facts(self.app)['income']
        # Key document v1.3, lines 89-90 + 455-470: a required document missing (no payslip, EPF or support
        # document) counts as all its chips red = Can't verify (was Unsure).
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_unverified_needs_interview', _codes(f['unresolved']))

    def test_missing_ic_is_gap(self):
        self._wizard(['father'])
        _add_doc(self.app, 'salary_slip', student_verdict='ok', member='father')  # no IC
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('earner_ic_missing', _codes(f['unresolved']))

    def test_mother_member_needs_birth_cert_is_gap(self):
        self._wizard(['mother'])
        _parent_ic(self.app, 'KAMALA A/P RAMAN', member='mother')
        _add_doc(self.app, 'salary_slip', student_verdict='ok', member='mother')  # no BC
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('birth_cert_missing', _codes(f['unresolved']))

    def test_multi_member_missing_ic_aggregates_into_one_item(self):
        # Two members both missing an IC → ONE earner_ic_missing item listing both
        # (the resolution layer keys tickets by code — duplicates would collide).
        # After submit, where every earner counts. Before it the card follows one earner (owner, 2026-12-12).
        self._wizard(['father', 'brother'])
        for submitted_at, named in ((timezone.now(), {'father', 'brother'}), (None, {'father'})):
            with self.subTest(submitted=bool(submitted_at)):
                self.app.profile_completed_at = submitted_at
                self.app.save()
                f = _facts(self.app)['income']
                ic_items = [i for i in f['unresolved'] if i['code'] == 'earner_ic_missing']
                self.assertEqual(len(ic_items), 1)
                self.assertEqual(set(ic_items[0]['params']['members']), named)

    def test_unknown_patronymic_with_payslip_is_recommend_not_verified(self):
        # A Chinese-style name has no patronymic → relationship 'unknown' → can't assert
        # verified even with a payslip; a human places it.
        self.profile.name = 'TAN WEI MING'
        self.profile.save()
        self.app.income_route = 'salary'
        self.app.income_working_members = ['father']
        self.app.save()
        _parent_ic(self.app, 'TAN AH KOW', member='father', nric=IC_NO)
        _add_doc(self.app, 'salary_slip', student_verdict='ok', member='father',
                 fields={'name': 'TAN AH KOW', 'nric': IC_NO, 'gross_income': 'RM2,000',
                         'period': _recent_period()})
        f = _facts(self.app)['income']
        # Key document v1.3, lines 483-536: a father with no birth certificate is proved by the name link (one
        # tie, weight 2). A name with no patronymic proves nothing: the Relationship chip is red = 6 = Can't
        # verify, because he can upload a birth certificate instead (was Unsure).
        # Request #90 W1 (owner 2026-12-13): BEFORE submit nobody can judge a name with no father's name, so the
        # link is grey, costs nothing and does not stop her. AFTER submit it is red, as above.
        self.assertEqual(f['status'], 'verified')
        self.app.profile_completed_at = timezone.now()
        self.app.save()
        self.assertEqual(_facts(self.app)['income']['status'], 'gap')


# ── Pathway ──────────────────────────────────────────────────────────────────

class TestPathway(_Base):
    # An offer whose Name + IC match the applicant's profile.
    _OWN_OFFER = {'candidate_name': 'SHEELA MARY GRACE A/P S.XAVIER',
                  'candidate_nric': '030303-05-0132',
                  'institution': 'KOLEJ MATRIKULASI MELAKA',
                  'programme': 'PROGRAM MATRIKULASI'}

    def test_offer_with_no_declared_clash_is_verified(self):
        # The app declares only a pathway TYPE ('Matriculation'), no specific
        # college/programme to clash with → the offer settles the pathway directly.
        # No redundant "is this your pathway?" nag (the old always-ask is gone).
        _add_doc(self.app, 'offer_letter', student_verdict='ok', fields=self._OWN_OFFER)
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'verified')
        self.assertNotIn('pathway_confirm', _codes(f['unresolved']))
        self.assertIn('offer_programme', _codes(f['evidence']))

    def _undeclared(self):
        # A student who declared NOTHING about a pathway (the #127 all-blank case).
        self.app.chosen_pathway = ''
        self.app.intended_pathway = ''
        self.app.pre_u_track = ''
        self.app.chosen_programme = {}
        self.app.save()

    def _genuine_offer(self, **overrides):
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields=dict(self._OWN_OFFER, **overrides))
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'genuine', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        return d

    def test_undeclared_ambiguous_offer_directs_to_profile_and_is_probable(self):
        # Owner 2026-07-15 (#127): a genuine PISMP offer but NO declared pathway → not silently
        # Certain. PISMP names no aliran on the letter → ambiguous → send the student to the profile
        # to pick their course (pathway_undeclared), and the band sits at Probable ('review').
        self._undeclared()
        self._genuine_offer(programme='Ijazah Sarjana Muda Perguruan (PISMP)',
                            institution='IPG Kampus Temenggong Ibrahim')
        f = _facts(self.app)['pathway']
        # Lead ruling 2 (#90 P2b2): she must still confirm the course, so the Course chip is AMBER
        # (key document card-points-system.html, Pathway table, Course row: weight 2) = 2 points = Probable.
        self.assertEqual(f['status'], 'review')                       # Probable, NOT verified
        self.assertEqual(f['band'], 'probable')
        self.assertEqual(f['points'], 2)
        self.assertIn('pathway_undeclared', _codes(f['unresolved']))
        self.assertNotIn('pathway_confirm', _codes(f['unresolved']))

    def test_undeclared_resolvable_offer_asks_confirm_and_is_probable(self):
        # A pre-U (STPM) offer whose stream parses + NO declaration → the one-tap "is this where
        # you're going?" confirm (not the profile redirect); still Probable until confirmed.
        self._undeclared()
        self._genuine_offer(programme='Tingkatan Enam (Sains Sosial)', institution='SMK Contoh')
        f = _facts(self.app)['pathway']
        # Lead ruling 3 (#90 P2b2): Course chip AMBER until she confirms (key document Pathway table,
        # Course row: weight 2) = 2 points = Probable.
        self.assertEqual(f['status'], 'review')
        self.assertEqual(f['band'], 'probable')
        self.assertEqual(f['points'], 2)
        self.assertIn('pathway_confirm', _codes(f['unresolved']))
        self.assertNotIn('pathway_undeclared', _codes(f['unresolved']))

    def test_undeclared_but_fake_offer_not_asked(self):
        # A FAKE offer with no declaration is NOT asked "is this where you're going?" — it's already
        # flagged by genuineness; only a GENUINE official offer is a real pathway to confirm (#12/#109).
        self._undeclared()
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields=dict(self._OWN_OFFER, programme='Program Asasi UTM', institution='UTM SPACE'))
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'not_offer_letter', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        codes = _codes(_facts(self.app)['pathway']['unresolved'])
        self.assertNotIn('pathway_undeclared', codes)
        self.assertNotIn('pathway_confirm', codes)

    def test_offer_is_resolvable_pismp_vs_preu(self):
        from apps.scholarship.offer_pathway import offer_is_resolvable
        self.assertTrue(offer_is_resolvable('Tingkatan Enam (Sains Sosial)', 'SMK X'))
        self.assertFalse(offer_is_resolvable('Ijazah Sarjana Muda Perguruan (PISMP)', 'IPG Kampus Y'))

    def test_undeclared_suspect_offer_is_asked(self):
        # Owner 2026-07-18: a SUSPECT (scored, not fake) offer still gets a hearing — a suspect PISMP
        # offer with no declaration → the profile picker (pathway_undeclared), same as a genuine one.
        self._undeclared()
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields=dict(self._OWN_OFFER, programme='Ijazah Sarjana Muda Perguruan (PISMP)',
                                 institution='IPG Kampus Temenggong Ibrahim'))
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'suspect', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        self.assertIn('pathway_undeclared', _codes(_facts(self.app)['pathway']['unresolved']))

    def test_undeclared_unknown_offer_not_asked(self):
        # An UNSCORED offer (no authenticity → unknown) gets NO hearing — we don't ask which pathway
        # until the offer's genuineness is actually scored (owner 2026-07-18).
        self._undeclared()
        _add_doc(self.app, 'offer_letter', student_verdict='ok',
                 fields=dict(self._OWN_OFFER, programme='Tingkatan Enam (Sains Sosial)', institution='SMK X'))
        codes = _codes(_facts(self.app)['pathway']['unresolved'])
        self.assertNotIn('pathway_undeclared', codes)
        self.assertNotIn('pathway_confirm', codes)

    def test_university_declared_diploma_offer_is_not_a_switch(self):
        # Data 2026-07-18: the 'university' track + a university DIPLOMA offer is the normal case, not
        # a switch — diploma/degree/university/poly all collapse to the 'tertiary' family. No hearing.
        self.app.chosen_pathway = 'university'
        self.app.save()
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields=dict(self._OWN_OFFER, programme='DIPLOMA KEJURUTERAAN AWAM',
                                 institution='Universiti Teknologi Malaysia'))
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'genuine', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        codes = _codes(_facts(self.app)['pathway']['unresolved'])
        self.assertNotIn('pathway_type_switch', codes)
        self.assertNotIn('pathway_confirm', codes)

    def test_not_confirmed_type_switch_asks_switch_not_generic_confirm(self):
        # Owner 2026-07-18: a TYPE switch fires regardless of confirmed-state. Declared STPM, a genuine
        # Matriculation offer (different family), NOT yet confirmed → pathway_type_switch, and the
        # generic pathway_confirm is suppressed (if/elif → at most one).
        self.app.chosen_pathway = 'stpm'
        self.app.pre_u_institution = 'SMK X'
        self.app.save()
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields=dict(self._OWN_OFFER, programme='Program Matrikulasi',
                                 institution='Kolej Matrikulasi Melaka'))
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'genuine', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        codes = _codes(_facts(self.app)['pathway']['unresolved'])
        self.assertIn('pathway_type_switch', codes)
        self.assertNotIn('pathway_confirm', codes)

    def _offer(self, auth_status):
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok', fields=self._OWN_OFFER)
        d.vision_fields = dict(d.vision_fields,
                               authenticity={'status': auth_status, 'reason': 'x',
                                             'probability': 0.4, 'model_version': '1.1'})
        d.save(update_fields=['vision_fields'])
        return d

    def test_suspect_offer_is_probable_the_step_alone(self):
        # S6 (owner chip table 2026-11-02 + ruling 8): the Pathway chip is never counted red; the suspect step
        # (−1) alone → 'review' (🔵 Probable), never a block. Was 2026-07-08's −2 → Unsure.
        self._offer('suspect')
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'review')
        self.assertIn('document_not_genuine', _codes(f['unresolved']))

    def test_fake_offer_is_a_red_type_cant_verify(self):
        # Key doc v1.2, Pathway "Type red (not an official letter) 6 Can't verify". The 'offer_not_official'
        # caveat is still written (it says why); since P2b2 it is no longer an award CONFIDENT_DISQUALIFIER.
        self._offer('not_offer_letter')
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual((f['band'], f['points']), ('unverifiable', 6))
        self.assertIn('offer_not_official', _codes(f['unresolved']))

    def test_genuine_official_offer_still_verifies(self):
        self._offer('genuine')
        self.assertEqual(_facts(self.app)['pathway']['status'], 'verified')

    _WRONG_OFFER = {'candidate_name': 'SOMEONE ELSE BIN OTHER', 'candidate_nric': '000101-01-1234',
                    'institution': 'KOLEJ X', 'programme': 'DIPLOMA Y'}

    def test_fake_offer_wrong_person_is_fail_hash12(self):
        # The #12 worked example (owner-verified): a fake offer (p<0.35 → not_offer_letter, step −2)
        # whose Name + IC also mismatch (2 red chips) → −2 + −2 = −4 → floored 🔴 Fail.
        d = _add_doc(self.app, 'offer_letter', student_verdict='name_mismatch', fields=self._WRONG_OFFER)
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'not_offer_letter', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        self.assertEqual(_facts(self.app)['pathway']['status'], 'gap')

    def test_genuine_offer_wrong_person_is_cant_verify_two_red_chips(self):
        # A GENUINE wrong-person offer: key doc v1.2, Pathway "Name red + IC No red 6 Can't verify".
        # A LONE name/IC slip is 3 (Probable), see test_offer_lone_*.
        d = _add_doc(self.app, 'offer_letter', student_verdict='name_mismatch', fields=self._WRONG_OFFER)
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'genuine', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual((f['band'], f['points']), ('unverifiable', 6))
        self.assertIn('offer_name_mismatch', _codes(f['unresolved']))


    def test_offer_missing_ic_field_is_a_yellow_chip_not_a_band_step(self):
        # S6 (owner chip table 2026-11-02): an IC the offer does not show ('unreadable') is a YELLOW
        # chip — many universities print none (decisions.md 2026-11-01 rule 4) — so it is not counted:
        # a genuine offer with a blank IC reads Certain. Was 2026-07-07's red chip → Probable.
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields=dict(self._OWN_OFFER, candidate_nric=''))
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'genuine', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        self.assertEqual(_facts(self.app)['pathway']['status'], 'verified')

    def test_offer_missing_ic_plus_pathway_mismatch_plus_suspect_is_unsure_hash64(self):
        # The #64 worked example. Key doc v1.2, Pathway: Type amber (suspect) 2 + IC No amber (unreadable;
        # lead ruling v1.2: an unreadable offer IC No stays amber) 1 + Course amber (place clash) 2 = 5,
        # Unsure, plus the pathway_confirm query.
        self.app.chosen_pathway = 'asasi'          # same family as the Foundation offer (within-type clash)
        self.app.pre_u_institution = 'SMK Mentakab'; self.app.save()
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields=dict(self._OWN_OFFER, candidate_nric='',
                                 institution='i-CATS UNIVERSITY COLLEGE', programme='FOUNDATION IN MANAGEMENT'))
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'suspect', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'recommend')
        self.assertEqual((f['band'], f['points']), ('unsure', 5))
        self.assertIn('pathway_confirm', _codes(f['unresolved']))

    def test_offer_matching_declared_is_verified_no_nag(self):
        # Declared institution matches the offer (naming quirk) → verified, no query.
        self.app.pre_u_institution = 'KM Melaka'
        self.app.save()
        _add_doc(self.app, 'offer_letter', student_verdict='ok', fields=self._OWN_OFFER)
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'verified')
        self.assertNotIn('pathway_confirm', _codes(f['unresolved']))

    def test_offer_clashing_with_declared_asks_to_confirm(self):
        # Declared the SAME pathway type (STPM) but a genuinely different SCHOOL → the offer clashes on
        # institution (a within-family Case-3 clash) → the student confirms which is final, so 'review'.
        self.app.chosen_pathway = 'stpm'           # same family as the Tingkatan Enam offer
        self.app.pre_u_institution = 'SMK Mentakab'
        self.app.save()
        clash = dict(self._OWN_OFFER, institution='SMK Temerloh', programme='Tingkatan Enam')
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok', fields=clash)
        d.vision_fields = dict(d.vision_fields, authenticity={'status': 'genuine', 'reason': 'x'})
        d.save(update_fields=['vision_fields'])
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'review')
        self.assertIn('pathway_confirm', _codes(f['unresolved']))

    def test_confirmed_offer_is_verified(self):
        _add_doc(self.app, 'offer_letter', student_verdict='ok', fields=self._OWN_OFFER)
        self.app.pathway_confirmed_at = timezone.now()
        self.app.save()
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'verified')
        self.assertIn('pathway_confirmed', _codes(f['evidence']))
        self.assertEqual(f['unresolved'], [])

    def test_offer_lone_name_mismatch_is_probable(self):
        # Owner 2026-07-07 red-chip ladder: a LONE Name mismatch on a genuine-scoring offer (IC
        # matches) is 1 red chip → −1 → 'review' (🔵 Probable), not the old fixed 'recommend'.
        _add_doc(self.app, 'offer_letter', student_verdict='name_mismatch',
                 fields={'candidate_name': 'SOMEONE ELSE', 'candidate_nric': '030303-05-0132'})
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'review')
        self.assertIn('offer_name_mismatch', _codes(f['unresolved']))

    def test_offer_lone_ic_mismatch_is_probable(self):
        # A LONE IC mismatch (name matches) is likewise 1 red chip → −1 → 'review' (🔵 Probable).
        _add_doc(self.app, 'offer_letter', student_verdict='ok',
                 fields={'candidate_name': 'SHEELA MARY GRACE A/P S.XAVIER',
                         'candidate_nric': '999999-99-9999'})
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'review')
        self.assertIn('offer_name_mismatch', _codes(f['unresolved']))

    def test_offer_notice_without_identity_is_no_identity_unsure(self):
        # A general UTM NOTICE whose body read fine (issuer/institution/programme present) but carries NO
        # candidate name or IC. Key doc v1.2 ("What changes": an unreadable offer Name is red; lead ruling:
        # an unreadable offer IC No stays amber): Name red 3 + IC No amber 1 = 4, Unsure. The officer is
        # still told "no identity on it" (offer_no_identity), never "ask for a clearer copy".
        _add_doc(self.app, 'offer_letter', student_verdict='ok',
                 fields={'candidate_name': '', 'candidate_nric': '',
                         'institution': 'Universiti Teknologi Malaysia',
                         'programme': 'Program Asasi dan Diploma UTM'})
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'recommend')
        self.assertEqual((f['band'], f['points']), ('unsure', 4))
        self.assertIn('offer_no_identity', _codes(f['unresolved']))
        self.assertNotIn('offer_unreadable', _codes(f['unresolved']))

    def test_offer_blank_everything_is_unreadable(self):
        # Genuinely nothing read (no identity AND no body) → still 'could not be read'.
        _add_doc(self.app, 'offer_letter', student_verdict='ok',
                 fields={'candidate_name': '', 'candidate_nric': '',
                         'institution': '', 'programme': ''})
        f = _facts(self.app)['pathway']
        self.assertIn('offer_unreadable', _codes(f['unresolved']))
        self.assertNotIn('offer_no_identity', _codes(f['unresolved']))

    def test_confirm_pathway_writes_chosen_programme_then_verified(self):
        from apps.scholarship import services
        _add_doc(self.app, 'offer_letter', student_verdict='ok', fields=self._OWN_OFFER)
        self.assertTrue(services.confirm_pathway(self.app))
        self.app.refresh_from_db()
        self.assertIsNotNone(self.app.pathway_confirmed_at)
        # A shouty offer programme ("PROGRAM MATRIKULASI") is re-cased to Title Case so it never
        # reaches the sponsor pool shouting; the institution is written as-is (its own canon path).
        self.assertEqual(self.app.chosen_programme.get('course_name'), 'Program Matrikulasi')
        self.assertEqual(self.app.chosen_programme.get('institution'), 'KOLEJ MATRIKULASI MELAKA')
        self.assertEqual(self.app.chosen_programme.get('source'), 'offer_letter_confirmed')
        # The verdict now reads verified.
        self.assertEqual(_facts(self.app)['pathway']['status'], 'verified')

    def test_confirm_pathway_no_offer_is_noop(self):
        from apps.scholarship import services
        self.assertFalse(services.confirm_pathway(self.app))
        self.app.refresh_from_db()
        self.assertIsNone(self.app.pathway_confirmed_at)

    def test_no_offer_is_gap_offer_required(self):
        # Offer letter is compulsory — no offer → red (can't verify / blocked); the
        # declared pathway rides along as context.
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('offer_letter_missing', _codes(f['unresolved']))
        self.assertIn('pathway_declared', _codes(f['evidence']))

    def test_no_offer_undeclared_is_gap(self):
        self.app.chosen_pathway = ''
        self.app.intended_pathway = ''
        self.app.save()
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('offer_letter_missing', _codes(f['unresolved']))


# ── Integration: the Sheela case ──────────────────────────────────────────────

class TestSheelaIntegration(_Base):
    def test_full_verdict_shape(self):
        # IC: NRIC matches, name truncated by OCR (line-2 patronymic dropped).
        _add_ic(self.app, nric=self.profile.nric, name='SHEELA MARY GRACE A/P',
                address='TB 456 JALAN CONTOH 4, 76460 ALOR GAJAH, MELAKA')
        _add_doc(self.app, 'results_slip', student_verdict='ok', name_match='found')
        _add_doc(self.app, 'offer_letter', student_verdict='ok',
                 fields={'candidate_name': 'SHEELA MARY GRACE A/P S.XAVIER',
                         'candidate_nric': '030303-05-0132',
                         'institution': 'KOLEJ MATRIKULASI MELAKA',
                         'programme': 'PROGRAM MATRIKULASI'})
        _add_doc(self.app, 'epf', student_verdict='ok')
        _add_doc(self.app, 'water_bill', student_verdict='name_mismatch')
        _add_doc(self.app, 'electricity_bill', student_verdict='name_mismatch')
        # Claims STR but never uploaded the letter.
        self.profile.receives_str = True
        self.profile.save()

        facts = _facts(self.app)
        # Identity: verified, name truncation resolved, no unresolved.
        self.assertEqual(facts['identity']['status'], 'verified')
        self.assertEqual(facts['identity']['unresolved'], [])
        self.assertIn('name_resolved_truncation', _codes(facts['identity']['evidence']))
        # Academic: key doc v1.2, "Results red (no grade on the slip can be read) 6 Can't verify":
        # Results red 6 + Subjects amber 1 = 7 (this slip's read carries no grades).
        self.assertEqual(facts['academic']['status'], 'gap')
        self.assertEqual(facts['academic']['band'], 'unverifiable')
        # Income: gap (red) — she hasn't walked the income wizard yet (no income_earner),
        # so there's no income information to check at all (consistent with a missing
        # IC / slip / offer: nothing provided → can't verify).
        self.assertEqual(facts['income']['status'], 'gap')
        self.assertIn('income_earner_undeclared', _codes(facts['income']['unresolved']))
        # Pathway: verified — the offer's identity matches and it doesn't clash with
        # any specific declared college/programme (she declared only a pathway type),
        # so the offer settles the pathway with no redundant confirmation nag.
        self.assertEqual(facts['pathway']['status'], 'verified')
        self.assertNotIn('pathway_confirm', _codes(facts['pathway']['unresolved']))

    def test_order_is_fixed(self):
        self.assertEqual([f['fact'] for f in build_verdict(self.app)],
                         ['identity', 'academic', 'pathway', 'income'])


# ── Income — per-member document CLUSTER (Check-1 cluster-aware coach) ────────

class TestIncomeCluster(TestCase):
    """Income is a cluster per person (member IC + their salary slip / EPF). One
    cluster coach is anchored on the member's IC; the proofs are cross-checked against
    it. Real ORM — the cluster reads the application's documents."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='cl', name='B40', year=2026)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'cluster-{self.id()}', name='THENMOZHI A/P KUMARAN',
            nric='030303-05-0132')
        self.app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            income_route='salary', income_working_members=['father'])

    def _slip(self, member, name, nric='', amount='RM2000'):
        return _add_doc(self.app, 'salary_slip', student_verdict='ok', member=member,
                        fields={'name': name, 'nric': nric, 'gross_income': amount, 'period': 'March 2026'})

    def test_proof_check_matches_member_ic(self):
        from apps.scholarship.income_engine import student_income_proof_check
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father', nric='000101-01-1111')
        slip = self._slip('father', 'KUMARAN A/L KANNIAH', nric='000101-01-1111')
        chk = student_income_proof_check(slip)
        self.assertEqual(chk['name_status'], 'match')
        self.assertEqual(chk['nric_status'], 'match')
        # Salary slip data points: gross amount + period.
        self.assertIn({'key': 'amount', 'value': 'RM2000'}, chk['points'])
        self.assertTrue(chk['ic_present'])

    def test_proof_no_member_ic_yet(self):
        from apps.scholarship.income_engine import student_income_proof_check
        from apps.scholarship.help_engine import verdict_for_document
        slip = self._slip('father', 'KUMARAN A/L KANNIAH')        # no IC for father
        chk = student_income_proof_check(slip)
        self.assertFalse(chk['ic_present'])
        # The proof's coach nudges to add the member's IC (cluster anchor missing).
        self.assertEqual(verdict_for_document(slip), 'income_ic_needed')

    def test_cluster_consistent_is_silent(self):
        from apps.scholarship.income_engine import income_cluster_advice
        ic = _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father')
        self._slip('father', 'KUMARAN A/L KANNIAH')
        self.assertEqual(income_cluster_advice(self.app, 'father'), '')
        from apps.scholarship.help_engine import verdict_for_document
        self.assertEqual(verdict_for_document(ic), '')           # IC anchors, nothing to say

    def test_cluster_relationship_mismatch(self):
        from apps.scholarship.income_engine import income_cluster_advice
        _parent_ic(self.app, 'RAJU A/L STRANGER', member='father')   # not the student's father
        self.assertEqual(income_cluster_advice(self.app, 'father'), 'income_relationship_mismatch')

    def test_cluster_person_mismatch_proof_vs_ic(self):
        from apps.scholarship.income_engine import income_cluster_advice
        from apps.scholarship.help_engine import verdict_for_document
        ic = _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father', nric='000101-01-1111')
        self._slip('father', 'SOMEONE ELSE BIN OTHER', nric='000101-02-2222')
        self.assertEqual(income_cluster_advice(self.app, 'father'), 'income_proof_person_mismatch')
        # The single cluster coach is anchored on the IC and speaks the coherence verdict.
        self.assertEqual(verdict_for_document(ic), 'income_proof_person_mismatch')

    def test_proof_coach_silent_when_ic_present(self):
        # No second Gopal: when the member's IC anchors the cluster, the proof stays quiet.
        from apps.scholarship.help_engine import verdict_for_document
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father')
        slip = self._slip('father', 'KUMARAN A/L KANNIAH')
        self.assertEqual(verdict_for_document(slip), '')

    def test_cluster_nudges_add_ic_when_proof_but_no_ic(self):
        # The single cluster coach now speaks even before the IC: a payslip with no IC for
        # that member → "add the IC" (this nudge moved off the payslip row into the cluster).
        from apps.scholarship.income_engine import income_cluster_advice
        self._slip('father', 'KUMARAN A/L KANNIAH')        # proof, no father IC
        self.assertEqual(income_cluster_advice(self.app, 'father'), 'income_ic_needed')

    def test_cluster_silent_when_nothing_uploaded(self):
        from apps.scholarship.income_engine import income_cluster_advice
        self.assertEqual(income_cluster_advice(self.app, 'father'), '')

    def test_cluster_nudges_salary_slip_when_ic_in_but_no_slip(self):
        # Salary route: IC matches but the salary slip (the income proof) isn't up → nudge it
        # as the next step (was silent for a father, who needs no relationship doc).
        from apps.scholarship.income_engine import income_cluster_advice
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father')
        self.assertEqual(income_cluster_advice(self.app, 'father'), 'income_proof_needed')

    def test_cluster_salary_slip_comes_before_the_birth_certificate(self):
        # Mother on the salary route: IC matches; with neither the salary slip nor the BC up,
        # the SALARY SLIP is nudged first (the income proof), not the birth certificate.
        from apps.scholarship.income_engine import income_cluster_advice
        self.app.income_working_members = ['mother']
        self.app.save()
        _parent_ic(self.app, 'KAMALA A/P RAMAN', member='mother', nric='030303-01-2222')
        self.assertEqual(income_cluster_advice(self.app, 'mother'), 'income_proof_needed')


class TestIncomeClusterStr(TestCase):
    """STR route: income proofs are UNTAGGED (single earner = income_earner). The same
    cluster checks must verify them against the untagged earner IC, never the student —
    otherwise the STR salary slip shows the wrong 'edit your profile name' coach."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='cs', name='B40', year=2026)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'clusterstr-{self.id()}', name='THENMOZHI A/P KUMARAN',
            nric='030303-05-0132')
        self.app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            income_route='str', income_earner='father')

    def test_str_proof_checks_against_untagged_earner_ic(self):
        from apps.scholarship.income_engine import student_income_proof_check
        from apps.scholarship.help_engine import verdict_for_document
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='', nric='000101-01-1111')  # untagged
        slip = _add_doc(self.app, 'salary_slip', student_verdict='ok', member='',       # untagged
                        fields={'name': 'KUMARAN A/L KANNIAH', 'nric': '000101-01-1111',
                                'gross_income': 'RM2000', 'period': 'May 2026'})
        chk = student_income_proof_check(slip)
        self.assertIsNotNone(chk)                       # NOT None for an STR-route slip
        self.assertEqual(chk['member'], 'father')       # resolved from income_earner
        self.assertEqual(chk['name_status'], 'match')
        self.assertTrue(chk['ic_present'])
        # The coach is anchored on the earner IC, so the slip itself stays quiet (NOT the
        # generic student-name "edit your profile" message).
        self.assertEqual(verdict_for_document(slip), '')

    def test_str_proof_person_mismatch_voiced_on_ic(self):
        from apps.scholarship.income_engine import income_cluster_advice
        from apps.scholarship.help_engine import verdict_for_document
        ic = _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='', nric='000101-01-1111')
        _add_doc(self.app, 'salary_slip', student_verdict='ok', member='',
                 fields={'name': 'SUMATHI A/P RENGASAMY', 'nric': '000101-02-5330',
                         'gross_income': 'RM9900', 'period': 'May 2026'})
        self.assertEqual(income_cluster_advice(self.app, 'father'), 'income_proof_person_mismatch')
        self.assertEqual(verdict_for_document(ic), 'income_proof_person_mismatch')

    def test_str_proof_no_ic_yet_nudges(self):
        from apps.scholarship.help_engine import verdict_for_document
        slip = _add_doc(self.app, 'salary_slip', student_verdict='ok', member='',
                        fields={'name': 'KUMARAN A/L KANNIAH'})
        self.assertEqual(verdict_for_document(slip), 'income_ic_needed')

    def _str(self, *, year='2026', status='diluluskan'):
        return _add_doc(self.app, 'str', student_verdict='ok', member='',
                        fields={'recipient_name': 'KUMARAN A/L KANNIAH',
                                'recipient_nric': '000101-01-1111',
                                'status': status, 'year': year, 'amount': 'RM500'})

    def test_str_stale_voiced_in_cluster_without_ic(self):
        # STR currency now lives in the single cluster voice — even before the IC arrives.
        from apps.scholarship.income_engine import income_cluster_advice
        self._str(year='2024')                                  # older than cohort 2026 → stale
        self.assertEqual(income_cluster_advice(self.app, 'father'), 'str_not_current')

    def test_str_stale_voiced_in_cluster_with_ic(self):
        from apps.scholarship.income_engine import income_cluster_advice
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='', nric='000101-01-1111')
        self._str(year='2024')
        self.assertEqual(income_cluster_advice(self.app, 'father'), 'str_not_current')

    def test_str_current_cluster_is_silent(self):
        # Father needs NO relationship doc (patronymic) — once the IC matches the STR, silent.
        from apps.scholarship.income_engine import income_cluster_advice
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='', nric='000101-01-1111')
        self._str(year='2026')
        self.assertEqual(income_cluster_advice(self.app, 'father'), '')

    def test_ic_proof_match_surfaced_for_student(self):
        # The earner IC now reports whether it MATCHES the income proof (the STR) — the
        # student-facing "Matches the STR document" check.
        from apps.scholarship.income_engine import student_income_ic_check
        ic = _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='', nric='000101-01-1111')
        self._str(year='2026')                              # recipient KUMARAN, nric 000101-01-1111
        chk = student_income_ic_check(ic)
        self.assertEqual(chk['proof_kind'], 'str')
        self.assertEqual(chk['proof_name_status'], 'match')
        self.assertEqual(chk['proof_nric_status'], 'match')

    def test_mother_rel_doc_needed_when_ic_in_but_no_bc(self):
        # Mother earner: IC in + matches the STR, but the birth certificate (the link to the
        # student) is still missing → Gopal nudges for it (the last required step).
        from apps.scholarship.income_engine import income_cluster_advice
        self.app.income_earner = 'mother'
        self.app.save()
        _parent_ic(self.app, 'KAMALA A/P RAMAN', member='', nric='030303-01-2222')
        _add_doc(self.app, 'str', student_verdict='ok', member='',
                 fields={'recipient_name': 'KAMALA A/P RAMAN', 'recipient_nric': '030303-01-2222',
                         'status': 'diluluskan', 'year': '2026', 'amount': 'RM500'})
        self.assertEqual(income_cluster_advice(self.app, 'mother'), 'income_rel_doc_needed')

    def test_mother_silent_once_bc_uploaded(self):
        from apps.scholarship.income_engine import income_cluster_advice
        self.app.income_earner = 'mother'
        self.app.save()
        _parent_ic(self.app, 'KAMALA A/P RAMAN', member='', nric='030303-01-2222')
        _add_doc(self.app, 'str', student_verdict='ok', member='',
                 fields={'recipient_name': 'KAMALA A/P RAMAN', 'recipient_nric': '030303-01-2222',
                         'status': 'diluluskan', 'year': '2026'})
        _add_doc(self.app, 'birth_certificate', student_verdict='ok', member='',
                 fields={'bc_child_name': 'THENMOZHI A/P KUMARAN', 'bc_mother_name': 'KAMALA A/P RAMAN'})
        self.assertEqual(income_cluster_advice(self.app, 'mother'), '')

    def test_mother_rel_doc_unreadable_when_bc_uploaded_but_unread(self):
        # BC processed but no names read (unclear, or an IC sent as a birth cert): not a name
        # CLASH and not MISSING, so Gopal must still speak (was silent before). The BC is a
        # field-extraction doc, so its "processed" stamp is vision_fields_run_at, NOT
        # vision_run_at (which only the IC path sets) — mirror that exactly here.
        from apps.scholarship.income_engine import income_cluster_advice
        self.app.income_earner = 'mother'
        self.app.save()
        _parent_ic(self.app, 'KAMALA A/P RAMAN', member='', nric='030303-01-2222')
        _add_doc(self.app, 'str', student_verdict='ok', member='',
                 fields={'recipient_name': 'KAMALA A/P RAMAN', 'recipient_nric': '030303-01-2222',
                         'status': 'diluluskan', 'year': '2026'})
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='unreadable', member='',
                      fields={'bc_child_name': '', 'bc_mother_name': ''})
        bc.vision_run_at = None                      # a birth cert NEVER gets the IC-path stamp
        bc.vision_fields_run_at = timezone.now()     # field extraction ran (and read nothing)
        bc.save(update_fields=['vision_run_at', 'vision_fields_run_at'])
        self.assertEqual(income_cluster_advice(self.app, 'mother'),
                         'income_rel_doc_unreadable')


class TestIncomePerCapita(TestCase):
    """Salary route I4: sum the earners' pay from the documents → per-capita vs the cohort
    ceiling. Green only when it clears the B40 line AND the cluster adds up; above the line
    (or uncomputable) → recommend + interview, never blocked."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='pc', name='B40', year=2026,
                                                      per_capita_ceiling=1584)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'percap-{self.id()}', name='THENMOZHI A/P KUMARAN',
            nric='030303-05-0132', household_size=4)
        self.app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            income_route='salary', income_working_members=['father'])

    def _father(self, gross=None, epf_contrib=None):
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father', nric=IC_NO)
        if gross is not None:
            _add_doc(self.app, 'salary_slip', student_verdict='ok', member='father',
                     fields={'name': 'KUMARAN A/L KANNIAH', 'nric': IC_NO, 'gross_income': gross,
                             'period': _recent_period()})
        if epf_contrib is not None:
            _add_doc(self.app, 'epf', student_verdict='ok', member='father',
                     fields={'name': 'KUMARAN A/L KANNIAH', 'nric': IC_NO, 'monthly_contribution': epf_contrib,
                             'statement_date': _recent_period()})

    def test_below_ceiling_is_verified(self):
        self._father(gross='RM2,000')      # 2000 / 4 = 500 < 1584
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'verified')
        self.assertIn('income_per_capita_ok', _codes(f['evidence']))

    def test_above_ceiling_is_gap_red(self):
        # V5 (#10): over-the-line = RED on both routes (spec §8 rule 1) — the salary route now
        # bands the same household economics the same colour as the STR fall-through. Advisory
        # only; the officer still places the final verdict.
        self.profile.household_size = 2
        self.profile.save()
        self._father(gross='RM9,900.04')   # 9900 / 2 = 4950 >= 1584
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_above_b40_line', _codes(f['unresolved']))

    def test_epf_contribution_estimates_salary(self):
        # EPF monthly contribution RM480 ≈ 24% of salary → ~RM2000 → per-capita 500 < 1584.
        self._father(epf_contrib='RM480')
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'verified')

    def test_unreadable_amount_falls_to_interview(self):
        self._father(gross='see attached')   # no parseable figure
        f = _facts(self.app)['income']
        # Key document v1.3, line 477: Within limit is red when an amount the sum needs cannot be read =
        # 6 = Can't verify (was Unsure).
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_unverified_needs_interview', _codes(f['unresolved']))


class TestIncomeDeclared(TestCase):
    """Phase 2A — a working member DECLARES an informal wage (no payslip). Accepted on a
    valid STR (the means-test) or a supporting doc → feeds per-capita; otherwise the income
    fact is Unsure (recommend) with a firm 'proof required' item + an Action-Centre request."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='dc', name='B40', year=2026,
                                                      per_capita_ceiling=1584)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'decl-{self.id()}', name='THENMOZHI A/P KUMARAN',
            nric='030303-05-0132', household_size=4)
        self.app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            income_route='salary', income_working_members=['father'],
            income_declared={'father': 1500})
        # A confirmed father earner (IC + patronymic) so the cluster otherwise adds up.
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father', nric=IC_NO)

    def _str(self):   # a valid (approved, dateless → unconfirmed) STR document
        _add_doc(self.app, 'str', fields={'recipient_name': 'KUMARAN A/L KANNIAH', 'recipient_nric': IC_NO,
                                          'status': 'Lulus', 'source_type': ''})

    def test_unproven_declared_is_recommend_with_evidence_ask(self):
        f = _facts(self.app)['income']
        # Key document v1.3, lines 89-90 + 455-470 (Route 3): the informal route needs a support document;
        # with none, its chips count as all red = 6 or more = Can't verify (was Unsure).
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_declared_needs_evidence', _codes(f['unresolved']))

    def test_valid_str_accepts_declared_into_per_capita(self):
        self._str()                              # 1500 / 4 = 375 < 1584
        f = _facts(self.app)['income']
        # Owner ruling i1 (#374, 12 Dec; key document v1.3, line 470): "A route that does not need it (for
        # example a clean STR) can still be Certain." The STR settles the card, so no line speaks of the
        # declared amount (was Probable with income_declared_probable).
        self.assertEqual(f['status'], 'verified')
        self.assertNotIn('income_declared_probable', _codes(f['unresolved']) + _codes(f['evidence']))

    def test_support_doc_accepts_declared_when_no_str(self):
        # V1 (#2): a support doc backs the declared income only when it READ (student_verdict='ok').
        _add_doc(self.app, 'income_support_doc', member='father',      # an approved letter (2A, #374)
                 student_verdict='ok', fields={'name': 'KUMARAN A/L KANNIAH', 'nric': IC_NO, 'amount': 'RM1,200',
                         **APPROVED_INFORMAL_FIELDS})
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'review')  # #374: a declared amount is never Certain (was verified)
        self.assertIn('income_declared_accepted_evidenced', _codes(f['evidence']))

    def test_blank_support_doc_does_not_accept_declared(self):
        # V1 (#2): a blank support doc (student_verdict='wrong_doc') leaves the declared income
        # UNPROVEN — the income fact must not read 'verified' off an unread image.
        _add_doc(self.app, 'income_support_doc', member='father',
                 student_verdict='wrong_doc', fields={})
        f = _facts(self.app)['income']
        self.assertNotIn('income_declared_accepted_evidenced', _codes(f['evidence']))

    def _declare_over_the_line(self):
        self.profile.household_size = 1
        self.profile.save()
        self.app.income_declared = {'father': 5000}   # 5000 / 1 = 5000 >= 1584
        self.app.save()

    def test_an_approved_str_wins_over_a_declared_wage_over_the_line(self):
        # Owner ruling q2a (key document v1.3, line 434): "An approved STR for this year is the government's
        # own means test, so Status and Year answer the limit question." Was gap with income_above_b40_line.
        self._declare_over_the_line()
        self._str()
        f = _facts(self.app)['income']
        self.assertEqual(f['status'], 'verified')
        self.assertNotIn('income_above_b40_line', _codes(f['unresolved']))

    def test_declared_over_line_with_no_str_is_red(self):
        # No STR: the typed wage alone is over the line (key document v1.3, line 93: the rule is checked on
        # what the document shows, "not only on what the student typed"). The line names the typed figure.
        self._declare_over_the_line()
        f = _facts(self.app)['income']
        self.assertEqual((f['status'], f['band']), ('gap', 'ruleNotMet'))
        over = [i for i in f['unresolved'] if i['code'] == 'income_above_b40_line']
        self.assertEqual([i['params'] for i in over], [{'amount': 5000, 'ceiling': 1584}])

    def test_a_declared_wage_under_the_line_never_helps_with_no_paper(self):
        # The other half: with no support document the typed RM1,500 stays unread, so Within limit is red.
        f = _facts(self.app)['income']
        self.assertEqual((f['status'], f['band']), ('gap', 'unverifiable'))
        self.assertNotIn('income_above_b40_line', _codes(f['unresolved']))


class TestSalaryRouteStrSettle(TestCase):
    """P3 (str-proof-spec.md §8): a valid, non-breached STR settles B40 on the SALARY route too — the
    STR is the household's own means-test, so a family pushed onto the salary route (a working member
    alongside the STR) is no longer falsely 'unsure' when the salary headroom can't compute. #45
    (current STR → Certain), #63 (unconfirmed STR → Probable). Invalid / stranger / unrelated STRs
    still fall through to the salary assessment (V5 preserved)."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='p3', name='B40', year=2026,
                                                      per_capita_ceiling=1584)

    def _app(self, *, name='THENMOZHI A/P KUMARAN', **kw):
        profile = make_student(
            supabase_user_id=f'p3-{self.id()}', name=name, nric='030303-05-0132', household_size=4)
        return make_application(
            'shortlisted', cohort=self.cohort, student=profile, **kw)

    def test_current_str_recipient_confirmed_settles_green(self):
        # #45: the father IS the STR recipient (current STR) but drives e-hailing with no payslip;
        # the salary headroom can't compute → pre-P3 this fell to 'unsure'. Now Certain (green).
        app = self._app(name='DEEPIKA A/P MAHENDRAN', income_route='salary', income_earner='mother',
                        income_working_members=['father', 'mother'])
        _parent_ic(app, 'MAHENDRAN A/L RAMASAMY', member='father',   # patronymic → father confirmed
                   nric=IC_NO)
        _parent_ic(app, 'SAROJA A/P KANDIAH', member='mother', nric=IC_NO_MOTHER)
        _add_doc(app, 'birth_certificate', student_verdict='ok',
                 fields={'bc_child_name': 'DEEPIKA A/P MAHENDRAN',
                         'bc_mother_name': 'SAROJA A/P KANDIAH'})
        _add_doc(app, 'str', student_verdict='ok', member='father',
                 fields={'recipient_name': 'MAHENDRAN A/L RAMASAMY', 'recipient_nric': IC_NO,
                         'status': 'Lulus', 'year': '2026'})
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'verified')
        self.assertIn('str_verified', _codes(f['evidence']))

    def test_unconfirmed_str_recipient_confirmed_is_probable_blue(self):
        # #63: mother's Lulus STR with no date (unconfirmed) whose recipient is the confirmed mother →
        # Probable (blue), not a false 'unsure'.
        app = self._app(name='KEERTHANA A/P MURALI', income_route='salary',
                        income_working_members=['mother'])
        _parent_ic(app, 'SUSEELA A/P ARUMUGAM', member='mother', nric=IC_NO_MOTHER)
        _add_doc(app, 'birth_certificate', student_verdict='ok',
                 fields={'bc_child_name': 'KEERTHANA A/P MURALI', 'bc_mother_name': 'SUSEELA A/P ARUMUGAM'})
        _add_doc(app, 'str', student_verdict='ok', member='mother',
                 fields={'recipient_name': 'SUSEELA A/P ARUMUGAM', 'recipient_nric': IC_NO_MOTHER, 'status': 'Lulus'})   # no year → unconfirmed
        f = _facts(app)['income']
        # Key document v1.3, line 540 (STR Year amber, no year printed, 1 point) = Certain; the old test
        # called it Probable. The year still shows as open below.
        self.assertEqual(f['status'], 'verified')
        self.assertIn('str_verified', _codes(f['evidence']))
        self.assertIn('str_not_current', _codes(f['unresolved']))

    def test_stranger_str_does_not_settle(self):
        # Fraud guard: an approved current STR whose recipient matches NO household member's IC proves
        # nothing about this family → falls through to the salary assessment (not greened).
        app = self._app(name='DEEPIKA A/P MAHENDRAN', income_route='salary',
                        income_working_members=['father'])
        _parent_ic(app, 'MAHENDRAN A/L RAMASAMY', member='father')
        _add_doc(app, 'str', student_verdict='ok', member='father',
                 fields={'recipient_name': 'SOMEONE ELSE BINTI NOBODY', 'status': 'Lulus', 'year': '2026'})
        f = _facts(app)['income']
        self.assertNotEqual(f['status'], 'verified')
        self.assertNotIn('str_verified', _codes(f['evidence']))

    def test_wrong_type_str_still_falls_through(self):
        # V5 preserved: a non-STR in the STR slot (wrong_type) never settles B40 on the salary route.
        app = self._app(name='DEEPIKA A/P MAHENDRAN', income_route='salary',
                        income_working_members=['father'])
        _parent_ic(app, 'MAHENDRAN A/L RAMASAMY', member='father')
        _add_doc(app, 'str', student_verdict='ok', member='father',
                 fields={'recipient_name': 'MAHENDRAN A/L RAMASAMY', 'status': 'approved',
                         'source_type': 'unknown'})
        f = _facts(app)['income']
        self.assertNotEqual(f['status'], 'verified')

    def test_current_str_recipient_unrelated_does_not_green(self):
        # Recipient matches a member's IC, but that member's relationship to the student isn't
        # confirmed (a mononym / non-patronymic name, no BC link) → the STR alone doesn't settle B40.
        app = self._app(name='AH HOCK', income_route='salary', income_working_members=['father'])
        _parent_ic(app, 'TAN AH KOW', member='father')       # no patronymic link to the student
        _add_doc(app, 'str', student_verdict='ok', member='father',
                 fields={'recipient_name': 'TAN AH KOW', 'status': 'Lulus', 'year': '2026'})
        f = _facts(app)['income']
        self.assertNotEqual(f['status'], 'verified')
        self.assertNotIn('str_verified', _codes(f['evidence']))

    def test_45_str_names_father_but_prints_mother_nric_settles(self):
        # #45 EXACT (owner 2026-07-07): a genuine Lulus STR letter NAMES the father but prints the
        # MOTHER's IC number (a household benefit covering both spouses). Exhaustive household match
        # hits the father by NAME (and the mother by NRIC) → a genuine household STR → settles B40
        # GREEN, route-/tag-agnostic (declared earner 'mother', STR mistagged 'mother', route salary).
        app = self._app(name='DEEPIKA A/P MAHENDRAN', income_route='salary', income_earner='mother',
                        income_working_members=['father', 'mother'])
        _parent_ic(app, 'MAHENDRAN A/L RAMASAMY', member='father', nric='030303-10-5289')
        _parent_ic(app, 'SAROJA A/P KANDIAH', member='mother', nric='000101-43-5234')
        _add_doc(app, 'birth_certificate', student_verdict='ok',
                 fields={'bc_child_name': 'DEEPIKA A/P MAHENDRAN',
                         'bc_mother_name': 'SAROJA A/P KANDIAH'})
        _add_doc(app, 'str', student_verdict='ok', member='mother',      # mistagged; name is the father's
                 fields={'recipient_name': 'MAHENDRAN A/L RAMASAMY',
                         'recipient_nric': '000101-43-5234',             # ← the MOTHER's IC number
                         'status': 'Lulus', 'year': '2026'})
        f = _facts(app)['income']
        # Key document v1.3, "What changes from today" (the tie to the STR is scored once, on the parent IC; a red Name costs 3)
        # = 3 points = Probable. The owner's 2026-07-07 ruling (settles green) gives way to the points; the
        # lead's 12 Dec instruction is to follow the key document. Was Certain.
        self.assertEqual(f['status'], 'review')
        self.assertIn('str_verified', _codes(f['evidence']))

    def test_str_nric_match_alone_settles(self):
        # Either-match on ONE field: the recipient NAME is an OCR garble that hits no IC, but the
        # recipient NRIC matches the father's IC → still a household STR → settles.
        app = self._app(name='DEEPIKA A/P MAHENDRAN', income_route='str', income_earner='father')
        _parent_ic(app, 'MAHENDRAN A/L RAMASAMY', member='father', nric='030303-10-5289')
        _add_doc(app, 'str', student_verdict='ok', member='father',
                 fields={'recipient_name': 'UNREADABLE GARBLE XYZ', 'recipient_nric': '030303-10-5289',
                         'status': 'Lulus', 'year': '2026'})
        f = _facts(app)['income']
        # Key document v1.3, "What changes from today": the STR's name is a garble, the IC No matches: the parent IC's Name is
        # red (3) and its IC No green (0) = 3 = Probable (was Certain).
        self.assertEqual(f['status'], 'review')
        self.assertIn('str_verified', _codes(f['evidence']))


class TestStrRouteNoStrFallsThroughToSalary(TestCase):
    """The MIRROR of TestSalaryRouteStrSettle — str-proof-spec.md §6 rule 2, 2026-08-01.

    P3 (2026-07-06) taught the SALARY route to accept a valid STR. The reverse was never built:
    a household that declared the STR route and never uploaded an STR filed `income_proof_missing`
    as a hard gap and read RED — even with a fully documented earner on file, and even though
    `income_engine.income_established` (the SUBMISSION gate) had already accepted the same cluster
    and let them submit. The card judged the DECLARATION; the gate judged the EVIDENCE. #106 is the
    live case: father's IC + payslip, submitted fine, then red.

    The fall-through is gated on `salary_income_satisfied` — a COMPLETE cluster, not merely a
    document being present. That gate is what holds §8's red row ("no usable income evidence at
    all") for the nine other live STR-route applications with no STR letter and nothing to fall
    through to, and it is the SAME predicate the submission gate uses, so the two surfaces cannot
    drift apart again.
    """

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='nostr', name='B40', year=2026,
                                                      income_ceiling=5860, per_capita_ceiling=1584)

    def _app(self, *, name='THENMOZHI A/P KUMARAN', size=4, **kw):
        """Defaults reproduce #106's production row: route 'str', earner 'father', and
        `income_working_members` EMPTY — she accepted the wizard prefill and never ticked a salary
        checkbox, so the earners can only be reconstructed from the documents she tagged."""
        profile = make_student(
            supabase_user_id=f'nostr-{self.id()}', name=name, nric='030303-05-0132',
            household_size=size)
        kw.setdefault('income_route', 'str')
        kw.setdefault('income_earner', 'father')
        return make_application(
            'shortlisted', cohort=self.cohort, student=profile, **kw)

    def _documented_father(self, app, gross='1,450.00'):
        _parent_ic(app, 'KUMARAN A/L KARUPPAIYAH', member='father', nric=IC_NO)
        return _add_doc(app, 'salary_slip', student_verdict='ok', member='father',
                        fields={'name': 'KUMARAN A/L KARUPPAIYAH', 'nric': IC_NO, 'gross_income': gross,
                                'period': _recent_period()})

    # ── The defect ────────────────────────────────────────────────────────────
    def test_106_documented_earner_but_no_str_is_no_longer_red(self):
        # #106 EXACT: RM1,450 gross across a household of 4 — far under both ceilings — with the
        # father's IC linking by patronymic and one payslip. The cluster is fully confirmed, so
        # §8's documented thin-headroom exception gives it the binary green.
        app = self._app()
        self._documented_father(app)
        f = _facts(app)['income']
        self.assertNotIn('income_proof_missing', _codes(f['unresolved']))
        self.assertEqual(f['status'], 'verified')

    def test_earners_are_reconstructed_from_doc_tags_not_the_checkbox_list(self):
        # The `any_route=True` wiring. `income_working_members` is empty on every one of these
        # applications by construction, so the default (salary-route-only) reading finds NO members
        # and reports "no earner declared" about a household that documented one. Without the flag
        # this test fails on income_earner_undeclared.
        app = self._app()
        self.assertEqual(app.income_working_members, [])
        self._documented_father(app)
        f = _facts(app)['income']
        self.assertNotIn('income_earner_undeclared', _codes(f['unresolved']))
        self.assertIn('earner_ic_present', _codes(f['evidence']))

    # ── The gate: what must NOT move (the other nine live applications) ───────
    def test_no_str_and_no_income_evidence_at_all_stays_red(self):
        # Five of the ten live no-STR applications have no documents whatsoever. §8's red row
        # ("no usable income evidence at all") must still hold, still naming the missing STR.
        app = self._app()
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_proof_missing', _codes(f['unresolved']))

    def test_income_doc_present_but_cluster_incomplete_stays_red(self):
        # The gate is COMPLETENESS, not presence: a payslip with no earner IC to link it to the
        # student proves nothing, so it must not buy a fall-through.
        app = self._app()
        _add_doc(app, 'salary_slip', student_verdict='ok', member='father',
                 fields={'gross_income': '1,450.00'})
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_proof_missing', _codes(f['unresolved']))

    def test_unrelated_earner_ic_does_not_open_the_fall_through(self):
        # The IC reads, but its name carries no patronymic link to the student → the cluster is not
        # clean → red, unchanged. (The fraud floor: an unlinked adult's payslip is not this
        # household's income.)
        app = self._app(name='AH HOCK')
        _parent_ic(app, 'TAN AH KOW', member='father')
        _add_doc(app, 'salary_slip', student_verdict='ok', member='father',
                 fields={'gross_income': '1,450.00'})
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'gap')

    # ── Route evenness: the fall-through inherits the salary route's own rules ──
    def test_over_the_b40_line_is_red_for_the_right_reason(self):
        # V5 evenness rule 1 (§8): over the line is RED on either route. It must arrive as
        # `income_above_b40_line` — the household was assessed and failed — never as
        # `income_proof_missing`, which would claim we never looked.
        app = self._app(size=2)
        self._documented_father(app, gross='9,900.00')
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_above_b40_line', _codes(f['unresolved']))
        self.assertNotIn('income_proof_missing', _codes(f['unresolved']))

    def test_suspect_payslip_does_not_cap_the_green_matching_the_salary_route(self):
        # #106's REAL payslip is informal — 1 wage label, no statutory scaffold, scored 'suspect'
        # (family 'informal') at p=0.5 — and it still greens. That is DELIBERATE and it is the
        # evenness rule: `_income_genuineness_docs` caps only the documents a route REQUIRES, and the
        # salary route has no fingerprint cap at all. TD-410 (owner option A, 2026-10-27) keeps it so:
        # the informal family's `suspect` means "not a standard payslip", not "may be fake", and it
        # still COUNTS; only a proof flagged as possibly fake stops counting (the test below). Since
        # ruling 2A (#374) an informal slip also needs its approver: this one is signed and stamped.
        app = self._app()
        slip = self._documented_father(app)
        slip.vision_fields = dict(slip.vision_fields, authenticity={
            'status': 'suspect', 'probability': 0.5, 'doc_seen': 'informal'},
            fields=dict(slip.vision_fields['fields'], **APPROVED_INFORMAL_FIELDS))
        slip.save(update_fields=['vision_fields'])
        f = _facts(app)['income']
        # Key document v1.3, Route 3 note (line 470, owner 12 Dec, #374): an informal payslip is a declared
        # amount, Probable at best, never Certain (was Certain). It is still not capped for genuineness.
        self.assertEqual(f['status'], 'review')
        self.assertNotIn('document_not_genuine', _codes(f['unresolved']))

    def test_an_informal_payslip_with_no_approver_carries_nothing(self):
        # Ruling 2A (#374): the same slip, read since the rule, showing no issuing body or approver.
        app = self._app()
        slip = self._documented_father(app)
        slip.vision_fields = dict(slip.vision_fields, authenticity={'status': 'suspect', 'doc_seen': 'informal'},
                                  fields=dict(slip.vision_fields['fields'], issuer_header='', approver_name='',
                                              approver_title='', has_stamp_or_signature='no'))
        slip.save(update_fields=['vision_fields'])
        self.assertNotEqual(_facts(app)['income']['status'], 'verified')

    def test_an_approved_declaration_form_is_probable_never_certain(self):
        # #374 (owner ruling 2026-10-27): an income declaration with an issuing body and an approver
        # counts — but a declared amount is never Certain, so the same #106 household reads Probable.
        app = self._app()
        slip = self._documented_father(app)
        slip.vision_fields = dict(slip.vision_fields, authenticity={'status': 'suspect', 'doc_seen': 'declaration'},
                                  fields=dict(slip.vision_fields['fields'], issuer_header='SK CONTOH',
                                              approver_title='Guru Besar', has_stamp_or_signature='yes'))
        slip.save(update_fields=['vision_fields'])
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'review')
        self.assertIn('income_declared_probable', _codes(f['unresolved']))

    def test_an_unapproved_declaration_form_carries_nothing(self):
        app = self._app()
        slip = self._documented_father(app)
        slip.vision_fields = dict(slip.vision_fields, authenticity={'status': 'suspect', 'doc_seen': 'declaration'})
        slip.save(update_fields=['vision_fields'])
        f = _facts(app)['income']
        self.assertNotEqual(f['status'], 'verified')
        self.assertIn('income_proof_missing', _codes(f['unresolved']))

    def test_a_payslip_flagged_as_possibly_fake_no_longer_carries_the_fall_through(self):
        # TD-410: a suspect slip naming a FORMAL family (no current writer — a legacy holistic score)
        # shows no income, so the §6 fall-through is not taken and the absent STR is the gap again.
        app = self._app()
        slip = self._documented_father(app)
        slip.vision_fields = dict(slip.vision_fields, authenticity={
            'status': 'suspect', 'probability': 0.5, 'doc_seen': 'private'})
        slip.save(update_fields=['vision_fields'])
        f = _facts(app)['income']
        self.assertNotEqual(f['status'], 'verified')
        self.assertIn('income_proof_missing', _codes(f['unresolved']))

    def test_a_suspect_str_still_caps_when_the_str_is_what_settled_it(self):
        # The other half of the same rule, so the test above cannot be read as "genuineness never
        # applies to income": where the STR IS the only proof, a suspect STR still demotes the
        # green to blue. Request #90 P2f2c2: the demotion is now the STR's Type chip (amber, 2 points,
        # key document v1.3 lines 92-93 and 661) = Probable; the payslip is left out so the STR settles it.
        app = self._app()
        _parent_ic(app, 'KUMARAN A/L KARUPPAIYAH', member='father', nric=IC_NO)
        str_doc = _add_doc(app, 'str', student_verdict='ok', member='father',
                           fields={'recipient_name': 'KUMARAN A/L KARUPPAIYAH', 'recipient_nric': IC_NO,
                                   'status': 'Lulus', 'year': '2026'})
        str_doc.vision_fields = dict(str_doc.vision_fields,
                                     authenticity={'status': 'suspect', 'probability': 0.5})
        str_doc.save(update_fields=['vision_fields'])
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'review')

    def test_a_clean_payslip_route_beats_a_suspect_str(self):
        # Key document v1.3, lines 92-93 ("extra proof can only help: the card takes the route with fewer
        # points"): the clean payslip route (0 points) wins over the suspect STR (2), so the card is Certain.
        app = self._app()
        self._documented_father(app)
        str_doc = _add_doc(app, 'str', student_verdict='ok', member='father',
                           fields={'recipient_name': 'KUMARAN A/L KARUPPAIYAH', 'recipient_nric': IC_NO,
                                   'status': 'Lulus', 'year': '2026'})
        str_doc.vision_fields = dict(str_doc.vision_fields,
                                     authenticity={'status': 'suspect', 'probability': 0.5})
        str_doc.save(update_fields=['vision_fields'])
        self.assertEqual(_facts(app)['income']['status'], 'verified')

    # ── No regression on the paths that already worked ───────────────────────
    def test_a_present_str_still_drives_the_str_logic(self):
        # An STR that EXISTS is untouched: this one is approved but undated (unconfirmed), which is
        # the STR route's own blue — reached through the STR branch, not the new fall-through.
        app = self._app()
        self._documented_father(app)
        _add_doc(app, 'str', student_verdict='ok', member='father',
                 fields={'recipient_name': 'KUMARAN A/L KARUPPAIYAH', 'status': 'Lulus'})
        f = _facts(app)['income']
        self.assertIn('str_verified', _codes(f['evidence']))

    def test_wizard_never_walked_is_still_red_before_anything_else(self):
        # The "nothing declared" red is checked FIRST and must stay first — a household that has
        # not walked the income wizard has no route to fall through from, whatever is on file.
        app = self._app(income_route='', income_earner='')
        self._documented_father(app)
        f = _facts(app)['income']
        # Owner ruling (documents decide the route): once a known earner's income paper is on file the
        # wizard answer is not needed, so there is no income_earner_undeclared. The full clean payslip route
        # is 0 points = Certain (key document v1.3, Route 2). Was red 'nothing declared'.
        self.assertEqual(f['status'], 'verified')
        self.assertNotIn('income_earner_undeclared', _codes(f['unresolved']))


class TestUnemploymentEvidence(TestCase):
    """Phase 2B — an EPF (all-zeros employer) corroborating an unemployed member surfaces as
    soft income evidence (unemployment_epf_corroborated), on both routes; never a gate."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='ue2', name='B40', year=2026,
                                                      per_capita_ceiling=1584)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'unemp-{self.id()}', name='THENMOZHI A/P KUMARAN',
            nric='030303-05-0132', household_size=4)
        # Salary route, mother works; father is unemployed with an all-zeros EPF.
        self.app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            income_route='salary', income_working_members=['mother'],
            father_occupation='unemployed')
        _add_doc(self.app, 'epf', member='father', fields={'employer_number': '000000000'})

    def test_corroborated_evidence_present(self):
        f = _facts(self.app)['income']
        self.assertIn('unemployment_epf_corroborated', _codes(f['evidence']))

    def test_absent_without_epf(self):
        self.app.documents.filter(doc_type='epf').delete()
        f = _facts(self.app)['income']
        self.assertNotIn('unemployment_epf_corroborated', _codes(f['evidence']))


class TestHouseholdSizeConfirm(TestCase):
    """Phase 2C (P4) — when the people described outnumber the stated household size, a soft
    reviewer 'confirm household size' evidence item appears (over-count only; never a gate)."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='hs', name='B40', year=2026)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'hs-{self.id()}', name='THENMOZHI A/P KUMARAN',
            nric='030303-05-0132', household_size=2)
        # Described = student + father + mother = 3, but household_size entered as 2 → over-count.
        self.app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            income_route='salary', income_working_members=['father'],
            father_occupation='gov', mother_occupation='homemaker')

    def test_overcount_flag_in_income_evidence(self):
        f = _facts(self.app)['income']
        self.assertIn('household_size_confirm', _codes(f['evidence']))

    def test_no_flag_when_size_consistent(self):
        self.profile.household_size = 4
        self.profile.save()
        f = _facts(self.app)['income']
        self.assertNotIn('household_size_confirm', _codes(f['evidence']))


class TestUtilityAndEpf(TestCase):
    """EPF shows the MONTHLY contribution (not the lifetime balance) as the income figure;
    utility bills are an address check + a soft per-capita / hardship signal."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='ue', name='B40', year=2026)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'ue-{self.id()}', name='THENMOZHI A/P KUMARAN',
            nric='030303-05-0132', household_size=4)
        self.app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            income_route='salary', income_working_members=['father'])

    def test_epf_points_use_monthly_contribution_not_balance(self):
        from apps.scholarship.income_engine import student_income_proof_check
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father')
        epf = _add_doc(self.app, 'epf', student_verdict='ok', member='father',
                       fields={'name': 'KUMARAN A/L KANNIAH', 'monthly_contribution': 'RM480',
                               'latest_balance': 'RM1,150,410.53', 'year': '2026'})
        pts = {p['key']: p['value'] for p in student_income_proof_check(epf)['points']}
        # The contribution figure (avg over the months; falls back to the single month for
        # older records) is shown — never the lifetime balance as monthly income.
        self.assertEqual(pts['avgContribution'], 'RM480')
        self.assertEqual(pts['totalAccumulated'], 'RM1,150,410.53')
        self.assertEqual(pts['statementDate'], '2026')   # falls back to the year

    def test_epf_no_current_contribution_gives_no_income_estimate(self):
        # The RM1.15M sample: CARUMAN SEMASA "Tiada Transaksi" → empty monthly_contribution
        # → no income estimate (NOT the balance).
        from apps.scholarship.income_engine import earner_monthly_income
        _add_doc(self.app, 'epf', student_verdict='ok', member='father',
                 fields={'name': 'KUMARAN A/L KANNIAH', 'latest_balance': 'RM1,150,410.53'})
        amt, src = earner_monthly_income(self.app, 'father')
        self.assertIsNone(amt)
        self.assertEqual(src, 'unknown')

    def test_utility_per_capita_b40_and_high(self):
        from apps.scholarship.income_engine import utility_per_capita
        _add_doc(self.app, 'water_bill', student_verdict='ok', fields={'amount': 'RM30'})
        _add_doc(self.app, 'electricity_bill', student_verdict='ok', fields={'amount': 'RM50'})
        # (30 + 50) / 4 = 20 < 25 → b40
        self.assertEqual(utility_per_capita(self.app)['signal'], 'b40')
        # Now a high-consumption household (size 2): 80 / 2 = 40 → not < 25, not > 40 = neutral;
        # bump electricity so per-capita clears 40.
        self.profile.household_size = 1
        self.profile.save()
        self.assertEqual(utility_per_capita(self.app)['signal'], 'high')  # 80 / 1 = 80 > 40

    def test_utility_hardship_on_arrears(self):
        from apps.scholarship.income_engine import utility_hardship
        self.assertFalse(utility_hardship(self.app))
        _add_doc(self.app, 'electricity_bill', student_verdict='ok',
                 fields={'amount': 'RM50', 'unpaid_balance': 'RM350'})
        self.assertTrue(utility_hardship(self.app))

    def test_utility_context_surfaces_on_income_tile(self):
        # The soft utility signal rides on the income verdict's evidence (officer context).
        _add_doc(self.app, 'water_bill', student_verdict='ok', fields={'amount': 'RM20'})
        _add_doc(self.app, 'electricity_bill', student_verdict='ok',
                 fields={'amount': 'RM40', 'unpaid_balance': 'RM500'})
        ev = _codes(_facts(self.app)['income']['evidence'])
        self.assertIn('utility_percapita_b40', ev)   # (20+40)/4 = 15 < 25
        self.assertIn('utility_hardship', ev)


class TestRelationshipChecklists(TestCase):
    """Birth certificate + guardianship letter surface a per-row checklist (child/mother/
    father, guardian/ward) verified against the relevant IC — the relationship-proof docs
    that were previously unsurfaced."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='rel', name='B40', year=2026)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'rel-{self.id()}', name='DHARSHAN KIRAN A/L SELVAM',
            nric='030303-02-0919', household_size=4)
        self.app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            income_route='salary', income_working_members=['mother'])

    def test_bc_check_child_mother_father(self):
        from apps.scholarship.income_engine import student_bc_check
        _parent_ic(self.app, 'MALATHI A/P SENTHURAN', member='mother', nric='030303-02-5230')
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                      fields={'bc_child_name': 'DHARSHAN KIRAN A/L SELVAM',
                              'bc_mother_name': 'MALATHI A/P SENTHURAN', 'bc_mother_nric': '030303-02-5230',
                              'bc_father_name': 'SELVAM A/L SENDURAJAN'})
        chk = student_bc_check(bc)
        # ⚠ CHANGED TWICE, deliberately. #23 (2026-09-08) made a name with no number amber; the
        # owner's #78 ruling (23 Nov 2026) puts it back: NO NUMBER ON THE DOCUMENT = THE NAME
        # ALONE, as the decision has always read it. The child name matches → green.
        self.assertEqual(chk['child_status'], 'match')      # child name matches; no number read
        self.assertEqual(chk['mother_status'], 'match')     # mother name+NRIC = the mother IC
        # father vs the student's patronymic (A/L SELVAM → SELVAM). Name-only by
        # construction — there is no father NRIC reference — so it is untouched by the one-cell
        # rule and stays green; whether it should is the owner's open question.
        self.assertEqual(chk['father_status'], 'match')

    def test_bc_mother_mismatch(self):
        from apps.scholarship.income_engine import student_bc_check
        _parent_ic(self.app, 'MALATHI A/P SENTHURAN', member='mother', nric='030303-02-5230')
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                      fields={'bc_child_name': 'DHARSHAN KIRAN A/L SELVAM',
                              'bc_mother_name': 'STRANGER WOMAN', 'bc_mother_nric': '000101-11-3456'})
        self.assertEqual(student_bc_check(bc)['mother_status'], 'mismatch')

    def test_bc_mother_SPELT_DIFFERENTLY_but_same_nric_is_amber_not_red(self):
        """BrightPath #19, application 144 — the mirror of the rule below it.

        Her mother's MyKad reads SHANTIMALAANIKUMORI; the certificate reads SHANTI MALANI KUMARI.
        Both carry 000101-14-5030. Twelve government-issued digits identify one person; a Tamil
        name transliterated into Latin script does not, which is why JPN issues a letter attesting
        that two spellings are the same human being. Today's red told her to fetch "a corrected
        birth certificate" she cannot get.
        """
        from apps.scholarship.income_engine import student_bc_check
        _parent_ic(self.app, 'SHANTIMALAANIKUMORI A/P NADESAN',
                   member='mother', nric='000101-14-5030')
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                      fields={'bc_child_name': 'DHARSHAN KIRAN A/L SELVAM',
                              'bc_mother_name': 'SHANTI MALANI KUMARI A/P NADESAN',
                              'bc_mother_nric': '000101-14-5030'})
        self.assertEqual(student_bc_check(bc)['mother_status'], 'check_name')

    def test_and_OUR_OWN_misread_of_the_mykad_lands_in_the_same_amber(self):
        """Application 84, the second live case and the one that shows this is not one student's
        problem: the names differ because OUR OCR read her MyKad as "GEETA M. RARE DARAJU" instead
        of RAVINDARAJU. A red there tells a student to correct a document that is already right."""
        from apps.scholarship.income_engine import student_bc_check
        _parent_ic(self.app, 'GEETA M. RARE DARAJU', member='mother', nric='000101-10-6789')
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                      fields={'bc_child_name': 'DHARSHAN KIRAN A/L SELVAM',
                              'bc_mother_name': 'GEETA M. RAVINDARAJU',
                              'bc_mother_nric': '000101-10-6789'})
        self.assertEqual(student_bc_check(bc)['mother_status'], 'check_name')

    def test_a_DIFFERENT_WOMAN_still_reads_red(self):
        """⚠ THE ASSERTION THAT KEEPS THE CHECK A CHECK. Application 5's shape: the certificate
        names a different woman AND a different number. Nothing vouches for her, so nothing is
        forgiven. Measured over all 62 live mother rows before shipping — this case and #9 (a
        father's IC in the mother slot) stay red; only 144 and 84 move."""
        from apps.scholarship.income_engine import student_bc_check
        _parent_ic(self.app, 'PARAMESWARI A/P CHINNAPPAN', member='mother', nric='030303-08-6434')
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                      fields={'bc_child_name': 'DHARSHAN KIRAN A/L SELVAM',
                              'bc_mother_name': 'SIVAGAMI A/P MARIAPPAN',
                              'bc_mother_nric': '6106928'})
        self.assertEqual(student_bc_check(bc)['mother_status'], 'mismatch')

    def test_a_NEAR_nric_never_vouches_for_a_differing_name(self):
        """⚠ A near number never VOUCHES for a differing name: it is not green, and not the #19
        'check_name' that an exact number earns. ⚠ CHANGED BY #78 (owner's table, 23 Nov 2026):
        close number + far name is AMBER ('check_both': both cells read, a person reads the row),
        no longer red — only both far, or far + missing, blocks."""
        from apps.scholarship.income_engine import student_bc_check
        _parent_ic(self.app, 'MALATHI A/P SENTHURAN', member='mother', nric='030303-02-5230')
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                      fields={'bc_child_name': 'DHARSHAN KIRAN A/L SELVAM',
                              'bc_mother_name': 'STRANGER WOMAN',
                              'bc_mother_nric': '030303-02-5231'})   # one digit out
        self.assertEqual(student_bc_check(bc)['mother_status'], 'check_both')

    def test_a_differing_name_with_NO_nric_read_stays_red(self):
        """Nothing to vouch with. An unread number must not be treated as agreement."""
        from apps.scholarship.income_engine import student_bc_check
        _parent_ic(self.app, 'MALATHI A/P SENTHURAN', member='mother', nric='030303-02-5230')
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                      fields={'bc_child_name': 'DHARSHAN KIRAN A/L SELVAM',
                              'bc_mother_name': 'STRANGER WOMAN', 'bc_mother_nric': ''})
        self.assertEqual(student_bc_check(bc)['mother_status'], 'mismatch')

    def test_bc_mother_name_match_one_digit_misread_is_green(self):
        # One case: the BC mother NAME matches the verified mother IC, but the AI
        # misread ONE digit of her NRIC off the green JPN security paper (serial 5692 → 5693).
        # ⚠ CHANGED BY #78 (owner's table, 23 Nov 2026): exact name + close number is GREEN
        # ("one exact and the other close"); it was the amber 'check_near'. Never red.
        from apps.scholarship.income_engine import student_bc_check
        _parent_ic(self.app, 'THILAGAVATHY A/P KARUPPIAH', member='mother', nric='000101-10-5692')
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                      fields={'bc_child_name': 'DHARSHAN KIRAN A/L SELVAM',
                              'bc_mother_name': 'THILAGAVATHY A/P KARUPPIAH',
                              'bc_mother_nric': '000101-10-5693'})  # AI misread: 2 → 3
        self.assertEqual(student_bc_check(bc)['mother_status'], 'match')

    def test_bc_mother_name_match_far_nric_is_plain_check(self):
        # Same name, but the NRIC differs by more than one digit → the plainer amber 'check'
        # (still never a red 'mismatch', because the name vouches for the link).
        from apps.scholarship.income_engine import student_bc_check
        _parent_ic(self.app, 'THILAGAVATHY A/P KARUPPIAH', member='mother', nric='000101-10-5692')
        bc = _add_doc(self.app, 'birth_certificate', student_verdict='ok',
                      fields={'bc_child_name': 'DHARSHAN KIRAN A/L SELVAM',
                              'bc_mother_name': 'THILAGAVATHY A/P KARUPPIAH',
                              'bc_mother_nric': '030303-10-1234'})  # wholly different number
        self.assertEqual(student_bc_check(bc)['mother_status'], 'check')

    def test_guardianship_check(self):
        from apps.scholarship.income_engine import student_guardianship_check
        self.app.income_working_members = ['guardian']
        self.app.save()
        _parent_ic(self.app, 'RAJA A/L KUMAR', member='guardian', nric='000101-05-5555')
        g = _add_doc(self.app, 'guardianship_letter', student_verdict='ok',
                     fields={'guardian_name': 'RAJA A/L KUMAR', 'guardian_nric': '000101-05-5555',
                             'ward_name': 'DHARSHAN KIRAN A/L SELVAM', 'doc_kind': 'court_order'})
        chk = student_guardianship_check(g)
        self.assertEqual(chk['guardian_status'], 'match')   # guardian name+NRIC = the guardian IC
        self.assertEqual(chk['ward_status'], 'match')       # ward = the student
        self.assertEqual(chk['doc_kind'], 'court_order')


class TestCodeHealthS4IncomeConsistency(TestCase):
    """Code-health S4 regressions: #14 (the salary route uses the SAME two-test B40
    ceiling as the STR fall-through — gross ceiling primary, per-capita a safety net,
    boundary inclusive) and #20 (an unproven declared income forces amber even when an
    unrelated review item exists — 'review' is blue and blue must never hide it)."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(
            code='s4c', name='B40', year=2026, per_capita_ceiling=1584, income_ceiling=5860)

    def _app(self, size, working=('father',), declared=None):
        profile = make_student(
            supabase_user_id=f's4-{self.id()}', name='THENMOZHI A/P KUMARAN',
            nric='030303-05-0132', household_size=size)
        return make_application(
            'shortlisted', cohort=self.cohort, student=profile,
            income_route='salary', income_working_members=list(working),
            income_declared=declared or {})

    def _father(self, app, gross):
        _parent_ic(app, 'KUMARAN A/L KANNIAH', member='father', nric=IC_NO)
        _add_doc(app, 'salary_slip', student_verdict='ok', member='father',
                 fields={'name': 'KUMARAN A/L KANNIAH', 'nric': IC_NO, 'gross_income': gross,
                         'period': _recent_period()})

    def test_gross_ceiling_rescues_high_per_capita_small_household(self):
        # #14: household of 3, gross RM5,400 → per-capita RM1,800 (> 1,584) but gross
        # ≤ RM5,860 — B40 HOLDS under spec §7's two-test rule. The old per-capita-only
        # test called this "over the B40 line" while the STR fall-through said B40 holds.
        app = self._app(size=3)
        self._father(app, 'RM5,400')
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'verified')
        self.assertIn('income_per_capita_ok', _codes(f['evidence']))

    def test_exactly_on_the_per_person_line_is_not_over(self):
        # Ruling A (owner, 27 Nov 2026), reversing TD-771's boundary: per person exactly
        # RM1,584 (gross 6,336 > 5,860, so only the per-person line could pass it) is AT MOST
        # the line - the gate passes it, so the officer band is not 'over' either.
        app = self._app(size=4)
        self._father(app, 'RM6,336')
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'verified')
        self.assertNotIn('income_above_b40_line', _codes(f['unresolved']))

    def test_one_sen_per_person_above_the_line_is_over(self):
        # RM6,336.04 / 4 = RM1,584.01: 1 sen above the per-person line, and above the household line.
        app = self._app(size=4)
        self._father(app, 'RM6,336.04')
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'gap')
        self.assertIn('income_above_b40_line', _codes(f['unresolved']))

    def test_one_ringgit_under_the_per_person_line_is_not_over(self):
        app = self._app(size=4)
        self._father(app, 'RM6,335')
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'verified')

    def test_clearly_over_both_ceilings_is_gap_red(self):
        app = self._app(size=2)
        self._father(app, 'RM9,900')       # pc 4,950; gross 9,900 > 5,860 → over
        f = _facts(app)['income']
        self.assertEqual(f['status'], 'gap')                      # V5 #10: red on both routes
        self.assertIn('income_above_b40_line', _codes(f['unresolved']))

    def test_unproven_declared_forces_amber_over_unrelated_review(self):
        # #20: father confirmed with a declared-unproven income; a working BROTHER's IC
        # carries a clashing patronymic → an unrelated 'review' item exists (no gap — a
        # sibling needs no rel doc). The old ordering returned blue 'review' and hid
        # income_declared_needs_evidence behind it.
        app = self._app(size=4, working=('father', 'brother'), declared={'father': 1500})
        _parent_ic(app, 'KUMARAN A/L KANNIAH', member='father', nric=IC_NO)
        _parent_ic(app, 'RAJU A/L SAMY', member='brother')
        # After submit both earners count, so both lines show. Before it the card follows the father only (owner,
        # 2026-12-12), so the brother's line is off.
        for submitted_at in (timezone.now(), None):
            with self.subTest(submitted=bool(submitted_at)):
                app.profile_completed_at = submitted_at
                app.save()
                f = _facts(app)['income']
                self.assertEqual('father_patronymic_mismatch' in _codes(f['unresolved']), bool(submitted_at))
                # Key document v1.3, lines 89-90 + 455-470: the father's declared wage has no support document, so
                # his informal route is all red = Can't verify (was amber). The finding is still listed.
                self.assertEqual(f['status'], 'gap')
                self.assertIn('income_declared_needs_evidence', _codes(f['unresolved']))


class TestGenuinenessLadder(_Base):
    """Owner 2026-07-07 - the genuineness score-band + red-chip ladder for identity / academic /
    pathway: band = max(base, genuineness_step + red_chip_count), floored at Fail. genuineness_step
    by score (genuine 0 / suspect 1 / fake 2); each RED content variable is another -1. A genuine doc
    with clean content is untouched."""

    def _auth(self, doc, status):
        doc.vision_fields = dict(doc.vision_fields or {},
                                 authenticity={'status': status, 'reason': 'x'})
        doc.save(update_fields=['vision_fields'])

    # -- Identity --
    def test_identity_suspect_ic_is_probable(self):
        self._auth(_add_ic(self.app, nric=self.profile.nric, name=self.profile.name), 'suspect')
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'review')            # verified -1 (Probable with the id greens)
        self.assertIn('ic_low_confidence', _codes(f['unresolved']))

    def test_identity_not_ic_is_cant_verify(self):
        # Key doc v1.2, The scale: "A red weight-2 chip costs 6 on its own ... a wrong document (red Type)
        # needs no special rule": Type red 6 (+ Name and IC No capped red) = Can't verify.
        self._auth(_add_ic(self.app, nric=self.profile.nric, name=self.profile.name), 'not_ic')
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual(f['band'], 'unverifiable')

    def test_identity_genuine_ic_unchanged(self):
        self._auth(_add_ic(self.app, nric=self.profile.nric, name=self.profile.name), 'genuine')
        self.assertEqual(_facts(self.app)['identity']['status'], 'verified')

    # -- Academic --
    def _slip(self, results, verdict='ok', name='found'):
        return _add_doc(self.app, 'results_slip', student_verdict=verdict, name_match=name,
                        fields={'results': results})

    def test_academic_suspect_slip_is_probable(self):
        self.profile.grades = {'bm': 'A-'}; self.profile.save()
        self._auth(self._slip([{'subject': 'Bahasa Melayu', 'grade': 'A-'}]), 'suspect')
        f = _facts(self.app)['academic']
        self.assertEqual(f['status'], 'review')            # verified -1
        self.assertIn('document_not_genuine', _codes(f['unresolved']))

    def test_academic_wrong_type_slip_is_cant_verify(self):
        # Key doc v1.2, Academic "Document in the wrong slot": Type red, the slot's chips red = Can't verify.
        self.profile.grades = {'bm': 'A-'}; self.profile.save()
        self._auth(self._slip([{'subject': 'Bahasa Melayu', 'grade': 'A-'}]), 'not_results_slip')
        f = _facts(self.app)['academic']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual(f['band'], 'unverifiable')

    def test_academic_suspect_plus_grade_mismatch_is_unsure(self):
        # suspect (step 1) + a confirmed Results grade mismatch (1 red chip) = -2 -> Unsure.
        self.profile.grades = {'bm': 'A-', 'math': 'B+'}; self.profile.save()
        self._auth(self._slip([{'subject': 'Bahasa Melayu', 'grade': 'A-'},
                               {'subject': 'Matematik', 'grade': 'A'}]), 'suspect')
        self.assertEqual(_facts(self.app)['academic']['status'], 'recommend')

    def test_academic_suspect_name_mismatch_is_cant_verify(self):
        # Key doc v1.2: Type amber 2 + Name red 6 (weight 2 while the slip IC is not captured) + Results red
        # (no grade read) 6 + Subjects amber 1 = 15, Can't verify.
        self._auth(_add_doc(self.app, 'results_slip', student_verdict='name_mismatch'), 'suspect')
        f = _facts(self.app)['academic']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual((f['band'], f['points']), ('unverifiable', 15))

    # -- worked examples + chip stacking --
    def test_identity_name_and_nric_both_mismatch_is_cant_verify(self):
        # Key doc v1.2, Identity: Name red 3 + IC No red 3 = 6, Can't verify (a different name and IC
        # number mean a different person). A LONE mismatch is 3 (Probable).
        self._auth(_add_ic(self.app, nric='999999-99-9999', name='SOMEONE ELSE'), 'genuine')
        f = _facts(self.app)['identity']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual((f['band'], f['points']), ('unverifiable', 6))

    # ── Reporting-date BONUS (owner 2026-07-08) ──
    _BONUS_FIELDS = {'reporting_date': '9 Jun 2026', 'reporting_date_label': 'Tarikh Mendaftar',
                     'candidate_name': 'SHEELA MARY GRACE A/P S.XAVIER',
                     'candidate_nric': '030303-05-0132',
                     'institution': 'UNIVERSITI PENDIDIKAN SULTAN IDRIS', 'programme': 'Diploma X'}

    def _bonus_offer(self, status, fields=None):
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields=fields or dict(self._BONUS_FIELDS))
        d.vision_fields = dict(d.vision_fields, authenticity={
            'status': status, 'reason': 'x', 'doc_seen': 'ua_offer',
            'present': ['public university (UA) name']})
        d.save(update_fields=['vision_fields'])
        return d

    def test_suspect_offer_with_validated_summons_gets_no_bonus(self):
        # Key doc v1.2: the Reporting date costs 0 and "the points replace every special rule", so the
        # summons no longer lifts the band: Type amber (suspect) 2 = Probable. The truthful caveat stays.
        self.app.chosen_pathway = 'diploma'        # same family as the UA Diploma offer (no switch)
        self.app.save()
        self._bonus_offer('suspect')
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'review')
        self.assertEqual((f['band'], f['points']), ('probable', 2))
        self.assertNotIn('offer_reporting_official', _codes(f['evidence']))
        self.assertIn('document_not_genuine', _codes(f['unresolved']))

    def test_fake_offer_with_summons_is_not_lifted(self):
        # Key doc v1.2: no reporting-date bonus; Pathway "Type red (not an official letter) 6 Can't verify".
        # The offer_not_official caveat stays.
        self._bonus_offer('not_offer_letter')
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual((f['band'], f['points']), ('unverifiable', 6))
        self.assertIn('offer_not_official', _codes(f['unresolved']))

    def test_summons_never_offsets_identity_chips(self):
        # Guard rail: a wrong-person letter with a beautiful Tarikh Mendaftar keeps its Name + IC chips.
        # Key doc v1.2, Pathway: Type amber 2 + Name red 3 + IC No red 3 = 8 (Reporting date costs 0),
        # Can't verify; never lifted.
        self._bonus_offer('suspect', fields=dict(self._BONUS_FIELDS,
                          candidate_name='SOMEONE ELSE BIN OTHER', candidate_nric='000101-01-1234'))
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual((f['band'], f['points']), ('unverifiable', 8))

    def test_private_letter_gets_no_bonus(self):
        # #93 UniMAIWP: a date + label but NO public-issuer signature on the page → no bonus. Key doc
        # v1.2, Pathway "Type red (not an official letter) 6 Can't verify".
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields={'reporting_date': '19 September 2026', 'reporting_date_label': 'Tarikh',
                             'candidate_name': 'SHEELA MARY GRACE A/P S.XAVIER',
                             'candidate_nric': '030303-05-0132',
                             'institution': 'UNIVERSITI ANTARABANGSA MAIWP', 'programme': 'Foundation'})
        d.vision_fields = dict(d.vision_fields, authenticity={
            'status': 'not_offer_letter', 'reason': 'x', 'doc_seen': 'ua_offer',
            'present': ['Program / Kod Program']})
        d.save(update_fields=['vision_fields'])
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'gap')
        self.assertEqual((f['band'], f['points']), ('unverifiable', 6))

    def test_pathway_hash31_pemakluman_pathway_mismatch_is_unsure(self):
        # The #31 worked example: a pemakluman scores 'suspect'; Name + IC green; the offer names a
        # different place. Key doc v1.2, Pathway "Type amber + Course amber 4 Unsure", + the confirm query.
        self.app.chosen_pathway = 'stpm'           # same family as the Tingkatan Enam offer (place clash)
        self.app.pre_u_institution = 'SMK Mentakab'; self.app.save()
        d = _add_doc(self.app, 'offer_letter', student_verdict='ok',
                     fields={'candidate_name': 'SHEELA MARY GRACE A/P S.XAVIER',
                             'candidate_nric': '030303-05-0132',
                             'institution': 'SMK Temerloh', 'programme': 'Tingkatan Enam'})
        self._auth(d, 'suspect')
        f = _facts(self.app)['pathway']
        self.assertEqual(f['status'], 'recommend')
        self.assertEqual((f['band'], f['points']), ('unsure', 4))
        self.assertIn('pathway_confirm', _codes(f['unresolved']))


class TestGiftWithNoIncomeTest(_Base):
    """⚠ A GIFT MAY RUN NO MEANS TEST AT ALL, and the officer must not be told the documents
    failed. ``income_headroom`` collapses "no ceiling is configured" and "we could not compute
    the income" into ONE 'unknown' band, so until 2026-09-10 a gift with both ceilings NULL
    printed *"income can't be document-verified (informal / no payslip)"* over payslips that
    read perfectly. Measured on production 2026-09-09: the ``test`` round has BOTH NULL.
    """

    def _no_income_test(self):
        self.cohort.income_ceiling = None
        self.cohort.per_capita_ceiling = None
        self.cohort.save()
        self.app.refresh_from_db()

    def _wizard(self, members):
        self.profile.name = 'THENMOZHI A/P KUMARAN'   # patronymic → KUMARAN
        self.profile.save()
        self.app.income_route = 'salary'
        self.app.income_working_members = members
        self.app.save()

    def test_predicate_reads_the_cohort(self):
        from apps.scholarship.income_engine import income_test_configured
        # The fixture cohort takes the model default per_capita_ceiling = 1584.
        self.assertTrue(income_test_configured(self.app))
        self._no_income_test()
        self.assertFalse(income_test_configured(self.app))

    def test_a_gross_ceiling_alone_is_still_a_test(self):
        # Either ceiling on its own means the gift means-tests income — only BOTH being
        # NULL is "not applied" (Cohort.income_ceiling help_text).
        from apps.scholarship.income_engine import income_test_configured
        self.cohort.income_ceiling = 5860
        self.cohort.per_capita_ceiling = None
        self.cohort.save()
        self.app.refresh_from_db()
        self.assertTrue(income_test_configured(self.app))

    def test_no_ceilings_says_not_means_tested(self):
        self._no_income_test()
        self._wizard(['father'])
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father')
        _add_doc(self.app, 'salary_slip', student_verdict='ok', member='father',
                 fields={'name': 'KUMARAN A/L KANNIAH', 'gross_income': 'RM2,000'})
        codes = _codes(_facts(self.app)['income']['unresolved'])
        self.assertIn('income_not_means_tested', codes)
        # ⚠ THE ABSENCE IS THE HALF THAT MATTERS: the retired sentence asserted a defect in
        # the evidence. These payslips are readable; the gift simply sets no limit.
        self.assertNotIn('income_unverified_needs_interview', codes)

    def test_a_gift_that_does_test_income_keeps_the_old_sentence(self):
        self._wizard(['father'])
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father')
        codes = _codes(_facts(self.app)['income']['unresolved'])
        self.assertIn('income_unverified_needs_interview', codes)
        self.assertNotIn('income_not_means_tested', codes)

    def test_the_verdict_band_does_not_move(self):
        # Plan §5: this sprint changes the SENTENCE, never the tile. Amber either way —
        # a human places income, and nothing is blocked. A band moving here is a bug.
        self._wizard(['father'])
        _parent_ic(self.app, 'KUMARAN A/L KANNIAH', member='father', nric=IC_NO)
        # Key document v1.3, lines 89-90: no payslip, EPF or support document = all its chips red = Can't
        # verify, with or without an income limit (was amber, Unsure). The band still does not move.
        self.assertEqual(_facts(self.app)['income']['status'], 'gap')
        self._no_income_test()
        self.assertEqual(_facts(self.app)['income']['status'], 'gap')

    def test_not_an_interview_talking_point(self):
        # "This gift does not test income" is the OPPOSITE of something to confirm at
        # interview, so it must never join the agenda ambers.
        from apps.scholarship.views_admin import _NEEDS_INTERVIEW_AMBERS
        self.assertNotIn('income_not_means_tested', _NEEDS_INTERVIEW_AMBERS)

    def test_the_narrative_glosses_the_new_code(self):
        # An un-glossed code degrades to "income not means tested" — readable, but the LLM
        # would then reason about a threshold. The gloss forbids that explicitly.
        from apps.scholarship.verdict_narrative import _CODE_GLOSS
        gloss = _CODE_GLOSS['income_not_means_tested']
        self.assertIn('NO household income limit', gloss)
