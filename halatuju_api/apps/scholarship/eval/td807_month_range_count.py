"""TD-807 (owner 2026-12-01, pick a): how many LIVE documents read a different month after the fix, as
COUNTS by document type, inside ONE read-only transaction that is always rolled back.

HAND-RUN ONLY, and only on the owner's word. It was written, not run, against the live database. The
unit test (``tests/test_td807_month_range_count.py``) runs it on the TEST database only.

Safety: everything runs inside ``offer_s4_dry_run.read_only_rollback`` (``BEGIN READ ONLY`` on
PostgreSQL, every write refused, Storage / Gemini / the usage meter shut, always rolled back). It reads
``vision_fields`` only. It prints no name, no IC, no id, no date text: only counts per document type.

The old reading is a frozen copy of ``_parse_billing_month`` as it stood before TD-807 (``_old_parse``);
the new one is the engine's own. Per document type (live documents only, superseded rows skipped):
  docs             documents seen
  dated_old        documents with a readable month under the old reading
  changed          documents whose month differs between the old and the new reading
  newer            of ``changed``, the new month is later (expected: nearly all of ``changed``)
  older            of ``changed``, the new month is earlier. Usually 0, but it MAY be above 0: the
                   old scan took the first 20xx anywhere in the text, even inside a digit run such
                   as an account number ('No akaun 20301234 Nov-Dis 2025' read Nov 2030), while a
                   range reads only its own years (Dec 2025)
  tier_changed     the reading that matters moved across a line on ``today``: a bill's currency tier
                   (current / ageing / stale / unknown), a slip's 3-month line, or an EPF last
                   contribution's 3-month unemployment line
  recency_changed  the dedup / promotion recency moved (``freshness._income_doc_recency``, read by
                   ``promotion`` slot quality and ``dedupe_income_proof``). It reads its OWN fields:
                   a bill's ``billing_period`` only (not ``bill_date``), a slip's ``period``, an EPF
                   ``statement_date`` (then its year), so it can move when the columns above do not.
                   It counts documents, not slots: the dedup only re-picks at the next upload in that slot,
                   so the number is an upper bound on kept-document changes

Run (owner's word only):  python manage.py shell -c "from apps.scholarship.eval import td807_month_range_count as m; m.main()"
"""
import collections
import datetime
import re

from apps.scholarship.income_engine.freshness import _INCOME_DOC_CURRENT_MONTHS, _income_doc_recency
from apps.scholarship.income_engine.utilities import (
    _UTILITY_ACCEPT_MONTHS, _UTILITY_CURRENT_MONTHS, _UTILITY_MONTHS, _parse_billing_month,
)

_BILLS = ('water_bill', 'electricity_bill')
_TYPES = ('salary_slip', 'epf') + _BILLS


def _old_parse(period):
    """``_parse_billing_month`` exactly as it stood before TD-807 (frozen here for the comparison)."""
    if not period:
        return None
    t = str(period).lower()
    ym = re.search(r'(20\d{2})', t)
    year = int(ym.group(1)) if ym else None
    month = None
    for name, num in _UTILITY_MONTHS.items():
        if name in t:
            month = num
            break
    if month is None:
        m = re.search(r'\b(\d{1,2})[/\-.](20\d{2})\b', t)
        if m:
            month, year = int(m.group(1)), int(m.group(2))
        else:
            m = re.search(r'\b(20\d{2})[/\-.](\d{1,2})\b', t)
            if m:
                year, month = int(m.group(1)), int(m.group(2))
    if not year or not month or not (1 <= month <= 12):
        return None
    return year, month


def _age(ym, today):
    return None if ym is None else (today.year - ym[0]) * 12 + (today.month - ym[1])


def _bill_tier(ym, today):
    age = _age(ym, today)
    if age is None:
        return 'unknown'
    age = max(0, age)
    return 'current' if age <= _UTILITY_CURRENT_MONTHS else 'ageing' if age <= _UTILITY_ACCEPT_MONTHS else 'stale'


def _readings(doc_type, fields, parse):
    """The month the engine acts on for this document under *parse*, as ``_bill_as_of`` /
    ``freshness`` / ``occupation`` read it."""
    if doc_type in _BILLS:
        for key in ('bill_date', 'billing_period'):
            ym = parse(fields.get(key))
            if ym:
                return ym
        return None
    if doc_type == 'salary_slip':
        return parse(fields.get('period'))
    return parse(fields.get('last_contribution'))


def _recency(doc_type, fields, parse):
    """``freshness._income_doc_recency`` with *parse* in place of the engine's parser: the same fields
    in the same order (pinned equal to the engine's own function with the new parser by the unit test)."""
    if doc_type == 'salary_slip':
        return parse(fields.get('period'))
    if doc_type in _BILLS:
        return parse(fields.get('billing_period'))
    if doc_type == 'epf':
        ym = parse(fields.get('statement_date'))
        if ym:
            return ym
        m = re.search(r'(20\d{2})', str(fields.get('year') or fields.get('statement_date') or ''))
        return (int(m.group(1)), 0) if m else None
    return None


def _tier(doc_type, ym, today):
    if doc_type in _BILLS:
        return _bill_tier(ym, today)
    age = _age(ym, today)
    return None if age is None else age > _INCOME_DOC_CURRENT_MONTHS


def count_changes(documents, today):
    """Counts per document type over *documents* (any iterable of rows with ``doc_type`` and
    ``vision_fields``). Pure; no database access of its own."""
    per_type = collections.defaultdict(collections.Counter)
    for doc in documents:
        dt = getattr(doc, 'doc_type', '')
        vf = getattr(doc, 'vision_fields', None) or {}
        fields = vf.get('fields') if isinstance(vf, dict) else None
        fields = fields if isinstance(fields, dict) else {}
        old, new = _readings(dt, fields, _old_parse), _readings(dt, fields, _parse_billing_month)
        row = per_type[dt]
        row['docs'] += 1
        row['dated_old'] += int(old is not None)
        if old != new:
            row['changed'] += 1
            row['newer'] += int(old is None or (new is not None and new > old))
            row['older'] += int(new is None or (old is not None and new < old))
        row['tier_changed'] += int(_tier(dt, old, today) != _tier(dt, new, today))
        row['recency_changed'] += int(_recency(dt, fields, _old_parse) != _income_doc_recency(doc))
    return {k: dict(v) for k, v in sorted(per_type.items())}


def run_dry(today=None, *, allow_sqlite=False):
    """Every live document of the four types, inside ONE read-only transaction always rolled back."""
    from apps.scholarship.eval.offer_s4_dry_run import read_only_rollback
    from apps.scholarship.models import ApplicantDocument
    today = today or datetime.date.today()
    with read_only_rollback(allow_sqlite=allow_sqlite):
        docs = (ApplicantDocument.objects.filter(doc_type__in=_TYPES, superseded_at__isnull=True)
                .only('doc_type', 'vision_fields').order_by('pk').iterator())
        return count_changes(docs, today)


def render_counts(result):
    keys = ('docs', 'dated_old', 'changed', 'newer', 'older', 'tier_changed', 'recency_changed')
    return '\n'.join(f'{dt:18} ' + '  '.join(f'{k} {row.get(k, 0):5}' for k in keys)
                     for dt, row in result.items()) or 'no documents'


def main():                                   # pragma: no cover - the operator's printer
    print(render_counts(run_dry()))
