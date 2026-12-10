"""The override-rate roll-up view (`AdminVerdictMetricsView`).

Moved verbatim from `views_admin/verdict.py` (TD-921 P0, moves only); `verdict.py` imports it back, so
`views_admin.verdict.AdminVerdictMetricsView` and the package re-export are unchanged.
"""
from rest_framework.response import Response

from ..models import ScholarshipApplication
from .base import _AdminBase


class AdminVerdictMetricsView(_AdminBase):
    """GET .../verdict-metrics/?cohort=<id> — the override-rate roll-up ("how good is
    the AI"): across applications whose verdict the officer has recorded, how often did
    the human disagree with the AI's assertion, per fact. Read-only aggregate.

    Role gate (TD-153 b, 2026-09-30): its one caller, `AiReliabilityCard`, belongs on the
    Applications page (`/admin/scholarship`, hidden there since 2026-06-13), whose roles are
    super / org_admin / admin / qc / reviewer — so reviewers and QC keep it; partner and finance
    are refused. Since #39 Sprint 3 it reads the Applications page's own permissions (`see_all`
    or `review`; T5b `qc` too, through `_b40_scope`), which the presets give to exactly those five. The card swallows an error silently, so a narrower gate would hide it unseen.
    F4 (owner, 2026-11-23): reviewers see NO AI prediction card, so `review` alone is refused here
    (scope 'all' only: `see_all`, QC's implied one); the Overview section drops `review` the same day."""
    def get(self, request):
        admin = self.get_admin(request)
        if not admin:
            return self._deny()
        if self._b40_scope(admin) != 'all':   # F4: `see_all` (QC's implied one too); never `review` alone
            return self._deny_role()
        from ..prediction_metrics import metrics
        # org-fence: _org_scoped applied below (fences the metrics roll-up).
        qs = self._org_scoped(ScholarshipApplication.objects.all(), admin)   # super global
        cohort = request.query_params.get('cohort')
        if cohort:
            qs = qs.filter(cohort_id=cohort if cohort.isdecimal() and len(cohort) <= 9 else 0)   # not a number / too big = id 0
        # LL1: the counting and the QC / reviewer reads live in `prediction_metrics` (the Overview's
        # `ai_prediction` section calls the same function); `by_reviewer` is the lead tier's only.
        return Response(metrics(qs, admin))
