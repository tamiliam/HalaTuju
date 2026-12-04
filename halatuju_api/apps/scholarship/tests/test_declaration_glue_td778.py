"""TD-778 (OCR reading sprint 1): the near-miss gaps on a handwritten income declaration.

All names here are made up. A genuine near miss on the earner's own declaration must read 'close' (the
SHOWN word only, while ``SHOW_CLOSE`` is on); a different person must stay 'mismatch'. The gaps:

* a connector GLUED onto the given name (-AL, -SO, -DO, -AP), or misread as "ALL" (a word or glued);
* a glued AP or AL that took the given name's last letter ("KAVITHAP" for "KAVITHA A/P");
* a misread connector (ALE, AIL, NL, AIP, NP) glued on, or standing as an extra word while the IC prints no
  connector at all (the part counts then differ).

The sex of a connector is always read: a glued AP is never close to a printed A/L, and nothing glued
splits beside a name that prints no connector.
"""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship.income_engine import declaration_name
from apps.scholarship.income_engine.declaration_name import CLOSE, for_decisions, near_miss, soften

show_close_on = mock.patch.object(declaration_name, 'SHOW_CLOSE', True)

FATHER = 'KUMARAN A/L RAJAN'
MOTHER = 'KAVITHA A/P RAJAN'


def _doc(seen='declaration', doc_type='salary_slip'):
    return SimpleNamespace(doc_type=doc_type, application=object(), id=1, application_id=1,
                           vision_fields={'authenticity': {'doc_seen': seen}, 'fields': {}})


class GluedConnectorReadsCloseTests(SimpleTestCase):
    """Gap 1: a connector glued onto the given name, beside a printed connector of the same sex."""

    def test_glued_al_so_do_ap(self):
        for read, ic in (('KUMARANAL RAJAN', FATHER), ('KUMARANSO RAJAN', 'KUMARAN S/O RAJAN'),
                         ('KUMARANSO RAJAN', FATHER), ('KAVITHADO RAJAN', 'KAVITHA D/O RAJAN'),
                         ('KAVITHAAP RAJAN', MOTHER), ('DEVIAP RAJAN', 'DEVI A/P RAJAN'),
                         ('kumaranal  rajan.', 'KUMARAN A / L RAJAN')):
            self.assertTrue(near_miss(read, ic), (read, ic))

    def test_glued_with_a_misread_letter_or_two_in_a_part_that_did_not_split(self):
        self.assertTrue(near_miss('KUMARANAL RAJIM', FATHER))         # two edits in the father's part
        self.assertTrue(near_miss('KAVITHAP RAJIN', MOTHER))          # the overlap, one edit in the father's
        self.assertTrue(near_miss('KUMARANALE RAJIM', 'KUMARAN S/O RAJAN'))

    def test_owner_pin_a_real_name_ending_in_al_or_so(self):
        # Owner ruling 29 Nov 2026 (A, accept): a real name ending in AL/SO against a shorter IC name
        # plus the connector reads close, also in the overlap form (IC name plus one letter). The text
        # cannot tell it from a glued connector; close is a reviewer hint only, never ok, never money.
        self.assertTrue(near_miss('SHYAMAL RAJAN', 'SHYAM A/L RAJAN'))
        self.assertTrue(near_miss('ALFONSO RAJAN', 'ALFON S/O RAJAN'))
        self.assertTrue(near_miss('NIRMAL RAJAN', 'NIRMA A/L RAJAN'))     # the overlap form

    def test_the_glue_may_be_on_the_ic_side(self):
        self.assertTrue(near_miss(FATHER, 'KUMARANAL RAJAN'))
        self.assertTrue(near_miss('KUMARAN A/L RAJIM', 'KUMARANAL RAJAN'))

    def test_three_part_names(self):
        self.assertTrue(near_miss('KUMARANAL RAJAN MUTHU', 'KUMARAN A/L RAJAN MUTHU'))
        self.assertTrue(near_miss('KUMARAN RAVIAL RAJAN', 'KUMARAN RAVI A/L RAJAN'))


class AllReadsCloseTests(SimpleTestCase):
    """Gap 1: the A/L misread as "ALL"."""

    def test_all_as_a_word(self):
        self.assertTrue(near_miss('KUMARAN ALL RAJAN', FATHER))
        self.assertTrue(near_miss('KUMARAN ALL RAJAN', 'KUMARAN RAJAN'))
        self.assertTrue(near_miss('KUMARAN ALL RAJIM', FATHER))
        self.assertTrue(near_miss('kumaran all rajan', FATHER))

    def test_all_glued(self):
        self.assertTrue(near_miss('KUMARANALL RAJAN', FATHER))
        self.assertTrue(near_miss('KUMARANALL RAJIM', FATHER))


class GluedOverTheLastLetterTests(SimpleTestCase):
    """Gap 2: the glued connector took the given name's last letter ("KAVITHA A/P" read "KAVITHAP")."""

    def test_ap_and_al_over_the_last_letter(self):
        self.assertTrue(near_miss('KAVITHAP RAJAN', MOTHER))
        self.assertTrue(near_miss('NIRMALAP RAJAN', 'NIRMALA A/P RAJAN'))
        self.assertTrue(near_miss('KUMARAL RAJAN', 'KUMARA A/L RAJAN'))


class MisreadConnectorReadsCloseTests(SimpleTestCase):
    """Gap 3: the AI misread the connector itself (ALE, AIL, NL, AIP, NP)."""

    def test_glued_misreads_beside_the_same_sex(self):
        for read, ic in (('KUMARANALE RAJAN', FATHER), ('KUMARANAIL RAJAN', FATHER),
                         ('KUMARANNL RAJAN', FATHER), ('KUMARANALE RAJAN', 'KUMARAN S/O RAJAN'),
                         ('KAVITHAAIP RAJAN', MOTHER), ('KAVITHANP RAJAN', MOTHER),
                         ('KAVITHANP RAJAN', 'KAVITHA D/O RAJAN')):
            self.assertTrue(near_miss(read, ic), (read, ic))

    def test_an_extra_misread_word_while_the_ic_prints_no_connector(self):
        # The part counts differ (three against two): the misread word drops, with its sex.
        for word in ('ALE', 'AIL', 'NL', 'ALL'):
            self.assertTrue(near_miss(f'KUMARAN {word} RAJAN', 'KUMARAN RAJAN'), word)
            self.assertTrue(near_miss(f'KUMARAN {word} RAJIM', 'KUMARAN RAJAN'), word)
        for word in ('AIP', 'NP'):
            self.assertTrue(near_miss(f'KAVITHA {word} RAJAN', 'KAVITHA RAJAN'), word)

    def test_the_case_1048_shape(self):
        # A long given name one letter off, ALE for A/L, a five-letter father's name two letters off.
        self.assertTrue(near_miss('Muthusamyrbj Ale Raxyn', 'MUTHUSAMYRAJ A/L RAMAN'))


class GluedStaysMismatchTests(SimpleTestCase):
    """The adversarial negatives: a different person is never close."""

    def test_a_different_given_name(self):
        for read in ('SURESHAL RAJAN', 'SURESH ALL RAJAN', 'SURESHALE RAJAN', 'MOHANAL RAJAN',
                     'MUTHUAL RAJAN', 'KUMARESANAL RAJIM'):
            self.assertFalse(near_miss(read, FATHER), read)

    def test_a_l_against_a_p(self):
        for read, ic in (('KUMARANAP RAJAN', FATHER), ('KUMARANNP RAJAN', FATHER),
                         ('KUMARANAIP RAJAN', FATHER), ('KUMARANDO RAJAN', 'KUMARAN S/O RAJAN'),
                         ('KAVITHAL RAJAN', MOTHER), ('KAVITHAALE RAJAN', MOTHER),
                         ('KAVITHANL RAJAN', MOTHER), ('KAVITHASO RAJAN', 'KAVITHA D/O RAJAN'),
                         ('KAVITHA ALL RAJAN', MOTHER), ('KAVITHAALL RAJAN', MOTHER),
                         ('KUMARIAL SUBRAMANIAM', 'KUMARI A/P SUBRAMANIAM'), (MOTHER, 'KAVITHAAL RAJAN')):
            self.assertFalse(near_miss(read, ic), (read, ic))

    def test_a_sibling_sharing_the_fathers_name(self):
        # The earner is KUMARAN A/L RAJAN; his brother and sister carry the same father's name.
        for read in ('SURESHAL RAJAN', 'SURESH A/L RAJAN', 'SURESH ALE RAJAN', 'KAMALAAP RAJAN',
                     'KAMALA A/P RAJAN', 'MALARAP RAJAN'):
            self.assertFalse(near_miss(read, FATHER), read)

    def test_an_extra_real_name_part(self):
        for read in ('KUMARANAL RAJAN MUTHU', 'KUMARANAL MUTHU RAJAN', 'KUMARAN MUTHUAL RAJAN',
                     'KUMARAN ALL RAJAN MUTHU'):
            self.assertFalse(near_miss(read, FATHER), read)

    def test_a_three_letter_error(self):
        for read in ('KUMARANAL RAQYZ', 'KUMQXYZAL RAJAN', 'KUMARAN ALL RAQYZ', 'KUMARANALE RAQYZ'):
            self.assertFalse(near_miss(read, FATHER), read)

    def test_the_split_stem_gets_no_edit_allowance(self):
        # Review round 2: once a glued connector splits off, the stem must equal the IC part (after
        # folding) or be the overlap where AP/AL took the last letter; it gets no edit allowance.
        for read, ic in (('JAYPAL RAJAN', 'JAYA A/L RAJAN'),
                         ('RAJAGOPAL KARUPPAIYAH', 'RAJAGOPI A/L KARUPPAIYAH'),
                         ('RAJAGOPAL KARUPPAIYAH', 'RAJAGOPU A/L KARUPPAIYAH'),
                         ('KUMAREAL RAJAN', FATHER),
                         ('KUMARINAL RAJAN', FATHER),          # two edits in the stem (was close in round 1)
                         ('KAVITAAP RAJAN', MOTHER),           # one edit in the stem (was close in round 1)
                         ('KUMARINALE RAJAN', FATHER), ('KAVITANP RAJAN', MOTHER),
                         (FATHER, 'KUMARINAL RAJAN')):
            self.assertFalse(near_miss(read, ic), (read, ic))

    def test_a_reversed_patronymic(self):
        self.assertFalse(near_miss('RAJANAL KUMARAN', FATHER))
        self.assertFalse(near_miss('RAJAN ALL KUMARAN', FATHER))

    def test_nothing_splits_beside_a_name_with_no_printed_connector(self):
        for read in ('KUMARANAL RAJAN', 'KUMARANALE RAJAN', 'KUMARANALL RAJAN', 'KUMARIAL RAJAN'):
            self.assertFalse(near_miss(read, 'KUMARAN RAJAN'), read)
        self.assertFalse(near_miss('KAVITHAP RAJAN', 'KAVITHA RAJAN'))

    def test_only_one_split_at_the_end_of_a_part_never_the_front_or_the_last_part(self):
        for read, ic in (('KUMARAN ALRAJAN', FATHER), ('DEVI APARASAN', 'DEVI A/P ARASAN'),
                         ('KUMARAN RAJANAL', FATHER), ('KUMARANAL RAJANAL', FATHER),
                         ('KUMARANAL A/L RAJAN', FATHER), ('KUMARANAL ALE RAJAN', FATHER)):
            self.assertFalse(near_miss(read, ic), (read, ic))

    def test_bin_binti_bt_bnt_bn_never_split(self):
        for read, ic in (('KUMARANBIN RAJAN', 'KUMARAN BIN RAJAN'), ('AMINAHBINTI YUSOF', 'AMINAH BINTI YUSOF'),
                         ('AMINAHBT YUSOF', 'AMINAH BINTI YUSOF'), ('AMINAHBNT YUSOF', 'AMINAH BINTI YUSOF'),
                         ('HARIZALBN OSMAN', 'HARIZAL BIN OSMAN')):
            self.assertFalse(near_miss(read, ic), (read, ic))

    def test_a_stem_shorter_than_four_letters_never_splits(self):
        self.assertFalse(near_miss('RAVAL KUMARAN', 'RAV A/L KUMARAN'))

    def test_the_other_name_printing_both_sexes_never_splits(self):
        self.assertFalse(near_miss('KUMARANAL RAJAN MUTHU', 'KUMARAN A/L RAJAN A/P MUTHU'))

    def test_the_split_side_printing_a_connector_of_its_own_never_splits(self):
        self.assertFalse(near_miss('KUMARANAL RAJAN A/L MUTHU', 'KUMARAN A/L RAJAN A/L MUTHU'))


@show_close_on
class GluedShownWordTests(SimpleTestCase):
    """'close' is the SHOWN word only, on a declaration only; the decision value stays 'mismatch'."""

    def test_a_glued_declaration_shows_close(self):
        for read, ic in (('KUMARANAL RAJAN', FATHER), ('KAVITHAP RAJAN', MOTHER), ('KUMARAN ALL RAJAN', FATHER)):
            self.assertEqual(soften(_doc(), 'mismatch', read, ic), CLOSE, read)
            self.assertEqual(for_decisions(soften(_doc(), 'mismatch', read, ic)), 'mismatch', read)

    def test_a_typed_payslip_or_epf_with_the_same_glue_stays_mismatch(self):
        self.assertEqual(soften(_doc(seen='private'), 'mismatch', 'KUMARANAL RAJAN', FATHER), 'mismatch')
        self.assertEqual(soften(_doc(doc_type='epf'), 'mismatch', 'KUMARANAL RAJAN', FATHER), 'mismatch')

    def test_a_conflicting_sex_stays_mismatch(self):
        self.assertEqual(soften(_doc(), 'mismatch', 'KUMARANAP RAJAN', FATHER), 'mismatch')

    def test_a_match_is_never_touched(self):
        self.assertEqual(soften(_doc(), 'match', 'KUMARANAL RAJAN', FATHER), 'match')


class SwitchOffTests(SimpleTestCase):
    def test_with_the_switch_off_nothing_shows_close(self):
        self.assertFalse(declaration_name.SHOW_CLOSE)
        self.assertEqual(soften(_doc(), 'mismatch', 'KUMARANAL RAJAN', FATHER), 'mismatch')
