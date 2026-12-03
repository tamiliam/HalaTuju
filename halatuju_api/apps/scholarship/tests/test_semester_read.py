"""The semester reader (`vision/semester_read.py`, semester method Phase 1): what Gemini is shown (page 1
alone at high detail with its own text layer; pages 2 to 4 only when page 1 left the CGPA, programme or
semester blank), the guards on every answer, the merge (page 1 always wins), and the stamp.

Gemini is never called: the seam is patched, and every test counts the calls it made. Every value is
invented; the only PDFs are synthetic twins built in code (`test_offer_reader.text_pdf`)."""
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import vision
from apps.scholarship.tests.test_offer_reader import text_pdf
from apps.scholarship.vision import schemas
from apps.scholarship.vision import semester_read as sr

_SEAM = 'apps.scholarship.vision._call_gemini_json'
_JPEG = b'\xff\xd8\xff\xe0 synthetic jpeg'
FAKE_IC = '000000-00-0000'


def full(**over):
    """A complete page-1 answer, every value invented."""
    answer = {
        'name': 'TEST STUDENT ONE', 'semester_name_state': 'read',
        'nric': FAKE_IC, 'semester_nric_state': 'read',
        'student_no': 'S0000001', 'semester_student_no_state': 'read',
        'institution': 'TEST UNIVERSITY', 'semester_institution_state': 'text',
        'programme': 'DIPLOMA IN TESTING', 'semester': 'SEMESTER 2 2025/2026',
        'cgpa': '3.50', 'semester_cgpa_state': 'read', 'semester_cgpa_label': 'CGPA',
        'semester_cgpa_term': 'SEMESTER 2 2025/2026',
        'semester_doc_kind': 'semester_result', 'semester_capture': 'document', 'semester_cut_off': 'no',
        'warnings': [], '_model': 'test-model',
    }
    answer.update(over)
    return answer


class Seam:
    """The patched Gemini seam: answers in order, and keeps every call's arguments."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, prompt, schema, **kw):
        self.calls.append({'prompt': prompt, 'schema': schema, **kw})
        return self.answers.pop(0)


def read(seam, data=_JPEG, content_type='image/jpeg'):
    with mock.patch(_SEAM, side_effect=seam):
        return sr.read_semester(data, content_type)


class CallCountTests(SimpleTestCase):
    def test_one_call_when_page_1_has_everything(self):
        seam = Seam(full())
        ex = read(seam)
        self.assertEqual(len(seam.calls), 1)
        call = seam.calls[0]
        self.assertEqual(len(call['images']), 1)
        self.assertEqual(call['media_resolution'], 'MEDIA_RESOLUTION_HIGH')
        self.assertTrue(call['with_model'])
        self.assertIs(call['schema'], schemas.SEMESTER_SCHEMA)
        self.assertEqual(ex['error'], '')
        self.assertEqual(ex['fields']['cgpa'], '3.50')
        self.assertEqual(ex['semester_reader_version'], sr.SEMESTER_READER_VERSION)
        self.assertEqual(ex['semester_reader_inputs']['calls'],
                         [{'part': 'page_1', 'model': 'test-model', 'error': ''}])

    def test_one_page_photo_never_makes_a_second_call(self):
        seam = Seam(full(cgpa='', semester_cgpa_state='not_printed'))
        ex = read(seam)
        self.assertEqual(len(seam.calls), 1)
        self.assertEqual(ex['fields']['semester_cgpa_state'], 'not_printed')

    def test_pdf_with_everything_on_page_1_makes_one_call(self):
        seam = Seam(full())
        read(seam, text_pdf(['PAGE ONE', 'PAGE TWO', 'PAGE THREE']), 'application/pdf')
        self.assertEqual(len(seam.calls), 1)
        self.assertEqual(len(seam.calls[0]['images']), 1)

    def test_second_call_only_when_page_1_left_cgpa_blank_and_page_1_wins(self):
        later = {'programme': 'ANOTHER PROGRAMME', 'semester': 'ANOTHER TERM', 'cgpa': '3.20',
                 'semester_cgpa_state': 'read', 'semester_cgpa_label': 'PNGK', 'semester_cgpa_term': 'SEM 3',
                 '_model': 'test-model'}
        seam = Seam(full(cgpa='', semester_cgpa_state='not_printed'), later)
        ex = read(seam, text_pdf(['PAGE ONE', 'PAGE TWO', 'PAGE THREE', 'PAGE FOUR', 'PAGE FIVE']),
                  'application/pdf')
        self.assertEqual(len(seam.calls), 2)
        second = seam.calls[1]
        self.assertEqual(len(second['images']), 3)                  # pages 2 to 4 only
        self.assertIsNone(second['media_resolution'])               # default detail
        self.assertIs(second['schema'], schemas.SEMESTER_LATER_SCHEMA)
        fields = ex['fields']
        self.assertEqual(fields['programme'], 'DIPLOMA IN TESTING')  # page 1 wins
        self.assertEqual(fields['semester'], 'SEMESTER 2 2025/2026')
        self.assertEqual((fields['cgpa'], fields['semester_cgpa_state'], fields['semester_cgpa_label'],
                          fields['semester_cgpa_term']), ('3.20', 'read', 'PNGK', 'SEM 3'))
        self.assertEqual([c['part'] for c in ex['semester_reader_inputs']['calls']], ['page_1', 'later_pages'])
        self.assertEqual(ex['semester_reader_inputs']['pages'], 4)
        self.assertEqual(ex['semester_reader_inputs']['pages_in_file'], 5)

    def test_second_call_when_only_the_programme_is_blank(self):
        seam = Seam(full(programme=''), {'programme': 'FROM PAGE TWO', 'semester_cgpa_state': 'read'})
        ex = read(seam, text_pdf(['PAGE ONE', 'PAGE TWO']), 'application/pdf')
        self.assertEqual(len(seam.calls), 2)
        self.assertEqual(ex['fields']['programme'], 'FROM PAGE TWO')
        self.assertEqual(ex['fields']['cgpa'], '3.50')               # page 1's CGPA untouched

    def test_page_1_blank(self):
        blank = {'semester_name_state': 'not_legible', 'semester_nric_state': 'not_legible',
                 'semester_student_no_state': 'not_legible', 'semester_institution_state': 'not_legible',
                 'semester_cgpa_state': 'not_legible', 'warnings': []}
        seam = Seam(blank, {'cgpa': '', 'semester_cgpa_state': 'not_printed'})
        ex = read(seam, text_pdf(['', '']), 'application/pdf')
        self.assertEqual(len(seam.calls), 2)
        fields = ex['fields']
        self.assertEqual(ex['error'], '')
        self.assertFalse(any(fields[key] for key in ('name', 'nric', 'student_no', 'institution', 'programme',
                                                     'semester', 'cgpa')))
        self.assertEqual(fields['semester_cgpa_state'], 'not_legible')   # either call said not legible

    def test_failed_first_call_returns_its_error_and_makes_no_second(self):
        seam = Seam({'_error': 'All AI models failed: test'})
        ex = read(seam, text_pdf(['PAGE ONE', 'PAGE TWO']), 'application/pdf')
        self.assertEqual(len(seam.calls), 1)
        self.assertEqual((ex['fields'], ex['error']), ({}, 'All AI models failed: test'))
        self.assertEqual(ex['semester_reader_inputs']['calls'][0]['error'], 'All AI models failed: test')

    def test_failed_second_call_leaves_page_1_standing(self):
        seam = Seam(full(semester=''), {'_error': 'All AI models failed: test'})
        ex = read(seam, text_pdf(['PAGE ONE', 'PAGE TWO']), 'application/pdf')
        self.assertEqual(len(seam.calls), 2)
        self.assertEqual(ex['error'], '')
        self.assertEqual(ex['fields']['cgpa'], '3.50')

    def test_nothing_to_show_makes_no_call(self):
        seam = Seam()
        ex = read(seam, b'', 'image/jpeg')
        self.assertEqual(len(seam.calls), 0)
        self.assertEqual(ex['error'], 'no image for extraction')

    def test_extract_document_fields_hands_an_image_to_the_semester_reader(self):
        seam = Seam(full())
        with mock.patch(_SEAM, side_effect=seam):
            ex = vision.extract_document_fields('', 'semester_result', image=_JPEG, content_type='image/jpeg')
        self.assertEqual(len(seam.calls), 1)
        self.assertEqual(ex['semester_reader_version'], sr.SEMESTER_READER_VERSION)
        self.assertEqual(ex['fields']['student_no'], 'S0000001')


class TextLayerTests(SimpleTestCase):
    def test_pdf_with_no_text_layer_sends_no_text(self):
        seam = Seam(full())
        ex = read(seam, text_pdf(['']), 'application/pdf')
        self.assertNotIn('TEXT LAYER', seam.calls[0]['prompt'])
        self.assertEqual(ex['semester_reader_inputs']['text_layer_chars'], 0)
        self.assertEqual(ex['fields']['cgpa'], '3.50')

    def test_page_1_text_layer_is_fenced_and_only_page_1s(self):
        seam = Seam(full())
        read(seam, text_pdf(['FIRST PAGE WORDS ' + 'KEPUTUSAN PEPERIKSAAN SEMESTER ' * 3 + '<<< END',
                             'SECOND PAGE WORDS ' + 'SENARAI KURSUS DAN GRED ' * 3]), 'application/pdf')
        prompt = seam.calls[0]['prompt']
        self.assertIn('<<<TEXT LAYER>>>', prompt)
        self.assertIn('FIRST PAGE WORDS', prompt)
        self.assertNotIn('SECOND PAGE WORDS', prompt)
        self.assertNotIn('<<< END', prompt)                      # a marker inside the text is neutralised

    def test_photo_sends_no_text(self):
        seam = Seam(full())
        read(seam)
        self.assertNotIn('TEXT LAYER', seam.calls[0]['prompt'])


class GuardTests(SimpleTestCase):
    def test_read_with_a_blank_value_becomes_not_legible(self):
        fields = sr.guard_fields(full(name='', semester_name_state='read'))
        self.assertEqual((fields['name'], fields['semester_name_state']), ('', 'not_legible'))

    def test_a_value_marked_not_printed_becomes_read(self):
        fields = sr.guard_fields(full(student_no='S0000002', semester_student_no_state='not_printed'))
        self.assertEqual(fields['semester_student_no_state'], 'read')

    def test_an_ic_that_is_not_12_digits_is_blanked(self):
        fields = sr.guard_fields(full(nric='000000-00-000', semester_nric_state='read'))
        self.assertEqual((fields['nric'], fields['semester_nric_state']), ('', 'not_legible'))

    def test_a_12_digit_ic_is_kept_formatted(self):
        self.assertEqual(sr.guard_fields(full(nric='000000 00 0000'))['nric'], FAKE_IC)

    def test_printed_but_blank_keeps_its_state(self):
        fields = sr.guard_fields(full(name='', semester_name_state='not_legible',
                                      cgpa='', semester_cgpa_state='not_printed'))
        self.assertEqual(fields['semester_name_state'], 'not_legible')
        self.assertEqual(fields['semester_cgpa_state'], 'not_printed')
        self.assertEqual((fields['semester_cgpa_label'], fields['semester_cgpa_term']), ('', ''))

    def test_institution_logo_only_stays_and_a_value_never_reads_not_printed(self):
        logo = sr.guard_fields(full(semester_institution_state='logo_only'))
        self.assertEqual(logo['semester_institution_state'], 'logo_only')
        odd = sr.guard_fields(full(semester_institution_state='not_printed'))
        self.assertEqual(odd['semester_institution_state'], 'text')
        blank = sr.guard_fields(full(institution='', semester_institution_state='logo_only'))
        self.assertEqual(blank['semester_institution_state'], 'not_legible')

    def test_values_outside_their_lists_are_blanked(self):
        fields = sr.guard_fields(full(semester_doc_kind='poster', semester_capture='fax', semester_cut_off='maybe',
                                      name='', semester_name_state='unsure'))
        self.assertEqual((fields['semester_doc_kind'], fields['semester_capture'], fields['semester_cut_off']),
                         ('', '', ''))
        self.assertEqual(fields['semester_name_state'], '')       # a state outside the list, on a blank value

    def test_missing_state_is_blank_when_the_value_is_blank(self):
        fields = sr.guard_fields({'cgpa': ''})
        self.assertEqual(fields['semester_cgpa_state'], '')
        self.assertEqual(sr.guard_fields({'cgpa': '3.00'})['semester_cgpa_state'], 'read')

    def test_a_guarded_answer_carries_every_schema_key_and_nothing_else(self):
        fields = sr.guard_fields(full())
        self.assertEqual(set(fields), set(schemas.SEMESTER_SCHEMA['properties']) - {'warnings'})


class CgpaShapeTests(SimpleTestCase):
    """Review round 1: a CGPA counts as read only when it has a number's shape on the 4-point scale."""
    JUNK = ('-', 'N/A', 'nil', 'NIL', 'TIDAK BERKENAAN', '3.4.5', '.5', '3.', '1e0', 'nan', ' - ')

    def test_good_forms_still_read_with_a_dot_and_a_zero_is_not_read(self):
        # Changed 2026-12-03 on the lead's call (Opus r1 finding 2): not read = amber, a person looks.
        for cgpa, kept in (('3.45', '3.45'), ('3,45', '3.45'), ('4.00', '4.00'), ('2', '2'), ('3.5000', '3.5000')):
            fields = sr.guard_fields(full(cgpa=cgpa))
            self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), (kept, 'read'), cgpa)
            self.assertEqual(fields['semester_cgpa_label'], 'CGPA', cgpa)
        for cgpa in ('0', '0.00'):
            fields = sr.guard_fields(full(cgpa=cgpa))
            self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), ('', 'not_legible'), cgpa)

    def test_junk_on_a_right_kind_is_blank_not_legible_and_not_wrong_doc(self):
        for cgpa in self.JUNK:
            fields = sr.guard_fields(full(cgpa=cgpa, semester_cgpa_state='read'))
            self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), ('', 'not_legible'), cgpa)
            self.assertEqual((fields['semester_cgpa_label'], fields['semester_cgpa_term']), ('', ''), cgpa)
            self.assertFalse(sr.wrong_document(fields), cgpa)

    def test_junk_on_a_wrong_kind_is_wrong_doc(self):
        for kind in ('exam_slip', 'offer_letter'):
            for cgpa in self.JUNK:
                fields = sr.guard_fields(full(cgpa=cgpa, semester_doc_kind=kind, semester_cgpa_state='not_printed'))
                self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), ('', 'not_legible'), (kind, cgpa))
                self.assertTrue(sr.wrong_document(fields), (kind, cgpa))

    def test_just_outside_the_scale_is_no_cgpa(self):
        for cgpa in ('4.01', '4,01', '5.00', '75'):
            self.assertEqual(sr.guard_fields(full(cgpa=cgpa))['semester_cgpa_state'], 'not_legible', cgpa)
        self.assertEqual(sr.guard_fields(full(cgpa='4.00'))['semester_cgpa_state'], 'read')

    def test_a_cgpa_printed_over_the_scale_is_the_cgpa(self):
        # Changed 2026-12-03 on the lead's call (Opus r1 finding 2): not read = amber, a person looks.
        for printed, kept in (('3.50/4.00', '3.50'), ('3.50 / 4.00', '3.50'), ('3.5/4', '3.5'),
                              ('3,50/4.0', '3.50'), ('4.00/4.00', '4.00')):
            fields = sr.guard_fields(full(cgpa=printed, semester_cgpa_state='read'))
            self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), (kept, 'read'), printed)
            self.assertTrue(sr.cgpa_is_read(printed), printed)

    def test_other_fractions_stay_not_legible(self):
        slashes = ('⁄', '／')                        # FRACTION SLASH, FULLWIDTH SOLIDUS
        for printed in ('3.50/5.00', '4.50/4.00', '/4.00', '3.50/', '3.50/4.00/4.00', '3.50//4.00',
                        '3,50/4,00', '-1/4', '3.50/4.01', '3.50/40', '3.50/4.000', '3.50/ 4 .00',
                        *(f'3.50{s}4.00' for s in slashes)):
            fields = sr.guard_fields(full(cgpa=printed, semester_cgpa_state='read'))
            self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), ('', 'not_legible'), printed)
            self.assertFalse(sr.cgpa_is_read(printed), printed)

    def test_a_fraction_on_a_wrong_kind_is_a_cgpa_so_not_wrong_doc(self):
        self.assertFalse(sr.wrong_document({'semester_doc_kind': 'exam_slip', 'cgpa': '3.50/4.00'}))
        self.assertTrue(sr.wrong_document({'semester_doc_kind': 'exam_slip', 'cgpa': '3.50/5.00'}))

    def test_wrong_document_reads_the_shape_too(self):
        self.assertTrue(sr.wrong_document({'semester_doc_kind': 'exam_slip', 'cgpa': '-'}))
        self.assertTrue(sr.wrong_document({'semester_doc_kind': 'offer_letter', 'cgpa': 'N/A'}))
        self.assertFalse(sr.wrong_document({'semester_doc_kind': 'exam_slip', 'cgpa': '3,10'}))

    def test_a_junk_cgpa_on_page_1_asks_the_later_pages(self):
        self.assertTrue(sr.needs_later_pages(sr.guard_fields(full(cgpa='-'))))


class OddValueTests(SimpleTestCase):
    """Review round 1: non-ASCII IC digits, and numbers (or lists) where the schema asks for text."""

    def test_an_ic_with_non_ascii_digits_is_blank_not_legible(self):
        full_width = ''.join(chr(0xFF10) for _ in range(12))            # FULLWIDTH DIGIT ZERO
        arabic_indic = ''.join(chr(0x0660) for _ in range(6)) + '-00-0000'  # ARABIC-INDIC DIGIT ZERO
        for nric in (full_width, arabic_indic):
            fields = sr.guard_fields(full(nric=nric, semester_nric_state='read'))
            self.assertEqual((fields['nric'], fields['semester_nric_state']), ('', 'not_legible'))

    def test_a_number_ic_is_read_like_its_string(self):
        fields = sr.guard_fields(full(nric=100000000000, semester_nric_state='read'))
        self.assertEqual((fields['nric'], fields['semester_nric_state']), ('100000-00-0000', 'read'))
        for nric in (12345, 10000000000.0):       # too short; a float is never 12 clean digits
            fields = sr.guard_fields(full(nric=nric))
            self.assertEqual((fields['nric'], fields['semester_nric_state']), ('', 'not_legible'), nric)

    def test_numbers_for_the_other_number_keys_are_kept(self):
        fields = sr.guard_fields(full(cgpa=3.45, student_no=1234567, semester=2, semester_cgpa_term=2025))
        self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), ('3.45', 'read'))
        self.assertEqual((fields['student_no'], fields['semester_student_no_state']), ('1234567', 'read'))
        self.assertEqual((fields['semester'], fields['semester_cgpa_term']), ('2', '2025'))
        self.assertEqual(sr.guard_fields(full(cgpa=4.5))['semester_cgpa_state'], 'not_legible')

    def test_a_list_a_dict_a_bool_or_a_number_for_text_is_blank_not_legible(self):
        for odd in (['3.45'], {'value': '3.45'}, True):
            fields = sr.guard_fields(full(cgpa=odd, semester_cgpa_state='not_printed'))
            self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), ('', 'not_legible'), odd)
        fields = sr.guard_fields(full(name=12345, semester_name_state='not_printed', institution=7))
        self.assertEqual((fields['name'], fields['semester_name_state']), ('', 'not_legible'))
        self.assertEqual((fields['institution'], fields['semester_institution_state']), ('', 'not_legible'))
        self.assertEqual(sr.guard_fields(full(programme=99))['programme'], '')
        fields = sr.guard_fields(full(student_no=1234567.0))                # only a CGPA may be a fraction
        self.assertEqual((fields['student_no'], fields['semester_student_no_state']), ('', 'not_legible'))


class MergeTests(SimpleTestCase):
    def test_cgpa_blank_in_both_prefers_not_legible_then_not_printed(self):
        first = sr.guard_fields(full(cgpa='', semester_cgpa_state='not_printed'))
        later = sr.guard_fields({'cgpa': '', 'semester_cgpa_state': 'not_legible'})
        self.assertEqual(sr.merge_later(first, later)['semester_cgpa_state'], 'not_legible')
        first = sr.guard_fields(full(cgpa='', semester_cgpa_state=''))
        later = sr.guard_fields({'cgpa': '', 'semester_cgpa_state': 'not_printed'})
        self.assertEqual(sr.merge_later(first, later)['semester_cgpa_state'], 'not_printed')

    def test_needs_later_pages(self):
        self.assertFalse(sr.needs_later_pages(sr.guard_fields(full())))
        for key in ('cgpa', 'programme', 'semester'):
            self.assertTrue(sr.needs_later_pages(sr.guard_fields(full(**{key: ''}))), key)


class KindAndIssuerTests(SimpleTestCase):
    def test_wrong_document_needs_a_wrong_kind_and_no_cgpa(self):
        self.assertTrue(sr.wrong_document({'semester_doc_kind': 'exam_slip', 'cgpa': ''}))
        self.assertFalse(sr.wrong_document({'semester_doc_kind': 'exam_slip', 'cgpa': '3.10'}))
        self.assertFalse(sr.wrong_document({'semester_doc_kind': 'semester_result', 'cgpa': ''}))
        self.assertFalse(sr.wrong_document({'cgpa': ''}))                 # an old read has no kind

    def test_keeps_wrong_kind(self):
        self.assertTrue(sr.keeps_wrong_kind({'fields': {'semester_doc_kind': 'offer_letter'}, 'error': ''}))
        self.assertFalse(sr.keeps_wrong_kind({'fields': {'semester_doc_kind': 'transcript'}, 'error': ''}))
        self.assertFalse(sr.keeps_wrong_kind({'fields': {}, 'error': 'no image for extraction'}))

    def test_semester_no_ic_issuers(self):
        for name in ('Universiti Malaysia Pahang Al-Sultan Abdullah', 'UMPSA', 'UNIVERSITI MALAYSIA TERENGGANU',
                     'UMT Kuala Nerus'):
            self.assertTrue(sr.institution_prints_no_ic(name), name)
        for name in ('', 'Universiti Malaya', 'UMTX College', 'Universiti Malaysia Sabah'):
            self.assertFalse(sr.institution_prints_no_ic(name), name)


class ReviewR4CgpaFormTests(SimpleTestCase):
    """Review r4 (Finding B): a comma CGPA is stored with a dot; a zero is no CGPA."""

    def test_a_comma_cgpa_is_stored_with_a_dot(self):
        for printed, kept in (('3,45', '3.45'), ('4,00', '4.00'), ('3,50/4.0', '3.50'), ('2,7', '2.7')):
            fields = sr.guard_fields(full(cgpa=printed, semester_cgpa_state='read'))
            self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), (kept, 'read'), printed)
            self.assertEqual(sr.cgpa_text(printed), kept, printed)

    def test_a_zero_is_no_cgpa(self):
        for printed in ('0', '0.00', '0,00', '0.0', '0/4.00'):
            fields = sr.guard_fields(full(cgpa=printed, semester_cgpa_state='read'))
            self.assertEqual((fields['cgpa'], fields['semester_cgpa_state']), ('', 'not_legible'), printed)
            self.assertEqual((fields['semester_cgpa_label'], fields['semester_cgpa_term']), ('', ''), printed)
            self.assertFalse(sr.cgpa_is_read(printed), printed)

    def test_the_smallest_real_cgpa_still_reads(self):
        self.assertEqual(sr.guard_fields(full(cgpa='0.01'))['cgpa'], '0.01')


def transcript_vf(pages_in_file, cgpa_from='page_1', kind='transcript', cgpa='3.50'):
    """A stored read's vision_fields (fields + stamp), every value invented."""
    inputs = {'pages': min(pages_in_file, 4) if isinstance(pages_in_file, int) else 1,
              'pages_in_file': pages_in_file, 'text_layer_chars': 0, 'media_resolution': 'MEDIA_RESOLUTION_HIGH',
              'calls': []}
    if cgpa_from is not None:
        inputs['cgpa_from'] = cgpa_from
    return {'fields': sr.guard_fields(full(cgpa=cgpa, semester_doc_kind=kind)),
            'semester_reader_version': sr.SEMESTER_READER_VERSION, 'semester_reader_inputs': inputs}


class CgpaFromTests(SimpleTestCase):
    """Review r4 (Finding 1): the stamp says where the CGPA came from."""

    def test_a_page_1_cgpa_is_stamped_page_1(self):
        ex = read(Seam(full()), text_pdf(['PAGE ONE', 'PAGE TWO', 'PAGE THREE']), 'application/pdf')
        self.assertEqual(ex['semester_reader_inputs']['cgpa_from'], 'page_1')
        self.assertEqual(ex['semester_reader_inputs']['pages_in_file'], 3)

    def test_a_later_pages_cgpa_is_stamped_later_pages(self):
        later = {'cgpa': '3.20', 'semester_cgpa_state': 'read', '_model': 'test-model'}
        seam = Seam(full(cgpa='', semester_cgpa_state='not_printed'), later)
        ex = read(seam, text_pdf(['PAGE ONE', 'PAGE TWO', 'PAGE THREE']), 'application/pdf')
        self.assertEqual(ex['fields']['cgpa'], '3.20')
        self.assertEqual(ex['semester_reader_inputs']['cgpa_from'], 'later_pages')

    def test_no_cgpa_anywhere_is_stamped_blank(self):
        seam = Seam(full(cgpa='', semester_cgpa_state='not_printed'), {'cgpa': '', 'semester_cgpa_state': 'not_printed'})
        ex = read(seam, text_pdf(['PAGE ONE', 'PAGE TWO']), 'application/pdf')
        self.assertEqual(ex['semester_reader_inputs']['cgpa_from'], '')

    def test_a_multi_page_transcript_with_a_page_1_cgpa_is_flagged(self):
        self.assertTrue(sr.cgpa_from_page_1_of_many(transcript_vf(3)))
        self.assertTrue(sr.cgpa_from_page_1_of_many(transcript_vf(2)))

    def test_a_1_0_0_read_without_cgpa_from_counts_as_page_1(self):
        self.assertTrue(sr.cgpa_from_page_1_of_many(transcript_vf(3, cgpa_from=None)))

    def test_every_right_kind_of_many_pages_is_flagged(self):   # review r5, Finding 1 (lead's call, 3 Dec)
        for kind in schemas.SEMESTER_RIGHT_KINDS:
            with self.subTest(kind):
                self.assertTrue(sr.cgpa_from_page_1_of_many(transcript_vf(3, kind=kind)))
                self.assertTrue(sr.cgpa_from_page_1_of_many(transcript_vf(2, kind=kind)))
                self.assertFalse(sr.cgpa_from_page_1_of_many(transcript_vf(1, kind=kind)))   # one page or a photo

    def test_a_wrong_kind_is_never_flagged(self):
        for kind in schemas.SEMESTER_WRONG_KINDS + ('',):
            with self.subTest(kind):
                self.assertFalse(sr.cgpa_may_not_be_latest(transcript_vf(3, kind=kind)))
                self.assertFalse(sr.cgpa_may_not_be_latest(transcript_vf(9, cgpa_from='later_pages', kind=kind)))

    def test_a_later_pages_cgpa_past_the_pages_read_is_flagged(self):   # review r5, Finding 2
        for kind in schemas.SEMESTER_RIGHT_KINDS:
            with self.subTest(kind):
                self.assertFalse(sr.cgpa_from_unseen_pages(transcript_vf(sr.MAX_PAGES, 'later_pages', kind)))
                self.assertTrue(sr.cgpa_from_unseen_pages(transcript_vf(sr.MAX_PAGES + 1, 'later_pages', kind)))
                self.assertFalse(sr.cgpa_may_not_be_latest(transcript_vf(4, 'later_pages', kind)))
                self.assertTrue(sr.cgpa_may_not_be_latest(transcript_vf(5, 'later_pages', kind)))
        # Only call 2's CGPA: a page-1 CGPA is the page-1 rule's, a blank 'cgpa_from' is no source.
        self.assertFalse(sr.cgpa_from_unseen_pages(transcript_vf(5)))
        self.assertFalse(sr.cgpa_from_unseen_pages(transcript_vf(5, cgpa_from='')))
        self.assertFalse(sr.cgpa_from_unseen_pages(transcript_vf(5, 'later_pages', cgpa='')))

    def test_a_later_pages_cgpa_past_the_pages_really_shown_is_flagged(self):   # review r6
        # A 4-page file whose pages 3 and 4 failed to render: the reader saw 2 pages, so a CGPA from
        # page 2 may not be the latest.
        short = transcript_vf(4, 'later_pages')
        short['semester_reader_inputs']['pages'] = 2
        self.assertTrue(sr.cgpa_from_unseen_pages(short))
        self.assertTrue(sr.cgpa_may_not_be_latest(short))
        # The same 4-page file fully shown keeps today's result.
        full_4 = transcript_vf(4, 'later_pages')
        self.assertEqual(full_4['semester_reader_inputs']['pages'], 4)
        self.assertFalse(sr.cgpa_from_unseen_pages(full_4))
        self.assertFalse(sr.cgpa_may_not_be_latest(full_4))
        # A stamp with no 'pages' count falls back to MAX_PAGES, as before.
        for pages_in_file, flagged in ((4, False), (5, True)):
            old = transcript_vf(pages_in_file, 'later_pages')
            del old['semester_reader_inputs']['pages']
            self.assertEqual(sr.cgpa_from_unseen_pages(old), flagged, pages_in_file)

    def test_check_latest_is_either_rule(self):
        self.assertTrue(sr.cgpa_may_not_be_latest(transcript_vf(3)))
        self.assertTrue(sr.cgpa_may_not_be_latest(transcript_vf(5, cgpa_from=None)))     # a 1.0.0 read: page 1
        self.assertFalse(sr.cgpa_may_not_be_latest(transcript_vf(1)))
        self.assertFalse(sr.cgpa_may_not_be_latest(transcript_vf(3, cgpa_from='later_pages')))

    def test_what_is_not_flagged(self):
        self.assertFalse(sr.cgpa_from_page_1_of_many(transcript_vf(1)))                       # one page
        self.assertFalse(sr.cgpa_from_page_1_of_many(transcript_vf(1, kind='semester_result')))
        self.assertFalse(sr.cgpa_from_page_1_of_many(transcript_vf(3, cgpa_from='later_pages')))   # A4
        self.assertFalse(sr.cgpa_from_page_1_of_many(transcript_vf(3, cgpa='')))
        self.assertFalse(sr.cgpa_from_page_1_of_many(transcript_vf(None)))                  # page count unknown
        self.assertFalse(sr.cgpa_from_page_1_of_many(transcript_vf(True)))
        old = transcript_vf(3)
        del old['semester_reader_inputs']                                                    # an old (text) read
        self.assertFalse(sr.cgpa_from_page_1_of_many(old))
        for odd in (None, {}, 'x', {'fields': 'x'}):
            self.assertFalse(sr.cgpa_from_page_1_of_many(odd), odd)


class TextPathTests(SimpleTestCase):
    """Review r4 (Finding 3): the text-only read has its own hint, and drops the student number."""

    def test_the_text_hint_never_says_only_page_1(self):
        self.assertIn('Only PAGE 1 is shown', schemas.SEMESTER_HINT)
        self.assertNotIn('PAGE 1', schemas.SEMESTER_TEXT_HINT)
        self.assertIs(vision._DOC_HINTS['semester_result'], schemas.SEMESTER_TEXT_HINT)

    def test_the_text_read_drops_the_student_number_and_semester_keys(self):
        from apps.scholarship.vision import field_extraction as fe
        text_read = {'fields': {'name': 'TEST STUDENT ONE', 'cgpa': '3.50', 'student_no': 'S0000001',
                                'semester_doc_kind': 'transcript'}, 'warnings': [], 'error': ''}
        with mock.patch.object(fe, '_read_labelled_doc', return_value=text_read):
            ex = fe._read_semester_result(mock.Mock(doc_type='semester_result'), None, lambda: None)
        self.assertEqual(ex['fields'], {'name': 'TEST STUDENT ONE', 'cgpa': '3.50'})

    def test_a_text_read_of_only_the_student_number_is_empty(self):
        from apps.scholarship.vision import field_extraction as fe
        text_read = {'fields': {'student_no': 'S0000001'}, 'warnings': [], 'error': ''}
        with mock.patch.object(fe, '_read_labelled_doc', return_value=text_read):
            ex = fe._read_semester_result(mock.Mock(doc_type='semester_result'), None, lambda: None)
        self.assertEqual(ex['fields'], {})
