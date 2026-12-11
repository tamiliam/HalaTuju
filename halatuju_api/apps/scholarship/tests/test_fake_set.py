"""TD-FAKE-SET waves 1-2: the COMMITTED fake set (invented documents with known edits) still behaves as recorded.

Reads `eval/fixtures/fake_set` only - it never regenerates the files. Free checks only: no Gemini, no Vision, no
network. The edited files run the checks on pypdf's own text (the same text the live gate returns for these plain
files; the pdfium child costs seconds a file); two files also run the live PDF gate end to end.
"""
import json

from django.test import SimpleTestCase

from apps.scholarship.eval import fake_set_check as fsc

MANIFEST = json.loads((fsc.FAKE_DIR / 'manifest.json').read_text(encoding='utf-8'))['files']


class FakeSetTests(SimpleTestCase):
    def test_every_type_has_one_clean_and_three_or_four_edits(self):
        by_type = {}
        for e in MANIFEST:
            by_type.setdefault(e['doc_type'], []).append(e)
        self.assertEqual(sorted(by_type), ['birth_certificate', 'epf_statement', 'offer_letter', 'school_leaving_cert', 'spm_slip',
                                         'str_page', 'tnb_bill', 'water_bill'])
        for rows in by_type.values():
            self.assertEqual(sum(1 for e in rows if e['clean_parent'] is None), 1)
            self.assertIn(sum(1 for e in rows if e['clean_parent']), (3, 4))
            self.assertEqual({e['edit_style'] for e in rows if e['clean_parent']} - {'text', 'paste'}, set())

    def test_files_exist_are_small_and_carry_no_visible_mark(self):
        total = 0
        for e in MANIFEST:
            data = (fsc.FAKE_DIR / e['pdf']).read_bytes()
            total += len(data)
            self.assertNotIn(b'FAKE', data.upper())
            if e['png']:
                total += (fsc.FAKE_DIR / e['png']).stat().st_size
        self.assertLess(total, 2 * 1024 * 1024)

    def test_every_file_behaves_as_recorded(self):
        rows, counts = fsc.run_all(live_gate=False)
        self.assertEqual([r for r in rows if r[1] != 'PASS'], [])
        self.assertEqual(counts['clean'], 8)
        self.assertEqual(counts['caught'] + counts['missed'], len(MANIFEST) - 8)
        # Pinned so a lost catch shows up even if someone re-records the manifest. 5/26 -> 7/24 (income train,
        # SPM slip guard 1.5.0): spm_2 (letter A beside the C+ band words) refused for letter_band, spm_3 (the
        # pasted A and band over the old B and band) for band_split and letter_band.
        self.assertEqual((counts['caught'], counts['missed']), (7, 24))

    def test_clean_copies_are_read_and_misses_are_recorded(self):
        for e in MANIFEST:
            want = e['expected']
            if e['clean_parent'] is None:
                self.assertEqual(want['outcome'], 'clean')
                self.assertTrue(want['checks']['pdf_text_gate'])
            else:
                self.assertIn(want['outcome'], ('caught', 'missed'))
                self.assertEqual(bool(want['caught_by']), want['outcome'] == 'caught')

    def test_clean_copies_use_a_real_ic_place_code(self):
        # Wave 1 used the unreal place code 17, which the IC check refused on the clean SPM and offer copies.
        for fid in ('spm_clean', 'offer_clean', 'bc_clean', 'leaver_clean'):
            e = next(x for x in MANIFEST if x['id'] == fid)
            self.assertTrue(e['expected']['checks']['ic_place_code'], fid)

    def test_live_pdf_gate_end_to_end_on_a_clean_and_a_patched_file(self):
        for fid in ('spm_clean', 'tnb_2_amount_consistent_paste'):
            e = next(x for x in MANIFEST if x['id'] == fid)
            self.assertEqual(fsc.run_file(e), e['expected']['checks'], fid)
