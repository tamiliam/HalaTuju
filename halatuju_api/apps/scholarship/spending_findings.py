"""What one spending import run found: `IngestReport` (moved out of `spending_import.py`, TD-799).

Moved verbatim apart from the TD-799 additions (`unknown_types`, `label_disagreed`,
`missing_from_newer`) and the conflict line, which now names the FIELDS that differ instead of
printing both copies: the copies held a merchant (which can be a person's name) and an amount, and
these lines are the alert email, which promises neither. `spending_import` re-exports the class,
so `si.IngestReport` still works everywhere.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

#: The fields a repeated `txn_id` must agree on for first-copy-wins to be safe. `tx_type` is the
#: DERIVED direction (`spending_types`), never the raw word, so an old and a new export agree.
IDENTITY_FIELDS = ('txn_date', 'wallet_id', 'merchant', 'amount', 'tx_type', 'status')


def _differing_fields(kept, incoming) -> list[str]:
    return [name for name, a, b in zip(IDENTITY_FIELDS, kept, incoming) if a != b]


@dataclass
class IngestReport:
    """What one run found. **Printed in full in report mode and read before `--apply`.**

    ⚠ Every "skip" here is a COUNTED, NAMED finding, never a quiet drop. See the module docstring
    of `spending_import`: the first analysis of this corpus lost 88 rows to a silent skip and
    under-reported the total by RM621 without anything looking wrong.
    """
    files: list = field(default_factory=list)             # (name, parsed, new)
    unreadable_files: list = field(default_factory=list)  # (name, message)
    failed_reads: list = field(default_factory=list)      # names Drive LISTED, read failed (TD-242)
    unknown_headers: set = field(default_factory=set)

    rows_seen: int = 0
    rows_stored: int = 0
    rows_already_stored: int = 0

    repeats_identical: int = 0
    repeats_conflicting: list = field(default_factory=list)   # (txn_id, kept, incoming)

    unparsed_amount: list = field(default_factory=list)       # (file, row_number, raw)
    unparsed_date: list = field(default_factory=list)
    unknown_types: list = field(default_factory=list)         # (file, row_number, printable code)
    #: Rows whose `TX Type` word disagreed with the DuitNow type (DuitNow wins). INFORMATION, not a
    #: finding: every export since ~16 Nov 2026 has it on every row.
    label_disagreed: int = 0
    #: (txn_id, txn_date, wallet, stored source file) — see `spending_coverage`.
    missing_from_newer: list = field(default_factory=list)
    #: (export date, [file names]): a date that judged NOTHING because one of its files could not
    #: be read. A FINDING: the check owed on those dates did not happen.
    coverage_unchecked: list = field(default_factory=list)
    #: (export date, [file names]): a date LATER than today in a file name (a typo'd year), which
    #: judged NOTHING (TD-801). A FINDING: the file name needs correcting.
    coverage_future: list = field(default_factory=list)
    #: DuitNow type -> rows that WOULD BE / WERE stored this run. Codes only, never a name.
    stored_by_type: dict = field(default_factory=dict)

    unknown_wallets: dict = field(default_factory=dict)       # wallet -> row count
    ambiguous_wallets: dict = field(default_factory=dict)     # wallet -> [application ids]
    students_without_wallet: list = field(default_factory=list)

    coverage_from: date | None = None
    coverage_to: date | None = None
    spend_rows: int = 0
    spend_total: Decimal = Decimal('0.00')

    @property
    def needs_attention(self) -> bool:
        """Whether a human must look. **This — and only this — decides whether an email is sent.**

        ⚠ Silence must mean "nothing to report" (owner ruling). A run that found nothing sends
        nothing; a weekly all-clear is a message nobody opens, and the week it matters it gets
        skimmed with the rest.
        """
        return bool(self.unreadable_files or self.failed_reads or self.unknown_headers
                    or self.repeats_conflicting
                    or self.unparsed_amount or self.unparsed_date or self.unknown_types
                    or self.missing_from_newer or self.coverage_unchecked or self.coverage_future
                    or self.unknown_wallets
                    or self.ambiguous_wallets or self.students_without_wallet)

    def lines(self) -> list[str]:
        """Human-readable summary. Names wallets and application ids — never a student's name,
        never a merchant and never a single row's amount."""
        out = [
            f'files read           : {len(self.files)}',
            f'rows seen            : {self.rows_seen}',
            f'rows stored          : {self.rows_stored}',
            f'rows already stored  : {self.rows_already_stored}',
            f'repeats (identical)  : {self.repeats_identical}',
            f'coverage             : {self.coverage_from} -> {self.coverage_to}',
            f'SPEND rows           : {self.spend_rows}',
            f'SPEND total          : RM{self.spend_total}',
            f'TX Type word disagreed with DuitNow type (DuitNow wins): {self.label_disagreed}',
        ]
        out += [f'  stored as {code}: {n}' for code, n in sorted(self.stored_by_type.items())]
        for name, parsed, new in self.files:
            out.append(f'  {name}: parsed {parsed}, new {new}')
        if self.unreadable_files:
            out.append('UNREADABLE FILES (refused whole):')
            out += [f'  {n}: {m}' for n, m in self.unreadable_files]
        if self.failed_reads:
            out.append(f'FILES LISTED BUT NOT READ (nothing stored from them - re-run): '
                       f'{sorted(self.failed_reads)}')
        if self.unknown_headers:
            out.append(f'UNKNOWN COLUMNS (loaded anyway): {sorted(self.unknown_headers)}')
        if self.repeats_conflicting:
            out.append('REPEATED txn_id WITH DIFFERENT VALUES (a correction - resolve by hand):')
            out += [f'  {t}: differs on {_differing_fields(k, i)}'
                    for t, k, i in self.repeats_conflicting]
        if self.unparsed_amount:
            out.append('AMOUNTS THAT WOULD NOT PARSE:')
            out += [f'  {f} row {r}: {v!r}' for f, r, v in self.unparsed_amount]
        if self.unparsed_date:
            out.append('DATES THAT WOULD NOT PARSE:')
            out += [f'  {f} row {r}: {v!r}' for f, r, v in self.unparsed_date]
        if self.unknown_types:
            out.append('UNKNOWN OR BLANK DuitNow TYPE (rows skipped, not guessed - add the '
                       'type to spending_types, then re-run with --reread):')
            out += [f'  {f} row {r}: {c}' for f, r, c in self.unknown_types]
        if self.missing_from_newer:
            out.append('STORED ROWS MISSING FROM A NEWER EXPORT OF THE SAME DATES (check with Vircle):')
            out += [f'  {t} on {d}, wallet {w}, stored from {s}'
                    for t, d, w, s in self.missing_from_newer]
        if self.coverage_unchecked:
            out.append('NOT CHECKED FOR MISSING ROWS (a file of that export date could not be '
                       'read - re-run with --reread once it reads):')
            out += [f'  {d}: {names}' for d, names in self.coverage_unchecked]
        if self.coverage_future:
            out.append('NOT CHECKED FOR MISSING ROWS (future-dated file: the date in the file name '
                       'is later than today - check the file name):')
            out += [f'  {d}: {names}' for d, names in self.coverage_future]
        if self.unknown_wallets:
            out.append('WALLETS MATCHING NO STUDENT (rows skipped):')
            out += [f'  {w}: {n} rows' for w, n in sorted(self.unknown_wallets.items())]
        if self.ambiguous_wallets:
            out.append('WALLETS MATCHING MORE THAN ONE STUDENT (rows skipped):')
            out += [f'  {w}: applications {ids}' for w, ids in sorted(self.ambiguous_wallets.items())]
        if self.students_without_wallet:
            out.append(f'FUNDED STUDENTS WITH NO WALLET RECORDED: '
                       f'{sorted(self.students_without_wallet)}')
        return out
