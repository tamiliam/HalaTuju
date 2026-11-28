"""The Drive adapter for the spending import (moved out of `spending_import.py`, TD-799).

`spending_import.drive_sources` is the name every caller uses; it hands straight to
`drive_sources` here. Moved because the TD-799 review fix (reading same-date siblings for the
missing-row check) would have taken `spending_import.py` past its line allowance.
"""
from __future__ import annotations

from . import sheets
from .spending_coverage import export_file_date
from .spending_import import UnreadableReport, files_needing_read, rows_from_values

_FAILED, _EMPTY, _UNREADABLE, _OK = 'failed', 'empty', 'unreadable', 'ok'


def _read_report(file_id, name):
    """`(status, payload)`: `(_OK, (rows, unknown))`, `(_UNREADABLE, message)`, or no payload."""
    values = sheets.read_spending_report(file_id)
    if values is None:
        return _FAILED, None
    if not values:
        return _EMPTY, None
    try:
        return _OK, rows_from_values(values[0], values[1:], name)
    except UnreadableReport as exc:
        return _UNREADABLE, str(exc)


def drive_sources(folder_path, *, reread=False, evidence=None):
    """Every spending report in `folder_path` that needs reading, parsed → `ingest` input.

    Returns `(sources, unreadable, failed_reads)`: the first two in the command's own shape, so the
    Drive path and the local `--file` path hand `ingest` exactly the same thing; the third names
    every listed file whose READ failed (TD-242). **No parsing rule lives here** — this is an
    adapter, and `rows_from_values` remains the one parser.

    ⚠⚠ **`reread=True` IGNORES "new or changed" AND READS EVERY FILE.** It exists for one
    situation and it is not hypothetical: **the parser was wrong, so rows were dropped from files
    we have already marked as read.** The `Sept` date bug (2026-09-12) lost every September
    transaction, and fixing the parser alone would not have recovered a single one — the file was
    imported this morning, so `files_needing_read` would skip it until somebody edited it.

    ⚠ **IT IS SAFE BECAUSE `ingest` DEDUPS ON `txn_id`**, not because of anything here. Re-reading
    a file already stored adds nothing and reports `rows already stored`. It is expensive, not
    dangerous — which is exactly why it is a deliberate flag and never the default.

    `evidence` (a `spending_coverage.Evidence`, optional): when given, it is filled with the
    same-date siblings of every export this run read, for the missing-row check — see
    `_complete_export_dates`. Nothing in it is ever ingested.
    """
    listing = sheets.spending_reports_in(folder_path)
    sources, unreadable, failed_reads = [], [], []
    wanted = listing if reread else files_needing_read(listing)
    for file_id, name, _modified in wanted:
        status, payload = _read_report(file_id, name)
        if status == _FAILED:
            # ⚠⚠ TD-242: a FAILED read of a file Drive just listed. On 2026-09-11 this was
            # skipped like an empty sheet and the run said APPLIED, 63 payments short. It is a
            # named finding now, so `needs_attention` is true and the alert email fires.
            failed_reads.append(name)
        elif status == _UNREADABLE:
            unreadable.append((name, payload))
        elif status == _OK:
            sources.append((name, *payload))
        # An EMPTY sheet (no cells at all): nothing to parse and nothing to report as a fault —
        # the read worked and found nothing, which is not a file we lost.
    if evidence is not None:
        _complete_export_dates(listing, sources, unreadable, failed_reads, evidence)
    return sources, unreadable, failed_reads


def _complete_export_dates(listing, sources, unreadable, failed_reads, evidence):
    """Read, for ids only, every listed file sharing a date with an export this run read.

    ⚠ The halves of one split export can arrive on different nights, and the nightly run reads
    only new files; judged alone, each half names the other half's rows as missing. A sibling that
    cannot be read (now, or in this run) marks its date "not checked" — never judged on half.
    """
    dates = {export_file_date(name) for name, _rows, _unknown in sources} - {None}
    in_run = {name for name, _rows, _unknown in sources}
    lost = set(failed_reads) | {name for name, _message in unreadable}
    for file_id, name, _modified in listing:
        when = export_file_date(name)
        if when not in dates or name in in_run:
            continue
        status, payload = (_FAILED, None) if name in lost else _read_report(file_id, name)
        if status == _OK:
            evidence.siblings.append((name, payload[0]))
        elif status != _EMPTY:
            evidence.unchecked.setdefault(when, []).append(name)
