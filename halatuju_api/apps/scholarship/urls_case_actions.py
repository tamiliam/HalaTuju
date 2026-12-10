"""Case-action routes: the tail of what used to be the main `urlpatterns` in `urls.py` (reviewer assignment
through the QC decision, verdict metrics, the reviewer profile).

Moved verbatim from `urls.py` (TD-921 P0, moves only). Like `urls_surveys.py`, NOT an `include()`: `urls.py`
ADDS this list straight after its own `urlpatterns` and BEFORE `ME_URLS`, so the resolution order is exactly the
old one and every route stays a top-level route of the scholarship urlconf.
"""
from django.urls import path

from .views_admin import (
    AdminApplicationRefereeView,
    AdminAssignReviewerView,
    AdminCancelReopenView,
    AdminFinaliseProfileView,
    AdminGenerateProfileView,
    AdminInterviewReopenView,
    AdminInterviewSlotsView,
    AdminInterviewSubmitView,
    AdminInterviewView,
    AdminProfileEditView,
    AdminPublishAnonProfileView,
    AdminPublishProfileView,
    AdminQcDecisionView,
    AdminRecordVerdictView,
    AdminRefereeDetailView,
    AdminReopenDecisionView,
    AdminRequestInfoView,
    AdminResolutionItemActionView,
    AdminResolutionItemView,
    AdminRunVisionView,
    AdminSubmitDeclineView,
    AdminSuggestGapsView,
    AdminVerdictMetricsView,
    ReviewerProfileView,
)

urlpatterns = [
    # F7: super-only audited reviewer (re)assignment.
    path('admin/scholarship/applications/<int:pk>/assign/', AdminAssignReviewerView.as_view()),
    # Interview scheduling (reviewer proposes times; dark behind INTERVIEW_SCHEDULING_ENABLED)
    path('admin/scholarship/applications/<int:pk>/interview-slots/', AdminInterviewSlotsView.as_view()),
    path('admin/scholarship/applications/<int:pk>/referees/', AdminApplicationRefereeView.as_view()),
    path('admin/scholarship/applications/<int:pk>/referees/<int:ref_id>/', AdminRefereeDetailView.as_view()),
    path('admin/scholarship/applications/<int:pk>/documents/<int:doc_id>/re-run-vision/', AdminRunVisionView.as_view()),
    path('admin/scholarship/applications/<int:pk>/generate-profile/', AdminGenerateProfileView.as_view()),
    path('admin/scholarship/applications/<int:pk>/finalise-profile/', AdminFinaliseProfileView.as_view()),
    path('admin/scholarship/applications/<int:pk>/suggest-gaps/', AdminSuggestGapsView.as_view()),
    path('admin/scholarship/applications/<int:pk>/profile/', AdminProfileEditView.as_view()),
    path('admin/scholarship/applications/<int:pk>/publish/', AdminPublishProfileView.as_view()),
    path('admin/scholarship/applications/<int:pk>/anon-profile/publish/', AdminPublishAnonProfileView.as_view()),
    # Phase C: interview capture + request-more-docs
    path('admin/scholarship/applications/<int:pk>/interview/', AdminInterviewView.as_view()),
    path('admin/scholarship/applications/<int:pk>/interview/submit/', AdminInterviewSubmitView.as_view()),
    path('admin/scholarship/applications/<int:pk>/interview/reopen/', AdminInterviewReopenView.as_view()),
    path('admin/scholarship/applications/<int:pk>/request-info/', AdminRequestInfoView.as_view()),
    # S3: officer-raised resolution tickets + waive/resolve
    path('admin/scholarship/applications/<int:pk>/resolution-items/', AdminResolutionItemView.as_view()),
    path('admin/scholarship/resolution-items/<int:item_id>/<str:action>/', AdminResolutionItemActionView.as_view()),
    # S5: officer records the verification verdict (+ optional finalise) + override metrics
    path('admin/scholarship/applications/<int:pk>/record-verdict/', AdminRecordVerdictView.as_view()),
    # Reverse a recorded decision (super-only): reopen holds the profile from the pool,
    # cancel-reopen restores it with no change.
    path('admin/scholarship/applications/<int:pk>/reopen-decision/', AdminReopenDecisionView.as_view()),
    path('admin/scholarship/applications/<int:pk>/cancel-reopen/', AdminCancelReopenView.as_view()),
    # QC gate on an AWAITING-QC ('interviewed') case: accept → recommended, or reopen → back to reviewer.
    path('admin/scholarship/applications/<int:pk>/submit-decline/', AdminSubmitDeclineView.as_view()),
    path('admin/scholarship/applications/<int:pk>/qc-decision/', AdminQcDecisionView.as_view()),
    path('admin/scholarship/verdict-metrics/', AdminVerdictMetricsView.as_view()),
    # F6: a reviewer's own credentials + contact profile (self-scoped, reviewer/super).
    path('admin/reviewer-profile/', ReviewerProfileView.as_view()),
]
