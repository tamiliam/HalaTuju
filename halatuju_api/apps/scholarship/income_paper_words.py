"""What the officer's words may say about one income paper (request #90, display only: the Income card note and
the Documents panel): the paper was READ and shows no monthly amount, so "cannot be read" and "Missing" would
both be wrong; or it is a declaration, not a payslip. No band, chip, point, block or gate reads this.
Stored reads only: no storage, no network."""
from __future__ import annotations

#: The raw amount fields of each slot, as the reader stores them (before any figure is judged or refused).
_AMOUNT_FIELDS = {'salary_slip': ('gross_income', 'net_income', 'gross_income_ytd'),
                  'income_support_doc': ('amount',)}
#: The stored verdicts of a paper we cannot say was read.
_NOT_READ = frozenset({'', 'unreadable', 'wrong_doc', 'review_manually'})


def is_income_declaration(doc) -> bool:
    """Is this income document a declaration form / letter? False for every other document type."""
    from .income_declaration import is_declaration
    return getattr(doc, 'doc_type', '') in _AMOUNT_FIELDS and is_declaration(doc)


def _paper(application, member, doc_type) -> tuple[bool, bool, bool]:
    """``(was_read, shows_amount, is_declaration)`` of the paper the card scores in this slot (the adapter's own
    lookup). An amount that was printed but refused is an amount. A declaration stored as 'wrong_doc' was still
    read (its title was); one still waiting, or whose read failed, was not."""
    from .income_engine import _cluster_docs
    from .read_errors import read_deferred
    from .vision.judge import _any_field_filled
    doc = _cluster_docs(application, member, doc_type).first() if doc_type in _AMOUNT_FIELDS else None
    if doc is None:
        return False, False, False
    declaration = is_income_declaration(doc)
    vf = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    fields = vf.get('fields') if isinstance(vf.get('fields'), dict) else {}
    if doc.vision_error or vf.get('error') or read_deferred(vf) or not (doc.vision_run_at or fields):
        return False, False, declaration
    amount = any(str(fields.get(k) or '').strip() for k in _AMOUNT_FIELDS[doc_type])
    verdict = vf.get('student_verdict') or ''
    read = verdict != 'unreadable' if declaration else verdict not in _NOT_READ and _any_field_filled(fields)
    return read, amount, declaration


def income_paper_words(application, member, doc_type) -> tuple[bool, bool]:
    """``(read_without_amount, is_declaration)``: see ``_paper``."""
    read, amount, declaration = _paper(application, member, doc_type)
    return read and not amount, declaration


def read_but_no_payslip(application, member, doc_type) -> bool:
    """The paper is on file and was read, and it shows no amount or is a declaration: the Documents panel never
    calls it Missing for want of an amount or a pay month."""
    read, amount, declaration = _paper(application, member, doc_type)
    return read and (declaration or not amount)
