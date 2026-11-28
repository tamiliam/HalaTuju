"""Read ONE Vircle export sheet in full, or not at all (TD-799; moved out of `sheets.py`).

`sheets.read_spending_report` is the name every caller and test uses; it hands straight to
`read_whole_sheet` here, which keeps the same contract: rows, `[]` for an EMPTY sheet, None for a
FAILED read. Never raises.

⚠⚠ THE SIZE COMES FROM THE SHEET, NEVER FROM A SHORT PAGE. The Sheets API trims the empty rows at
the end of EACH REQUESTED RANGE, so a page that comes back short proves nothing about the rows
after it. The first paged read stopped at the first short page, and a blank row on a page edge
ended it early: every row after it was lost in silence and the read still counted as complete
(review round 1 proved it with a probe). So the read asks the sheet for its GRID size first and
pages up to that, putting back the blank rows each page trimmed so every row keeps its number.

The size and the pages name the SAME tab: the first visible one, which is the tab an unqualified
range reads. A failed size lookup, a failed page, a page longer than asked, or a sheet bigger than
`MAX_ROWS` is a FAILED read. A partial read is never returned as complete.
"""
from __future__ import annotations

import logging

from apps.scholarship import google_dwd, sheets

logger = logging.getLogger(__name__)

#: Rows per values request. The old single read was `A1:Z5000`; a full export is 5,237 rows.
PAGE_ROWS = 5000
#: A grid bigger than this is refused (a FAILED read), never read in part.
MAX_ROWS = 100_000

#: The `spreadsheets.get` field mask, in the documented form: "multiple different fields are
#: comma-separated and subfields are dot-separated ... multiple subfields from the same type can
#: be listed within parentheses", e.g. `sheets.properties(sheetId,title,sheetType,gridProperties)`
#: (Google, Sheets API v4, "Use field masks", developers.google.com/workspace/sheets/api/guides/
#: field-masks). Whole `gridProperties` (rowCount and columnCount), no dot inside the brackets.
_FIELDS = 'sheets.properties(title,hidden,gridProperties)'


def _tab_from_meta(meta):
    """`(title, rowCount)` of the first VISIBLE tab in a `spreadsheets.get` answer, or None."""
    if not isinstance(meta, dict):
        return None
    for tab in meta.get('sheets') or []:
        props = tab.get('properties') if isinstance(tab, dict) else None
        if not isinstance(props, dict):
            return None
        if props.get('hidden'):
            continue
        title = props.get('title')
        rows = (props.get('gridProperties') or {}).get('rowCount')
        if isinstance(title, str) and title and isinstance(rows, int) and rows > 0:
            return title, rows
        return None              # the first visible tab is malformed: never guess a size
    return None


def first_visible_tab(spreadsheet_id):
    """`(title, grid row count)` of the tab an export is read from, or None = could not tell."""
    if not (sheets.sheets_enabled() and spreadsheet_id):
        return None
    try:
        from googleapiclient.discovery import build
        creds = google_dwd.dwd_credentials([sheets._SHEETS_SCOPE])
        if creds is None:
            return None
        svc = build('sheets', 'v4', credentials=creds, cache_discovery=False)
        meta = svc.spreadsheets().get(spreadsheetId=spreadsheet_id, fields=_FIELDS).execute()
    except Exception:
        logger.warning('Spending: size lookup failed for %r', spreadsheet_id, exc_info=True)
        return None
    return _tab_from_meta(meta)


def _quoted(title) -> str:
    return "'" + title.replace("'", "''") + "'"


def read_whole_sheet(file_id):
    """Every row of the export's first visible tab; `[]` = EMPTY; None = the read FAILED."""
    tab = first_visible_tab(file_id)
    if tab is None:
        return None
    title, total = tab
    if total > MAX_ROWS:
        logger.warning('Spending: %r has %d grid rows, over %d; refused', file_id, total, MAX_ROWS)
        return None
    values = []
    for top in range(1, total + 1, PAGE_ROWS):
        bottom = min(top + PAGE_ROWS - 1, total)
        asked = bottom - top + 1
        got = sheets._sheet_values_or_none(file_id, f'{_quoted(title)}!A{top}:Z{bottom}')
        if got is None or len(got) > asked:
            return None
        # ⚠ Put back the trailing blanks THIS page trimmed, so the next page's rows keep their
        # real row numbers (an unparsed-amount finding names a row a person will look for).
        values += got + [[] for _ in range(asked - len(got))]
    while values and not values[-1]:
        values.pop()             # the sheet's own trailing blanks: what one big read returns
    return values
