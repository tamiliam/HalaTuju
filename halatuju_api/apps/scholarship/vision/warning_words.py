"""Plain words for old AI notes (TD-861): a stored warning that names a field by its code ("candidate_nric is
missing") is SHOWN to staff in words ("IC number is missing").

Display only. The stored read is never edited: ``plain_warnings`` returns a NEW list, one item per input item,
same order, nothing dropped. A key in ``FIELD_WORDS`` becomes its words; any other snake_case token has its
underscores turned into spaces, so a field added to a reader later still reads as plain words. A quote or
backtick that wraps a key on both sides goes with it. A token that sits inside a path, a web address, an
e-mail address or a file name (a "/", ".", "@" or "-" touching it, or a dot and a letter after it) is left alone.
One-word keys ("name", "nric") have no underscore and are not touched: they already read as words.

The map covers the keys of the six Gemini readers whose old notes hold one: water bill, electricity bill,
salary slip, EPF, STR and offer letter (`schemas._FIELD_SCHEMAS`, `offer_reader.LATER_FIELDS`).
"""
import re

#: Field key -> the words staff already see for it (British English, short).
FIELD_WORDS = {
    # offer letter
    'candidate_name': 'candidate name', 'candidate_nric': 'IC number',
    'candidate_nric_source': 'where the IC number is printed', 'candidate_address': 'address',
    'programme_code': 'programme code', 'reporting_venue': 'reporting venue', 'offer_date': 'offer date',
    'reporting_date': 'reporting date', 'reporting_date_label': 'reporting date label',
    'bidang_pengkhususan': 'specialisation',
    # STR
    'recipient_name': 'STR recipient name', 'recipient_nric': "STR recipient's IC number",
    'source_type': 'kind of STR proof',
    # salary slip
    'gross_income': 'gross income', 'net_income': 'net income', 'gross_income_ytd': 'year-to-date gross income',
    'signed_date': 'signing date',   # TD-1457: a declaration form's Tarikh
    # EPF
    'employer_number': 'employer number', 'latest_balance': 'balance', 'last_contribution': 'last contribution',
    'monthly_contribution': 'monthly contribution', 'months_counted': 'months counted',
    'employer_contribution_total': 'employer contribution total',
    'employee_contribution_total': 'employee contribution total',
    'contribution_status': 'contribution status', 'statement_date': 'statement date',
    # water and electricity bills
    'unpaid_balance': 'unpaid balance', 'billing_period': 'billing period', 'bill_date': 'bill date',
    'account_no': 'account number', 'usage_m3': 'water usage', 'usage_kwh': 'electricity usage',
}

_KEY = r'[a-z]+(?:_[a-z0-9]+)+'
#: A key wrapped in matching quotes / backticks, or a bare key not touching a path, address or file name.
_PATTERN = re.compile(
    rf'(?<![\w/.@-])(?P<q>["\'`])(?P<quoted>{_KEY})(?P=q)(?![\w/@-])'
    rf'|(?<![\w/.@-])(?P<bare>{_KEY})(?![\w/@-]|\.\w)')


def _words_for(match) -> str:
    key = match.group('quoted') or match.group('bare')
    return FIELD_WORDS.get(key) or key.replace('_', ' ')


def plain_warnings(warnings):
    """A new list of ``warnings`` with each field key in words. Never drops, adds or reorders an item; an item
    with no key (or not a string) comes back as it was. ``None`` or an empty list comes back as an empty list."""
    return [_PATTERN.sub(_words_for, w) if isinstance(w, str) else w for w in (warnings or [])]
