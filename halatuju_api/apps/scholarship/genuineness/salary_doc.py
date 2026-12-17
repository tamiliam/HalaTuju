"""Salary-slip genuineness — the deterministic signature scorer.

Design + calibration: docs/scholarship/salary-signature-model.md (validated on 99 live slips,
2026-07-09). Unlike the single-issuer STR/EPF/results families in results_doc.py, a salary slip
has NO shared letterhead — thousands of employer/payroll formats. The fingerprint is therefore
**statutory payroll grammar**, not issuer identity:

  private  → the statutory-deduction scaffold (KWSP/EPF · PERKESO/SOCSO · EIS/SIP · PCB), ≥2 present
  govt     → the JANM/e-Penyata Gaji issuer + GRED (civil service; pension, NOT EPF)
  singapore→ CPF / Pte Ltd (converted SGD→MYR downstream)
  gig      → a platform brand (Grab/…); treated as declared-income evidence, not a formal payslip
  informal → wage labels but NO statutory scaffold → recognisably a payslip attempt, but weakly
             verifiable → SUSPECT (low ceiling by design; corroborate via the IC/EPF chain, never
             auto-reject — a genuinely poor family often has only an informal slip)
  not_salary → no payslip fields at all, or a MyKad in the slot (the #47 class) → reject

Returns the canonical soft vocabulary ('genuine' / 'suspect' / 'not_salary') shared with every
other genuineness type (see bands.canonical_status). SOFT throughout — the reviewer/officer is the
authority; nothing here hard-blocks on its own. Deterministic given the OCR text and today's date
(for the pay month only).

BUMP MODEL_VERSION on ANY change to the marker groups, weights, or the decision cascade (same
discipline as results_doc.MODEL_VERSION) — it is persisted on the document and gates re-scoring.
"""
import re

from .declaration_doc import declaration_genuineness, is_declaration_text
from .results_doc import _any_token, _norm_fold_upper_alnum
from .salary_voucher import (_VOUCHER_DEDUCTION_RE, _VOUCHER_TITLE_RE, _VOUCHER_TRUE_AID_RE, voucher_markers,
                             voucher_wage_heading)
from .salary_voucher_after import _MONTH_NAMES
from .salary_voucher_dates import wage_line_month

# Version of the salary signature model. History:
#   1.0.0 (2026-07-09) — initial statutory-grammar cascade; six families.
#   1.1.0 (2026-07-14) — record `kwsp` separately in markers: the slip's own KWSP line drives
#                        whether an EPF statement is worth asking for (owner). Bands unchanged.
#   1.2.0 (2026-10-27) — #374 / income declarations (owner ruling): an income DECLARATION form is
#                        recognised first (`declaration_doc`, family 'declaration', `suspect`), and 'govt'
#                        needs a real government-payslip or PENSION-statement marker — 'KUMPULAN
#                        PERKHIDMATAN' / a bare 'PERKHIDMATAN AWAM' (a form's sector field) no longer make
#                        a civil-service slip; JPA / KWAP / "Penyata Bayaran"+"Pencen" keep pensions govt.
#   1.3.0 (2026-11-24) — #85: ≥2 statutory deductions are a private payslip even with NO wage label (the
#                        2026-07-09 rule); the MyKad reject still runs first. On that no-wage path (only) the
#                        deductions must be WHOLE words (`_STATUTORY_WORDS`: 'EIS' in LEISURE or a tax form's
#                        LHDN do not count); slips with a wage label are counted exactly as in 1.2.0. Stored
#                        not_salary rows re-score via `rescore_salary_statutory` (from stored OCR text), no read.
#                        Review round 2 (same unreleased version): letter edges, so a label glued to its
#                        amount counts (KWSP308.00), known suffixes (KWSPPEKERJA, SOCSOEE); 'MTD' is PCB.
#   1.4.0 (2026-12-08) — request #88 Part 2, Rule 1: a PAYMENT VOUCHER that pays a salary/wage and names the
#                        payee, a month and an amount is an INFORMAL payslip (suspect, never a formal family,
#                        never an EPF statement); see `voucher_markers`. Only the no-wage-label branch reads it,
#                        after the MyKad reject and the statutory rule, so no slip read today changes family
#                        except not_salary -> informal. Stored rows re-chip via `rechip_salary_vouchers`.
#                        Review round 2 (same unreleased version): a voucher-titled AID / claim / loan document is
#                        not_salary on every path (`_VOUCHER_AID`), and `voucher_title` is stored on every read.
#                        Review round 3 (same unreleased version): wage titles (BAUCAR / BAUCER GAJI, SALARY VOUCHER)
#                        skip the aid gate, so a loan / advance deduction line stays informal; BAUCAR / BAUCER
#                        PEMBAYARAN and a bare VOUCHER heading are voucher titles.
#                        Review round 3 follow-up (same unreleased version): the wage-title exception covers
#                        DEDUCTION words only (`_VOUCHER_DEDUCTION`), counts only a title in the HEADING
#                        (`voucher_wage_heading`) and returns the informal read directly: a true aid word is
#                        not_salary under any title, and no voucher-titled aid / deduction document reaches the
#                        govt / private branches.
#   1.5.0 (2026-12-12) — request #88 v2a (owner's choice): a scanned multi-page salary PDF is read on up to 3 pages,
#                        joined with `PAGE_BREAK` (kept text only). Page 1 decides exactly as 1.4.0 did on page 1 alone.
#                        Only when page 1 reads not_salary may a later page decide, and only when that page ON ITS OWN
#                        reads an informal payment voucher (`markers.voucher`); nothing on another page refuses, raises or
#                        lowers it. Several such pages: the latest wage-line month wins (`_decide_pages`). The served
#                        period is the month named IN the deciding page's wage line (`voucher_period`), never a date or
#                        a reference number, never the AI's pick. A single page reads exactly as in 1.4.0.
#                        v5a (same unreleased version): the month must make sense as a pay month (`_sane_pay_month`).
#   1.6.0 (2026-12-13) — request #88 n88a (owner): the voucher rule moved to `salary_voucher.py` (its months to
#                        `salary_voucher_after.py` and `salary_voucher_dates.py`) and gained one narrow path:
#                        the date may stand BEFORE the wage word ("31 July 2026 SALARY"), or right below it when it
#                        is alone in its cell. Every description 1.5.0 accepted is accepted, and every month it read after
#                        the wage word is read the same; the words that refuse ("report", "audit" ...) act on the new path
#                        only. When page 1 is itself a voucher, the NEWEST voucher page decides (`_decide_pages`): there the
#                        served month can differ from 1.5.0's, which kept page 1. `vision.ocr` reads its later pages too.
#   1.7.0 (2026-12-17) — TD-1457 Part 1: the salary-slot read (`vision/schemas.py` SALARY_SLIP_SCHEMA / SALARY_SLIP_HINT,
#                        now pinned here). On a declaration / akuan form "name" and "nric" are the SIGNER's (often only
#                        the IC under the signature), never the student named in the body; a name not printed is left
#                        empty; the signing date ("Tarikh") is read as `signed_date`. Payslips are read as before. The
#                        scoring cascade in this file is unchanged.
#   1.8.0 (2026-12-17) — TD-1457 review round 1: the signer rule is narrowed to a SELF-declaration (the earner
#                        signs about their own income, first person); a letter in which someone else confirms the
#                        earner's income (employer, ketua kampung / penghulu, a department, an EA form) is read as
#                        the earner, never the signing official. `signed_date` only on a self-declaration. The
#                        prompt template, warning voice and answer clean-up (`gemini_read`, `sanitize`)
#                        and the topics line are now pinned too. The scoring cascade is unchanged.
MODEL_VERSION = '1.8.0'

#: #88 v2a: what joins the pages of a multi-page scanned read (`vision.ocr`, the kept text), in page order. A form feed
#: on a line of its own; no single-page read and no text layer contains it. Only this model reads the pages; every other
#: reader of a kept text takes `first_page`.
PAGE_BREAK = '\n\f\n'


def first_page(text) -> str:
    """Page 1 of a read's text: the text itself unless it holds `PAGE_BREAK` (#88 v2a review round 1). Pure."""
    return (text or '').split(PAGE_BREAK, 1)[0]

# ── Marker groups (normalised substring probes; matched via _norm_fold_upper_alnum) ──────────
# Statutory scaffold — the private-payslip discriminator. Each GROUP counts once.
_STATUTORY = {
    'KWSP/EPF':      ['KWSP', 'KUMPULAN WANG SIMPANAN', 'EPF'],
    'PERKESO/SOCSO': ['PERKESO', 'SOCSO'],
    'EIS/SIP':       ['EIS', 'INSURANS PEKERJAAN'],   # bare 'SIP' too noisy (gossip/…); 'EIS' is safe
    'PCB/tax':       ['PCB', 'CUKAI BULANAN', 'LHDN'],
}
#: 1.3.0 (#85): the statutory groups as WHOLE words / phrases, read ONLY when no wage label was read —
#: there the deductions alone make the payslip, so a substring ('EIS' inside LEISURE / REISSUE, 'EPF' inside
#: a longer token) must not. 'LHDN' is left out here: it names the tax office, which every tax form and tax
#: letter prints (a BE form beside a KWSP relief line is not a payslip); the monthly deduction is PCB /
#: CUKAI BULANAN. The substring groups above still count for a slip WITH wage labels, unchanged.
#: Review round 2: 'MTD' (monthly tax deduction, the English label for PCB) counts here too — on this
#: no-wage path only; the substring groups above are left as in 1.2.0.
_STATUTORY_WORDS = {
    'KWSP/EPF':      ['KWSP', 'KUMPULAN WANG SIMPANAN', 'EPF'],
    'PERKESO/SOCSO': ['PERKESO', 'SOCSO'],
    'EIS/SIP':       ['EIS', 'INSURANS PEKERJAAN'],
    'PCB/tax':       ['PCB', 'CUKAI BULANAN', 'MTD'],
}
#: Review round 2: the word edge is a LETTER edge, so a label glued to its amount still counts (PDF text
#: layers print 'KWSP308.00', 'EIS5.10'); a letter on either side does not ('EIS' in LEISURE / REISSUE).
#: Deliberate exception: a single-word label may carry ONE of these employee / employer suffixes glued on
#: its right ('KWSPPEKERJA', 'SOCSOEE', 'EPFER') — payroll column heads, never English words. A letter
#: glued on the LEFT ('AKAUNKWSP') still does not count. Phrases keep a space between their words.
_WORD_SUFFIXES = ('PEKERJA', 'MAJIKAN', 'EMPLOYEE', 'EMPLOYER', 'EE', 'ER')


def _word_pattern(token):
    words = _norm_fold_upper_alnum(token).split()
    body = r'\s+'.join(re.escape(w) for w in words)
    if len(words) == 1:
        body += '(?:' + '|'.join(_WORD_SUFFIXES) + ')?'
    return f'(?<![A-Z]){body}(?![A-Z])'


_STATUTORY_WORD_RE = {g: re.compile('|'.join(_word_pattern(t) for t in toks))
                      for g, toks in _STATUTORY_WORDS.items()}
# Wage-label grammar — "is this a payslip at all?". Each GROUP counts once.
_WAGE_LABELS = [
    ['SLIP GAJI', 'PENYATA GAJI', 'PAYSLIP', 'PAY SLIP', 'SALARY SLIP', 'PAY ADVICE'],
    ['GAJI POKOK', 'BASIC SALARY', 'BASIC PAY'],
    ['PENDAPATAN', 'EARNING', 'INCOME'],
    ['POTONGAN', 'DEDUCTION'],
    ['GAJI BERSIH', 'NET PAY', 'NET SALARY', 'PENDAPATAN BERSIH'],
    ['JUMLAH PENDAPATAN', 'GROSS', 'JUMLAH GAJI'],
    ['ELAUN', 'ALLOWANCE'],
]
# Family discriminators. The govt e-Penyata Gaji is issued by JANM for MANY departments, so the
# EMPLOYER name varies — the durable fingerprint is the TITLE + issuer: a genuine private slip says
# "Slip Gaji" / "Payslip", the civil-service one says "PENYATA GAJI" (10/10 in the corpus; 'Gred'
# turned out to be an unreliable OCR marker, only 1/99). Civil servants are on pension (KWAP), NOT
# EPF, so a govt slip legitimately has 0 statutory scaffold — it must be caught here (after the
# private branch) or it wrongly falls to 'informal'.
#: 1.2.0 (#374): ONLY markers a government payslip / pension statement prints and an income form does not:
#:   * the salary issuer (Jabatan Akauntan Negara / JANM, a whole word), the slip title (Penyata Gaji /
#:     e-Penyata) or a GRED CODE ("GRED N19", "Gred DG41");
#:   * a PENSION STATEMENT — its layout, never a single word (review round 2: a self-written statement can say
#:     "Jabatan Perkhidmatan Awam" in an occupation line, or "pencen KWAP"): a pension ISSUER word (the full
#:     department name JABATAN PERKHIDMATAN AWAM, the fund KWAP as a whole word, or PENCEN) TOGETHER WITH a
#:     STATEMENT marker (PENYATA BAYARAN, NO AKAUN PENCEN, jpa.gov.my). JPA's "Penyata Bayaran bagi Tahun …"
#:     for a Pencen Bulanan and PERKESO's "Penyata Bayaran Faedah" (Pencen Penakat) are computer-printed and
#:     never stamped, so they must stay a formal family, not informal (review of d0d5d079, eval a54).
#: 'KUMPULAN PERKHIDMATAN' / a bare 'PERKHIDMATAN AWAM' stay OUT: they are the SECTOR field of every income
#: form ("Kerajaan / Swasta / Tentera / Polis"), which is what made #374's declaration read civil-service.
_GOVT_FORMAT = ['PENYATA GAJI', 'E PENYATA', 'AKAUNTAN NEGARA']
_GOVT_WORD = re.compile(r'\b(JANM|GRED [A-Z]{1,3} ?\d{1,2})\b')
_PENSION_ISSUER = re.compile(r'\b(JABATAN PERKHIDMATAN AWAM|KWAP|PENCEN)\b')
_PENSION_STATEMENT = ('PENYATA BAYARAN', 'NO AKAUN PENCEN', 'JPA GOV MY')
_SINGAPORE = ['CPF', 'PTE LTD', 'PRIVATE LIMITED']
_GIG = ['GRAB', 'FOODPANDA', 'LALAMOVE', 'MAXIM', 'SHOPEEFOOD', 'PANDA']
# MyKad-distinctive markers that do NOT appear on a genuine payslip (NB: 'KAD PENGENALAN' is a
# legitimate NRIC label on many payslips, so it is NOT a reject marker — 'WARGANEGARA' is).
_MYKAD = ['WARGANEGARA', 'PENGARAH PENDAFTARAN', 'PENDAFTARAN NEGARA']


def _page_read(text) -> dict:
    """1.4.0's read of ONE page: the declaration check, then the cascade over that page's markers. Pure."""
    if is_declaration_text(text):     # 1.2.0 (#374): a declaration form is never a payslip family
        return declaration_genuineness(MODEL_VERSION)
    return decide(score_family(text))


def _is_voucher(r) -> bool:
    return r.get('family') == 'informal' and bool((r.get('markers') or {}).get('voucher'))


def later_pages_count(page1_text) -> bool:
    """May a later page decide a read whose page 1 is this text? Only when page 1 reads not_salary, or (1.6.0) is itself a
    payment voucher. The one test for `_decide_pages` and for `vision.ocr`, which reads no later page otherwise. Pure."""
    r = _page_read(page1_text)
    return r.get('status') == 'not_salary' or _is_voucher(r)


def _decide_pages(ocr_text, today=None):
    """``(result, deciding page index, pages)``. Page 1 decides as 1.4.0, unless it reads not_salary or (1.6.0, owner
    n88a) is itself a payment voucher (`later_pages_count`). Then the pages that read, each on its own, as an informal
    payment voucher compete, page 1 included: the latest wage-line month wins (a tie keeps the earlier page). v3a: when
    any such page names no month, no page wins on its date: the EARLIEST such page decides, so an undated page is never
    silently ranked below an older one. v5b: a page whose only month is too old is dated, and older than any page with a
    sane month. ``today``: see `wage_line_month`."""
    pages = (ocr_text or '').split(PAGE_BREAK)
    first = _page_read(pages[0])
    if len(pages) == 1 or not later_pages_count(pages[0]):
        return first, 0, pages
    found = []
    for i, page in enumerate(pages):
        r = _page_read(page) if i else first
        if _is_voucher(r):
            found.append((i, r, wage_line_month(page, today, ranking=True)
                          or wage_line_month(page, today, too_old=True, ranking=True)))
    if not found:
        return first, 0, pages
    at, best, _ym_ = found[0] if any(ym is None for _i, _r, ym in found) else \
        max(found, key=lambda f: (f[2], -f[0]))
    if at:
        best['markers']['page'] = at + 1
    return best, at, pages


def deciding_page(ocr_text, today=None):
    """The text of the LATER page that decided a multi-page read (a voucher page), or None when page 1 decided."""
    _r, at, pages = _decide_pages(ocr_text, today)
    return pages[at] if at else None


def voucher_period(ocr_text, today=None) -> str:
    """#88 v2a: the pay period to serve for a salary slip read as a PAYMENT VOUCHER ("March 2026"): the month named in
    the deciding page's wage line (`wage_line_month`); '' for any other read, or when that line names no month with
    its year that makes sense on ``today`` (then the AI's period stays). Deterministic."""
    r, at, pages = _decide_pages(ocr_text, today)
    ym = wage_line_month(pages[at], today) if (r.get('markers') or {}).get('voucher') else None
    return f'{_MONTH_NAMES[ym[1] - 1]} {ym[0]}' if ym else ''


def _any_word(group, tn):
    """True when a label of statutory `group` (a `_STATUTORY_WORDS` key) appears in the normalised text
    `tn` as a whole word / phrase: letter edges, digits may touch it, known suffixes allowed (above)."""
    return bool(_STATUTORY_WORD_RE[group].search(tn))


def _count_groups(groups, tn):
    return sum(1 for g in groups for _ in [0] if _any_token(g, tn))


def score_family(ocr_text: str) -> dict:
    """The raw marker tallies for OCR text (transparent, for tests + calibration):
    ``{statutory, statutory_words, kwsp, wage, govt, singapore, gig, mykad, voucher, voucher_title,
    voucher_aid, voucher_deduction, voucher_wage_title}``. Pure.

    ``statutory_words`` (1.3.0, #85) counts the statutory groups as whole words, without LHDN; only the
    no-wage branch of `decide` reads it. It is not stored in the result's markers.

    ``kwsp`` is recorded SEPARATELY from the statutory count (owner, 2026-07-14): the payslip
    itself tells us whether an EPF statement can even exist. A slip with a KWSP deduction line means
    the earner contributes — ask for the statement. A slip we have READ that shows no KWSP line
    means he doesn't — asking would be another dead end. The count alone couldn't distinguish a
    KWSP line from a SOCSO one.
    """
    tn = _norm_fold_upper_alnum(ocr_text)
    return {
        'statutory': sum(1 for g in _STATUTORY.values() if _any_token(g, tn)),
        'statutory_words': sum(1 for g in _STATUTORY_WORDS if _any_word(g, tn)),
        'kwsp': _any_token(_STATUTORY['KWSP/EPF'], tn),
        'wage': sum(1 for g in _WAGE_LABELS if _any_token(g, tn)),
        'govt': (_any_token(_GOVT_FORMAT, tn) or bool(_GOVT_WORD.search(tn))
                 or (bool(_PENSION_ISSUER.search(tn)) and _any_token(_PENSION_STATEMENT, tn))),
        'singapore': _any_token(_SINGAPORE, tn),
        'gig': _any_token(_GIG, tn),
        'mykad': _any_token(_MYKAD, tn),
        'voucher': voucher_markers(ocr_text),
        'voucher_title': bool(_VOUCHER_TITLE_RE.search(tn)),        # review round 2: stored on every read
        'voucher_aid': bool(_VOUCHER_TRUE_AID_RE.search(tn)),           # round 3 follow-up: TRUE aid words only
        'voucher_deduction': bool(_VOUCHER_DEDUCTION_RE.search(tn)),    # round 3 follow-up: loan / advance / claim
        'voucher_wage_title': voucher_wage_heading(ocr_text),           # round 3 follow-up: the HEADING only
    }


def salary_genuineness(ocr_text: str, today=None) -> dict:
    """Soft genuineness signal for a salary slip → ``{status, family, probability, reason,
    model_version}``. ``status`` ∈ {'genuine', 'suspect', 'not_salary'} (the canonical cap
    vocabulary); ``family`` names the recognised kind for the verdict/officer layer
    (private/govt/singapore/gig/informal/not_salary). Deterministic; never raises.
    1.5.0: a multi-page read (`PAGE_BREAK`) is decided page by page (`_decide_pages`); one page reads as 1.4.0.
    ``today`` (`wage_line_month`) can only change WHICH of several voucher pages decides, never the status."""
    return _decide_pages(ocr_text, today)[0]


def decide(m: dict) -> dict:
    """The decision cascade over the marker tallies of `score_family` (pure). Split out (#85) for the
    re-score command. NB the stored markers do NOT carry `statutory_words`, so stored markers alone can
    not reproduce the no-wage branch of a fresh read — the command re-scores from stored OCR text."""
    stat, wage = m['statutory'], m['wage']

    def out(status, family, prob, reason):
        return {'status': status, 'family': family, 'probability': round(prob, 3),
                'reason': reason[:300], 'model_version': MODEL_VERSION,
                'markers': {'statutory': stat, 'wage': wage, 'kwsp': m['kwsp'],
                            'voucher_title': bool(m.get('voucher_title'))}}

    # Reject first: a MyKad in the slot (the #47 class) — it wins even over statutory words (a MyKad
    # photo beside a KWSP card is still an identity card, and the org was told it is still refused).
    if m['mykad'] and wage == 0:
        return out('not_salary', 'not_salary', 0.05, 'MyKad markers, no payslip fields — not a salary slip')

    # 1.4.0 review round 2: a voucher-titled AID / claim / loan / other payment document is never a payslip,
    # whatever its wage labels (an ELAUN on an aid voucher), unless it carries the statutory scaffold.
    # Review round 3 follow-up (owner): a TRUE aid / not-wages word is not_salary under ANY title, wage titles
    # included. DEDUCTION words alone (loan / advance / claim) under a wage title in the HEADING read informal,
    # returned HERE, so the document never reaches the govt / private / statutory branches below (a JANM or
    # GRED line in its text must not make it formal proof); `voucher_title` keeps the approval rule.
    if m.get('voucher_title') and m.get('statutory_words', 0) < 2:
        if m.get('voucher_aid'):
            return out('not_salary', 'not_salary', 0.10,
                       'payment voucher for aid, a claim, a loan or another non-wage payment — not a salary slip')
        if m.get('voucher_deduction'):
            if m.get('voucher_wage_title'):
                return out('suspect', 'informal', 0.45,
                           'salary voucher (wage title in the heading) with a loan / advance / claim deduction '
                           'line — informal slip, verify via the IC/EPF chain + amount')
            return out('not_salary', 'not_salary', 0.10,
                       'payment voucher for aid, a claim, a loan or another non-wage payment — not a salary slip')

    # 1.3.0 (#85): with NO wage label read, ≥2 statutory deductions — as WHOLE words — ARE the private
    # payslip (the 2026-07-09 rule); otherwise nothing reads like a payslip. A slip with wage labels
    # takes the branches below exactly as in 1.2.0 (substring statutory count).
    if wage == 0:
        words = m['statutory_words']
        if words >= 2:
            return out('genuine', 'private', min(0.95, 0.60 + 0.10 * words),
                       f'{words} statutory deductions (KWSP/SOCSO/EIS/PCB, whole words) and no wage label '
                       '— private payslip')
        if m.get('voucher'):     # 1.4.0 (#88 Part 2): a salary payment voucher — informal, never formal
            r = out('suspect', 'informal', 0.45,
                    'payment voucher naming the payee, a month and a wage paid, no payslip grammar — informal '
                    'slip, verify via the IC/EPF chain + amount')
            r['markers']['voucher'] = True
            return r
        return out('not_salary', 'not_salary', 0.10,
                   'no recognisable payslip fields (wage/deduction labels absent)')

    # Genuine families, in discriminator-strength order.
    if stat >= 2:
        return out('genuine', 'private', min(0.95, 0.60 + 0.10 * stat + 0.03 * wage),
                   f'{stat} statutory markers (KWSP/SOCSO/EIS/PCB) + {wage} wage labels — private payslip')
    if m['govt']:
        return out('genuine', 'govt', min(0.90, 0.70 + 0.03 * wage),
                   'JANM/civil-service e-Penyata Gaji (issuer + GRED)')
    if m['singapore']:
        return out('genuine', 'singapore', min(0.90, 0.68 + 0.03 * wage),
                   'Singapore payslip (CPF / Pte Ltd) — convert SGD→MYR')
    if m['gig']:
        return out('genuine', 'gig', 0.70,
                   'gig-platform earnings statement — treat as declared income')

    # Wage labels present but no statutory scaffold / issuer → informal. Low ceiling, never rejected.
    return out('suspect', 'informal', 0.50,
               f'{wage} wage labels but no statutory scaffold — informal slip, verify via the '
               'IC/EPF chain + amount')
