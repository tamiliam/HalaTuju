"""TD-1089: "UTMSPACE" in ONE word is UTM's private wing (`genuineness/offer_wing`), read ONLY as the read institution.

The lead's rule (review round 2, 16 Dec 2026): the one word marks a letter private only as the read INSTITUTION
field (`offer_private.names_private_body`). Nothing on the page (a heading, a signer, a footer, an address, a
campus list, a copy line, a course) and no issuer or programme field ever marks a letter private with it: a wrong
"private" blocks an honest student. So every page result here equals base 881566452, and the two-word form
"UTM SPACE" reads exactly as before. Every letter here is invented; PUBLIC is the round-1 reviewer's set of 28
public UTM letters that only mention the wing, R2_PUBLIC and R2_WING the round-2 reviewer's inputs (M1, S2, S3).
"""
import re
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship import offer_private
from apps.scholarship.catalogue_levels import private_arm_letter
from apps.scholarship.genuineness import offer_wing
from apps.scholarship.genuineness.offer_rulings import _vetoed
from apps.scholarship.genuineness.offer_wing import institution_names_wing
from apps.scholarship.genuineness.results_doc import (
    _PRIVATE_ARM_PHRASES, _norm_fold_upper_alnum, _private_arm_offer, signature_genuineness)
from apps.scholarship.tests._timing import wall_backstop
from apps.scholarship.tests.test_offer_private_rule import CODE, _Base
from apps.scholarship.verdict_engine import build_verdict

UTM = 'UNIVERSITI TEKNOLOGI MALAYSIA'
TITLE = 'TAWARAN KEMASUKAN KE UNIVERSITI TEKNOLOGI MALAYSIA'
WING_SIGN = 'DR CONTOH\nPengarah\nUTMSPACE'


def letter(head=UTM, title=TITLE, body='', sign='Pendaftar\nUniversiti Teknologi Malaysia', foot='',
           close='Sekian, terima kasih.\nYang benar,', salute='Tuan/Puan,'):
    """A public UTM offer in the shape a real one has; each part can be swapped."""
    return f"""{head}
Pejabat Pendaftar
81310 Johor Bahru, Johor
Ruj. Kami : CONTOH/600-1/2
Tarikh : 1 Jun 2026
{salute}
{title}
Sukacita dimaklumkan bahawa anda ditawarkan tempat di universiti ini.
Program Pengajian : Diploma Contoh
Tarikh Pendaftaran : 5 Julai 2026
Pertukaran program adalah tidak dibenarkan. Keputusan ini adalah muktamad.
{body}
{close}
{sign}
{foot}
"""


def status(text):
    return signature_genuineness(text, doc_type='offer_letter')['status']


def not_the_wing(text):
    """No IPTS call (any of the three openings); a slip with no title may still read as no offer."""
    return not signature_genuineness(text, doc_type='offer_letter')['reason'].startswith(offer_private.IPTS_REASON_OPENINGS)


def base_veto(text):
    """`results_doc._private_arm_offer` exactly as it stood at 029ae8875 (copied here, not imported)."""
    tn = _norm_fold_upper_alnum(text)
    return any(p in tn for p in _PRIVATE_ARM_PHRASES) or ' SPACE ' in f' {tn} '


def neutral(text):
    """The same page with the one word made a word nothing knows: base 881566452 reads no UTMSPACE anywhere."""
    return re.sub('(?i)utmspace', 'UTMXPACE', text)


# ── The wing's own letters (a heading line of its own AND the signer's office) ────────────────────────────────────
# KNOWN GAP (TD-1089, lead's decision 16 Dec 2026): these read as base (the page never marks a letter private by the
# one word). Only a read institution field of "UTMSPACE" makes such a letter Rule not met (`TheReadLines`, `TheCard`).
WING = {
    'heading above the university': letter(head=f'UTMSPACE\n{UTM}', sign=WING_SIGN),
    'heading below the university': letter(head=f'{UTM}\nUTMSPACE', sign=WING_SIGN),
    'heading under a UTM logo line': letter(head=f'UTM\nUTMSPACE\n{UTM}', sign=WING_SIGN),
    'lower case': letter(head=f'utmspace\n{UTM}', sign='Pengarah\nutmspace'),
    'mixed case, a unit on the title line': letter(head=f'UTMSpace\n{UTM}', sign='Timbalan Pengarah (Kemasukan)\nUTMSpace'),
    'the officer on one line': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah UTMSPACE, Universiti Teknologi Malaysia'),
    'in English': letter(head=f'UTMSPACE\n{UTM}', sign='Director\nUTMSPACE').replace('Yang benar', 'Yours sincerely'),
    'with its addresses too': letter(head=f'UTMSPACE\n{UTM}\nwww.utmspace.edu.my', sign=WING_SIGN,
                                     foot='info@utmspace.edu.my\nTel : 03-0000 0000'),
}

# ── Public letters that only MENTION the wing (review round 1: 23 of these 28 had turned private) ─────────────────
CAMPUS = 'UTM Johor Bahru | UTM Kuala Lumpur | UTM Pagoh | UTMSPACE'
PUBLIC = {
    'head campus list one line': letter(head=f'{UTM}\n{CAMPUS}'),
    'head campus list lines': letter(head=f'{UTM}\nUTM Johor Bahru\nUTM Kuala Lumpur\nUTMSPACE'),
    'head directory': letter(head=f'{UTM}\nFakulti Sains  Fakulti Kejuruteraan  UTMSPACE  UTM Digital'),
    'foot campus list': letter(foot=CAMPUS),
    'foot campus list, officer says UTM': letter(sign='Pendaftar\nUTM', foot=CAMPUS),
    'foot campus list, officer only': letter(sign='Pendaftar', foot=CAMPUS),
    'foot campus list, officer bahagian': letter(sign='DR CONTOH\nTimbalan Pendaftar\nBahagian Kemasukan', foot=CAMPUS),
    'officer bahagian, foot utmspace line': letter(sign='DR CONTOH\nPengarah\nPejabat Pengurusan Akademik',
                                                   foot='UTMSPACE\nTel : 03-0000 0000'),
    'officer bahagian, cc no marker': letter(sign='Pengarah\nBahagian Kemasukan', foot='Salinan kepada :\nDekan\nUTMSPACE'),
    'officer bahagian, sk dots list': letter(sign='Pengarah\nBahagian Kemasukan', foot='s.k. - Dekan Fakulti\n- Pengarah UTMSPACE'),
    'officer bahagian, sk glued': letter(sign='Pengarah\nBahagian Kemasukan', foot='sk : Pengarah UTMSPACE'),
    'officer uni, cc after': letter(foot='s.k. Dekan Fakulti Sains\nPengarah UTMSPACE'),
    'officer uni, cc only list': letter(foot='cc: Pengarah UTMSPACE'),
    'officer uni, cc b.p.': letter(foot='Edaran :\nPengarah UTMSPACE'),
    'prep course label': letter(body='Kursus Persediaan : Bahasa Inggeris\nInstitusi : UTMSPACE'),
    'prep course label pusat': letter(body='Kursus Persediaan : Matematik\nPusat Pengajian : UTMSPACE'),
    'prep course sentence': letter(body='Anda dikehendaki mengikuti kursus persediaan di UTMSPACE, Kuala Lumpur.'),
    'prep title second line': letter(title=f'{TITLE}\nDAN KURSUS PERSEDIAAN DI UTMSPACE'),
    'venue under title': letter(title=f'{TITLE}\nTempat Lapor Diri : UTMSPACE'),
    'venue in heading': letter(head=f'{UTM}\nTempat Pendaftaran : Dewan UTMSPACE'),
    'head tel': letter(head=f'{UTM}\nTel UTMSPACE : 03-0000 0000'),
    'head alamat': letter(head=f'{UTM}\nAras 2, Bangunan UTMSPACE, Jalan Sultan Yahya Petra'),
    'head alamat lines': letter(head=f'{UTM}\nPejabat Pendaftar UTM Kuala Lumpur\nBangunan UTMSPACE\n54100 Kuala Lumpur'),
    'head social': letter(head=f'{UTM}\nInstagram : utmspace'),
    'foot social after officer': letter(sign='Pengarah\nBahagian Kemasukan', foot='Instagram utmspace'),
    'officer address building': letter(sign='Pengarah\nBahagian Kemasukan\nAras 2, Bangunan UTMSPACE'),
    'no salute/title, footer': 'UNIVERSITI TEKNOLOGI MALAYSIA\nSLIP KEMASUKAN\nProgram : Ijazah Contoh\nUTMSPACE UTM Digital',
    'loan logo': letter(head=f'UTM  UTMSPACE  UTM Holdings\n{UTM}'),
}

# ── Review round 2, M1: public letters that round 2's page rule (b) had turned private ────────────────────────────
R2_PUBLIC = {
    'campus list with no UTM prefix + footer': letter(
        head=f'{UTM}\nKampus Johor Bahru\nKampus Kuala Lumpur\nUTMSPACE', sign='Pengarah\nBahagian Kemasukan',
        foot='UTMSPACE\nTel : 07-000 0000'),
    'logo strip + logo strip under the officer': letter(
        head=f'UTM\nUTMSPACE\n{UTM}', sign='Pendaftar\nBahagian Kemasukan', foot='UTMSPACE\nUTM Digital'),
    'Copy to: UTMSPACE': letter(head=f'UTMSPACE\n{UTM}', sign='Director\nAdmission Office', foot='Copy to: UTMSPACE',
                                close='Yours sincerely,'),
    'Copy: Pengarah UTMSPACE': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah\nBahagian Kemasukan',
                                      foot='Copy: Pengarah UTMSPACE'),
    'Kepada: UTMSPACE': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah\nBahagian Kemasukan', foot='Kepada: UTMSPACE'),
    'motto footer after the office': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah\nPejabat Pengurusan Akademik',
                                            foot='UTMSPACE'),
    'heading, a UTM line, footer': letter(head=f'UTMSPACE\nUTM\n{UTM}', sign='Pengarah\nPusat Kemasukan', foot='UTMSPACE'),
    'a UTM campus officer, the wing under him': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah UTM Kuala Lumpur\nUTMSPACE'),
    'the officer office says Universiti after': letter(head=f'UTMSPACE\n{UTM}',
                                                      sign='Pengarah\nUTMSPACE Universiti Teknologi Malaysia'),
    'a programme coordinator': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah\nPenyelaras Program\nUTMSPACE'),
    'a slip with no salute': 'UNIVERSITI TEKNOLOGI MALAYSIA\nSLIP KEPUTUSAN\nUTMSPACE\nNama : CONTOH\nYang benar,\nPengarah\nUTMSPACE',
}

# ── Review round 2, S2 (stop words KE / DI / AT / BY in names) and S3 (the first closing words) ────────────────────
_BODY_SEKIAN = ('Sekian dimaklumkan.\nSila hubungi pejabat kami di talian 03-000.\nYuran : RM 100\nBayaran sebelum 1 Julai\n'
                'Dokumen: salinan IC\nSalinan sijil\nGambar\nBorang A\nBorang B\nBorang C')
R2_WING = {
    'S2 a name with KE': letter(head=f'UTMSPACE\n{UTM}', sign='TAN KE XIN\nPengarah\nUTMSPACE'),
    'S2 a name with DI': letter(head=f'UTMSPACE\n{UTM}', sign='NUR DI ANA\nPengarah\nUTMSPACE'),
    'S2 a name with AT': letter(head=f'UTMSPACE\n{UTM}', sign='SITI AT TAHIRAH\nPengarah\nUTMSPACE'),
    'S2 a name with BY': letter(head=f'UTMSPACE\n{UTM}', sign='ROSE BY ANN\nDirector\nUTMSPACE', close='Yours sincerely,'),
    'S3 Sekian in the body first': letter(head=f'UTMSPACE\n{UTM}', body=_BODY_SEKIAN, sign='Pengarah\nUTMSPACE'),
    'S3 Sincerely': letter(head=f'UTMSPACE\n{UTM}', close='Sincerely,', sign='Director\nUTMSPACE',
                           salute='Dear Candidate,', title='OFFER OF ADMISSION'),
    'S3 Best regards': letter(head=f'UTMSPACE\n{UTM}', close='Best regards,', sign='Director\nUTMSPACE',
                              salute='Dear Candidate,', title='OFFER OF ADMISSION'),
    'S3 Terima kasih only': letter(head=f'UTMSPACE\n{UTM}', close='Terima kasih.', sign='Pengarah\nUTMSPACE'),
    'b.p. Pengarah': letter(head=f'UTMSPACE\n{UTM}', sign='b.p. Pengarah\nUTMSPACE'),
    'Pengarah, UTMSPACE on one line': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah, UTMSPACE'),
    'Pengarah (UTMSPACE)': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah (UTMSPACE)'),
}

ADDRESSES_ONE_WORD = (
    'utmspace.edu.my', 'www.utmspace.edu.my', 'https://www.utmspace.edu.my/kemasukan', 'WWW.UTMSPACE.EDU.MY',
    'contoh@utmspace.edu.my', 'Emel : contoh@utmspace.edu.my', 'Laman web: www.utmspace', 'contoh@utmspace',
    'utmspace . edu . my', 'www . utmspace . edu . my', 'contoh @ utmspace . edu . my', 'utmspace.\nedu.my',
    'utmspace\n.edu.my', 'www.\nutmspace.edu.my', 'contoh@\nutmspace.edu.my', 'utmspace edu my', 'utmspace.edu. my',
    'portal.utmspace.edu.my', 'utmspace.com.my', 'www.utm.my/utmspace', 'facebook.com/utmspace', '@utmspace',
)

# ── The two-word form and the lone SPACE: exactly the base answer, whatever it was ────────────────────────────────
TWO_WORD = (
    letter(head=f'UTM SPACE\n{UTM}'), letter(foot='UTM SPACE'), letter(body='Kursus di UTM SPACE.'),
    letter(foot='UTM Space\nwww.utmspace.edu.my'), letter(foot='Kampus @ UTM SPACE'), letter(head=f'UTM-SPACE\n{UTM}'),
    letter(head=f'UTM\nSPACE\n{UTM}'), letter(foot='www.utm space.edu.my'), letter(foot='utm\nspace.edu.my'),
    letter(head=f'UTM SPACE\nedu my\n{UTM}'), letter(sign='Pengarah\nUTM SPACE'), letter(head=f'{UTM}\nUTM SPACE', sign='Pengarah\nUTM SPACE'),
    letter(body='Program : Bachelor of Space Science'), letter(body='Fakulti Aerospace'), letter(body='Makerspace UTM'),
    letter(body='Maker Space UTM'), letter(head=f'UTMS\nPACE\n{UTM}'), letter(head=f'{UTM}\nSPACE'),
    letter(body='Pusat Pendidikan Berterusan'), letter(body='Bayaran kepada Contoh Sdn Bhd'), letter(),
)


class _SeeLength:
    """Wraps an address pattern and records the length of every text its sub() is given."""

    def __init__(self, pattern, seen):
        self._pattern, self._seen = pattern, seen

    def sub(self, repl, text, *args, **kwargs):
        self._seen.append(len(text))
        return self._pattern.sub(repl, text, *args, **kwargs)


class ThePage(SimpleTestCase):
    """No page result moves: the one word on a page is read exactly as base 881566452 read it (not at all)."""

    def _reads_as_base(self, group):
        for name, text in group.items():
            with self.subTest(name):
                self.assertFalse(_private_arm_offer(text))
                self.assertFalse(_vetoed(text))
                self.assertIs(_private_arm_offer(text), base_veto(text))
                self.assertEqual(signature_genuineness(text, doc_type='offer_letter'),
                                 signature_genuineness(neutral(text), doc_type='offer_letter'))
                self.assertTrue(not_the_wing(text))

    def test_the_plain_public_letter_is_genuine(self):
        self.assertFalse(_private_arm_offer(letter()))
        self.assertEqual(status(letter()), 'genuine')

    def test_the_reviewers_28_public_letters_read_as_base(self):
        self.assertEqual(len(PUBLIC), 28)
        self._reads_as_base(PUBLIC)

    def test_round_2_m1_public_letters_read_as_base(self):
        """Campus list + footer, logo strip, "Kepada: UTMSPACE", "Copy to: UTMSPACE" and the rest stay public."""
        self._reads_as_base(R2_PUBLIC)
        for name in ('campus list with no UTM prefix + footer', 'logo strip + logo strip under the officer',
                     'Copy to: UTMSPACE', 'Kepada: UTMSPACE'):
            with self.subTest(name):
                self.assertEqual(status(R2_PUBLIC[name]), 'genuine')

    def test_round_2_s2_names_and_s3_closing_words_read_as_base(self):
        self._reads_as_base(R2_WING)

    def test_known_gap_the_wings_own_letter_reads_as_base(self):
        """KNOWN GAP, not a failure: heading + signer no longer mark the page (lead, 16 Dec 2026). The letter reads
        genuine, as on base; it turns Rule not met only when the read institution field says UTMSPACE."""
        self.assertEqual(len(WING), 8)
        self._reads_as_base(WING)
        for name, text in WING.items():
            with self.subTest(name):
                self.assertEqual(status(text), 'genuine')

    def test_a_web_address_reads_as_base(self):
        for address in ADDRESSES_ONE_WORD:
            for at, text in (('foot', letter(foot=address)), ('head', letter(head=f'{UTM}\n{address}')),
                             ('signature', letter(sign=f'Pengarah\n{address}')),
                             ('heading line + signer address', letter(head=f'{address}\n{UTM}', sign=f'Pengarah\n{address}'))):
                with self.subTest(address=address, at=at):
                    self.assertFalse(_private_arm_offer(text))
                    self.assertEqual(status(text), 'genuine')

    def test_the_two_word_form_reads_exactly_as_the_base(self):
        for text in TWO_WORD:
            with self.subTest(text[:40] + ' ... ' + text[-40:]):
                self.assertIs(_private_arm_offer(text), base_veto(text))
                self.assertIs(_vetoed(text), base_veto(text))
        self.assertEqual([base_veto(t) for t in TWO_WORD], [True] * 13 + [False, False, True, False, True, True, True, False])

    def test_space_science_on_the_page_still_flags_as_before(self):
        text = letter(body='Program : Bachelor of Space Science')
        self.assertTrue(_private_arm_offer(text))
        self.assertEqual(status(text), 'not_offer_letter')


class TheReadLines(SimpleTestCase):
    """The read fields of a letter (`names_private_body`, `private_arm_letter`)."""

    def test_the_institution_names_the_wing_in_one_word(self):
        for line in ('UTMSPACE', 'utmspace', 'UTMSpace Kuala Lumpur', 'Universiti Teknologi Malaysia (UTMSPACE)',
                     'UTMSPACE, www.utmspace.edu.my', 'Universiti Teknologi Malaysia, UTMSPACE'):
            with self.subTest(line):
                self.assertTrue(institution_names_wing(line))
                self.assertTrue(offer_private.names_private_body('Diploma Perniagaan', line, ''))

    def test_one_word_elsewhere_in_the_read_fields_is_as_before(self):
        """The rule names the institution only: the issuer and the programme keep the base answer (public)."""
        for programme, issuer in (('Diploma Perniagaan', 'UTMSPACE'), ('Diploma Perniagaan UTMSPACE', 'UTM'),
                                  ('Diploma', 'Pengarah, www.utmspace.edu.my'), ('Diploma', 'UTMSPACE.'),
                                  ('Diploma', 'Pengarah, UTMSPACE')):
            with self.subTest((programme, issuer)):
                self.assertFalse(offer_private.names_private_body(programme, 'Universiti Teknologi Malaysia', issuer))
        self.assertFalse(offer_private.names_private_body('Diploma Perniagaan', '', 'UTMSPACE'))

    def test_an_address_in_the_institution_names_nothing(self):
        for address in ADDRESSES_ONE_WORD:
            with self.subTest(address):
                line = f'Universiti Teknologi Malaysia, {address}'
                self.assertFalse(institution_names_wing(line))
                self.assertFalse(offer_private.names_private_body('Diploma Perniagaan', line, line))

    def test_odd_input_does_not_crash(self):
        for odd in (None, '', '\n\n', 12345, 'UTMSPACE ' * 5000):
            with self.subTest(repr(odd)[:20]):
                self.assertIs(institution_names_wing(odd), odd == 'UTMSPACE ' * 5000)
        # Review round 3, S1: two address patterns grew with the square of the length (16 s for 'a.' * 20000).
        # The pin is the work done, not the time: the address patterns only ever see the first _CAP characters.
        for odd in ('a.' * 20000, 'x' * 40000, 'x-' * 20000):
            with self.subTest(odd[:6]):
                seen = []
                spies = tuple(_SeeLength(pattern, seen) for pattern in offer_wing._ADDRESSES)
                with mock.patch.object(offer_wing, '_ADDRESSES', spies), wall_backstop(self):
                    self.assertFalse(offer_private.names_private_body('', odd, ''))
                self.assertTrue(seen)
                self.assertLessEqual(max(seen), offer_wing._CAP)

    def test_the_campus_counts_as_the_institution(self):
        """`_letter_lines` joins the campus onto the institution (lead, review round 3: the campus counts, as the
        two-word form always did), so a campus of UTMSPACE makes the letter private."""
        offer = type('Offer', (), {'vision_fields': {'fields': {
            'programme': 'Diploma Perniagaan', 'institution': 'Universiti Teknologi Malaysia', 'campus': 'UTMSPACE'}}})()
        programme, institution, issuer = offer_private._letter_lines(offer)
        self.assertTrue(offer_private.names_private_body(programme, institution, issuer))

    def test_the_two_word_form_and_space_alone_are_as_before(self):
        for args, private in ((('Diploma', 'UTM SPACE', ''), True), (('Diploma', '', 'UTM SPACE'), True),
                              (('Diploma', 'UTM', 'utm\nspace.edu.my'), True), (('Bachelor of Space Science', 'UTM', ''), False),
                              (('Diploma Perniagaan (UTM SPACE)', 'UTM', 'UTM'), False)):
            with self.subTest(args):
                self.assertIs(offer_private.names_private_body(*args), private)

    def test_private_arm_letter_is_unchanged(self):
        for programme, institution in (('Diploma', 'UTMSPACE'), ('Diploma', 'UTM SPACE'), ('Bachelor of Space Science', 'UTM'),
                                       ('Diploma UTMSPACE', 'UTM'), ('Diploma', 'UTM www.utm space.edu.my'),
                                       ('Diploma', 'UTM, Makerspace'), ('Diploma', 'Pendidikan Berterusan')):
            with self.subTest((programme, institution)):
                self.assertIs(private_arm_letter(programme, institution), base_veto(f'{programme} {institution}'))


class TheCard(_Base, TestCase):
    def test_the_pathway_result_is_rule_not_met(self):
        for k, (institution, issuer) in enumerate((('UTMSPACE', 'Universiti Teknologi Malaysia'),
                                                   ('Universiti Teknologi Malaysia', 'UTM SPACE'))):
            with self.subTest(institution):
                app = self._app(f'wing{k}')
                self._offer(app, institution=institution, issuer=issuer)
                self.assertEqual(self._item(app)['code'], CODE)
                self.assertEqual(self._pathway(app)['status'], 'gap')

    def test_the_one_word_on_the_issuer_alone_is_not_flagged(self):
        for k, issuer in enumerate(('UTMSPACE', 'UTM, www.utmspace.edu.my')):
            with self.subTest(issuer):
                app = self._app(f'wing-issuer{k}')
                self._offer(app, institution='Universiti Teknologi Malaysia', issuer=issuer)
                self.assertIsNone(self._item(app))
                self.assertTrue(build_verdict(app))
