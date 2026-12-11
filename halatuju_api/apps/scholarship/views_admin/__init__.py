"""
MyNadi admin API for the B40 Assistance Programme (Sprint 6a).

Reuses the existing PartnerAdmin auth (super admin sees all). Routes live under
/api/v1/admin/scholarship/ — covered by the NRIC-gate /admin/ whitelist;
PartnerAdminMixin does the real authorisation.
"""

# ── THE views_admin PACKAGE (code health H11 2026-09-20, H12 2026-09-20) ─────────
# This file holds NO code. Every view, helper and constant that used to live here was
# moved VERBATIM into a domain module beside it, and every module-level name each one
# defines is re-exported below — so `urls.py` is byte-identical, and `from
# apps.scholarship.views_admin import <anything>` still resolves exactly as it did.
#
# ⚠ WHAT IS NO LONGER AN ATTRIBUTE OF THIS MODULE. The old import block at the top of
# this file put `build_verdict`, `refine_sponsor_profile`, `timezone`,
# `send_request_info_email` and some sixty other DEPENDENCIES in this namespace, and a
# `mock.patch('apps.scholarship.views_admin.<dep>')` string addressed them here. Those
# dependencies now live in the module that reads them, so a patch string must name that
# module — `…views_admin.verdict.build_verdict`, not `…views_admin.build_verdict`. H12
# moved all 23 such strings. A patch string that still names this module will raise
# `AttributeError`, which is the failure you want: it cannot silently patch nothing.
#
# H11 moved ten modules (base … sponsor_terms); H12 moved the remaining nineteen domains
# as twenty modules. `base.py` holds `_AdminBase`, the organisation fence, which every
# view in the package still inherits.
from .base import (
    _AdminBase, _MONTH_RE, _org_or_none,
)
from .build_hours import (
    AdminOrgBuildHoursView,
)
from .contracts import (
    _CONTRACT_RULE_LABELS, _ContractsBase, _contract_clause_dict, _contract_schedule_dict,
    _contract_template_detail, _contract_template_summary, _contract_validation_dict,
    _contracts_err, AdminContractClausesView, AdminContractDeployView,
    AdminContractGenerateQuizView, AdminContractImportDocxView, AdminContractPreviewView,
    AdminContractQuizPreviewView, AdminContractRevertView, AdminContractScheduleView,
    AdminContractSubmitView, AdminContractTemplateDetailView, AdminContractTemplateListView,
    AdminContractValidateView, AdminContractVettingView,
)
from .gifts import (
    REQUIREMENT_FIELDS, _apply_copy_terms, _cohort_row, _programme_row, _window_from,
    programme_delete_blocker, programme_lifecycle, programme_student_queryset, round_state,
)
from .gift_programmes import (
    CODE_RE, _ProgrammeScopedBase, AdminApplyCopyDraftView, AdminProgrammeDetailView,
    AdminProgrammeListView,
)
from .intake_years import (
    _requirements_from, AdminIntakeYearDetailView, AdminIntakeYearFinishView,
    AdminIntakeYearListView,
)
from .criteria_tree import AdminIntakeYearCriteriaView, AdminProgrammeCriteriaView
from .invoices import (
    _InvoiceBase, _invoice_money, _invoice_payload, AdminInvoiceActionView, AdminInvoicePdfView,
    AdminInvoiceIssuerView, AdminInvoicesView, AdminOrgBillingDetailsView,
)
from .invoice_declarations import (
    AdminInvoiceDeclarationView,
)
from .invoice_overdue import AdminInvoiceOverdueView
from .payments import (
    _PAYMENTS_READ, _PAYMENTS_WRITE, _PaymentsBase, _payment_item_dict,
    _payment_run_detail, _payment_run_summary, _run_programme, _sig,
    AdminPaymentFundingSummaryView, AdminPaymentRunCancelView, AdminPaymentRunCsvView,
    AdminPaymentRunDetailView, AdminPaymentRunItemView, AdminPaymentRunListView,
    AdminPaymentRunSignView,
)
from .requests import (
    _OrgRequestsBase, _org_request_err, AdminOrgRequestAnswerView, AdminOrgRequestApproveView,
    AdminOrgRequestAskView, AdminOrgRequestCommentView, AdminOrgRequestCountView,
    AdminOrgRequestDeclineView, AdminOrgRequestDeferView, AdminOrgRequestDetailView,
    AdminOrgRequestListView, AdminOrgRequestModifyView,
)
from .requests_delivery import (
    AdminOrgRequestAiRerunView, AdminOrgRequestAnalysisApproveView, AdminOrgRequestAnalysisView,
    AdminOrgRequestAttachmentCreateView, AdminOrgRequestAttachmentDeleteView,
    AdminOrgRequestAttachmentSignUploadView, AdminOrgRequestDoneView, AdminOrgRequestHoursView,
    AdminOrgRequestQuoteView, AdminOrgRequestRequoteView, AdminOrgRequestScheduleView,
    AdminOrgRequestTriageView, AdminOrgRequestWithdrawAnalysisView,
)
from .sponsor_terms import (
    _SponsorTermsBase, _terms_detail_dict, _terms_err, _terms_section_dict, _terms_summary_dict,
    _terms_validation_dict, AdminSponsorTermsDetailView, AdminSponsorTermsGenerateQuizView,
    AdminSponsorTermsImportDocxView, AdminSponsorTermsListView, AdminSponsorTermsPreviewView,
    AdminSponsorTermsPublishView, AdminSponsorTermsSectionsView, AdminSponsorTermsValidateView,
)
from .applications import (
    AdminApplicationDetailView, AdminApplicationListView, AdminApplicationRefereeView,
    AdminCancelDeclineView, AdminHoldAwardView, AdminNudgeStudentView, AdminOrgRejectView,
    AdminRefereeDetailView, AdminRejectView, AdminReportingDateView, AdminVerdictSummaryView,
    AdminVerifyAcceptView,
)
from .billing import (
    AdminBillingCorrectionView, AdminBillingRatesView, AdminBillingUsageView,
    AdminPlatformCostsView,
)
from .credits import (
    _CreditsBase, _credit_dict, AdminWalletCreditCancelView, AdminWalletCreditListCreateView,
    AdminWalletCreditSignView,
)
from .guardian_contact import AdminGuardianCallView, AdminGuardianContactView
from .reviewer_notes import AdminReviewerNotesView, AdminStaffNotificationCountView   # requests #55, #73
from .pre_interview import AdminRejectBeforeInterviewView   # request #75
from .graduation import (
    _BursaryAdminBase, AdminBursaryCountersignView, AdminBursaryWitnessView,
)
from .scholar_thanks import AdminScholarThanksReviewView, AdminScholarThanksView   # THANKS-SCHOLARS
from .interview_slots import (
    _parse_slot_starts, AdminInterviewSlotsView,
)
from .interviews import (
    _NEEDS_INTERVIEW_AMBERS, _RATIONALE_MAX, _VALID_VERDICTS, _interview_agenda, _is_authoring,
    _validate_findings, AdminInterviewReopenView, AdminInterviewSubmitView, AdminInterviewView,
    interview_agenda_full,
)
from .invitations import AdminInvitationCancelView, AdminInvitationsView
from .staff import (AdminStaffPermissionsView, AdminStaffRoleView, AdminTeamCandidatesView,
                    AdminTeamTableView)
from .lifecycle import (
    AdminApplicationWitnessView, AdminAssignableAdminsView, AdminCloseApplicationView,
    AdminDisbursementActionView, AdminDisbursementScheduleView, AdminMaintenanceSubstateView,
    AdminScopeListView,
)
from .org_config import AdminOrganisationConfigurationView, AdminProgrammeConfigurationView
from .student_comms import AdminStudentEmailSwitchView, AdminStudentEmailsView
from .letters import (
    AdminLetterTemplatesView, AdminScholarLetterActionView, AdminScholarLetterPdfView,
    AdminScholarLetterPreviewView, AdminScholarLettersView,
)
from .org_emails import (
    _SponsorEmailsBase, _partner_email_dict, _sponsor_email_dict, AdminPartnerEmailDetailView,
    AdminPartnerEmailsView, AdminSponsorEmailDetailView, AdminSponsorEmailsView, AdminTeamAdminEmailsView,
)
from .overview import AdminOverviewLayoutView, AdminProgrammeOverviewView
from .profiles import (
    AdminFinaliseProfileView, AdminGenerateProfileView, AdminProfileEditView,
    AdminPublishAnonProfileView, AdminPublishProfileView, AdminRunVisionView,
    AdminSuggestGapsView,
)
from .resolution import (
    AdminRequestInfoView, AdminResolutionItemActionView, AdminResolutionItemView,
)
# Common profile S1 (2026-10-31) — the signed-in person's own account, every role and a source.
from .me import (AdminMeActivityView, AdminMePasswordView, AdminMePhotoView, AdminMeView,
                 programmes_of)
from .mentors import (   # S7a; S7d the staff-mentor door
    AdminMentorActionView, AdminMentorView, AdminMentorsView, AdminStaffMentorsView,
)
from .mentor_gifts import AdminMentorGiftsView   # Invitations I4: a mentor's gifts
from .mentor_switches import AdminMentorSwitchesView   # S6d: every mentor's switches
from .mentoring import (   # S7b: the scholar file's Mentoring tab
    AdminScholarMentoringActionView, AdminScholarMentoringSessionsView, AdminScholarMentoringView,
)
from .announcements import (   # S8: Programme -> Announcements
    AdminAnnouncementView, AdminAnnouncementWithdrawView, AdminAnnouncementsView,
)
from .surveys import (   # S9: Programme -> Surveys, and the scholar file's Surveys tab
    AdminScholarSurveysView, AdminSurveyActionView, AdminSurveyCsvView, AdminSurveyResultsView, AdminSurveyView,
    AdminSurveysView,
)
from .award_withdrawal import (   # A1.13b (TD-198): award withdrawal, maker and checker
    AdminWithdrawalApproveView, AdminWithdrawalCancelView, AdminWithdrawalRefuseView, AdminWithdrawalRequestView,
)
from .development import (   # S10: Programme -> Development, a module's Progress, the scholar file's Growth tab
    AdminModuleActionView, AdminModuleCsvView, AdminModuleLessonFileSignView, AdminModuleLessonFileView,
    AdminModuleProgressView, AdminModuleScholarView, AdminModulesView, AdminModuleView, AdminScholarGrowthFileView,
    AdminScholarGrowthReviewView, AdminScholarGrowthView,
)
from .mentor_students import (   # S7c: a mentor's own students
    AdminMentorStudentModuleFileView, AdminMentorStudentSessionsView, AdminMentorStudentView,
    AdminMentorStudentsView,
)
from .my_programmes import AdminMyProgrammesView   # T5c P5: the Programmes landing
from .my_pending import AdminMyPendingView         # T5c P5b: the Overview's pending cards
from .reviewers import (
    _REVIEWER_OPEN_STATUSES, _REVIEWER_PROGRESSED_STATUSES, _REVIEW_FLUENCY, _ReviewersBase,
    _median_days, _reviewer_dict, _reviewer_languages, _reviewer_workloads,
    AdminReviewerDetailView, AdminReviewerListView, AdminReviewerPauseView,
    AdminReviewerProgrammeView, AdminReviewerSystemEmailsView, ReviewerProfileView,
)
from .sources import (
    _SourcesBase, _source_application_counts, _source_dict, AdminSourceDetailView,
    AdminSourceNamesView, AdminSourcesView, HOUSE_ORG_CODE,
)
# Source sign-in S2 (2026-10-30) — inviting a source's person, Resend and Revoke.
from .source_users import AdminSourceUserResendView, AdminSourceUserRevokeView
# Source sign-in S3 (2026-10-30) — the source console, a source user's own read-only API.
from .source_console import (
    _SourceConsoleBase, AdminSourceAgreementView, AdminSourceApplicationDetailView,
    AdminSourceApplicationListView, AdminSourceOverviewView, AdminSourceProfileView,
    AdminSourceScholarDetailView, AdminSourceScholarListView, AdminSourceWitnessView,
)
from .spending import (
    _SpendingBase, _spending_gaps, AdminSpendingCategoryView, AdminSpendingView,
)
from .spending_flags import AdminSpendingFlagView
# Student maintenance Sprint 2 (2026-10-29) — the Scholars list, file and activity log.
from .scholars import (
    AdminScholarActivityView, AdminScholarFileView, AdminScholarListView,
    AdminScholarContractView, AdminScholarMoneyView, AdminScholarResultReviewView, AdminScholarResultsView,
)
from .sponsors import (
    _SponsorScope, _chain_organisations, _sponsor_detail_dict, _sponsor_dict,
    AdminReleaseNricLockView, AdminSponsorListView, AdminSponsorPendingCountView,
    AdminSponsorReviewView,
)
from .sponsorships import (
    _sponsorship_dict, AdminSetAwardAmountView, AdminSponsorDetailView,
    AdminSponsorMembershipView, AdminSponsorshipListView,
)
from .theme import (
    _checks_both_modes, AdminOrganisationThemePublishView, AdminOrganisationThemeRevertView,
    AdminOrganisationThemeView,
)
from .upload_grants import AdminAllowMoreUploadsView
from .verdict import (
    _OFFICER_FACT_VALUES, _OFFICER_OVERALL_VALUES, AdminAssignReviewerView, AdminCancelReopenView,
    AdminQcDecisionView, AdminRecordVerdictView, AdminReopenDecisionView, AdminSubmitDeclineView,
    AdminVerdictMetricsView,
)
