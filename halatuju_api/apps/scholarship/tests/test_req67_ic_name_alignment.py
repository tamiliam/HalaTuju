"""Request #67 scope 3 (2026-11-14): one name — align it to the IC, lock it, and the 559 short read.

The owner's decisions D1-D6 (docs/plans/req67-scope3-ic-name-alignment-brief.md):

* D1/D2 — the name read off the student's OWN MyKad becomes ``profile.name`` when that is safe:
  exact NRIC, a clean read, and the card's name the SAME RAW WORDS as the typed profile name or one
  of the profile's signatures (only case, spaces and marker spacing tidied: a glued or split word, a
  dropped or different connector, BIN for BINTI, a missing apostrophe are not). On an upload it runs
  once the staged card is promoted. ``declaration_name`` is never rewritten.
* D3 — once ``nric_verified`` is on, a STUDENT write may change the name only to the card's own
  (the student's own genuine card, exact NRIC, clean read; the card's name as written, or with a
  word glued or split): the /profile PUT is refused 403 ``name_locked``; the apply-form sync and
  the submit-time signature promotion keep the stored name silently.
* D4 — a student card whose name reads SHORT of the typed name (a strict subset) asks the AI second
  reader, and the AI's full name is taken when it matches; so does a read SHORT of a name the
  student signed. A deterministic match, or a read LONGER than the typed name, is never replaced;
  parent cards keep their rule.
* D5 — ``align_profile_names_to_ic``: dry run by default, ids and counts only.
* Third pass — a card an officer asked for is her card (H1); a kept second-opinion answer is reused
  only by an automatic re-run of the same image, model and prompt (M1), and never counts as the
  service answering (L1). Fourth pass: the newest live card is taken first, so an older card never
  answers for a newer one that reads no name; a fallback model's answer is never reused.
* D6 — align before the lock, so the lock compares the card with the name it will hold; two
  separate never-raise steps, so a failed alignment never costs the lock.
* Scope 3b (2026-11-15, docs/plans/req67-scope3b-align-tidy-brief.md) — a name whose words already
  are the card's (only marker spacing apart) is ALREADY: nothing written, nothing offered; a name
  that aligns is stored as the card's words tidied, never the card's raw spacing.

Every name and NRIC here is invented. No model is ever called (Storage, Vision and Gemini are mocked).
"""
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses import profile_claim
from apps.courses.models import StudentProfile
from apps.scholarship import identity, upload_read, vision
from apps.scholarship.models import ApplicantDocument, StudentActivity
from apps.scholarship.models.activity import EVENT_NAME_ALIGNED_TO_IC
from apps.scholarship.read_errors import IC_SECOND_OPINION_ERROR
from apps.scholarship.services.profile_sync import sync_profile_fields
from apps.scholarship.tests.doc_keys import issued_key
from apps.scholarship.tests.factories import (
    auth_token, create_document, make_application, make_cohort, make_student,
)

TEST_JWT_SECRET = 'test-supabase-jwt-secret'
_IMAGE = b'\xff\xd8\xff\xe0 not a real jpeg, never decoded'

# 177's shape: the signature (5 words) is exactly the card; the profile was edited to 3 of them.
CARD = 'NIRMALA DEVI A/P GANESAN MOORTHY'
SHORT_EDIT = 'NIRMALA DEVI GANESAN'
NRIC = '030303-10-4426'
OTHER_NRIC = '030303-10-4427'          # one digit off: maybe not her card

# 559's shape: a 7-word name on two card lines; the layout read kept only the first 4 words.
FULL7 = 'KAVINAYA SHREE A/P ODAYAPPAN SELLAIYAH PILLAI KUMARAVEL'
FIRST4 = 'KAVINAYA SHREE A/P ODAYAPPAN'
NRIC7 = '000101-08-5512'


def _student(name, nric, **kw):
    return make_student(name=name, nric=nric, **kw)


def _ic(app, *, name=CARD, nric=NRIC, doc_type='ic', member='', error='', vf=None, **kw):
    """A card whose read is already stored (genuine, so the lock can be taken). A second card in the
    same slot REPLACES the live one, as an upload does (the older is superseded), so the newest
    card is the student's own live card (``latest_live_ic`` reads that slot only)."""
    fields = {'authenticity': {'status': 'genuine'}, 'capture': 'deterministic'}
    fields.update(vf or {})
    if 'request_code' not in kw and kw.get('superseded_at') is None:
        ApplicantDocument.objects.filter(
            application=app, doc_type=doc_type, household_member=member, request_code='',
            superseded_at__isnull=True).update(superseded_at=timezone.now())
        kw['request_code'] = ''
    kw.setdefault('storage_path', f'test/{doc_type}/{ApplicantDocument.objects.count()}')
    kw.setdefault('content_type', 'image/jpeg')
    return create_document(application=app, doc_type=doc_type, household_member=member,
                           vision_name=name, vision_nric=nric, vision_run_at=timezone.now(),
                           vision_error=error, vision_fields=fields, **kw)


def _lead_model():
    from apps.scholarship.profile_engine import MODEL_CASCADE
    return MODEL_CASCADE[0]


def _answers(second):
    """The mocked second reader: ``second`` as the lead model's answer (``None``: must not be asked)."""
    if second is None:
        return AssertionError('no second opinion')
    return lambda *a, **k: {'_model': _lead_model(), **second}


def _read(doc, *, name, nric, second=None, fresh=False):
    """The real MyKad pipeline: Vision answers ``name``/``nric``; the mocked Gemini answers ``second``
    (``None``: it must not be asked). Returns the Gemini mock."""
    ocr = {'nric': nric, 'name': name, 'address': '', 'error': None}
    with patch('apps.scholarship.vision._fetch_image_bytes', return_value=_IMAGE), \
            patch('apps.scholarship.vision.extract_mykad', return_value=ocr), \
            patch('apps.scholarship.vision._gemini_ic_second_opinion', side_effect=_answers(second)) as g:
        vision.run_vision_for_document(doc, fresh=fresh)
    doc.refresh_from_db()
    return g


def upload_and_read_ic(test, app, tag, *, name=CARD, nric=NRIC, second=None, request_code=''):
    """An IC upload through the real API, then its queued read (``upload_read.run_read``: read, judge,
    promote). ``request_code`` is the Action Centre's upload for an officer's request. Only Storage,
    Vision, Gemini and the genuineness model are mocked. Returns the document."""
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(app.profile)}')
    ocr = {'nric': nric, 'name': name, 'address': '', 'error': None}
    body = {'doc_type': 'ic', 'storage_path': issued_key(app, 'ic', tag), 'content_type': 'image/jpeg',
            'original_filename': f'{tag}.jpg', 'size': 1000}
    if request_code:
        body['request_code'] = request_code
        from apps.scholarship.models import ResolutionItem   # H6: only a real officer request's code is accepted
        ResolutionItem.objects.get_or_create(application=app, code=request_code, doc_type='ic',
                                             defaults=dict(kind='doc', source='officer', status='open'))
    with override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                           DOC_GENUINENESS_CHECK_ENABLED=True, IC_GEMINI_FALLBACK_ENABLED=True), \
            patch('apps.scholarship.storage.object_exists', return_value=True), \
            patch('apps.scholarship.vision._fetch_image_bytes', return_value=_IMAGE + tag.encode()), \
            patch('apps.scholarship.vision.extract_mykad', return_value=ocr), \
            patch('apps.scholarship.vision.ic_genuineness', return_value={'status': 'genuine'}), \
            patch('apps.scholarship.vision._gemini_ic_second_opinion', side_effect=_answers(second)):
        r = client.post('/api/v1/scholarship/documents/', body, format='json')
        test.assertEqual(r.status_code, 201, r.content)
        outcome, _ = upload_read.run_read(r.json()['id'])
    test.assertEqual(outcome, 'done')
    return ApplicantDocument.objects.get(pk=r.json()['id'])


def _name_of(profile):
    profile.refresh_from_db()
    return profile.name


# ── D2: the alignment rule ─────────────────────────────────────────────────────────────────────


class The177Shape(TestCase):
    """Short profile name, signature == card: aligned, then the check is `match` and it locks."""

    def setUp(self):
        self.profile = _student(SHORT_EDIT, NRIC)
        self.app = make_application(student=self.profile, declaration_name=CARD)

    def test_aligned_then_a_match_and_locked(self):
        doc = _ic(self.app)
        self.assertEqual(identity.compare(doc, self.profile)['name'], 'partial')   # "partly matches"
        self.assertEqual(identity.align_name_to_ic(doc), identity.ALIGNED)
        self.assertEqual(_name_of(self.profile), CARD)
        vision._lock_nric_if_confirmed(doc)
        self.profile.refresh_from_db()
        self.assertTrue(self.profile.nric_verified)
        cmp_ = identity.compare(doc, self.profile)
        self.assertEqual((cmp_['name'], cmp_['nric']), ('match', 'match'))
        self.assertEqual(identity.flags(cmp_), [])

    def test_the_signature_is_never_rewritten(self):
        self.app.declaration_name = 'nirmala devi a/p ganesan moorthy'      # typed in lower case
        self.app.save(update_fields=['declaration_name'])
        identity.align_name_to_ic(_ic(self.app))
        self.app.refresh_from_db()
        self.assertEqual(self.app.declaration_name, 'nirmala devi a/p ganesan moorthy')
        self.assertEqual(_name_of(self.profile), CARD)

    def test_the_old_name_is_kept_on_an_internal_activity_row(self):
        doc = _ic(self.app)
        identity.align_name_to_ic(doc)
        row = StudentActivity.objects.get(application=self.app, event=EVENT_NAME_ALIGNED_TO_IC)
        self.assertTrue(row.internal)
        self.assertEqual(row.body, '')
        self.assertEqual(row.meta, {'old': SHORT_EDIT, 'new': CARD, 'document_id': doc.pk,
                                    'source': 'ic_read'})

    def test_through_the_ic_read_it_aligns_before_the_lock(self):
        """D6: the pipeline aligns, then locks — a 5-word read of a 3-word typed name is LONGER than
        the typed name, so no second opinion is asked."""
        doc = _ic(self.app, name='', nric='')
        g = _read(doc, name=CARD, nric=NRIC)
        g.assert_not_called()
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.name, CARD)
        self.assertTrue(self.profile.nric_verified)
        self.assertEqual(identity.compare(doc, self.profile)['name'], 'match')

    def test_a_failed_alignment_never_costs_the_upload_or_the_lock_step(self):
        doc = _ic(self.app, name='', nric='')
        with patch.object(identity, 'align_name_to_ic', side_effect=RuntimeError('boom')):
            _read(doc, name=CARD, nric=NRIC)
        self.assertEqual(doc.vision_name, CARD)                  # the read is stored regardless
        self.profile.refresh_from_db()
        self.assertTrue(self.profile.nric_verified)              # and the lock is still taken
        self.assertEqual(self.profile.name, SHORT_EDIT)          # (the alignment did not run)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET='test-supabase-jwt-secret',
                   DOC_GENUINENESS_CHECK_ENABLED=True, IC_GEMINI_FALLBACK_ENABLED=True)
class ThroughARealUpload(TestCase):
    """Review fix 1: an IC upload is STAGED (not live) while it is read, so the in-read alignment
    answers ``not_latest``; the name aligns when the judged card is promoted into the slot. Through
    the real API: the upload is queued, then ``upload_read.run_read`` reads, judges and promotes.
    Only Storage, Vision, Gemini and the genuineness model are mocked."""

    def setUp(self):
        self.profile = _student(SHORT_EDIT, NRIC, supabase_user_id='req67-real-upload')
        self.app = make_application('shortlisted', student=self.profile, declaration_name=CARD)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(self.profile)}')

    def _upload_and_read(self, tag, second=None, **kw):
        return upload_and_read_ic(self, self.app, tag, second=second, **kw)

    def test_a_short_profile_name_with_the_signature_on_the_card_ends_aligned_and_locked(self):
        doc = self._upload_and_read('first')
        self.assertIsNone(doc.superseded_at)                     # promoted into the live slot
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.name, CARD)
        self.assertTrue(self.profile.nric_verified)
        self.assertEqual(identity.compare(doc, self.profile)['name'], 'match')
        self.assertTrue(StudentActivity.objects.filter(
            application=self.app, event=EVENT_NAME_ALIGNED_TO_IC).exists())

    def test_a_name_that_does_not_match_the_card_ends_aligned_and_locked(self):
        """Second pass M1: the read's lock step ran while the card was staged, against the OLD
        name, and a mismatch does not lock; the promotion aligns the name to the signature (the
        card's exact words) and then takes the lock against the name it now holds."""
        from apps.scholarship.vision.names import name_match
        misspelt = 'NIRMALAH DEVY A/P GANESEN MURTHY'
        self.assertEqual(name_match(CARD, misspelt), 'mismatch')      # the shape under test
        self.profile.name = misspelt
        self.profile.save(update_fields=['name'])
        # A typed name the card disagrees with asks the second reader; it reads the card the same.
        doc = self._upload_and_read('first', second={'nric': NRIC, 'name': CARD, 'address': ''})
        self.assertIsNone(doc.superseded_at)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.name, CARD)
        self.assertTrue(self.profile.nric_verified)
        self.assertEqual(self.app.__class__.objects.get(pk=self.app.pk).declaration_name, CARD)

    def test_a_replacement_card_aligns_too(self):
        self._upload_and_read('first')
        self.profile.name = SHORT_EDIT          # (an admin edit, say: the system write still aligns)
        self.profile.save(update_fields=['name'])
        doc = self._upload_and_read('second')
        self.assertIsNone(doc.superseded_at)
        self.assertEqual(_name_of(self.profile), CARD)

    def test_a_card_an_officer_asked_for_is_her_card(self):
        """Third pass H1: her own card read a wrong digit (no lock, no alignment); an officer asks for
        a new IC; the Action Centre's upload carries the request's code and supersedes her own copy,
        so it is her ONLY live card. It gives the flags, the take-the-name offer, the alignment and
        the lock (it used to be skipped as a requested upload: locked on the short name, no fix)."""
        own = self._upload_and_read('own', nric=OTHER_NRIC,
                                    second={'nric': OTHER_NRIC, 'name': CARD, 'address': ''})
        self.profile.refresh_from_db()
        self.assertEqual((self.profile.name, self.profile.nric_verified), (SHORT_EDIT, False))
        asked = self._upload_and_read('asked', request_code='officer_3')
        own.refresh_from_db()
        self.assertIsNotNone(own.superseded_at)                  # the requested copy replaced hers
        self.assertEqual((asked.request_code, asked.superseded_at), ('officer_3', None))
        self.assertEqual(identity.latest_live_ic(self.profile).pk, asked.pk)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.name, CARD)                # aligned on the promotion
        self.assertTrue(self.profile.nric_verified)              # and locked against that name
        # An admin edits the name short again: the card still speaks, so she can take it back.
        self.profile.name = SHORT_EDIT
        self.profile.save(update_fields=['name'])
        self.assertTrue(identity.name_card_takeable(self.profile))
        self.assertTrue(identity.name_change_allowed(self.profile, CARD))
        with override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET):
            d = self.client.get('/api/v1/profile/').json()
        self.assertEqual((d['ic_card_nric'], d['ic_card_name']), (NRIC, CARD))
        self.assertTrue(d['name_locked'])
        self.assertTrue(d['name_card_takeable'])

    def test_a_blank_first_read_then_the_requested_card_ends_aligned_and_locked(self):
        """Third pass H1, the reviewer's run 2: her own card reads no name at all (nor does the second
        reader); the card an officer then asks for reads the whole name, and that one aligns and locks."""
        self._upload_and_read('own', name='', second={'nric': NRIC, 'name': '', 'address': ''})
        self.profile.refresh_from_db()
        self.assertEqual((self.profile.name, self.profile.nric_verified), (SHORT_EDIT, False))
        self.assertIsNone(identity.latest_live_ic(self.profile))      # a card with no name speaks for no one
        asked = self._upload_and_read('asked', request_code='officer_4')
        self.assertIsNone(asked.superseded_at)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.name, CARD)
        self.assertTrue(self.profile.nric_verified)
        self.assertEqual(identity.compare(asked, self.profile)['name'], 'match')


    def test_a_newer_card_that_reads_no_name_is_not_answered_for_by_an_older_one(self):
        """Fourth pass: her own card, then officer_1's card (promoted, aligned and locked), then
        officer_2's card, which reads no name. The NEWEST live card is taken first, and it has no name,
        so no card speaks for her: officer_1's older card never answers in its place, and /profile
        shows nothing from it."""
        self._upload_and_read('own')
        first = self._upload_and_read('asked-1', request_code='officer_1')
        self.assertIsNone(first.superseded_at)
        self.assertEqual(identity.latest_live_ic(self.profile).pk, first.pk)
        blank = self._upload_and_read('asked-2', request_code='officer_2', name='',
                                      second={'nric': NRIC, 'name': '', 'address': ''})
        self.assertIsNone(blank.superseded_at)                     # promoted: the newest live card
        self.assertEqual(blank.vision_name, '')
        self.assertIsNone(identity.latest_live_ic(self.profile))
        self.profile.refresh_from_db()
        self.profile.name = SHORT_EDIT          # an admin edit: the older card must not offer its name
        self.profile.save(update_fields=['name'])
        self.assertFalse(identity.name_card_takeable(self.profile))
        self.assertFalse(identity.name_change_allowed(self.profile, CARD))
        with override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET):
            d = self.client.get('/api/v1/profile/').json()
        self.assertEqual((d['ic_card_nric'], d['ic_card_name']), ('', ''))
        self.assertFalse(d['name_card_takeable'])


class WhenItAligns(TestCase):
    def test_the_profile_name_typed_in_another_case_is_already_the_cards(self):
        """Same words in the same order, only case and marker spacing apart: nothing to write (the stored
        name is tidied the same way). Same words in another order: see ``WhenItDoesNotAlign``."""
        profile = _student('nirmala devi a / p ganesan moorthy', NRIC)
        app = make_application(student=profile)                           # nothing signed
        self.assertEqual(identity.align_name_to_ic(_ic(app)), identity.ALREADY)
        self.assertEqual(_name_of(profile), CARD)

    def test_a_signature_on_another_of_her_applications_counts(self):
        profile = _student(SHORT_EDIT, NRIC)
        make_application(student=profile, declaration_name=CARD)
        later = make_application(student=profile, cohort=make_cohort(code='c-req67-later'))
        self.assertEqual(identity.align_name_to_ic(_ic(later)), identity.ALIGNED)

    def test_already_the_cards_name_writes_nothing(self):
        profile = _student(CARD, NRIC)
        app = make_application(student=profile)
        self.assertEqual(identity.align_name_to_ic(_ic(app)), identity.ALREADY)
        self.assertFalse(StudentActivity.objects.filter(event=EVENT_NAME_ALIGNED_TO_IC).exists())

    def test_a_dry_run_writes_nothing(self):
        profile = _student(SHORT_EDIT, NRIC)
        app = make_application(student=profile, declaration_name=CARD)
        self.assertEqual(identity.align_name_to_ic(_ic(app), write=False), identity.ALIGNED)
        self.assertEqual(_name_of(profile), SHORT_EDIT)


class WhenItDoesNotAlign(TestCase):
    def setUp(self):
        self.profile = _student(SHORT_EDIT, NRIC)
        self.app = make_application(student=self.profile, declaration_name=CARD)

    def _refused(self, doc, outcome):
        self.assertEqual(identity.align_name_to_ic(doc), outcome)
        self.assertEqual(_name_of(self.profile), SHORT_EDIT)
        self.assertFalse(StudentActivity.objects.filter(event=EVENT_NAME_ALIGNED_TO_IC).exists())

    def test_the_card_number_differs(self):
        self._refused(_ic(self.app, nric=OTHER_NRIC), identity.NRIC_DIFFERS)

    def test_the_read_errored(self):
        self._refused(_ic(self.app, error='could not fetch image'), identity.READ_NOT_CLEAN)

    def test_the_second_opinion_failed_or_is_pending(self):
        for vf in ({'ic_second_opinion': 'theirs'}, {'ic_second_opinion': 'ours'},
                   {IC_SECOND_OPINION_ERROR: 'All AI models failed: 503'}):
            with self.subTest(vf=vf):
                doc = _ic(self.app, vf=vf)
                self._refused(doc, identity.READ_NOT_CLEAN)
                doc.delete()

    def test_neither_the_profile_name_nor_any_signature_is_the_cards_name(self):
        self.app.declaration_name = SHORT_EDIT
        self.app.save(update_fields=['declaration_name'])
        self._refused(_ic(self.app), identity.NO_NAME_MATCH)

    def test_the_same_words_in_another_order_are_not_the_typed_name(self):
        """Second pass L2: the card's two name lines read swapped (MOORTHY first) are the same
        words, but not in the order she typed or signed: no write."""
        self._refused(_ic(self.app, name='MOORTHY NIRMALA DEVI A/P GANESAN'), identity.NO_NAME_MATCH)
        profile = _student('GANESAN MOORTHY NIRMALA DEVI A/P', '030303-10-4400')
        app = make_application(student=profile, declaration_name='GANESAN MOORTHY NIRMALA DEVI A/P')
        self.assertEqual(identity.align_name_to_ic(_ic(app, nric='030303-10-4400')),
                         identity.NO_NAME_MATCH)
        self.assertEqual(_name_of(profile), 'GANESAN MOORTHY NIRMALA DEVI A/P')

    def test_an_older_card_does_not_speak_for_her(self):
        old = _ic(self.app)
        _ic(self.app, name='SOMEBODY ELSE ALTOGETHER', nric=NRIC)
        self._refused(old, identity.NOT_LATEST)

    def test_a_parents_card_never_names_the_student(self):
        self._refused(_ic(self.app, doc_type='parent_ic', member='father'), identity.NOT_STUDENT_IC)

    def test_a_dropped_or_different_connector_or_apostrophe_is_not_the_same_words(self):
        """``name_match`` strips connectors and punctuation, so each pair below is its 'match'; the
        alignment keeps them as words, so none rewrites the typed name."""
        probes = (('KUMAR RAJ', 'KUMAR A/L RAJ'), ('ALI BINTI ABU', 'ALI BIN ABU'),
                  ('KUMAR S/O RAJ', 'KUMAR A/L RAJ'), ("NUR'AIN BINTI ISMAIL", 'NUR AIN BINTI ISMAIL'))
        for n, (typed, card) in enumerate(probes):
            with self.subTest(typed=typed, card=card):
                self.assertEqual(vision.name_match(card, typed), 'match')     # the tolerance exists
                nric = f'000101-07-71{n:02d}'
                profile = _student(typed, nric)
                app = make_application(student=profile, declaration_name=typed)
                doc = _ic(app, name=card, nric=nric)
                self.assertEqual(identity.align_name_to_ic(doc), identity.NO_NAME_MATCH)
                self.assertEqual(_name_of(profile), typed)

    def test_only_case_spaces_and_marker_spacing_are_tidied(self):
        profile = _student('nirmala  devi a / p ganesan moorthy', '000101-07-7180')
        app = make_application(student=profile)
        profile.name = 'NIRMALA DEVI A/P GANESAN'                 # signed in full, edited short
        profile.save(update_fields=['name'])
        app.declaration_name = 'nirmala  devi a / p ganesan moorthy'
        app.save(update_fields=['declaration_name'])
        doc = _ic(app, name=CARD, nric='000101-07-7180')
        self.assertEqual(identity.align_name_to_ic(doc), identity.ALIGNED)
        self.assertEqual(_name_of(profile), CARD)

    def test_a_glued_or_split_word_is_not_the_same_words(self):
        """``name_match`` forgives an OCR space glued or split (MUHAMMAD AMIN ~ MUHAMMADAMIN); the
        alignment does not: it would rewrite a correctly typed name into the card's OCR spacing."""
        for typed, card, nric in (
                ('MUHAMMAD AMIN BIN ZULKIFLI', 'MUHAMMADAMIN BIN ZULKIFLI', '000101-07-7072'),
                ('MUHAMMADAMIN BIN ZULKIFLI', 'MUHAMMAD AMIN BIN ZULKIFLI', '000101-07-7073')):
            with self.subTest(typed=typed, card=card):
                self.assertEqual(vision.name_match(card, typed), 'match')     # the tolerance exists
                profile = _student(typed, nric)
                app = make_application(student=profile, declaration_name=typed)
                doc = _ic(app, name=card, nric=nric)
                self.assertEqual(identity.align_name_to_ic(doc), identity.NO_NAME_MATCH)
                self.assertEqual(_name_of(profile), typed)
                self.assertFalse(StudentActivity.objects.filter(
                    event=EVENT_NAME_ALIGNED_TO_IC, application=app).exists())


# ── D4: the 559 short read ─────────────────────────────────────────────────────────────────────


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=True)
class The559Shape(TestCase):
    def setUp(self):
        self.profile = _student(FULL7, NRIC7)
        self.app = make_application(student=self.profile, declaration_name=FULL7)
        self.doc = _ic(self.app, name='', nric='')                 # prior genuine verdict kept (TD-407)

    def test_a_4_of_7_read_asks_the_second_reader_and_takes_its_7_words(self):
        g = _read(self.doc, name=FIRST4, nric=NRIC7,
                  second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        g.assert_called_once()
        self.assertEqual(self.doc.vision_name, FULL7)
        self.assertEqual(self.doc.vision_fields['capture'], 'ai')
        self.profile.refresh_from_db()
        self.assertEqual(identity.compare(self.doc, self.profile)['name'], 'match')
        self.assertTrue(self.profile.nric_verified)

    def test_a_card_never_asked_asks_and_keeps_the_answer_with_its_image(self):
        """Second pass L5: 559's card was read before any answer was kept, so it asks."""
        self.assertNotIn('ic_second_reading', self.doc.vision_fields)
        g = _read(self.doc, name=FIRST4, nric=NRIC7,
                  second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        g.assert_called_once()
        kept = self.doc.vision_fields['ic_second_reading']
        self.assertEqual((kept['nric'], kept['name']), (NRIC7, FULL7))
        self.assertEqual(len(kept['image']), 64)                   # a sha256 of the image, not the image

    def test_a_rerun_of_the_same_image_reuses_the_answer_and_never_asks_again(self):
        _read(self.doc, name=FIRST4, nric=NRIC7, second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        g = _read(self.doc, name=FIRST4, nric=NRIC7)               # asking would raise
        g.assert_not_called()
        self.assertEqual(self.doc.vision_name, FULL7)              # the same merge, from the kept answer
        self.assertEqual(self.doc.vision_fields['capture'], 'ai')
        self.assertEqual(self.doc.vision_fields['ic_second_opinion'], 'ok')

    def test_another_image_or_an_errored_or_deferred_answer_asks_again(self):
        _read(self.doc, name=FIRST4, nric=NRIC7, second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        with patch('apps.scholarship.vision._fetch_image_bytes', return_value=_IMAGE + b' another'), \
                patch('apps.scholarship.vision.extract_mykad',
                      return_value={'nric': NRIC7, 'name': FIRST4, 'address': '', 'error': None}), \
                patch('apps.scholarship.vision._gemini_ic_second_opinion',
                      return_value={'nric': NRIC7, 'name': FULL7, 'address': '',
                                    '_model': _lead_model()}) as g:
            vision.run_vision_for_document(self.doc)
        g.assert_called_once()                                     # a new image is a new question
        for vf in ({'ic_second_opinion': 'ours', IC_SECOND_OPINION_ERROR: 'All AI models failed: 503'},
                   {'ic_second_opinion': 'theirs'}):
            with self.subTest(vf=vf):
                self.doc.refresh_from_db()
                stored = dict(self.doc.vision_fields)
                stored.update(vf)
                stored['ic_second_reading'] = dict(stored['ic_second_reading'])
                self.doc.vision_fields = stored
                self.doc.save(update_fields=['vision_fields'])
                g = _read(self.doc, name=FIRST4, nric=NRIC7,
                          second={'nric': NRIC7, 'name': FULL7, 'address': ''})
                g.assert_called_once()

    def test_the_answer_kept_names_its_model_and_prompt(self):
        _read(self.doc, name=FIRST4, nric=NRIC7, second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        kept = self.doc.vision_fields['ic_second_reading']
        self.assertEqual(kept['model'], _lead_model())
        self.assertEqual(kept['prompt'], vision.IC_SECOND_OPINION_PROMPT_VERSION)
        self.assertNotIn('reused', kept)

    def test_another_model_or_another_prompt_asks_again(self):
        """Third pass M1: the stored answer was one model's answer to one question; Gemini Phase 2
        (a new lead model) or a prompt change asks again, and keeps the new answer."""
        _read(self.doc, name=FIRST4, nric=NRIC7, second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        with patch('apps.scholarship.profile_engine.MODEL_CASCADE', ['gemini-next-flash']):
            g = _read(self.doc, name=FIRST4, nric=NRIC7,
                      second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        g.assert_called_once()
        self.assertEqual(self.doc.vision_fields['ic_second_reading']['model'], 'gemini-next-flash')
        with patch('apps.scholarship.vision.IC_SECOND_OPINION_PROMPT_VERSION', 'a-new-question'):
            g = _read(self.doc, name=FIRST4, nric=NRIC7,
                      second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        g.assert_called_once()

    def test_a_deliberate_re_read_always_asks_again(self):
        """Third pass M1: an officer's Re-run, ``reextract_document`` and the re-read commands pass
        ``fresh``; only an automatic re-run reuses."""
        from apps.scholarship.reextract import reextract_document
        _read(self.doc, name=FIRST4, nric=NRIC7, second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        g = _read(self.doc, name=FIRST4, nric=NRIC7, fresh=True,
                  second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        g.assert_called_once()
        ocr = {'nric': NRIC7, 'name': FIRST4, 'address': '', 'error': None}
        with patch('apps.scholarship.vision._fetch_image_bytes', return_value=_IMAGE), \
                patch('apps.scholarship.vision.extract_mykad', return_value=ocr), \
                patch('apps.scholarship.vision._gemini_ic_second_opinion',
                      side_effect=_answers({'nric': NRIC7, 'name': FULL7, 'address': ''})) as g:
            self.assertTrue(reextract_document(self.doc))
        g.assert_called_once()
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.vision_name, FULL7)

    def test_a_reused_answer_is_not_counted_as_gemini_answering(self):
        """Third pass L1: a reused answer keeps 'ok' (the read is clean, it aligns and locks), but the
        outage alert and the health light never count it as the service answering."""
        from datetime import timedelta
        from apps.scholarship.services import outage, system_health
        since = timezone.now() - timedelta(minutes=5)
        _read(self.doc, name=FIRST4, nric=NRIC7, second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        until = timezone.now() + timedelta(minutes=5)
        self.assertEqual(outage._gemini_read_window(since, until)[:2], (1, 1))   # a real answer counts
        self.assertEqual(len(system_health._gemini_events(until)), 1)
        _read(self.doc, name=FIRST4, nric=NRIC7)                   # reused: asking would raise
        vf = self.doc.vision_fields
        self.assertTrue(vf['ic_second_reading']['reused'])
        self.assertEqual(vf['ic_second_reading']['model'], _lead_model())
        self.assertEqual(vf['ic_second_opinion'], 'ok')
        self.assertTrue(identity.read_is_clean(self.doc))
        self.assertEqual(outage.ic_second_opinion_outcome(vf), 'skip')
        self.assertEqual(outage._gemini_read_window(since, until)[:2], (0, 0))
        self.assertEqual(system_health._gemini_events(until), [])
        _read(self.doc, name=FIRST4, nric=NRIC7)                   # a reused answer is reused again
        self.assertTrue(self.doc.vision_fields['ic_second_reading']['reused'])

    def test_the_health_light_leaves_reused_answers_out_before_it_slices(self):
        """Fourth pass: reused rows are dropped in the query, BEFORE the newest-``LAST_OK_SCAN``
        slice, so newer automatic re-runs never crowd a real answer out of the health light."""
        from datetime import timedelta
        from apps.scholarship.services import system_health
        _read(self.doc, name=FIRST4, nric=NRIC7, second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        real_stamp = self.doc.vision_run_at
        later = _ic(make_application(student=_student('ANOTHER INVENTED NAME', '000101-01-0101'),
                                     cohort=make_cohort(code='c-req67-health')),
                    vf={'ic_second_opinion': 'ok', 'ic_second_reading': {'reused': True}})
        ApplicantDocument.objects.filter(pk=later.pk).update(
            vision_run_at=real_stamp + timedelta(seconds=30))       # the newest second opinion
        with patch.object(system_health, 'LAST_OK_SCAN', 1):
            events = system_health._gemini_events(real_stamp + timedelta(minutes=5))
        self.assertEqual([(e[0], e[1]) for e in events], [(real_stamp, 'ok')])

    def test_a_fallback_models_answer_is_kept_under_its_name_and_asked_again(self):
        """Fourth pass M1: the lead model fails and the fallback answers. The answer is stored under
        the FALLBACK's name, so the next automatic re-run (the lead the current model) asks once more;
        the lead's answer is then the one reused."""
        import json
        from unittest.mock import MagicMock
        from apps.scholarship.profile_engine import MODEL_CASCADE
        lead, fallback = MODEL_CASCADE[0], MODEL_CASCADE[1]
        answer = MagicMock(text=json.dumps({'nric': NRIC7, 'name': FULL7, 'address': ''}))
        answer.usage_metadata.prompt_token_count = 10
        answer.usage_metadata.candidates_token_count = 5
        lead_down = {'down': True}

        def generate_content(model, contents, config):
            if model == lead and lead_down['down']:
                raise RuntimeError('503 the lead model is unavailable')
            return answer

        ocr = {'nric': NRIC7, 'name': FIRST4, 'address': '', 'error': None}

        def read():
            with override_settings(GEMINI_API_KEY='test-key'), \
                    patch('google.genai.Client') as client_cls, \
                    patch('apps.scholarship.vision._fetch_image_bytes', return_value=_IMAGE), \
                    patch('apps.scholarship.vision.extract_mykad', return_value=ocr):
                client_cls.return_value.models.generate_content.side_effect = generate_content
                vision.run_vision_for_document(self.doc)
                asked = [c.kwargs['model'] for c in
                         client_cls.return_value.models.generate_content.call_args_list]
            self.doc.refresh_from_db()
            return asked

        self.assertEqual(read(), [lead, fallback])
        self.assertEqual(self.doc.vision_fields['ic_second_reading']['model'], fallback)
        self.assertEqual(self.doc.vision_name, FULL7)
        lead_down['down'] = False
        self.assertEqual(read(), [lead])                 # a fallback's answer is not reused: asked once more
        self.assertEqual(self.doc.vision_fields['ic_second_reading']['model'], lead)
        self.assertNotIn('reused', self.doc.vision_fields['ic_second_reading'])
        self.assertEqual(read(), [])                     # the lead's own answer is reused
        self.assertTrue(self.doc.vision_fields['ic_second_reading']['reused'])

    def test_a_second_reading_that_is_not_her_name_is_not_taken(self):
        g = _read(self.doc, name=FIRST4, nric=NRIC7,
                  second={'nric': NRIC7, 'name': 'KAVINAYA SHREE A/P ODAYAPPAN RAJAN', 'address': ''})
        g.assert_called_once()
        self.assertEqual(self.doc.vision_name, FIRST4)             # the deterministic read stands

    def test_a_deterministic_match_never_asks_and_is_never_replaced(self):
        g = _read(self.doc, name=FULL7, nric=NRIC7)
        g.assert_not_called()
        self.assertEqual(self.doc.vision_name, FULL7)

    @override_settings(IC_GEMINI_FALLBACK_ENABLED=False)
    def test_the_switch_still_turns_the_second_reader_off(self):
        _read(self.doc, name=FIRST4, nric=NRIC7)
        self.assertEqual(self.doc.vision_name, FIRST4)

    def test_a_longer_read_is_never_replaced_by_a_shorter_one(self):
        """The deterministic read is LONGER than the typed name (5 words over her 3-word edit); it
        escalates for a missing NRIC, and the AI reads only her 3 typed words. The 5 words stay:
        D4 takes the AI name only over a read SHORT of the typed name."""
        profile = _student(SHORT_EDIT, NRIC)
        app = make_application(student=profile)
        doc = _ic(app, name='', nric='')
        g = _read(doc, name=CARD, nric='', second={'nric': NRIC, 'name': SHORT_EDIT, 'address': ''})
        g.assert_called_once()                                    # escalated: no number was read
        self.assertEqual(doc.vision_nric, NRIC)                   # the AI's number is taken
        self.assertEqual(doc.vision_name, CARD)                   # but not its shorter name
        self.assertEqual(_name_of(profile), SHORT_EDIT)           # and nothing aligns on 'partial'
        out = vision._merge_ic_reads({'nric': '', 'name': CARD}, {'nric': NRIC, 'name': SHORT_EDIT},
                                     profile, own_card=True)
        self.assertEqual(out['name'], CARD)

    def test_the_merge_never_overrides_a_deterministic_match(self):
        out = vision._merge_ic_reads({'nric': NRIC7, 'name': FULL7}, {'nric': NRIC7, 'name': FIRST4},
                                     self.profile, own_card=True)
        self.assertEqual(out['name'], FULL7)


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=True)
class AShortReadOfHerSignature(TestCase):
    """Review fix 6: the profile name was edited down to the 4 words the layout read, so the read
    'matches' the profile; but she SIGNED the full 7. A read that is a strict subset of a signature
    asks the second reader, and its name is taken when it is the signature's raw words."""

    def setUp(self):
        self.profile = _student(FIRST4, NRIC7)
        self.app = make_application(student=self.profile, declaration_name=FULL7)
        self.doc = _ic(self.app, name='', nric='')

    def test_it_asks_takes_the_signed_words_and_aligns(self):
        g = _read(self.doc, name=FIRST4, nric=NRIC7,
                  second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        g.assert_called_once()
        self.assertEqual(self.doc.vision_name, FULL7)
        self.assertEqual(_name_of(self.profile), FULL7)            # and the profile aligns to it
        self.profile.refresh_from_db()
        self.assertTrue(self.profile.nric_verified)

    def test_a_second_reading_that_is_not_the_signed_words_is_not_taken(self):
        """'match' alone is not enough here: the AI's name must be the signature's own raw words."""
        no_connector = FULL7.replace(' A/P', '')
        self.assertEqual(vision.name_match(no_connector, FULL7), 'match')
        g = _read(self.doc, name=FIRST4, nric=NRIC7,
                  second={'nric': NRIC7, 'name': no_connector, 'address': ''})
        g.assert_called_once()
        self.assertEqual(self.doc.vision_name, FIRST4)
        self.assertEqual(_name_of(self.profile), FIRST4)

    def test_a_signature_on_another_of_her_applications_counts(self):
        self.app.declaration_name = ''
        self.app.save(update_fields=['declaration_name'])
        make_application(student=self.profile, cohort=make_cohort(), declaration_name=FULL7)
        _read(self.doc, name=FIRST4, nric=NRIC7, second={'nric': NRIC7, 'name': FULL7, 'address': ''})
        self.assertEqual(self.doc.vision_name, FULL7)

    def test_a_read_longer_than_the_signature_never_asks_and_is_never_shortened(self):
        self.app.declaration_name = FIRST4
        self.app.save(update_fields=['declaration_name'])
        g = _read(self.doc, name=FULL7, nric=NRIC7)
        g.assert_not_called()
        self.assertEqual(self.doc.vision_name, FULL7)
        out = vision._merge_ic_reads({'nric': NRIC7, 'name': FULL7}, {'nric': NRIC7, 'name': FIRST4},
                                     self.profile, own_card=True)
        self.assertEqual(out['name'], FULL7)

    def test_only_her_own_card_asks_for_her_signature(self):
        read = {'nric': NRIC7, 'name': FIRST4}
        self.assertEqual(vision.name_match(FIRST4, self.profile.name), 'match')    # no other reason
        self.assertFalse(vision._should_gemini_ic(read, self.profile))
        self.assertTrue(vision._should_gemini_ic(read, self.profile, own_card=True))
        out = vision._merge_ic_reads(read, {'nric': NRIC7, 'name': FULL7}, self.profile)
        self.assertEqual(out['name'], FIRST4)                    # not her card: today's merge


class ParentCardsAreUnaffected(TestCase):
    def test_a_short_read_is_not_a_reason_to_escalate_without_own_card(self):
        profile = _student(FULL7, NRIC7)
        self.assertFalse(vision._should_gemini_ic({'nric': NRIC7, 'name': FIRST4}, profile))
        self.assertTrue(vision._should_gemini_ic({'nric': NRIC7, 'name': FIRST4}, profile, own_card=True))

    def test_a_fathers_partial_read_keeps_todays_merge(self):
        """The father's card escalates as it always did; the merge keeps a `partial` deterministic read
        (only a `mismatch` is replaced on a parent's card), and the student's name is never touched."""
        profile = _student(FULL7, NRIC7)
        app = make_application('profile_complete', student=profile, declaration_name=FULL7,
                               income_route='salary', income_earner='father',
                               income_working_members=['father'], other_family_members=[],
                               father_name='KUMAR A/L RAJU SELVAM', mother_name='')
        pic = _ic(app, name='', nric='', doc_type='parent_ic', member='father')
        g = _read(pic, name='KUMAR A/L RAJU', nric='700101-14-5677',
                  second={'nric': '700101-14-5677', 'name': 'KUMAR A/L RAJU SELVAM', 'address': ''})
        g.assert_called_once()
        self.assertEqual(pic.vision_name, 'KUMAR A/L RAJU')
        self.assertEqual(_name_of(profile), FULL7)
        self.assertFalse(profile.nric_verified)


# ── D3: the lock ───────────────────────────────────────────────────────────────────────────────


class NameChangeAllowed(TestCase):
    def setUp(self):
        self.profile = _student(CARD, NRIC, nric_verified=True)
        self.app = make_application(student=self.profile, declaration_name=CARD)
        self.card = _ic(self.app)

    def test_the_rule(self):
        allowed = identity.name_change_allowed
        self.assertTrue(allowed(self.profile, CARD))
        self.assertTrue(allowed(self.profile, '  nirmala  devi a / p ganesan moorthy '))   # unchanged
        self.profile.name = SHORT_EDIT                       # locked on a short name: back to the card
        self.assertTrue(allowed(self.profile, 'nirmala devi a / p ganesan moorthy'))      # the card, tidied
        self.assertTrue(allowed(self.profile, 'NIRMALADEVI A/P GANESAN MOORTHY'))        # a word glued
        self.assertTrue(allowed(self.profile, 'NIRMALA DEVI A/P GANE SAN MOORTHY'))      # a word split
        self.assertFalse(allowed(self.profile, 'NIRMALA DEVI'))                          # partial
        self.assertFalse(allowed(self.profile, 'SOMEONE ELSE ENTIRELY'))
        self.assertFalse(allowed(self.profile, ''))

    def test_name_match_tolerance_does_not_open_the_lock(self):
        """Review fix 5: 'match' forgives digits, reordering, punctuation and titles; the lock does not."""
        profile = _student('SHARMILA RAJU', '000101-07-7190', nric_verified=True)
        _ic(make_application(student=profile, declaration_name='SHARMILA A/P RAJU'),
            name='SHARMILA A/P RAJU', nric='000101-07-7190')
        self.assertTrue(identity.name_change_allowed(profile, 'SHARMILA A/P RAJU'))
        for probe in ('SHARMILA 1204 RAJU', 'RAJU SHARMILA', 'RAJU A/P SHARMILA', 'SHARMILA A/P RAJU!!',
                      'SHARMILA. A/P RAJU', 'DATUK DR SHARMILA A/P RAJU', 'PUAN SHARMILA A/P RAJU'):
            with self.subTest(probe=probe):
                self.assertFalse(identity.name_change_allowed(profile, probe))

    def test_only_her_own_well_read_genuine_card_speaks(self):
        """Review fix 3: the latest live card must be HERS (exact NRIC), cleanly read and genuine."""
        self.profile.name = SHORT_EDIT
        cases = (('another person', {'name': 'SITI AMINAH BINTI YUSOF', 'nric': '000101-14-5550'},
                  'SITI AMINAH BINTI YUSOF'),
                 ('a misread number', {'nric': OTHER_NRIC}, CARD),
                 ('never scored genuine', {'vf': {'authenticity': {}}}, CARD),
                 ('scored not genuine', {'vf': {'authenticity': {'status': 'suspicious'}}}, CARD),
                 ('an errored read', {'error': 'could not fetch image'}, CARD),
                 ('a pending second opinion', {'vf': {'ic_second_opinion': 'ours'}}, CARD))
        for label, kw, name in cases:
            with self.subTest(label):
                newer = _ic(self.app, **kw)
                self.assertFalse(identity.name_change_allowed(self.profile, name))
                newer.delete()
                ApplicantDocument.objects.filter(pk=self.card.pk).update(superseded_at=None)
        self.assertTrue(identity.name_change_allowed(self.profile, CARD))

    def test_a_household_members_card_never_speaks_for_her(self):
        """Second pass L6: a newer household member's card is never her live card (``latest_live_ic``,
        as /profile's flags). A card an officer asked for IS hers: see
        ``ThroughARealUpload.test_a_card_an_officer_asked_for_is_her_card``."""
        father = _ic(self.app, name='GANESAN A/L MOORTHY', nric='000101-10-5511', member='father')
        self.assertEqual(identity.latest_live_ic(self.profile).pk, self.card.pk)
        self.assertLess(self.card.pk, father.pk)
        self.assertFalse(identity.name_change_allowed(self.profile, 'GANESAN A/L MOORTHY'))
        self.card.delete()
        self.assertIsNone(identity.latest_live_ic(self.profile))

    def test_unlocked_anything_goes(self):
        self.profile.nric_verified = False
        self.assertTrue(identity.name_change_allowed(self.profile, 'SOMEONE ELSE ENTIRELY'))

    def test_a_lock_with_no_card_holds_the_name_as_it_is(self):
        ApplicantDocument.objects.filter(application=self.app).delete()
        self.assertTrue(identity.name_change_allowed(self.profile, CARD))
        self.assertFalse(identity.name_change_allowed(self.profile, 'MOORTHY NIRMALA DEVI A/P GANESAN'))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TheProfilePut(TestCase):
    def setUp(self):
        self.profile = _student(CARD, NRIC, nric_verified=True, school='SMK ASAL')
        _ic(make_application(student=self.profile, declaration_name=CARD))
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(self.profile)}')

    def _put(self, **data):
        return self.client.put('/api/v1/profile/', data, format='json')

    def test_a_locked_name_change_is_refused_403_and_nothing_is_saved(self):
        r = self._put(name=SHORT_EDIT, school='SMK BARU')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json(), profile_claim.NAME_LOCKED)
        self.assertEqual(r.json()['code'], 'name_locked')
        self.profile.refresh_from_db()
        self.assertEqual((self.profile.name, self.profile.school), (CARD, 'SMK ASAL'))

    def test_the_cards_own_name_is_accepted(self):
        self.profile.name = SHORT_EDIT
        self.profile.save(update_fields=['name'])
        r = self._put(name='nirmala devi a / p ganesan moorthy')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(_name_of(self.profile), CARD)

    def test_a_reordered_name_is_refused(self):
        self.assertEqual(self._put(name='MOORTHY NIRMALA DEVI A/P GANESAN').status_code, 403)

    def test_another_persons_card_does_not_open_the_lock(self):
        """Review fix 3: a genuine card with someone else's number, uploaded as the latest live IC,
        cannot be used to take that person's name."""
        app = ApplicantDocument.objects.filter(application__profile=self.profile).first().application
        _ic(app, name='SITI AMINAH BINTI YUSOF', nric='000101-14-5550')
        r = self._put(name='SITI AMINAH BINTI YUSOF')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['code'], 'name_locked')
        self.assertEqual(_name_of(self.profile), CARD)

    def test_an_unchanged_name_always_passes(self):
        r = self._put(name=CARD.lower(), school='SMK BARU')
        self.assertEqual(r.status_code, 200)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.school, 'SMK BARU')

    def test_unlocked_the_name_is_editable_as_before(self):
        self.profile.nric_verified = False
        self.profile.save(update_fields=['nric_verified'])
        self.assertEqual(self._put(name=SHORT_EDIT).status_code, 200)
        self.assertEqual(_name_of(self.profile), SHORT_EDIT)

    def test_the_get_serves_name_locked(self):
        d = self.client.get('/api/v1/profile/').json()
        self.assertTrue(d['name_locked'])
        keys = list(d)
        self.assertEqual(keys.index('name_locked'), keys.index('nric_locked') + 1)


class TheFormSyncAndThePromotion(TestCase):
    def setUp(self):
        self.profile = _student(CARD, NRIC, nric_verified=True)
        self.app = make_application(student=self.profile, declaration_name=CARD)
        _ic(self.app)

    def test_the_apply_form_sync_keeps_a_locked_name_and_syncs_the_rest(self):
        updated = sync_profile_fields(self.profile, {'name': SHORT_EDIT, 'school': 'SMK BARU'})
        self.assertEqual(updated, ['school'])
        self.profile.refresh_from_db()
        self.assertEqual((self.profile.name, self.profile.school), (CARD, 'SMK BARU'))

    def test_the_apply_form_sync_takes_the_cards_own_name(self):
        self.profile.name = SHORT_EDIT
        self.profile.save(update_fields=['name'])
        self.assertIn('name', sync_profile_fields(self.profile, {'name': 'Nirmala Devi A/P Ganesan Moorthy'}))
        self.assertEqual(_name_of(self.profile), CARD)

    def test_the_submit_promotion_keeps_a_locked_name_and_stores_the_signature_verbatim(self):
        from apps.scholarship.services.intake import create_application
        app = create_application(profile=self.profile, cohort=make_cohort(code='c-req67-promo'),
                                 validated_data={'declaration_name': SHORT_EDIT, 'consent_to_contact': True},
                                 to_email='', acknowledge=False)
        self.assertEqual(_name_of(self.profile), CARD)
        app.refresh_from_db()
        self.assertEqual(app.declaration_name, SHORT_EDIT)

    def test_unlocked_the_signature_is_promoted_as_before(self):
        from apps.scholarship.services.intake import create_application
        self.profile.nric_verified = False
        self.profile.save(update_fields=['nric_verified'])
        create_application(profile=self.profile, cohort=make_cohort(code='c-req67-promo2'),
                           validated_data={'declaration_name': SHORT_EDIT, 'consent_to_contact': True},
                           to_email='', acknowledge=False)
        self.assertEqual(_name_of(self.profile), SHORT_EDIT)


class TheLockIsStillOneWay(TestCase):
    def test_removing_the_card_unlocks_neither_the_number_nor_the_name(self):
        profile = _student(SHORT_EDIT, NRIC)
        app = make_application(student=profile, declaration_name=CARD)
        doc = _ic(app)
        identity.align_name_to_ic(doc)
        vision._lock_nric_if_confirmed(doc)
        doc.delete()
        profile.refresh_from_db()
        self.assertTrue(profile.nric_verified)
        self.assertTrue(identity.name_locked(profile))
        self.assertFalse(identity.name_change_allowed(profile, SHORT_EDIT))

    def test_a_later_card_that_does_not_align_leaves_the_lock_on(self):
        profile = _student(CARD, NRIC, nric_verified=True)
        app = make_application(student=profile)
        self.assertEqual(identity.align_name_to_ic(_ic(app, nric=OTHER_NRIC)), identity.NRIC_DIFFERS)
        profile.refresh_from_db()
        self.assertTrue(profile.nric_verified)


# ── D5: the one-off pass ───────────────────────────────────────────────────────────────────────


class TheBackfillCommand(TestCase):
    def setUp(self):
        self.drift = _student(SHORT_EDIT, NRIC)                         # 177's shape: will align
        self.drift_app = make_application(student=self.drift, declaration_name=CARD)
        _ic(self.drift_app)
        self.other = _student('SITI AMINAH BINTI YUSOF', '000101-07-7070')   # card number differs
        _ic(make_application(student=self.other), name='SITI AMINAH BINTI YUSOF', nric='000101-07-7071')

    def _run(self, *args):
        out = StringIO()
        call_command('align_profile_names_to_ic', *args, stdout=out)
        return out.getvalue()

    def test_a_dry_run_reports_and_writes_nothing_and_prints_no_names_or_numbers(self):
        out = self._run()
        self.assertIn(f'app {self.drift_app.id}: name would align', out)
        self.assertIn('[dry-run] ic name alignment: 2 checked, 1 to align', out)
        self.assertIn('nric_differs 1', out)
        for secret in (CARD, SHORT_EDIT, NRIC, 'SITI', self.other.nric[:6]):
            self.assertNotIn(secret, out.upper())
        self.assertEqual(_name_of(self.drift), SHORT_EDIT)

    def test_one_bad_row_is_counted_and_never_stops_the_pass(self):
        real = identity.align_name_to_ic

        def flaky(doc, **kw):
            if doc.application_id == self.drift_app.id:
                raise RuntimeError('boom')
            return real(doc, **kw)
        with patch.object(identity, 'align_name_to_ic', side_effect=flaky), \
                self.assertLogs('apps.scholarship.management.commands.align_profile_names_to_ic',
                                level='WARNING'):
            out = self._run('--apply')
        self.assertIn(f'app {self.drift_app.id}: failed (see the log)', out)
        self.assertIn('2 checked, 0 aligned', out)
        self.assertIn('failed 1', out)
        self.assertIn('nric_differs 1', out)                     # the other row was still checked
        for secret in (CARD, SHORT_EDIT, NRIC, 'SITI', self.other.nric[:6], 'BOOM'):
            self.assertNotIn(secret, out.upper())

    def test_apply_writes_once_and_a_second_run_finds_it_already_done(self):
        self.assertIn('2 checked, 1 aligned', self._run('--apply'))
        self.assertEqual(_name_of(self.drift), CARD)
        row = StudentActivity.objects.get(application=self.drift_app, event=EVENT_NAME_ALIGNED_TO_IC)
        self.assertEqual(row.meta['source'], 'backfill')
        again = self._run('--apply')
        self.assertIn('2 checked, 0 aligned', again)
        self.assertIn('already 1', again)
        self.assertEqual(StudentProfile.objects.get(pk=self.other.pk).name, 'SITI AMINAH BINTI YUSOF')


# ── Scope 3b (2026-11-15): the card's spacing is never copied over a correct name ──────────────
#
# E1: a profile name whose WORDS already are the card's (only marker spacing apart) is ALREADY
# aligned: nothing is written and "Use the name on my IC" is not offered. E2: a name that IS
# rewritten takes the card's words TIDIED (``identity.card_display_name``), never its raw spacing.

# 118's shape: typed correctly, the reader GLUED the A/L onto the word before.
TYPED_AL = 'KAVINRAJ A/L SELVADURAI'
GLUED_AL = 'KAVINRAJA/L SELVADURAI'
# 190 / 602 / 306's shapes: the same name with the "@" spaced differently on the two sides.
AT_SHAPES = (('LIM MEI LING @ AISYAH', 'LIM MEI LING @AISYAH'),       # 190
             ('LIM MEI LING @ AISYAH', 'LIM MEI LING@AISYAH'),        # 602
             ('NUR AINA@SOFEA BINTI HAMID', 'NUR AINA @SOFEA BINTI HAMID'))   # 306
# A 177 shape whose card is ALSO glued: short profile, the signature correct, the card "…DEVIA/P …".
GLUED_CARD = 'NIRMALA DEVIA/P GANESAN MOORTHY'
NRIC_B = '030303-09-0901'


class TheCardsSpacingIsNotANewName(TestCase):
    """E1 + E3: the same words as the card is already the card's name."""

    def _case(self, typed, card, nric, *, locked=False, signed=True):
        profile = _student(typed, nric, nric_verified=locked)
        app = make_application(student=profile, declaration_name=typed if signed else '')
        return profile, app, _ic(app, name=card, nric=nric)

    def _assert_already(self, profile, app, doc, typed):
        self.assertEqual(identity.name_alignment(doc)[0], identity.ALREADY)
        self.assertEqual(identity.align_name_to_ic(doc), identity.ALREADY)
        self.assertEqual(_name_of(profile), typed)                    # her own spacing stands
        self.assertFalse(StudentActivity.objects.filter(
            application=app, event=EVENT_NAME_ALIGNED_TO_IC).exists())

    def test_a_glued_a_l_read_leaves_the_correct_name_alone(self):
        profile, app, doc = self._case(TYPED_AL, GLUED_AL, NRIC_B)
        self._assert_already(profile, app, doc, TYPED_AL)

    def test_the_at_shapes_leave_the_typed_name_alone(self):
        for n, (typed, card) in enumerate(AT_SHAPES):
            with self.subTest(typed=typed, card=card):
                profile, app, doc = self._case(typed, card, f'030303-09-091{n}')
                self._assert_already(profile, app, doc, typed)

    def test_already_wins_with_nothing_signed(self):
        """E1 is the profile name's own test, before the signature loop: no signature needed."""
        profile, app, doc = self._case(TYPED_AL, GLUED_AL, NRIC_B, signed=False)
        self._assert_already(profile, app, doc, TYPED_AL)

    def test_the_button_is_not_offered_for_the_cards_spacing(self):
        shapes = ((TYPED_AL, GLUED_AL),) + AT_SHAPES
        for n, (typed, card) in enumerate(shapes):
            with self.subTest(typed=typed, card=card):
                profile, _, _ = self._case(typed, card, f'030303-09-092{n}', locked=True)
                self.assertFalse(identity.name_card_takeable(profile))
                # name_change_allowed is unchanged: she may still type the card's own letters.
                self.assertTrue(identity.name_change_allowed(profile, card))

    def test_the_button_is_still_offered_when_the_words_differ(self):
        profile, _, _ = self._case(SHORT_EDIT, GLUED_CARD, NRIC_B, locked=True)
        self.assertTrue(identity.name_card_takeable(profile))

    def test_the_identity_check_reads_the_same_either_way(self):
        """E5: a spacing-only difference is already a 'match' to name_match (the IC verdict's test),
        so leaving the typed spacing moves no fact."""
        for typed, card in ((TYPED_AL, GLUED_AL),) + AT_SHAPES:
            with self.subTest(typed=typed, card=card):
                self.assertEqual(vision.name_match(card, typed), 'match')
                self.assertEqual(vision.name_match(card, card), 'match')
                self.assertEqual(vision.name_match(card, identity.card_display_name(card)), 'match')


class AnAlignedNameIsTheCardsWordsTidied(TestCase):
    """E2: when the words differ and the card's words are a signature's, the tidied card is stored."""

    def setUp(self):
        self.profile = _student(SHORT_EDIT, NRIC)
        self.app = make_application(student=self.profile, declaration_name=CARD)

    def test_the_177_shape_stores_the_tidy_card_and_leaves_the_signature(self):
        doc = _ic(self.app, name='nirmala  devi a / p ganesan moorthy')
        self.assertEqual(identity.align_name_to_ic(doc), identity.ALIGNED)
        self.assertEqual(_name_of(self.profile), CARD)
        self.app.refresh_from_db()
        self.assertEqual(self.app.declaration_name, CARD)

    def test_a_glued_card_is_stored_with_a_p_as_its_own_word(self):
        doc = _ic(self.app, name=GLUED_CARD)
        self.assertEqual(identity.align_name_to_ic(doc), identity.ALIGNED)
        self.assertEqual(_name_of(self.profile), CARD)
        row = StudentActivity.objects.get(application=self.app, event=EVENT_NAME_ALIGNED_TO_IC)
        self.assertEqual((row.meta['old'], row.meta['new']), (SHORT_EDIT, CARD))
        self.app.refresh_from_db()
        self.assertEqual(self.app.declaration_name, CARD)

    def test_an_at_card_is_stored_with_the_at_standing_alone(self):
        profile = _student('LIM AISYAH', NRIC_B)
        app = make_application(student=profile, declaration_name='LIM MEI LING @ AISYAH')
        self.assertEqual(identity.align_name_to_ic(_ic(app, name='LIM MEI LING@AISYAH', nric=NRIC_B)),
                         identity.ALIGNED)
        self.assertEqual(_name_of(profile), 'LIM MEI LING @ AISYAH')

    def test_the_stored_name_is_a_fixed_point_of_save(self):
        identity.align_name_to_ic(_ic(self.app, name=GLUED_CARD))
        stored = _name_of(self.profile)
        self.profile.save()
        self.assertEqual(_name_of(self.profile), stored)
        from apps.courses.utils import tidy_parentage_marker
        for card in (GLUED_CARD, GLUED_AL, 'KAVINRAJ A/ L SELVADURAI', 'kavinraj a / l selvadurai',
                     'NIRMALA DEVI A/PGANESAN', 'S/OKUMAR RAJ') + tuple(c for _, c in AT_SHAPES):
            with self.subTest(card=card):
                shown = identity.card_display_name(card)
                self.assertEqual(tidy_parentage_marker(shown.upper()), shown)
                self.assertEqual(shown, ' '.join(shown.split()))


class TheBackfillCountsTheSpacingShapesAsAlready(TestCase):
    def test_the_dry_run_counts_them_already(self):
        drift = _student(SHORT_EDIT, NRIC)                       # 177's shape: would align
        drift_app = make_application(student=drift, declaration_name=CARD)
        _ic(drift_app)
        for n, (typed, card) in enumerate(((TYPED_AL, GLUED_AL),) + AT_SHAPES):
            nric = f'030303-09-093{n}'
            _ic(make_application(student=_student(typed, nric), declaration_name=typed,
                                 cohort=make_cohort(code=f'c-req67b-{n}')), name=card, nric=nric)
        out = StringIO()
        call_command('align_profile_names_to_ic', stdout=out)
        out = out.getvalue()
        self.assertIn('[dry-run] ic name alignment: 5 checked, 1 to align', out)
        self.assertIn('already 4', out)
        self.assertIn(f'app {drift_app.id}: name would align', out)


class TheLiveReadPathsFollowScope3b(TestCase):
    """E1/E2 through ``run_vision_for_document`` (a card read in place) and through a real upload
    (aligned on promotion)."""

    def test_the_ic_read_keeps_a_correct_name_and_still_locks(self):
        profile = _student(TYPED_AL, NRIC_B)
        app = make_application(student=profile, declaration_name=TYPED_AL)
        doc = _ic(app, name='', nric='')
        _read(doc, name=GLUED_AL, nric=NRIC_B)
        profile.refresh_from_db()
        self.assertEqual(profile.name, TYPED_AL)
        self.assertTrue(profile.nric_verified)
        self.assertFalse(StudentActivity.objects.filter(event=EVENT_NAME_ALIGNED_TO_IC).exists())
        self.assertFalse(identity.name_card_takeable(profile))

    def test_the_ic_read_stores_a_glued_card_tidied(self):
        profile = _student(SHORT_EDIT, NRIC)
        app = make_application(student=profile, declaration_name=CARD)
        doc = _ic(app, name='', nric='')
        _read(doc, name=GLUED_CARD, nric=NRIC)
        profile.refresh_from_db()
        self.assertEqual(profile.name, CARD)
        self.assertTrue(profile.nric_verified)

    @override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
    def test_an_upload_keeps_a_correct_name_and_offers_nothing(self):
        profile = _student(TYPED_AL, NRIC_B)
        app = make_application('shortlisted', student=profile, declaration_name=TYPED_AL)
        doc = upload_and_read_ic(self, app, 'first', name=GLUED_AL, nric=NRIC_B)
        self.assertIsNone(doc.superseded_at)
        profile.refresh_from_db()
        self.assertEqual(profile.name, TYPED_AL)
        self.assertTrue(profile.nric_verified)
        self.assertFalse(StudentActivity.objects.filter(event=EVENT_NAME_ALIGNED_TO_IC).exists())
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(profile)}')
        d = client.get('/api/v1/profile/').json()
        self.assertTrue(d['name_locked'])
        self.assertFalse(d['name_card_takeable'])

    def test_an_upload_stores_a_glued_card_tidied(self):
        profile = _student(SHORT_EDIT, NRIC)
        app = make_application('shortlisted', student=profile, declaration_name=CARD)
        doc = upload_and_read_ic(self, app, 'first', name=GLUED_CARD)
        self.assertIsNone(doc.superseded_at)
        profile.refresh_from_db()
        self.assertEqual(profile.name, CARD)
        self.assertTrue(profile.nric_verified)
        row = StudentActivity.objects.get(application=app, event=EVENT_NAME_ALIGNED_TO_IC)
        self.assertEqual(row.meta['new'], CARD)


# ── Scope 3b E6: an accepted locked student write of the card's words stores them tidied ────────


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ALockedWriteOfTheCardsWordsIsStoredTidied(TestCase):
    """``identity.student_name_to_store``: "Use the name on my IC" sends the served ``ic_card_name``
    (``IdentityEdit.takeCardName``), i.e. the card's text as read. While locked, a student write
    that has the card's words stores ``card_display_name(card)``; since the review round (N3) every
    other accepted locked write is stored tidied, and unlocked writes as sent."""

    def _locked(self, name, card, nric, *, locked=True):
        profile = _student(name, nric, nric_verified=locked)
        app = make_application(student=profile, declaration_name=name)
        _ic(app, name=card, nric=nric)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(profile)}')
        return profile, app, client

    def test_the_take_path_with_a_glued_card_stores_the_tidied_name(self):
        profile, _, client = self._locked(SHORT_EDIT, GLUED_CARD, NRIC)
        d = client.get('/api/v1/profile/').json()
        self.assertEqual(d['ic_card_name'], GLUED_CARD)              # what the button sends
        self.assertTrue(d['name_card_takeable'])
        r = client.put('/api/v1/profile/', {'name': d['ic_card_name']}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(_name_of(profile), CARD)                    # A/P its own word
        self.assertFalse(client.get('/api/v1/profile/').json()['name_card_takeable'])

    def test_typing_the_cards_words_with_odd_at_spacing_stores_the_tidied_form(self):
        profile, _, client = self._locked('LIM AISYAH', 'LIM MEI LING@AISYAH', NRIC_B)
        r = client.put('/api/v1/profile/', {'name': 'lim mei  ling @aisyah'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(_name_of(profile), 'LIM MEI LING @ AISYAH')

    def test_the_form_sync_and_the_signature_promotion_store_it_tidied(self):
        from apps.scholarship.services.intake import create_application
        profile, _, _ = self._locked(SHORT_EDIT, GLUED_CARD, NRIC)
        self.assertIn('name', sync_profile_fields(profile, {'name': GLUED_CARD}))
        self.assertEqual(_name_of(profile), CARD)
        self.assertEqual(sync_profile_fields(profile, {'name': GLUED_CARD}), [])   # already stored
        profile.name = SHORT_EDIT
        profile.save(update_fields=['name'])
        app = create_application(profile=profile, cohort=make_cohort(code='c-req67b-promo'),
                                 validated_data={'declaration_name': GLUED_CARD, 'consent_to_contact': True},
                                 to_email='', acknowledge=False)
        self.assertEqual(_name_of(profile), CARD)
        app.refresh_from_db()
        self.assertEqual(app.declaration_name, GLUED_CARD)         # the signature stays as typed

    def test_the_sign_in_sync_seeding_a_blank_locked_name_stores_it_tidied(self):
        profile, _, client = self._locked('', GLUED_CARD, NRIC)
        r = client.post('/api/v1/profile/sync/', {'name': GLUED_CARD}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(_name_of(profile), CARD)

    def test_an_unlocked_students_write_is_unchanged(self):
        profile, _, client = self._locked(SHORT_EDIT, GLUED_CARD, NRIC, locked=False)
        self.assertEqual(client.put('/api/v1/profile/', {'name': GLUED_CARD}, format='json').status_code, 200)
        self.assertEqual(_name_of(profile), GLUED_CARD)
        self.assertIn('name', sync_profile_fields(profile, {'name': 'lim mei ling@aisyah'}))
        self.assertEqual(_name_of(profile), 'LIM MEI LING@AISYAH')

    def test_a_write_the_lock_allows_that_is_not_the_cards_words_is_stored_tidied(self):
        """Review N3 (was "stored as sent" at E6): every accepted LOCKED write is tidied. A word
        glued by the student stays glued (it is her word), but the glued A/P is split off."""
        profile, _, client = self._locked(SHORT_EDIT, GLUED_CARD, NRIC)
        glued_word = 'NIRMALADEVIA/P GANESAN MOORTHY'                # same letters, a word glued
        self.assertTrue(identity.name_change_allowed(profile, glued_word))
        self.assertEqual(client.put('/api/v1/profile/', {'name': glued_word}, format='json').status_code, 200)
        self.assertEqual(_name_of(profile), 'NIRMALADEVI A/P GANESAN MOORTHY')

    def test_an_unchanged_name_keeps_its_own_spacing(self):
        """E1 keeps a typed "X@Y" against a card read "X @Y"; re-saving it is not a change."""
        typed, card = AT_SHAPES[2]
        profile, _, client = self._locked(typed, card, NRIC_B)
        r = client.put('/api/v1/profile/', {'name': typed, 'school': 'SMK REKAAN'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(_name_of(profile), typed)

    def test_the_name_locked_refusals_are_unchanged(self):
        profile, _, client = self._locked(CARD, GLUED_CARD, NRIC)
        for probe in (SHORT_EDIT, 'MOORTHY NIRMALA DEVI A/P GANESAN', 'SOMEONE ELSE ENTIRELY'):
            with self.subTest(probe=probe):
                r = client.put('/api/v1/profile/', {'name': probe, 'school': 'SMK BARU'}, format='json')
                self.assertEqual(r.status_code, 403)
                self.assertEqual(r.json()['code'], 'name_locked')
                profile.refresh_from_db()
                self.assertEqual((profile.name, profile.school), (CARD, ''))


# ── Scope 3b review round: S1, S2, N1, N3, E1's gates, and a card that does not speak ────────────


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TheReviewRound(TestCase):
    """S1: a marker the STUDENT glued is tidied, not frozen by E1. S2: an unchanged locked re-save
    keeps the stored name. N1: takeable is the web's ``canTakeCardName`` test (``same_letters``).
    N3: every accepted locked write is stored tidied. E1 never bypasses the D2 gates."""

    def _case(self, typed, card, nric, *, locked=False, signed=True, **ic_kw):
        profile = _student(typed, nric, nric_verified=locked)
        app = make_application(student=profile, declaration_name=typed if signed else '')
        return profile, app, _ic(app, name=card, nric=nric, **ic_kw)

    def _client(self, profile):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(profile)}')
        return client

    # S1
    def test_a_glued_marker_she_typed_against_a_correct_card_is_aligned_and_stored_tidied(self):
        for n, (typed, card) in enumerate(((GLUED_AL, TYPED_AL),
                                           ('KAVINRAJ A/LSELVADURAI', TYPED_AL),
                                           (GLUED_AL, GLUED_AL))):       # both glued: tidied too
            with self.subTest(typed=typed, card=card):
                profile, app, doc = self._case(typed, card, f'030303-09-094{n}', signed=False)
                self.assertEqual(identity.name_alignment(doc)[0], identity.ALIGNED)
                self.assertEqual(identity.align_name_to_ic(doc), identity.ALIGNED)
                self.assertEqual(_name_of(profile), TYPED_AL)
                row = StudentActivity.objects.get(application=app, event=EVENT_NAME_ALIGNED_TO_IC)
                self.assertEqual(row.meta['new'], TYPED_AL)
                self.assertEqual(identity.align_name_to_ic(doc), identity.ALREADY)   # once only

    def test_the_four_prod_shapes_stay_already(self):
        for n, (typed, card) in enumerate(((TYPED_AL, GLUED_AL),) + AT_SHAPES):
            with self.subTest(typed=typed, card=card):
                profile, app, doc = self._case(typed, card, f'030303-09-095{n}')
                self.assertEqual(identity.align_name_to_ic(doc), identity.ALREADY)
                self.assertEqual(_name_of(profile), typed)
                self.assertFalse(StudentActivity.objects.filter(
                    application=app, event=EVENT_NAME_ALIGNED_TO_IC).exists())

    def test_what_counts_as_a_glued_marker(self):
        from apps.scholarship.vision.names import has_glued_marker
        for name in (GLUED_AL, 'KAVINRAJ A/LSELVADURAI', 'kavinraja / l selvadurai', 'RAJS/O KUMAR'):
            with self.subTest(name=name):
                self.assertTrue(has_glued_marker(name))
        for name in (TYPED_AL, 'KAVINRAJ A / L SELVADURAI', 'KAVINRAJ A/ L SELVADURAI', 'KALAI ARASU',
                     '') + tuple(n for pair in AT_SHAPES for n in pair):
            with self.subTest(name=name):
                self.assertFalse(has_glued_marker(name))

    # S2
    def test_a_locked_re_save_with_a_run_of_spaces_keeps_the_stored_name(self):
        profile, _, _ = self._case(CARD, CARD, NRIC, locked=True)
        doubled = 'NIRMALA  DEVI A/P  GANESAN MOORTHY'
        r = self._client(profile).put('/api/v1/profile/', {'name': doubled}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(_name_of(profile), CARD)
        self.assertEqual(sync_profile_fields(profile, {'name': doubled}), [])
        self.assertEqual(identity.student_name_to_store(profile, 'nirmala devi a/ p ganesan moorthy'), CARD)

    # N1
    def test_a_glued_word_misread_is_not_takeable(self):
        profile, _, _ = self._case(CARD, 'NIRMALADEVI A/P GANESAN MOORTHY', NRIC, locked=True)
        self.assertFalse(identity.name_card_takeable(profile))
        self.assertFalse(self._client(profile).get('/api/v1/profile/').json()['name_card_takeable'])
        other, _, _ = self._case(SHORT_EDIT, CARD, NRIC_B, locked=True)
        self.assertTrue(identity.name_card_takeable(other))           # different letters: offered

    # N3
    def test_every_accepted_locked_write_is_stored_tidied_and_unlocked_writes_are_not(self):
        profile, _, _ = self._case('LIM AISYAH', 'LIM MEI LING @ AISYAH', NRIC_B, locked=True)
        split = 'LIMMEI LING@AISYAH'                                   # same letters, a word glued
        self.assertTrue(identity.name_change_allowed(profile, split))
        self.assertEqual(identity.student_name_to_store(profile, split), 'LIMMEI LING @ AISYAH')
        self.assertIn('name', sync_profile_fields(profile, {'name': split}))
        self.assertEqual(_name_of(profile), 'LIMMEI LING @ AISYAH')
        open_, _, _ = self._case('LIM AISYAH', 'LIM MEI LING @ AISYAH', NRIC, locked=False)
        self.assertEqual(identity.student_name_to_store(open_, split), split)
        self.assertEqual(identity.student_name_to_store(open_, 'LIM  AISYAH'), 'LIM  AISYAH')

    # E1 never bypasses the gates
    def test_the_same_words_still_need_the_number_and_a_clean_read(self):
        from apps.scholarship.read_errors import IC_SECOND_OPINION_UNTIL
        pending = {IC_SECOND_OPINION_ERROR: 'All AI models failed: 503',
                   IC_SECOND_OPINION_UNTIL: timezone.now().timestamp() + 3600}
        for n, typed in enumerate((TYPED_AL, GLUED_AL)):               # E1's ALREADY and S1's ALIGNED
            for m, (kw, outcome) in enumerate((
                    ({'nric': OTHER_NRIC}, identity.NRIC_DIFFERS),
                    ({'error': 'could not fetch image'}, identity.READ_NOT_CLEAN),
                    ({'vf': pending}, identity.READ_NOT_CLEAN))):
                with self.subTest(typed=typed, outcome=outcome, m=m):
                    nric = f'030303-10-44{n}{m}'
                    kw = dict(kw)
                    card_nric = kw.pop('nric', nric)
                    profile = _student(typed, nric)
                    app = make_application(student=profile, declaration_name=typed)
                    doc = _ic(app, name=GLUED_AL, nric=card_nric, **kw)
                    self.assertEqual(identity.align_name_to_ic(doc), outcome)
                    self.assertEqual(_name_of(profile), typed)

    # Pinned: a locked write while her card does not speak for her (second opinion pending)
    def test_a_card_that_does_not_speak_for_her_refuses_the_cards_words_as_today(self):
        from apps.scholarship.read_errors import IC_SECOND_OPINION_UNTIL
        pending = {IC_SECOND_OPINION_ERROR: 'All AI models failed: 503',
                   IC_SECOND_OPINION_UNTIL: timezone.now().timestamp() + 3600}
        profile, _, _ = self._case(SHORT_EDIT, GLUED_CARD, NRIC, locked=True, vf=pending)
        client = self._client(profile)
        self.assertFalse(client.get('/api/v1/profile/').json()['name_card_takeable'])
        for sent in (GLUED_CARD, CARD):
            with self.subTest(sent=sent):
                r = client.put('/api/v1/profile/', {'name': sent}, format='json')
                self.assertEqual(r.status_code, 403)
                self.assertEqual(r.json()['code'], 'name_locked')
                self.assertEqual(sync_profile_fields(profile, {'name': sent}), [])
                self.assertEqual(_name_of(profile), SHORT_EDIT)
        r = client.put('/api/v1/profile/', {'name': SHORT_EDIT.lower()}, format='json')   # unchanged
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(_name_of(profile), SHORT_EDIT)
