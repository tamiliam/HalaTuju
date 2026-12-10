"""Offer course proof (owner 2026-11-18, #804): how the pathway hearing reads a TERTIARY student's
declared degree, and how an offer letter's course is matched to it.

R1 a tertiary student's own degree pick or named top choices count as declared;
R2 her pick IS the letter's one catalogue course -> no ask;
R3 her pick is another course -> the one-tap "is this your final pathway?" (kept);
R4 nothing declared and the letter names ONE catalogue course -> no ask (the autofill links it);
R5 a waiting student's top choices do not include the letter's course -> no ask;
R6 the letter names no ONE catalogue course -> pick your course (pathway_undeclared);
R7 a "[a / b / c]" in a catalogue name is an option list, not specialisation words;
R8 no offer yet -> the cockpit's context line names her degree(s).

Catalogue strings are the live UPU names; no student data.
"""
from django.test import TestCase
from django.utils import timezone

from apps.courses.models import FieldTaxonomy, Institution, StpmCourse, StpmRequirement
from apps.scholarship.models import ApplicantDocument, ResolutionItem
from apps.scholarship.offer_course_match import match_offer_course
from apps.scholarship.tests.factories import make_application, make_cohort, make_student
from apps.scholarship.verdict_engine import build_verdict

USM = 'Universiti Sains Malaysia'
SOCSCI = ('Sarjana Muda Sains Kemasyarakatan dengan Kepujian [antropologi dan Sosiologi / Ekonomi / '
          'Sains Politik / Pengajian Pembangunan]')
ARTS = ('Sarjana Muda Sastera [pengajian Bahasa Inggeris / Linguistik Bahasa Melayu / Geografi / Sejarah / '
        'Kesusasteraan] dengan Kepujian')
#: Two more USM courses whose names share words with the option lists (final review 2026-11-18): with them
#: in the seed an option word that is also another course's own name is not one clean match.
ECON = 'Sarjana Muda Ekonomi dengan Kepujian #'
EDU_HIST = 'Sarjana Muda Pendidikan (Sejarah) dengan Kepujian #'
#: The #804 letter's own programme line (printed code included).
LETTER_804 = 'SARJANA MUDA SAINS KEMASYARAKATAN DENGAN KEPUJIAN - US6310001'
NAME, NRIC = 'TEST STUDENT A/P SAMPLE', '030303-01-0101'


def seed_usm():
    ft, _ = FieldTaxonomy.objects.get_or_create(key='proof', defaults={
        'name_en': 'x', 'name_ms': 'x', 'name_ta': 'x', 'image_slug': 'proof'})
    inst, _ = Institution.objects.get_or_create(institution_id='RA-USM', defaults={
        'institution_name': USM, 'acronym': 'USM', 'type': 'IPTA', 'state': 'Pulau Pinang'})
    for cid, name in (('US6310001', SOCSCI), ('US6220001', ARTS), ('US6314001', ECON),
                      ('US6146002', EDU_HIST)):
        sc, _ = StpmCourse.objects.get_or_create(course_id=cid, defaults={
            'course_name': name, 'university': USM, 'institution': inst, 'field_key': ft})
        StpmRequirement.objects.get_or_create(course=sc, defaults={'req_bumiputera': False})


def _cid(programme, institution=USM, issuer=USM):
    return (match_offer_course(programme, institution, issuer) or {}).get('course_id')


class BracketOptionListTest(TestCase):
    """R7: a bracketed option list is options, not specialisation words."""

    @classmethod
    def setUpTestData(cls):
        seed_usm()

    def test_the_804_printed_code_matches(self):
        self.assertEqual(_cid(LETTER_804, ''), 'US6310001')

    # Owner B2 (2026-11-18): the menu opens with or without a printed code; the code is extra evidence.
    def test_the_base_name_alone_matches(self):
        self.assertEqual(_cid('SARJANA MUDA SAINS KEMASYARAKATAN DENGAN KEPUJIAN'), 'US6310001')

    def test_the_base_name_with_one_listed_option_matches(self):
        for suffix in ('', ' - US6310001'):
            self.assertEqual(_cid('SARJANA MUDA SAINS KEMASYARAKATAN DENGAN KEPUJIAN (SAINS POLITIK)' + suffix),
                             'US6310001')
        self.assertEqual(_cid('SARJANA MUDA SAINS KEMASYARAKATAN (EKONOMI) DENGAN KEPUJIAN - US6310001'),
                         'US6310001')

    def test_an_option_that_is_another_courses_name_is_not_one_clean_match(self):
        # Final review 2026-11-18: with the fuller seed, EKONOMI is also its own course (US6314001) and
        # SEJARAH also Pendidikan (Sejarah) (US6146002), so the name alone names no ONE course; the
        # printed code still picks it.
        self.assertIsNone(_cid('SARJANA MUDA SAINS KEMASYARAKATAN (EKONOMI) DENGAN KEPUJIAN'))
        self.assertIsNone(_cid('SARJANA MUDA SASTERA (SEJARAH) DENGAN KEPUJIAN'))
        self.assertEqual(_cid('SARJANA MUDA SASTERA (SEJARAH) DENGAN KEPUJIAN - US6220001'), 'US6220001')

    def test_words_from_two_options_are_not_a_clean_match(self):
        for suffix in ('', ' - US6310001'):
            self.assertIsNone(_cid('SARJANA MUDA SAINS KEMASYARAKATAN (EKONOMI DAN SAINS POLITIK)' + suffix))
            self.assertIsNone(_cid('SARJANA MUDA SAINS KEMASYARAKATAN (EKONOMI, ANTROPOLOGI)' + suffix))

    def test_an_option_not_in_the_list_is_not_a_clean_match(self):
        self.assertIsNone(_cid('SARJANA MUDA SAINS KEMASYARAKATAN (PSIKOLOGI) DENGAN KEPUJIAN'))
        self.assertIsNone(_cid('SARJANA MUDA SAINS KEMASYARAKATAN (PSIKOLOGI) - US6310001', ''))

    def test_a_masters_level_word_is_not_a_clean_match(self):
        # The level is pinned_match's exact test (the linker's), not the name matcher's.
        from apps.scholarship.offer_course_match import pinned_match
        self.assertEqual(pinned_match('SARJANA SAINS KEMASYARAKATAN DENGAN KEPUJIAN', USM, USM), ('unresolved', None))

    def test_a_printed_code_naming_another_course_never_falls_back_to_the_name(self):
        # The letter's name is the menu course, but the code is ARTS's: refused, not matched on the name.
        self.assertIsNone(_cid('SARJANA MUDA SAINS KEMASYARAKATAN DENGAN KEPUJIAN - US6220001'))

    def test_a_bracket_mid_name(self):
        self.assertEqual(_cid('SARJANA MUDA SASTERA DENGAN KEPUJIAN'), 'US6220001')
        self.assertEqual(_cid('SARJANA MUDA SASTERA DENGAN KEPUJIAN - US6220001'), 'US6220001')

    def test_the_core_name_is_still_required(self):
        # An option word alone is not the menu course: it is the Ekonomi course itself.
        self.assertEqual(_cid('SARJANA MUDA EKONOMI DENGAN KEPUJIAN'), 'US6314001')
        self.assertIsNone(_cid('SARJANA MUDA EKONOMI DENGAN KEPUJIAN - US6310001'))

    def test_labels_describe_reads_the_option_list(self):
        from apps.scholarship.services.offer_link import labels_describe
        self.assertTrue(labels_describe('SARJANA MUDA SAINS KEMASYARAKATAN DENGAN KEPUJIAN', SOCSCI))
        self.assertTrue(labels_describe('Sarjana Muda Sains Kemasyarakatan (Ekonomi)', SOCSCI))
        self.assertFalse(labels_describe('Sarjana Muda Sains Kemasyarakatan (Psikologi)', SOCSCI))


class _Tertiary(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_usm()
        cls.cohort = make_cohort(code='proof', name='B40', year=2026)

    def setUp(self):
        self.profile = make_student(supabase_user_id=f'proof-{self.id()}', name=NAME, nric=NRIC,
                                    exam_type='stpm', results_exam_type='stpm')
        self.app = make_application('shortlisted', cohort=self.cohort, student=self.profile,
                                    chosen_pathway='', pre_u_institution='SMK Contoh')
        self.app.chosen_programme = {}
        self.app.top_choices = []
        self.app.save()

    def offer(self, programme=LETTER_804, institution=USM, issuer=USM, status='genuine', **extra):
        fields = {'candidate_name': NAME, 'candidate_nric': NRIC, 'programme': programme,
                  'institution': institution, 'issuer': issuer, **extra}
        return ApplicantDocument.objects.create(
            application=self.app, doc_type='offer_letter', storage_path=f'{self.app.id}/offer_letter/x',
            vision_run_at=timezone.now(),
            vision_fields={'fields': fields, 'warnings': [], 'student_verdict': 'ok', 'error': '',
                           'authenticity': {'status': status, 'reason': 'x'}})

    def pathway(self):
        return next(f for f in build_verdict(self.app) if f['fact'] == 'pathway')

    def codes(self):
        return [i['code'] for i in self.pathway()['unresolved']]

    def pick(self, **cp):
        self.app.chosen_programme = cp
        self.app.chosen_pathway = 'university'
        self.app.save()


class HearingTest(_Tertiary):
    def test_804_shape_asks_nothing(self):
        # STPM, 'sure', the autofill's labels with no course id, no top choices, the letter with US6310001.
        self.app.pathway_certainty = 'sure'
        self.app.chosen_programme = {'course_name': 'SARJANA MUDA SAINS KEMASYARAKATAN DENGAN KEPUJIAN',
                                     'institution': 'UNIVERSITI SAINS MALAYSIA', 'source': 'offer_letter_auto'}
        self.app.save()
        self.offer()
        f = self.pathway()
        self.assertEqual(f['unresolved'], [])
        self.assertEqual(f['status'], 'verified')

    def test_r4_nothing_declared_and_a_clean_letter_asks_nothing(self):
        self.offer()
        self.assertEqual(self.codes(), [])

    def test_r2_her_own_pick_is_the_letters_course(self):
        self.pick(course_id='US6310001', course_name=SOCSCI, institution=USM, source='picker')
        self.offer()
        self.assertEqual(self.codes(), [])

    def test_r2_a_name_only_pick_of_the_same_course(self):
        self.pick(course_name='Sarjana Muda Sains Kemasyarakatan', institution=USM, source='picker')
        self.offer()
        self.assertEqual(self.codes(), [])

    def test_r3_her_own_pick_is_another_course(self):
        self.pick(course_id='US6220001', course_name=ARTS, institution=USM, source='picker')
        self.offer()
        self.assertEqual(self.codes(), ['pathway_confirm'])

    def test_r5_a_waiting_student_with_other_top_choices_is_not_asked(self):
        self.app.top_choices = [{'rank': 1, 'course_id': 'US6220001', 'course_name': ARTS, 'institution': USM}]
        self.app.save()
        self.offer()
        codes = self.codes()
        self.assertNotIn('pathway_confirm', codes)
        self.assertNotIn('pathway_undeclared', codes)

    def test_r6_a_letter_matching_no_one_course_asks_her_to_pick(self):
        self.offer(programme='SARJANA MUDA SAINS KEMASYARAKATAN (PSIKOLOGI) DENGAN KEPUJIAN')
        self.assertEqual(self.codes(), ['pathway_undeclared'])

    def test_r6_also_for_a_waiting_student_with_top_choices(self):
        self.app.top_choices = [{'rank': 1, 'course_id': 'US6220001', 'course_name': ARTS, 'institution': USM}]
        self.app.save()
        self.offer(programme='SARJANA MUDA PSIKOLOGI DENGAN KEPUJIAN')
        self.assertEqual(self.codes(), ['pathway_undeclared'])

    # Review 2026-11-18: "clean" is what the LINKER writes, not a loose name match. Her old pre-U school
    # makes the offer check a mismatch, so the autofill only fills an empty pick (fill_empty_pick: one
    # campus, the letter's own level, a GENUINE letter); anything it will not link asks her to pick.
    def _asks_and_stays_unlinked(self, programme, status='genuine'):
        from apps.scholarship.services.offer_sync import autofill_pathway_from_offer
        self.offer(programme=programme, status=status)
        f = self.pathway()
        codes = [i['code'] for i in f['unresolved']]       # a suspect letter adds its own red line too
        self.assertIn('pathway_undeclared', codes)
        self.assertNotIn('pathway_confirm', codes)
        self.assertNotEqual(f['status'], 'verified')
        autofill_pathway_from_offer(self.app)
        self.app.refresh_from_db()
        self.assertFalse((self.app.chosen_programme or {}).get('course_id'))

    def test_a_letter_with_no_level_word_is_not_clean(self):
        self._asks_and_stays_unlinked('SAINS KEMASYARAKATAN')

    def test_a_masters_letter_is_not_clean(self):
        self._asks_and_stays_unlinked('SARJANA SAINS KEMASYARAKATAN (EKONOMI)')

    def test_a_suspect_letter_is_not_clean_for_an_empty_pick(self):
        self._asks_and_stays_unlinked('SARJANA MUDA SAINS KEMASYARAKATAN DENGAN KEPUJIAN', status='suspect')

    def test_804_with_an_empty_pick_asks_nothing_and_is_linked(self):
        from apps.scholarship.services.offer_sync import autofill_pathway_from_offer
        self.offer()
        self.assertEqual(self.codes(), [])
        autofill_pathway_from_offer(self.app)
        self.app.refresh_from_db()
        self.assertEqual(self.app.chosen_programme.get('course_id'), 'US6310001')
        f = self.pathway()
        self.assertEqual((f['status'], f['unresolved']), ('verified', []))

    # Re-review 2026-11-18: a record the autofill ALREADY linked from this letter (its own loose catalogue
    # match, source offer_letter_auto) is never told to pick its course, though the strict pin refuses
    # the letter. No pre-U school, so the autofill adopts the letter.
    def _autofilled_is_not_asked(self, programme):
        from apps.scholarship.services.offer_sync import autofill_pathway_from_offer
        self.app.pre_u_institution = ''
        self.app.save()
        self.offer(programme=programme)
        autofill_pathway_from_offer(self.app)
        self.app.refresh_from_db()
        cp = self.app.chosen_programme or {}
        self.assertEqual((cp.get('course_id'), cp.get('source')), ('US6310001', 'offer_letter_auto'))
        self.assertNotIn('pathway_undeclared', self.codes())

    def test_an_autofilled_record_with_no_level_word_is_not_asked(self):
        self._autofilled_is_not_asked('SAINS KEMASYARAKATAN DENGAN KEPUJIAN - US6310001')

    # Final review 2026-11-18: the loose match has no level test, so a letter STATING another level than
    # the course's own (a DIPLOMA, a Master's) is asked though the autofill wrote the degree's code.
    def _autofilled_is_asked(self, programme):
        from apps.scholarship.services.offer_sync import autofill_pathway_from_offer
        self.app.pre_u_institution = ''
        self.app.save()
        self.offer(programme=programme)
        autofill_pathway_from_offer(self.app)
        self.app.refresh_from_db()
        self.assertEqual((self.app.chosen_programme or {}).get('course_id'), 'US6310001')
        f = self.pathway()
        self.assertIn('pathway_undeclared', [i['code'] for i in f['unresolved']])
        self.assertNotEqual(f['status'], 'verified')

    def test_an_autofilled_record_with_a_sarjana_letter_is_asked(self):
        self._autofilled_is_asked('SARJANA SAINS KEMASYARAKATAN DENGAN KEPUJIAN - US6310001')

    def test_an_autofilled_record_with_a_diploma_letter_is_asked(self):
        self._autofilled_is_asked('DIPLOMA SAINS KEMASYARAKATAN DENGAN KEPUJIAN - US6310001')

    def test_an_undeclared_course_is_an_amber_course_chip_and_a_probable_card(self):
        # Request #90 P2b2, key document v1.2 line 370: Course is green only when it matches what she
        # declared. The letter's code is linked (a 'match' read) but the verdict still asks her to pick
        # her course (pathway_undeclared): Course amber (2 points), the card Probable ('review').
        from apps.scholarship import card_chips
        from apps.scholarship.models import ApplicantDocument as Doc
        self._autofilled_is_asked('DIPLOMA SAINS KEMASYARAKATAN DENGAN KEPUJIAN - US6310001')
        f = self.pathway()
        self.assertEqual((f['status'], f['points'], f['band']), ('review', 2, 'probable'))
        doc = Doc.objects.get(application=self.app, doc_type='offer_letter')
        rows = {r['key']: (r['status'], r['reason']) for r in card_chips.served_card_chips(
            doc, card_chips._serializer())['rows']}
        self.assertEqual(rows['pathway'], ('partial', 'to_confirm'))

    def test_states_another_level(self):
        from apps.scholarship.offer_course_match import states_another_level
        self.assertFalse(states_another_level('SAINS KEMASYARAKATAN DENGAN KEPUJIAN - US6310001', 'US6310001'))
        self.assertFalse(states_another_level(LETTER_804, 'US6310001'))
        self.assertTrue(states_another_level('DIPLOMA SAINS KEMASYARAKATAN - US6310001', 'US6310001'))
        self.assertTrue(states_another_level('SARJANA SAINS KEMASYARAKATAN - US6310001', 'US6310001'))

    def test_a_picker_course_id_is_not_taken_for_the_autofill(self):
        # The loose match counts only for the autofill's own write, never a student's picked id.
        from apps.scholarship.verdict_pathway import _autofilled_course
        cp = {'course_id': 'US6310001', 'source': 'picker'}
        self.assertIsNone(_autofilled_course(cp, 'US6310001', {'issuer': USM}, LETTER_804, USM))

    # Re-review 2026-11-18: a DECIDED record (verdict recorded) the linker no longer touches keeps the
    # letter's ONE course as clean when the letter WOULD link but for the decision, so the decision never
    # gains a new student query. Final review: only then - every other linker check still applies.
    def test_a_decided_record_gains_no_pick_ask(self):
        from apps.scholarship.check2_confirms import _sync_pathway_confirm
        self.app.verdict_decided_at = timezone.now()
        self.app.save()
        self.offer()
        self.assertNotIn('pathway_undeclared', self.codes())
        _sync_pathway_confirm(self.app, {}, timezone.now())
        self.assertFalse(ResolutionItem.objects.filter(application=self.app, code='pathway_undeclared').exists())

    def test_an_awarded_record_gains_no_pick_ask(self):
        self.app.status = 'awarded'
        self.app.verdict_decided_at = timezone.now()
        self.app.officer_verdict = {'overall': 'award'}
        self.app.save()
        self.offer()
        self.assertNotIn('pathway_undeclared', self.codes())

    def _decided_asks_as_undecided(self):
        before = self.codes()
        self.app.verdict_decided_at = timezone.now()
        self.app.save()
        self.assertIn('pathway_undeclared', before)
        self.assertEqual(self.codes(), before)

    def test_a_decided_record_whose_labels_name_another_course_is_asked(self):
        self.pick(course_name=ARTS, institution=USM, source='offer_letter_auto')
        self.offer()
        self._decided_asks_as_undecided()

    def test_a_decided_record_with_a_suspect_letter_and_an_empty_pick_is_asked(self):
        self.offer(status='suspect')
        self._decided_asks_as_undecided()

    def test_an_unscored_letter_still_gets_no_hearing(self):
        self.offer(programme='SARJANA MUDA PSIKOLOGI DENGAN KEPUJIAN', status='')
        self.assertEqual(self.codes(), [])


class SpmUnchangedTest(_Tertiary):
    """SPM students keep the old Case 1 except R4/R6 (the ask follows the clean match)."""

    def setUp(self):
        super().setUp()
        self.profile.exam_type = 'spm'
        self.profile.results_exam_type = 'spm'
        self.profile.save()
        self.app.pre_u_institution = ''
        self.app.save()

    def test_pre_u_letter_keeps_the_one_tap_confirm(self):
        self.offer(programme='Tingkatan Enam (Sains Sosial)', institution='SMK Contoh', issuer='')
        self.assertEqual(self.codes(), ['pathway_confirm'])

    def test_a_declared_type_is_still_not_asked(self):
        self.app.chosen_pathway = 'university'
        self.app.save()
        self.offer(programme='SARJANA MUDA PSIKOLOGI DENGAN KEPUJIAN')
        self.assertEqual(self.codes(), [])

    def test_r4_a_clean_letter_asks_nothing(self):
        self.offer()
        self.assertEqual(self.codes(), [])

    def test_a_unique_pismp_letter_keeps_the_one_tap_confirm(self):
        # Review 2026-11-18: the PISMP one-tap confirm is checked BEFORE the clean match, so even a
        # letter the linker would link keeps it (CHANGELOG: "unique-bidang PISMP keep theirs").
        from unittest import mock
        course = {'course_id': 'PISMP-SJKT-BT', 'course_name': 'Bahasa Tamil (SJKT)', 'aliran': 'sjkt'}
        linked = ('', {'course_id': 'PISMP-SJKT-BT', 'course_name': 'Bahasa Tamil (SJKT)'}, 'pismp')
        self.offer(programme='PROGRAM IJAZAH SARJANA MUDA PERGURUAN', institution='IPG Kampus Contoh',
                   issuer='IPG Kampus Contoh', bidang_pengkhususan='Bahasa Tamil')
        with mock.patch('apps.scholarship.offer_pathway.resolve_pismp_course', return_value=course), \
                mock.patch('apps.scholarship.services.offer_link.plan_offer_link', return_value=linked):
            f = self.pathway()
        self.assertEqual([i['code'] for i in f['unresolved']], ['pathway_confirm'])
        self.assertEqual(f['unresolved'][0]['params']['course_id'], 'PISMP-SJKT-BT')

    def test_r8_no_context_line_change(self):
        from apps.scholarship.verdict_pathway import declared_degree
        self.pick(course_id='US6310001', course_name=SOCSCI, institution=USM, source='picker')
        self.assertEqual(declared_degree(self.app), '')


class NoOfferContextTest(_Tertiary):
    """R8: the no-offer line names her degree(s)."""

    def declared(self):
        items = self.pathway()['evidence']
        return [i['params']['pathway'] for i in items if i['code'] == 'pathway_declared']

    def test_her_own_pick(self):
        self.pick(course_id='US6310001', course_name=SOCSCI, institution=USM, source='picker')
        self.assertEqual(self.declared(), [f'{SOCSCI} — {USM}'])

    def test_her_top_choices(self):
        self.app.top_choices = [
            {'rank': 1, 'course_id': 'US6310001', 'course_name': 'Sains Kemasyarakatan', 'institution': USM},
            {'rank': 2, 'course_id': '', 'course_name': '', 'institution': ''},
            {'rank': 3, 'course_id': 'US6220001', 'course_name': 'Sastera', 'institution': USM}]
        self.app.save()
        self.assertEqual(self.declared(), [f'Sains Kemasyarakatan — {USM}; Sastera — {USM}'])

    def test_the_autofill_labels_are_not_her_pick(self):
        self.app.chosen_programme = {'course_name': 'X', 'institution': USM, 'source': 'offer_letter_auto'}
        self.app.chosen_pathway = 'university'
        self.app.save()
        self.assertEqual(self.declared(), ['university'])

    def test_nothing_declared_shows_nothing(self):
        self.assertEqual(self.declared(), [])


class DoorsTest(_Tertiary):
    def test_check2_sync_closes_a_stale_ask(self):
        from apps.scholarship.check2_confirms import _sync_pathway_confirm
        self.offer()
        item = ResolutionItem.objects.create(application=self.app, source='check2', code='pathway_undeclared',
                                             fact='pathway', kind='explanation', params={})
        now = timezone.now()
        _sync_pathway_confirm(self.app, {'pathway_undeclared': item}, now)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', 'system'))

    def test_check2_sync_raises_the_pick_ask(self):
        from apps.scholarship.check2_confirms import _sync_pathway_confirm
        self.offer(programme='SARJANA MUDA PSIKOLOGI DENGAN KEPUJIAN')
        self.assertTrue(_sync_pathway_confirm(self.app, {}, timezone.now(), may_ask=True))
        item = ResolutionItem.objects.get(application=self.app, code='pathway_undeclared')
        self.assertEqual((item.source, item.kind, item.status), ('check2', 'explanation', 'open'))

    # A NEW pathway ask obeys the stage gate (the Completed stage only), like the household ask.
    def test_check2_sync_raises_no_new_ask_when_the_machine_may_not_ask(self):
        from apps.scholarship.check2_confirms import _sync_pathway_confirm
        self.offer(programme='SARJANA MUDA PSIKOLOGI DENGAN KEPUJIAN')
        self.assertIn('pathway_undeclared', self.codes())
        self.assertFalse(_sync_pathway_confirm(self.app, {}, timezone.now(), may_ask=False))
        self.assertFalse(_sync_pathway_confirm(self.app, {}, timezone.now()))   # shortlisted: worked out
        self.assertFalse(ResolutionItem.objects.filter(application=self.app, source='check2').exists())

    # An OPEN pathway ask follows the live verdict's params (whatever the stage), as the household
    # ask does; a key the verdict no longer gives goes too. No re-notify, the ask stays open.
    def test_an_open_ask_follows_the_live_params(self):
        from apps.scholarship.check2_confirms import _sync_pathway_confirm
        self.offer(programme='SARJANA MUDA PSIKOLOGI DENGAN KEPUJIAN')
        live = next(i['params'] for i in self.pathway()['unresolved'] if i['code'] == 'pathway_undeclared')
        item = ResolutionItem.objects.create(application=self.app, source='check2', code='pathway_undeclared',
                                             fact='pathway', kind='explanation',
                                             params={'programme': 'OLD PROGRAMME', 'stale': 1})
        self.assertFalse(_sync_pathway_confirm(self.app, {'pathway_undeclared': item}, timezone.now()))
        item.refresh_from_db()
        self.assertEqual((item.status, item.params), ('open', live))
        self.assertNotIn('stale', item.params)

    def test_autofill_links_the_804_course(self):
        from apps.scholarship.services.offer_sync import autofill_pathway_from_offer
        self.app.pathway_certainty = 'sure'
        self.app.chosen_programme = {'course_name': 'SARJANA MUDA SAINS KEMASYARAKATAN DENGAN KEPUJIAN',
                                     'institution': 'UNIVERSITI SAINS MALAYSIA', 'source': 'offer_letter_auto'}
        self.app.save()
        self.offer()
        autofill_pathway_from_offer(self.app)
        self.app.refresh_from_db()
        self.assertEqual(self.app.chosen_programme.get('course_id'), 'US6310001')
        self.assertEqual(self.codes(), [])

    def test_the_linker_takes_the_804_labels(self):
        from apps.scholarship.pathway_engine import student_offer_check
        from apps.scholarship.services.offer_link import plan_offer_link
        self.app.chosen_programme = {'course_name': 'SARJANA MUDA SAINS KEMASYARAKATAN DENGAN KEPUJIAN',
                                     'institution': 'UNIVERSITI SAINS MALAYSIA', 'source': 'offer_letter_auto'}
        self.app.save()
        offer = self.offer()
        reason, new_cp, _ = plan_offer_link(self.app, offer, student_offer_check(offer))
        self.assertEqual(reason, '')
        self.assertEqual(new_cp['course_id'], 'US6310001')

    def test_an_empty_pick_is_filled_from_a_clean_letter(self):
        from apps.scholarship.pathway_engine import student_offer_check
        from apps.scholarship.services.offer_link import fill_empty_pick
        offer = self.offer()
        self.assertTrue(fill_empty_pick(self.app, offer, student_offer_check(offer)))
        self.app.refresh_from_db()
        self.assertEqual(self.app.chosen_programme['course_id'], 'US6310001')
