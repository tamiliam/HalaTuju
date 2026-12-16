"""Stored spending rows that a NEWER export of the same dates no longer carries (TD-799).

Vircle restates its exports. When a newer export covers dates we already hold and a transaction we
stored from an older file is simply not in it, something changed at Vircle's end (a reversal, a
correction, a row lost in their export) and a person must look. The importer never deletes on its
own; it names the row and the existing alert email carries it (`IngestReport.missing_from_newer`).

THE RULE, exactly:

- An export's DATE is the `YYYY-MM-DD` its file name starts with. Every file of one date is ONE
  export (a full export split A/B): its ids, its wallets and its RANGE (the min..max of the
  transaction dates parsed out of all its files) are pooled. A file name with no date judges
  nothing.
- ⚠ The nightly run reads only NEW files, so the halves of one date can arrive on different
  nights. A Drive run therefore reads every same-date sibling of a date it is judging with, for
  ids only (`Evidence.siblings`, never ingested). If any file of that date could not be read, that
  date judges NOTHING and the report says "not checked" (`Evidence.unchecked`): half an export
  would name the other half's rows as missing. The local `--file`/`--dir` path pools the files of
  one date that are in the run.
- A held row (already stored, or arriving in this run) is judged by an export dated STRICTLY LATER
  than the file the row came from, and only when BOTH hold:
    * its date `d` is in that export's JUDGED WINDOW: `first row date < d <= min(max(last row
      date, file date), today) - 1 day`. The first day is not judged: a week can end partway through a day and
      the next export start later that same day. The file date itself is not judged (the export
      may have been cut partway through it). But a tail cut short IS judged: an export dated
      23 Nov whose rows stop on 15 Nov still vouches for 16-22 Nov. (A file name with no date
      judges nothing at all, so the "no date: last row date" fallback is never reached.)
      TD-801: the window end is capped at today (the `min(..., today)` above). Today itself is
      not judged. And a file whose name date is LATER than today (a typo'd year, 2062 for 2026)
      judges nothing at all: its true date is unknown, so it is not "newer" than anything. The
      run reports it as "not checked" (`future_dated`, `IngestReport.coverage_future`). Like an
      unreadable date, its ids still count as present, so it can only stop a row being named.
    * the export carries a wallet of the row's ORGANISATION (`wallet_orgs`, from the import's one
      wallet map), or the row's own wallet. So a newer export that drops one of our students
      completely still judges that student's rows, while a second programme's export in the same
      folder (the file name rule is brand-neutral), whose wallets are all another organisation's,
      judges none of ours.
- A judged row is MISSING when its `txn_id` is in none of the newer exports. A `txn_id` repeated in
  a file is one id.
- ⚠ KNOWN LIMITS (docs/decisions.md, TD-799): (1) halves of one date whose rows INTERLEAVE dates,
  or an EARLY half that arrives on a night before its later half, can still false-alarm on that
  night, before the other half is in Drive; the real split halves of 22 Nov 2026 were split by
  date with the later half first, and future exports are single files. (2) Weekly files that
  touch at a single day are not checked across each other on that day.

Prints ids, dates, wallets and file names only: never a merchant, a name or an amount.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.utils import timezone

_FILE_DATE = re.compile(r'^(\d{4})-(\d{2})-(\d{2})')


@dataclass
class Evidence:
    """What a Drive run knows beyond its own new files (filled by `spending_drive`)."""
    #: `(name, rows)` of same-date files read for their ids ONLY. Never ingested.
    siblings: list = field(default_factory=list)
    #: export date -> names of its files that could not be read. That date judges nothing.
    unchecked: dict = field(default_factory=dict)


@dataclass
class _Export:
    lo: date              # the first row date: NOT judged
    hi: date              # the LAST day judged (inclusive): min(max(last row, file date), today) - 1
    ids: set
    wallets: set
    orgs: set


def export_file_date(name) -> date | None:
    match = _FILE_DATE.match(name or '')
    if not match:
        return None
    try:
        return date(*(int(part) for part in match.groups()))
    except ValueError:
        return None


def _exports(sources, evidence, wallet_orgs) -> dict:
    """`{export date: _Export}`, one per DATE: every same-date file in the run and its siblings."""
    pooled: dict = {}
    files = [(name, rows) for name, rows, _unknown in sources] + list(evidence.siblings)
    for name, rows in files:
        when = export_file_date(name)
        if when is None:
            continue
        dates, ids, wallets = pooled.setdefault(when, (set(), set(), set()))
        for row in rows:
            if row.txn_date is not None:
                dates.add(row.txn_date)
            if row.txn_id:
                ids.add(row.txn_id)
            if row.wallet_id:
                wallets.add(row.wallet_id)
    today = timezone.localdate()   # TD-801: a typo'd far-future file year cannot judge past yesterday
    return {when: _Export(min(d), min(max(max(d), when), today) - timedelta(days=1), ids, wallets,
                          set().union(*(wallet_orgs.get(w, ()) for w in wallets)))
            for when, (d, ids, wallets) in pooled.items() if d}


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


def _future_dated(sources, evidence) -> list:
    """`[(export date, [file names])]` of the files in the run whose name date is after today."""
    today = timezone.localdate()
    found: dict = {}
    for name in [s[0] for s in sources] + [s[0] for s in evidence.siblings]:
        when = export_file_date(name)
        if when is not None and when > today:
            found.setdefault(when, set()).add(name)
    return sorted((when, sorted(names)) for when, names in found.items())


def check_against_newer_exports(sources, evidence=None, wallet_orgs=None) -> tuple[list, list, list]:
    """`(missing, not_checked, future_dated)`. Read-only; see the module docstring.

    `wallet_orgs` is `{wallet: set of organisation ids}` from the import's wallet map (no query
    here). Without it, only a row's own wallet puts it in an export's scope.

    `missing` is `[(txn_id, txn_date, wallet, source file)]`, sorted. `not_checked` is
    `[(export date, [file names])]` for every date in the run that judged nothing because one of
    its files could not be read. `future_dated` has the same shape, for every date in the run that
    is later than today (TD-801): such a file judges nothing, as its true date is unknown.
    """
    evidence = evidence or Evidence()
    wallet_orgs = wallet_orgs or {}
    exports = _exports(sources, evidence, wallet_orgs)
    not_checked = sorted((when, sorted(names)) for when, names in evidence.unchecked.items()
                         if when in exports)
    future_dated = _future_dated(sources, evidence)
    skip = set(evidence.unchecked) | {when for when, _names in future_dated}
    if not exports:
        return [], not_checked, future_dated
    lo = min(e.lo for e in exports.values())
    hi = max(e.hi for e in exports.values())
    missing = []
    for txn_id, (when, wallet, source) in _held_rows(sources, lo, hi).items():
        held_from = export_file_date(source)
        if held_from is None:
            continue
        newer = {d: e for d, e in exports.items() if d > held_from}
        orgs = wallet_orgs.get(wallet, set())
        judges = [e for d, e in newer.items() if d not in skip
                  and e.lo < when <= e.hi and (wallet in e.wallets or orgs & e.orgs)]
        if not judges or any(txn_id in e.ids for e in newer.values()):
            continue
        missing.append((txn_id, when, wallet, source))
    return sorted(missing, key=lambda m: (m[1], m[0])), not_checked, future_dated
