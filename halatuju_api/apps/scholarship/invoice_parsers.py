"""Read a provider's own invoice PDF into ledger lines (2026-09-11).

**Owner ruling, 2026-09-11:** *"Don't use typed by hand. Everything should be extracted from the
relevant systems. We want to avoid anything manual."* This module is the half of that ruling that
covers the three providers with no usable billing API: Google Workspace, Supabase and Twilio.
(GCP has a real BigQuery export and stays on `sync_gcp_costs`; the statement PDF is used only to
CHECK that pull, never to feed the ledger.)

⚠ **DETERMINISTIC PARSING, NOT AI.** All eight invoices are text PDFs, so the figures can be read
exactly rather than recognised approximately. This is the WAT split doing its job: the platform
has Gemini document extraction and it is the wrong tool here, because money must come out
identical every single time and be re-derivable by anybody holding the same file. A model that is
99% right on an invoice is a model that is wrong about money once a year, silently.

⚠ **EVERY PARSER CHECKS ITS OWN WORK.** Each returns lines plus the total the invoice itself
prints, and `ParsedInvoice.__post_init__` refuses to exist if the lines do not sum to that total.
That single rule is what makes an extracted figure trustworthy: a provider redesigning its layout
breaks the parse LOUDLY instead of quietly recording a smaller bill. There is no partial success.

Adding a provider: write `detect` + `parse`, register it in `PARSERS`, and add its real invoice
text to `test_invoice_parsers.py`. Nothing else needs to change.
"""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from . import money

MONTHS = {
    'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
    'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12,
}


class InvoiceParseError(Exception):
    """The file could not be read into a ledger row that reconciles to its own printed total.

    Always raised, never downgraded to a warning. A half-read invoice is worse than an unread
    one: the unread one is visibly missing, and the half-read one looks like a complete month.
    """


def normalise(text: str) -> str:
    """Flatten the characters a PDF extractor leaves behind, before any pattern sees the text.

    ⚠ THIS IS NOT COSMETIC. Anthropic's receipt prints its service window as 'Sep 3 – Oct 3',
    and `pypdf` hands back the en-dash as a literal **NUL byte**: `'Sep 3\\x00Oct 3, 2026'`.
    A NUL is not whitespace to `\\s`, so every pattern spanning it fails — and the failure looks
    exactly like a provider having changed its layout. It cost one debugging round to find.

    Non-breaking spaces and the three dash characters get the same treatment, for the same
    reason: the figure a human reads and the bytes a regex reads must be the same thing.
    """
    if not text:
        return ''
    # ⚠ `chr()` rather than escape sequences, deliberately. A literal NUL written into a Python
    # source file is a SyntaxError nobody enjoys diagnosing, and this line has to name one.
    # NUL, non-breaking space, figure space, narrow no-break space.
    for bad in (chr(0), chr(0xa0), chr(0x2007), chr(0x202f)):
        text = text.replace(bad, ' ')
    for dash in ('–', '—', '‐', '−'):
        text = text.replace(dash, '-')
    return text


#: A comma in a printed figure may only be a THOUSANDS separator (TD-261). Before that, the comma
#: strip was unconditional, so `'1,2,3'` read as 123 — a shape no invoice prints, silently given a
#: value. Every parser above feeds this a `[\d,.]+` regex group, and no figure on any of the eight
#: real invoices in `test_invoice_parsers.py` carries a comma at all (they are all under 1,000),
#: so nothing that occurs is affected; what changes is that a malformed group now refuses instead
#: of inventing a total. The optional sign keeps this coherent with the un-separated case, which
#: has always accepted `-5.00`.
_GROUPED_THOUSANDS = re.compile(r'-?\d{1,3}(?:,\d{3})+(?:\.\d+)?')


def _invoice_amount(text) -> Decimal:
    """A printed figure off a vendor invoice → `Decimal`. A `$` is stripped and a comma is
    accepted only where it groups thousands; nothing else is tolerated and nothing is rounded —
    an invoice line must reconcile to the total the vendor printed, so a figure we cannot read
    exactly is a refusal.

    Was `_money` until code health H7; the mechanics moved to `money.parse_money` and this keeps
    the refusal, which is the part `invoice_import` catches by type."""
    figure = str(text).strip().replace('$', '')
    if ',' in figure and not _GROUPED_THOUSANDS.fullmatch(figure):
        raise InvoiceParseError(f'Not a money figure: {text!r}')
    try:
        return money.parse_money(text, strip_chars=',$')
    except money.MoneyError as exc:
        raise InvoiceParseError(f'Not a money figure: {text!r}') from exc


def _period_month(month_name, year) -> str:
    key = str(month_name)[:3].lower()
    if key not in MONTHS:
        raise InvoiceParseError(f'Unrecognised month name: {month_name!r}')
    return f'{int(year):04d}-{MONTHS[key]:02d}'


@dataclass
class InvoiceLine:
    """One charge, in the currency the invoice is denominated in."""
    service: str
    sku: str
    amount: Decimal


@dataclass
class ParsedInvoice:
    source: str                 # PlatformCost.source
    invoice_ref: str
    currency: str
    period_month: str           # 'YYYY-MM' — the month this bill BELONGS to
    total: Decimal              # as printed on the invoice
    lines: list = field(default_factory=list)
    period_note: str = ''       # set when the billed window is not the calendar month

    def __post_init__(self):
        """⚠ The self-check. Refuse to exist unless the parts equal the whole.

        A provider changing its layout must break here — visibly, on the spot — rather than
        produce a ledger row that is short by one line and looks entirely plausible.

        ⚠ **ONE CENT PER LINE IS ALLOWED, AND IT IS THEN WRITTEN DOWN.** This is not slack in the
        rule; it is a fact about real invoices. Twilio's own July 2026 invoice lists three
        products summing to $4.30 and prints a total of $4.29, because it rounds each product
        subtotal for display and computes the total from the unrounded figures. The very first
        run of this parser caught exactly that.

        Refusing the invoice would be wrong — the document is genuine and the total is what we
        paid. Silently trusting the lines would leave the ledger a cent above the bill. So the
        difference becomes its OWN LINE, named `Rounding`: the ledger still sums exactly to what
        the provider charged, and the discrepancy is visible instead of absorbed. Anything larger
        than a cent a line is a layout change, and still refuses.
        """
        if not self.lines:
            raise InvoiceParseError(
                f'{self.source} {self.invoice_ref}: no charge lines were found.')
        if not re.fullmatch(r'\d{4}-\d{2}', self.period_month or ''):
            raise InvoiceParseError(
                f'{self.source} {self.invoice_ref}: bad period month {self.period_month!r}.')

        got = sum((ln.amount for ln in self.lines), Decimal('0'))
        diff = self.total - got
        if diff == 0:
            return
        tolerance = Decimal('0.01') * len(self.lines)
        if abs(diff) > tolerance:
            raise InvoiceParseError(
                f'{self.source} {self.invoice_ref}: the lines add up to {got} but the invoice '
                f'says {self.total}. That is more than the {tolerance} of display rounding a '
                f'{len(self.lines)}-line invoice can explain — the layout has changed. Fix the '
                f'parser rather than the figure.')
        self.lines.append(InvoiceLine(
            self.source.title(), "Rounding (the provider's own subtotals)", diff))


# ── Google Workspace ──────────────────────────────────────────────────────────
# Invoiced in MYR, so no FX. A clean tax invoice: one subscription line plus service tax.

_WS_REF = re.compile(r'Invoice number:\s*(\d+)')
_WS_PERIOD = re.compile(r'Summary for\s+\d+\s+(\w+)\s+(\d{4})\s*-\s*\d+\s+\w+\s+\d{4}')
# The three figures print immediately ABOVE their three labels — that block is the anchor, and
# it is far more stable than counting 'MYR nn.nn' occurrences across the whole document.
_WS_TOTALS = re.compile(
    r'MYR\s*([\d,.]+)\s*\n\s*MYR\s*([\d,.]+)\s*\n\s*MYR\s*([\d,.]+)\s*\n'
    r'\s*Subtotal in MYR\s*\n\s*Service tax\s*\(([\d.]+)%\)\s*\n\s*Total in MYR')
_WS_PLAN = re.compile(r'Google Workspace\s+(Business \w+)\s+Usage')


def detect_workspace(text: str) -> bool:
    return 'Google Workspace' in text and 'Invoice number:' in text


def parse_workspace(text: str) -> ParsedInvoice:
    ref = _WS_REF.search(text)
    period = _WS_PERIOD.search(text)
    totals = _WS_TOTALS.search(text)
    if not (ref and period and totals):
        raise InvoiceParseError(
            'Google Workspace: could not find the invoice number, the billed period and the '
            'subtotal/tax/total block. All three are required.')
    subtotal, tax, total, tax_pct = (
        _invoice_amount(totals.group(1)), _invoice_amount(totals.group(2)),
        _invoice_amount(totals.group(3)), totals.group(4))
    plan = _WS_PLAN.search(text)
    plan_name = plan.group(1) if plan else 'Subscription'
    return ParsedInvoice(
        source='workspace',
        invoice_ref=ref.group(1),
        currency='MYR',
        period_month=_period_month(period.group(1), period.group(2)),
        total=total,
        lines=[
            InvoiceLine('Google Workspace', plan_name, subtotal),
            # Tax carried as its own line, matching how the GCP export bills it, so
            # `platform_cost.is_tax` recognises it and it lands in neither cost bucket.
            InvoiceLine('Invoice', f'Service tax ({tax_pct}%)', tax),
        ],
    )


# ── Supabase ──────────────────────────────────────────────────────────────────
# Invoiced in USD, and billed on an 8th-to-7th cycle rather than a calendar month — which is
# exactly what `PlatformCost.period_note` exists to record.

_SB_REF = re.compile(r'Invoice number\s+(\S+)')
#: ⚠ PAID **OR** DUE, and the difference is which document Supabase was asked for. Their RECEIPT
#: says "Amount paid"; their INVOICE for the same reference says "Amount due". On 2026-10-28 the
#: owner supplied September as `Invoice-TPTHYS-00011.pdf` and every field failed at once, which is
#: this parser working as designed — it refuses rather than reporting a smaller bill.
#:
#: Taking "due" is right for a COST ledger: the ledger records what the platform was BILLED, and
#: an invoice is that bill. It is not a weaker figure either, because the reconciliation below
#: still refuses unless it equals the printed subtotal — a part-paid document cannot slip through
#: as a whole one.
#:
#: ⚠ ONE STRAY SPACE BEFORE THE DECIMAL POINT IS TOLERATED. `pypdf` reads TPTHYS-00012's total
#: (8 November 2026) as `$27 .00`; without the optional ` .00` the figure stopped at `27`. Only
#: that one shape is accepted, and `_sb_amount` removes the space before the figure is read.
_SB_FIGURE = r'\$([\d,.]+(?: \.\d+)?)'
_SB_PAID = re.compile(r'Amount (?:paid|due)\s+' + _SB_FIGURE)
_SB_SUBTOTAL = re.compile(r'Subtotal\s+' + _SB_FIGURE)
#: The tax line, which first appeared on TPTHYS-00012: 'MY (8%) $2.00', printed on the line
#: DIRECTLY below the subtotal. Anchored there, so no other line on the page can be read as tax;
#: a country code and a percentage, with or without brackets and a trailing word 'tax'.
_SB_TAX = re.compile(
    r'Subtotal\s+\$[\d,.]+(?: \.\d+)?\s*\n\s*([A-Z]{2})\s*\(?\s*([\d.]+)%\s*\)?(?:\s*tax)?\s+'
    + _SB_FIGURE)
#: The day the document itself was written: 'Receipt date Sep 8, 2026' / 'Invoice date Oct 8, 2026'.
_SB_DOC_DATE = re.compile(r'(?:Receipt|Invoice) date\s+(\w{3})\s+(\d+),\s*(\d{4})')
# The first usage window on the receipt; every line shares it.
_SB_WINDOW = re.compile(r'(\w{3})\s+(\d+)\s*[–-]\s*(\w{3})\s+(\d+),\s*(\d{4})')
_SB_PLAN = re.compile(r'(Pro Plan|Team Plan|Free Plan)')


def detect_supabase(text: str) -> bool:
    return 'Supabase' in text and 'Invoice number' in text


def _sb_amount(figure) -> Decimal:
    """A Supabase figure, with the one stray space `_SB_FIGURE` allows taken out first."""
    return _invoice_amount(str(figure).replace(' ', ''))


def parse_supabase(text: str) -> ParsedInvoice:
    ref = _SB_REF.search(text)
    paid = _SB_PAID.search(text)
    subtotal = _SB_SUBTOTAL.search(text)
    window = _SB_WINDOW.search(text)
    doc_date = _SB_DOC_DATE.search(text)
    if not (ref and paid and subtotal and window and doc_date):
        raise InvoiceParseError(
            'Supabase: could not find the invoice number, the amount paid or due, the subtotal, '
            'the billed window and the document date. All five are required.')
    total, sub = _sb_amount(paid.group(1)), _sb_amount(subtotal.group(1))
    tax = _SB_TAX.search(text)
    tax_amount = _sb_amount(tax.group(3)) if tax else Decimal('0')
    # ⚠ SUBTOTAL PLUS TAX MUST BE THE AMOUNT, EXACTLY. A receipt with no tax line reconciles as
    # it always did (subtotal = amount); any other gap is still a refusal.
    if total != sub + tax_amount:
        taxed = f' plus tax {tax_amount}' if tax else ''
        raise InvoiceParseError(
            f'Supabase {ref.group(1)}: subtotal {sub}{taxed} and amount paid/due {total} '
            f'disagree.')

    start_mon, start_day, end_mon, end_day, year = window.groups()
    # ⚠ THE PRINTED YEAR BELONGS TO THE END OF THE RANGE. 'Dec 8 – Jan 7, 2027' carries one year
    # and the window straddles two: the start is December **2026**. Reading the printed year for
    # both would file December 2026 as December 2027 — a month that has not happened — every
    # January. Found while adding the check below, which would otherwise have turned every
    # January import into a refusal.
    # `_period_month` is what validates a month name, so it runs on both before either is indexed.
    _period_month(start_mon, year), _period_month(end_mon, year)
    start_year = int(year)
    if MONTHS[str(start_mon)[:3].lower()] > MONTHS[str(end_mon)[:3].lower()]:
        start_year -= 1
    year = str(start_year)
    # ⚠ THE FIRST WINDOW MUST BE A WINDOW THAT HAS ALREADY STARTED. Supabase lists the past
    # period's usage first and the NEXT period's plan fee second, and the month is taken from the
    # first — which is right for the documents seen so far. But a plan-only document (a quiet
    # month, or a new project) has no usage block, so the first window is the FORWARD one:
    # 'Oct 8 – Nov 7' on an invoice dated 8 October would file October, a month that has not
    # closed, and then ask for an exchange rate that does not exist yet. Adversarial review,
    # 2026-10-28. A window that opens on or after the document's own date is refused rather
    # than filed under a guess.
    if _period_month(start_mon, year) >= _period_month(doc_date.group(1), doc_date.group(3)):
        raise InvoiceParseError(
            f'Supabase {ref.group(1)}: the first billed window starts {start_mon} {start_day} '
            f'{year}, which is not before the document date {doc_date.group(1)} '
            f'{doc_date.group(2)}, {doc_date.group(3)} — so the month this bills cannot be read '
            f'from it.')
    plan = _SB_PLAN.search(text)
    # One plan line: every metered line on this receipt is discounted to zero by the plan, so the
    # plan fee IS the subtotal. The self-check in `ParsedInvoice` proves that rather than assuming it.
    lines = [InvoiceLine('Supabase', plan.group(1) if plan else 'Plan', sub)]
    if tax:
        # Tax carried as its own line, as Google Workspace does, and NAMED with the word "tax"
        # (Supabase prints only 'MY (8%)') so `platform_cost.is_tax` puts it in the 'tax' bucket.
        lines.append(InvoiceLine('Invoice', f'Service tax ({tax.group(1)} {tax.group(2)}%)',
                                 tax_amount))
    # ⚠ THE MONTH IS THE ONE THE USAGE WINDOW OPENS IN, not the receipt date. The receipt for
    # 'Aug 8 – Sep 7' is DATED 8 September, so keying on the receipt date would file August's
    # database under September and then discount or charge it by September's terms.
    return ParsedInvoice(
        source='supabase',
        invoice_ref=ref.group(1),
        currency='USD',
        period_month=_period_month(start_mon, year),
        total=total,
        lines=lines,
        period_note=(f'Supabase bills {start_mon} {start_day} to {end_mon} {end_day}, '
                     f'not the calendar month.'),
    )


# ── Anthropic ─────────────────────────────────────────────────────────────────
# Invoiced in USD, billed 3rd-to-3rd rather than by calendar month, and — unlike every other
# provider here — it is a cost of DELIVERING HOURS, not of running the platform. See
# `platform_cost.DEVELOPMENT_SKU_MARKERS`: the word "Anthropic" in the service name is what keeps
# it out of the infrastructure charge, so that the hourly rate is the only thing recovering it.

_AN_REF = re.compile(r'Invoice number\s+([A-Z0-9]+\s+\d+)')
_AN_PAID = re.compile(r'Amount paid\s+\$([\d,.]+)')
_AN_SUBTOTAL = re.compile(r'Subtotal\s+\$([\d,.]+)')
# 'SST - Malaysia  8% on $100.00  $8.00' — the percentage and the amount, in one shape.
_AN_TAX = re.compile(r'(SST|GST|VAT)[^\n]*?([\d.]+)%\s*on\s*\$[\d,.]+\s*\$([\d,.]+)')
_AN_MON = r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)'
# The service window, and the plan line found BY ITS PLACE: the line just above the window.
# TD-1109: this used to look for the words "Max plan", "Pro plan" or "Team plan", so the first
# "Claude Ultra" receipt (ZOX36MBZ 0014) was refused. The PDF extraction drops the en-dash, so the
# separator is optional. A window that crosses a year may print the start year too.
_AN_WINDOW = re.compile(
    r'^[ \t]*([^\n]*?\S)[ \t]*\n\s*' + _AN_MON + r'\s+(\d{1,2})(?:,\s*(\d{4}))?\s*[–-]?\s*'
    + _AN_MON + r'\s+(\d{1,2}),\s*(\d{4})',
    re.IGNORECASE | re.MULTILINE)
#: The table's own column heading. If it is the line above the window, the plan line is missing.
_AN_HEADING = re.compile(r'Description\b', re.IGNORECASE)


def _an_period_month(start_mon, start_day, start_year, end_mon, end_day, end_year) -> str:
    """The month an Anthropic bill is filed under: the month that holds MOST of its days.

    Owner ruling, 29 Oct 2026 (ZOX36MBZ 0013): a bill whose window starts on the 28th (28 Oct to
    28 Nov) belongs to the month that holds most of its days, November. The window runs from the
    start day up to the day before the end day (the end day is the next bill's start). A 3rd-to-
    3rd window still files under the month it starts in, as before; an even split does too. Any
    other window whose last day is not in the next calendar month (longer than that) also files
    under the start month. The printed year belongs to the end date; with no start year printed,
    a start month later in the year than the end month is in the year before, and a start month
    equal to it is in the same year. So an annual window printed without a start year (Jan 5 to
    Jan 5, 2027) does not run forward and REFUSES; no such bill has been seen."""
    s_mon, e_mon = MONTHS[start_mon[:3].lower()], MONTHS[end_mon[:3].lower()]
    e_year = int(end_year)
    s_year = int(start_year) if start_year else (e_year - 1 if s_mon > e_mon else e_year)
    try:
        start, end = date(s_year, s_mon, int(start_day)), date(e_year, e_mon, int(end_day))
    except ValueError as exc:
        raise InvoiceParseError(f'Anthropic: the plan window is not a real date ({exc}).') from exc
    if end <= start:
        raise InvoiceParseError(
            f'Anthropic: the plan window {start_mon} {start_day} to {end_mon} {end_day}, '
            f'{end_year} does not run forward.')
    next_month = date(s_year + (s_mon == 12), s_mon % 12 + 1, 1)
    last_day = end - timedelta(days=1)
    month = start
    if (last_day.year, last_day.month) == (next_month.year, next_month.month) \
            and (end - next_month).days > (next_month - start).days:
        month = next_month      # two calendar months, and the second holds more of the days
    return f'{month.year:04d}-{month.month:02d}'


def detect_anthropic(text: str) -> bool:
    return 'Anthropic' in text and 'Invoice number' in text


def parse_anthropic(text: str) -> ParsedInvoice:
    ref = _AN_REF.search(text)
    paid = _AN_PAID.search(text)
    subtotal = _AN_SUBTOTAL.search(text)
    window = _AN_WINDOW.search(text)
    if not (ref and paid and subtotal and window):
        raise InvoiceParseError(
            'Anthropic: could not find the invoice number, the amount paid, the subtotal and '
            'the plan window. All four are required.')

    plan_name, start_mon, start_day, start_year, end_mon, end_day, year = window.groups()
    if _AN_HEADING.match(plan_name):
        raise InvoiceParseError(
            'Anthropic: the line above the plan window is the table heading, so the plan line '
            'is missing.')
    lines = [InvoiceLine('Anthropic', plan_name, _invoice_amount(subtotal.group(1)))]

    tax = _AN_TAX.search(text)
    if tax:
        # ⚠ NAMED WITH THE WORD "tax" ON PURPOSE. `platform_cost.is_tax` recognises a line by
        # that word, and Anthropic prints only "SST". Widening `is_tax` to match SST/GST/VAT was
        # the alternative and was rejected: 'vat' is a substring of ordinary words like
        # "innovate", so it would silently turn real charges into tax. Naming the line correctly
        # is precise; loosening the matcher is not.
        lines.append(InvoiceLine(
            'Invoice', f'Sales tax ({tax.group(1)} {tax.group(2)}%)', _invoice_amount(tax.group(3))))

    # ⚠ THE MONTH OF THE SERVICE PERIOD, not the date paid. The receipt dated 3 September buys
    # the plan for 3 September to 3 October, so it is September's; filing it by the payment date
    # would be right by accident here and wrong the moment a provider bills in arrears instead.
    # A window that starts late in a month (28 Nov to 28 Dec) is filed under the month that holds
    # most of its days (owner, 29 Oct 2026): see `_an_period_month`.
    return ParsedInvoice(
        source='anthropic',
        invoice_ref=ref.group(1),
        currency='USD',
        period_month=_an_period_month(start_mon, start_day, start_year, end_mon, end_day, year),
        total=_invoice_amount(paid.group(1)),
        lines=lines,
        period_note=(f'Anthropic bills {start_mon} {start_day} to {end_mon} {end_day}, '
                     f'not the calendar month.'),
    )


# ── Twilio ────────────────────────────────────────────────────────────────────
# Invoiced in USD, on a clean calendar month, with a per-product summary that is already the
# grain the ledger wants.

_TW_REF = re.compile(r'Invoice Number\s*\n\s*(\S+)')
_TW_PERIOD = re.compile(r'Invoice for\s*\n?.*?\n?\s*(\w{3})\w*\s+\d+\s+(\d{4})\s*-\s*\w+\s+\d+\s+\d{4}',
                        re.DOTALL)
# The product summary: a product name on its own line, its amount on the next, ending at the
# 'Invoice Amount' total. Anchored on that terminator so the detailed breakdown below — which
# repeats the same products — cannot be swept in and double-count the bill.
_TW_SUMMARY = re.compile(
    r'^([A-Z][A-Za-z ]+?)\s*\n\s*\$([\d,.]+)\s*$', re.MULTILINE)
_TW_TOTAL = re.compile(r'Invoice Amount\s*\n\s*\$([\d,.]+)')


def detect_twilio(text: str) -> bool:
    return 'Twilio' in text and 'Invoice Number' in text


def parse_twilio(text: str) -> ParsedInvoice:
    ref = _TW_REF.search(text)
    total_m = _TW_TOTAL.search(text)
    if not (ref and total_m):
        raise InvoiceParseError(
            'Twilio: could not find the invoice number and the invoice amount.')
    ref_value = ref.group(1)
    total = _invoice_amount(total_m.group(1))

    # The month is in the invoice number itself ('MTSOJA-2026-08'), which is the most stable
    # thing on the page. The printed period is the cross-check, not the source.
    month_from_ref = re.search(r'(\d{4})-(\d{2})$', ref_value)
    if month_from_ref:
        period_month = f'{month_from_ref.group(1)}-{month_from_ref.group(2)}'
    else:
        period = _TW_PERIOD.search(text)
        if not period:
            raise InvoiceParseError(
                f'Twilio {ref_value}: neither the invoice number nor the printed period gives '
                f'a billing month.')
        period_month = _period_month(period.group(1), period.group(2))

    # Only the block ABOVE the total is the summary; everything after it is the detail.
    head = text[:total_m.start()]
    lines = []
    for name, amount in _TW_SUMMARY.findall(head):
        name = name.strip()
        if name.lower() in ('invoice amount', 'services total', 'quantity', 'amount'):
            continue
        lines.append(InvoiceLine('Twilio', name, _invoice_amount(amount)))

    return ParsedInvoice(
        source='twilio',
        invoice_ref=ref_value,
        currency='USD',
        period_month=period_month,
        total=total,
        lines=lines,
    )


# ── Google Cloud: read for CHECKING only, never for feeding ───────────────────
# ⚠ This deliberately returns no ledger lines. The BigQuery export is the authoritative source —
# it carries every SKU, which the statement does not — and on 2026-09-11 it was proved to match
# these statements to the cent once `invoice.month` and credits were applied. The statement's one
# job here is to catch the day that stops being true.

_GCP_ACTIVITY = re.compile(r'MYR\s*([\d,.]+)\s*\n\s*-?MYR\s*[\d,.]+\s*\n\s*MYR\s*[\d,.]+\s*\n'
                           r'\s*Google Cloud')
_GCP_SUMMARY = re.compile(r'Summary for\s+\d+\s+(\w{3})\w*\s+(\d{4})')


def detect_gcp_statement(text: str) -> bool:
    return 'Google Cloud' in text and 'This is not a bill' in text


def parse_gcp_statement(text: str):
    """Return ``(period_month, total_new_activity)`` — the figure the ledger must reproduce.

    Returns ``None`` when the statement cannot be read. Unlike every other parser this does NOT
    raise, because nothing depends on it: a failure here costs a cross-check, not a ledger row.
    """
    summary = _GCP_SUMMARY.search(text)
    activity = _GCP_ACTIVITY.search(text)
    if not (summary and activity):
        return None
    try:
        return _period_month(summary.group(1), summary.group(2)), _invoice_amount(activity.group(1))
    except InvoiceParseError:
        return None


PARSERS = (
    ('workspace', detect_workspace, parse_workspace),
    ('supabase', detect_supabase, parse_supabase),
    ('anthropic', detect_anthropic, parse_anthropic),
    ('twilio', detect_twilio, parse_twilio),
)


def pdf_text(path) -> str:
    """All the text in a PDF (a path, or the file's bytes), pages joined by newlines.

    `pypdf` only — an owner-run reporting tool must not pull an image stack into the service
    image, and every invoice these providers issue is a text PDF.
    """
    try:
        from pypdf import PdfReader
    except ImportError as exc:      # pragma: no cover - environment-dependent
        raise InvoiceParseError(
            'pypdf is not installed. This is an owner-run reporting tool; install it locally '
            'rather than adding it to the service image.') from exc
    if isinstance(path, (bytes, bytearray)):
        # TD-247: the cron door reads the PDF from Drive into memory, never onto disk.
        import io
        reader = PdfReader(io.BytesIO(bytes(path)))
    else:
        reader = PdfReader(str(path))
    return normalise('\n'.join((page.extract_text() or '') for page in reader.pages))


def parse_text(text: str):
    """Dispatch to whichever provider's parser recognises this document.

    ⚠ Returns ``None`` for an unrecognised file rather than guessing at one. A parser applied to
    the wrong provider's invoice is how a Twilio total ends up filed as Supabase.
    """
    # Normalised here too, not only in `pdf_text`: a caller with raw text (a test, a paste) must
    # get the same answer as the command, or the tests stop proving anything about the command.
    text = normalise(text)
    for _source, detect, parse in PARSERS:
        if detect(text):
            return parse(text)
    return None
