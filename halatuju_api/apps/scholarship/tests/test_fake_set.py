"""TD-FAKE-SET wave 1: the COMMITTED fake set (invented documents with known edits) still behaves as recorded.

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
        self.assertEqual(sorted(by_type), ['epf_statement', 'offer_letter', 'spm_slip', 'str_page', 'tnb_bill'])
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
        self.assertEqual(counts['clean'], 5)
        self.assertEqual(counts['caught'] + counts['missed'], len(MANIFEST) - 5)

    def test_clean_copies_are_read_and_misses_are_recorded(self):
        for e in MANIFEST:
            want = e['expected']
            if e['clean_parent'] is None:
                self.assertEqual(want['outcome'], 'clean')
                self.assertTrue(want['checks']['pdf_text_gate'])
            else:
                self.assertIn(want['outcome'], ('caught', 'missed'))
                self.assertEqual(bool(want['caught_by']), want['outcome'] == 'caught')

    def test_live_pdf_gate_end_to_end_on_a_clean_and_a_patched_file(self):
        for fid in ('spm_clean', 'tnb_2_amount_consistent_paste'):
            e = next(x for x in MANIFEST if x['id'] == fid)
            self.assertEqual(fsc.run_file(e), e['expected']['checks'], fid)
