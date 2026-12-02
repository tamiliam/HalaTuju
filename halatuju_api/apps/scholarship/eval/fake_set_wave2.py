"""Wave 2 of the fake test set (TD-FAKE-SET): invented birth certificate, school-leaving certificate, water bill.

Same style as wave 1 (`make_fake_set`): one clean copy and four edited copies per type, edits made either in the
text layer (``text``) or as a pasted patch (``paste``). Layouts follow what the app's own readers expect
(`doc_parse` BC / leaver / water parsers and the BC, leaver and water signature scorers), so the free checks
really run on them. Everything is invented: names, numbers, schools. IC numbers use the real place code 10.
"""


def _t(key, x, y, text, size=11, bold=False):
    return {'key': key, 'x': x, 'y': y, 'text': text, 'size': size, 'bold': bold}


def _stack(rows, x=60, y=60, step=18):
    return [_t(r[0], x, y + k * step, r[1], 11, len(r) > 2 and r[2]) for k, r in enumerate(rows)]


def bc_doc():
    return _stack([
        ('h1', 'KERAJAAN MALAYSIA', True), ('h2', 'JABATAN PENDAFTARAN NEGARA', True),
        ('h3', 'SIJIL KELAHIRAN / BIRTH CERTIFICATE', True),
        ('act', 'Akta Pendaftaran Kelahiran dan Kematian 1957'),
        ('reg', 'No. Daftar KZ 46718'), ('cic', '070304-10-0516'),
        ('kk', 'KANAK-KANAK / CHILD', True), ('cname', 'Nama Penuh LAKSHMI A/P ZORVAN'),
        ('dob', 'Tarikh Lahir 04 MAC 2007'), ('pob', 'Tempat Kelahiran HOSPITAL CONTOH, SHAH ALAM'),
        ('area', 'Kawasan Pendaftaran SHAH ALAM'),
        ('bapa', 'BAPA / FATHER', True), ('fname', 'Nama Penuh ZORVAN A/L KELTHAR'),
        ('fic', 'No. Kad Pengenalan 750415-10-1111'), ('fciti', 'Taraf Kewarganegaraan WARGANEGARA'),
        ('ibu', 'IBU / MOTHER', True), ('mname', 'Nama Penuh VELANI A/P RAMDHEV'),
        ('mic', 'No. Kad Pengenalan 780921-10-2222'), ('mciti', 'Taraf Kewarganegaraan WARGANEGARA'),
        ('cert', 'Disahkan bahawa maklumat di atas adalah benar'),
        ('reg2', 'PENDAFTAR BESAR KELAHIRAN DAN KEMATIAN MALAYSIA')], step=20)


def leaver_doc():
    return _stack([
        ('h1', 'SEKOLAH MENENGAH KEBANGSAAN ZELVORA', True), ('h2', 'JALAN CONTOH, 40000 SHAH ALAM'),
        ('title', 'SIJIL BERHENTI SEKOLAH', True), ('name', 'Nama Murid : DEVAN A/L KORTHIK'),
        ('ic', 'No. Kad Pengenalan : 070304-10-0516'), ('dob', 'Tarikh Lahir : 04 MAC 2007'),
        ('pob', 'Tempat Lahir : SHAH ALAM'), ('enter', 'Tarikh Masuk Sekolah : 02 JANUARI 2020'),
        ('conduct', 'Kelakuan : TERPUJI'), ('leave', 'Tarikh Berhenti Sekolah : 28 NOVEMBER 2024'),
        ('why', 'Sebab Berhenti Sekolah : TAMAT PERSEKOLAHAN'), ('post', 'Jawatan : KETUA PENGAWAS'),
        ('note', 'Catatan : MURID BERKELAKUAN BAIK'), ('sign', 'Tandatangan Pengetua')], step=22)


def water_doc():
    return _stack([
        ('h1', 'Air Selangor', True), ('h2', 'BIL AIR', True), ('name', 'RAMESH A/L ZOLVANTHE'),
        ('a1', 'NO 12 JALAN CONTOH 5'), ('a2', '47000 SUNGAI BULOH'), ('l1', 'No. Akaun'),
        ('acct', '2200113344'), ('l2', 'Tarikh Bil'), ('date', '08/05/2026'), ('l3', 'Tempoh Bil'),
        ('per', '01/04/2026 - 30/04/2026'), ('l4', 'Penggunaan'), ('use', '18 meter padu'),
        ('l5', 'Tarif Domestik'), ('prev', 'Baki Terdahulu RM 0.00'),
        ('cur', 'Bil Semasa (Bayar Sebelum 22/05/2026) RM 38.50'),
        ('pay', 'Jumlah Perlu Dibayar RM 38.50')], step=20)


DOCS2 = {
    'bc': ('birth_certificate', bc_doc, [
        ('name', 'paste', [('cname', 'Nama Penuh PRIYA A/P KELVARA')], 'child name patched'),
        ('date', 'text', [('dob', 'Tarikh Lahir 04 MAC 2006')], 'child date of birth moved a year'),
        ('name', 'paste', [('mname', 'Nama Penuh SUNITA A/P KELMORA')], 'mother name patched'),
        ('number', 'text', [('reg', 'No. Daftar KZ 46719')], 'register number changed'),
    ]),
    'leaver': ('school_leaving_cert', leaver_doc, [
        ('name', 'paste', [('name', 'Nama Murid : KUMAR A/L ZENTHIRAN')], 'pupil name patched'),
        ('conduct', 'text', [('conduct', 'Kelakuan : CEMERLANG')], 'conduct raised'),
        ('date', 'text', [('leave', 'Tarikh Berhenti Sekolah : 28 NOVEMBER 2023')], 'leaving date moved a year'),
        ('ic', 'paste', [('ic', 'No. Kad Pengenalan : 070304-10-0517')], 'IC number patched'),
    ]),
    'water': ('water_bill', water_doc, [
        ('amount', 'text', [('cur', 'Bil Semasa (Bayar Sebelum 22/05/2026) RM 18.50')],
         'current charge lowered, total left'),
        ('amount_consistent', 'paste', [('cur', 'Bil Semasa (Bayar Sebelum 22/05/2026) RM 18.50'),
                                        ('pay', 'Jumlah Perlu Dibayar RM 18.50')],
         'current charge and total both lowered'),
        ('date', 'text', [('date', '08/11/2026')], 'bill date moved far from the billing period'),
        ('name', 'paste', [('name', 'KUMAR A/L ZENTHIRAN')], 'bill holder name patched'),
    ]),
}
