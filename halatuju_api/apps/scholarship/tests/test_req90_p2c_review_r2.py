"""Request #90 P2c, review round 1 fix round 2: end to end on REAL document rows (no patched bands).

Key document halatuju_api/docs/card-points-system.html v1.2, "What blocks consent": a red card blocks, a
red chip alone does not, nothing new blocks after submit, system blocks stay. Synthetic data only; fake ICs
start 030303.
"""
from unittest import mock

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import card_blocks as B, card_chips as C, card_notes as N, requirements
from apps.scholarship.fact_bands import UNVERIFIABLE
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services import consent_blockers
from apps.scholarship.services.consent_blockers import (
    CHECKS_UNAVAILABLE, EVERY_SLOT, consent_blocking_slots,
)
from apps.scholarship.tests.doc_keys import issued_key as _key
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, create_document, make_admin, make_application, make_cohort, make_student,
)
from apps.scholarship.tests.test_card_chips import read_offer

CARD_CODES = set(B.CARD_BLOCK_CODES)
DOCS = '/api/v1/scholarship/documents/'
CONSENT = '/api/v1/scholarship/consent/'
#: The gift whose rule asks for a post-SPM result only (owner ruling 5, 10 Dec).
CGPA_ONLY = {'all': [{'section': 'results', 'all': [
    {'route': 'post_spm', 'all': [{'test': 'min_pngk', 'value': 3.0}]}]}]}
_UNREADABLE = {'fields': {}, 'warnings': [], 'student_verdict': 'unreadable', 'service_error': False, 'error': ''}
_BOOM = 'apps.scholarship.services.consent_blockers.live_card_blocks'


def read_ic(app, name=None, nric=None):
    """The student's IC, read by our service (no service error). ``None`` reads her own value; ``''`` is a
    value we could not read."""
    return create_document(app, 'ic', storage_path='test/ic.jpg', vision_run_at=timezone.now(),
                           vision_name=app.profile.name if name is None else name,
                           vision_nric=app.profile.nric if nric is None else nric)


def _card_codes(app):
    return [c for c in consent_blockers(app) if c in CARD_CODES]


class IdentityOnRealRowsTests(TestCase):
    def setUp(self):
        self.app = make_application('shortlisted')

    def test_an_unreadable_ic_is_identity_unverifiable(self):
        read_ic(self.app, name='', nric='')
        self.assertEqual(C.card_scores(self.app)['identity']['band'], UNVERIFIABLE)
        self.assertIn(B.IDENTITY_UNVERIFIABLE, consent_blockers(self.app))
        slots, missing = consent_blocking_slots(self.app)
        self.assertIn(('ic', '', ''), slots)                              # her IC slot stays open
        self.assertNotIn(EVERY_SLOT, missing)

    def test_a_red_ic_no_alone_does_not_block(self):
        read_ic(self.app, nric='030303-14-0999')
        rows = {r[0]: r[1] for r in C.card_inputs(self.app)['identity']['routes'][0][0]['rows']}
        self.assertEqual(rows['ic_no'], 'not')                            # the chip IS red
        self.assertNotEqual(C.card_scores(self.app)['identity']['band'], UNVERIFIABLE)
        self.assertNotIn(B.IDENTITY_UNVERIFIABLE, consent_blockers(self.app))


class PathwayOnRealRowsTests(TestCase):
    def test_a_private_offer_is_pathway_rule_not_met(self):
        app = make_application('shortlisted', chosen_pathway='poly')
        read_offer(app, {'candidate_nric': app.profile.nric, 'programme': 'Diploma Sains Komputer',
                         'institution': 'Kolej Poly-Tech MARA Kuala Lumpur'})
        self.assertIn(B.PATHWAY_RULE_NOT_MET, consent_blockers(app))
        slots, missing = consent_blocking_slots(app)
        self.assertIn(('offer_letter', '', ''), slots)
        self.assertNotIn(EVERY_SLOT, missing)

    def test_a_funded_or_abroad_course_pick_is_pathway_rule_not_met(self):
        """The student's OWN course pick (not the offer) can break the rule: the card code is the same
        pathway_rule_not_met, so its label must tell her to change the course as well as the offer."""
        app = make_application('shortlisted', chosen_pathway='poly')
        app.chosen_programme = {'course_id': 'X1', 'course_name': 'American Degree Program (ADP)'}
        app.save(update_fields=['chosen_programme'])
        self.assertIn(B.PATHWAY_RULE_NOT_MET, consent_blockers(app))
        slots, missing = consent_blocking_slots(app)
        self.assertIn(('offer_letter', '', ''), slots)
        self.assertNotIn(EVERY_SLOT, missing)

    def test_an_stpm_offer_that_is_not_official_blocks(self):
        app = make_application('shortlisted', chosen_pathway='stpm')
        doc = read_offer(app, {'candidate_nric': app.profile.nric, 'programme': 'TINGKATAN 6',
                               'institution': 'SMK SAMPLE'})
        doc.vision_fields['authenticity'] = {'status': 'not_offer_letter', 'reason': 'synthetic',
                                             'probability': 0.9}
        doc.save(update_fields=['vision_fields'])
        rows = {r[0]: r[1] for r in C.card_inputs(app)['pathway']['routes'][0][0]['rows']}
        self.assertEqual(rows['type'], 'not')                              # the Type chip: not official
        self.assertIn(B.PATHWAY_UNVERIFIABLE, _card_codes(app))
        self.assertIn(('offer_letter', '', ''), consent_blocking_slots(app)[0])

    def test_an_offer_we_cannot_read_asks_for_a_clearer_copy_not_an_upload(self):
        """Finding 3: the letter IS on file. Missing-weight points (Can't verify), but the note says
        "unreadable" and its action is a clearer copy."""
        app = make_application('shortlisted')
        create_document(app, 'offer_letter', storage_path='test/offer.pdf', vision_fields=_UNREADABLE)
        note = next(n for n in N.card_notes(app) if n['card'] == 'pathway')
        self.assertEqual(note['band'], UNVERIFIABLE)
        offer = [i for i in note['found'] if i['doc'] == 'offer_letter']
        self.assertEqual([(i['state'], i['reason']) for i in offer], [('unreadable', 'unreadable')])
        self.assertIn({'doc': 'offer_letter', 'action': N.CLEARER}, note['needed'])

    def test_an_offer_not_on_file_still_asks_for_an_upload(self):
        app = make_application('shortlisted')
        note = next(n for n in N.card_notes(app) if n['card'] == 'pathway')
        self.assertIn({'doc': 'offer_letter', 'action': N.UPLOAD}, note['needed'])


class AcademicSlotsTests(TestCase):
    """Finding 2: the Academic codes hold the documents the card READS (``results_documents_read``)."""

    def _post_spm_only(self):
        from apps.scholarship.tests.test_third_route_higher_owed import _submitted
        from apps.scholarship.tests.test_third_route_s4 import POLY, SPM_HELD, _fresh
        # An SPM holder bound for a diploma: only her SPM slip is asked for, but the gift reads the higher
        # results (ruling 5), so the card that is red is held on the higher results' slot.
        app = _submitted(profile=SPM_HELD, plan=POLY, stage='shortlisted')
        app.cohort.criteria = CGPA_ONLY
        app.cohort.save(update_fields=['criteria'])
        app = _fresh(app)
        self.assertIsNone(app.profile_completed_at)
        self.assertTrue(C.post_spm_only(app))
        return app

    def test_a_post_spm_only_gift_holds_the_higher_results_slot(self):
        app = self._post_spm_only()
        required = requirements.required_documents(app)
        self.assertNotIn('higher_results', required)
        self.assertIn('higher_results', C.results_documents_read(app, required))
        self.assertIn(B.ACADEMIC_UNVERIFIABLE, consent_blockers(app))
        slots, missing = consent_blocking_slots(app)
        self.assertIn(('higher_results', None), missing)
        self.assertIn(('higher_results', '', ''), slots)
        self.assertNotIn(EVERY_SLOT, missing)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   CHECK2_STUDENT_QUERIES_ENABLED=True)
@mock.patch('apps.scholarship.storage.delete_own_doc_objects', return_value=None)
@mock.patch('apps.scholarship.upload_read.needs_read', return_value=True)    # recorded queued: no paid read
@mock.patch('apps.scholarship.storage.object_exists', return_value=True)
class SlotAllowanceOnRealRowsTests(TestCase):
    """The blocker allowance (uploads five to eight) on a red card read from real rows."""

    def _post(self, client, app, doc_type):
        return client.post(DOCS, {'doc_type': doc_type, 'storage_path': _key(app, doc_type, 'x'),
                                  'original_filename': 'a.pdf', 'size': 1000, 'household_member': '',
                                  'request_code': '', 'replace': True}, format='json')

    def _codes(self, client, app, n, doc_type):
        return [self._post(client, app, doc_type).status_code for _i in range(n)]

    def _uploads_past_four(self, app, client, doc_type, on_file=0):
        self.assertEqual(self._codes(client, app, 4 - on_file, doc_type), [201] * (4 - on_file))
        self.assertEqual(self._codes(client, app, 4, doc_type), [201] * 4)      # five to eight: allowed
        self.assertEqual(self._post(client, app, doc_type).json()['code'], 'replace_limit_support')

    def test_an_unreadable_ic(self, *_):
        student = make_student()
        app = make_application('shortlisted', cohort=make_cohort(code='r2a', name='R2', year=2026),
                               student=student)
        ApplicantDocument.objects.create(application=app, doc_type='ic', storage_path='first',
                                         vision_run_at=timezone.now(), vision_name='', vision_nric='')
        self.assertIn(B.IDENTITY_UNVERIFIABLE, consent_blockers(app))
        self._uploads_past_four(app, authed_client(student.supabase_user_id), 'ic', on_file=1)

    def test_the_higher_results_on_a_post_spm_only_gift(self, *_):
        app = AcademicSlotsTests._post_spm_only(self)
        client = authed_client(app.profile.supabase_user_id)
        self._uploads_past_four(app, client, 'higher_results')


class SubmittedNoNewBlockTests(TestCase):
    """Nothing new blocks after submit: the officer detail and the nudge read the same gate."""

    @override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
    def test_officer_detail_and_nudge_on_a_submitted_case(self):
        from apps.scholarship import nudge
        app = make_application('profile_complete')
        self.assertIsNotNone(app.profile_completed_at)
        read_ic(app, name='', nric='')                # a red Identity card on file
        self.assertEqual(_card_codes(app), [])
        admin = make_admin(super_admin=True)
        resp = authed_client(admin).get(f'/api/v1/admin/scholarship/applications/{app.pk}/')
        self.assertEqual(resp.status_code, 200, resp.content[:300])
        self.assertFalse(CARD_CODES & set(resp.json()['consent_blockers']))
        self.assertFalse(nudge.nudge_state(app)['applicable'])
        self.assertFalse(CARD_CODES & set(consent_blockers(app)))
        self.assertFalse(nudge.send_nudge(app, manual=False))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   CHECK2_STUDENT_QUERIES_ENABLED=True)
class CardCheckFaultTests(TestCase):
    """Finding 4: a fault in the card check is a system block, never a 500, and consent stays refused."""

    def setUp(self):
        self.student = make_student()
        self.app = make_application('shortlisted', student=self.student)
        self.client = authed_client(self.student.supabase_user_id)

    def test_the_gate_gives_the_system_block_and_logs(self):
        with mock.patch(_BOOM, side_effect=RuntimeError('boom')), \
                self.assertLogs('apps.scholarship.services', 'ERROR'):
            codes = consent_blockers(self.app)
        self.assertIn(CHECKS_UNAVAILABLE, codes)
        self.assertIn(CHECKS_UNAVAILABLE, B.SYSTEM_CODES)

    def test_every_slot_stays_open(self):
        with mock.patch(_BOOM, side_effect=RuntimeError('boom')):
            _slots, missing = consent_blocking_slots(self.app)
        self.assertIn(EVERY_SLOT, missing)
        with mock.patch('apps.scholarship.services.consent_blockers._blocking_slots',
                        side_effect=RuntimeError('boom')):
            self.assertEqual(consent_blocking_slots(self.app), (set(), {EVERY_SLOT}))

    def test_consent_get_serves_the_system_block(self):
        with mock.patch('apps.scholarship.views.consent.verdict_of', side_effect=RuntimeError('boom')), \
                mock.patch(_BOOM, side_effect=RuntimeError('boom')):
            resp = self.client.get(CONSENT)
        self.assertEqual(resp.status_code, 200, resp.content[:300])
        self.assertIn(CHECKS_UNAVAILABLE, resp.json()['blockers'])
        self.assertEqual(resp.json()['card_notes'], [])

    def test_consent_get_survives_a_fault_outside_the_cards(self):
        with mock.patch('apps.scholarship.views.consent.consent_blockers', side_effect=RuntimeError('boom')):
            resp = self.client.get(CONSENT)
        self.assertEqual((resp.status_code, resp.json()['blockers']), (200, [CHECKS_UNAVAILABLE]))

    def test_consent_post_still_refuses(self):
        body = {'granted_by': 'self'}
        for target in (_BOOM, 'apps.scholarship.views.consent.consent_blockers'):
            with self.subTest(target=target), mock.patch(target, side_effect=RuntimeError('boom')):
                resp = self.client.post(CONSENT, body, format='json')
                self.assertEqual(resp.status_code, 400, resp.content[:300])
                self.assertEqual(resp.json()['error'], 'consent_not_ready')
                self.assertIn(CHECKS_UNAVAILABLE, resp.json()['blockers'])

    @mock.patch('apps.scholarship.storage.object_exists', return_value=True)
    @mock.patch('apps.scholarship.upload_read.needs_read', return_value=True)
    def test_documents_get_and_upload_survive(self, *_):
        with mock.patch('apps.scholarship.services.consent_blockers._blocking_slots',
                        side_effect=RuntimeError('boom')):
            self.assertEqual(self.client.get(DOCS).status_code, 200)
            resp = self.client.post(DOCS, {'doc_type': 'ic', 'storage_path': _key(self.app, 'ic', 'x'),
                                           'original_filename': 'a.jpg', 'size': 1000, 'household_member': '',
                                           'request_code': '', 'replace': True}, format='json')
            self.assertEqual(resp.status_code, 201, resp.content[:300])

    def test_the_nudge_sweep_goes_on_past_a_bad_case(self):
        from datetime import timedelta

        from apps.scholarship import nudge
        from apps.scholarship.models import Consent
        apps = [self.app, make_application('shortlisted')]
        for a in apps:
            a.notify_email = 'stu@example.invalid'
            a.save(update_fields=['notify_email'])
            c = Consent.objects.create(application=a, version='t', granted_by='guardian', guardian_name='P',
                                       is_active=True)
            Consent.objects.filter(pk=c.pk).update(granted_at=timezone.now() - timedelta(days=3))
        with mock.patch(_BOOM, side_effect=RuntimeError('boom')):          # the gate: a system block, no crash
            self.assertEqual(nudge.send_application_nudges(), {'nudged': 0})

        def has_blockers(a):
            if a.pk == self.app.pk:
                raise RuntimeError('boom')
            return False
        with mock.patch.object(nudge, '_has_blockers', side_effect=has_blockers), \
                self.assertLogs('apps.scholarship.nudge', 'ERROR'):
            self.assertEqual(nudge.send_application_nudges(), {'nudged': 1})   # the next case still went

    def test_stuck_report_goes_on_past_a_bad_case(self):
        from io import StringIO

        from django.core.management import call_command
        other = make_application('shortlisted')
        out = StringIO()

        def gate(a):
            if a.pk == self.app.pk:
                raise RuntimeError('a name 030303-14-0001')
            return []
        with mock.patch('apps.scholarship.management.commands.stuck_report.consent_blockers', side_effect=gate):
            call_command('stuck_report', stdout=out)
        text = out.getvalue()
        self.assertIn(f'{self.app.id}\tERROR:RuntimeError', text)
        self.assertIn(f'{other.id}\tREADY', text)
        self.assertNotIn('030303', text)                                   # the class only, never the message
