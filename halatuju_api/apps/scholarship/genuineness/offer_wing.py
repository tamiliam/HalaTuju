"""UTM's private wing, UTM SPACE, on an offer letter (TD-1089): the one home of the rule.

UTMSPACE is the fee-paying arm of the public university UTM, so its offer is an IPTS offer ("Rule not met").
A letter writes the name as two words or as one:

* TWO words ("UTM SPACE") fold to the lone word SPACE (never AEROSPACE). On a page it counts anywhere, as before.
* ONE word ("UTMSPACE") counts on a page only where the letter names its ISSUER: the heading, the title, an issuer
  label, the officer who signs. A public UTM letter may mention the wing in a sentence, a contact block or a copy
  line, and a wrong "private" blocks an honest student.
* A web or e-mail address folds to the same letters and says nothing, so addresses are masked on the RAW text,
  before any folding.

A stored field (institution, issuer) is already the issuer: either form counts there. A PROGRAMME counts on
"UTMSPACE" and "UTM SPACE", never on SPACE alone: a public university can teach space science. Pure.
"""
import re

from .offer_reading import _SALUTE, _TITLE, _folded_lines, _letterhead_block, _letterhead_lines, _page

# ── Addresses ─────────────────────────────────────────────────────────────────────────────
_TOP = r'(?:edu|com|org|net|gov)'
_ADDRESSES = (
    # The wing's own domain, however OCR spaces or breaks it ("utmspace . edu . my", "utmspace edu my").
    re.compile(rf'\butm\s*space(?:\s*\.\s*{_TOP}\b(?:\s*\.\s*my\b)?|\s+{_TOP}\s+my\b|\.my\b)(?:/\S*)?', re.I),
    re.compile(r'(?:https?://|\bwww\.)\S+', re.I),
    re.compile(r'\S+@[\w-]+(?:\.[\w-]+)+', re.I),
    re.compile(r'@\S+'),                                                 # a handle or a cut e-mail; "@ UTM SPACE" stays
    re.compile(rf'\b(?:[\w-]+\.)+(?:{_TOP}|my)\b(?:/\S*)?', re.I),       # "space.edu.my", "facebook.com/utmspace"
)


def without_addresses(text) -> str:
    """The raw text with every web and e-mail address taken out."""
    text = str(text or '')
    for address in _ADDRESSES:
        text = address.sub(' ', text)
    return text


# ── Stored fields ─────────────────────────────────────────────────────────────────────────
_ONE = ' UTMSPACE '
_LONE = ' SPACE '


def _folded_field(text) -> str:
    return _page(_folded_lines(without_addresses(text)))


def place_names_wing(text) -> bool:
    """A read institution / issuer names the wing, in one word or two."""
    line = _folded_field(text)
    return _ONE in line or _LONE in line


def programme_names_wing(text) -> bool:
    """A read programme names the wing itself; SPACE alone is a subject ("Space Science")."""
    line = _folded_field(text)
    return _ONE in line or ' UTM SPACE ' in line


def read_line_is_private_arm(text) -> bool:
    """`results_doc._private_arm_offer` for a letter's READ fields joined in one line, where there is no page to
    tell an issuer from a mention: the private-arm phrases, or the wing in either form."""
    from .results_doc import _PRIVATE_ARM_PHRASES, _norm_fold_upper_alnum
    line = _norm_fold_upper_alnum(text)
    return any(p in line for p in _PRIVATE_ARM_PHRASES) or place_names_wing(text)


# ── The page ──────────────────────────────────────────────────────────────────────────────
#: The line speaks ABOUT the wing: an enquiry, a partner, a copy, a web page.
_ABOUT = re.compile(r' (?:PERTANYAAN|HUBUNGI|MENGHUBUNGI|ENQUIR(?:Y|IES)|INQUIR(?:Y|IES)|CONTACT|KERJASAMA|RAKAN|PARTNER|'
                    r'COLLABORATION|S K|C C|SALINAN|LAMAN WEB|LAMAN SESAWANG|WEBSITE|PORTAL|FACEBOOK)(?= )')
#: Words of a sentence, never of a heading, a title or a signature ("MAY" is left out: it is a month).
_SENTENCE = re.compile(r' (?:BOLEH|ADALAH|AKAN|BAHAWA|SUKACITA|KURSUS PENDEK|SHORT COURSES?|IS|ARE|CAN|WILL)(?= )')
_OFFERED = re.compile(r' (?:DITAWARKAN|DIKENDALIKAN|OFFERED|CONDUCTED)(?= )')      # a title may say this
_LABEL = (r' (?:DIKELUARKAN OLEH|ISSUED BY|(?:ENTITI|BADAN) PENGENDALI|OPERATING (?:ENTITY|BODY)|INSTITUSI|INSTITUTION|'
          r'FAKULTI|FACULTY|PUSAT PENGAJIAN)')
_LABELLED = re.compile(rf'{_LABEL}(?= )')
_LABEL_ALONE = re.compile(rf'{_LABEL} ')
_GOES_ON = (' YANG ', ' DAN ', ' ATAU ', ' THAT ', ' AND ', ' OR ')      # the line before ends inside a sentence
_SIGNING = (' YANG BENAR ', ' YANG IKHLAS ', ' MENJALANKAN AMANAH ', ' MENURUT PERINTAH ', ' SEKIAN ',
            ' YOURS SINCERELY ', ' YOURS FAITHFULLY ')
_OFFICER = re.compile(r' (?:PENGARAH|DEKAN|PENDAFTAR|KETUA|PENGURUS|DIRECTOR|DEAN|REGISTRAR|HEAD|MANAGER)(?= )')
_UNIVERSITY = re.compile(r' UNIVERSIT[IY](?= )')
_HEADING_LINES, _TITLE_WORDS, _SHORT_WORDS, _SIGNATURE_LINES = 12, 20, 8, 10


def _about(line) -> bool:
    return bool(_ABOUT.search(line))


def _running(line) -> bool:
    return bool(_SENTENCE.search(line) or _OFFERED.search(line))


def _word_count(line) -> int:
    return len(line.split())


def _on_heading(lines) -> bool:
    """Above the title and the salutation; an enquiry line and the line under it say nothing."""
    before = ' '
    for ln in _letterhead_lines(lines)[:_HEADING_LINES]:
        if _ONE in ln and not (_about(ln) or _about(before) or _running(ln)):
            return True
        before = ln
    # A glued text layer is one long line: only its text before the letter proper.
    return any(_ONE in ln and not (_about(ln) or _running(ln)) for ln in _letterhead_block(lines)[:1])


def _on_title(lines) -> bool:
    """On the first title line, or on the one or two short lines that finish it."""
    at = next((i for i, ln in enumerate(lines) if any(t in ln for t in _TITLE)), None)
    if at is None or _word_count(lines[at]) > _TITLE_WORDS or _about(lines[at]) or _SENTENCE.search(lines[at]):
        return False
    if _ONE in lines[at]:
        return True
    for ln in lines[at + 1:at + 3]:
        if _word_count(ln) > _SHORT_WORDS or _about(ln) or _running(ln) or any(s in ln for s in _SALUTE):
            return False
        if _ONE in ln:
            return True
    return False


def _on_label(lines) -> bool:
    """The value of an issuer label at the start of a line, on that line or alone on the next."""
    for i, ln in enumerate(lines):
        before, after = lines[i - 1] if i else ' ', lines[i + 1] if i + 1 < len(lines) else ' '
        if _ONE not in ln or _word_count(ln) > _SHORT_WORDS or _about(ln) or _running(ln) or _running(after):
            continue
        if _LABELLED.match(ln) and not before.endswith(_GOES_ON):
            return True
        if ln.startswith(_ONE) and _LABEL_ALONE.fullmatch(before):
            return True
    return False


def _on_signature(lines) -> bool:
    """Below the closing words, the officer's own office: no university named first, no enquiry or copy line."""
    at = next((i for i, ln in enumerate(lines) if any(s in ln for s in _SIGNING)), None)
    if at is None:
        return False
    officer = False
    for ln in lines[at:at + _SIGNATURE_LINES]:
        if _about(ln) or _running(ln):
            return False
        title = _OFFICER.search(ln)
        if title:
            officer, ln = True, ln[title.end():]
        if not officer:
            continue
        wing, university = ln.find(_ONE), _UNIVERSITY.search(ln)
        if wing >= 0 and not (university and university.start() < wing):
            return True
        if university:
            officer = False
    return False


def page_names_wing(ocr_text) -> bool:
    """The page is the wing's letter: "UTM SPACE" anywhere, or "UTMSPACE" where the issuer is named."""
    lines = _folded_lines(without_addresses(ocr_text))
    page = _page(lines)
    if _LONE in page:
        return True
    return _ONE in page and (_on_heading(lines) or _on_title(lines) or _on_label(lines) or _on_signature(lines))
