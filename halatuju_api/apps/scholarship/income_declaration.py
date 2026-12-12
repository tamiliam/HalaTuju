"""INFORMAL income documents — the owner's rule (2026-10-27, after #374; widened 2026-10-28, ruling 2A).

*"An informal income document counts ONLY if it carries a HEADER (issuing body) AND an APPROVER (signed
or stamped by someone — ketua kampung, penghulu, headmaster, employer…). A self-declaration form with no
approver does NOT count. Even when it counts, a declared amount is never Certain."* (Ruling 1A: the cap
covers every declared amount.) Ruling 2A: EVERY informal document, not only a recognised declaration form.

**Which documents are informal** (`is_informal`): every supporting income document (`income_support_doc`
— a penghulu / JKKK / employer letter, a bank statement, a declaration); and a payslip the salary model
reads as the INFORMAL family or as a DECLARATION form (`authenticity.doc_seen`). A formal payslip, an EPF
statement and an unscored payslip are not (no genuineness signal is our gap, not the family's — TD-410).

**What the read must find**, in the approval fields read off the document's IMAGE by one multimodal call
(`APPROVAL_FIELDS`, `read_approval` — review round 2: OCR text cannot tell a stamped box from an empty one
whose label is printed, nor see a hand signature): an issuing body (`issuer_header`) and an approver — a visible official stamp / company chop on its own
(owner ruling 3A, 2026-10-28), or a hand signature by a named or titled person (`approver_name` /
`approver_title`; `has_stamp_or_signature` reads "stamp" / "signature" / "no").
Owner ruling 2026-11-03 (request #53): *"We cannot accept a document without a signature. Pay slips are
different."* — so 3A's stamp-alone stays for a payslip (`salary_slip`) only; every other informal document
needs a HANDWRITTEN signature (`has_signature`, a fifth field: "yes" / "no", stamp or no stamp).
#53 follow-up (2026-11-03): the stamp is a sixth field of its own (`has_stamp`, "yes" / "no", signature or
none) — when present it alone decides `stamped`; the one-word mark only decides for a read from before it.

**Never checked is not "missing"** (TD-394: never pass on what nobody has read — and never blame the
family for OUR gap). A document read before these fields existed carries none of them (`approval_unchecked`):
it does not count, and the family is told we are still checking (the gate's existing "try again later"),
never "get it signed"; Check 2 asks nothing about it until it is re-read. A successful image read stores
every key and a failed one (our side) stores none, so the two states stay tellable apart. A non-payslip
read from before `has_signature` whose mark is a STAMP is unchecked too (2026-11-03): whether it is also
signed was never asked — it neither passes nor is refused until it is re-read.

One reader for every door: `income_shown.proof_flagged` (so the gate, the cluster, the verdict, Check 2 and
TD-409's hold), the student's blocker (`member_approval_state`), the coach (`approval_coach`) and the
officer's drawer reason (`missing_reason`).
"""
import re
from datetime import timedelta

from .genuineness.declaration_doc import DECLARATION
from .read_errors import EMPTY_ANSWER

_STR = {'type': 'string'}
#: The approval fields — read from the document's IMAGE (`read_approval`), never from its OCR text.
#: `has_signature` (2026-11-03 ruling): a hand signature anywhere, stamp or no stamp — the single
#: `has_stamp_or_signature` answer cannot tell a stamped document that is ALSO signed from one that is not.
#: `has_stamp` (#53 follow-up, 2026-11-03): the stamp is its own yes/no question too — forced to pick ONE
#: word, the model answered "signature" for a signed AND stamped village form (docs 3023 / 3235 / 4185 /
#: 4204), so its stamp was lost. The single mark stays for back-compat only; it no longer decides a new read.
APPROVAL_FIELDS = {'issuer_header': _STR, 'approver_name': _STR, 'approver_title': _STR,
                   'has_stamp_or_signature': {'type': 'string', 'enum': ['stamp', 'signature', 'no']},
                   'has_signature': {'type': 'string', 'enum': ['yes', 'no']},
                   'has_stamp': {'type': 'string', 'enum': ['yes', 'no']}}
_APPROVAL_SCHEMA = {'type': 'object', 'properties': APPROVAL_FIELDS, 'required': list(APPROVAL_FIELDS)}
#: Review round 2: a TEXT read cannot see ink. Real forms print their box labels ("Cop dan tandatangan",
#: "Tandatangan dan Cop Rasmi") whether the box is stamped or EMPTY, and a hand signature has no text at
#: all — so the approval is read from the picture, in its own multimodal call.
#: Request #53 (2026-11-03): a Ketua Kampung's borderless blue NAME stamp (name, title, village; no seal) was
#: read as "signature" with no header, so an approved village form was refused. A stamped name block is a
#: stamp; printed or typed text, in any font or position, still is not (a false stamp would let an
#: unapproved form count — review 2026-11-03 widened that guard from "the form's own print").
#: Owner ruling 2026-11-03 (#53): a non-payslip document needs a signature, so `has_signature` is asked on
#: its own — a stamped name block or a printed name is not one.
#: #53 follow-up (2026-11-03): the stamp is asked on its own too (`has_stamp`); the one-word mark is secondary.
#: Student help H1 (2026-11-15, application #552): a Ketua Kampung's name stamp sat on the approver's Nama /
#: Alamat lines while the printed "Cop Rasmi" box stayed EMPTY; the read said has_stamp "no" ("the box is
#: empty"), so a signed, stamped form was refused "no issuing body". A stamp ANYWHERE in the approver's
#: section counts and an empty box never cancels it; one outside that section (the applicant's own part)
#: does not — but only on a form that HAS an approver's section: a document with none (an informal payslip)
#: keeps the earlier reading, its issuer's chop counting anywhere on the page. A declaration or village
#: head's form always has an approver's section, even a blank one (rebase hardening, same 1.28.0).
#: Rules (`approval_missing`) unchanged; stored reads move only when re-read.
APPROVAL_PROMPT = (
    'This image is a Malaysian income document (an employer\'s or village head\'s letter, an informal '
    'payslip, or an income declaration form). Look at the PICTURE, not just the words. Return: '
    '"issuer_header" = the issuing body printed as the letterhead / header (an employer, school, village '
    'committee, government office) — empty if there is none, and never the form\'s own title; '
    '"approver_name" = the name of the person who CONFIRMED / APPROVED it (not the person declaring the '
    'income), empty if none; "approver_title" = their position (e.g. Ketua Kampung, Penghulu, Guru Besar, '
    'Pengurus), empty if none. Answer the two deciding questions SEPARATELY — a page can have both: '
    '"has_stamp" = "yes" ONLY if the stamp / chop of the APPROVER or the ISSUING BODY is visible — an ink '
    'or rubber-stamp impression such as the official\'s name-block stamp, or an office / company seal or '
    'chop by the signature or in the approval box, or ANYWHERE ELSE IN THE APPROVER\'S SECTION (beside or '
    'over the signature, on or over the approver\'s Nama / Jawatan / Alamat lines) — whether or not there '
    'is also a signature, else "no". Look at the WHOLE approver\'s section, not only inside the box: a '
    'printed stamp box (e.g. "Cop Rasmi") left EMPTY does NOT cancel a stamp impressed elsewhere in that '
    'section. ONLY on a form that HAS an approver\'s section (an income declaration or a village head\'s '
    'form), a stamp OUTSIDE the approver\'s section (e.g. in the applicant\'s or declarant\'s own part of '
    'the form) is NOT the approver\'s stamp. A declaration or village head\'s form ALWAYS has an '
    'approver\'s section, even if it is left blank. A document with NO approver\'s section (e.g. an informal '
    'payslip) has no such limit: the issuing body\'s stamp / chop counts wherever it is visible on the page. '
    'A copy-certification stamp ("SALINAN DIAKUI SAH", a true-copy stamp), a received / date stamp '
    '("DITERIMA"), a postal stamp and similar stamps are NOT a stamp for this question. '
    'A rubber-stamped NAME BLOCK IS a stamp: '
    'a name and/or title / position and/or place impressed in stamp ink (often blue or purple, slightly '
    'uneven, faded or tilted; in a photocopy or black-and-white scan a stamp may be black or grey), WITH '
    'OR WITHOUT a border, round seal or crest. Printed, typed or computer-filled text anywhere on the '
    'document (even in a different font, size or position, and however official it reads) is NOT a '
    'stamp; only ink visibly impressed by a rubber stamp is. Handwriting, even in block capitals or blue '
    'ink, is NOT a stamp. '
    '"has_signature" = "yes" ONLY if a HANDWRITTEN signature (a pen-drawn signature or initials) is '
    'visible anywhere on the page, whether or not there is also a stamp, else "no". Only a pen-drawn '
    'signature or initials is a signature: a name written out by hand in block capitals is not. A stamped name '
    'block, a rubber stamp, a printed or typed name, a name written out by hand in block capitals and an '
    'empty signature line are NOT a signature. '
    '"has_stamp_or_signature" is only a secondary summary of those two answers, kept for older records: '
    '"stamp" if "has_stamp" is "yes" (even when there is also a signature), "signature" if only '
    '"has_signature" is "yes", else "no". '
    'Printed labels such as "Cop dan '
    'tandatangan", printed logos, QR codes and EMPTY signature or stamp boxes are NOT a stamp and NOT a '
    'signature — an empty box only says that the box itself holds nothing, so answer "has_stamp" from the '
    'whole approver\'s section (on a document with no approver\'s section, from the whole page). '
    'Leave "approver_name" and "approver_title" EMPTY if the approver line is blank or only '
    'printed: a title must come from the approver\'s own stamp or handwriting, never from a printed label '
    '(e.g. a printed "Ketua Kampung" under an empty line is NOT an approver).')
_INFORMAL_TEXT_FAMILIES = frozenset({'informal', 'declaration'})


def read_approval(doc, ex, ocr_text, image_fn, page=None):
    """Add the approval fields (`APPROVAL_FIELDS`) to a fresh read ``ex`` of an INFORMAL income document — every
    `income_support_doc`, and a payslip whose OCR text the salary model reads as informal or a declaration
    (`genuineness.declaration_doc.income_doc_genuineness`, deterministic, no call) — from ONE multimodal
    Gemini call on the document's image (`image_fn`, the read's own fetch-once helper). ⚠ COST: one extra
    Gemini image call per such document (formal payslips, EPF and every other type: none).

    A read that failed, or a document of another kind, comes back unchanged. If the image cannot be had or
    the call fails — our side, never the family's — the fields are NOT added and the read is marked
    (`APPROVAL_ERROR`, with a window `APPROVAL_UNTIL` stamped at the FIRST failure, TD-390's shape): the
    document stays "not yet checked" (`approval_unchecked`) and the hourly sweep retries it within the window;
    after it, `approval_expired` — the officer checks by eye and the family is asked again.

    #88 v3a: ``page`` is the PDF page number of a LATER page that decided a multi-page salary read (a voucher page,
    `field_extraction._salary_deciding_page`); the same one call then sees THAT page alone, so a stamp on another
    page never approves it. None (page 1 decided, or any other read): the pages as before."""
    if ex.get('error') or not isinstance(ex.get('fields'), dict) or \
            getattr(doc, 'doc_type', '') not in ('salary_slip', 'income_support_doc'):
        return ex

    def failed(why):
        from django.utils import timezone
        prior = getattr(doc, 'vision_fields', None)
        prior = prior if isinstance(prior, dict) else {}
        until = prior.get(APPROVAL_UNTIL)
        if why == EMPTY_ANSWER and prior.get(APPROVAL_ERROR) == EMPTY_ANSWER:
            until = int(timezone.now().timestamp())     # OCR-11: the ONE retry saw a white page again: stop
        return {**ex, APPROVAL_ERROR: why,
                APPROVAL_UNTIL: until or int((timezone.now() + APPROVAL_RETRY_WINDOW).timestamp())}
    from .genuineness.declaration_doc import income_doc_genuineness
    family = income_doc_genuineness(ocr_text or '', doc.doc_type).get('family')
    if doc.doc_type == 'salary_slip' and family not in _INFORMAL_TEXT_FAMILIES:
        return ex
    if _bank_statement(ex['fields'].get('kind'), family, ex['fields'].get('issuer')):
        return ex                                   # owner ruling 4A: the bank's header is enough — no call
    from . import vision
    from .pdf_pages import pdf_pages_png
    data = image_fn()
    if data and vision._is_pdf(getattr(doc, 'content_type', ''), data):
        # Round 3: a form's approval box is often on its LAST page — send the pages stacked (first two +
        # the last, `pdf_pages.MAX_STACKED_PAGES`), still ONE call. Other callers keep page 1 only.
        stacked = _deciding_page_png(data, page) if page and page > 1 else pdf_pages_png(data)
        img, mime = (stacked, 'image/png') if stacked else (None, '')
    else:
        img, mime = vision._as_image_for_gemini(data, getattr(doc, 'content_type', '')) if data else (None, '')
    if img is None:
        return failed('no image')
    if approval_page_white(img):    # OCR-11: a white page is never sent, and never stored as a CHECKED read
        return failed(EMPTY_ANSWER)
    got = vision._call_gemini_json(APPROVAL_PROMPT, _APPROVAL_SCHEMA, image=img, mime_type=mime)
    if not isinstance(got, dict) or got.get('_error'):
        return failed(str((got or {}).get('_error') or 'no answer')[:200] if isinstance(got, dict) else 'no answer')
    approval = {k: (got.get(k) if isinstance(got.get(k), str) else '') for k in APPROVAL_FIELDS}
    return {**ex, 'fields': {**ex['fields'], **approval}}


def _deciding_page_png(data, page):
    """#88 v3a: PDF page ``page`` (1-based) alone, as PNG, or None when it does not render (our side: retried)."""
    from . import pdf_pages
    pngs = pdf_pages.pdf_page_pngs(data, page)
    return pngs[page - 1] if len(pngs) >= page else None


#: OCR-11 round 1: a pixel darker than this grey level (0-255) is ink. Paper in a phone photo, a scanner's
#: grey and every printed or written mark sit below it; a white render and JPEG noise on white sit above it.
PAGE_INK_LEVEL = 200
#: The share of ink pixels under which the image the approval read would send is a WHITE page (a blank
#: render, or white apart from a footer "Page 1 of 1" or a thin bar). Set from the fixture measurement
#: (CHANGELOG, OCR-11 round 1): every genuine income scan and photo sits far above it.
WHITE_PAGE_INK_SHARE = 0.002
#: OCR-11 round 2, a decompression-bomb guard (`staff_photo.MAX_PIXELS`'s 16 MP): an image larger than this,
#: read from the HEADER (round 4: before any draft, every format), is never decoded here and is not white.
WHITE_CHECK_MAX_PIXELS = 16_000_000
#: Round 3: the only formats the white check opens. Some PIL openers decode the whole image inside `open`,
#: before any size check (an ICO wrapping a huge PNG); any other format is not white (the read goes ahead).
#: TD-701: HEIF is NOT opened here (its decode size is unverified; HEIC is turned into JPEG at upload).
#: Round 4: TIFF dropped (a small header over one huge tile is decoded whole); a TIFF page gets the paid read.
WHITE_CHECK_FORMATS = ('JPEG', 'PNG', 'GIF', 'BMP', 'WEBP')


def approval_page_white(img: bytes) -> bool:
    """OCR-11 round 1 (owner 2026-11-21): the page image itself is (nearly) all white — under
    `WHITE_PAGE_INK_SHARE` of its pixels are ink (`PAGE_INK_LEVEL`). Then nothing on it can be read, so the
    approval read FAILS (`read_errors.EMPTY_ANSWER`, no paid call) instead of a checked read that
    `approval_missing` calls unapproved. Judged on the IMAGE, never on the model's answer: a genuine
    unmarked document (an unsigned typed self-declaration, a handwritten note) answers "no header, no
    approver" too, and must stay a checked, unapproved read. An image PIL cannot open is not white (the
    read is made as before). One C pass over the pixels; a large JPEG is decoded at a reduced scale.
    Round 2: an image over `WHITE_CHECK_MAX_PIXELS`, and a 16/32-bit or float one (modes I, I;16..., F —
    PIL clips those to 8-bit instead of scaling, so dark ink would read as white), is not white either.
    Round 3: only `WHITE_CHECK_FORMATS` are opened, and an image over the cap that is not a baseline JPEG
    is not white BEFORE the draft (libjpeg holds a progressive JPEG's full-size buffer whatever the scale).
    Round 4: the header-size cap applies to EVERY format before any draft or decode (a baseline JPEG with one
    scan per colour is not marked progressive, yet libjpeg holds its full buffer too), and TIFF is no longer
    opened (one huge tile behind a small header is decoded whole)."""
    import io
    from PIL import Image
    try:
        with Image.open(io.BytesIO(img), formats=WHITE_CHECK_FORMATS) as im:   # the header only: nothing is decoded yet
            if im.mode in ('I', 'F') or im.mode.startswith('I;'):
                return False
            if im.width * im.height > WHITE_CHECK_MAX_PIXELS:   # round 4: every format, by the header size
                return False
            if im.format in ('JPEG', 'MPO'):
                im.draft('L', (1600, 1600))
            if im.width * im.height > WHITE_CHECK_MAX_PIXELS:
                return False
            if im.mode in ('RGBA', 'LA') or im.mode in ('PA', 'P') and (im.mode == 'PA' or 'transparency' in im.info):
                # TD-701: paste in greyscale, one 'L' page and an 'L' mask, never a full-size RGBA page
                src = im
                if im.mode in ('PA', 'P'):
                    src = im.convert('RGBA')   # a palette image has no alpha channel until it is converted
                mask = src.getchannel('A')
                page = Image.new('L', src.size, 255)
                page.paste(src.convert('L'), mask=mask)
                grey = page
            else:
                grey = im.convert('L')
        counts = grey.histogram()
        return sum(counts[:PAGE_INK_LEVEL]) < WHITE_PAGE_INK_SHARE * max(1, grey.width * grey.height)
    except Exception:
        return False


#: Round 3 (TD-390's pattern): an approval image read that failed on OUR side is retried by the hourly sweep
#: within this window, stamped at the first failure; after it the read is given up (`approval_expired`).
APPROVAL_ERROR = 'approval_read_error'
APPROVAL_UNTIL = 'approval_read_until'          # epoch seconds, a number on SQLite and Postgres alike
APPROVAL_RETRY_WINDOW = timedelta(hours=72)


def _vf(doc) -> dict:
    vf = getattr(doc, 'vision_fields', None)
    return vf if isinstance(vf, dict) else {}


def approval_expired(doc) -> bool:
    """An informal document whose approval read failed on our side for the whole retry window: no longer
    "still checking" — the officer checks it by eye and the family is asked again (the normal ask)."""
    import time
    vf = _vf(doc)
    if (is_informal(doc) and APPROVAL_ERROR in vf and not any(k in _fields(doc) for k in APPROVAL_FIELDS)
            and float(vf.get(APPROVAL_UNTIL) or 0) <= time.time()):
        return True
    # 2026-11-03: a stamped read from before `has_signature` whose ONE sweep re-read (`APPROVAL_TRIED`) did
    # not land (the old read kept) gives up after the same window — never "still checking" for ever.
    tried = vf.get(APPROVAL_TRIED)
    return (isinstance(tried, (int, float)) and _signature_unknown(doc)
            and tried + APPROVAL_RETRY_WINDOW.total_seconds() <= time.time())


def approval_sweep_gave_up(doc) -> bool:
    """A2.8a (TD-397): the hourly sweep made its ONE approval re-read of this document (`APPROVAL_TRIED`) at
    least `APPROVAL_RETRY_WINDOW` ago, and no approval-image retry window (`APPROVAL_UNTIL`) is still open,
    so the sweep will not read it again (`read_retry.approval_unchecked_documents`). Lead ruling B (A2.8a
    review): the family is NOT asked again for what she sent — the document stays "still checking" for her
    and Check 2 keeps holding its income asks — and the officer's drawer reason says to check it by eye
    (`missing_reason` → `UNREADABLE_REASON`). It does NOT change what the document counts for."""
    import time
    vf = _vf(doc)
    tried = vf.get(APPROVAL_TRIED)
    now = time.time()
    return (isinstance(tried, (int, float)) and tried + APPROVAL_RETRY_WINDOW.total_seconds() <= now
            and float(vf.get(APPROVAL_UNTIL) or 0) <= now)


#: Stamped on a row by the hourly sweep before its approval re-read (`services.read_retry`, epoch seconds).
APPROVAL_TRIED = 'approval_reread_at'

#: The payslip families that are informal income documents (`genuineness.salary_doc` / `declaration_doc`).
_INFORMAL_SLIP_FAMILIES = frozenset({'informal', DECLARATION})


def _seen(doc) -> str:
    from .genuineness.bands import stored_authenticity
    return (stored_authenticity(getattr(doc, 'vision_fields', None)).get('doc_seen') or '').strip().lower()


def is_declaration(doc) -> bool:
    return _seen(doc) == DECLARATION


#: Ruling 4A's banks: the header that makes a bank statement acceptable must NAME one of these (whole words,
#: case-insensitive, matched on the normalised text like every marker list; "BANK" alone is not a bank).
KNOWN_BANKS = ('MAYBANK', 'MALAYAN BANKING', 'CIMB', 'PUBLIC BANK', 'RHB', 'HONG LEONG', 'AMBANK',
               'BANK ISLAM', 'BANK RAKYAT', 'BSN', 'BANK SIMPANAN NASIONAL', 'AGROBANK', 'AFFIN', 'ALLIANCE BANK',
               'OCBC', 'HSBC', 'UOB', 'STANDARD CHARTERED', 'BANK MUAMALAT', 'MBSB', 'AL RAJHI',
               'KUWAIT FINANCE HOUSE')


def _names_a_known_bank(issuer) -> bool:
    import re
    from .genuineness.results_doc import _norm_fold_upper_alnum
    tn = f' {_norm_fold_upper_alnum(issuer or "")} '
    return any(re.search(rf'\b{re.escape(b)}\b', tn) for b in KNOWN_BANKS)


def _bank_statement(kind, seen, issuer) -> bool:
    """Owner ruling 4A (2026-10-28): a bank statement (the text read's own `kind`) is exempt from the approver
    rule — the bank's header is enough — when that header (the text read's `issuer`) NAMES a known Malaysian
    bank (`KNOWN_BANKS`; a self-typed "PENYATA BANK" names none), and unless the scorer reads it as a
    DECLARATION form."""
    return (str(kind or '').strip().lower() == 'bank_statement' and (seen or '') != DECLARATION
            and _names_a_known_bank(issuer))


def is_informal(doc) -> bool:
    """Ruling 2A: a supporting income document, or a payslip read as informal / a declaration form — save a
    bank statement (ruling 4A, `_bank_statement`)."""
    dt = getattr(doc, 'doc_type', '')
    f = _fields(doc)
    if dt == 'income_support_doc':
        # The bank's name may be read from the text (`issuer`) OR off the image (`issuer_header`, hotfix
        # 2026-10-28: a live statement's text read named no issuer, its letterhead did).
        return not (_bank_statement(f.get('kind'), _seen(doc), f.get('issuer'))
                    or _bank_statement(f.get('kind'), _seen(doc), f.get('issuer_header')))
    if dt != 'salary_slip' or _seen(doc) not in _INFORMAL_SLIP_FAMILIES:
        return False
    return not (_seen(doc) == 'informal' and not _read_as_voucher(doc)
                and _names_a_government_body(f.get('issuer_header')))


def _read_as_voucher(doc) -> bool:
    """Request #88 Part 2 (review round 1): a slip the salary model read as a PAYMENT VOUCHER (salary_doc 1.4.0,
    `markers.voucher`) is always informal: a government letterhead never lifts it out of the approval rule (an
    aid voucher printed by a Jabatan is not an official payslip). Review round 2: so is ANY informal read of a
    voucher-TITLED document (`markers.voucher_title`, stored on every 1.4.0 read): one printing a wage label
    (ELAUN) takes the wage-label path, not the voucher rule, and must not escape the approval rule either."""
    from .genuineness.bands import stored_authenticity
    markers = stored_authenticity(getattr(doc, 'vision_fields', None)).get('markers')
    return isinstance(markers, dict) and (markers.get('voucher') is True or markers.get('voucher_title') is True)


#: Hotfix 2026-10-28: a printed payslip / pension statement whose letterhead (read off the IMAGE) names a
#: GOVERNMENT body — a Jabatan / Kementerian / statutory body or the armed forces — is an official statement,
#: not an informal one (live: JHEV veteran pension statements, a Dewan Bahasa dan Pustaka payslip, both scored
#: 'informal' by the text model). Only the INFORMAL family is exempted: a DECLARATION form printed on a
#: ministry's form (a matriculation "Borang Pengesahan Pendapatan") keeps the approver rule, and #374's
#: village forms read no such header.
#: Review of the hotfix: a bare word is too loose ("JABATAN KERJA SENDIRI", "MAJLIS BELIA KAMPUNG"). The
#: header must name a MINISTRY (KEMENTERIAN + its name), a statutory body / the forces by their full name, or a
#: JABATAN together with a second government marker. MAJLIS / LEMBAGA / PERBADANAN alone are dropped.
_MINISTRY = re.compile(r'\bKEMENTERIAN [A-Z]')
_FULL_BODY = re.compile(r'\b(DEWAN BAHASA DAN PUSTAKA|ANGKATAN TENTERA)\b')
_GOVT_SECOND_MARKER = re.compile(r'\b(GOV MY|PUTRAJAYA|PUSAT PENTADBIRAN|KERAJAAN MALAYSIA|ATM)\b')


def _names_a_government_body(header) -> bool:
    from .genuineness.results_doc import _norm_fold_upper_alnum
    tn = _norm_fold_upper_alnum(header or '')
    return bool(_MINISTRY.search(tn) or _FULL_BODY.search(tn)
                or (re.search(r'\bJABATAN\b', tn) and _GOVT_SECOND_MARKER.search(tn)))


def _fields(doc) -> dict:
    vf = getattr(doc, 'vision_fields', None)
    f = vf.get('fields') if isinstance(vf, dict) else None
    return f if isinstance(f, dict) else {}


#: The `has_stamp_or_signature` answers that mean a stamp / chop, and those that mean a hand signature ("yes"
#: is an older wording, taken as a signature; "both" a legacy alias carrying the two).
STAMP_MARKS = ('stamp', 'chop', 'cop', 'both')
SIGNATURE_MARKS = ('signature', 'yes', 'ya', 'true', 'both')


def _mark(f) -> str:
    return str(f.get('has_stamp_or_signature') or '').strip().lower()


def _past_award(doc) -> bool:
    """The document's case is awarded / funded, or was closed after funding began (`closure.ever_awarded_q`)."""
    from .closure import POST_AWARD_STATUSES
    if not getattr(doc, 'application_id', None):
        return False
    app = doc.application
    return app.status in POST_AWARD_STATUSES or (app.status == 'closed' and app.active_at is not None)


def needs_signature(doc) -> bool:
    """Owner ruling 2026-11-03 (#53): every informal document but a PAYSLIP needs a hand signature — decided
    by what the document IS, not its slot: only a slip read as the informal payslip family keeps ruling 3A;
    a declaration form or a letter uploaded in the payslip slot needs the signature too. A read from before
    `has_signature` on a case at or past award keeps the judgement it was awarded on (3A)."""
    if getattr(doc, 'doc_type', '') == 'salary_slip' and _seen(doc) == 'informal':
        return False
    return 'has_signature' in _fields(doc) or not _past_award(doc)


def _signature_unknown(doc) -> bool:
    """A signature-needing read from before `has_signature` whose mark is a stamp (not "both"): whether it is
    ALSO signed was never asked — not yet checked, never passed and never refused (TD-394)."""
    f = _fields(doc)
    mark = _mark(f)
    return ('has_signature' not in f and mark in STAMP_MARKS and mark not in SIGNATURE_MARKS
            and needs_signature(doc))


def approval_unchecked(doc) -> bool:
    """An informal document NOT judged yet (none of the keys): read before the approval fields, or its image
    read failed on our side and is still inside its retry window (`approval_expired` takes over after) — or
    (2026-11-03) a stamped signature-needing read before `has_signature` (`_signature_unknown`), until its
    sweep re-read lands or its window closes."""
    if not is_informal(doc):
        return False
    if not any(k in _fields(doc) for k in APPROVAL_FIELDS):
        return not approval_expired(doc)
    return _signature_unknown(doc) and not approval_expired(doc)


def approval_missing(doc) -> tuple:
    """What a CHECKED informal document lacks to count: a subset of ``('header', 'approver')``, in that
    order; ``()`` when it carries both, when it is not informal, or when it was never checked
    (`approval_unchecked` answers that).

    The APPROVER (owner ruling 3A, 2026-10-28): a visible official STAMP / company chop is enough on its
    own — a small shop's chopped payslip counts with no named signer; a hand SIGNATURE without a stamp
    still needs a named or titled signer (`approver_name` / `approver_title`); a letter with neither — a
    QR code or logo only, or unmarked — has none. ``has_stamp_or_signature`` reads "stamp" / "signature" /
    "no"; a bare "yes" (an older wording) is taken as a signature, the stricter of the two.

    Owner ruling 2026-11-03 (#53, *"We cannot accept a document without a signature. Pay slips are
    different."*; and *"they need ketua kampung etc who needs to sign"*): 3A's stamp-alone holds for a
    PAYSLIP only (`needs_signature`). Every other informal document needs a HAND signature by a KNOWN signer
    — a name or title from their stamp or beside the signature: ``has_signature`` "yes" decides alone when it
    was asked (a contradictory mark never helps); only a read from before it falls back on the mark. A
    stamp with no signature, or a signature nobody is named for, is no approver. The header rule is
    unchanged."""
    if not is_informal(doc) or approval_unchecked(doc):
        return ()
    if approval_expired(doc):
        return ('header', 'approver')            # nothing could be confirmed: the normal rule asks again
    f = _fields(doc)

    def filled(key):
        v = f.get(key)
        return isinstance(v, str) and bool(v.strip())

    mark = _mark(f)
    # #53 follow-up (2026-11-03): `has_stamp`, when it was asked, ALONE decides the stamp (as `has_signature`
    # decides the signature) — the one-word mark said "signature" for a signed AND stamped village form. A
    # read from before it judges the stamp by the mark, exactly as before. The rules below are unchanged.
    stamped = (str(f.get('has_stamp') or '').strip().lower() == 'yes' if 'has_stamp' in f
               else mark in STAMP_MARKS)
    named = filled('approver_name') or filled('approver_title')
    # `has_signature`, when asked, alone decides the signature (a contradictory mark never helps); a read from
    # before it falls back on the mark. #53 follow-up review: the payslip branch reads it too.
    signed = (str(f.get('has_signature') or '').strip().lower() == 'yes' if 'has_signature' in f
              else mark in SIGNATURE_MARKS)
    if needs_signature(doc):                     # 2026-11-03: a known signer's hand signature, nothing less
        approver = signed and named
    else:                                        # a payslip: 3A, a chop alone approves
        approver = stamped or (signed and named)
    # Hotfix 2026-10-28 (live re-read): a village form has no letterhead — a STAMP with a named / titled
    # approver (Ketua Kampung, Pengerusi JKKK, Pesuruhjaya Sumpah…) IS the issuing authority. So approved =
    # (stamp + named) or (header + signature + named) or (header + stamp); header-only or unmarked still fails.
    header = filled('issuer_header') or (stamped and named)
    return tuple(part for part, ok in (('header', header), ('approver', approver)) if not ok)


def approval_counts(doc) -> bool:
    """May this document carry income, as far as the approver rule goes? (Always, for a formal one.)"""
    return not (approval_unchecked(doc) or approval_missing(doc))


#: The officer's documents-drawer reason (`income_shown.unusable`), naming what is missing.
_REASON = {('header',): 'approval_no_header', ('approver',): 'approval_no_approver',
           ('header', 'approver'): 'approval_no_header_approver'}
UNCHECKED_REASON = 'approval_unchecked'
UNREADABLE_REASON = 'approval_unreadable'        # round 3: the image read failed for the whole window


def missing_reason(doc) -> str:
    """The drawer reason for an informal document the approver rule refuses, '' otherwise. An unchecked one
    the sweep gave up on (`approval_sweep_gave_up`) is the officer's to check by eye (ruling B, A2.8a)."""
    if approval_unchecked(doc):
        return UNREADABLE_REASON if approval_sweep_gave_up(doc) else UNCHECKED_REASON
    return UNREADABLE_REASON if approval_expired(doc) else _REASON.get(approval_missing(doc), '')


#: The student's blocker code and the coach code: "upload it signed and stamped by an approver".
UNAPPROVED = 'income_doc_unapproved'
COACH = 'income_doc_needs_approver'


def member_approval_state(application, member) -> str:
    """Why *member*'s informal income documents do not carry their income, read only where the gate
    has already found it NOT shown: ``'unchecked'`` (a document we have not checked yet — the family is
    told to try later, never blamed), ``'unapproved'`` (checked, no header / approver — ask for it signed
    and stamped), or ``''`` (neither — the ordinary "show their income" ask)."""
    from .income_engine import _cluster_docs
    from .income_engine.freshness import slip_too_old_for_member
    from .income_shown import income_support_doc_read, income_support_docs
    # Job-list split, review round 1 (F1): a slip too old to count for a recently unemployed member
    # can never carry his income, stamped or not, so it never makes this 'unchecked'/'unapproved'.
    docs = [d for d in _cluster_docs(application, member, 'salary_slip')
            if not slip_too_old_for_member(application, d, member=member)] + [
        d for d in income_support_docs(application, member) if income_support_doc_read(d)]
    if any(approval_unchecked(d) for d in docs):
        return 'unchecked'
    return 'unapproved' if any(approval_missing(d) for d in docs) else ''


def approval_coach(doc) -> str:
    """The coach's code for a checked informal document that lacks its header or approver, else ''."""
    return COACH if approval_missing(doc) else ''
