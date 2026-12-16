"""App 1057 (MODEL_VERSION 1.38.0): IIUM's SHORT English offer layout (Sept 2025) was refused at upload.

The #66 reading (1.26.0) opened only when IIUM's office line "Academic Management and Admission Division" was on
the page. This layout has none: it signs with a name over a bare "Director" line and closes "Thank you.
Wassalam.", and it has none of "This offer is valid for", "Registration Date" or the programme labels. So the
English reading stayed shut, the Malay UA list scored 0.0 and the letter read not_offer_letter.

1.38.0: rule 2 holds on the office OR a bare Director line AFTER the offer sentence; with no office line, rule 5
reads the signature block from that sign-off (the Director line and every closing, five lines above each), and a
page with neither office nor Director line stays shut. Review fix 1: a closing ("Wassalam") alone no longer opens
the reading; it only widens the block. The terms sentence ("This offer has to be read together with the Terms and
Conditions") is the English finality twin, counted only inside the English reading.

`IIUM_SHORT_1057` is the app's own free text-layer read (`pdf_pages.pdf_text_layer`) of the real letter, REDACTED:
every personal field (name, NRIC, matric number, address, the signatory's name, programme) is a fake value in the
#66 fixtures' style; the template sentences, labels, line order and line breaks are verbatim. The real text and
this copy score the same: genuine at 0.70 (name 3 + sentence 3 + terms sentence 1 of 10), exactly the line.
"""
from django.test import SimpleTestCase

from apps.scholarship.genuineness import assess, signature_genuineness
from apps.scholarship.genuineness import offer_signatures as sigs
from apps.scholarship.genuineness.offer_reading import _folded_lines, _page
from apps.scholarship.genuineness.offer_signatures import UA_OFFER_SIGNATURES_EN, english_ua_lists
from apps.scholarship.genuineness.results_doc import (GENUINE_MIN, MODEL_VERSION, UA_OFFER_SIGNATURES, _OFFER_LISTS,
                                                      _norm_fold_upper_alnum, score_signatures)
from apps.scholarship.tests import test_doc_signatures as fixtures
from apps.scholarship.tests import test_req66_iium_english_offer as r66

IIUM_SHORT_1057 = '\n'.join((
    'NO 1, JALAN CONTOH, TAMAN CONTOH 1A',
    '43000 BANDAR CONTOH, CONTOH ',
    'NEGERI CONTOH',
    'CONTOH',
    'Dear Encik Calon Contoh,',
    'Congratulations! We are pleased to inform you that the International Islamic University Malaysia (IIUM) has',
    'accepted and approved your application for the following programme in Semester 1, 2025/2026 :',
    'Welcome to the Garden of Knowledge and Virtue, Encik Calon Contoh. ',
    'IIUM/000/00/0/ (NRIC : 000000000000) (S) 1 September 2025',
    'ASSOC. PROF. DR. CONTOH BIN CONTOH',
    'Director',
    ' ',
    '00000',
    'CALON CONTOH (MATRIC NO : 0000000)',
    " Assalamu'alaikum wrt. wbt.",
    'We recognise your accomplishments and welcome you to join us in our journey to be part of a leading international',
    'centre of excellence in education, research and innovation.  IIUM will nurture you to become a balanced and',
    'harmonious graduate through its condusive shared learning ecosystem in realising "comprehensive excellence".  We',
    'hope that you will  accept this offer and join us.',
    'This offer has to be read together with the Terms and Conditions of the Admission Offer and Registration',
    'Guidelines attached with this letter.  We ask you to review this information carefully and take special note of any',
    'further requirements that are necessary for you to maintain offer of admission.  Please contact our office if you',
    'have any queries pertaining to the offer herein.',
    'Thank you.  Wassalam.                                        ',
    '"LEADING THE WAY"    ',
    'BACHELOR OF CONTOH STUDIES (HONOURS)',
    'KULLIYYAH OF CONTOH STUDIES (KOCS)',
    '(BC0000000)',
))

_OFFICE = 'Academic Management and Admission Division'
_TERMS = 'This offer has to be read together with the Terms and Conditions of the Admission Offer and Registration'
_SHORT_LINES = IIUM_SHORT_1057.split('\n')
_DIRECTOR_AT = _SHORT_LINES.index('Director')
_CLOSING_AT = next(i for i, ln in enumerate(_SHORT_LINES) if 'Wassalam' in ln)
_SENTENCE_AT = next(i for i, ln in enumerate(_SHORT_LINES) if 'We are pleased to inform you' in ln)


def _g(text):
    return signature_genuineness(text, doc_type='offer_letter')


def _lines(**changes):
    """The short letter with line `i` replaced (None drops it): `_lines(at={i: new})`."""
    out = []
    for i, ln in enumerate(_SHORT_LINES):
        new = changes.get('at', {}).get(i, ln)
        if new is not None:
            out.append(new)
    return '\n'.join(out)


def _opened(text):
    tn = _norm_fold_upper_alnum(text)
    return english_ua_lists(_OFFER_LISTS, tn, text) != (_OFFER_LISTS, tn)


def _sentence_line(lines):
    """The folded line the offer sentence STARTS on, as `offer_signatures._issued_by_iium` finds it."""
    at = _page(lines).find(sigs._IIUM_SUBJECT)
    if at < 0:
        return None
    return next(i for i, (pos, ln) in enumerate(sigs._starts(lines)) if pos + len(ln.strip()) > at)


def _closed(case, text):
    case.assertFalse(_opened(text))
    case.assertNotEqual(_g(text)['status'], 'genuine')


#: The 1.37.0 signature block, frozen: on a page WITH an office line after the sentence it must be unchanged.
def _block_1_37_0(lines, sentence_line):
    first = sentence_line + 1
    office = next((i for i in range(first, len(lines)) if f' {sigs._IIUM_OFFICE} ' in lines[i]), None)
    if office is None:
        return []
    closing = next((i for i in range(first, office) if any(c in lines[i] for c in sigs._CLOSINGS)), office)
    start = max(first, min(office - sigs._BEFORE_OFFICE, closing))
    return lines[start:office + sigs._AFTER_OFFICE + 1]


class TheRealShortLetterIsGenuine(SimpleTestCase):
    """MUST PASS: the redacted fresh read of app 1057's letter."""

    def test_the_layout_is_the_one_refused(self):
        tn = _norm_fold_upper_alnum(IIUM_SHORT_1057)
        self.assertNotIn(sigs._IIUM_OFFICE, tn)
        for absent in ('THIS OFFER IS VALID FOR', 'REGISTRATION DATE', 'YOURS SINCERELY', 'ACCEPTANCE FORM'):
            self.assertNotIn(absent, tn)
        self.assertLess(_SENTENCE_AT, _DIRECTOR_AT)
        self.assertLess(_DIRECTOR_AT, _CLOSING_AT)       # the text layer puts the closing BELOW the Director line

    def test_it_is_genuine_at_exactly_the_line(self):
        g = _g(IIUM_SHORT_1057)
        self.assertEqual((g['status'], g['type'], g['probability'], g['model_version']),
                         ('genuine', 'ua_offer', 0.7, MODEL_VERSION))
        self.assertEqual(g['probability'], GENUINE_MIN)
        self.assertEqual(g['present'], ['public university (UA) name', 'offer/admission line',
                                        'finality / no-change clause'])
        self.assertEqual(g['missing'], ['academic office', 'Program / Kod Program', 'registration date'])

    def test_through_assess_as_production_calls_it(self):
        self.assertEqual(assess('offer_letter', ocr_text=IIUM_SHORT_1057)['status'], 'genuine')

    def test_the_block_is_read_from_the_sign_off_and_is_never_empty(self):
        lines = _folded_lines(IIUM_SHORT_1057)
        sentence = _sentence_line(lines)
        block = sigs._signature_block(lines, sentence)
        self.assertIn(' DIRECTOR ', block)
        self.assertTrue(any(' WASSALAM ' in ln for ln in block))
        self.assertEqual(_block_1_37_0(lines, sentence), [])      # 1.37.0 read nothing here

    def test_before_1_38_0_it_was_refused(self):
        """Without the terms twin it is 6 of 10 (0.60): suspect at best — the twin is what puts it on the line."""
        r = score_signatures(IIUM_SHORT_1057.replace(_TERMS, 'This letter'), doc_type='offer_letter')
        self.assertEqual(r['probability'], 0.6)


class TheSignOffRuleStaysFailClosed(SimpleTestCase):

    def test_no_office_and_no_sign_off_stays_shut(self):
        _closed(self, _lines(at={_DIRECTOR_AT: None, _CLOSING_AT: 'Thank you.'}))

    def test_only_a_bare_director_line_is_an_anchor(self):
        for name, director in (('deputy', 'Deputy Director'), ('addressed to', 'To: Director, Admissions'),
                               ('director of', 'Director of Admissions')):
            with self.subTest(name):
                _closed(self, _lines(at={_DIRECTOR_AT: director, _CLOSING_AT: 'Thank you.'}))

    def test_director_alone_opens_it_a_closing_alone_does_not(self):
        """Review fix 1: with no office line, only a bare Director line after the sentence opens the reading."""
        self.assertTrue(_opened(_lines(at={_CLOSING_AT: 'Thank you.'})))
        _closed(self, _lines(at={_DIRECTOR_AT: 'Registrar'}))
        _closed(self, _lines(at={_DIRECTOR_AT: None}))

    def test_a_sign_off_before_the_sentence_does_not_open_it(self):
        """(d) Director and Wassalam moved ABOVE the offer sentence."""
        moved = {_SENTENCE_AT: 'Wassalam\nDirector\n' + _SHORT_LINES[_SENTENCE_AT],
                 _DIRECTOR_AT: None, _CLOSING_AT: 'Thank you.'}
        text = _lines(at=moved)
        self.assertLess(text.index('Director'), text.index('We are pleased'))
        _closed(self, text)

    def test_director_with_no_closing_and_a_private_name_under_it(self):
        """(c)"""
        for name, under in (('college', 'MERCU UNIVERSITY COLLEGE'), ('group', 'MERCU EDUCATION GROUP'),
                            ('for', 'for MERCU COLLEGE'), ('two lines down', '(BC000)\nMERCU UNIVERSITY COLLEGE')):
            with self.subTest(name):
                text = _lines(at={_DIRECTOR_AT: 'Director\n' + under, _CLOSING_AT: 'Thank you.'})
                lines = _folded_lines(text)
                at = lines.index(sigs._DIRECTOR)
                down = 2 if name == 'two lines down' else 1                # folded lines: blanks are dropped
                self.assertIn(' MERCU ', lines[at + down])
                _closed(self, text)

    def test_a_private_name_above_the_director_line(self):
        _closed(self, _lines(at={_DIRECTOR_AT: 'MERCU UNIVERSITY COLLEGE\nDirector'}))
        _closed(self, _lines(at={_DIRECTOR_AT - 1: 'Registrar, MERCU UNIVERSITY COLLEGE'}))

    def test_a_closing_with_a_private_signatory_and_no_director(self):
        for name, sign in (('under the closing', 'Thank you.  Wassalam.\nRegistrar\nMERCU UNIVERSITY COLLEGE'),
                           ('company', 'Thank you.  Wassalam.\nMERCU EDUCATION SDN BHD'),
                           ('a few lines down', 'Thank you.  Wassalam.\n"MOTTO"\nDR. CONTOH\nRegistrar\n'
                                                'MERCU UNIVERSITY COLLEGE')):
            with self.subTest(name):
                _closed(self, _lines(at={_DIRECTOR_AT: None, _CLOSING_AT: sign}))

    def test_a_private_signatory_under_the_closing_beside_a_real_director(self):
        _closed(self, _lines(at={_CLOSING_AT: _SHORT_LINES[_CLOSING_AT] + '\nfor MERCU UNIVERSITY COLLEGE'}))

    def test_the_short_letter_on_a_private_letterhead_or_partner_subject(self):
        """(b) The shared terms sentence counts for nothing on a private page."""
        for name, text in (
                ('college letterhead', 'MERCU COLLEGE\n' + r66._ADDR + IIUM_SHORT_1057),
                ('company letterhead', 'MERCU EDUCATION SDN BHD\n' + IIUM_SHORT_1057),
                ('partner subject', IIUM_SHORT_1057.replace(
                    'that the International Islamic University Malaysia (IIUM) has',
                    'that Mercu Academy, a partner of the International Islamic University Malaysia (IIUM), has')),
                ('teaching partner', IIUM_SHORT_1057.replace('Welcome to', 'Taught at Mercu College, our teaching '
                                                                           'partner campus. Welcome to'))):
            with self.subTest(name):
                _closed(self, text)

    def test_the_terms_sentence_alone_on_a_private_english_letter_scores_nothing(self):
        """(b) The twin is in the ENGLISH reading only; a private letter never reads it."""
        text = fixtures.PRIVATE_UNIV_OFFER + '\n' + _TERMS + ' attached with this letter.\nWassalam\nDirector\n'
        self.assertFalse(_opened(text))
        self.assertEqual(score_signatures(text, doc_type='offer_letter')['scores']['ua_offer']['probability'], 0.0)
        self.assertEqual(_g(text)['status'], 'not_offer_letter')

    def test_iiums_fee_paying_arms_on_the_short_layout(self):
        for name, text in (('IIUM Academy', _lines(at={_DIRECTOR_AT: 'Director\nIIUM Academy of Graduate & '
                                                                     'Professional Studies'})),
                           ('CENPACE', _lines(at={_DIRECTOR_AT: 'Director\nCentre for Professional and '
                                                                'Continuing Education (CENPACE)'})),
                           ('Sdn Bhd', IIUM_SHORT_1057 + '\nIIUM Contoh Services Sdn Bhd'),
                           ('Saluran Terbuka', IIUM_SHORT_1057.replace('Semester', 'Saluran Terbuka, Semester', 1))):
            with self.subTest(name):
                self.assertEqual(_g(text)['status'], 'not_offer_letter')

    def test_not_yet_an_offer_on_the_short_layout(self):
        for word in ('CONDITIONAL OFFER OF ADMISSION', 'PROVISIONAL OFFER OF ADMISSION', 'NOTIFICATION OF ADMISSION'):
            with self.subTest(word):
                _closed(self, _lines(at={_SENTENCE_AT - 1: word + '\n' + _SHORT_LINES[_SENTENCE_AT - 1]}))


_SENTENCE_EN = ('We are pleased to inform you that the International Islamic University Malaysia (IIUM) has\n'
                'accepted and approved your application for the following programme in Semester 1, 2025/2026 :')
_TERMS_EN = _TERMS + '\nGuidelines attached with this letter.'


class ReviewFix1PrivateSignatoriesNearTheClosing(SimpleTestCase):
    """Review fix 1 (adversarial review of 1.38.0): each of these read genuine 0.70 before the fix."""

    def test_m1_real_director_kept_for_a_college_just_above_the_closing(self):
        _closed(self, _lines(at={_CLOSING_AT: 'for MERCU UNIVERSITY COLLEGE\n' + _SHORT_LINES[_CLOSING_AT]}))

    def test_m2_real_director_kept_registrar_and_college_above_the_closing(self):
        _closed(self, _lines(at={_CLOSING_AT - 1: _SHORT_LINES[_CLOSING_AT - 1] +
                                 '\nRegistrar\nMERCU UNIVERSITY COLLEGE'}))

    def test_a1_registrar_and_college_in_the_directors_place(self):
        text = _lines(at={_DIRECTOR_AT: 'Registrar\nMERCU UNIVERSITY COLLEGE'})
        self.assertGreater(_folded_lines(text).index(' THANK YOU WASSALAM ')
                           - _folded_lines(text).index(' MERCU UNIVERSITY COLLEGE '), sigs._BEFORE_OFFICE)
        _closed(self, text)

    def test_a3_for_a_college_one_line_above_the_closing_no_director(self):
        _closed(self, _lines(at={_DIRECTOR_AT: None,
                                 _CLOSING_AT: 'for MERCU UNIVERSITY COLLEGE\n' + _SHORT_LINES[_CLOSING_AT]}))

    def test_g2_a_short_private_letter_signed_above_the_closing(self):
        _closed(self, 'Dear X,\n' + _SENTENCE_EN + '\n' + _TERMS_EN +
                '\nDR CONTOH\nPrincipal\nMERCU COLLEGE\nThank you. Wassalam.\n')

    def test_a_minimal_page_with_only_a_closing(self):
        _closed(self, 'Dear X,\n' + _SENTENCE_EN + '\n' + _TERMS_EN + '\nWassalam\n')

    def test_e1_a_decoy_closing_early_and_a_private_signatory_far_below(self):
        _closed(self, _lines(at={_SENTENCE_AT + 2: 'Wassalam ' + _SHORT_LINES[_SENTENCE_AT + 2],
                                 _DIRECTOR_AT: 'Registrar', _CLOSING_AT: 'Thank you.\nMERCU UNIVERSITY COLLEGE'}))

    def test_a_decoy_closing_early_does_not_hide_the_real_closing(self):
        """Every closing after the sentence anchors a window, not only the first one."""
        _closed(self, _lines(at={_SENTENCE_AT + 2: 'Wassalam ' + _SHORT_LINES[_SENTENCE_AT + 2],
                                 _CLOSING_AT: 'for MERCU UNIVERSITY COLLEGE\n' + _SHORT_LINES[_CLOSING_AT]}))

    def test_the_closing_window_reads_five_lines_above_never_above_the_sentence(self):
        lines = _folded_lines(IIUM_SHORT_1057)
        sentence = _sentence_line(lines)
        closing = next(i for i, ln in enumerate(lines) if ' WASSALAM ' in ln)
        block = sigs._signature_block(lines, sentence)
        for i in range(closing - sigs._BEFORE_OFFICE, closing + 1):
            self.assertIn(lines[i], block)
        self.assertEqual(sigs._signoff_block(lines, sentence + 1)[0], lines[sentence + 1])
        self.assertNotIn(lines[sentence], sigs._signoff_block(lines, sentence + 1))

    def test_h1_office_only_on_the_letterhead_and_a_private_signatory_under_the_closing(self):
        """Kept from 1.38.0: with the office on the page, a closing still anchors the block (1.37.0 read none)."""
        _closed(self, _OFFICE + '\nDear X,\n' + _SENTENCE_EN + '\n' + _TERMS_EN +
                '\nWassalam\nRegistrar\nMERCU UNIVERSITY COLLEGE\n')


class The66PagesWithTheOfficeStripped(SimpleTestCase):
    """(a) Every #66 attack and non-offer, with the office line taken out, stays not genuine."""

    def test_every_attack_and_non_offer_stays_not_genuine(self):
        for name, text in {**{f'attack {k}': v for k, v in r66.ATTACKS.items()},
                           **{f'non-offer {k}': v for k, v in r66.NON_OFFERS.items()}}.items():
            stripped = text.replace(_OFFICE, '')
            with self.subTest(name):
                self.assertNotIn(sigs._IIUM_OFFICE, _norm_fold_upper_alnum(stripped))
                _closed(self, stripped)

    def test_the_private_arms_with_the_office_stripped(self):
        for name, text in (('IIUM Academy', r66.IIUM_ACADEMY), ('CENPACE', r66.IIUM_CENPACE),
                           ('Sdn Bhd', r66.IIUM_SDN_BHD), ('Saluran Terbuka', r66.IIUM_SATU)):
            with self.subTest(name):
                self.assertEqual(_g(text.replace(_OFFICE, ''))['status'], 'not_offer_letter')


class The66TemplateScoresAsBefore(SimpleTestCase):
    """(e) A page with the office line after the sentence is read exactly as under 1.37.0."""

    def test_the_66_genuine_pages_score_as_before(self):
        for name, text, p in (('offer', r66.IIUM_OFFER, 0.9), ('text letterhead', r66.IIUM_TEXT_LETTERHEAD, 0.9),
                              ('wassalam', r66.IIUM_WASSALAM, 0.9)):
            with self.subTest(name):
                g = _g(text)
                self.assertEqual((g['status'], g['type'], g['probability']), ('genuine', 'ua_offer', p))
                self.assertEqual(g['missing'], ['Program / Kod Program'])

    def test_the_signature_block_is_the_1_37_0_block(self):
        texts = {'offer': r66.IIUM_OFFER, 'letterhead': r66.IIUM_TEXT_LETTERHEAD, 'wassalam': r66.IIUM_WASSALAM,
                 **{f'attack {k}': v for k, v in r66.ATTACKS.items()}}
        checked = 0
        for name, text in texts.items():
            lines = _folded_lines(text)
            sentence = _sentence_line(lines)
            if sentence is None or not _block_1_37_0(lines, sentence):
                continue
            checked += 1
            with self.subTest(name):
                self.assertEqual(sigs._signature_block(lines, sentence), _block_1_37_0(lines, sentence))
        self.assertGreaterEqual(checked, 15)

    def test_every_66_page_reads_as_under_1_37_0(self):
        """Every #66 page keeps its call: the genuine ones genuine, every attack and non-offer shut."""
        for name, text in {**{f'attack {k}': v for k, v in r66.ATTACKS.items()},
                           **{f'non-offer {k}': v for k, v in r66.NON_OFFERS.items()}}.items():
            with self.subTest(name):
                self.assertFalse(_opened(text))
                self.assertEqual(_g(text)['status'], 'not_offer_letter')

    def test_the_twin_is_english_only_and_the_rows_are_unchanged(self):
        twin = 'THIS OFFER HAS TO BE READ TOGETHER WITH THE TERMS AND CONDITIONS'
        self.assertEqual(UA_OFFER_SIGNATURES, r66._UA_1_25_0)
        self.assertFalse(any(twin in pats for _l, pats, _w, _k in UA_OFFER_SIGNATURES))
        row = dict((lb, pats) for lb, pats, _w, _k in UA_OFFER_SIGNATURES_EN)['finality / no-change clause']
        self.assertEqual(row[-2:], ['THIS OFFER IS VALID FOR', twin])
        self.assertEqual([(lb, w, k) for lb, _p, w, k in UA_OFFER_SIGNATURES_EN],
                         [(lb, w, k) for lb, _p, w, k in UA_OFFER_SIGNATURES])

    def test_the_model_version(self):
        # #1057 shipped as 1.38.0; the semester method took 1.39.0 after it (judge.py only, no offer rule change).
        self.assertEqual(MODEL_VERSION, '1.42.0')   # slip IC (1.41.0: UTMSPACE one word)
