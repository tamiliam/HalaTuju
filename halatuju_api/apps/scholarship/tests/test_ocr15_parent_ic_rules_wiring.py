"""OCR-15 phase 2 (part A): ``run_vision_for_document`` asks the AI about a PARENT's card only when
one of its own free checks fails (``vision.parent_ic_checks``), never because the card differs from
the STUDENT's profile. The student's own card keeps its rules. Every AI call is mocked; every number
and name is made up."""
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.scholarship import vision
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import create_document, make_application, make_student
from apps.scholarship.vision import ic as vision_ic
from apps.scholarship.vision.parent_ic_checks import PARENT_IC_RULES_VERSION

_IMAGE = b'\xff\xd8\xff\xe0 not a real jpeg, never decoded'
STUDENT_NRIC = '050101-14-1234'
FATHER_NRIC = '700101-14-5677'
MOTHER_NRIC = '720505-10-5688'


def _app(**kw):
    kw.setdefault('father_name', 'Kumar A/L Raju')
    kw.setdefault('mother_name', 'Saraswathy A/P Muthu')
    kw.setdefault('other_family_members', [])
    return make_application('profile_complete', income_route='salary', income_earner='father',
                            income_working_members=['father'],
                            student=make_student(nric=STUDENT_NRIC, name='Arun A/L Kumar'), **kw)


def _doc(app, doc_type, member):
    return create_document(application=app, doc_type=doc_type, household_member=member,
                           storage_path=f'test/{doc_type}/{ApplicantDocument.objects.count()}',
                           content_type='image/jpeg')


def _read(doc, *, nric, name, text=None, second=None):
    """Vision answers ``nric``/``name`` (and ``text`` as the card's text); the mocked Gemini answers
    ``second``. Returns (the saved doc, the Gemini mock)."""
    ocr = {'nric': nric, 'name': name, 'address': '', 'error': None}

    def fake_extract(image, content_type='', *, text_out=None):
        if text_out is not None:
            text_out.append(text if text is not None else f'{nric}\n{name}\n')
        return dict(ocr)
    second = second or {'nric': nric, 'name': name, 'address': ''}
    with patch('apps.scholarship.vision._fetch_image_bytes', return_value=_IMAGE), \
            patch('apps.scholarship.vision.extract_mykad', side_effect=fake_extract), \
            patch('apps.scholarship.vision._gemini_ic_second_opinion', return_value=second) as g:
        vision.run_vision_for_document(doc)
    doc.refresh_from_db()
    return doc, g


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=True)
class AParentsCardThatPassesStandsFree(TestCase):

    def test_a_clean_fathers_card_never_asks_the_ai(self):
        doc, g = _read(_doc(_app(), 'parent_ic', 'father'), nric=FATHER_NRIC, name='KUMAR A/L RAJU')
        g.assert_not_called()
        self.assertEqual(doc.vision_nric, FATHER_NRIC)
        self.assertEqual(doc.vision_fields['capture'], 'deterministic')
        self.assertEqual(doc.vision_fields['parent_ic_rules'],
                         {'version': PARENT_IC_RULES_VERSION, 'failed': ''})

    def test_a_clean_mothers_card_never_asks_the_ai(self):
        doc, g = _read(_doc(_app(), 'parent_ic', 'mother'), nric=MOTHER_NRIC,
                       name='SARASWATHY A/P MUTHU')
        g.assert_not_called()
        self.assertEqual(doc.vision_fields['capture'], 'deterministic')


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=True)
class AParentsCardThatFailsAsksTheAI(TestCase):

    def _asks(self, member, failed, **read):
        doc, g = _read(_doc(read.pop('app', None) or _app(), 'parent_ic', member), **read)
        g.assert_called_once()
        self.assertEqual(doc.vision_fields['capture'], 'ai')
        self.assertEqual(doc.vision_fields['parent_ic_rules']['failed'], failed)
        return doc

    def test_a_bad_date(self):
        self._asks('father', 'bad_date', nric='701301-14-5677', name='KUMAR A/L RAJU')

    def test_the_students_own_card_in_the_parent_slot(self):
        self._asks('father', 'same_as_student', nric=STUDENT_NRIC, name='ARUN A/L KUMAR')

    def test_a_sibling_too_young(self):
        self._asks('father', 'parent_age', nric='950101-14-5677', name='KUMAR A/L RAJU')

    def test_an_even_number_on_a_fathers_card(self):
        self._asks('father', 'sex_vs_marker', nric='700101-14-5678', name='KUMAR A/L RAJU')

    def test_a_name_that_is_not_the_fathers(self):
        self._asks('father', 'name_mismatch', nric=FATHER_NRIC, name='SUBRAMANIAM A/L VELU')

    def test_no_reference_name_for_the_parent(self):
        self._asks('father', 'no_reference', app=_app(father_name=''), nric=FATHER_NRIC,
                   name='KUMAR A/L RAJU')

    def test_two_numbers_on_the_card(self):
        self._asks('father', 'several_numbers', nric=FATHER_NRIC, name='KUMAR A/L RAJU',
                   text=f'{FATHER_NRIC}\nKUMAR A/L RAJU\n{MOTHER_NRIC}\n')

    def test_a_fault_in_the_checks_asks_the_ai(self):
        with patch.object(vision_ic, '_parent_rules_failure', side_effect=RuntimeError('boom')):
            self._asks('father', 'error', nric=FATHER_NRIC, name='KUMAR A/L RAJU')


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=True)
class TheStudentsOwnCardIsUnchanged(TestCase):

    def test_the_students_card_keeps_its_rules_and_records_no_parent_outcome(self):
        doc, g = _read(_doc(_app(), 'ic', ''), nric=STUDENT_NRIC, name='ARUN A/L KUMAR')
        g.assert_not_called()
        self.assertNotIn('parent_ic_rules', doc.vision_fields)

    def test_the_students_card_that_differs_from_the_profile_still_asks(self):
        _, g = _read(_doc(_app(), 'ic', ''), nric='050101-14-1235', name='ARUN A/L KUMAR')
        g.assert_called_once()


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class TheFallbackSwitchStillWins(TestCase):

    def test_off_means_no_ai_even_for_a_failed_parent_card(self):
        _, g = _read(_doc(_app(), 'parent_ic', 'father'), nric='701301-14-5677', name='KUMAR A/L RAJU')
        g.assert_not_called()
