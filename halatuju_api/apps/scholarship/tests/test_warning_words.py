"""TD-861: staff read plain words in the AI notes, never a field key. Display only; the stored read is untouched."""
import copy

from django.test import SimpleTestCase, TestCase

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.offer_reader import LATER_FIELDS
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.factories import make_application, make_cohort, make_student
from apps.scholarship.vision import warning_topics as wt
from apps.scholarship.vision.schemas import _FIELD_SCHEMAS
from apps.scholarship.vision.warning_words import FIELD_WORDS, plain_warnings

READERS = ('water_bill', 'electricity_bill', 'salary_slip', 'epf', 'str', 'offer_letter')


def _keys(doc_type):
    return [k for k in _FIELD_SCHEMAS[doc_type]['properties'] if k not in ('warnings', wt.KEY)]


class EveryReaderFieldReadsAsWordsTests(SimpleTestCase):
    def test_each_reader_key_comes_out_with_no_underscore(self):
        for doc_type in READERS:
            for key in _keys(doc_type):
                with self.subTest(reader=doc_type, key=key):
                    out = plain_warnings([f'{key} is missing'])[0]
                    self.assertNotIn('_', out)
                    self.assertTrue(out.endswith(' is missing'))
                    if '_' in key:
                        self.assertEqual(out, f'{FIELD_WORDS[key]} is missing')

    def test_the_offer_later_fields_are_covered_too(self):
        for key in LATER_FIELDS:
            with self.subTest(key=key):
                self.assertNotIn('_', plain_warnings([f'{key} is missing'])[0])
                if '_' in key:
                    self.assertIn(key, FIELD_WORDS)

    def test_the_example_the_owner_saw(self):
        self.assertEqual(plain_warnings(['candidate_nric is missing']), ['IC number is missing'])


class PlainWarningsTests(SimpleTestCase):
    def test_an_unknown_key_loses_its_underscores(self):
        self.assertEqual(plain_warnings(['new_shiny_field_2 looks odd']), ['new shiny field 2 looks odd'])

    def test_a_note_with_no_key_is_unchanged(self):
        notes = ['The slip looks edited.', 'Name is blank', 'Total: RM1,200.00']
        self.assertEqual(plain_warnings(notes), notes)

    def test_length_and_order_are_kept_and_the_input_is_not_changed(self):
        notes = ['a note', 'candidate_nric is missing', '', 'reporting_date is blank']
        before = list(notes)
        out = plain_warnings(notes)
        self.assertEqual(notes, before)
        self.assertIsNot(out, notes)
        self.assertEqual(out, ['a note', 'IC number is missing', '', 'reporting date is blank'])

    def test_a_quoted_key_reads_as_plain_words(self):
        for note in ("'candidate_nric' is missing", '"candidate_nric" is missing', '`candidate_nric` is missing'):
            with self.subTest(note=note):
                self.assertEqual(plain_warnings([note]), ['IC number is missing'])

    def test_a_possessive_apostrophe_is_kept(self):
        self.assertEqual(plain_warnings(["candidate_nric's source is unclear"]), ["IC number's source is unclear"])

    def test_two_keys_in_one_note(self):
        self.assertEqual(plain_warnings(['candidate_name and candidate_nric are missing']),
                         ['candidate name and IC number are missing'])

    def test_the_applicant_and_the_str_recipient_read_differently(self):
        self.assertEqual(plain_warnings(['candidate_name is blank', 'recipient_name is blank']),
                         ['candidate name is blank', 'STR recipient name is blank'])
        self.assertNotEqual(plain_warnings(['candidate_nric is blank']), plain_warnings(['recipient_nric is blank']))

    def test_a_file_name_or_address_is_left_alone(self):
        for note in ('see bill_2026.pdf for details', 'see /files/water_bill/page', 'mail a_b@example.test',
                     'see https://example.test/some_path'):
            with self.subTest(note=note):
                self.assertEqual(plain_warnings([note]), [note])

    def test_a_key_before_a_full_stop_still_reads_as_words(self):
        self.assertEqual(plain_warnings(['Missing: candidate_nric.']), ['Missing: IC number.'])

    def test_empty_and_none(self):
        self.assertEqual(plain_warnings([]), [])
        self.assertEqual(plain_warnings(None), [])

    def test_a_non_string_item_is_kept(self):
        self.assertEqual(plain_warnings([None, 3, 'candidate_nric is missing']), [None, 3, 'IC number is missing'])


class ServedPayloadTests(TestCase):
    RAW = ['candidate_nric is missing', 'The letter looks fine.']

    def setUp(self):
        self.app = make_application(cohort=make_cohort(), student=make_student())

    def doc(self, doc_type='offer_letter', vision_fields=None, path='test/doc'):
        return ApplicantDocument.objects.create(
            application=self.app, doc_type=doc_type, storage_path=path, content_type='image/jpeg',
            vision_fields=vision_fields if vision_fields is not None else {'warnings': list(self.RAW), 'fields': {}})

    def test_the_staff_payload_shows_words_and_the_stored_read_is_unchanged(self):
        doc = self.doc()
        stored = copy.deepcopy(doc.vision_fields)
        data = AdminApplicantDocumentSerializer(doc).data
        self.assertEqual(data['vision_fields']['warnings'], ['IC number is missing', 'The letter looks fine.'])
        self.assertEqual(doc.vision_fields, stored)
        self.assertEqual(doc.vision_fields['warnings'], self.RAW)
        doc.refresh_from_db()
        self.assertEqual(doc.vision_fields['warnings'], self.RAW)

    def test_the_student_payload_has_no_warnings(self):   # TD-848: the free text is never served to the student
        doc = self.doc()
        data = ApplicantDocumentSerializer(doc).data
        self.assertNotIn('warnings', data['vision_fields'])

    def test_an_old_water_bill_note_reads_as_words_for_staff(self):
        doc = self.doc('water_bill', {'warnings': ['unpaid_balance is missing'], 'fields': {}}, 'test/bill')
        data = AdminApplicantDocumentSerializer(doc).data
        self.assertEqual(data['vision_fields']['warnings'], ['unpaid balance is missing'])

    def test_a_non_list_warnings_value_is_served_untouched_for_staff(self):
        for stored in ('candidate_nric is missing', {'a_key': 'candidate_nric is missing'}):
            with self.subTest(stored=type(stored).__name__):
                doc = self.doc('water_bill' if isinstance(stored, str) else 'electricity_bill',
                               {'warnings': stored, 'fields': {}}, f'test/{type(stored).__name__}')
                data = AdminApplicantDocumentSerializer(doc).data
                self.assertEqual(data['vision_fields']['warnings'], stored)
                self.assertEqual(doc.vision_fields['warnings'], stored)

    def test_the_new_step_does_not_mutate_a_shared_nested_warning_item(self):
        nested = {'text': 'candidate_nric is missing', 'tags': ['recipient_name']}
        doc = self.doc(vision_fields={'warnings': ['candidate_nric is missing', nested, 7, None], 'fields': {}})
        before = copy.deepcopy(doc.vision_fields)
        AdminApplicantDocumentSerializer(doc).data
        self.assertEqual(doc.vision_fields, before)
        self.assertEqual(nested, {'text': 'candidate_nric is missing', 'tags': ['recipient_name']})

    def test_a_document_with_no_warnings_is_served_as_before(self):
        doc = self.doc(vision_fields={'warnings': [], 'fields': {}})
        student = ApplicantDocumentSerializer(doc).data['vision_fields']
        self.assertEqual(AdminApplicantDocumentSerializer(doc).data['vision_fields'], {**student, 'warnings': []})   # TD-848

    def test_a_salary_slip_keeps_its_topics_and_the_declaration_filter(self):
        raw = ['No employer name is shown', 'gross_income is blank', 'The amount looks altered']
        topics = ['employer_missing', 'other', 'altered']
        vf = {'authenticity': {'doc_seen': 'declaration'}, 'capture': 'ai', 'fields': {},
              'warnings': list(raw), wt.KEY: list(topics)}
        doc = self.doc('salary_slip', vf, 'test/slip')
        data = AdminApplicantDocumentSerializer(doc).data
        self.assertNotIn(wt.KEY, data['vision_fields'])                    # never served
        self.assertEqual(data['vision_fields']['warnings'],
                         ['gross income is blank', 'The amount looks altered'])    # filter still runs, words shown
        self.assertEqual(doc.vision_fields[wt.KEY], topics)                # stored topics untouched
        self.assertEqual(doc.vision_fields['warnings'], raw)

    def test_a_salary_slip_not_seen_as_a_declaration_keeps_every_note_in_order(self):
        raw = ['gross_income is blank', 'The pay slip looks edited.']
        vf = {'authenticity': {'doc_seen': 'payslip'}, 'capture': 'ai', 'fields': {},
              'warnings': list(raw), wt.KEY: ['gross_missing', 'altered']}
        doc = self.doc('salary_slip', vf, 'test/slip')
        data = AdminApplicantDocumentSerializer(doc).data
        self.assertEqual(data['vision_fields']['warnings'], ['gross income is blank', 'The pay slip looks edited.'])
