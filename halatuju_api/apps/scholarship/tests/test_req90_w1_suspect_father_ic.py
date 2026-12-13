"""Request #90 W1: a father's IC that reads as doubtful (``suspect``, amber Type) and no birth certificate.

The IC costs its amber Type (2 points) and nothing more: the father's name link is judged from the names, the
same way as on a clean card. It used to be counted as a missing document (12 points) on top of the Type, so the
student was blocked even when the names match. Another kind of document, and a card whose name was not read, keep
their red result. A card or a birth certificate OUR side has not read yet gives Waiting, never red (key document
line 95). Synthetic people only."""
import time

from apps.scholarship.card_chips_income import income_card_input
from apps.scholarship.card_points_income import income_route
from apps.scholarship.doc_chips_identity import v11_parent_ic_rows
from apps.scholarship.fact_bands import PROBABLE, UNSURE, UNVERIFIABLE
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.read_errors import CASCADE_FAILED, EMPTY_ANSWER, OCR_SERVICE_FAILED, RATE_LIMITED
from apps.scholarship.resolution import STUDENT_DOC_REQUEST_CODES
from apps.scholarship.services.consent_blockers import IC_SERVICE_DOWN
from apps.scholarship.tests.test_req90_check1_one_earner import OTHER, WHO
from apps.scholarship.tests.test_req90_w1_unjudged_father import (GREEN, GREY, MISMATCH, NO_MARKER, RED, ROUTES,
                                                                  SIBLING, UnjudgedFatherBase)

#: The student's names by what they say about RAMAN A/L SIVA.
MATCH = ('ANIS A/P RAMAN', 'ARJUN A/L RAMAN', 'AISYAH BINTI RAMAN', 'ARIF BIN RAMAN')
CLEAR_MISMATCH = 'ANIS A/P GOPAL'
UNMARKED = (NO_MARKER, 'ANIS ANAK GOPAL', 'ANIS AK GOPAL', 'ANIS BT GOPAL', 'ANIS BTE GOPAL')
#: Every stored word that gives the amber Type chip on an IC (``genuineness.bands.canonical_status``).
AMBER = ('suspect', 'low_confidence')
PENDING = ('unknown', 'pending')


def _unread(error, **more):
    return {'fields': {}, 'warnings': [], 'student_verdict': 'review_manually', 'error': error, **more}


#: What is stored on the birth certificate -> does a red link wait for it? ``hours``: what is left of the retry window.
CERTIFICATES = {
    'none': (None, False),
    'not read': (lambda: {'vision_run_at': None, 'vision_fields': {}}, True),
    'service error, not retried yet': (lambda: {'vision_fields': _unread(CASCADE_FAILED)}, True),
    'service error inside 72 h': (lambda: {'vision_fields': _unread(
        CASCADE_FAILED, service_retry_until=int(time.time()) + 3600)}, True),
    'service error past 72 h': (lambda: {'vision_fields': _unread(
        CASCADE_FAILED, service_retry_until=int(time.time()) - 3600)}, False),
    'rate limited': (lambda: {'vision_fields': _unread(RATE_LIMITED)}, False),
    'read, an empty answer': (lambda: {'vision_fields': dict(_unread(EMPTY_ANSWER), student_verdict='unreadable')}, False),
    'read but blank': (lambda: {'fields': {'bc_child_name': '', 'bc_child_nric': '', 'bc_mother_name': '',
                                           'bc_mother_nric': '', 'bc_father_name': '', 'bc_father_nric': ''}}, False),
    'names another': (lambda: {'fields': {'bc_child_name': SIBLING[0][0], 'bc_child_nric': SIBLING[0][1],
                                          'bc_father_name': SIBLING[1][0], 'bc_father_nric': SIBLING[1][1]}}, False),
}


class SuspectFatherIcBase(UnjudgedFatherBase):
    def with_ic(self, status='suspect', member='father', more=None, **kw):
        """``family`` with this genuineness status stored on the earner's IC."""
        app = self.family(earner=member, **kw)
        ApplicantDocument.objects.filter(application=app, doc_type='parent_ic', household_member=member).update(
            vision_fields={'authenticity': {'status': status}}, **(more or {}))
        return type(app).objects.get(pk=app.pk)

    def found(self, app):
        return sorted((i['chip'], i['state']) for i in self.note(app)['found'])


class SuspectFatherIcTests(SuspectFatherIcBase):
    def test_names_that_match_cost_the_type_only(self):
        for route in ROUTES:
            for name in MATCH:
                for submitted in (False, True):
                    with self.subTest(route=route, name=name, submitted=submitted):
                        app = self.with_ic(name=name, route=route, submitted=submitted)
                        self.assertNotIn(MISMATCH, self.codes(self.assertCard(app, PROBABLE, 2)))
                        self.assertEqual((self.scored(app), self.panel(app)), (('parent_ic', GREEN), [GREEN]))
                        self.assertEqual(self.found(app), [('type', 'amber')])
                        if not submitted:
                            self.assertMayGoOn(app)

    def test_every_amber_word_is_the_same(self):
        for status in AMBER:
            with self.subTest(status=status):
                self.assertCard(self.with_ic(status, name=MATCH[0]), PROBABLE, 2)

    def test_a_clear_mismatch_is_red_and_blocks(self):
        for route in ROUTES:
            for submitted in (False, True):
                with self.subTest(route=route, submitted=submitted):
                    app = self.with_ic(name=CLEAR_MISMATCH, route=route, submitted=submitted)
                    self.assertCard(app, UNVERIFIABLE, 8)
                    self.assertEqual((self.scored(app), self.panel(app)), (('parent_ic', RED), [RED]))
                    self.assertEqual(self.found(app), [('relationship', 'red'), ('type', 'amber')])
                    if not submitted:
                        self.assertHeld(app)

    def test_a_link_nobody_can_judge_is_grey_before_submit(self):
        for route in ROUTES:
            for name in UNMARKED:
                for bc in (None, SIBLING):
                    with self.subTest(route=route, name=name, bc=bool(bc)):
                        app = self.with_ic(name=name, route=route, bc=bc)
                        self.assertNotIn(MISMATCH, self.codes(self.assertCard(app, PROBABLE, 2)))
                        self.assertEqual((self.scored(app), self.panel(app)), (('parent_ic', GREY), [GREY]))
                        self.assertEqual(self.found(app), [('type', 'amber')])
                        self.assertMayGoOn(app)

    def test_a_link_nobody_can_judge_is_red_after_submit(self):
        for route in ROUTES:
            for name in UNMARKED:
                with self.subTest(route=route, name=name):
                    app = self.with_ic(name=name, route=route, submitted=True)
                    self.assertCard(app, UNVERIFIABLE, 8)
                    self.assertEqual((self.scored(app), self.panel(app)), (('parent_ic', RED), [RED]))

    def test_her_own_certificate_still_proves_the_link(self):
        app = self.with_ic(bc=((NO_MARKER, '030303-14-0211'), WHO['father']))
        self.assertCard(app, PROBABLE, 2)
        self.assertEqual(self.scored(app), ('birth_certificate', GREEN))

    def test_a_father_card_that_is_the_wrong_card_gets_no_link_row(self):
        """The card's number is far from the father on the student's own certificate: no link is judged on it."""
        for name in (MATCH[0], CLEAR_MISMATCH, NO_MARKER):
            for submitted in (False, True):
                with self.subTest(name=name, submitted=submitted):
                    app = self.with_ic(name=name, submitted=submitted, bc=((name, '030303-14-0211'), WHO['father']),
                                    more={'vision_name': OTHER[0], 'vision_nric': OTHER[1]})
                    papers = [e['doc'] for e in income_route(income_card_input(app))['entries']
                              for r in e.get('rows') or () if r[0] == 'relationship']
                    fact = self.fact(app)
                    self.assertEqual((fact['band'], fact['points']), (UNSURE, 4))
                    self.assertEqual(self.panel(app), [])
                    self.assertEqual(papers, ['birth_certificate'])

    def test_a_wrong_card_gets_no_link_row_from_the_chip_rows_either(self):
        """Down at the rows themselves (the card's best-paper pick hides the row above): a doubtful father card
        that is the wrong card has no link row; the same card, not the wrong card, has one (the control)."""
        doc = {'doc_type': 'parent_ic', 'authenticity': {'status': 'suspect'}}
        for ns in ('match', 'mismatch', 'unknown'):
            for wrong in (True, False):
                with self.subTest(name_status=ns, wrong=wrong):
                    c = {'readable': True, 'nric': WHO['father'][1], 'name': WHO['father'][0], 'member': 'father',
                         'name_status': ns, 'proof_kind': 'str', 'proof_name_status': 'match',
                         'proof_nric_status': 'match', 'wrong_card': wrong}
                    keys = [r[0] for r in v11_parent_ic_rows(doc, c, officer=True)]
                    self.assertEqual('relationship' in keys, not wrong)


class WaitingTests(SuspectFatherIcBase):
    def waits(self, app, points):
        """Waiting, no red chip, and nothing said to the student against her father."""
        fact = self.fact(app)
        self.assertEqual((fact['points'], fact['waiting'], fact['status']), (points, True, 'review'), fact)
        self.assertEqual(self.scored(app)[1], PENDING)
        self.assertIn(self.panel(app), ([], [PENDING]))      # on his IC, or on the certificate it waits for
        self.assertNotIn('red', [state for _chip, state in self.found(app)] if self.note(app) else [])

    def test_a_red_link_waits_for_a_certificate_not_read_yet(self):
        for doubtful, base in ((False, 0), (True, 2)):
            for link, name in (('match', MATCH[0]), ('mismatch', CLEAR_MISMATCH), ('unmarked', NO_MARKER)):
                for cert, (stored, waiting) in CERTIFICATES.items():
                    for submitted in (False, True):
                        with self.subTest(doubtful=doubtful, link=link, cert=cert, submitted=submitted):
                            app = (self.with_ic if doubtful else self.family)(name=name, submitted=submitted)
                            if stored:
                                self.doc(app, 'birth_certificate', '', **stored())
                                app = type(app).objects.get(pk=app.pk)
                            held = link == 'mismatch' or (link == 'unmarked' and submitted)
                            if link != 'match' and waiting:
                                self.waits(app, base)
                                held = False
                            else:
                                self.assertEqual(self.fact(app)['points'], base + (6 if held else 0))
                                self.assertEqual(self.scored(app)[1],
                                                 GREEN if link == 'match' else RED if held else GREY)
                            if not submitted:
                                (self.assertHeld if held else self.assertMayGoOn)(app)

    def test_the_str_route_waits_too(self):
        for doubtful, base in ((False, 0), (True, 2)):
            for submitted in (False, True):
                with self.subTest(doubtful=doubtful, submitted=submitted):
                    app = (self.with_ic if doubtful else self.family)(name=CLEAR_MISMATCH, route='str',
                                                                     submitted=submitted)
                    self.doc(app, 'birth_certificate', '', vision_run_at=None, vision_fields={})
                    app = type(app).objects.get(pk=app.pk)
                    self.waits(app, base)
                    if not submitted:
                        self.assertMayGoOn(app)

    def test_the_officers_mismatch_line_is_never_an_ask_to_the_student(self):
        self.assertNotIn(MISMATCH, STUDENT_DOC_REQUEST_CODES)

    def test_a_blank_name_waits_only_when_our_read_is_not_finished(self):
        unread = {'vision_name': '', 'vision_nric': ''}
        for doubtful, base in ((False, 0), (True, 2)):
            for read, more in (('service error', dict(unread, vision_error=OCR_SERVICE_FAILED)),
                               ('never read', dict(unread, vision_run_at=None))):
                for submitted in (False, True):
                    with self.subTest(doubtful=doubtful, read=read, submitted=submitted):
                        app = self.with_ic('suspect' if doubtful else '', name=MATCH[0], submitted=submitted, more=more)
                        self.waits(app, base)
                        if not submitted:      # our own unfinished read of an IC is held in OUR name, as on every card
                            self.assertEqual(self.income_codes(app), [IC_SERVICE_DOWN])
            with self.subTest(doubtful=doubtful, read='no name found'):
                app = self.with_ic('suspect' if doubtful else '', name=MATCH[0], more=unread)
                self.assertEqual(self.fact(app)['points'], 20 if doubtful else 6)
                self.assertHeld(app)


class UnchangedTests(SuspectFatherIcBase):
    """These had the same result before the fix."""

    def points(self, app):
        fact = self.fact(app)
        return fact['band'], fact['points']

    def test_another_kind_of_document_stays_red(self):
        for status in ('wrong_type', 'not_an_ic', 'not_ic'):
            for name in (MATCH[0], NO_MARKER):
                for submitted in (False, True):
                    with self.subTest(status=status, name=name, submitted=submitted):
                        app = self.with_ic(status, name=name, submitted=submitted)
                        self.assertEqual(self.points(app), (UNVERIFIABLE, 24))
                        self.assertEqual(self.panel(app), [])
                        if not submitted:
                            self.assertHeld(app)

    def test_a_card_whose_name_was_not_read_stays_red(self):
        for submitted in (False, True):
            with self.subTest(submitted=submitted):
                app = self.with_ic(name=MATCH[0], submitted=submitted, more={'vision_name': ''})
                self.assertEqual(self.points(app), (UNVERIFIABLE, 20))
                self.assertEqual(self.panel(app), [])

    def test_a_brother_and_a_mother_are_as_before(self):
        """A sibling's link is worth 0; a mother still owes the birth certificate (12) on top of the Type (2)."""
        for member, want in (('brother', (PROBABLE, 2)), ('mother', (UNVERIFIABLE, 14))):
            for submitted in (False, True):
                with self.subTest(member=member, submitted=submitted):
                    app = self.with_ic(member=member, name=MATCH[0], submitted=submitted)
                    self.assertEqual(self.points(app), want)
