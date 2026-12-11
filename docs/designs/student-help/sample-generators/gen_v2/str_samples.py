"""The two STR samples (owner item 2026-12-02): 1) the Kementerian Kewangan STR approval LETTER,
2) the MySTR "Semakan Status" screen WITH "Maklumat Pembayaran" OPEN (dated payment rows).

Replaces the single str.py drawing, whose "Maklumat Pembayaran" was closed: a closed section has no
payment date, so the engine cannot pin the year and the page never reads "current"
(income_engine/str_route.py `_str_currency`; docs/scholarship/str-proof-spec.md section 2).

Each picture is the document alone (the "What we check" panel is NOT drawn: the modal shows the check
list as text, TD-852). The numbered red callouts stay: they match the numbered list under the picture.
Same helpers (common.py), the same made-up person as str.py, the same SAMPLE / CONTOH stamps.

    python <this file> [OUT_DIR]      (default: ../designs/samples_v2/, as the other gen_v2 scripts)

writes OUT_DIR/str_letter.svg and OUT_DIR/str_portal.svg.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import T, R, L, callout, stamp, svg  # noqa: E402

NAME = "NAMA CONTOH BIN CONTOH"      # the made-up person of str.py
IC = "000000-00-0000"


def frame(page, pw, ph):
    """The document at (20,20), clipped, on a canvas just big enough for it (20 px margin)."""
    body = (f'<defs><clipPath id="c"><rect width="{pw}" height="{ph}"/></clipPath></defs>'
            f'<g transform="translate(20,20)"><g clip-path="url(#c)">{R(0, 0, pw, ph, "#fff", "#bbb", 1)}{page}</g></g>')
    return svg(pw + 40, ph + 40, body)


# ---------------------------------------------------------------- 1. the approval letter
def letter():
    F = "Arial, Helvetica, sans-serif"
    W, H = 410, 860

    def t(x, y, s, size=13, w="normal", fill="#111", a="start", **kw):
        return T(x, y, s, size, w, fill, a, F, **kw)

    b = [R(0, 0, W, H, "#fff")]
    # letterhead: a crest placeholder (as gen_v3 `logo`), the ministry, a made-up address
    b.append(R(20, 22, 56, 56, "#e3e5e8", "#b8bcc2", 1, 4) + t(48, 54, "LOGO", 11, "bold", "#8a9099", "middle"))
    b.append(t(88, 44, "KEMENTERIAN KEWANGAN", 17, "bold"))
    b.append(t(88, 65, "MALAYSIA", 17, "bold"))
    b.append(t(88, 84, "Persiaran Contoh, 00000 Putrajaya", 10.5, "normal", "#444"))
    b.append(L(20, 100, 390, 100, "#222", 1.5))
    # reference and date
    b.append(t(190, 124, "No. Rujukan", 12, "normal", "#333") + t(268, 124, ": STR/00/0000", 12, "bold"))
    b.append(t(190, 144, "Tarikh", 12, "normal", "#333") + t(268, 144, ": 09/01/2026", 12, "bold"))
    # addressee
    b.append(t(20, 176, NAME, 13, "bold"))
    b.append(t(20, 194, "No. 1, Jalan Contoh, Taman Contoh,", 12, "normal", "#222"))
    b.append(t(20, 210, "00000 Bandar Contoh, Selangor", 12, "normal", "#222"))
    b.append(t(20, 242, "Tuan/Puan,"))
    b.append(t(20, 270, "SUMBANGAN TUNAI RAHMAH (STR) DAN SUMBANGAN", 13, "bold"))
    b.append(t(20, 287, "ASAS RAHMAH (SARA) TAHUN 2026", 13, "bold"))
    b.append(t(20, 316, "Dengan hormatnya saya merujuk kepada perkara di atas."))
    body2 = ["2.   Sukacita dimaklumkan bahawa permohonan STR dan",
             "SARA 2026 tuan/puan telah diluluskan.",
             "Tuan/Puan layak STR 2026 dengan jumlah RM2,000",
             "setahun manakala kelayakan SARA 2026 tuan/puan",
             "sebanyak RM1,200 setahun."]
    for i, s in enumerate(body2):
        b.append(t(20, 344 + i * 19, s))
    # recipient box (the name and IC the engine matches)
    b.append(R(20, 438, 370, 58, "#f5f6f8", "#9aa0a6", 1, 4))
    b.append(t(32, 460, "Nama Penerima", 12.5, "normal", "#333") + t(140, 460, ":", 12.5) + t(150, 460, NAME, 12.5, "bold"))
    b.append(t(32, 484, "No. Pengenalan", 12.5, "normal", "#333") + t(140, 484, ":", 12.5) + t(150, 484, IC, 12.5, "bold"))
    b.append(t(20, 528, "3.   Status terkini STR boleh disemak di portal MySTR."))
    b.append(t(20, 556, "4.   Sekiranya terdapat pertanyaan lanjut berhubung"))
    b.append(t(20, 575, "kelayakan STR, sila hubungi talian 00-0000 0000."))
    b.append(t(20, 608, "Sekian, terima kasih."))
    b.append(t(20, 660, "Surat ini ialah cetakan komputer dan tidak", 11, "normal", "#555", style="italic"))
    b.append(t(20, 676, "memerlukan tandatangan.", 11, "normal", "#555", style="italic"))
    b.append(t(390, 842, "Halaman 1 / 1", 10, "normal", "#777", "end"))
    page = "".join(b)
    page += (callout(388, 54, 330, 54, 1, 15, 17) + callout(388, 466, 356, 466, 2, 15, 17)
             + callout(388, 356, 272, 356, 3, 15, 17) + callout(388, 168, 352, 146, 4, 15, 17))
    page += stamp(205, 470, 520, 90, 56, -50, 0.22) + stamp(205, 225, 360, 60, 34, -12, 0.22)
    return frame(page, W, H)


# ---------------------------------------------------------------- 2. the MySTR screen, payment section open
def portal():
    F = "Roboto, 'Segoe UI', Arial, sans-serif"
    NAVY = "#0b3a7a"
    W, H = 390, 860

    def t(x, y, s, size=15, w="normal", fill="#222", a="start"):
        return T(x, y, s, size, w, fill, a, F)

    def chevron(y, up):
        a, c = (y + 4, y - 4) if up else (y - 4, y + 4)
        return f'<polyline points="350,{a} 358,{c} 366,{a}" fill="none" stroke="#333" stroke-width="2"/>'

    def info(cx, cy):
        return f'<circle cx="{cx}" cy="{cy}" r="8" fill="#0a2a8a"/>' + t(cx, cy + 4, "i", 11, "bold", "#fff", "middle")

    b = [R(0, 0, W, H, "#fff")]
    # app bar, as str.py, with the portal name
    b.append(R(0, 0, W, 56, NAVY))
    for i in range(3):
        b.append(R(16, 20 + i * 7, 20, 3, "#fff", rx=1))
    b.append(t(48, 35, "MySTR", 18, "bold", "#fff"))
    b.append(R(300, 12, 76, 34, "#fff", rx=6))
    b.append('<circle cx="323" cy="29" r="7" fill="none" stroke="#333" stroke-width="3"/>')
    b.append('<polygon points="345,27 357,27 351,34" fill="#333"/>')
    b.append(t(20, 86, "Semakan Status", 18, "bold", NAVY))
    b.append(L(20, 98, 370, 98, "#e3e7ee", 1))
    b.append(t(20, 120, "Maklumat Pemohon", 14, "bold", "#222"))
    b.append(t(20, 144, "Nama", 12, "normal", "#777") + t(20, 164, NAME, 15, "bold"))
    b.append(t(20, 190, "No. MyKad", 12, "normal", "#777") + t(20, 210, IC, 15, "bold"))
    b.append(t(20, 236, "Status Pedalaman", 12, "normal", "#777") + t(20, 256, "Tidak", 14))
    b.append(t(20, 284, "Status Permohonan Semasa", 14, "bold") + info(214, 279))
    b.append(R(16, 294, 360, 38, "#e8f6ec", rx=4) + t(28, 320, "Lulus", 19, "bold", "#1b7f3b"))
    b.append(t(20, 358, "Fasa Bayaran", 14, "bold"))
    for i, h in enumerate(["Fasa 1", "Fasa 2", "Fasa 3", "Fasa 4"]):
        b.append(t(20 + i * 84, 382, h, 13, "bold"))
    b.append(L(20, 390, 370, 390, "#ddd", 1))
    for i, v in enumerate(["500", "500", "500", "0"]):
        b.append(t(20 + i * 84, 410, v, 14))
    b.append(L(20, 420, 370, 420, "#ddd", 1))
    b.append(t(20, 444, "Jumlah Telah Dibayar", 13, "bold") + t(370, 444, "RM 1,500", 14, "normal", "#222", "end"))
    b.append(t(20, 468, "Jumlah Bayaran Keseluruhan STR", 13, "bold") + t(370, 468, "RM 2,000", 14, "normal", "#222", "end"))
    # the accordion: three rows closed, "Maklumat Pembayaran" OPEN with its dated payment rows
    y = 484
    for lab in ["Sumbangan Asas Rahmah", "Alasan Permohonan"]:
        b.append(R(0, y, W, 43, "#e9f2fb", "#d5e3f3", 1) + t(20, y + 27, lab, 15, "bold") + chevron(y + 22, False))
        y += 44
    b.append(R(0, y, W, 43, "#cfe2f7", "#b9d2ee", 1) + t(20, y + 27, "Maklumat Pembayaran", 15, "bold") + chevron(y + 22, True))
    y += 44                                                            # 616: the open section
    b.append(R(0, y, W, 120, "#fff", "#d5e3f3", 1))
    b.append(t(20, y + 24, "Fasa", 12, "bold", "#555") + t(96, y + 24, "Tarikh Kredit", 12, "bold", "#555")
             + t(370, y + 24, "Jumlah (RM)", 12, "bold", "#555", "end"))
    b.append(L(20, y + 32, 370, y + 32, "#ddd", 1))
    for i, (f, d) in enumerate([("Fasa 1", "20/01/2026"), ("Fasa 2", "15/04/2026"), ("Fasa 3", "18/08/2026")]):
        yy = y + 54 + i * 26
        b.append(t(20, yy, f, 14) + t(96, yy, d, 14, "bold") + t(370, yy, "500.00", 14, "normal", "#222", "end"))
    y += 124                                                           # 740
    b.append(R(0, y, W, 43, "#e9f2fb", "#d5e3f3", 1) + t(20, y + 27, "Maklumat Anak", 15, "bold") + chevron(y + 22, False))
    b.append(R(120, 850, 150, 10, "#2b8be0", rx=3))
    page = "".join(b)
    page += (callout(354, 182, 250, 166, 1, 15, 17) + callout(354, 313, 300, 313, 2, 15, 17)
             + callout(300, 600, 196, 600, 3, 15, 17) + callout(250, 696, 186, 696, 4, 15, 17))
    page += stamp(195, 470, 520, 90, 56, -50, 0.22) + stamp(195, 130, 360, 60, 34, -12, 0.22)
    return frame(page, W, H)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "../designs/samples_v2/"
    os.makedirs(out, exist_ok=True)
    for name, make in (("str_letter", letter), ("str_portal", portal)):
        with open(os.path.join(out, name + ".svg"), "w", encoding="utf-8") as fh:
            fh.write(make())
        print("wrote", os.path.join(out, name + ".svg"))
