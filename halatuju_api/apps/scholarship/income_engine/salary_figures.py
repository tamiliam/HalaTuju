"""Reading a figure off a payslip or an EPF statement: the monthly amount, arrears, the
employer-less EPF case and the salary an EPF contribution implies.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
from __future__ import annotations

import re



# ── Per-capita income from the documents (Check-1 I4, salary route) ──────────
_AMOUNT_RE = re.compile(r'(\d[\d,]*\.?\d*)')
# EPF total monthly contribution ≈ 11% (employee) + 13% (employer) = 24% of salary, so a
# salary estimate when there's no payslip: monthly_salary ≈ contribution / 0.24.
_EPF_CONTRIB_RATE = 0.24

# #9 payslip-vs-EPF tolerance. The payslip gross and the EPF-implied salary rarely match
# to the ringgit — overtime, late employer payments, and variable operator-grade pay all
# move them apart — so the flag stays QUIET unless they diverge a lot. Flag only when the
# ratio (slip ÷ epf_implied) falls outside this band (the bounds are reciprocals, so it is
# symmetric: more than ~1.67× apart in either direction).
_SLIP_EPF_LO = 0.6
_SLIP_EPF_HI = 1.67

# A backstop on a garbled salary read: net (take-home) can never exceed gross (net =
# gross − deductions). A small tolerance absorbs rounding/OCR noise; beyond it the read
# is inconsistent and must not be trusted for the income figure.
_NET_OVER_GROSS_TOL = 1.02

# TD-151 (2), 2026-10-02 — a PLAUSIBILITY window on a payslip's monthly figure. A figure outside it
# is a misread, not a fact: it gets the same "unreliable → None → verify at interview" treatment as
# net > gross, never a band of its own. The bounds come from the payslips we hold, measured on the
# 2026-10-02 local snapshot corpus (88 readable slips, `eval/regression_check.py` replays it):
# the smallest real monthly figure is RM357.22 and the largest RM9,900.04; #66's ringgit|sen voucher
# misread RM326.00 as RM32,600. The ceiling (RM20,000) is ~2x the largest real slip and below that
# misread; the floor (RM100) is ~3.5x below the smallest real slip and above a dropped-decimal
# reading (÷100) of every wage up to RM10,000. Applied in the source currency, before the SGD step.
# TD-323 (2026-10-03, after the adversarial review's F1): an EPF statement's implied salary takes
# the FLOOR only (`_SLIP_MONTHLY_MIN`), and only where it becomes the BAND figure
# (`epf_band_salary`, read by `amounts.earner_monthly_income`). NO CEILING: a very high implied
# salary stays a figure and bands red "above the line" (interview), exactly as before — a ceiling
# would turn it into "no figure" and let a declared amount or a silent divergence check stand in
# for the strongest evidence on file. `_epf_monthly_salary` itself is UNWINDOWED, because its other
# readers (the payslip/EPF divergence anomaly, `income_shown`, the evidence and submission gates)
# ask "was a figure read?", not "how big is it?". The five corpus statements with a table imply
# RM1,647.69 – RM7,316.67 (`eval/epf_table_check.py`).
_SLIP_MONTHLY_MIN = 100.0
_SLIP_MONTHLY_MAX = 20000.0

# Audit 14 part 2.5 (TD-1080, owner Q5 of 14 Dec 2026): an EPF AVERAGE that does not fit the
# statement's last month ("monthly_contribution") is not counted. `_epf_monthly_salary` gives None,
# the same "cannot read the amount" as a table we could not read; no amount is guessed in its place.
# Limits, both on (average per month) / (last month):
#   * above 3: three times covers a last month that is a part month (about 2x), a job moved to lower
#     pay, an AI read that gives the member share as the last month (about 2.2x), and the two
#     together; 2x would refuse those real statements. A total of 4 to 12 months put in the average
#     field reads 4x to 12x and is refused. A GAP (review r1): a total of 2 or 3 months reads 2x to
#     3x and still passes, as this limit cannot tell it from a part month or a member-share last
#     month; only the one-month rule below catches it, and only when one month is counted.
#   * below 1/5: a last month that carries a bonus (3 months' bonus on 12 months reads 0.31) must
#     still read; a dropped digit (0.1) does not.
_EPF_AVG_OVER_LAST_MAX = 3.0
_EPF_AVG_UNDER_LAST_MIN = 0.2
# The sum rules below allow RM1.00 or 2%, whichever is larger, for rounding and a misread sen.
_EPF_FIT_TOL_RM = 1.0
_EPF_FIT_TOL_SHARE = 0.02


def _plausible_monthly(amount):
    """True when a payslip's monthly figure is inside the plausibility window (or is 0/None, which
    the callers already read as "no figure")."""
    return not amount or _SLIP_MONTHLY_MIN <= amount <= _SLIP_MONTHLY_MAX


def _salary_monthly_amount(f):
    """A salary slip's representative MONTHLY pay — gross preferred, else net — but ONLY when the
    read is internally consistent. A garbled OCR of a hand-written voucher can mis-read the ruled
    ringgit|sen columns or grab the wrong cells; the tell is **net > gross**, impossible on a real
    payslip. When that happens the amount is unreliable → return None, so income falls to 'verify at
    interview' rather than asserting a false (often 100x-inflated) figure. (#66.)

    Prefers the ANNUALISED figure when the slip carries a YEAR-TO-DATE gross (``gross_income_ytd``):
    a single payslip month under-states a job with variable overtime (#13: basic RM3,800/mo but YTD
    ÷ 12 ≈ RM7,064/mo). YTD ÷ 12 is the representative monthly (the YTD period is ambiguous — a
    flagged interview item — so the headroom band routes a near-line annualised figure to 'unsure').
    Never lets a mis-read YTD DEFLATE the figure below the single month — which also means a YTD
    with NO readable monthly figure is unusable (the deflate guard can't run)."""
    gross = _parse_slip_rm(f.get('gross_income'))
    net = _parse_slip_rm(f.get('net_income'))
    if gross and net and net > gross * _NET_OVER_GROSS_TOL:
        return None
    month = gross or net
    if not _plausible_monthly(month):
        return None                       # TD-151: RM0.50 or RM32,600 a month is a misread
    ytd = _parse_slip_rm(f.get('gross_income_ytd'))
    # YTD is trustworthy only ALONGSIDE a readable monthly figure (the >= deflate guard).
    # Alone, its period is unknowable: an early-year slip's YTD ÷ 12 understates income up
    # to 12× (January: RM3,800 actual → RM317 "monthly" → a false B40 green). Unreadable
    # monthly cells → None → 'verify at interview', same as the garbled-read rule above.
    if ytd and month is not None:
        annualised = round(ytd / 12.0, 2)
        if annualised >= month and _plausible_monthly(annualised):
            return annualised
    return month


def _parse_rm(s):
    """Parse an RM figure ('RM 9,900.04' / '2400.00' / 'RM2,400') → float, or None."""
    if not s:
        return None
    m = _AMOUNT_RE.search(str(s).replace(' ', ''))
    if not m:
        return None
    try:
        return float(m.group(1).replace(',', ''))
    except ValueError:
        return None


# TD-1022: a LEADING minus that TOUCHES the amount: '-RM1,000', '-MYR1,000', 'RM-1,000',
# 'MYR-1,000', '-1,000'. A minus with a space after it ('- RM1,000' a bullet, 'RM -2,500.00' a
# fill dash on a hand-written voucher, '-   1,000.00' a table border) is not a sign, so it reads
# positive. A range ('RM1,000 - RM2,000'), the trailing '/-' and '(RM1,000)' do not start with a minus.
_SLIP_NEGATIVE_RE = re.compile(r'^\s*(?:-(?:RM|MYR)\s*|(?:RM|MYR)-|-)\d', re.IGNORECASE)


def _parse_slip_rm(s):
    """A payslip figure, KEEPING a leading minus: '-RM1,000' → -1000.0, so a negative month
    fails the plausibility window instead of reading as RM1,000 earned (TD-1022). ``_parse_rm``
    stays sign-blind on purpose (bill and arrears readers rely on it)."""
    amount = _parse_rm(s)
    if amount and _SLIP_NEGATIVE_RE.match(str(s)):
        return -amount
    return amount


def _arrears_amount(raw):
    """Parse a utility bill's arrears (unpaid balance), treating a CREDIT as zero owed.
    A negative balance ('-1.29', 'RM -1.29') or a 'CR'/'kredit' marker means the household
    is AHEAD on the account, not behind — so it must not read as arrears (``_parse_rm``
    strips the minus sign and would otherwise record a credit as a positive amount owed).
    Returns the arrears (float), 0.0 for a credit, or None when nothing parseable."""
    s = str(raw or '').strip()
    if not s:
        return None
    if re.search(r'-\s*\d', s) or re.search(r'\b(cr|kredit|credit)\b', s, re.IGNORECASE):
        return 0.0
    return _parse_rm(s)


def _doc_fields(doc):
    vf = doc.vision_fields if isinstance(getattr(doc, 'vision_fields', None), dict) else {}
    f = vf.get('fields', {})
    return f if isinstance(f, dict) else {}


def epf_no_employer(f):
    """"No. Majikan 000000000" — no employer on the statement date. The statement proving, on its
    own face, that the member was not employed (owner, #126).

    Reads BOTH keys. The schema carries `employer_number` (the No. Majikan) and `employer` (the
    company name), and the reader routinely files the all-zeros NUMBER under `employer` — so the
    two call sites that keyed on `employer_number` alone silently DROPPED the very proof they had
    extracted. Either field carrying the zeros is the same fact.

    One definition, used by both consumers (implied salary → 0, and the unemployment
    corroboration) — they had the same check, hand-written twice, and the same bug twice.
    """
    return any(re.sub(r'\D', '', str(f.get(k) or '')) == '000000000'
               for k in ('employer_number', 'employer'))


def epf_band_salary(f):
    """TD-323: the EPF-implied salary as the BAND figure — `_epf_monthly_salary` with the payslip
    FLOOR only. Below RM100 a month (a single RM110 contribution over a year reads ~RM83) is a
    non-income, not a wage: None, so the earner falls to a declared amount or verify-at-interview.
    0.0 (no employer) is a fact and stands. No ceiling — see `_SLIP_MONTHLY_MIN`'s note."""
    sal = _epf_monthly_salary(f)
    return None if sal and sal < _SLIP_MONTHLY_MIN else sal


def epf_figure_refused(f):
    """TD-323: did this EPF statement imply a salary the band then REFUSED (under the floor)?
    The cockpit's Contribution chip is coloured from this — served, never mirrored."""
    return _epf_monthly_salary(f) is not None and epf_band_salary(f) is None


def slip_figure_refused(f):
    """TD-323: did this payslip show an amount the engine then REFUSED — net > gross, outside the
    window, a zero, or a figure that does not parse? The cockpit's Amount chip is coloured from
    this; "read" means exactly what the chip already reads (a non-blank gross or net)."""
    read = str(f.get('gross_income') or f.get('net_income') or '').strip()
    return bool(read) and not _salary_monthly_amount(f)


def _months_read(f):
    """``months_counted`` as a whole number, or None when it is blank or holds no digit."""
    digits = re.sub(r'\D', '', str(f.get('months_counted') or ''))
    return int(digits) if digits else None


def _epf_average(f):
    """``(average contribution a month, exact)`` that `_epf_monthly_salary` reads, or None.

    Both split totals: (Majikan + Ahli) / months, exact. One total alone: that share grossed up at its
    statutory rate (an estimate, so the ratio limits only). No split: the old average field, exact.
    The months are read as `_epf_monthly_salary` reads them (blank or 0 counts as 1) for the split."""
    er = _parse_rm(f.get('employer_contribution_total'))
    ee = _parse_rm(f.get('employee_contribution_total'))
    n = _months_read(f) or 1
    if er and ee:
        return (er + ee) / n, True
    if er or ee:
        return (er / 0.13 if er else ee / 0.11) * _EPF_CONTRIB_RATE / n, False
    avg = _parse_rm(f.get('avg_monthly_contribution'))
    return (avg, True) if avg is not None else None


def epf_average_fits(f):
    """Audit 14 part 2.5 (TD-1080): does the statement's AVERAGE contribution fit its LAST month?

    False (the average is not counted) when:
      * the old average field is above zero over ``months_counted`` 0 (an average over no month);
      * one month is counted (or none is given, beside split totals) and the last month is neither
        the average nor, beside split totals, one share alone;
      * average x months is less than the last month (the months shown cannot hold the last one);
      * the average is more than `_EPF_AVG_OVER_LAST_MAX` times, or under `_EPF_AVG_UNDER_LAST_MIN`
        of, the last month; a last month of RM0.00 under a positive average is "more than".
    True when there is nothing to compare: no average, or no last month (``monthly_contribution``
    blank), so a statement read without its last month keeps its figure as before."""
    got = _epf_average(f)
    if got is None or got[0] <= 0:
        return True
    avg, exact = got
    shares = [s for s in (_parse_rm(f.get('employer_contribution_total')),
                          _parse_rm(f.get('employee_contribution_total'))) if s]
    split = bool(shares)
    months = _months_read(f)
    if not split and months == 0:
        return False
    last = _parse_rm(f.get('monthly_contribution'))
    if last is None:
        return True
    if last <= 0:
        return False
    tol = max(_EPF_FIT_TOL_RM, last * _EPF_FIT_TOL_SHARE)
    n = (months or 1) if split else months
    # One month: the last month is that month (both shares) or, as an AI read sometimes gives it, one
    # share alone (review r1: the member share as the last month must not be refused here either).
    if exact and n == 1 and all(abs(x - last) > tol for x in (avg, *shares)):
        return False
    if exact and n and avg * n < last - tol:
        return False
    return _EPF_AVG_UNDER_LAST_MIN <= avg / last <= _EPF_AVG_OVER_LAST_MAX


def _epf_monthly_salary(f):
    """Estimate MONTHLY salary from an EPF statement (TD-123 contract). Returns a float
    (0.0 = unemployed), or None when nothing usable. UNWINDOWED (TD-323 review F1): the band reads
    `epf_band_salary`, every other reader reads this.

    - **Unemployed** iff ``No. Majikan == 000000000`` (the only employment check) → 0.0.
    - Otherwise reverse the statutory rates (hardcode employee **11%**, employer **13%**) from
      the contribution TOTALS over the statement + the month count ``n``:
      ``monthly_salary = max(Σ Caruman Majikan /(n·0.13),  Σ Caruman Ahli /(n·0.11))``.
      ``max()`` self-corrects across salary tiers without detecting them: above RM5,000 the
      employer share drops to 12% so the employer-via-13% term under-states, while the
      employee-via-11% term stays exact — ``max()`` selects it.
    - **Legacy fallback** (records extracted before the split totals existed): the old combined
      ``avg_monthly_contribution`` / ``monthly_contribution`` ÷ 0.24.
    - **Audit 14 part 2.5:** None when the average does not fit the last month (`epf_average_fits`)."""
    if epf_no_employer(f):
        return 0.0
    if not epf_average_fits(f):
        return None                       # audit 14 part 2.5: an average that does not fit
    try:
        n = int(re.sub(r'\D', '', str(f.get('months_counted') or '')) or 0) or 1
    except ValueError:
        n = 1
    cands = []
    er = _parse_rm(f.get('employer_contribution_total'))
    ee = _parse_rm(f.get('employee_contribution_total'))
    if er:
        cands.append(er / (n * 0.13))
    if ee:
        cands.append(ee / (n * 0.11))
    if cands:
        return round(max(cands), 2)
    contrib = _parse_rm(f.get('avg_monthly_contribution')) or _parse_rm(f.get('monthly_contribution'))
    return round(contrib / _EPF_CONTRIB_RATE, 2) if contrib else None
