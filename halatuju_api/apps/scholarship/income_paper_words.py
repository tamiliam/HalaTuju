"""What the officer's words may say about one income paper (request #90, display only: the Income card note and
the Documents panel): the paper was READ and shows no monthly amount, so "cannot be read" and "Missing" would
both be wrong; or it is a declaration, not a payslip. No band, chip, point, block or gate reads this.
Stored reads only: no storage, no network."""
from __future__ import annotations

#: The raw amount fields of each slot, as the reader stores them (before any figure is judged or refused).
_AMOUNT_FIELDS = {'salary_slip': ('gross_income', 'net_income', 'gross_income_ytd'),
                  'income_support_doc': ('amount',)}
#: What ``amount_read_on`` answers: a paper whose amount counts once it is approved; a statement whose figure is no
#: monthly income (a bank statement, ``income_informal_cap._letter_income``; an EPF statement under the floor or a
#: retiree's no-employer one), so a paper with the amount is needed; or a declaration whose figure was refused, for
#: the note to judge.
PAPER, STATEMENT, REFUSED = 'paper', 'statement', 'refused'
#: The stored verdicts of a paper we cannot say was read.
_NOT_READ = frozenset({'', 'unreadable', 'wrong_doc', 'review_manually'})


def is_income_declaration(doc) -> bool:
    """Is this income document a declaration form / letter? False for every other document type."""
    from .income_declaration import is_declaration
    return getattr(doc, 'doc_type', '') in _AMOUNT_FIELDS and is_declaration(doc)


def _slot_doc(application, member, doc_type):
    """The paper the card scores in this slot (the adapter's own lookup), or None."""
    from .income_engine import _cluster_docs
    return _cluster_docs(application, member, doc_type).first() if doc_type in _AMOUNT_FIELDS else None


def _stored_read(doc) -> tuple:
    """``(verdict, fields)`` as stored; the verdict is None while the paper waits to be read or its read failed."""
    from .read_errors import read_deferred
    vf = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    fields = vf.get('fields') if isinstance(vf.get('fields'), dict) else {}
    if doc.vision_error or vf.get('error') or read_deferred(vf) or not (doc.vision_run_at or fields):
        return None, fields
    return vf.get('student_verdict') or '', fields


def _paper(application, member, doc_type) -> tuple[bool, bool, bool]:
    """``(was_read, shows_amount, is_declaration)`` of the paper in this slot (``_slot_doc``). An amount that was
    printed but refused is an amount. A declaration stored as 'wrong_doc' was still read (its title was); one still
    waiting, or whose read failed, was not."""
    from .vision.judge import _any_field_filled
    doc = _slot_doc(application, member, doc_type)
    if doc is None:
        return False, False, False
    declaration = is_income_declaration(doc)
    verdict, fields = _stored_read(doc)
    if verdict is None:
        return False, False, declaration
    amount = any(str(fields.get(k) or '').strip() for k in _AMOUNT_FIELDS[doc_type])
    read = verdict != 'unreadable' if declaration else verdict not in _NOT_READ and _any_field_filled(fields)
    return read, amount, declaration


def _epf_refused(application, member) -> bool:
    """Was a figure read off this earner's EPF statement, too small to be a wage (``epf_figure_refused``), or was it
    read with no employer for a retired or unable member (``family_earners.pension_epf_skipped``, TD-1174 b)? Either
    way the paper was read well and is no monthly income. Kept out of ``_AMOUNT_FIELDS``: the Documents panel reads
    that and does not change."""
    from .family_earners import pension_epf_skipped
    from .income_engine import _cluster_docs
    from .income_engine.salary_figures import epf_figure_refused
    doc = _cluster_docs(application, member, 'epf').first()
    verdict, fields = _stored_read(doc) if doc is not None else (None, {})
    return verdict is not None and verdict not in _NOT_READ and (
        epf_figure_refused(fields) or pension_epf_skipped(application, member, fields))


def income_paper_words(application, member, doc_type) -> tuple[bool, bool]:
    """``(read_without_amount, is_declaration)``: see ``_paper``."""
    read, amount, declaration = _paper(application, member, doc_type)
    return read and not amount, declaration


def amount_read_on(application, member, doc_type) -> str:
    """``PAPER`` or ``STATEMENT`` when the paper's monthly amount was READ, whether the card counts it or not (no
    signature yet, the approval not read, a bank statement, an EPF figure too small to be a wage): the note must not
    say it cannot be read. '' when there is no amount, or it was refused (net over gross, not clearly a month's): that
    one is still not readable. ``REFUSED`` = the same on a declaration in the payslip slot: when nobody approved it,
    the approval is what is missing, not a clearer copy (``card_notes.income_note``)."""
    from .income_declaration import is_informal
    from .income_engine.salary_figures import _doc_fields, _salary_monthly_amount
    from .income_informal_cap import printed_monthly_amount
    if doc_type == 'epf':
        return STATEMENT if _epf_refused(application, member) else ''
    read, amount, declaration = _paper(application, member, doc_type)
    if not (read and amount):
        return ''
    doc = _slot_doc(application, member, doc_type)
    support = doc_type == 'income_support_doc'
    if not (printed_monthly_amount if support else _salary_monthly_amount)(_doc_fields(doc)):
        return REFUSED if declaration and not support else ''
    return STATEMENT if support and not is_informal(doc) else PAPER


def read_but_no_payslip(application, member, doc_type) -> bool:
    """The paper is on file and was read, and it shows no amount or is a declaration: the Documents panel never
    calls it Missing for want of an amount or a pay month."""
    read, amount, declaration = _paper(application, member, doc_type)
    return read and (declaration or not amount)
