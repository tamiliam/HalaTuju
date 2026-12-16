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


def _doc(app, doc_type, member, fields=None, *, status='genuine', size=None):
    """A document with its own path and its own size (1.2.0: a source with the card's size, or no
    size, is the card's own file). A source is Layer-1 ``genuine`` unless ``status`` says otherwise
    (None: no verdict stored); the card itself carries no verdict."""
    n = ApplicantDocument.objects.count()
    vf = {'fields': fields} if fields is not None else {}
    if status is not None and doc_type != 'parent_ic':
        vf['authenticity'] = {'status': status}
    return create_document(application=app, doc_type=doc_type, household_member=member,
                           storage_path=f'test/{doc_type}/{n}', content_type='image/jpeg',
                           size=size if size is not None else 100_000 + n, vision_fields=vf)


def _bc(app, father=FATHER_NRIC, mother=MOTHER_NRIC):
    """The student's birth certificate, read separately: it prints both parents' numbers."""
    return _doc(app, 'birth_certificate', '', {
        'bc_child_name': 'ARUN A/L KUMAR', 'bc_child_nric': STUDENT_NRIC,
        'bc_father_name': 'KUMAR A/L RAJU', 'bc_father_nric': father,
        'bc_mother_name': 'SARASWATHY A/P MUTHU', 'bc_mother_nric': mother})


def _with_bc(**kw):
    app = _app(**kw)
    _bc(app)
    return app


SLIP_TEXT = 'SLIP GAJI NOVEMBER\nGAJI POKOK 2,100.00\nKWSP 231.00\nNO K/P 700101-14-5677\n'


def _keep(test, doc, text=SLIP_TEXT):
    """Store ``doc``'s kept OCR text (1.2.1: a slip or EPF source counts only with it)."""
    from apps.scholarship import ocr_keep
    with test.captureOnCommitCallbacks(execute=True):
        test.assertTrue(ocr_keep.keep(doc, text, source='vision_ocr', reader='test'))
    return doc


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
        doc, g = _read(_doc(_with_bc(), 'parent_ic', 'father'), nric=FATHER_NRIC, name='KUMAR A/L RAJU')
        g.assert_not_called()
        self.assertEqual(doc.vision_nric, FATHER_NRIC)
        self.assertEqual(doc.vision_fields['capture'], 'deterministic')
        bc = ApplicantDocument.objects.get(application=doc.application, doc_type='birth_certificate')
        self.assertEqual(doc.vision_fields['parent_ic_rules'],
                         {'version': PARENT_IC_RULES_VERSION, 'failed': '',
                          'sources': [{'id': bc.pk, 'type': 'birth_certificate'}]})

    def test_a_clean_mothers_card_never_asks_the_ai(self):
        doc, g = _read(_doc(_with_bc(), 'parent_ic', 'mother'), nric=MOTHER_NRIC,
                       name='SARASWATHY A/P MUTHU')
        g.assert_not_called()
        self.assertEqual(doc.vision_fields['capture'], 'deterministic')


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=True)
class TheNumberMustBeCorroboratedEndToEnd(TestCase):
    """1.1.0: a clean read stands free only when a separate document of that member carries the
    same 12 digits; one misread birth-year digit (the 29 Nov census case) goes to the AI."""

    def _rules_and_ai_calls(self, app, member, nric, name):
        doc, g = _read(_doc(app, 'parent_ic', member), nric=nric, name=name)
        return doc.vision_fields['parent_ic_rules']['failed'], g.call_count

    def test_no_other_document_goes_to_the_ai(self):
        self.assertEqual(self._rules_and_ai_calls(_app(), 'father', FATHER_NRIC, 'KUMAR A/L RAJU'),
                         ('no_corroboration', 1))

    def test_a_birth_year_misread_with_the_true_number_on_the_bc_goes_to_the_ai(self):
        self.assertEqual(self._rules_and_ai_calls(_with_bc(), 'father', '710101-14-5677', 'KUMAR A/L RAJU'),
                         ('corroboration_mismatch', 1))

    def test_the_fathers_own_salary_slip_corroborates(self):
        app = _app()
        _keep(self, _doc(app, 'salary_slip', 'father', {'nric': '700101145677'}))
        self.assertEqual(self._rules_and_ai_calls(app, 'father', FATHER_NRIC, 'KUMAR A/L RAJU'), ('', 0))

    def test_a_bc_and_a_slip_that_disagree_go_to_the_ai(self):
        app = _with_bc()
        _keep(self, _doc(app, 'salary_slip', 'father', {'nric': '710101-14-5677'}))
        self.assertEqual(self._rules_and_ai_calls(app, 'father', FATHER_NRIC, 'KUMAR A/L RAJU'),
                         ('corroboration_mismatch', 1))

    def test_the_mothers_slip_never_corroborates_the_fathers_card(self):
        app = _app()
        _doc(app, 'salary_slip', 'mother', {'nric': FATHER_NRIC})
        self.assertEqual(self._rules_and_ai_calls(app, 'father', FATHER_NRIC, 'KUMAR A/L RAJU'),
                         ('no_corroboration', 1))

    def test_the_bc_mother_number_never_corroborates_the_fathers_card(self):
        app = _app()
        _bc(app, father='', mother=FATHER_NRIC)
        self.assertEqual(self._rules_and_ai_calls(app, 'father', FATHER_NRIC, 'KUMAR A/L RAJU'),
                         ('no_corroboration', 1))


class TheSeparateDocuments(TestCase):
    """``parent_ic_corroboration``: which documents may vouch for a parent's number."""

    def _numbers(self, card):
        from apps.scholarship.income_engine import parent_ic_corroboration
        return parent_ic_corroboration(card)

    def test_the_bc_and_the_members_own_proofs(self):
        app = _with_bc()
        _doc(app, 'salary_slip', 'father', {'nric': 'A'})
        _doc(app, 'epf', 'father', {'nric': 'B'})
        _doc(app, 'epf', 'mother', {'nric': 'C'})
        self.assertCountEqual(self._numbers(_doc(app, 'parent_ic', 'father')),
                              [FATHER_NRIC, 'A', 'B'])
        self.assertCountEqual(self._numbers(_doc(app, 'parent_ic', 'mother')), [MOTHER_NRIC, 'C'])

    def test_a_brother_has_no_bc_number(self):
        app = _with_bc()
        self.assertEqual(self._numbers(_doc(app, 'parent_ic', 'brother')), [])

    def test_a_bc_of_another_child_does_not_count(self):
        app = _app()
        bc = _bc(app)
        bc.vision_fields['fields']['bc_child_name'] = 'MEENA A/P SUBRAMANIAM'
        bc.save(update_fields=['vision_fields'])
        self.assertEqual(self._numbers(_doc(app, 'parent_ic', 'father')), [])

    def test_a_document_with_the_cards_own_image_does_not_count(self):
        app = _app()
        card = _doc(app, 'parent_ic', 'father')
        slip = _doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC})
        slip.storage_path = card.storage_path
        slip.save(update_fields=['storage_path'])
        self.assertEqual(self._numbers(card), [])

    def _str_app(self, earner):
        app = make_application('profile_complete', income_route='str', income_earner=earner,
                               student=make_student(nric=STUDENT_NRIC, name='Arun A/L Kumar'),
                               father_name='Kumar A/L Raju', mother_name='Saraswathy A/P Muthu',
                               other_family_members=[])
        _doc(app, 'str', '', {'recipient_nric': MOTHER_NRIC})
        _doc(app, 'salary_slip', '', {'nric': 'U'})
        return app

    def test_on_the_str_route_the_str_and_untagged_proofs_are_the_earners_only(self):
        app = self._str_app('mother')
        self.assertCountEqual(self._numbers(_doc(app, 'parent_ic', 'mother')), [MOTHER_NRIC, 'U'])
        self.assertEqual(self._numbers(_doc(app, 'parent_ic', 'father')), [])

    def test_on_a_blank_wizard_an_untagged_proof_counts_for_nobody(self):
        app = self._str_app('')
        self.assertEqual(self._numbers(_doc(app, 'parent_ic', 'father')), [])

    def test_a_fault_reads_as_no_corroboration(self):
        app = _with_bc()
        card = _doc(app, 'parent_ic', 'father')
        with patch('apps.scholarship.income_engine.parent_ic_sources.live_docs',
                   side_effect=RuntimeError('boom')):
            self.assertEqual(self._numbers(card), [])

    def test_on_the_salary_route_an_untagged_proof_counts_for_nobody(self):
        """Should-fix: the untagged member is read on the STR route only (route == 'str')."""
        app = _app()
        _doc(app, 'salary_slip', '', {'nric': FATHER_NRIC})
        self.assertEqual(self._numbers(_doc(app, 'parent_ic', 'father')), [])

    def test_on_an_unset_route_an_untagged_proof_counts_for_nobody(self):
        app = make_application('profile_complete', income_route='', income_earner='father',
                               student=make_student(nric=STUDENT_NRIC, name='Arun A/L Kumar'),
                               father_name='Kumar A/L Raju', other_family_members=[])
        _doc(app, 'salary_slip', '', {'nric': FATHER_NRIC})
        self.assertEqual(self._numbers(_doc(app, 'parent_ic', 'father')), [])


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=True)
class OnlyASeparateGenuineDocumentCounts(TestCase):
    """1.2.0 (part A review BLOCKER): every upload key carries the doc type and a fresh random id, so
    the same photo filed as a proof never shares the card's storage path. A source counts only when
    it is genuine, is not the card's own file (size + content type) and its kept text is not the
    card's own page (1.2.1: a slip or EPF must HAVE kept text). Each case below must go to the AI.
    The slips that test another guard keep clean text, so only that guard can drop them."""

    CARD_TEXT = f'MYKAD\nWARGANEGARA\n{FATHER_NRIC}\nKUMAR A/L RAJU\nLELAKI\n'

    def _keep(self, doc, text=SLIP_TEXT):
        return _keep(self, doc, text)

    def _judged(self, app, card, text=None):
        with self.captureOnCommitCallbacks(execute=True):
            doc, g = _read(card, nric=FATHER_NRIC, name='KUMAR A/L RAJU', text=text or self.CARD_TEXT)
        return doc.vision_fields['parent_ic_rules']['failed'], g.call_count

    def _same_photo_filed_as(self, doc_type, field):
        app = make_application('profile_complete', income_route='str' if doc_type == 'str' else 'salary',
                               income_earner='father', income_working_members=['father'],
                               student=make_student(nric=STUDENT_NRIC, name='Arun A/L Kumar'),
                               father_name='Kumar A/L Raju', other_family_members=[])
        card = _doc(app, 'parent_ic', 'father', size=123_456)
        member = '' if doc_type == 'str' else 'father'
        proof = _doc(app, doc_type, member, {field: FATHER_NRIC}, size=123_456)
        return app, card, proof

    def test_the_same_photo_filed_as_a_salary_slip_goes_to_the_ai(self):
        app, card, _ = self._same_photo_filed_as('salary_slip', 'nric')
        self.assertEqual(self._judged(app, card), ('no_corroboration', 1))

    def test_the_same_photo_filed_as_epf_goes_to_the_ai(self):
        app, card, _ = self._same_photo_filed_as('epf', 'nric')
        self.assertEqual(self._judged(app, card), ('no_corroboration', 1))

    def test_the_same_photo_filed_as_str_goes_to_the_ai(self):
        app, card, _ = self._same_photo_filed_as('str', 'recipient_nric')
        self.assertEqual(self._judged(app, card), ('no_corroboration', 1))

    def test_the_same_photo_resaved_at_another_size_is_caught_by_its_kept_text(self):
        """Size differs (a re-save), but the slip slot's kept text is the card's face."""
        for doc_type, field, text in (('salary_slip', 'nric', self.CARD_TEXT),
                                      ('epf', 'nric', 'WARGANEGARA ' + FATHER_NRIC),
                                      ('str', 'recipient_nric', 'KUMAR A/L RAJU ' + FATHER_NRIC)):
            with self.subTest(doc_type=doc_type):
                app, card, proof = self._same_photo_filed_as(doc_type, field)
                proof.size = 99_999
                proof.save(update_fields=['size'])
                self._keep(proof, text)
                card_text = text if doc_type == 'str' else None   # the STR case: the card's own text
                self.assertEqual(self._judged(app, card, card_text), ('no_corroboration', 1))

    def test_a_slip_flagged_not_genuine_goes_to_the_ai(self):
        for status in ('suspect', 'not_salary_slip', 'low_confidence'):
            with self.subTest(status=status):
                app = _app()
                self._keep(_doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC}, status=status))
                self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')),
                                 ('no_corroboration', 1))

    def test_a_proof_with_no_verdict_yet_goes_to_the_ai(self):
        for status in (None, 'unchecked'):
            with self.subTest(status=status):
                app = _app()
                self._keep(_doc(app, 'epf', 'father', {'nric': FATHER_NRIC}, status=status))
                self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')),
                                 ('no_corroboration', 1))

    def test_a_bc_with_no_verdict_yet_goes_to_the_ai(self):
        app = _app()
        bc = _bc(app)
        bc.vision_fields.pop('authenticity')
        bc.save(update_fields=['vision_fields'])
        self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')), ('no_corroboration', 1))

    def test_a_proof_of_unknown_size_goes_to_the_ai(self):
        app = _app()
        self._keep(_doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC}, size=0))
        self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')), ('no_corroboration', 1))

    def test_a_combined_ic_and_payslip_page_goes_to_the_ai(self):
        """One scan of the card beside the payslip, filed in both slots at different sizes: the
        slip reads genuine on its wage labels, but its kept text shows the card's face."""
        app = _app()
        combined = self.CARD_TEXT + SLIP_TEXT
        slip = _doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC})
        self._keep(slip, combined)
        self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father'), combined),
                         ('no_corroboration', 1))

    def test_a_genuine_separate_slip_still_corroborates(self):
        app = _app()
        slip = self._keep(_doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC}))
        card = _doc(app, 'parent_ic', 'father')
        self.assertEqual(self._judged(app, card), ('', 0))
        card.refresh_from_db()
        self.assertEqual(card.vision_fields['parent_ic_rules']['sources'],
                         [{'id': slip.pk, 'type': 'salary_slip'}])

    def test_a_genuine_slip_with_no_kept_text_goes_to_the_ai(self):
        """1.2.1 (final review should-fix 1): with no kept text the text guard cannot run, so a
        combined IC + payslip scan (genuine on its wage fields, another size) would stand free. The
        slip is dropped; the card goes to the AI."""
        app = _app()
        _doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC})
        self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')), ('no_corroboration', 1))

    def test_text_kept_between_the_two_reads_never_passes_both_guards(self):
        """Part A review nit (part B): the "no text" read runs FIRST. The card's own face, kept on
        the slip just after that read, then meets the "same page" read, so the slip never stands."""
        from django.utils import timezone
        from apps.scholarship import ocr_keep
        from apps.scholarship.models import ApplicantDocumentOcrText
        app = _app()
        slip = _doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC})
        real, calls = ocr_keep.ids_with_kept_text_like, []

        def read_then_keep(doc_ids, **kw):
            out = real(doc_ids, **kw)
            calls.append(kw.get('or_none', False))
            if len(calls) == 1:
                ApplicantDocumentOcrText.objects.create(document=slip, text=self.CARD_TEXT,
                                                        source='vision_ocr', reader='test',
                                                        stored_at=timezone.now())
            return out
        with patch.object(ocr_keep, 'ids_with_kept_text_like', side_effect=read_then_keep):
            judged = self._judged(app, _doc(app, 'parent_ic', 'father'))
        self.assertEqual(calls[0], True)                 # the or_none read came first
        self.assertEqual(judged, ('no_corroboration', 1))

    def test_a_genuine_epf_with_no_kept_text_goes_to_the_ai(self):
        app = _app()
        _doc(app, 'epf', 'father', {'nric': FATHER_NRIC})
        self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')), ('no_corroboration', 1))

    def test_blank_kept_text_on_a_slip_is_no_kept_text(self):
        from django.utils import timezone
        from apps.scholarship.models import ApplicantDocumentOcrText
        app = _app()
        slip = _doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC})
        ApplicantDocumentOcrText.objects.create(document=slip, text='  \n', source='vision_ocr',
                                                reader='test', stored_at=timezone.now())
        self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')), ('no_corroboration', 1))

    def test_a_slip_with_no_kept_text_leaves_the_bc_to_decide(self):
        app = _with_bc()
        _doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC})
        card = _doc(app, 'parent_ic', 'father')
        self.assertEqual(self._judged(app, card), ('', 0))
        card.refresh_from_db()
        self.assertEqual([s['type'] for s in card.vision_fields['parent_ic_rules']['sources']],
                         ['birth_certificate'])

    def test_a_slip_with_no_kept_text_that_disagrees_still_vetoes(self):
        """Final review round 2: 1.2.0 sent this card to the AI (the slip disagrees), so 1.2.1 must
        too. The textless slip or EPF can refuse, never corroborate (an agreeing one is never listed:
        ``test_a_slip_with_no_kept_text_leaves_the_bc_to_decide``)."""
        for doc_type in ('salary_slip', 'epf'):
            with self.subTest(doc_type=doc_type):
                app = _with_bc()
                _doc(app, doc_type, 'father', {'nric': '760620-08-5671'})
                card = _doc(app, 'parent_ic', 'father')
                self.assertEqual(self._judged(app, card), ('corroboration_mismatch', 1))
                card.refresh_from_db()
                self.assertNotIn('sources', card.vision_fields['parent_ic_rules'])

    def test_a_bc_or_str_with_no_kept_text_still_counts(self):
        """1.2.1 keeps 1.2.0 on these two: their own Layer-1 type check rejects a MyKad photo."""
        app = _app()
        _bc(app)
        self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')), ('', 0))
        app = make_application('profile_complete', income_route='str', income_earner='father',
                               student=make_student(nric=STUDENT_NRIC, name='Arun A/L Kumar'),
                               father_name='Kumar A/L Raju', other_family_members=[])
        _doc(app, 'str', '', {'recipient_nric': FATHER_NRIC})
        self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')), ('', 0))

    def test_a_dropped_source_leaves_the_others_to_decide(self):
        """A same-photo slip is dropped; the genuine BC alone still corroborates."""
        app = _with_bc()
        card = _doc(app, 'parent_ic', 'father', size=55_555)
        _doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC}, size=55_555)
        self.assertEqual(self._judged(app, card), ('', 0))
        card.refresh_from_db()
        self.assertEqual([s['type'] for s in card.vision_fields['parent_ic_rules']['sources']],
                         ['birth_certificate'])

    def test_a_birth_certificate_printing_the_parents_citizenship_still_corroborates(self):
        """A real BC prints 'WARGANEGARA' (43 of 44 local ones): only the card's back-face words
        drop it; with them it goes to the AI."""
        for text, want in (('SIJIL KELAHIRAN\nTaraf Kewarganegaraan : WARGANEGARA\n', ('', 0)),
                           ('WARGANEGARA\nKETUA PENGARAH PENDAFTARAN NEGARA\n', ('no_corroboration', 1))):
            with self.subTest(want=want):
                app = _app()
                self._keep(_bc(app), text)
                self.assertEqual(self._judged(app, _doc(app, 'parent_ic', 'father')), want)

    def test_no_number_is_recorded_with_the_sources(self):
        app = _app()
        self._keep(_doc(app, 'salary_slip', 'father', {'nric': FATHER_NRIC}))
        card = _doc(app, 'parent_ic', 'father')
        self.assertEqual(self._judged(app, card), ('', 0))
        card.refresh_from_db()
        stored = str(card.vision_fields['parent_ic_rules'])
        self.assertNotIn('700101', stored)
        self.assertNotIn('KUMAR', stored)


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


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=True)
class ACleanCardDuringAnOutage(TestCase):
    """Part A review nit 5: a clean card never asks, so an AI outage (402) leaves no deferral mark."""

    def test_a_402_on_a_clean_parent_card_defers_nothing(self):
        from apps.scholarship.read_errors import (IC_SECOND_OPINION_ERROR, IC_SECOND_OPINION_UNTIL,
                                                  ic_second_opinion_deferred)
        doc, g = _read(_doc(_with_bc(), 'parent_ic', 'father'), nric=FATHER_NRIC,
                       name='KUMAR A/L RAJU', second={'_error': 'gemini 402: prepay credit exhausted'})
        g.assert_not_called()
        self.assertFalse(ic_second_opinion_deferred(doc))
        for key in (IC_SECOND_OPINION_ERROR, IC_SECOND_OPINION_UNTIL, 'ic_second_opinion'):
            self.assertNotIn(key, doc.vision_fields)
        self.assertEqual(doc.vision_nric, FATHER_NRIC)


class TheOutcomeIsNeverServed(TestCase):
    """Part A review 2: ``parent_ic_rules`` never reaches a page (a failed code would coach a retype);
    the stored read keeps it."""

    def test_the_served_copy_drops_parent_ic_rules(self):
        from rest_framework import serializers as drf
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        doc = _doc(_app(), 'parent_ic', 'father')
        doc.vision_fields = {'capture': 'ai', 'student_verdict': 'ok',
                             'parent_ic_rules': {'version': PARENT_IC_RULES_VERSION, 'failed': 'name_mismatch'}}
        with patch.object(drf.ModelSerializer, 'to_representation',
                          lambda self, inst: {'id': 1, 'vision_fields': inst.vision_fields}), \
                patch('apps.scholarship.serializers.documents._served_chips', return_value=([], None)):
            data = ApplicantDocumentSerializer().to_representation(doc)
        # a kept key survives; TD-923: capture is dropped from the student copy too
        self.assertEqual(data['vision_fields'], {'student_verdict': 'ok'})
        self.assertIn('parent_ic_rules', doc.vision_fields)


class NothingReadsTheOutcome(TestCase):
    """Part A review 3: ``failed == ''`` only means "no AI needed" (the reference names are typed by the
    applicant), never an identity pass. Only the writer (``vision/ic.py``) and the serializer that
    strips it may name the key; any verdict, gate, chip or relationship reader would fail here."""

    ALLOWED = {'vision/ic.py', 'serializers/documents.py', 'vision/parent_ic_checks.py'}

    def test_no_production_module_reads_parent_ic_rules(self):
        import pathlib
        import re
        root = pathlib.Path(vision_ic.__file__).resolve().parents[1]
        pattern = re.compile(r"parent_ic_rules|PARENT_IC_RULES\b(?!_VERSION)")
        readers = set()
        for path in root.rglob('*.py'):
            rel = path.relative_to(root).as_posix()
            if rel.startswith(('tests/', 'eval/', 'migrations/')):
                continue
            if pattern.search(path.read_text(encoding='utf-8')):
                readers.add(rel)
        self.assertEqual(readers - self.ALLOWED, set())


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class TheFallbackSwitchStillWins(TestCase):

    def test_off_means_no_ai_even_for_a_failed_parent_card(self):
        _, g = _read(_doc(_app(), 'parent_ic', 'father'), nric='701301-14-5677', name='KUMAR A/L RAJU')
        g.assert_not_called()
