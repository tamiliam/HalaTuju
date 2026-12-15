"""UTM's private wing written as ONE word, "UTMSPACE", on an offer letter (TD-1089).

UTMSPACE is the fee-paying arm of the public university UTM, so its offer is an IPTS offer ("Rule not met").
The TWO-word form "UTM SPACE" folds to the lone word SPACE and stays where it always was, untouched:
`results_doc._private_arm_offer` on the page and `offer_private.names_private_body` on the read fields.

The one word is also the wing's web and e-mail domain, a campus in a UTM campus list, a building in an address,
a phone line, a director on a copy line and the place of a preparatory course, all on PUBLIC UTM letters. A wrong
"private" blocks an honest student, so the one word marks a letter private ONLY:

* (a) as the read INSTITUTION (`institution_names_wing`), or
* (b) on the page, when it is a heading line of its OWN (not one of a campus list) AND the officer who signs
  names it as his office (`wing_issues_page`). Both, never one.

Anywhere else it says nothing. Web and e-mail addresses are masked on the raw text first. Pure.
"""
import re

from .offer_reading import _folded_lines, _letterhead_lines, _page

# ── Addresses ─────────────────────────────────────────────────────────────────────────────
_TOP = r'(?:edu|com|org|net|gov)'
_ADDRESSES = (
    # The wing's own domain, however OCR spaces or breaks it ("utmspace . edu . my", "utmspace edu my").
    re.compile(rf'\butm\s*space(?:\s*\.\s*{_TOP}\b(?:\s*\.\s*my\b)?|\s+{_TOP}\s+my\b|\.my\b)(?:/\S*)?', re.I),
    re.compile(r'(?:https?://|\bwww\.)\S+', re.I),
    re.compile(r'\S+@[\w-]+(?:\.[\w-]+)+', re.I),
    re.compile(r'@\S+'),                                                 # a handle or a cut e-mail
    re.compile(rf'\b(?:[\w-]+\.)+(?:{_TOP}|my)\b(?:/\S*)?', re.I),       # "space.edu.my", "facebook.com/utmspace"
)


def without_addresses(text) -> str:
    """The raw text with every web and e-mail address taken out."""
    text = str(text or '')
    for address in _ADDRESSES:
        text = address.sub(' ', text)
    return text


_ONE = ' UTMSPACE '


def _folded(text):
    return _folded_lines(without_addresses(text))


# ── (a) The read institution ──────────────────────────────────────────────────────────────
def institution_names_wing(institution) -> bool:
    """The read INSTITUTION names the wing in one word (an address in it says nothing)."""
    return _ONE in _page(_folded(institution))


# ── (b) The page: its own heading line AND the officer who signs ──────────────────────────
#: A neighbour such as "UTM Kuala Lumpur": the one word is then a campus in a list, not the heading.
_CAMPUS = re.compile(r' UTM [A-Z0-9]')
#: The words that close a letter; the officer who signs is below them.
_SIGNING = (' YANG BENAR ', ' YANG IKHLAS ', ' MENJALANKAN AMANAH ', ' MENURUT PERINTAH ', ' SEKIAN ',
            ' YOURS SINCERELY ', ' YOURS FAITHFULLY ')
_OFFICER = re.compile(r' (?:PENGARAH|DEKAN|PENDAFTAR|KETUA|PENGURUS|DIRECTOR|DEAN|REGISTRAR|HEAD|MANAGER)(?= )')
#: A line that is not the officer's own office: a copy or contact line, an address, a sentence, a course.
_NOT_OFFICE = re.compile(r' (?:S K|SK|C C|CC|SALINAN|EDARAN|PERTANYAAN|HUBUNGI|ENQUIR(?:Y|IES)|CONTACT|TEL|TELEFON|'
                         r'FAKS|FAX|EMEL|EMAIL|E MEL|ARAS|BANGUNAN|JALAN|LEVEL|BUILDING|INSTAGRAM|FACEBOOK|KURSUS|'
                         r'COURSE|PERSEDIAAN|DI|KE|OLEH|BAGI|DENGAN|KERJASAMA|TEMPAT|AT|BY|WITH)(?= )')
#: The officer's office is the university itself (or one of its campuses): the wing after it is not his.
_UNIVERSITY = re.compile(r' (?:UNIVERSIT[IY]|UTM)(?= )')
_HEADING_LINES, _SIGNATURE_LINES, _OFFICE_LINES, _OFFICE_WORDS = 12, 10, 2, 8


def _heading_line(lines) -> bool:
    """A line of the letterhead that is the one word and nothing else, with no UTM campus beside it."""
    head = _letterhead_lines(lines)[:_HEADING_LINES]
    for i, ln in enumerate(head):
        beside = head[max(i - 1, 0):i] + head[i + 1:i + 2]
        if ln == _ONE and not any(_CAMPUS.match(b) for b in beside):
            return True
    return False


def _officer_office(lines) -> list:
    """The office of the FIRST officer below the closing words: the rest of his title line and the lines under
    it, up to the next officer. Empty when a copy or contact line comes first."""
    at = next((i for i, ln in enumerate(lines) if any(s in ln for s in _SIGNING)), None)
    if at is None:
        return []
    block = lines[at + 1:at + 1 + _SIGNATURE_LINES]
    for i, ln in enumerate(block):
        title = _OFFICER.search(ln)
        if title:
            office = [f' {ln[title.end():].strip()} ']
            for under in block[i + 1:i + 1 + _OFFICE_LINES]:
                if _OFFICER.search(under):
                    break
                office.append(under)
            return office
        if _NOT_OFFICE.search(ln):
            return []
    return []


def _signed_by_wing(lines) -> bool:
    """The officer who signs names the wing as his office, before any university, copy, contact or address."""
    for part in _officer_office(lines):
        if len(part.split()) > _OFFICE_WORDS or _NOT_OFFICE.search(part):
            return False
        wing, university = part.find(_ONE), _UNIVERSITY.search(part)
        if wing >= 0 and not (university and university.start() < wing):
            return True
        if university:
            return False
    return False


def wing_issues_page(ocr_text) -> bool:
    """The page is the wing's own letter: the one word is a heading line of its own AND the signer's office."""
    lines = _folded(ocr_text)
    return _ONE in _page(lines) and _heading_line(lines) and _signed_by_wing(lines)


def private_arm_veto(ocr_text) -> bool:
    """The offer letter's private-arm veto: `results_doc._private_arm_offer` (its phrases and the lone SPACE, as
    before) or the one word as the letter's own issuer."""
    from .results_doc import _private_arm_offer
    return _private_arm_offer(ocr_text) or wing_issues_page(ocr_text)
