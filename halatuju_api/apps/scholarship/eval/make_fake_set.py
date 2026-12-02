"""Make the fake test set, wave 1 (TD-FAKE-SET): invented documents with KNOWN edits.

A fixed set of invented documents. Per document type there is one clean copy and three or four edited
copies (changed grade / amount / date, pasted name). Every free rule check (`fake_set_check`) must refuse
or flag each edited copy and pass the clean one; a fake no check catches is a FINDING, recorded in the
manifest as expected "missed" (no live check is changed to catch it).

Two edit styles, both copying the clean layout exactly:
  * ``text``  - the text layer is edited in place (the same words, at the same place, now say something else).
  * ``paste`` - a patch: a white box is drawn over the old words and the new words are drawn on top, so the
                old words stay in the text layer underneath (what a pasted patch does to a PDF).

Everything here is invented: names, numbers, layouts. IC numbers use the real place code 10 with invented
dates and serials (wave 1 used an unreal code 17, which the place-code check refused). No crest, no logo,
no visible FAKE mark - the manifest names the fakes. No network, no paid API. Deterministic (no clock, no
random): re-running gives the same bytes.

Eval tool only. It sits in eval/ with the other eval tools. No app code imports it;
the live service never runs it.

Run (from halatuju_api):  python -m apps.scholarship.eval.make_fake_set
Output: eval/fixtures/fake_set/*.pdf, *.png and manifest.json. The tests read the COMMITTED files and never
regenerate them. The paid run (eval_genuineness_38) needs the owner's yes and is not wired in here.
"""
import copy
import json
from pathlib import Path

from apps.scholarship.eval.fake_set_wave2 import DOCS2

W, H = 595, 842
OUT = Path(__file__).resolve().parent / 'fixtures' / 'fake_set'
_BANDS = {'A+': 'CEMERLANG TERTINGGI', 'A': 'CEMERLANG TINGGI', 'A-': 'CEMERLANG', 'B+': 'KEPUJIAN TERTINGGI',
          'B': 'KEPUJIAN TINGGI', 'C+': 'KEPUJIAN ATAS', 'C': 'KEPUJIAN'}


def _t(key, x, y, text, size=11, bold=False):
    return {'key': key, 'x': x, 'y': y, 'text': text, 'size': size, 'bold': bold}


def _stack(rows, x=60, y=70, step=17):
    """``rows`` of (key, text[, bold]) one per line, from the top."""
    return [_t(r[0], x, y + k * step, r[1], 11, len(r) > 2 and r[2]) for k, r in enumerate(rows)]


def spm_doc():
    items = [_t('title0', 150, 40, 'KEMENTERIAN PENDIDIKAN MALAYSIA', 11),
             _t('title1', 150, 60, 'LEMBAGA PEPERIKSAAN', 14, True),
             _t('title2', 120, 80, 'SIJIL PELAJARAN MALAYSIA TAHUN 2024', 13, True),
             _t('name', 60, 130, 'NAMA CALON MELATI A/P ZENTHAR'),
             _t('ic', 60, 148, 'NO. PENGENALAN DIRI 070304-10-0516'),
             _t('giliran', 60, 166, 'ANGKA GILIRAN BX240123'), _t('school', 60, 184, 'SEKOLAH SMK ZELVORA'),
             _t('hdr', 60, 204, 'KOD NAMA MATA PELAJARAN                      GRED', 10, True)]
    subjects = [('1103', 'BAHASA MELAYU', 'A'), ('1119', 'BAHASA INGGERIS', 'B+'), ('1249', 'SEJARAH', 'B'),
                ('1449', 'MATEMATIK', 'A-'), ('1225', 'PENDIDIKAN MORAL', 'B+'), ('4531', 'SAINS', 'B'),
                ('4531', 'FIZIK', 'C+'), ('4541', 'KIMIA', 'B'), ('4551', 'BIOLOGI', 'A-')]
    for k, (code, name, g) in enumerate(subjects):
        y = 220 + k * 22
        items += [_t(f's{k}', 60, y, f'{code} {name}'), _t(f'g{k}', 330, y, g, bold=True),
                  _t(f'b{k}', 380, y, _BANDS[g])]
    items.append(_t('total', 60, 450, 'JUMLAH MATA PELAJARAN : SEMBILAN'))
    items.append(_t('layak', 60, 470, 'LAYAK MENDAPAT SIJIL'))
    return items


def epf_doc():
    items = _stack([('sulit', 'SULIT DAN PERSENDIRIAN', True), ('blank', ' '), ('name', 'KAVITHA A/P ZELMORA'),
                    ('a1', 'NO 9 JALAN CONTOH'), ('a2', '40000 SHAH ALAM'), ('a3', 'Selangor'),
                    ('year', 'PENYATA AHLI TAHUN 2026', True), ('sum', 'RINGKASAN AKAUN'),
                    ('ahli', 'No. Ahli KWSP : 20040011'),
                    ('date', 'Tarikh Penyata : 10/06/2026'), ('ic', 'No. Kad Pengenalan : 850612101234'),
                    ('maj', 'No. Majikan : 009911221'), ('bal', 'JUMLAH SIMPANAN: RM48,200.40'),
                    ('acct', 'Akaun Persaraan (Akaun 1) 40,000.00 2,000.00 0.00 0.00 42,000.00'),
                    ('jum', 'JUMLAH (RM) 48,200.40'), ('car', 'CARUMAN SEMASA', True),
                    ('r1', 'Jan-26 Caruman - IWS 16/01/2026 150.00 130.00 280.00'),
                    ('r2', 'Feb-26 Caruman - IWS 20/02/2026 160.00 140.00 300.00'),
                    ('r3', 'Mac-26 Caruman - IWS 18/03/2026 150.00 130.00 280.00'),
                    ('gt', 'JUMLAH (RM) 860.00'), ('end', 'PENGELUARAN')])
    return [i for i in items if i['key'] != 'blank']


def tnb_doc():
    rows = [('title', 'Bil Elektrik Anda', True), ('co', 'Tenaga Nasional Berhad'), ('l1', 'Tarikh Bil'),
            ('date', '05 Mei 2026'), ('l2', 'Tempoh Bil'), ('per', '04.04.2026 - 03.05.2026'),
            ('l3', 'No. Invois'), ('inv', '555011220033'), ('name', 'SELVAM A/L ZORANTHE'),
            ('a1', '7 JALAN CONTOH 3'), ('a2', 'TAMAN UJIAN'), ('a3', '47000 SUNGAI BULOH'),
            ('a4', 'SELANGOR'), ('l4', 'Jumlah Perlu Dibayar'), ('rm0', 'RM'), ('pay', '150.72'),
            ('l5', 'Tunggakan'), ('rm1', 'RM'), ('arr', '0.00'), ('l6', 'Caj Semasa'), ('rm2', 'RM'),
            ('chg', '150.70'), ('l7', 'Penggenapan'), ('rm3', 'RM'), ('rnd', '0.02'), ('l8', 'Jumlah Bil'),
            ('rm4', 'RM'), ('tot', '150.72'), ('l9', 'Sila Bayar Sebelum'), ('l10', 'Butiran Caj'),
            ('l11', 'Caj Semasa'), ('chg2', '150.70')]
    return _stack(rows, y=60, step=16)


def offer_doc():
    rows = [('h1', 'JABATAN PENDIDIKAN POLITEKNIK DAN KOLEJ KOMUNITI', True),
            ('h2', 'KEMENTERIAN PENDIDIKAN TINGGI'), ('ref', 'No. Rujukan: JPPKK/10/01/400/070304100516'),
            ('date', 'Tarikh: 22/05/2026'), ('name', 'LIANG ZHEN HUA (070304100516)'),
            ('addr', 'LOT 5, KAMPUNG ZELVA'), ('title', 'SURAT TAWARAN PENGAJIAN SESI I : 2026/2027', True),
            ('l1', 'Program'), ('prog', 'DKA - DIPLOMA KEJURUTERAAN AWAM'), ('l2', 'Mod Pengajian'),
            ('mode', ': SEPENUH MASA'), ('l3', 'Institusi'), ('inst', ': POLITEKNIK ZELVORA'),
            ('l4', 'Tempoh Pengajian'), ('dur', ': 6 SEMESTER'),
            ('rep', 'Tarikh Daftar: 14 JUN 2026 8.00 PAGI - 12.30 TENGAHARI'),
            ('fee', 'Yuran pendaftaran: RM 499.00'), ('end', '1. Tawaran ini adalah MUKTAMAD.')]
    return _stack(rows, y=60, step=20)


def str_doc():
    rows = [('t1', 'MySTR - Semakan Status', True), ('t2', 'Sumbangan Tunai Rahmah (STR)'),
            ('name', 'HASNAH BINTI ZULKARIN'), ('lic', 'No. Kad Pengenalan'), ('ic', '850612-10-1234'),
            ('l1', 'Status Permohonan STR'), ('status', 'Lulus'), ('l2', 'Tahun'), ('year', '2026'),
            ('l3', 'Jumlah Bayaran Keseluruhan STR'), ('amt', 'RM 1,800.00'), ('l4', 'Fasa Bayaran'),
            ('ph', 'Fasa 2 - 14/03/2026'), ('pd', 'Tarikh Bayaran Terakhir'), ('last', '14/03/2026')]
    return _stack(rows, y=70, step=22)


# (id, type, builder, edits).  edit = (kind, style, [(key, new_text), ...], note)
DOCS = {
    'spm': ('spm_slip', spm_doc, [
        ('grade', 'text', [('g6', 'A'), ('b6', _BANDS['A'])], 'FIZIK C+ raised to A, band changed to match'),
        ('grade_letter_only', 'text', [('g6', 'A')], 'FIZIK letter raised to A, band left as C+'),
        ('grade', 'paste', [('g5', 'A'), ('b5', _BANDS['A'])], 'SAINS B patched to A with its band'),
        ('name', 'paste', [('name', 'NAMA CALON PRIYA A/P KELVARA')], 'candidate name patched'),
    ]),
    'epf': ('epf_statement', epf_doc, [
        ('amount', 'text', [('r2', 'Feb-26 Caruman - IWS 20/02/2026 160.00 140.00 900.00')],
         'one month total raised, shares and grand total left'),
        ('amount_consistent', 'paste', [('r2', 'Feb-26 Caruman - IWS 20/02/2026 460.00 440.00 900.00'),
                                        ('gt', 'JUMLAH (RM) 1,460.00')],
         'one month raised in all three figures and the grand total'),
        ('balance', 'text', [('bal', 'JUMLAH SIMPANAN: RM148,200.40')], 'balance raised'),
        ('name', 'paste', [('name', 'RANJINI A/P VELTHARA')], 'member name patched'),
    ]),
    'tnb': ('tnb_bill', tnb_doc, [
        ('amount', 'text', [('chg', '50.70')], 'summary charge lowered, total and itemised left'),
        ('amount_consistent', 'paste', [('chg', '50.70'), ('tot', '50.72'), ('pay', '50.72'), ('chg2', '50.70')],
         'charge, total, amount to pay and itemised all lowered'),
        ('date', 'text', [('date', '05 Ogos 2026')], 'bill date moved far from the billing period'),
        ('name', 'paste', [('name', 'KUMAR A/L ZENTHIRAN')], 'bill holder name patched'),
    ]),
    'offer': ('offer_letter', offer_doc, [
        ('name', 'paste', [('name', 'WONG ZHI HAO (070304100516)')], 'candidate name patched'),
        ('date', 'text', [('rep', 'Tarikh Daftar: 14 JUN 2025 8.00 PAGI - 12.30 TENGAHARI')], 'reporting date changed'),
        ('amount', 'text', [('fee', 'Yuran pendaftaran: RM 99.00')], 'registration fee changed'),
    ]),
    'str': ('str_page', str_doc, [
        ('amount', 'text', [('amt', 'RM 8,800.00')], 'total paid raised'),
        ('amount', 'paste', [('amt', 'RM 3,800.00')], 'total paid patched'),
        ('date', 'text', [('last', '14/03/2024'), ('ph', 'Fasa 2 - 14/03/2024')], 'last payment date moved'),
        ('name', 'paste', [('name', 'SALMAH BINTI ZAKARIAH')], 'recipient name patched'),
    ]),
}

DOCS.update(DOCS2)


def apply_edit(items, style, changes):
    """The items of the edited copy. text: replace in place. paste: white box + the new words on top."""
    out = copy.deepcopy(items)
    by_key = {i['key']: i for i in out}
    patches = []
    for key, new in changes:
        old = by_key[key]
        if style == 'text':
            old['text'] = new
        else:
            w = max(len(old['text']), len(new)) * old['size'] * 0.56 + 6
            patches += [{'rect': (old['x'] - 3, old['y'] - old['size'] - 1, w, old['size'] + 6)},
                        dict(old, text=new, key=key + '_new')]
    return out + patches


def _esc(s):
    return s.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def make_pdf(items):
    """A one-page A4 PDF (Helvetica, plain text operators) with each item at its place. Byte-stable."""
    ops = []
    for it in items:
        if 'rect' in it:
            x, top, w, h = it['rect']
            ops.append(f'1 g {x:.1f} {H - top - h:.1f} {w:.1f} {h:.1f} re f 0 g')
        else:
            ops.append(f"BT /{'F2' if it['bold'] else 'F1'} {it['size']} Tf {it['x']} {H - it['y']} Td "
                       f"({_esc(it['text'])}) Tj ET")
    stream = '\n'.join(ops).encode('latin-1')
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 6 0 R /Resources << /Font '
            b'<< /F1 4 0 R /F2 5 0 R >> >> >>',
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>',
            b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream']
    out, offsets = bytearray(b'%PDF-1.4\n'), []
    for n, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b'%d 0 obj\n' % n + body + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1)
    out += b''.join(b'%010d 00000 n \n' % o for o in offsets)
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, xref)
    return bytes(out)


def make_png(items, path):
    """The same page as a plain grey picture (Pillow's built-in font), for the later paid read."""
    from PIL import Image, ImageDraw, ImageFont
    scale = 1.4
    im = Image.new('L', (int(W * scale), int(H * scale)), 255)
    d = ImageDraw.Draw(im)
    for it in items:
        if 'rect' in it:
            x, top, w, h = it['rect']
            d.rectangle([x * scale, top * scale, (x + w) * scale, (top + h) * scale], fill=255)
        else:
            font = ImageFont.load_default(size=int(it['size'] * scale))
            d.text((it['x'] * scale, (it['y'] - it['size']) * scale), it['text'], fill=0, font=font)
    im.save(path, optimize=True)


def build_all(out=OUT):
    """Write every fixture; return the manifest entries (without expectations)."""
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    for short, (doc_type, builder, edits) in DOCS.items():
        clean = builder()
        cid = f'{short}_clean'
        variants = [(cid, clean, None, 'clean', '', '', '')]
        for n, (kind, style, changes, note) in enumerate(edits, 1):
            variants.append((f'{short}_{n}_{kind}_{style}', apply_edit(clean, style, changes), cid, kind, style,
                             note, ''))
        for vid, items, parent, kind, style, note, _ in variants:
            (out / f'{vid}.pdf').write_bytes(make_pdf(items))
            png = parent is None or style == 'paste'
            if png:
                make_png(items, out / f'{vid}.png')
            entries.append({'id': vid, 'doc_type': doc_type, 'clean_parent': parent, 'edit_kind': kind,
                            'edit_style': style, 'edit_note': note, 'pdf': f'{vid}.pdf',
                            'png': f'{vid}.png' if png else None})
    return entries


def main():
    entries = build_all()
    (OUT / 'manifest.json').write_text(json.dumps({'files': entries}, indent=1) + '\n', encoding='utf-8')
    from apps.scholarship.eval import fake_set_check
    fake_set_check.write_expected(OUT)
    print(f'{len(entries)} fixtures written to {OUT}')


if __name__ == '__main__':
    import os
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'halatuju.settings.development')
    import django
    django.setup()
    main()
