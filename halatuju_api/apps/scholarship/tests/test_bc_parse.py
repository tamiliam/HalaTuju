"""Deterministic geometry-based birth-certificate parser (`bc_parse.parse_bc`).

Synthetic, PII-FREE word-geometry fixtures (fictional names) for both genuine versions —
monolingual (`KANAK-KANAK` / `Nama`) and bilingual (`KANAK-KANAK / CHILD` / `Nama Penuh`) —
plus the cropped-upload and informant/address traps. Real certs are validated locally; these
prove the parsing logic without committing PII.
"""
from django.test import SimpleTestCase

from apps.scholarship.bc_parse import parse_bc


def _words(rows):
    """Build Vision-style word boxes from (cy, 'tok1 tok2 …') rows — incrementing cx per token."""
    out = []
    for cy, line in rows:
        for j, t in enumerate(line.split(' ')):
            if t:
                out.append({'text': t, 'cx': 100 + j * 60, 'cy': cy, 'h': 30})
    return out


# Monolingual: 'KANAK-KANAK' header, child label 'Nama', child a mononym (the #10 shape).
_MONO = _words([
    (120, '030303-10-5678'),                       # child IC, top-right (born-date encoded)
    (220, 'KERAJAAN MALAYSIA'),
    (300, 'SIJIL KELAHIRAN'),
    (440, 'Kawasan Pendaftaran'),
    (560, 'KANAK - KANAK'),
    (640, 'Nama'),
    (720, 'AISYAH'),                               # child (mononym)
    (840, 'Tarikh dan Waktu Kelahiran Jantina'),
    (920, '03 MAC 2003 LELAKI'),
    (1060, 'BAPA'),
    (1140, 'Nama'),
    (1220, 'AHMAD A / L BAKAR'),                   # father
    (1320, 'No. Kad Pengenalan Umur'),
    (1400, '000101-10-1111 38 TAHUN'),             # father IC (value on next row)
    (1520, 'IBU'),
    (1600, 'Nama'),
    (1680, 'SITI A / P RAHIM'),                    # mother
    (1780, 'No. Kad Pengenalan Umur'),
    (1860, '030303-10-2222 33 TAHUN'),             # mother IC
    (1980, 'No. Daftar AB 12345'),
    (2200, 'PENDAFTAR BESAR'),
])

# Bilingual: 'KANAK-KANAK / CHILD' + 'Nama Penuh'; child IC on the SIJIL row; the bilingual
# 'No. Kad Pengenalan' is OCR-jumbled with its English co-label; informant = father; address present.
_BILINGUAL = _words([
    (120, 'SIJIL KELAHIRAN 030303-10-9999'),       # child IC on the title row
    (180, 'BIRTH CERTIFICATE'),
    (320, 'KANAK - KANAK / CHILD'),
    (400, 'Nama Penuh RAJESH A / L KUMAR'),        # child name on the SAME row as the label
    (460, 'Full Name'),
    (560, 'Tarikh dan Waktu Kelahiran 03 MAC 2003 Tempat Kelahiran'),
    (680, 'BAPA / FATHER'),
    (760, 'Nama'),
    (820, 'KUMAR A / L SAMY'),                     # father
    (920, 'No. Identity Kad Card No. Pengenalan 030303-10-3333 Age Umur 38'),   # jumbled label
    (1040, 'IBU / MOTHER'),
    (1120, 'DEVI A / P RAMAN'),                    # mother — directly after IBU (no 'Nama' row)
    (1220, 'No. Identity Kad Card No. Pengenalan 030303-10-4444 Age Umur 33'),
    (1320, 'Alamat Tempat Tinggal NO 5 JALAN MAWAR TAMAN INDAH SELANGOR'),       # address (all-caps trap)
    (1440, 'PEMBERITAHU / INFORMANT'),
    (1520, 'Nama KUMAR A / L SAMY'),               # informant = the father (must NOT be read as mother)
    (1600, 'No. Kad Pengenalan 030303-10-3333'),
    (1720, 'PENDAFTAR BESAR'),
])

# Interleaved DOB-in-label (the OCR scrambles 'Tarikh dan Waktu Kelahiran' with the date, app36)
# + a letterhead blob glued onto the mother name across a page break (app64). Both must be bounded.
_INTERLEAVED = _words([
    (100, 'SIJIL KELAHIRAN'),
    (140, '030303-10-1578'),                       # child IC, top
    (240, 'KANAK - KANAK'),
    (300, 'Nama'),
    (360, 'THAVASRI'),                             # child — must NOT absorb the date/place below
    (420, 'Tarikh 03 dan MAC 2003 Waktu Kelahiran 02:31 PM Jantina PEREMPUAN'),   # interleaved DOB
    (480, 'Tempat Kelahiran Taraf Kewarganegaraan'),
    (540, 'HOSPITAL BESAR TENGKU AMPUAN KLANG WARGANEGARA'),                       # all-caps place
    (640, 'BAPA'),
    (700, 'RUMARASAMY A / L NARAYANAN'),
    (760, 'No. Kad Pengenalan 030303-08-5195 Umur 40 TAHUN'),
    (860, 'IBU'),
    (920, 'RANEGARAMALAYSIAJABATANPE RADHA A / P KRISHNA SAMY'),                   # glued letterhead blob
    (980, 'No. Kad Pengenalan 030303-05-5116 Umur 38 TAHUN'),
    (1080, 'PENDAFTAR BESAR'),
])

# Cropped: a BC missing its KANAK-KANAK + BAPA blocks (#27 shape) — only the mother survives.
_CROPPED = _words([
    (120, 'SIJIL KELAHIRAN'),
    (300, 'IBU / MOTHER'),
    (380, 'MANJULA A / P GOPAL'),
    (480, 'No. Kad Pengenalan 030303-10-5555'),
    (600, 'PEMBERITAHU / INFORMANT'),
    (680, 'MANJULA A / P GOPAL'),
    (800, 'Disahkan bahawa maklumat'),
])


# The child IC above the header does NOT agree with the printed date of birth (here it is the
# father's own IC, mis-picked from the top of the page). It must be dropped, not passed on.
_WRONG_CHILD_IC = _words([
    (120, '000101-10-1111'),                       # NOT a 2003 birth — refuted by the DOB below
    (300, 'SIJIL KELAHIRAN'),
    (560, 'KANAK - KANAK'),
    (640, 'Nama'),
    (720, 'AISYAH'),
    (840, 'Tarikh dan Waktu Kelahiran'),
    (920, '03 MAC 2003 LELAKI'),
    (1060, 'BAPA'),
    (1140, 'Nama'),
    (1220, 'AHMAD A / L BAKAR'),
    (1320, 'No. Kad Pengenalan Umur'),
    (1400, '000101-10-1111 38 TAHUN'),
    (1520, 'IBU'),
    (1600, 'Nama'),
    (1680, 'SITI A / P RAHIM'),
    (1780, 'No. Kad Pengenalan Umur'),
    (1860, '030303-10-2222 33 TAHUN'),
    (2200, 'PENDAFTAR BESAR'),
])

# An older certificate that prints NO date of birth we can read. The positional read stands —
# dropping it here would discard numbers that are correct today.
_NO_DOB = _words([
    (120, '030303-10-5678'),
    (300, 'SIJIL KELAHIRAN'),
    (560, 'KANAK - KANAK'),
    (640, 'Nama'),
    (720, 'AISYAH'),
    (1060, 'BAPA'),
    (1140, 'Nama'),
    (1220, 'AHMAD A / L BAKAR'),
    (1320, 'No. Kad Pengenalan Umur'),
    (1400, '000101-10-1111 38 TAHUN'),
    (1520, 'IBU'),
    (1600, 'Nama'),
    (1680, 'SITI A / P RAHIM'),
    (1780, 'No. Kad Pengenalan Umur'),
    (1860, '030303-10-2222 33 TAHUN'),
    (2200, 'PENDAFTAR BESAR'),
])


class TestChildIcAgainstDateOfBirth(SimpleTestCase):
    """The child row is what ties the certificate to THIS student, so a WRONG number is worse
    than a blank: it reads as a confident wrong-person mismatch and would block them."""

    def test_dob_is_read_alongside_the_child_ic(self):
        self.assertEqual(parse_bc(_MONO)['bc_child_dob'], '03 MAC 2003')
        self.assertEqual(parse_bc(_BILINGUAL)['bc_child_dob'], '03 MAC 2003')

    def test_dob_survives_the_interleaved_label(self):
        # The OCR scrambles the value into its own label ('Tarikh 03 dan MAC 2003 Waktu').
        r = parse_bc(_INTERLEAVED)
        self.assertEqual(r['bc_child_dob'], '03 MAC 2003')
        self.assertEqual(r['bc_child_nric'], '030303-10-1578')       # 030303 agrees → kept

    def test_a_number_the_date_of_birth_refutes_is_dropped(self):
        r = parse_bc(_WRONG_CHILD_IC)
        self.assertEqual(r['bc_child_nric'], '')                     # 000101 ≠ 03 MAC 2003
        self.assertEqual(r['bc_child_name'], 'AISYAH')               # the rest still reads

    def test_an_unreadable_date_leaves_the_positional_read_standing(self):
        self.assertEqual(parse_bc(_NO_DOB)['bc_child_nric'], '030303-10-5678')


class TestBcParse(SimpleTestCase):
    def test_monolingual(self):
        r = parse_bc(_MONO)
        self.assertEqual(r['_bc_version'], 'mono')
        self.assertEqual(r['bc_child_name'], 'AISYAH')
        self.assertEqual(r['bc_child_nric'], '030303-10-5678')      # top-right child IC
        self.assertEqual(r['bc_father_name'], 'AHMAD A/L BAKAR')
        self.assertEqual(r['bc_father_nric'], '000101-10-1111')
        self.assertEqual(r['bc_mother_name'], 'SITI A/P RAHIM')
        self.assertEqual(r['bc_mother_nric'], '030303-10-2222')
        self.assertEqual(r['bc_number'], 'AB 12345')

    def test_bilingual(self):
        r = parse_bc(_BILINGUAL)
        self.assertEqual(r['_bc_version'], 'bilingual')
        self.assertEqual(r['bc_child_name'], 'RAJESH A/L KUMAR')
        self.assertEqual(r['bc_child_nric'], '030303-10-9999')
        self.assertEqual(r['bc_father_name'], 'KUMAR A/L SAMY')
        self.assertEqual(r['bc_father_nric'], '030303-10-3333')
        # The decisive case: the mother is DEVI — NOT the address, NOT the father-as-informant.
        self.assertEqual(r['bc_mother_name'], 'DEVI A/P RAMAN')
        self.assertEqual(r['bc_mother_nric'], '030303-10-4444')

    def test_interleaved_dob_and_letterhead_blob_are_bounded(self):
        r = parse_bc(_INTERLEAVED)
        # The child name stops at the DOB digit row — not 'THAVASRI MAC PM ... KLANG'.
        self.assertEqual(r['bc_child_name'], 'THAVASRI')
        self.assertEqual(r['bc_child_nric'], '030303-10-1578')
        self.assertEqual(r['bc_father_name'], 'RUMARASAMY A/L NARAYANAN')
        # The glued 'RANEGARAMALAYSIAJABATANPE' blob is rejected (contains MALAYSIA/JABATAN).
        self.assertEqual(r['bc_mother_name'], 'RADHA A/P KRISHNA SAMY')
        self.assertEqual(r['bc_mother_nric'], '030303-05-5116')

    def test_cropped_returns_none_never_invents(self):
        # No KANAK-KANAK / BAPA → can't resolve child+father → None (defer to gated Gemini).
        self.assertIsNone(parse_bc(_CROPPED))

    def test_not_a_birth_certificate(self):
        self.assertIsNone(parse_bc(_words([(100, 'PENYATA KWSP CARUMAN'), (200, 'AHLI 123')])))

    def test_empty(self):
        self.assertIsNone(parse_bc([]))


# ── request #90: a certified-copy stamp inside the child band ─────────────────────────────
# The stamp ("DISAHKAN SALINAN YANG BENAR" + an officer's name + date) sits to the RIGHT of the
# form's own text (x 900+). All names are invented.
def _at(cy, x0, line):
    """Word boxes for one line starting at x0 (60 px per token, 30 px tall)."""
    return [{'text': t, 'cx': x0 + j * 60, 'cy': cy, 'h': 30}
            for j, t in enumerate(t for t in line.split(' ') if t)]


def _mono_with(child_rows):
    """The monolingual cert with its child band (KANAK-KANAK → Tarikh) replaced."""
    head = [w for w in _MONO if w['cy'] < 560]
    tail = [w for w in _MONO if w['cy'] >= 840]
    return head + _at(560, 100, 'KANAK - KANAK') + child_rows + tail


_STAMP_HEADER = 'DISAHKAN SALINAN YANG BENAR'
_OFFICER = 'NORAINI BINTI KASSIM'


class TestCertifiedCopyStamp(SimpleTestCase):
    def test_stamp_rows_before_the_child_name_are_ignored(self):
        # The #1059 shape: the stamp's header, officer and date land between 'Nama' and the
        # child's name, so the old scan read the officer and stopped at the stamp's date.
        r = parse_bc(_mono_with(
            _at(600, 900, _STAMP_HEADER) + _at(640, 100, 'Nama') + _at(680, 900, _OFFICER)
            + _at(720, 900, '12 / 11 / 2025') + _at(780, 100, 'AISYAH')))
        self.assertEqual(r['bc_child_name'], 'AISYAH')
        self.assertEqual(r['_bc_version'], 'mono')

    def test_officer_on_the_child_name_row_is_ignored(self):
        r = parse_bc(_mono_with(
            _at(640, 100, 'Nama') + _at(660, 900, _STAMP_HEADER)
            + _at(720, 100, 'AISYAH') + _at(720, 900, _OFFICER)))
        self.assertEqual(r['bc_child_name'], 'AISYAH')

    def test_stamp_only_band_gives_no_child_name(self):
        # Nothing but the stamp where the child's name should be → no name → None (defer to the
        # fallback), never the officer.
        self.assertIsNone(parse_bc(_mono_with(
            _at(640, 100, 'Nama') + _at(660, 900, _STAMP_HEADER) + _at(720, 900, _OFFICER))))

    def test_stamp_date_is_not_read_as_the_date_of_birth(self):
        # Without the guard the stamp's date was the first month word in the band — and it also
        # refuted the child's IC, blanking it.
        words = [w for w in _MONO if w['cy'] < 840] + _at(800, 900, _STAMP_HEADER) \
            + _at(870, 900, '12 DIS 2025') + [w for w in _MONO if w['cy'] >= 840]
        r = parse_bc(words)
        self.assertEqual(r['bc_child_dob'], '03 MAC 2003')
        self.assertEqual(r['bc_child_nric'], '030303-10-5678')
        self.assertEqual(r['bc_child_name'], 'AISYAH')

    def test_bilingual_cert_with_a_stamp(self):
        words = [w for w in _BILINGUAL if not 330 <= w['cy'] <= 470] \
            + _at(360, 900, _STAMP_HEADER) + _at(400, 100, 'Nama Penuh RAJESH A / L KUMAR') \
            + _at(430, 900, _OFFICER) + _at(460, 100, 'Full Name')
        r = parse_bc(words)
        self.assertEqual(r['_bc_version'], 'bilingual')
        self.assertEqual(r['bc_child_name'], 'RAJESH A/L KUMAR')

    def test_the_certificates_own_attestation_line_changes_nothing(self):
        # The form's own 'Disahkan bahawa maklumat ...' sits at the foot, far below the child band.
        plain = parse_bc(_MONO)
        attested = parse_bc(_MONO + _at(2300, 100, 'Disahkan bahawa maklumat di atas'))
        self.assertEqual(attested, plain)

    def test_every_read_carries_the_reader_version(self):
        from apps.scholarship.bc_parse import BC_READER_VERSION
        self.assertEqual(parse_bc(_MONO)['_bc_reader_version'], BC_READER_VERSION)
        self.assertEqual(parse_bc(_BILINGUAL)['_bc_reader_version'], BC_READER_VERSION)


class TestStampZoneEdges(SimpleTestCase):
    """Request #90 review F6: only an ALL-CAPS header starts a stamp box, and a box that cuts a
    name in two gives no child name (the read defers) — never a fragment, never the officer."""

    def test_only_capitals_are_a_stamp_anchor(self):
        from apps.scholarship.bc_parse import _is_stamp_anchor
        for t in ('DISAHKAN', 'SALINAN', 'CERTIFIED', 'SALINAN,'):
            self.assertTrue(_is_stamp_anchor(t), t)
        for t in ('Disahkan', 'Salinan', 'salinan', 'Certified', 'YANG', ''):
            self.assertFalse(_is_stamp_anchor(t), t)

    def test_mixed_case_form_text_is_not_an_anchor(self):
        # 'Salinan' printed in the form's own lettering, right over the name column: were it an
        # anchor its box would swallow the child's name and the read would defer.
        r = parse_bc(_mono_with(_at(640, 100, 'Nama') + _at(680, 100, 'Salinan Disahkan')
                                + _at(720, 100, 'AISYAH')))
        self.assertEqual(r['bc_child_name'], 'AISYAH')

    def test_stamp_row_just_above_the_name_beside_it(self):
        # The header one text height above the name, off to the side: the name stands, the
        # officer under the header is dropped.
        r = parse_bc(_mono_with(_at(640, 100, 'Nama') + _at(690, 900, _STAMP_HEADER)
                                + _at(720, 100, 'AISYAH') + _at(750, 900, _OFFICER)))
        self.assertEqual(r['bc_child_name'], 'AISYAH')

    def test_stamp_over_the_whole_name_defers(self):
        # The stamp's box covers the name's whole x-range: no name is left, and the officer is
        # never read in its place.
        self.assertIsNone(parse_bc(_mono_with(
            _at(640, 100, 'Nama') + _at(690, 100, _STAMP_HEADER)
            + _at(720, 100, 'AISYAH') + _at(750, 100, _OFFICER))))

    def test_stamp_cutting_through_the_name_defers(self):
        # The box takes the name's tail (RAHMAN) and leaves its head (AISYAH): a fragment would
        # read as a firm, wrong name, so there is no child name at all.
        self.assertIsNone(parse_bc(_mono_with(
            _at(640, 100, 'Nama') + _at(690, 250, _STAMP_HEADER)
            + _at(720, 100, 'AISYAH BINTI RAHMAN SALLEH'))))

    def test_f7_the_fallback_read_carries_the_reader_version_too(self):
        # When the deterministic reader defers, the Gemini fallback's fields carry its version (the
        # deferral is what sent the document there). An empty fallback read stays empty.
        from types import SimpleNamespace
        from unittest import mock
        from apps.scholarship.bc_parse import BC_READER_VERSION
        from apps.scholarship.vision.field_extraction import _read_birth_certificate
        doc = SimpleNamespace(doc_type='birth_certificate', content_type='image/jpeg')
        for fields, want in (({'bc_child_name': 'AISYAH'}, BC_READER_VERSION), ({}, None)):
            with self.subTest(fields=fields), mock.patch(
                    'apps.scholarship.vision.extract_document_fields',
                    return_value={'fields': dict(fields), 'warnings': [], 'error': ''}) as ai:
                ex = _read_birth_certificate(doc, None, lambda: b'not an image', [])
                ai.assert_called_once()
                self.assertEqual(ex['capture'], 'ai')
                self.assertEqual(ex['fields'].get('_bc_reader_version'), want)

    def test_r2_a_blank_fallback_read_stays_wrong_doc_despite_the_stamp(self):
        # Review r2 blocker: a blank Gemini BC answer (its dict has keys, every value blank) is not
        # stamped, so the stored verdict stays 'wrong_doc' as before #90 — never 'ok' on the stamp.
        from types import SimpleNamespace
        from unittest import mock
        from apps.scholarship.vision.field_extraction import _read_birth_certificate
        from apps.scholarship.vision.judge import doc_student_verdict
        blank = {k: '' for k in ('bc_child_name', 'bc_child_nric', 'bc_child_dob', 'bc_father_name',
                                 'bc_father_nric', 'bc_mother_name', 'bc_mother_nric', 'bc_number')}
        self.assertEqual(doc_student_verdict('birth_certificate', dict(blank), names=['X']), 'wrong_doc')
        doc = SimpleNamespace(doc_type='birth_certificate', content_type='image/jpeg')
        with mock.patch('apps.scholarship.vision.extract_document_fields',
                        return_value={'fields': dict(blank), 'warnings': [], 'error': ''}):
            ex = _read_birth_certificate(doc, None, lambda: b'not an image', [])
        self.assertNotIn('_bc_reader_version', ex['fields'])
        self.assertEqual(ex['fields'], blank)
        self.assertEqual(doc_student_verdict('birth_certificate', ex['fields'], names=['X']), 'wrong_doc')
        # One real field: stamped, and the stamp is then beside a real value.
        with mock.patch('apps.scholarship.vision.extract_document_fields',
                        return_value={'fields': {**blank, 'bc_mother_name': 'SITI'}, 'warnings': [], 'error': ''}):
            ex = _read_birth_certificate(doc, None, lambda: b'not an image', [])
        self.assertIn('_bc_reader_version', ex['fields'])

    def test_the_same_name_without_the_stamp_reads_whole(self):
        r = parse_bc(_mono_with(_at(640, 100, 'Nama') + _at(720, 100, 'AISYAH BINTI RAHMAN SALLEH')))
        self.assertEqual(r['bc_child_name'], 'AISYAH BINTI RAHMAN SALLEH')
