"""TD-1089: "UTMSPACE" in ONE word is UTM's private wing (`genuineness/offer_wing`), but only where it IS the issuer.

The lead's rule (review round 1, 16 Dec 2026): the one word marks a letter private only (a) as the read
INSTITUTION, or (b) on the page as a heading line of its own AND as the office of the officer who signs. A mention
anywhere else (a footer, a web or e-mail address, a postal address, a phone line, a campus list, a copy line, a
preparatory course) never marks a public letter private: a wrong "private" blocks an honest student. The two-word
form "UTM SPACE" reads exactly as it did before (`results_doc._private_arm_offer`, untouched). Every letter here is
invented; PUBLIC is the round-1 reviewer's set of 28 public UTM letters that only mention the wing.
"""
from django.test import SimpleTestCase, TestCase

from apps.scholarship import offer_private
from apps.scholarship.catalogue_levels import private_arm_letter
from apps.scholarship.genuineness.offer_rulings import _folded_lines, _page, _vetoed, _veto_only_by_a_company
from apps.scholarship.genuineness.offer_wing import institution_names_wing, private_arm_veto, wing_issues_page
from apps.scholarship.genuineness.results_doc import (
    _PRIVATE_ARM_PHRASES, _norm_fold_upper_alnum, _private_arm_offer, signature_genuineness)
from apps.scholarship.tests.test_offer_private_rule import CODE, _Base
from apps.scholarship.verdict_engine import build_verdict

UTM = 'UNIVERSITI TEKNOLOGI MALAYSIA'
TITLE = 'TAWARAN KEMASUKAN KE UNIVERSITI TEKNOLOGI MALAYSIA'
WING_SIGN = 'DR CONTOH\nPengarah\nUTMSPACE'


def letter(head=UTM, title=TITLE, body='', sign='Pendaftar\nUniversiti Teknologi Malaysia', foot=''):
    """A public UTM offer in the shape a real one has; each part can be swapped."""
    return f"""{head}
Pejabat Pendaftar
81310 Johor Bahru, Johor
Ruj. Kami : CONTOH/600-1/2
Tarikh : 1 Jun 2026
Tuan/Puan,
{title}
Sukacita dimaklumkan bahawa anda ditawarkan tempat di universiti ini.
Program Pengajian : Diploma Contoh
Tarikh Pendaftaran : 5 Julai 2026
Pertukaran program adalah tidak dibenarkan. Keputusan ini adalah muktamad.
{body}
Sekian, terima kasih.
Yang benar,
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


# ── The wing's own letters: a heading line of its own AND the signer's office ─────────────────────────────────────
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

# ── Only one of the two marks, or a mark that is not the issuer's ──────────────────────────────────────────────────
ONE_MARK = {
    'a heading line alone': letter(head=f'UTMSPACE\n{UTM}'),
    'the signer alone': letter(sign=WING_SIGN),
    'a heading line, the signer is the university': letter(head=f'UTMSPACE\n{UTM}',
                                                           sign='Pengarah\nUniversiti Teknologi Malaysia\nUTMSPACE'),
    'a campus list at the top and in the signature': letter(head=f'{UTM}\nUTM Johor Bahru\nUTM Kuala Lumpur\nUTMSPACE',
                                                            sign='Pengarah\nBahagian Kemasukan',
                                                            foot='UTM Johor Bahru\nUTM Kuala Lumpur\nUTMSPACE'),
    'a heading line and a copy line': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah\nBahagian Kemasukan',
                                             foot='s.k.\nPengarah UTMSPACE'),
    'a heading line and a copy list with no marker': letter(head=f'UTMSPACE\n{UTM}', sign='Pengarah\nBahagian Kemasukan',
                                                            foot='Dekan Fakulti Sains\nPengarah UTMSPACE'),
    'a heading line and a building under the signer': letter(head=f'UTMSPACE\n{UTM}',
                                                             sign='Pengarah\nAras 2, Bangunan UTMSPACE'),
    'a heading line and a phone line under the signer': letter(head=f'UTMSPACE\n{UTM}',
                                                               sign='Pengarah\nTel UTMSPACE : 03-0000 0000'),
    'a heading line and a course under the signer': letter(head=f'UTMSPACE\n{UTM}',
                                                           sign='Pengarah\nKursus Persediaan UTMSPACE'),
    'a heading with more words, and the signer': letter(head=f'UTMSPACE Kuala Lumpur\n{UTM}', sign=WING_SIGN),
    'the signer, and a contact line at the top': letter(head=f'{UTM}\nPertanyaan : UTMSPACE', sign=WING_SIGN),
    'a sentence': letter(body='Kursus pendek pula dikendalikan oleh UTMSPACE dan boleh dipohon kemudian.'),
    'a contact block': letter(foot='Sebarang pertanyaan:\nUTMSPACE\nTel : 03-0000 0000'),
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


class ThePage(SimpleTestCase):
    """The veto off the whole page (`private_arm_veto`) and the genuineness call."""

    def test_the_plain_public_letter_is_genuine(self):
        self.assertFalse(private_arm_veto(letter()))
        self.assertEqual(status(letter()), 'genuine')

    def test_the_wings_own_letter_is_private(self):
        for name, text in WING.items():
            with self.subTest(name):
                self.assertTrue(wing_issues_page(text))
                self.assertTrue(_vetoed(text))
                self.assertEqual(status(text), 'not_offer_letter')

    def test_one_word_gives_the_same_call_and_reason_as_two(self):
        one, two = (signature_genuineness(letter(head=f'{w}\n{UTM}', sign=f'Pengarah\n{w}'), doc_type='offer_letter')
                    for w in ('UTMSPACE', 'UTM SPACE'))
        self.assertEqual(one, two)
        self.assertTrue(one['reason'].startswith(offer_private.IPTS_REASON_OPENINGS))

    def test_the_reviewers_28_public_letters_stay_public(self):
        self.assertEqual(len(PUBLIC), 28)
        for name, text in PUBLIC.items():
            with self.subTest(name):
                self.assertFalse(wing_issues_page(text))
                self.assertFalse(private_arm_veto(text))
                self.assertTrue(not_the_wing(text))

    def test_one_mark_alone_or_a_mark_not_the_issuers_is_public(self):
        for name, text in ONE_MARK.items():
            with self.subTest(name):
                self.assertFalse(wing_issues_page(text))
                self.assertFalse(private_arm_veto(text))
                self.assertTrue(not_the_wing(text))

    def test_a_footer_web_address_stays_public(self):
        for address in ADDRESSES_ONE_WORD:
            for at, text in (('foot', letter(foot=address)), ('head', letter(head=f'{UTM}\n{address}')),
                             ('signature', letter(sign=f'Pengarah\n{address}')),
                             ('heading line + signer address', letter(head=f'{address}\n{UTM}', sign=f'Pengarah\n{address}'))):
                with self.subTest(address=address, at=at):
                    self.assertFalse(private_arm_veto(text))
                    self.assertEqual(status(text), 'genuine')

    def test_the_two_word_form_reads_exactly_as_the_base(self):
        for text in TWO_WORD:
            with self.subTest(text[:40] + ' ... ' + text[-40:]):
                self.assertIs(_private_arm_offer(text), base_veto(text))
                self.assertIs(private_arm_veto(text), base_veto(text))
                self.assertIs(_vetoed(text), base_veto(text))
                self.assertFalse(wing_issues_page(text))
        self.assertEqual([base_veto(t) for t in TWO_WORD], [True] * 13 + [False, False, True, False, True, True, True, False])

    def test_space_science_on_the_page_still_flags_as_before(self):
        text = letter(body='Program : Bachelor of Space Science')
        self.assertTrue(private_arm_veto(text))
        self.assertEqual(status(text), 'not_offer_letter')

    def test_the_company_excuse_sees_the_wings_own_letter(self):
        """`_veto_only_by_a_company`: the wing's own letter beside a "Sdn Bhd" line is not the company's veto alone."""
        bank = 'Bayaran di Contoh Sdn Bhd'
        for kw, only in (({}, True), ({'head': f'UTMSPACE\n{UTM}', 'sign': WING_SIGN}, False),
                         ({'head': f'UTM SPACE\n{UTM}'}, False), ({'head': f'{UTM}\nwww.utmspace.edu.my'}, True),
                         ({'head': f'UTMSPACE\n{UTM}'}, True), ({'sign': WING_SIGN}, True)):
            with self.subTest(kw):
                text = letter(body=bank, **kw)
                self.assertIs(_veto_only_by_a_company(_page(_folded_lines(text)), text), only)


class TheReadLines(SimpleTestCase):
    """The read fields of a letter (`names_private_body`, `private_arm_letter`)."""

    def test_the_institution_names_the_wing_in_one_word(self):
        for line in ('UTMSPACE', 'utmspace', 'UTMSpace Kuala Lumpur', 'Universiti Teknologi Malaysia (UTMSPACE)',
                     'UTMSPACE, www.utmspace.edu.my'):
            with self.subTest(line):
                self.assertTrue(institution_names_wing(line))
                self.assertTrue(offer_private.names_private_body('Diploma Perniagaan', line, ''))

    def test_one_word_elsewhere_in_the_read_fields_is_as_before(self):
        """The lead's rule (a) names the institution only: the issuer and the programme keep the base answer."""
        for programme, issuer in (('Diploma Perniagaan', 'UTMSPACE'), ('Diploma Perniagaan UTMSPACE', 'UTM'),
                                  ('Diploma', 'Pengarah, www.utmspace.edu.my'), ('Diploma', 'UTMSPACE.')):
            with self.subTest((programme, issuer)):
                self.assertFalse(offer_private.names_private_body(programme, 'Universiti Teknologi Malaysia', issuer))

    def test_an_address_in_the_institution_names_nothing(self):
        for address in ADDRESSES_ONE_WORD:
            with self.subTest(address):
                line = f'Universiti Teknologi Malaysia, {address}'
                self.assertFalse(institution_names_wing(line))
                self.assertFalse(offer_private.names_private_body('Diploma Perniagaan', line, line))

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

    def test_an_address_in_the_issuer_line_is_not_flagged(self):
        app = self._app('wing-web')
        self._offer(app, institution='Universiti Teknologi Malaysia', issuer='UTM, www.utmspace.edu.my')
        self.assertIsNone(self._item(app))
        self.assertTrue(build_verdict(app))
