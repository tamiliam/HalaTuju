"""Stored spending rows that a NEWER export of the same dates no longer carries (TD-799).

Vircle restates its exports. When a newer export covers dates we already hold and a transaction we
stored from an older file is simply not in it, something changed at Vircle's end (a reversal, a
correction, a row lost in their export) and a person must look. The importer never deletes on its
own; it names the row and the existing alert email carries it (`IngestReport.missing_from_newer`).

THE RULE, exactly:

- An export's DATE is the `YYYY-MM-DD` its file name starts with. Its RANGE is the inclusive
  min..max of the transaction dates parsed out of it — its own range, not a calendar week.
- A held row (already stored, or arriving in this run) is checked against every export in this run
  dated STRICTLY LATER than the file the row came from. Exports of the same date (a full export
  split A/B) never judge each other, and a file name with no date judges nothing.
- The row is MISSING when its date falls inside at least one such newer export's range AND its
  `txn_id` is in none of them. A row on the boundary date counts as inside; a newer export with a
  shorter range only judges the dates it covers; a `txn_id` repeated in a file is one id.

Prints ids, dates, wallets and file names only: never a merchant, a name or an amount.
"""
from __future__ import annotations

import re
from datetime import date

_FILE_DATE = re.compile(r'^(\d{4})-(\d{2})-(\d{2})')


def export_file_date(name) -> date | None:
    match = _FILE_DATE.match(name or '')
    if not match:
        return None
    try:
        return date(*(int(part) for part in match.groups()))
    except ValueError:
        return None


def _exports(sources) -> list:
    """`[(file date, lo, hi, {txn_id})]` for every source with a dated name and a dated row."""
    out = []
    for name, rows, _unknown in sources:
        when = export_file_date(name)
        dates = [r.txn_date for r in rows if r.txn_date is not None]
        if when is None or not dates:
            continue
        out.append((when, min(dates), max(dates), {r.txn_id for r in rows if r.txn_id}))
    return out


def _held_rows(sources, lo, hi) -> dict:
    """`{txn_id: (txn_date, wallet, source file)}`: the store first, then this run's own rows."""
    from .models import BursarySpendTxn

    held = {}
    # Deliberately platform-wide: this is the nightly IMPORT, not an admin surface.
    # org-fence: NONE, by design (the nightly import).
    for txn_id, when, wallet, source in BursarySpendTxn.objects.filter(
            txn_date__gte=lo, txn_date__lte=hi).values_list(
            'txn_id', 'txn_date', 'wallet_id', 'source_file'):
        held[txn_id] = (when, wallet, source)
    ordered = sorted(sources, key=lambda s: (export_file_date(s[0]) or date.max, s[0]))
    for name, rows, _unknown in ordered:
        for row in rows:
            if row.txn_id and row.txn_date is not None and row.txn_id not in held:
                held[row.txn_id] = (row.txn_date, row.wallet_id, name)
    return held


def missing_from_newer_exports(sources) -> list:
    """`[(txn_id, txn_date, wallet, source file)]`, sorted. Read-only; see the module docstring."""
    exports = _exports(sources)
    if not exports:
        return []
    lo = min(e[1] for e in exports)
    hi = max(e[2] for e in exports)
    missing = []
    for txn_id, (when, wallet, source) in _held_rows(sources, lo, hi).items():
        held_from = export_file_date(source)
        if held_from is None:
            continue
        newer = [e for e in exports if e[0] > held_from]
        if not any(e[1] <= when <= e[2] for e in newer):
            continue
        if any(txn_id in e[3] for e in newer):
            continue
        missing.append((txn_id, when, wallet, source))
    return sorted(missing, key=lambda m: (m[1], m[0]))
