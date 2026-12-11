"""Which way a Vircle transaction moved money, read from its DuitNow type (TD-799, 2026-11-28).

⚠⚠ **THE `TX Type` WORD IS NOT TRUSTED ANY MORE.** Vircle's export changed around 16 November 2026:
a payment to a SHOP now arrives as `Received` (Entry Type `DEBIT`) and money in FROM A PERSON as
`Spend` (Entry Type `CREDIT`). Files from before then carry the old, correct words. `Entry Type`
has drifted too (it read `CREDIT` on a spend before, `DEBIT` now). The ONE column that has meant
the same thing in every export is `duitnow_type`, so direction is decided here, from that alone,
and the same rule gives the same answer for an old file and a new one.

- A MERCHANT QR type (static or dynamic) is money leaving the wallet at a shop: `SPEND`.
- A PERSON type (customer QR, static or dynamic, or a transfer by account) is money from a
  person into the wallet: `RECEIVED`, and `is_person_transfer`.
- Anything else, BLANK included, is NOT GUESSED: `direction_for_duitnow_type` returns `''` and
  the importer skips the row as a named finding (`IngestReport.unknown_types`), which raises the
  alert email. A new code is added to a set below by hand, after someone has looked at it.

⚠ Measured on the staged exports (counts only, 2026-11-28): every merchant row was a spend and
every person row was money IN. No outgoing person transfer has been seen. If Vircle ever exports
one, it will read as `RECEIVED` here; that is the open question TD-799 records.
"""
import re

#: The stored `tx_type` values. Readers filter on `TX_SPEND`.
TX_SPEND = 'SPEND'
TX_RECEIVED = 'RECEIVED'

MERCHANT_DUITNOW_TYPES = frozenset({
    'STATIC_MERCHANT_QR_CODE_DUITNOW',
    'DYNAMIC_MERCHANT_QR_CODE_DUITNOW',
})

#: ⚠ This, never the shape of the merchant's name, decides "a person". Half the real merchants are
#: registered under an individual's name (hawker stalls, sundry shops).
PERSON_DUITNOW_TYPES = frozenset({
    'STATIC_CUSTOMER_QR_CODE_DUITNOW_P2P',
    'DYNAMIC_CUSTOMER_QR_CODE_DUITNOW_P2P',
    'P2P_DUITNOW_BY_ACCOUNT',
})

#: A letter first and at least one underscore, as every real code has: a bare number (an account
#: or card number in the wrong column) or a one-word name never matches.
_TYPE_CODE = re.compile(r'^(?=.{1,64}$)[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$')


def direction_for_duitnow_type(duitnow_type) -> str:
    """`SPEND` · `RECEIVED` · `''` (unknown or blank: the caller must report it, never guess)."""
    if duitnow_type in MERCHANT_DUITNOW_TYPES:
        return TX_SPEND
    if duitnow_type in PERSON_DUITNOW_TYPES:
        return TX_RECEIVED
    return ''


def is_person_duitnow_type(duitnow_type) -> bool:
    return duitnow_type in PERSON_DUITNOW_TYPES


def is_merchant_duitnow_type(duitnow_type) -> bool:
    return duitnow_type in MERCHANT_DUITNOW_TYPES


def printable_type_code(value) -> str:
    """The code itself when it LOOKS like a code, else a placeholder. A report and an alert email
    print this; a cell holding a name or a number pasted into the wrong column never reaches them."""
    if not value:
        return '<blank>'
    return value if _TYPE_CODE.match(value) else '<not a type code>'
