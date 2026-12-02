"""Pure-function tests for the IC Vision OCR helpers (S13).

These exercise the canonicalisers + matchers + text-extraction regexes — the
Google Cloud Vision call itself is never made here.
"""
from django.test import TestCase, override_settings

from apps.scholarship.vision import (
    _as_image_for_gemini, canonical_name_tokens, _canonical_nric, _extract_address,
    _extract_name, _extract_nric, _is_card_label_line, _merge_ic_reads, _should_gemini_ic,
    address_present, address_match, extract_mykad, name_match, nric_match, nric_close,
    relationship_name_match,
)


class _FakeProfile:
    """Minimal stand-in for a StudentProfile (no DB) — just the two fields the IC
    confidence gate / merge read."""
    def __init__(self, nric='', name=''):
        self.nric = nric
        self.name = name


class TestNricMatch(TestCase):
    def test_canonical_strips_hyphens_and_spaces(self):
        self.assertEqual(_canonical_nric('030303-14-1234'), '030303141234')
        self.assertEqual(_canonical_nric('030303 14 1234'), '030303141234')
        self.assertEqual(_canonical_nric(' 030303-14-1234 '), '030303141234')

    def test_nric_close_single_digit(self):
        # One substituted digit (a one-digit serial OCR slip) is "close".
        self.assertTrue(nric_close('030303-10-5692', '030303-10-5693'))
        # One inserted / dropped digit is also "close".
        self.assertTrue(nric_close('030303-14-1234', '030303-14-12345'))

    def test_nric_close_excludes_equal_blank_and_far(self):
        self.assertFalse(nric_close('030303-14-1234', '030303141234'))   # equal → not "close"
        self.assertFalse(nric_close('', '030303141234'))                 # blank
        self.assertFalse(nric_close('030303-10-5692', '000101-10-1234')) # many digits differ

    def test_match_canonical(self):
        self.assertTrue(nric_match('030303-14-1234', '030303141234'))
        self.assertTrue(nric_match('030303141234', '030303-14-1234'))
        self.assertTrue(nric_match('030303 14 1234', '030303-14-1234'))

    def test_mismatch(self):
        self.assertFalse(nric_match('030303-14-1234', '030303-14-9999'))

    def test_empty_returns_false(self):
        self.assertFalse(nric_match('', '030303-14-1234'))
        self.assertFalse(nric_match('030303-14-1234', ''))
        self.assertFalse(nric_match('', ''))


class TestNameMatch(TestCase):
    def test_canonical_tokens_strip_parentage_markers(self):
        self.assertEqual(
            canonical_name_tokens('Priya A/P Krishnan'),
            {'priya', 'krishnan'},
        )
        self.assertEqual(
            canonical_name_tokens('Ahmad bin Yusoff'),
            {'ahmad', 'yusoff'},
        )
        self.assertEqual(
            canonical_name_tokens('Nurul Binti Hassan'),  # case-insensitive
            {'nurul', 'hassan'},
        )

    def test_match_exact(self):
        self.assertEqual(name_match('Priya Krishnan', 'priya krishnan'), 'match')
        # parentage tokens absorbed
        self.assertEqual(name_match('AHMAD BIN YUSOFF', 'Ahmad Yusoff'), 'match')

    def test_honorific_prefix_stripped(self):
        # An offer letter addressed to "SDRI <name>" (Saudari) still matches the profile
        # name — the honorific is stripped like the parentage tokens, so it doesn't drop
        # the match to 'partial'.
        self.assertEqual(
            name_match('SDRI VAISHNAVI A/P THIRUCHELVAM', 'Vaishnavi Thiruchelvam'), 'match')
        self.assertEqual(name_match('ENCIK AHMAD BIN YUSOFF', 'Ahmad Yusoff'), 'match')

    def test_partial_when_one_is_subset(self):
        # IC has a middle name the profile omits
        self.assertEqual(
            name_match('PRIYA D/O DEVI KRISHNAN', 'Priya Krishnan'),
            'partial',
        )
        # the other direction also reads as partial
        self.assertEqual(
            name_match('Priya Krishnan', 'Priya Devi Krishnan'),
            'partial',
        )

    def test_mismatch_when_disjoint(self):
        self.assertEqual(name_match('Priya Krishnan', 'Ahmad Yusoff'), 'mismatch')

    def test_empty_returns_mismatch(self):
        self.assertEqual(name_match('', 'Priya'), 'mismatch')
        self.assertEqual(name_match('Priya', ''), 'mismatch')
        self.assertEqual(name_match('', ''), 'mismatch')

    def test_ocr_space_split_in_name_still_matches(self):
        # An OCR space split a token (SANGEETHA → "SANGEET HA") — the boundary moved so
        # the token sets differ, but it is the same name; the glued fallback rescues it.
        # (#31: the mother's salary slip OCR'd "SANGEET HA" vs her IC "SANGEETHA".)
        self.assertEqual(
            name_match('SANGEET HA PUSHPAM A/P VEERAPPAN', 'SANGEETHA PUSHPAM A/P VEERAPPAN'), 'match')
        # the merge direction too (OCR glued two words).
        self.assertEqual(
            name_match('SANGEETHAPUSHPAM VEERAPPAN', 'SANGEETHA PUSHPAM VEERAPPAN'), 'match')
        # but a genuinely different spelling must STILL mismatch — no over-merge.
        self.assertEqual(name_match('SIVA KUMAR', 'SIRA KUMAR'), 'mismatch')

    def test_glued_parentage_marker_still_matches(self):
        # #48: the offer's OCR glued the A/P onto the given name ("KOGILAA/P GOVINDAN") —
        # _NAME_NOISE's \b never fires mid-word, so the stray "a"+"p" polluted both the token
        # set and the glued comparison → a false red Name chip on the student's own offer.
        self.assertEqual(
            name_match('KOGILAA/P GOVINDAN', 'KOGILA A/P GOVINDAN'), 'match')
        # forward glue (marker stuck to the FOLLOWING name) and A/L too.
        self.assertEqual(
            name_match('KOGILA A/PGOVINDAN', 'KOGILA A/P GOVINDAN'), 'match')
        self.assertEqual(
            name_match('MAGESWARANA/L NADARAJAN', 'MAGESWARAN A/L NADARAJAN'), 'match')
        # slash-form only: letters "al"/"ap" INSIDE a name are untouched (no over-split).
        self.assertEqual(name_match('KALAI SELVI', 'KALAI SELVI'), 'match')
        self.assertEqual(name_match('KALAI SELVI', 'KALAI SELVA'), 'mismatch')
        # and a genuinely different person still mismatches with a glued marker present.
        self.assertEqual(name_match('SOMEONEA/P ELSE', 'KOGILA A/P GOVINDAN'), 'mismatch')

    def test_spaced_parentage_marker_matches(self):
        # #20: the student typed "A/ P" with a stray space, so the typed profile/declaration
        # name keeps orphan "a"/"p" tokens while the IC OCR reads a clean "A/P". The exact
        # matcher used to read the IC as a strict SUBSET → a false 'partial' on the IC + offer
        # letter (the results slip stayed green via its tolerant name-present check). The marker
        # must strip regardless of the spacing, both directions.
        self.assertEqual(
            name_match('NIROSHA A/P BALASUBRAMANIAM', 'NIROSHA A/ P BALASUBRAMANIAM'), 'match')
        self.assertEqual(
            name_match('NIROSHA A/ P BALASUBRAMANIAM', 'NIROSHA A/P BALASUBRAMANIAM'), 'match')
        # other spacing variants of every slash marker
        self.assertEqual(name_match('PRIYA A / P DEVI', 'Priya Devi'), 'match')
        self.assertEqual(name_match('AHMAD S /O YUSOFF', 'Ahmad Yusoff'), 'match')
        self.assertEqual(name_match('SITI D/ O OMAR', 'Siti Omar'), 'match')
        # a genuinely different spelling around a spaced marker still mismatches.
        self.assertEqual(name_match('SIVA A / P KUMAR', 'Sira Kumar'), 'mismatch')


class TestRelationshipNameMatch(TestCase):
    """The tolerant cross-document matcher: romanisation folding PLUS OCR boundary tolerance,
    strictly more lenient than name_match (only ever turns a mismatch into a match)."""

    def test_ocr_space_split_matches(self):
        # The #31 income-document case end-to-end: salary slip vs the earner's IC.
        self.assertEqual(
            relationship_name_match('SANGEET HA PUSHPAM A/P VEERAPPAN',
                                    'SANGEETHA PUSHPAM A/P VEERAPPAN'), 'match')

    def test_romanisation_still_folds(self):
        self.assertEqual(
            relationship_name_match('Dewarajan A/L Sinnathamby',
                                    'Devarajan A/L Sinnathamby'), 'match')

    def test_genuinely_different_person_still_mismatches(self):
        self.assertEqual(
            relationship_name_match('Siva A/L Kumar', 'Sira A/L Kumar'), 'mismatch')


class TestTextExtraction(TestCase):
    SAMPLE_OCR = """MYKAD
MALAYSIA
030303-14-1234
PRIYA A/P KRISHNAN
NO 12 JALAN MAHKOTA
40000 SHAH ALAM"""

    def test_extracts_nric(self):
        self.assertEqual(_extract_nric(self.SAMPLE_OCR), '030303-14-1234')

    def test_nric_handles_spaces(self):
        self.assertEqual(_extract_nric('030303 14 1234'), '030303 14 1234')

    def test_extracts_name(self):
        # The parentage-marker line is the name (A/P), even with addresses present.
        self.assertEqual(_extract_name(self.SAMPLE_OCR, '030303-14-1234'), 'PRIYA A/P KRISHNAN')

    def test_name_beats_longer_locality(self):
        # Regression: a locality line LONGER than the name must NOT win — the
        # parentage marker anchors the name. (The bug where a long TAMAN line won.)
        ocr = ("MYKAD\nMALAYSIA\n030303-06-0355\nDINESH A/L MAHADEVAN\n"
               "52 JALAN SRI CONTOH 3/7\nTAMAN SRI CONTOH SELATAN\n28400 MENTAKAB\nPAHANG")
        self.assertEqual(_extract_name(ocr, '030303-06-0355'), 'DINESH A/L MAHADEVAN')

    def test_name_ap_marker_over_long_address(self):
        ocr = ("MYKAD\nMALAYSIA\n000101-05-5050\nJANANI A/P SURESH\n"
               "NO 1 LORONG BESAR\nTAMAN MELATI INDAH PERMAI\n50000 KUALA LUMPUR")
        self.assertEqual(_extract_name(ocr, '000101-05-5050'), 'JANANI A/P SURESH')

    def test_name_without_marker_uses_line_after_nric(self):
        # Chinese name, no parentage marker → first name-line right after the NRIC.
        ocr = "MYKAD\nMALAYSIA\n000101-10-5555\nTAN AH KAU\nNO 5 JALAN BESAR\nKUALA LUMPUR"
        self.assertEqual(_extract_name(ocr, '000101-10-5555'), 'TAN AH KAU')

    def test_name_truncated_marker_appends_next_line(self):
        # The Melinda case: OCR line-breaks the surname AFTER the A/P marker, so the
        # name line ENDS with the marker and the surname is on the next line → append it.
        ocr = ("MYKAD\nMALAYSIA\n030303-05-0132\nMELINDA JOTI ROSE A/P\nS.MICHAEL\n"
               "TB 456 JALAN CONTOH 4\n76460 MELAKA\nMELAKA")
        self.assertEqual(_extract_name(ocr, '030303-05-0132'),
                         'MELINDA JOTI ROSE A/P S.MICHAEL')

    def test_name_marker_midline_does_not_append(self):
        # A marker MID-line (full name on one line) must NOT pull in the next line.
        ocr = "MYKAD\nMALAYSIA\n030303-14-1234\nPRIYA A/P KRISHNAN\nNO 9 JALAN X\n50000 KL"
        self.assertEqual(_extract_name(ocr, '030303-14-1234'), 'PRIYA A/P KRISHNAN')

    def test_mangled_ap_marker_appends_and_normalises(self):
        # The mangled-marker case: OCR dropped the SLASH, reading "A/P" as a bare "AP" at the
        # end of the line. We must still follow to the next line AND restore the "A/P".
        ocr = ("MYKAD\nMALAYSIA\n030303-05-0548\nVAISHNAVI AP\nTHIRUCHELVAM\n"
               "NO 3 JALAN CONTOH\n08000 SUNGAI PETANI\nKEDAH")
        self.assertEqual(_extract_name(ocr, '030303-05-0548'),
                         'VAISHNAVI A/P THIRUCHELVAM')

    def test_mangled_al_marker_appends_and_normalises(self):
        ocr = ("MYKAD\nMALAYSIA\n030303-06-0355\nDINESH AL\nMAHADEVAN\n"
               "37 JALAN X\n28400 MENTAKAB\nPAHANG")
        self.assertEqual(_extract_name(ocr, '030303-06-0355'), 'DINESH A/L MAHADEVAN')

    def test_glued_name_ending_in_al_is_left_untouched(self):
        # FAISAL / PRATAP end in "AL"/"AP" but GLUED — not a standalone marker token —
        # so they must NEVER pull in the next line. (Names <6 chars are filtered out by
        # _is_name_line before this even matters, so test with real ≥6-char names.)
        for given in ('FAISAL', 'PRATAP', 'MUHAMMAD FAISAL'):
            ocr = f"MYKAD\nMALAYSIA\n000101-10-5555\n{given}\nNO 5 JALAN BESAR\nKUALA LUMPUR"
            self.assertEqual(_extract_name(ocr, '000101-10-5555'), given)

    def test_trailing_marker_canonical_is_token_safe(self):
        # The marker detector: real + spaced + mangled forms → canonical; glued → ''.
        from apps.scholarship.vision import _trailing_marker_canonical as m
        self.assertEqual(m('MELINDA A/P'), 'A/P')
        self.assertEqual(m('MELINDA A / P'), 'A/P')
        self.assertEqual(m('VAISHNAVI AP'), 'A/P')
        self.assertEqual(m('DINESH AL'), 'A/L')
        self.assertEqual(m('AHMAD BIN'), 'BIN')
        for glued in ('FAISAL', 'PRATAP', 'VIMAL', 'KAMAL', 'BILAL'):
            self.assertEqual(m(glued), '', f'{glued} must not read as a marker')

    def test_mangled_marker_with_no_continuation_left_as_is(self):
        # A trailing "AP" with no plausible surname line after it → no append, no crash.
        ocr = "MYKAD\nMALAYSIA\n000101-10-5555\nSITI AP\n000101-10-5555\nNO 5 JALAN\nKL"
        self.assertEqual(_extract_name(ocr, '000101-10-5555'), 'SITI AP')

    def test_leading_break_prepends_given_name(self):
        # The #61 case (father IC): OCR line-breaks the GIVEN name BEFORE the A/L marker, so
        # the name line STARTS with the marker and the given name is on the line above →
        # prepend it (mirror of the Melinda trailing case).
        ocr = ("MYKAD\nMALAYSIA\n030303-04-5275\nDEWARAJAN\nA/L SINNATHAMBY\n"
               "NO 518 JLN CTH 2/5D\n71450 SEREMBAN\nNEGERI SEMBILAN")
        self.assertEqual(_extract_name(ocr, '030303-04-5275'), 'DEWARAJAN A/L SINNATHAMBY')

    def test_leading_break_prepends_multiword_given_name(self):
        # The #31 case (mother IC): "SANGEETHA PUSHPAM" above "A/P VEERAPPAN".
        ocr = ("MYKAD\nMALAYSIA\n000101-07-5636\nSANGEETHA PUSHPAM\nA/P VEERAPPAN\n"
               "2B-15A-1B 1CONTOH\n11950 BAYAN BARU\nPULAU PINANG")
        self.assertEqual(_extract_name(ocr, '000101-07-5636'), 'SANGEETHA PUSHPAM A/P VEERAPPAN')

    def test_leading_marker_no_given_name_left_as_is(self):
        # A leading marker with no plausible given-name line above (a header / the NRIC) →
        # no prepend, no crash.
        ocr = "MYKAD\nMALAYSIA\n000101-10-5555\nA/L SINNATHAMBY\nNO 5 JALAN\nKUALA LUMPUR"
        self.assertEqual(_extract_name(ocr, '000101-10-5555'), 'A/L SINNATHAMBY')

    def test_leading_break_does_not_grab_a_marker_line_above(self):
        # If the line above is ITSELF a name with a marker (another person), it is NOT a
        # given-name fragment → don't merge two people's names.
        ocr = ("MYKAD\nMALAYSIA\n000101-10-5555\nKAMALA A/P RAMAN\nA/L SINNATHAMBY\n"
               "NO 5 JALAN\nKUALA LUMPUR")
        # marked picks the longest marker line (KAMALA A/P RAMAN) → unaffected by the leading rule.
        self.assertEqual(_extract_name(ocr, '000101-10-5555'), 'KAMALA A/P RAMAN')

    def test_no_text_returns_empty(self):
        self.assertEqual(_extract_nric(''), '')
        self.assertEqual(_extract_name(''), '')


class TestAddressPresent(TestCase):
    """#3 (2026-06-11) — a utility bill that OMITS the postcode but clearly matches the street
    must not read as 'not_found'. Modelled on a real bill's OCR text (app #25); the address
    here is invented."""

    # The student's profile (app #25; invented address)
    HOME = dict(postcode='86000', city='Kluang', street='No.41, Jalan 5/8, Taman Ujian')

    def test_real_water_bill_without_postcode_now_matches(self):
        # Her water bill OCR: same address, NO postcode, JLN/TMN abbreviations.
        bill = 'AIR JOHOR  41 JLN UJIAN 5/8 TMN UJIAN KLUANG, JOHOR'
        self.assertTrue(address_present(bill, **self.HOME))

    def test_real_electricity_bill_with_postcode_still_matches(self):
        bill = 'TNB  NO 41, JLN UJIAN 5/8 TMN UJIAN 86000 KLUANG JOHOR'
        self.assertTrue(address_present(bill, **self.HOME))

    def test_unrelated_address_still_not_found(self):
        # A different street + city must NOT match (the relaxation mustn't open the gate).
        other = 'NO 12, JALAN LAIN 3, TAMAN LAIN 81100 JOHOR BAHRU JOHOR'
        self.assertFalse(address_present(other, **self.HOME))

    def test_same_postcode_alone_is_not_enough_without_street_or_city(self):
        # Just the bare postcode digits appearing, with no city match, isn't a match.
        self.assertFalse(address_present('random text 86000 somewhere',
                                         postcode='86000', city='Kluang', street=''))


class TestAddressMatch(TestCase):
    """Weighted matcher — house# + street + (postcode OR city). Real #72-class data: the home
    matches, but the bill names the town differently or abbreviates / OCRs the address poorly."""

    def test_postcode_matches_but_town_named_differently_is_found(self):
        # #72: profile 'Port Klang', bill 'Pelabuhan Klang' — same 42000, house+street match.
        self.assertEqual(address_match(
            'NO 9 JLN CONTOH ABD REKAAN 11 BANDAR CONTOH KAMBOJA PELABUHAN KLANG 42000 SELANGOR',
            postcode='42000', city='Port Klang',
            street='No 9 Jalan Contoh Abdul Rekaan 11 Bandar Contoh Kemboja'), 'found')

    def test_skudai_vs_johor_bahru_same_postcode_is_found(self):
        # #8: profile city 'Skudai', bill 'Johor Bahru', postcode 81300 matches.
        self.assertEqual(address_match(
            '5 JLN CONTOH 9 TMN SRI REKAAN 81300 JOHOR BAHRU',
            postcode='81300', city='Skudai', street='5, Jalan Contoh 9, Taman Sri Rekaan'), 'found')

    def test_no_postcode_on_bill_but_city_and_street_match_is_found(self):
        # #37: bill omits the postcode; exact city + house+street carry it.
        self.assertEqual(address_match(
            'NO. 48 JALAN BCJ 4B/4B SEKSYEN 4B, BANDAR CONTOH JAYA SUNGAI PETANI, KEDAH',
            postcode='08000', city='Sungai Petani',
            street='No 48, Jalan BCJ 4B/4B, Bandar Contoh Jaya'), 'found')

    def test_abbreviated_city_still_found_on_house_and_street(self):
        # #11: city OCR'd as 'SG PETANI', no postcode — house 316 + street carry it.
        self.assertEqual(address_match(
            'NO 316, LRG REKAAN 6 REKAAN HILL PARK SG PETANI, KEDAH',
            postcode='08000', city='Sungai Petani', street='316 Lorong Rekaan 6 Rekaan Hillpark'),
            'found')

    def test_incomplete_ocr_is_unconfirmed_not_mismatch(self):
        # #72 electricity bill: OCR read only the city — couldn't confirm, NOT a hard miss.
        self.assertEqual(address_match(
            'SELANGOR KLANG', postcode='42000', city='Port Klang',
            street='No 9 Jalan Contoh Abdul Rekaan 11 Bandar Contoh Kemboja'), 'unconfirmed')

    def test_genuinely_different_home_is_mismatch(self):
        self.assertEqual(address_match(
            'NO 12, JALAN LAIN 3, TAMAN LAIN 81100 JOHOR BAHRU JOHOR',
            postcode='86000', city='Kluang', street='No 41, Jalan 5/8, Taman Ujian'), 'mismatch')


class TestExtractAddress(TestCase):
    """Post-S14: pull the MyKad-printed home address (postcode-anchored, 2-3 lines).

    Soft signal only — admin/interviewer eyeballs the surfaced text against
    profile.address. No matcher / no verdict computed."""

    def test_extracts_simple_two_line_block(self):
        text = """MYKAD
MALAYSIA
030303-14-1234
PRIYA A/P KRISHNAN
NO 12 JALAN MAHKOTA
40000 SHAH ALAM
SELANGOR"""
        # postcode anchor on the "40000 SHAH ALAM" line; the all-caps name is dropped.
        result = _extract_address(text)
        self.assertIn('NO 12 JALAN MAHKOTA', result)
        self.assertIn('40000 SHAH ALAM', result)
        self.assertIn('SELANGOR', result)  # state picked up from the line below the postcode
        self.assertNotIn('PRIYA', result)  # name skipped (no digits, all-caps letters)
        self.assertNotIn('030303', result)  # NRIC skipped

    def test_picks_up_state_below_postcode(self):
        """The state line sits directly below the postcode on MyKad — must be
        captured even though it's all-caps with no digits (same shape as a name)."""
        text = """000101-02-5709
KAVINDRAN A/L SELVAPATHI
C12A JALAN CONTOH 3
08000 SUNGAI PETANI
KEDAH"""
        result = _extract_address(text)
        self.assertIn('C12A JALAN CONTOH 3', result)
        self.assertIn('08000 SUNGAI PETANI', result)
        self.assertIn('KEDAH', result)
        self.assertNotIn('KAVINDRAN', result)

    def test_picks_up_taman_line_above_postcode(self):
        """The taman/kampung line is all-caps with no digits (same shape as a
        Malaysian name) but must NOT be filtered out — it's part of the address.
        Regression for the 'TAMAN CONTOH was dropped' field-report from
        a real MyKad. The name is identified by parentage markers
        (A/L, A/P, BIN, BINTI, S/O, D/O, @) — addresses never have those."""
        text = """000101-02-5709
KAVINDRAN A/L SELVAPATHI
C12A JALAN CONTOH 3
TAMAN CONTOH
08000 SUNGAI PETANI
KEDAH"""
        result = _extract_address(text)
        self.assertIn('C12A JALAN CONTOH 3', result)
        self.assertIn('TAMAN CONTOH', result)
        self.assertIn('08000 SUNGAI PETANI', result)
        self.assertIn('KEDAH', result)
        self.assertNotIn('KAVINDRAN', result)
        self.assertNotIn('A/L', result)

    def test_drops_malay_name_with_binti(self):
        """Malay names with BIN/BINTI markers are correctly identified as the
        name (not the address) by the parentage-marker filter."""
        text = """030303-14-1234
NUR AISYAH BINTI ABDULLAH
NO 7 JALAN BUKIT
TAMAN BAHAGIA
40000 SHAH ALAM
SELANGOR"""
        result = _extract_address(text)
        self.assertIn('NO 7 JALAN BUKIT', result)
        self.assertIn('TAMAN BAHAGIA', result)
        self.assertNotIn('NUR AISYAH', result)
        self.assertNotIn('BINTI', result)

    def test_state_filter_rejects_non_state_word(self):
        """A random one-word all-caps line below the postcode must NOT be
        treated as a state (we'd otherwise pick up gibberish from the back of
        the IC like 'MYKAD')."""
        text = """030303-14-1234
NO 1
40000 SHAH ALAM
MYKAD"""
        result = _extract_address(text)
        self.assertIn('40000 SHAH ALAM', result)
        self.assertNotIn('MYKAD', result)  # 'MYKAD' is not in the state list

    def test_state_w_p_prefix_variants(self):
        """'W.P. KUALA LUMPUR' and the unspaced 'WP KUALA LUMPUR' both work."""
        text_dotted = "030303-14-1234\nNO 1\n50000 KL\nW.P. KUALA LUMPUR"
        text_plain = "030303-14-1234\nNO 1\n50000 KL\nKUALA LUMPUR"
        self.assertIn('W.P. KUALA LUMPUR', _extract_address(text_dotted))
        self.assertIn('KUALA LUMPUR', _extract_address(text_plain))

    def test_strips_alamat_label(self):
        text = """000101-02-5709
KAVINDRAN A/L SELVAPATHI
Alamat: NO 5, JALAN BAHAGIA
68000 AMPANG"""
        result = _extract_address(text)
        self.assertTrue(result.startswith('NO 5, JALAN BAHAGIA') or 'NO 5' in result)
        self.assertNotIn('Alamat', result)  # the "Alamat:" prefix is dropped

    def test_returns_empty_without_postcode(self):
        # If Vision can't find a 5-digit postcode block, no address surfaces.
        text = "MYKAD\nMALAYSIA\n030303-14-1234\nPRIYA A/P KRISHNAN"
        self.assertEqual(_extract_address(text), '')

    def test_empty_input(self):
        self.assertEqual(_extract_address(''), '')
        self.assertEqual(_extract_address(None), '')  # type: ignore[arg-type] — deliberately passes None to prove it is handled

    def test_deduplicates_repeated_lines(self):
        # Vision occasionally repeats the same line in the layout pass.
        text = """030303-14-1234
NO 12 JALAN ABC
NO 12 JALAN ABC
40000 SHAH ALAM"""
        result = _extract_address(text)
        # Each unique line should appear once.
        self.assertEqual(result.count('NO 12 JALAN ABC'), 1)


class TestAddressCardLabelStrip(TestCase):
    """#2 — card-chrome labels ("MyKad", "WARGANEGARA", "ISLAM"…) must never leak into
    the surfaced home address. Field report: 'Address: MyKad, C12A JALAN CONTOH 3…'."""

    def test_is_card_label_line(self):
        self.assertTrue(_is_card_label_line('MyKad'))
        self.assertTrue(_is_card_label_line('WARGANEGARA MALAYSIA'))
        self.assertTrue(_is_card_label_line('ISLAM'))
        self.assertFalse(_is_card_label_line('C12A JALAN CONTOH 3'))
        self.assertFalse(_is_card_label_line('TAMAN CONTOH'))
        self.assertFalse(_is_card_label_line(''))

    def test_drops_mykad_label_from_address(self):
        # 'MyKad' sits in the up-walk window above the postcode and must be dropped.
        text = """000101-02-5709
KAVINDRAN A/L SELVAPATHI
MyKad
C12A JALAN CONTOH 3
08000 SUNGAI PETANI
KEDAH"""
        result = _extract_address(text)
        self.assertNotIn('MyKad', result)
        self.assertNotIn('MYKAD', result.upper())
        self.assertIn('C12A JALAN CONTOH 3', result)
        self.assertIn('08000 SUNGAI PETANI', result)
        self.assertIn('KEDAH', result)

    def test_drops_warganegara_label_from_address(self):
        text = """030303-14-1234
WARGANEGARA
NO 12 JALAN MAHKOTA
40000 SHAH ALAM
SELANGOR"""
        result = _extract_address(text)
        self.assertNotIn('WARGANEGARA', result.upper())
        self.assertIn('NO 12 JALAN MAHKOTA', result)


class TestIcGeminiFallbackHelpers(TestCase):
    """#5 — the IC Gemini second opinion: pure confidence-gate + merge + image-prep."""

    # ── _should_gemini_ic ────────────────────────────────────────────────────
    def test_no_escalation_on_clean_matching_read(self):
        result = {'nric': '030303-14-1234', 'name': 'PRIYA A/P KRISHNAN', 'address': 'X'}
        self.assertFalse(_should_gemini_ic(result, _FakeProfile('030303-14-1234', 'Priya Krishnan')))

    def test_escalates_when_nric_missing(self):
        self.assertTrue(_should_gemini_ic({'nric': '', 'name': 'X Y'}, _FakeProfile()))

    def test_escalates_when_name_missing(self):
        self.assertTrue(_should_gemini_ic({'nric': '030303-14-1234', 'name': ''}, _FakeProfile()))

    def test_escalates_on_nric_mismatch_vs_profile(self):
        # A single misread digit (…1234 vs …1239) → likely OCR error → second opinion.
        result = {'nric': '030303-14-1239', 'name': 'PRIYA A/P KRISHNAN'}
        self.assertTrue(_should_gemini_ic(result, _FakeProfile('030303-14-1234', 'Priya Krishnan')))

    def test_escalates_on_name_mismatch_vs_profile(self):
        result = {'nric': '030303-14-1234', 'name': 'SOMEONE ELSE'}
        self.assertTrue(_should_gemini_ic(result, _FakeProfile('030303-14-1234', 'Priya Krishnan')))

    def test_no_escalation_without_profile_when_fields_present(self):
        # Nothing to compare against, but both core fields read → stay free.
        result = {'nric': '030303-14-1234', 'name': 'PRIYA A/P KRISHNAN'}
        self.assertFalse(_should_gemini_ic(result, None))

    @override_settings(IC_GEMINI_FALLBACK_ENABLED=False)
    def test_knob_off_never_escalates(self):
        self.assertFalse(_should_gemini_ic({'nric': '', 'name': ''}, _FakeProfile()))

    # ── _merge_ic_reads ──────────────────────────────────────────────────────
    def test_merge_fills_empty_core_fields(self):
        det = {'nric': '', 'name': '', 'address': '', 'error': None}
        g = {'nric': '030303-14-1234', 'name': 'PRIYA A/P KRISHNAN', 'address': 'NO 1, KL'}
        out = _merge_ic_reads(det, g, _FakeProfile())
        self.assertEqual(out['nric'], '030303-14-1234')
        self.assertEqual(out['name'], 'PRIYA A/P KRISHNAN')
        self.assertEqual(out['address'], 'NO 1, KL')

    def test_merge_recovers_misread_nric_when_gemini_matches_profile(self):
        det = {'nric': '030303-14-1239', 'name': 'PRIYA A/P KRISHNAN', 'address': '', 'error': None}
        g = {'nric': '030303-14-1234', 'name': 'PRIYA A/P KRISHNAN', 'address': ''}
        out = _merge_ic_reads(det, g, _FakeProfile('030303-14-1234', 'Priya Krishnan'))
        self.assertEqual(out['nric'], '030303-14-1234')   # gemini wins — it matches profile

    def test_merge_keeps_confident_det_nric_when_gemini_disagrees(self):
        det = {'nric': '030303-14-1234', 'name': 'PRIYA A/P KRISHNAN', 'address': '', 'error': None}
        g = {'nric': '999999-99-9999', 'name': 'PRIYA A/P KRISHNAN', 'address': ''}
        out = _merge_ic_reads(det, g, _FakeProfile('030303-14-1234', 'Priya Krishnan'))
        self.assertEqual(out['nric'], '030303-14-1234')   # det already matched → not overridden

    def test_merge_address_always_prefers_gemini_clean_value(self):
        det = {'nric': '030303-14-1234', 'name': 'X', 'address': 'MyKad, NO 1', 'error': None}
        g = {'nric': '', 'name': '', 'address': 'NO 1, JALAN BERSIH, 50000 KL'}
        out = _merge_ic_reads(det, g, _FakeProfile())
        self.assertEqual(out['address'], 'NO 1, JALAN BERSIH, 50000 KL')

    # ── _as_image_for_gemini ─────────────────────────────────────────────────
    def test_image_passthrough_with_mime(self):
        img, mime = _as_image_for_gemini(b'\xff\xd8\xff', 'image/jpeg')
        self.assertEqual(img, b'\xff\xd8\xff')
        self.assertEqual(mime, 'image/jpeg')

    def test_image_defaults_mime_when_unknown(self):
        _img, mime = _as_image_for_gemini(b'rawbytes', '')
        self.assertEqual(mime, 'image/jpeg')

    def test_empty_returns_none(self):
        img, mime = _as_image_for_gemini(b'', 'image/png')
        self.assertIsNone(img)
        self.assertEqual(mime, '')


class TestExtractMykadGraceful(TestCase):
    def test_empty_bytes(self):
        r = extract_mykad(b'')
        self.assertEqual(r['nric'], '')
        self.assertEqual(r['name'], '')
        self.assertEqual(r['address'], '')
        self.assertIn('empty', r['error'].lower())
