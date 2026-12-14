"""TD-1089: "UTMSPACE" in ONE word is UTM's private wing, exactly as "UTM SPACE" is (`genuineness/offer_wing`).

The one word counts only where a letter names its ISSUER (the heading, the title, an issuer label, the officer who
signs). A web or e-mail address folds to the same letters and says nothing; neither does a sentence or a contact
block of a public UTM letter: a wrong "private" blocks an honest student. Every letter here is invented.
"""
from django.test import SimpleTestCase, TestCase

from apps.scholarship import offer_private
from apps.scholarship.catalogue_levels import private_arm_letter
from apps.scholarship.genuineness.offer_rulings import _page, _folded_lines, _veto_only_by_a_company
from apps.scholarship.genuineness.results_doc import _private_arm_offer, signature_genuineness
from apps.scholarship.tests.test_offer_private_rule import CODE, _Base
from apps.scholarship.verdict_engine import build_verdict

UTM = 'UNIVERSITI TEKNOLOGI MALAYSIA'
TITLE = 'TAWARAN KEMASUKAN KE UNIVERSITI TEKNOLOGI MALAYSIA'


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


ISSUED = {
    'the heading': letter(head=f'UTMSPACE\n{UTM}'),
    'the heading, below the university': letter(head=f'{UTM}\nUTMSPACE'),
    'the heading, with its school': letter(head=f'{UTM}\nSekolah Pendidikan Profesional (UTMSPACE)'),
    'the heading, lower case': letter(head='utmspace\nUniversiti Teknologi Malaysia'),
    'the heading, mixed case': letter(head='UTMSpace\nUniversiti Teknologi Malaysia'),
    'the heading, after the address': letter().replace('Ruj. Kami', 'UTMSPACE Kuala Lumpur\nRuj. Kami'),
    'the title': letter(title='TAWARAN KEMASUKAN KE UTMSPACE SESI 2026/2027'),
    'the line under the title': letter(title=f'{TITLE}\nUTMSPACE KUALA LUMPUR'),
    'an issuer line': letter(body='Dikeluarkan oleh : UTMSPACE'),
    'an issuer line, mixed case': letter(body='Dikeluarkan Oleh: UTMSpace'),
    'the operating body': letter(body='Entiti Pengendali : UTMSPACE'),
    'the operating body, value on the next line': letter(body='Entiti Pengendali\n: UTMSPACE'),
    'the faculty': letter(body='Fakulti : UTMSPACE'),
    'the officer who signs': letter(sign='Pengarah\nUTMSPACE'),
    'the officer who signs, one line': letter(sign='Pengarah UTMSPACE, Universiti Teknologi Malaysia'),
    'the officer who signs, with a unit': letter(sign='Pengarah\nBahagian Akademik\nUTMSPACE'),
    'a heading and an address': letter(head=f'UTMSPACE\n{UTM}\nwww.utmspace.edu.my', foot='info@utmspace.edu.my'),
}

ADDRESSES = (
    'utmspace.edu.my', 'www.utmspace.edu.my', 'https://www.utmspace.edu.my/kemasukan', 'WWW.UTMSPACE.EDU.MY',
    'contoh@utmspace.edu.my', 'Emel : contoh@utmspace.edu.my', 'Laman web: www.utmspace', 'contoh@utmspace',
    'utmspace . edu . my', 'www . utmspace . edu . my', 'contoh @ utmspace . edu . my', 'utmspace.\nedu.my',
    'utmspace\n.edu.my', 'www.\nutmspace.edu.my', 'contoh@\nutmspace.edu.my', 'utmspace edu my', 'utmspace.edu. my',
    'portal.utmspace.edu.my', 'utmspace.com.my', 'www.utm.my/utmspace', 'facebook.com/utmspace', '@utmspace',
    'utm\nspace.edu.my', 'www.utm space.edu.my',
)

MENTIONS = {
    'a sentence': letter(body='Kursus pendek pula dikendalikan oleh UTMSPACE dan boleh dipohon kemudian.'),
    'a sentence in English': letter(body='Short courses are offered by UTMSPACE at any time of the year.'),
    'a sentence broken over lines': letter(body='Kursus pendek yang\nditawarkan oleh UTMSPACE\nboleh dipohon.'),
    'a contact block': letter(foot='Sebarang pertanyaan:\nUTMSPACE\nTel : 03-0000 0000'),
    'a contact block in the body': letter(body='Hubungi UTMSPACE di talian 03-0000 0000.'),
    'a contact block with no label': letter(foot='UTMSPACE\nTel : 03-0000 0000\nwww.utmspace.edu.my'),
    'a contact line at the top': letter(head=f'{UTM}\nPertanyaan : UTMSPACE 03-0000 0000'),
    'a copy line': letter(foot='s.k. Pengarah UTMSPACE'),
    'a partner line at the top': letter(head=f'{UTM}\nDengan kerjasama UTMSPACE'),
}


class ThePage(SimpleTestCase):
    """`_private_arm_offer` and the genuineness call, off the whole page."""

    def test_the_plain_public_letter_is_genuine(self):
        self.assertFalse(_private_arm_offer(letter()))
        self.assertEqual(status(letter()), 'genuine')

    def test_one_word_where_the_issuer_is_named_is_private(self):
        for name, text in ISSUED.items():
            with self.subTest(name):
                self.assertTrue(_private_arm_offer(text))
                self.assertEqual(status(text), 'not_offer_letter')

    def test_one_word_gives_the_same_call_and_reason_as_two(self):
        one, two = (signature_genuineness(letter(head=f'{w}\n{UTM}'), doc_type='offer_letter')
                    for w in ('UTMSPACE', 'UTM SPACE'))
        self.assertEqual(one, two)
        self.assertTrue(one['reason'].startswith(offer_private.IPTS_REASON_OPENINGS))

    def test_the_two_word_form_is_read_anywhere_as_before(self):
        for text in (letter(head=f'UTM SPACE\n{UTM}'), letter(foot='UTM SPACE'), letter(body='Kursus di UTM SPACE.'),
                     letter(foot='UTM Space\nwww.utmspace.edu.my'), letter(foot='Kampus @ UTM SPACE')):
            with self.subTest(text[-60:]):
                self.assertEqual(status(text), 'not_offer_letter')

    def test_an_address_alone_is_never_private(self):
        for address in ADDRESSES:
            for name, text in (('foot', letter(foot=address)), ('head', letter(head=f'{UTM}\n{address}')),
                               ('signature', letter(sign=f'Pendaftar\n{address}'))):
                with self.subTest(address=address, at=name):
                    self.assertFalse(_private_arm_offer(text))
                    self.assertEqual(status(text), 'genuine')

    def test_a_mention_in_a_public_letter_is_never_private(self):
        for name, text in MENTIONS.items():
            with self.subTest(name):
                self.assertFalse(_private_arm_offer(text))
                self.assertEqual(status(text), 'genuine')

    def test_the_company_excuse_sees_the_one_word_wing(self):
        """`_veto_only_by_a_company`: a wing beside a "Sdn Bhd" line means the veto is not the company's alone."""
        bank = 'Bayaran di Contoh Sdn Bhd'
        for head, only in ((UTM, True), (f'UTMSPACE\n{UTM}', False), (f'UTM SPACE\n{UTM}', False),
                           (f'{UTM}\nwww.utmspace.edu.my', True)):
            with self.subTest(head):
                text = letter(head=head, body=bank)
                self.assertIs(_veto_only_by_a_company(_page(_folded_lines(text)), text), only)


class TheReadLines(SimpleTestCase):
    """The stored institution / issuer of a read letter (`names_private_body`, `private_arm_letter`)."""

    def test_one_word_names_the_wing(self):
        for line in ('UTMSPACE', 'utmspace', 'UTMSpace Kuala Lumpur', 'Universiti Teknologi Malaysia (UTMSPACE)',
                     'UTMSPACE, www.utmspace.edu.my', 'UTM SPACE'):
            with self.subTest(line):
                self.assertTrue(offer_private.names_private_body('Diploma Perniagaan', line, ''))
                self.assertTrue(offer_private.names_private_body('Diploma Perniagaan', '', line))
                self.assertTrue(private_arm_letter('Tawaran Diploma Perniagaan', line))

    def test_the_programme_names_the_wing_but_space_alone_is_a_subject(self):
        """A public university can teach space science (lead, 15 Dec 2026)."""
        for programme, private in (('Diploma Perniagaan UTMSPACE', True), ('Diploma Perniagaan (UTM SPACE)', True),
                                   ('Bachelor of Space Engineering', False), ('Faculty of Space Science', False)):
            with self.subTest(programme):
                self.assertIs(offer_private.names_private_body(programme, 'Universiti Teknologi Malaysia', 'UTM'),
                              private)

    def test_an_address_names_nothing(self):
        for address in ADDRESSES:
            with self.subTest(address):
                line = f'Universiti Teknologi Malaysia, {address}'
                self.assertFalse(offer_private.names_private_body('Diploma Perniagaan', line, line))
                self.assertFalse(private_arm_letter('Diploma Perniagaan', line))


class TheCard(_Base, TestCase):
    def test_the_pathway_result_is_rule_not_met(self):
        for k, word in enumerate(('UTMSPACE', 'UTM SPACE')):
            with self.subTest(word):
                app = self._app(f'wing{k}')
                self._offer(app, institution='Universiti Teknologi Malaysia', issuer=word)
                self.assertEqual(self._item(app)['code'], CODE)
                self.assertEqual(self._pathway(app)['status'], 'gap')

    def test_an_address_in_the_issuer_line_is_not_flagged(self):
        app = self._app('wing-web')
        self._offer(app, institution='Universiti Teknologi Malaysia', issuer='UTM, www.utmspace.edu.my')
        self.assertIsNone(self._item(app))
        self.assertTrue(build_verdict(app))
