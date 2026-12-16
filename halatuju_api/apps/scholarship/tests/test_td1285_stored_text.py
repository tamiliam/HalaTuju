"""TD-1285: a stored value that is not text (a number, a list) must not crash the checks the case page
serves. FIGURES (the STR year, a CGPA) read through ``figure_text``: a number gives exactly what the same
figure as text gives. IDENTITY text (a name, an IC or certificate number, an address, a status, an issuer,
a kind) reads through ``stored_text``: a non-text value is NOT READ (the same answer as a blank), never
``str(value)``, so an IC stored as a number (its leading zero lost) is never shown or name-checked as
text. A birth certificate's IC numbers are the exception: they are SCORED raw, as the decision scores
them (request #78: one scoring). All names and numbers are invented."""
import datetime
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.utils import timezone

from apps.scholarship import academic_engine
from apps.scholarship.income_engine import doc_checks, identity_checks as ic, str_route, utilities
from apps.scholarship.income_engine.match_bands import AMBER, RED
from apps.scholarship.stored_figure import stored_text

_IC_DIGITS = '012345678901'          # an IC that starts with 0
_IC_AS_NUMBER = 12345678901          # the same IC stored as a number: the leading zero is gone
_SUBMITTED = timezone.make_aware(datetime.datetime(2026, 3, 1, 12, 0))
_NOT_TEXT = (_IC_AS_NUMBER, 7.5, ['ALI'], {'a': 1})


def _doc(doc_type, application=None, verdict='ok', top=None, **fields):
    vf = {'student_verdict': verdict, 'fields': fields, **(top or {})}
    return SimpleNamespace(doc_type=doc_type, application=application or SimpleNamespace(),
                           vision_fields=vf, household_member='', pk=None)


def _app(**kw):
    base = dict(income_earner='father', income_route='str', profile_completed_at=_SUBMITTED, status='submitted',
                profile=SimpleNamespace(name='ANIS A/P RAMU', nric='050101-10-1234', school='SMK BUKIT INDAH'))
    return SimpleNamespace(**{**base, **kw})


def _father_card():
    return SimpleNamespace(vision_name='RAMU A/L MUNIANDY', vision_nric=_IC_DIGITS, vision_fields={})


def _str_doc(**fields):
    return _doc('str', application=_app(), **fields)


def _str_check(card=None, **fields):
    with mock.patch.object(str_route, '_member_ic_doc', side_effect=lambda app, m: card if m == 'father' else None), \
            mock.patch.object(str_route, 'chain_verified_earner', return_value=False):
        return str_route._read_str_check(_str_doc(**fields))


def _served_str_check(**fields):
    """The case page's ``get_str_check``, end to end, with no household card on file."""
    from apps.scholarship import link_display
    from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
    with mock.patch.object(str_route, '_member_ic_doc', return_value=None), \
            mock.patch.object(str_route, 'chain_verified_earner', return_value=False), \
            mock.patch.object(link_display, '_member_ic_doc', return_value=None):
        return ApplicantDocumentSerializer().get_str_check(_str_doc(**fields))


_LETTER = {'recipient_name': 'RAMU A/L MUNIANDY', 'status': 'Lulus', 'source_type': 'letter'}


class StoredTextTests(SimpleTestCase):
    def test_text_is_trimmed(self):
        self.assertEqual(stored_text('  RAMU A/L MUNIANDY '), 'RAMU A/L MUNIANDY')

    def test_anything_not_text_is_not_read(self):
        for v in (None, '', 0, 1, _IC_AS_NUMBER, 3.45, True, False, [], ['ALI'], {}, {'a': 1}):
            self.assertEqual(stored_text(v), '', repr(v))


class StrYearTests(SimpleTestCase):
    """The money path: a numeric STR year reaches ``_str_currency`` as its text."""

    def test_this_year_as_a_number_is_current_like_the_text(self):
        n, t = _str_check(year=2026, **_LETTER), _str_check(year='2026', **_LETTER)
        self.assertEqual(n, t)
        self.assertEqual((n['year'], n['current_status']), ('2026', 'current'))

    def test_an_earlier_and_a_later_year_as_numbers(self):
        for number, text, state in ((2025, '2025', 'stale'), (2027, '2027', 'future'), (2026.0, '2026', 'current')):
            n, t = _str_check(year=number, **_LETTER), _str_check(year=text, **_LETTER)
            self.assertEqual((n['current_status'], t['current_status']), (state, state), number)

    def test_a_zero_year_stays_blank_as_before(self):
        n, t = _str_check(year=0, **_LETTER), _str_check(year='', **_LETTER)
        self.assertEqual(n, t)
        self.assertEqual(n['current_status'], 'unconfirmed')

    def test_served_through_get_str_check(self):
        n, t = _served_str_check(year=2026, **_LETTER), _served_str_check(year='2026', **_LETTER)
        self.assertEqual(n, t)
        self.assertEqual((n['year'], n['current_status']), ('2026', 'current'))

    def test_proof_quality_ranks_the_number_like_the_text(self):
        with mock.patch.object(str_route, '_member_ic_doc', return_value=None), \
                mock.patch.object(str_route, 'chain_verified_earner', return_value=False):
            n = str_route.str_proof_quality(_str_doc(year=2026, **_LETTER))
            t = str_route.str_proof_quality(_str_doc(year='2026', **_LETTER))
        self.assertEqual(n, t)


class StrIdentityTests(SimpleTestCase):
    """A non-text recipient name / NRIC / status / source is NOT READ, never a match."""

    def test_a_numeric_nric_is_never_a_match(self):
        chk = _str_check(card=_father_card(), recipient_nric=_IC_AS_NUMBER, year='2026', status='Lulus',
                         source_type='letter')
        self.assertEqual((chk['nric'], chk['nric_status']), ('', 'no_ref'))
        self.assertEqual(chk, _str_check(card=_father_card(), year='2026', status='Lulus', source_type='letter'))

    def test_a_non_text_name_is_not_read(self):
        for v in _NOT_TEXT:
            chk = _str_check(card=_father_card(), recipient_name=v, year='2026', status='Lulus')
            self.assertEqual((chk['name'], chk['name_status']), ('', 'no_ref'), repr(v))

    def test_a_non_text_status_reads_as_a_blank_status(self):
        n = _str_check(status=1, year='2026', source_type='letter')
        self.assertEqual(n, _str_check(year='2026', source_type='letter'))
        self.assertEqual(n['current_status'], 'unreadable')

    def test_a_non_text_source_reads_as_a_blank_source(self):
        n = _str_check(source_type=3, year='2026', status='Lulus')
        self.assertEqual(n, _str_check(year='2026', status='Lulus'))
        with mock.patch.object(str_route, '_member_ic_doc', return_value=None), \
                mock.patch.object(str_route, 'chain_verified_earner', return_value=False):
            self.assertEqual(str_route.str_proof_quality(_str_doc(source_type=3, year='2026', status='Lulus')),
                             str_route.str_proof_quality(_str_doc(year='2026', status='Lulus')))

    def test_household_card_hit_ignores_a_numeric_nric(self):
        with mock.patch.object(str_route, '_member_ic_doc', return_value=_father_card()):
            self.assertFalse(str_route.str_recipient_hits_a_household_card(
                _str_doc(recipient_nric=_IC_AS_NUMBER, recipient_name=['RAMU'])))


class IncomeIdentityTests(SimpleTestCase):
    def test_proof_identity_numeric_nric_is_blank(self):
        self.assertEqual(ic.proof_identity(_doc('str', recipient_name='RAMU', recipient_nric=_IC_AS_NUMBER)),
                         ('str', 'RAMU', ''))
        self.assertEqual(ic.proof_identity(_doc('epf', name=['X'], nric=_IC_DIGITS)), ('epf', '', _IC_DIGITS))

    def test_income_proof_numeric_nric_is_not_a_match(self):
        def run(**fields):
            with mock.patch.object(ic, '_proof_member', return_value='father'), \
                    mock.patch.object(ic, '_member_ic_doc', return_value=_father_card()), \
                    mock.patch.object(ic, 'chain_verified_earner', return_value=False), \
                    mock.patch('apps.scholarship.income_declaration.approval_missing', return_value=[]):
                return ic.student_income_proof_check(_doc('epf', **fields))
        n = run(name=4, nric=_IC_AS_NUMBER)
        self.assertEqual((n['name'], n['nric'], n['name_status'], n['nric_status']), ('', '', 'no_ref', 'no_ref'))
        self.assertEqual(n, run())

    def test_bc_parent_identity_numeric_is_blank(self):
        bc = _doc('birth_certificate', bc_child_name='ANIS A/P RAMU', bc_father_name=5, bc_father_nric=_IC_AS_NUMBER)
        with mock.patch.object(ic, '_bc_doc', return_value=bc), mock.patch.object(ic, '_bc_anchorable', return_value=True):
            self.assertEqual(ic._bc_parent_identity(_app(), 'father'), ('', ''))
            self.assertFalse(ic.chain_verified_earner(_app(), 'father', proof=('epf', 'RAMU', _IC_DIGITS)))

    def test_doc_person_name_and_support_letter(self):
        self.assertEqual(ic._doc_person_name(_doc('str', recipient_name=9)), '')
        self.assertEqual(ic._doc_person_name(_doc('epf', name=['RAMU'])), '')
        letter = _doc('income_support_doc', name=7, nric=_IC_AS_NUMBER)
        chk = {'member': 'father', 'name': 'RAMU A/L MUNIANDY', 'nric': _IC_DIGITS}
        cluster = mock.Mock(**{'first.return_value': letter})
        with mock.patch.object(ic, '_cluster_docs', return_value=cluster):
            out = ic.support_letter_proof(_doc('parent_ic'), chk)
        self.assertEqual((out['proof_name_status'], out['proof_nric_status']), ('no_ref', 'no_ref'))


class UtilityTests(SimpleTestCase):
    def _run(self, **fields):
        with mock.patch.object(utilities, 'utility_reasonable', return_value={'status': 'unknown', 'detail': ''}), \
                mock.patch.object(utilities, 'live_docs', return_value=[]), \
                mock.patch.object(utilities, '_roster_candidates', return_value=[]):
            return utilities.utility_check(_doc('water_bill', application=_app(), **fields))

    def test_numeric_name_and_address_read_as_blank(self):
        n = self._run(name=12, address=45, amount='85.40')
        self.assertEqual((n['name'], n['address']), ('', ''))
        self.assertEqual(n, self._run(amount='85.40'))

    def test_another_bill_with_a_numeric_holder_is_skipped(self):
        other = _doc('electricity_bill', name=77)
        with mock.patch.object(utilities, 'live_docs', side_effect=lambda app, dt: [other]):
            self.assertEqual(utilities._utility_holder_names(_app()), [])


class RelationshipDocTests(SimpleTestCase):
    def _bc(self, **fields):
        with mock.patch.object(doc_checks, '_member_ic_doc', return_value=None), \
                mock.patch.object(doc_checks, 'chain_verified_earner', return_value=False), \
                mock.patch.object(doc_checks, 'student_name_for_link', return_value='ANIS A/P RAMU'):
            return doc_checks.student_bc_check(_doc('birth_certificate', application=_app(), **fields))

    def test_bc_number_and_names_not_text_read_as_blank(self):
        named = {'bc_child_name': 'ANIS A/P RAMU', 'bc_father_name': 'RAMU'}
        n = self._bc(bc_number=1234567, bc_mother_name=8, bc_mother_nric=_IC_AS_NUMBER, **named)
        self.assertEqual((n['bc_number'], n['mother_name'], n['mother_nric']), ('', '', ''))
        self.assertEqual(n, self._bc(**named))

    def test_a_numeric_mother_ic_gives_the_engine_word_the_decision_gives(self):
        """Request #78 (round 2 review): the ENGINE word `mother_status` (`student_bc_check`) scores a numeric
        mother IC from the raw value, as the decision does (`relationships.link_numbers` -> `match_bands._digits`).
        Only the engine word is in parity: the DRAWN Mother chip (`display_mother_status`, `bc_parent_word`) and
        the card's Relationship row read the text-only `mother_nric`, so they still judge on the name alone
        (TD-1301)."""
        from apps.scholarship.income_engine.match_bands import chip_status
        from apps.scholarship.income_engine.relationships import link_numbers, mother_link_rows
        card = SimpleNamespace(vision_name='KAMALA DEVI A/P SUPPIAH', vision_nric='801231105678', vision_fields={})
        f = {'bc_child_name': 'ANIS A/P RAMU', 'bc_child_nric': '050101101234', 'bc_father_name': 'RAMU',
             'bc_mother_name': 'SITI BINTI AHMAD', 'bc_mother_nric': 801231105678}
        app = _app(income_earner='mother')
        with mock.patch.object(doc_checks, '_member_ic_doc', side_effect=lambda a, m: card if m == 'mother' else None), \
                mock.patch.object(doc_checks, 'chain_verified_earner', return_value=False), \
                mock.patch.object(doc_checks, 'student_name_for_link', return_value='ANIS A/P RAMU'):
            chip = doc_checks.student_bc_check(_doc('birth_certificate', application=app, **f))
        decision = mother_link_rows(f['bc_child_name'], f['bc_mother_name'], 'ANIS A/P RAMU', card.vision_name,
                                    link_numbers(app, bc_fields=f, ic_nric=card.vision_nric))
        self.assertEqual(chip['mother_status'], chip_status(decision['parent']))
        self.assertEqual(chip['mother_status'], 'check_name')   # the same number, spelt differently
        self.assertEqual(chip['mother_nric'], '')               # shown: a number is not read as text

    def test_a_certificate_with_only_non_text_values_is_unreadable_like_a_blank_one(self):
        n = self._bc(bc_child_name=1, bc_child_nric=_IC_AS_NUMBER, bc_father_name=2)
        self.assertTrue(n['unreadable'])
        self.assertTrue(doc_checks.relationship_doc_unreadable(
            _doc('guardianship_letter', guardian_nric=_IC_AS_NUMBER, guardian_name=['X'])))

    def test_looks_like_with_numeric_child_nric_and_father_name(self):
        rows = {'child': {'band': RED}, 'parent': {'band': AMBER}}
        with mock.patch.object(doc_checks, '_member_ic_doc', return_value=None):
            n = doc_checks._bc_looks_like(_app(), rows, {'bc_child_name': 'X', 'bc_child_nric': _IC_AS_NUMBER,
                                                         'bc_father_name': 3}, None)
            t = doc_checks._bc_looks_like(_app(), rows, {'bc_child_name': 'X'}, None)
        self.assertEqual(n, t)

    def test_guardianship_non_text_values_read_as_blank(self):
        def run(**fields):
            with mock.patch.object(doc_checks, '_member_ic_doc', return_value=None), \
                    mock.patch.object(doc_checks, 'student_name_for_link', return_value='ANIS A/P RAMU'):
                return doc_checks.student_guardianship_check(_doc('guardianship_letter', application=_app(), **fields))
        n = run(guardian_name=1, guardian_nric=_IC_AS_NUMBER, ward_name=['ANIS'], doc_kind=4)
        self.assertEqual(n, run())

    def test_support_letter_name_issuer_kind(self):
        n = doc_checks.student_income_support_check(_doc('income_support_doc', name=1, issuer=2, kind=3, amount='900'))
        t = doc_checks.student_income_support_check(_doc('income_support_doc', amount='900'))
        self.assertEqual(n, t)


class AcademicTests(SimpleTestCase):
    def _leaving(self, **fields):
        return academic_engine.student_school_leaving_check(
            _doc('school_leaving_cert', application=_app(), **fields))

    def test_school_leaving_non_text_values_read_as_blank(self):
        n = self._leaving(name=1, nric=_IC_AS_NUMBER, school=2, kelakuan=3, activities=['PENGAWAS'])
        self.assertEqual(n, self._leaving())
        self.assertEqual(n['nric_status'], 'no_ref')

    def test_semester_numeric_name_and_nric_are_not_read(self):
        doc = _doc('semester_result', application=_app(), name=5, nric=50101101234, cgpa='3.45')
        n = academic_engine.semester_check(doc)
        self.assertEqual((n['name_status'], n['nric_status']), ('no_ref', 'no_ref'))

    def test_semester_reader_cgpa_status_number_matches_text(self):
        def run(cgpa):
            top = {'semester_reader_version': '1.2.0'}
            doc = _doc('semester_result', application=_app(), top=top, cgpa=cgpa, semester_cgpa_state='read',
                       semester_doc_kind='semester_result', name='ANIS A/P RAMU', nric='050101-10-1234')
            return academic_engine.semester_check(doc)
        n, t = run(3.45), run('3.45')
        self.assertEqual(n, t)
        self.assertEqual(n['cgpa_status'], 'read')
        self.assertEqual(run(0), run(''))
