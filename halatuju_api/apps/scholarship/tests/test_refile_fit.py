"""The rule after the interview lock: does a staged paper fit, and is it live (audit fix 2.1a, step 1).

``refile_lock.fit`` / ``fits_person`` / ``stamp``, one table test per row of the person table (design A, rows 1-9),
one per type in the by-type table, and the lead's rulings 1 (an exact number on a payslip or EPF) and 3 (an older pay
month is held). Nothing calls the rule yet: these tests call it directly. People and numbers are made up.
"""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship import refile_lock
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.tests.factories import create_document, make_application, make_cohort, make_org, make_student

STUDENT, STUDENT_NRIC = 'MEENA A/P RAVI', '030303-00-0002'
FATHER, FATHER_NRIC = 'RAVI A/L KANNAN', '000101-00-3003'
MOTHER, MOTHER_NRIC = 'SAROJA A/P MUTHU', '000101-00-4004'
ONE_OFF = '000101-00-4005'            # her number with one digit misread
STRANGER, STRANGER_NRIC = 'LALITHA A/P GOVIND', '000101-00-7007'
GUARDIAN, GUARDIAN_NRIC = 'VIJAYA A/P SELVAM', '000101-00-8008'
MANGLED = 'XQZW BLORP'
LIVE, OK = (True, 'ok'), 'ok'
HELD = (False, 'mismatch')


class _Case(TestCase):
    def setUp(self):
        org = make_org()
        self.student = make_student(name=STUDENT, nric=STUDENT_NRIC, household_size=4)
        self.app = make_application(
            'submitted', cohort=make_cohort(owning_organisation=org), student=self.student, income_route='salary',
            income_earner='mother', income_working_members=['mother'], father_name=FATHER, mother_name=MOTHER,
            father_occupation='clerk', mother_occupation='clerk')
        self._status('interviewed')
        self.n = 0

    def _status(self, status):
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(status=status)

    def _form(self, **fields):
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(**fields)

    def _row(self, doc_type, *, staged=True, member='mother', **kw):
        self.n += 1
        kw.setdefault('storage_path', f'{self.app.pk}/{doc_type}/{self.n}')
        if staged:
            kw['superseded_at'] = timezone.now()
            kw.setdefault('request_code', f'officer_{self.n}')
        return create_document(self.app, doc_type, household_member=member, **kw)

    def card(self, name=MOTHER, nric=MOTHER_NRIC, *, member='mother', staged=False, **kw):
        kw.setdefault('vision_run_at', timezone.now())
        return self._row('parent_ic', staged=staged, member=member, vision_name=name, vision_nric=nric, **kw)

    def paper(self, doc_type, fields, *, verdict='ok', member='mother', staged=True, authenticity=None, **kw):
        vf = {'student_verdict': verdict, 'fields': fields}
        if authenticity is not None:
            vf['authenticity'] = authenticity
        return self._row(doc_type, staged=staged, member=member, vision_fields=vf,
                         vision_fields_run_at=timezone.now(), **kw)

    def slip(self, name=MOTHER, nric=MOTHER_NRIC, period='Oktober 2026', **kw):
        return self.paper('salary_slip', {'name': name, 'nric': nric, 'period': period, 'gross_income': '2000.00'},
                          **kw)

    def epf(self, name=MOTHER, nric=MOTHER_NRIC, figure='250.00', date='31/10/2026', figures=None, **kw):
        """An EPF read as the reader stores it today: the two contribution totals (``figure`` in both). ``figures``
        replaces them, for the old combined field or a No. Majikan of zeros."""
        if figures is None:
            figures = {'employee_contribution_total': figure, 'employer_contribution_total': figure}
        return self.paper('epf', {'name': name, 'nric': nric, 'statement_date': date, **figures}, **kw)

    def fit(self, doc):
        return refile_lock.fit(ApplicantDocument.objects.get(pk=doc.pk))

    def fits(self, doc, name, number, member='mother'):
        return refile_lock.fits_person(ApplicantDocument.objects.get(pk=doc.pk), member, name, number)


class TestFitsPersonRows(_Case):
    """Design A, the person table: first yes or no wins."""

    def test_row_1_a_name_that_is_another_members_is_no(self):
        self.card()
        self.assertFalse(self.fits(self.slip(), FATHER, MOTHER_NRIC))       # ruling 1: row 1 before row 2
        self.assertFalse(self.fits(self.card(staged=True), STUDENT, MOTHER_NRIC))

    def test_row_2_an_ic_with_her_exact_number_fits_whatever_the_name(self):
        self.card()
        self.assertTrue(self.fits(self.card(staged=True), MANGLED, MOTHER_NRIC))

    def test_row_2_ruling_1_a_payslip_or_epf_with_her_exact_number_fits(self):
        self.card()
        self.assertTrue(self.fits(self.slip(), MANGLED, MOTHER_NRIC))
        self.assertTrue(self.fits(self.epf(), MANGLED, MOTHER_NRIC))

    def test_row_2_ruling_1_exact_only_and_not_for_an_str(self):
        self.card()
        self.assertFalse(self.fits(self.slip(), MANGLED, ONE_OFF))
        strp = self.paper('str', {'recipient_name': MANGLED, 'recipient_nric': MOTHER_NRIC})
        self.assertFalse(self.fits(strp, MANGLED, MOTHER_NRIC))

    def test_row_3_no_name_or_nothing_to_compare_with_is_no(self):
        self.card()
        self.assertFalse(self.fits(self.slip(), '', ONE_OFF))
        ApplicantDocument.objects.filter(application=self.app).delete()
        self._form(mother_name='')
        self.assertFalse(self.fits(self.slip(), MOTHER, MOTHER_NRIC))

    def test_row_4_a_name_that_fits_the_form_and_a_number_one_digit_off(self):
        self.card()
        self.assertTrue(self.fits(self.slip(), 'SAROJA', ONE_OFF))         # 'partial' fits the form
        self.assertTrue(self.fits(self.slip(), MOTHER, MOTHER_NRIC))

    def test_row_5_her_full_form_name_with_no_card(self):
        self.assertTrue(self.fits(self.card(staged=True), MOTHER, STRANGER_NRIC))

    def test_row_5_her_full_form_name_when_the_card_has_no_number(self):
        self.card(nric='')
        self.assertTrue(self.fits(self.slip(), MOTHER, STRANGER_NRIC))

    def test_row_5_her_full_form_name_when_the_card_is_somebody_elses(self):
        self.card(STRANGER, STRANGER_NRIC)
        self.assertTrue(self.fits(self.slip(), MOTHER, '000101-00-6006'))

    def test_row_6_her_full_form_name_and_no_number_on_a_paper_that_is_not_an_ic(self):
        self.card()
        self.assertTrue(self.fits(self.slip(), MOTHER, ''))
        self.assertFalse(self.fits(self.card(staged=True), MOTHER, ''))

    def test_row_7_a_name_that_fits_only_the_card_and_a_close_number(self):
        self._form(mother_name='MALA')                     # a nickname on the form
        self.card()
        self.assertTrue(self.fits(self.slip(), MOTHER, ONE_OFF))
        self.assertTrue(self.fits(self.slip(), MOTHER, MOTHER_NRIC))

    def test_row_8_a_foreign_parent_with_no_numbers(self):
        self._form(mother_name='MALA')
        self.card(nric='')
        self.assertTrue(self.fits(self.card(staged=True), MOTHER, ''))

    def test_row_9_her_name_with_another_number_is_no(self):
        self.card()
        self.assertFalse(self.fits(self.slip(), MOTHER, STRANGER_NRIC))

    def test_row_9_a_partial_name_with_no_number_to_confirm_it_is_no(self):
        self.card()
        self.assertFalse(self.fits(self.slip(), 'SAROJA', ''))

    def test_row_9_a_stranger_is_no(self):
        self.card()
        self.assertFalse(self.fits(self.slip(), STRANGER, STRANGER_NRIC))


class TestWhenTheRuleApplies(_Case):
    def test_before_the_lock_there_is_no_answer(self):
        self._status('interviewing')
        self.card()
        self.assertIsNone(self.fit(self.slip()))

    def test_a_live_row_has_no_answer(self):
        self.assertIsNone(self.fit(self.slip(staged=False)))

    def test_a_type_outside_the_table_has_no_answer(self):
        for doc_type in ('bank_statement', 'semester_result', 'higher_results', 'other', 'water_bill', 'photo'):
            with self.subTest(doc_type):
                self.assertIsNone(self.fit(self.paper(doc_type, {'name': STUDENT})))

    def test_qc_decided_is_held_and_pending(self):
        self.card()
        for status in ('recommended', 'rejected'):
            with self.subTest(status):
                self._status(status)
                self.assertEqual(self.fit(self.slip()), (False, 'pending'))

    def test_a_reopened_decision_is_not_locked(self):
        self._form(decision_reopened_at=timezone.now())
        self.assertIsNone(self.fit(self.slip()))


class TestFamilyIc(_Case):
    def setUp(self):
        super().setUp()
        self.card()

    def test_her_card_is_live(self):
        self.assertEqual(self.fit(self.card(staged=True)), LIVE)

    def test_not_read_yet_or_our_outage_is_pending(self):
        self.assertEqual(self.fit(self.card(staged=True, vision_run_at=None)), (False, 'pending'))
        down = self.card('', '', staged=True, vision_error='503 The service is currently unavailable.')
        self.assertEqual(self.fit(down), (False, 'pending'))

    def test_no_name_read_is_unreadable(self):
        self.assertEqual(self.fit(self.card('', MOTHER_NRIC, staged=True)), (False, 'unreadable'))

    def test_a_page_that_is_not_an_ic_or_a_sample_is_held(self):
        self.assertEqual(self.fit(self.card(staged=True, vision_fields={'authenticity': {'status': 'not_ic'}})), HELD)
        self.assertEqual(self.fit(self.card(staged=True, vision_fields={'authenticity': {'sample': True}})), HELD)

    def test_the_students_own_number_is_held(self):
        self.assertEqual(self.fit(self.card(MOTHER, STUDENT_NRIC, staged=True)), HELD)

    def test_a_strangers_card_is_held(self):
        self.assertEqual(self.fit(self.card(STRANGER, STRANGER_NRIC, staged=True)), HELD)


class TestOwnIc(_Case):
    def ic(self, name=STUDENT, nric=STUDENT_NRIC, **kw):
        kw.setdefault('vision_run_at', timezone.now())
        return self._row('ic', member='', vision_name=name, vision_nric=nric, **kw)

    def test_her_own_card_is_live(self):
        self.assertEqual(self.fit(self.ic()), LIVE)

    def test_an_outage_is_pending_not_ok(self):
        self.assertEqual(self.fit(self.ic('', '', vision_error='503 The service is currently unavailable.')),
                         (False, 'pending'))

    def test_another_number_or_name_is_held(self):
        self.assertEqual(self.fit(self.ic(nric=MOTHER_NRIC)), HELD)
        self.assertEqual(self.fit(self.ic(name=STRANGER)), HELD)

    def test_no_number_read_is_unreadable(self):
        self.assertEqual(self.fit(self.ic(nric='')), (False, 'unreadable'))


class TestPayslip(_Case):
    def setUp(self):
        super().setUp()
        self.card()

    def test_her_payslip_is_live(self):
        self.assertEqual(self.fit(self.slip()), LIVE)

    def test_not_read_is_pending(self):
        for verdict in ('', 'review_manually'):
            with self.subTest(verdict):
                self.assertEqual(self.fit(self.slip(verdict=verdict)), (False, 'pending'))

    def test_a_bad_read_is_unreadable(self):
        for verdict in ('wrong_doc', 'unreadable', 'incomplete'):
            with self.subTest(verdict):
                self.assertEqual(self.fit(self.slip(verdict=verdict)), (False, 'unreadable'))

    def test_a_wrong_type_is_held(self):
        self.assertEqual(self.fit(self.slip(authenticity={'status': 'not_salary'})), HELD)

    def test_a_strangers_payslip_is_held(self):
        self.assertEqual(self.fit(self.slip(STRANGER, STRANGER_NRIC)), HELD)


class TestEpf(_Case):
    def setUp(self):
        super().setUp()
        self.card()

    def test_her_epf_is_live(self):
        self.assertEqual(self.fit(self.epf()), LIVE)

    def test_no_contribution_figure_is_unreadable(self):
        self.assertEqual(self.fit(self.epf(figure='')), (False, 'unreadable'))
        self.assertEqual(self.fit(self.epf(figures={})), (False, 'unreadable'))

    def test_the_readers_contribution_totals_are_a_figure(self):
        """The reader stores employee_contribution_total / employer_contribution_total, not the old combined field."""
        self.assertEqual(self.fit(self.epf(figures={'employee_contribution_total': '330.00'})), LIVE)
        self.assertEqual(self.fit(self.epf(figures={'employer_contribution_total': '390.00'})), LIVE)
        self.assertEqual(self.fit(self.epf(figures={'employee_contribution_total': '330.00',
                                                    'employer_contribution_total': '390.00'})), LIVE)

    def test_the_old_combined_figure_still_fits(self):
        self.assertEqual(self.fit(self.epf(figures={'avg_monthly_contribution': '250.00'})), LIVE)
        self.assertEqual(self.fit(self.epf(figures={'monthly_contribution': '250.00'})), LIVE)

    def test_a_zero_figure_is_a_fact_and_fits(self):
        """No. Majikan 000000000: the statement proves no employer, a salary of 0.0. That is read, not unreadable."""
        self.assertEqual(self.fit(self.epf(figures={'employer_number': '000000000'})), LIVE)
        self.assertEqual(self.fit(self.epf(figures={'employer': '000000000'})), LIVE)

    def test_not_read_is_pending(self):
        self.assertEqual(self.fit(self.epf(verdict='')), (False, 'pending'))

    def test_a_suspect_epf_is_held(self):
        self.assertEqual(self.fit(self.epf(authenticity={'status': 'suspect'})), HELD)

    def test_a_strangers_epf_is_held(self):
        self.assertEqual(self.fit(self.epf(STRANGER, STRANGER_NRIC)), HELD)


class TestRuling3OlderPayMonth(_Case):
    def setUp(self):
        super().setUp()
        self.card()

    def test_an_older_month_than_her_live_payslip_is_held(self):
        self.slip(period='Oktober 2026', staged=False)
        self.assertEqual(self.fit(self.slip(period='Ogos 2026')), HELD)

    def test_an_older_epf_than_her_live_one_is_held(self):
        self.epf(date='31/10/2026', staged=False)
        self.assertEqual(self.fit(self.epf(date='31/07/2026')), HELD)

    def test_the_same_or_a_newer_month_is_live(self):
        self.slip(period='Oktober 2026', staged=False)
        self.assertEqual(self.fit(self.slip(period='Oktober 2026')), LIVE)
        self.assertEqual(self.fit(self.slip(period='November 2026')), LIVE)

    def test_a_month_not_read_on_either_paper_has_no_date_test(self):
        self.slip(period='Oktober 2026', staged=False)
        self.assertEqual(self.fit(self.slip(period='')), LIVE)
        ApplicantDocument.objects.filter(doc_type='salary_slip').delete()
        self.slip(period='', staged=False)
        self.assertEqual(self.fit(self.slip(period='Ogos 2026')), LIVE)

    def test_no_date_test_when_the_live_paper_is_not_hers(self):
        self.slip(STRANGER, STRANGER_NRIC, period='Oktober 2026', staged=False)
        self.assertEqual(self.fit(self.slip(period='Ogos 2026')), LIVE)


class TestStr(_Case):
    def setUp(self):
        super().setUp()
        self.card()

    def strp(self, name=MOTHER, nric=MOTHER_NRIC, status='Lulus', member='mother', year='', source='letter', **kw):
        return self.paper('str', {'recipient_name': name, 'recipient_nric': nric, 'status': status, 'year': year,
                                  'source_type': source}, member=member, **kw)

    def test_her_approved_str_is_live(self):
        self.assertEqual(self.fit(self.strp()), LIVE)

    def test_no_person_named_fits_any_member(self):
        self.assertEqual(self.fit(self.strp(member='')), LIVE)

    def test_not_read_is_pending(self):
        doc = self._row('str', vision_fields={})
        self.assertEqual(self.fit(doc), (False, 'pending'))

    def test_a_strangers_str_is_held(self):
        self.assertEqual(self.fit(self.strp(STRANGER, STRANGER_NRIC)), HELD)
        self.assertEqual(self.fit(self.strp(STRANGER, STRANGER_NRIC, member='')), HELD)

    def test_the_familys_own_rejected_str_is_live_and_mismatch(self):
        self.assertEqual(self.fit(self.strp(status='Ditolak')), (True, 'mismatch'))

    def test_a_strangers_rejected_str_is_held(self):
        self.assertEqual(self.fit(self.strp(STRANGER, STRANGER_NRIC, status='Ditolak')), HELD)

    def test_the_familys_own_not_approved_str_takes_an_empty_slot_as_on_base(self):
        for status in ('Permohonan Diterima', 'Dalam Proses Rayuan'):
            with self.subTest(status):
                self.assertEqual(self.fit(self.strp(status=status)), (True, 'mismatch'))
        self.assertEqual(self.fit(self.strp(status='Permohonan Diterima', member='')), (True, 'mismatch'))

    def test_a_live_approved_str_stays_live_over_a_later_not_approved_page(self):
        self.strp(staged=False)
        for status in ('Permohonan Diterima', 'Dalam Proses'):
            with self.subTest(status):
                self.assertEqual(self.fit(self.strp(status=status)), HELD)
                self.assertEqual(self.fit(self.strp(status=status, member='')), HELD)

    def test_a_strangers_not_approved_str_is_held(self):
        self.assertEqual(self.fit(self.strp(STRANGER, STRANGER_NRIC, status='Permohonan Diterima')), HELD)
        self.assertEqual(self.fit(self.strp(STRANGER, STRANGER_NRIC, status='Dalam Proses', member='')), HELD)

    def test_another_years_page_or_a_wrong_type_is_held_even_if_hers(self):
        for kw in ({'year': '2020'}, {'year': '2020', 'status': 'Ditolak'}, {'year': '2099'},
                   {'source': 'unknown'}):
            with self.subTest(**kw):
                self.assertEqual(self.fit(self.strp(**kw)), HELD)

    def test_an_unread_status_is_held_unreadable(self):
        self.assertEqual(self.fit(self.strp(status='')), (False, 'unreadable'))


class TestBirthCertificateAndGuardianship(_Case):
    def bc(self, child=STUDENT, *, mother=MOTHER, mother_nric=MOTHER_NRIC, father='', member='', **kw):
        return self.paper('birth_certificate', {'bc_child_name': child, 'bc_child_nric': STUDENT_NRIC,
                                                'bc_mother_name': mother, 'bc_mother_nric': mother_nric,
                                                'bc_father_name': father}, member=member, **kw)

    def ask(self, code, **params):
        from apps.scholarship.models import ResolutionItem
        ResolutionItem.objects.create(application=self.app, code=code, kind='doc', doc_type='birth_certificate',
                                      source='officer', status='open', params=params)
        return code

    def test_her_birth_certificate_is_live(self):
        self.card()
        self.assertEqual(self.fit(self.bc()), LIVE)
        self.assertEqual(self.fit(self.bc(father=FATHER)), LIVE)

    def test_the_father_row_does_not_count_when_nobody_is_named(self):
        self.card()
        self.assertEqual(self.fit(self.bc(father=STRANGER)), LIVE)
        self.assertEqual(self.fit(self.bc(father=STRANGER, request_code=self.ask('bc_none'))), LIVE)

    def test_a_closed_ask_naming_the_father_does_not_count(self):
        from apps.scholarship.models import ResolutionItem
        code = self.ask('bc_done', household_member='father')
        ResolutionItem.objects.filter(code=code).update(status='resolved')
        self.card()
        self.assertEqual(self.fit(self.bc(father=STRANGER, request_code=code)), LIVE)

    def test_a_father_row_mismatch_holds_it_when_the_father_is_named(self):
        self.card()
        self.assertEqual(self.fit(self.bc(father=STRANGER, member='father')), HELD)
        self.assertEqual(self.fit(self.bc(father=STRANGER, request_code=self.ask('bc_f', household_member='father'))),
                         HELD)

    def test_the_father_row_does_not_count_when_only_the_mother_is_named(self):
        self.card()
        self.assertEqual(self.fit(self.bc(father=STRANGER, member='mother')), LIVE)
        self.assertEqual(self.fit(self.bc(father=STRANGER, request_code=self.ask('bc_m', household_member='mother'))),
                         LIVE)

    def test_a_mother_row_mismatch_holds_it_whoever_is_named(self):
        self.card()
        for member in ('', 'mother', 'father'):
            with self.subTest(member=member):
                self.assertFalse(self.fit(self.bc(mother=STRANGER, mother_nric=STRANGER_NRIC, member=member))[0])

    def test_another_childs_certificate_is_held(self):
        self.card()
        self.assertEqual(self.fit(self.bc(child=STRANGER))[0], False)

    def test_a_suspect_certificate_is_held(self):
        self.card()
        self.assertEqual(self.fit(self.bc(authenticity={'status': 'suspect'})), HELD)

    def test_her_guardianship_letter_is_live(self):
        self.card(GUARDIAN, GUARDIAN_NRIC, member='guardian')
        doc = self.paper('guardianship_letter', {'guardian_name': GUARDIAN, 'guardian_nric': GUARDIAN_NRIC,
                                                  'ward_name': STUDENT}, member='')
        self.assertEqual(self.fit(doc), LIVE)

    def test_a_letter_for_another_ward_is_held(self):
        doc = self.paper('guardianship_letter', {'guardian_name': GUARDIAN, 'guardian_nric': GUARDIAN_NRIC,
                                                  'ward_name': STRANGER}, member='')
        self.assertEqual(self.fit(doc)[0], False)


class TestResultsSlipAndOffer(_Case):
    SUBJECTS = ('BAHASA MELAYU', 'BAHASA INGGERIS', 'MATEMATIK', 'SEJARAH')

    def results(self, name=STUDENT, verdict='ok'):
        return self.paper('results_slip', {'candidate_name': name, '_debug_rows': ['JUMLAH MATA PELAJARAN : EMPAT'],
                                           'results': [{'subject': s, 'grade': 'A'} for s in self.SUBJECTS]},
                          verdict=verdict, member='')

    def offer(self, name=STUDENT, **kw):
        return self.paper('offer_letter', {'candidate_name': name, 'candidate_nric': STUDENT_NRIC,
                                           'institution': 'UNIVERSITI CONTOH', 'programme': 'IJAZAH SARJANA MUDA',
                                           'is_official_offer': True}, member='', **kw)

    def test_her_results_slip_is_live(self):
        self.assertEqual(self.fit(self.results()), LIVE)

    def test_a_slip_in_another_name_is_held(self):
        self.assertEqual(self.fit(self.results(STRANGER, verdict='name_mismatch')), HELD)

    def test_her_offer_letter_is_live(self):
        self.assertEqual(self.fit(self.offer()), LIVE)

    def test_a_not_genuine_offer_is_held(self):
        self.assertEqual(self.fit(self.offer(authenticity={'status': 'not_offer_letter'})), HELD)

    def test_an_offer_in_another_name_is_held(self):
        self.assertEqual(self.fit(self.offer(STRANGER)), HELD)


class TestSupportLetter(_Case):
    """Ruling 4: the support letter's read stores ``name`` and ``nric`` (``vision/schemas.py``), so the
    person column is ``fits_person``."""

    def letter(self, name=MOTHER, nric='', verdict='ok'):
        return self.paper('income_support_doc', {'name': name, 'nric': nric, 'amount': '1200',
                                                 'issuer': 'KETUA KAMPUNG'}, verdict=verdict)

    def test_her_letter_is_live(self):
        self.card()
        self.assertEqual(self.fit(self.letter()), LIVE)

    def test_a_strangers_letter_is_held(self):
        self.card()
        self.assertEqual(self.fit(self.letter(STRANGER, STRANGER_NRIC)), HELD)

    def test_not_read_is_pending_and_a_blank_read_unreadable(self):
        self.assertEqual(self.fit(self.letter(verdict='')), (False, 'pending'))
        self.assertEqual(self.fit(self.letter(verdict='wrong_doc')), (False, 'unreadable'))


class TestStamp(_Case):
    def test_the_answer_is_written_on_the_row(self):
        self.card()
        doc = self.slip(read_plan={'staged': True})
        self.assertEqual(refile_lock.stamp(doc), LIVE)
        doc.refresh_from_db()
        mark = doc.read_plan[refile_lock.AFTER_LOCK]
        self.assertEqual((mark['live'], mark['verdict'], mark['type']), (True, OK, 'salary_slip'))
        self.assertEqual(mark['read_at'], doc.vision_fields_run_at.isoformat())
        self.assertTrue(doc.read_plan['staged'])

    def test_no_answer_clears_an_old_stamp(self):
        doc = self.slip(read_plan={'staged': True, refile_lock.AFTER_LOCK: {'live': False}})
        self._status('interviewing')
        self.assertIsNone(refile_lock.stamp(doc))
        doc.refresh_from_db()
        self.assertEqual(doc.read_plan, {'staged': True})

    def test_the_read_time_is_compared_as_a_time_not_as_text(self):
        # 2b-2 ruling R2: the same read written naive (the site's zone) or in another zone is the same read.
        from datetime import timedelta
        from zoneinfo import ZoneInfo
        self.card()
        doc = self.slip()
        refile_lock.stamp(doc)
        doc.refresh_from_db()
        when = doc.vision_fields_run_at
        local = timezone.localtime(when)
        for label, stored, valid in (
                ('as written', when.isoformat(), True),
                ('naive, in the site zone', local.replace(tzinfo=None).isoformat(), True),
                ('aware, another zone', when.astimezone(ZoneInfo('America/New_York')).isoformat(), True),
                ('a second later', (when + timedelta(seconds=1)).isoformat(), False),
                ('naive, a second later', (local + timedelta(seconds=1)).replace(tzinfo=None).isoformat(), False),
                ('not a time', 'yesterday', False),
                ('empty', '', False),
                ('missing', None, False)):
            with self.subTest(label):
                plan = dict(doc.read_plan)
                plan[refile_lock.AFTER_LOCK] = {**plan[refile_lock.AFTER_LOCK], 'read_at': stored}
                if stored is None:
                    plan[refile_lock.AFTER_LOCK].pop('read_at')
                ApplicantDocument.objects.filter(pk=doc.pk).update(read_plan=plan)
                answer = refile_lock.stamped(ApplicantDocument.objects.get(pk=doc.pk))
                self.assertEqual(answer is not None, valid)

    def test_no_answer_and_no_stamp_writes_nothing(self):
        self._status('interviewing')
        doc = self.slip()
        self.assertIsNone(refile_lock.stamp(doc))
        doc.refresh_from_db()
        self.assertIsNone(doc.read_plan)
