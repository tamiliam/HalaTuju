"""TD-157 — the officer sees what a Singapore payslip converts to in ringgit, and the rate.

A Malaysian working in Singapore submits an S$ payslip, and the means-test converts it to ringgit
(`income_engine.amounts._to_myr`, at `sgd_to_myr_rate()`, owner 2026-07-05) — so the household can
read OVER the line while the document still shows the S$ figure. Until now the cockpit never said
so: the officer had to connect a higher income to the "Singapore payslip" genuineness note alone.

``sgd_conversion(doc)`` takes the slip's monthly figure the way the engine does
(`_salary_monthly_amount`) and hands it to the engine's OWN conversion, `amounts._to_myr` — one
home for the Singapore test and the in-review gate (review F3). When the engine declines to convert
(a ringgit slip, or a decided case, which keeps its as-recorded basis — owner: "leave out #75") it
returns the amount unchanged, and there is no note.

⚠ WHAT THE NOTE MEANS: "this slip converts to RM Y at this rate" — NOT "this slip was the figure the
means-test counted". The engine counts only the FIRST slip with an amount per earner
(`earner_monthly_income`); a second Singapore slip for the same earner carries the note too. Showing
it only on the counted slip would need the earner's slip list per document (review F3, declined to
keep the payload query-free); the officer reads the income figure itself on the income panel.

Served ONLY on the officer's document payload (`AdminApplicantDocumentSerializer` below, used by
`serializers_admin.AdminApplicationDetailSerializer.documents`); the student's payload is unchanged.
It lives here, not in `serializers.py` (at its size ceiling) or `serializers_admin.py` (one line of
allowance left). No query: it reads the document's own stored fields, and the application the
document's related manager already attached to it (the same one `income_proof_check` reads).
"""
from rest_framework import serializers

from .serializers import ApplicantDocumentSerializer


def _two_places(x: float) -> str:
    return f'{x:,.2f}'


def sgd_conversion(doc):
    """``{'sgd': 'S$ figure', 'rate': '3.15', 'myr': 'RM figure'}`` (formatted strings, no currency
    symbol) when the income engine converts this salary slip from Singapore dollars; else None."""
    if getattr(doc, 'doc_type', '') != 'salary_slip':
        return None
    from .income_engine import amounts
    from .income_engine.salary_figures import _doc_fields, _salary_monthly_amount
    f = _doc_fields(doc)
    amt = _salary_monthly_amount(f)
    if not amt:
        return None
    myr = amounts._to_myr(amt, f, doc.application)
    if myr is None or myr == amt:
        return None          # the engine did not convert it: a ringgit slip, or a decided case
    return {'sgd': _two_places(amt), 'rate': f'{amounts.sgd_to_myr_rate():g}', 'myr': _two_places(myr)}


def figure_refused(doc):
    """TD-323 (2026-10-03): for a salary slip / EPF, did the income engine READ a figure and then
    refuse it (`salary_figures.slip_figure_refused` / `epf_figure_refused`)? None for every other
    document. The cockpit colours its Amount / Contribution chip from this — served, never
    mirrored. Officer-only (review F2): the student's payload never carries it."""
    dt = getattr(doc, 'doc_type', '')
    if dt not in ('salary_slip', 'epf'):
        return None
    from .income_engine.salary_figures import _doc_fields, epf_figure_refused, slip_figure_refused
    f = _doc_fields(doc)
    return slip_figure_refused(f) if dt == 'salary_slip' else epf_figure_refused(f)


class AdminApplicantDocumentSerializer(ApplicantDocumentSerializer):
    """The officer's document payload: every field the student's has, plus ``sgd_conversion`` and
    ``figure_refused`` (TD-323) and ``is_income_declaration`` (request #90: the income paper is a
    declaration, not a payslip) — all officer-only, which is why they live here. TD-1375: also the stored
    ``request_code`` (a model field, no query), so the cockpit matches a row to its own upload slot
    (`document_replace.slot_overview` serves the same code)."""
    sgd_conversion = serializers.SerializerMethodField()
    figure_refused = serializers.SerializerMethodField()
    is_income_declaration = serializers.SerializerMethodField()
    chip_audience = 'officer'   # chip standard S1: the officer's chips (doc_chips), same keys

    class Meta(ApplicantDocumentSerializer.Meta):
        fields = ApplicantDocumentSerializer.Meta.fields + [
            'sgd_conversion', 'figure_refused', 'is_income_declaration', 'request_code']
        read_only_fields = ApplicantDocumentSerializer.Meta.read_only_fields + ['request_code']

    def get_sgd_conversion(self, obj):
        return sgd_conversion(obj)

    def get_figure_refused(self, obj):
        return figure_refused(obj)

    def get_is_income_declaration(self, obj):
        from .income_paper_words import is_income_declaration
        return is_income_declaration(obj)
