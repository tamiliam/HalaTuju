/**
 * Admin API client for partner organisations.
 *
 * All endpoints require Supabase auth and return 403 if the user
 * is not a partner admin.
 *
 * ⚠ THIS FILE IS A BARREL AND HOLDS NO CODE (code health H13). Every name below is declared
 * in `src/lib/admin-api/`, one module per domain, and re-exported from here so that **every
 * import of `@/lib/admin-api` anywhere in the app keeps working unchanged** — including the
 * thirty-odd test files that `jest.mock('@/lib/admin-api')`. Nothing was renamed, reworded or
 * reshaped in the split: the bodies were cut by line range from this file's own bytes.
 *
 * WHERE TO ADD A NEW CALL: in the module that owns its domain, then one line here. Do not put
 * code back in this file — the oversize ledger in `code-standards.json` now holds it at the
 * barrel's size, and that ledger only ratchets down.
 *
 * ⚠ `adminFetch`, `adminMutate`, `adminBursaryPost`, `giftQuery`, `API_BASE` and `ApiOptions`
 * stay PRIVATE to the folder (`./admin-api/client`) — they are not re-exported here, because
 * they were not exported before. `admin-api/client.ts` is NOT the same helper as
 * `api/client.ts`: `adminFetch` does not raise `nric-required` and does not carry DRF field
 * errors, and that difference is deliberate.
 */
// The partner organisation's own dashboard, student list and export.
export {
  getPartnerDashboard, DEFAULT_ADMIN_PAGE_SIZE, getPartnerStudents, getPartnerStudent,
  getExportUrl, deleteStudent,
} from './admin-api/partners'
export type {
  DashboardData, StudentListItem, StudentListData, StudentDetailData,
} from './admin-api/partners'

// Staff of an organisation: who they are, inviting them, revoking them.
export {
  getAdmins, deleteAdmin, revokeAdmin, resendAdminInvite, adminSetPassword, inviteAdmin,
  changeAdminRole, changeTeamTable, getTeamCandidates, getStaffList,
} from './admin-api/admins'
export type {
  AdminItem, StaffRow, TeamCandidate, TeamPersonBlock, TeamRemove, TeamTableName, TeamTablePlan,
} from './admin-api/admins'

// Every invitation this organisation has sent, of every kind.
export {
  cancelInvitation, getInvitations, inviteSponsor, inviteSource, resendSourceUser, revokeSourceUser,
} from './admin-api/invitations'
export type {
  InvitationKind, InvitationRow, InvitationsPayload, MentorTabRow, SourceSignIn, SourceUserRow, InvitableSource,
} from './admin-api/invitations'

// An admin's own profile, and a reviewer's own credentials.
export {
  changeOwnPassword, deleteAdminPhoto, getAdminMe, getAdminProfile, getMyActivity, updateAdminMe, uploadAdminPhoto, updateAdminProfile, getReviewerProfile, updateReviewerProfile,
  HIGHEST_POSITIONS,   // request #69
} from './admin-api/profiles'
export type {
  ActivityItem, ActivityPage, ActivitySubject, AdminMe, AdminMeCard, CompletionKey, ProfileCompletion, AdminProfile, ReviewerProfile, LangFluency,
  HighestPosition,
} from './admin-api/profiles'

// Organisation → Mentors (student maintenance S7a).
export {
  addStaffMentor, deleteMentor, getMentorDetail, getMentors, getStaffMentorCandidates, inviteMentor,   // + S7d, T3, T2
  mentorAction,
  setMentorGifts,   // Invitations I4
  patchMentorSwitches,   // S6d
} from './admin-api/mentors'
export type {
  MentorAction, MentorDetail, MentorFluency, MentorRow, MentorScholarRow, MentorStatus, MentorsPayload,
  StaffCandidate, MentorSwitchesBox, MentorSwitchesPlan,
} from './admin-api/mentors'

// A scholar's Mentoring tab (student maintenance S7b).
export {
  assignMentor, endMentoring, getScholarMentoring, handleMentorConcern, logMentoringMeeting,
} from './admin-api/mentoring'
export type {
  AssignableMentor, CurrentMentor, MeetingMode, MentoringMeeting, PastMentor, ScholarMentoring, StaffRef,
} from './admin-api/mentoring'

// Programme -> Announcements (student maintenance S8).
export {
  createAnnouncement, deleteAnnouncement, getAnnouncements, updateAnnouncement, withdrawAnnouncement,
} from './admin-api/announcements'
export type {
  AnnouncementAction, AnnouncementAudience, AnnouncementInput, AnnouncementRow, AnnouncementStatus,
  AnnouncementsPayload,
} from './admin-api/announcements'

// Programme -> Surveys, and the scholar file's Surveys tab (student maintenance S9).
export {
  closeSurvey, createSurvey, deleteSurvey, fetchSurveyCsv, getScholarSurveys, getSurveyResults, getSurveys,
  remindSurvey, updateSurvey,
} from './admin-api/surveys'
export type {
  AnswerValue, QuestionKind, ScholarSurveys, SurveyAction, SurveyAudience, SurveyInput, SurveyLimits,
  SurveyQuestionInput, SurveyQuestionRow, SurveyResults, SurveyRow, SurveyStatus, SurveySummaryItem, SurveyWho,
  SurveysPayload,
} from './admin-api/surveys'

// A mentor's own students (student maintenance S7c).
export { getMyStudent, getMyStudents, logMyMeeting } from './admin-api/mentorDesk'
export type { MyMeeting, MyStudent, MyStudentCard, MyStudentResult, MyStudents } from './admin-api/mentorDesk'

// The referral organisations a student arrives through, and witness assignment.
export { getOrgs, getSources, getSourceNames, updateSource, assignWitness } from './admin-api/sources'
export type { OrgItem, SourceItem, SourcePerson } from './admin-api/sources'

// The partner, reviewer, invitation and sponsor e-mail templates an officer authors.
export {
  getSponsorEmails, updateSponsorEmail, getPartnerEmails, getReviewerEmails, getInvitationEmails,
  getReviewerSystemEmails, updatePartnerEmail, getTeamAdminEmails,
} from './admin-api/emails'
export type {
  PartnerEmailTemplate, PartnerEmailOrg, PartnerEmailsPayload, SponsorEmailTemplate,
  SponsorEmailsPayload, ReviewerSystemEmail,
} from './admin-api/emails'

// Sponsor terms authoring: sections, quiz, validation, publish, import.
export {
  getSponsorTermsList, getSponsorTerms, createSponsorTerms, updateSponsorTermsIntro,
  putSponsorTermsSections, generateSponsorTermsQuiz, validateSponsorTerms, publishSponsorTerms,
  importSponsorTermsDocx, previewSponsorTerms,
} from './admin-api/sponsorTerms'
export type {
  SponsorTermsSection, SponsorQuizPayload, SponsorTermsSummary, SponsorTermsDetail,
  SponsorTermsRule, SponsorTermsValidation, SponsorTermsListPayload,
} from './admin-api/sponsorTerms'

// The cockpit list, the whole detail payload, and assignment.
export {
  getScholarshipApplications, assignApplication, requestMoreInfo, getAssignableAdmins,
  getScholarshipApplication, correctGuardianContact, recordGuardianCall,
} from './admin-api/applications'
export type {
  AdminScholarshipListItem, AdminCompleteness, AdminInterviewSession, AdminSponsorProfile,
  AdminNudge, AdminScholarshipDetail, AdminScholarshipListData, GuardianCallOutcome,
} from './admin-api/applications'
export type { AwardWithdrawalRequest } from './admin-api/awardWithdrawal'
// Reviewer Fix B: the Applications list's "Assigned to" filter, apart from the assign pickers.
export { getAssigneeFilter } from './admin-api/assigneeFilter'
export type { AssigneeFilterLists, AssigneeFilterPast, AssigneeFilterPerson } from './admin-api/assigneeFilter'

// Request #55: an organisation admin's notes for the reviewer (append-only).
export { getReviewerNotes, addReviewerNote, getNewNoteCount } from './admin-api/reviewerNotes'
export type { NewNoteCount, NoteSide, NoteViewer, ReviewerNote, ReviewerNotes } from './admin-api/reviewerNotes'
export { getScholarThanks, reviewScholarThanks } from './admin-api/graduationThanks'
export type { AdminGraduationMessage, GraduationMessageStatus, GraduationReview, ScholarThanks } from './admin-api/graduationThanks'

// Request #75: reject before interview (served door; the call is in decisions, with cancelPendingDecline).
export type { PreInterviewOffer, PreInterviewReason } from './admin-api/preInterview'

// Interview scheduling from the OFFICER's side, and the Check-3 session.
export {
  getInterview, saveInterview, submitInterview, reopenInterview, proposeInterviewSlots,
  getInterviewSlots, suggestInterviewGaps,
} from './admin-api/interviews'
export type { InterviewSlot, InterviewSchedule } from './admin-api/interviews'

// The verdict, its facts and audit, the QC gate, reopening, and the metrics.
export {
  reopenDecision, cancelReopen, recordQcDecision, getVerdictCaseSummary, recordVerdict,
  getVerdictMetrics,
} from './admin-api/verdict'
export type {
  VerdictMetrics, VerdictCaseSummary, AdminAnomaly, AdminAgendaEntry, AdminVerdictItem,
  AdminVerdictFact, AdminLedgerRow, AdminSubmissionReview, AdminFundingEstimate, AdminQuerySla,
  RecordVerdictPayload, RecordVerdictResult,
  PredictionCounts, DoubtRow, ReviewerRow, OverrideSummary,
  AiScore, AiOutcome, MonthScore, FactScore, ScoreBlock, ScoreReason, VersionScore,
  SecondLook, SecondLookFact, QcDecisionPayload,
} from './admin-api/verdict'

// The irreversible ones: reject, decline, hold, accept, reporting date, nudge.
export {
  rejectApplication, orgRejectApplication, nudgeStudent, setReportingDate, cancelPendingDecline,
  holdPendingAward, verifyAcceptApplication, submitDeclineApplication, setMentoringCandidate,
  rejectBeforeInterview,
} from './admin-api/decisions'

// The admin view of an uploaded document, its checks, and the referees.
export { reRunVision, addReferee, deleteReferee } from './admin-api/documents'
export type { AdminApplicantDocument, AdminReferee } from './admin-api/documents'

// TD-921 [H]: allow a document slot more uploads (the slots and the limits are served).
export { getAllowMoreSlots, allowMoreUploads } from './admin-api/uploadGrants'
export type { UploadSlot, UploadGrantLine, AllowMoreSlots, AllowMoreGrant, AllowMoreBody } from './admin-api/uploadGrants'

// Asking the student for more, and what comes back.
export { raiseResolutionItem, actionResolutionItem } from './admin-api/resolution'
export type { AdminResolutionItem } from './admin-api/resolution'

// Post-award: the bursary signatures, award amount, tranches, maintenance, closure.
export {
  adminCountersignBursary, adminWitnessBursary, setAwardAmount, scheduleTranche,
  actOnDisbursement, setMaintenanceSubstate, closeApplication,
  requestAwardWithdrawal, approveAwardWithdrawal, refuseAwardWithdrawal, cancelAwardWithdrawal,
} from './admin-api/lifecycle'
export type {
  MaintenanceSubstate, ClosureReason, AdminDisbursement, DisbursementAction,
} from './admin-api/lifecycle'

// The reviewer roster, their workload, their gifts and their pause.
export {
  setReviewerPaused, setReviewerGifts, listReviewers, getReviewerDetail,
} from './admin-api/reviewers'
export type {
  AdminReviewer, AdminReviewerGift, AdminReviewerReopen, AdminReviewerDetail, ReviewerGiftTag,
} from './admin-api/reviewers'

// The sponsor queue, the review decision, memberships and wallet credits.
export {
  getSponsorDetail, setSponsorMembership, listSponsors, getPendingSponsorCount, reviewSponsor,
  recordSponsorCredit, signSponsorCredit, voidSponsorCredit,
} from './admin-api/sponsors'
export type {
  AdminSponsor, AdminSponsorWallet, AdminSponsorCredit, AdminSponsorStudent, AdminSponsorDetail,
} from './admin-api/sponsors'

// The Requests space: a request, its conversation, its analysis and its files.
export {
  getOrgRequests, getOrgRequest, getOrgRequestCount, createOrgRequest, answerOrgRequest,
  askOrgRequest, commentOrgRequest, recordOrgRequestAnalysis, approveOrgRequestAnalysis,
  withdrawOrgRequestAnalysis, recordOrgRequestHours,
  approveOrgRequest, deferOrgRequest, modifyOrgRequest,
  declineOrgRequest, triageOrgRequest, quoteOrgRequest, requoteOrgRequest, scheduleOrgRequest,
  doneOrgRequest, aiRerunOrgRequest, deleteOrgRequestAttachment, uploadOrgRequestAttachment,
} from './admin-api/requests'
export type {
  OrgRequestComment, OrgRequestAttachment, OrgRequestAnalysis, OrgRequestDetail,
  OrgRequestGroup, OrgRequestTag, OrgRequestListRow, OrgRequestListPage,
} from './admin-api/requests'

// The tenant usage screen, the platform cost ledger and the rate card.
export {
  getBillingUsage, getBillingCosts, setBillingAdjustment, recordBillingCorrection,
  deleteBillingCorrection,
} from './admin-api/billing'
export type {
  BillingServiceRow, BillingModelRow, AiJobRow, BillingOrgBlock, BillingUsagePayload,
  BillingBlockedLine, BillingUnconverted, PlatformCostBlock, BillingChargeLine, BillingCharge,
  BillingCorrection,
  UnbilledRequest, BillingCostsPayload,
} from './admin-api/billing'
// Tenant invoices, receipts, build hours, and the two settings that feed an invoice: who is
// BILLING (platform-wide, Platform -> Billing) and who is BILLED (per organisation, that
// organisation's own settings). They were one call until 2026-10-28.
export {
  getInvoices, issueInvoice, sendInvoice, voidInvoice, recordInvoiceReceipt, fetchBillingPdf,
  declarePayment, confirmPaymentDeclaration, rejectPaymentDeclaration,
  getInvoiceIssuer, saveInvoiceIssuer, getOrgBillingDetails, saveOrgBillingDetails,
  getBillingRates, setBillingRate, recordBuildHours,
} from './admin-api/invoices'
export type {
  InvoiceStatus, InvoiceLineRow, InvoiceReceiptRow, InvoiceRow, InvoiceProblem, InvoiceReadiness,
  InvoicePaymentDeclarationRow, InvoiceCorrectionRow,
  InvoicesPayload, InvoiceIssuerSettings, InvoiceIssuerPayload, TenantBillingDetails,
  BillingRateRow,
} from './admin-api/invoices'

// The read-only course-data health dashboard.
export { getCourseDataStatus, runCourseDataCheck } from './admin-api/courseData'
export type {
  LinkFailure, CourseDataStatusEntry, CourseDataCoverage, CourseDataStatusResponse,
} from './admin-api/courseData'

// The super-admin System health light in the top bar.
export { getSystemHealth } from './admin-api/systemHealth'
export type { HealthRow, HealthRowKey, HealthStatus, SystemHealth } from './admin-api/systemHealth'

// Monthly Vircle payment runs and the funding summary behind them.
export {
  getFundingSummary, getPaymentRuns, createPaymentRun, getPaymentRun, updatePaymentRunItem,
  signPaymentRun, cancelPaymentRun, fetchPaymentRunCsv,
} from './admin-api/payments'
export type {
  PaymentRunSummary, PaymentRunItem, PaymentRunSkipped, PaymentSignature, PaymentRunDetail,
  FundingSummaryRow, FundingSummary,
} from './admin-api/payments'

// The Programme Overview — how is this gift doing, shaped by role.
export {
  getProgrammeOverview, getOverviewLayout, saveOverviewLayout, resetOverviewLayout,
} from './admin-api/overview'
export type {
  OverviewFunnel, OverviewMoney, OverviewAttention, OverviewWeekCount, OverviewMonthCount,
  OverviewMoneyMonth, OverviewStudentWeek, OverviewStudentOverall, OverviewCategory,
  OverviewBand, OverviewMyCase, OverviewQcCase, OverviewPace, OverviewIntake, OverviewLayoutRow,
  OverviewLayout, OverviewLayoutScope, OverviewLayoutSource, OverviewScholarTile, ProgrammeOverview,
} from './admin-api/overview'

// The officer's sponsor-spending screen.
export {
  getSpendingOverview, setSpendingCategory, getMerchantFlag, changeMerchantFlag,
} from './admin-api/spending'
export type {
  SpendingMerchantRow, SpendingStudentRow, SpendingOverview, MerchantFlagLog, MerchantFlagNote,
} from './admin-api/spending'

// Student maintenance S2: the Scholars list, maintenance file and activity log.
export {
  getScholars, getScholarFile, getScholarActivity, addScholarActivity, scholarsQuery,
  getScholarResults, reviewScholarResult, getScholarMoney, getScholarContract,
} from './admin-api/scholars'
export type {
  ScholarStanding, ScholarResult, ScholarGift, ScholarRow, ScholarListRow, ScholarSummary,
  ScholarList, ScholarListQuery, ScholarFile, ActivityKind, ScholarActivity, ScholarActivityPage,
  ActivityActor, ActivityShow,
  ScholarControls, ScholarResultRow, ScholarMoney, ScholarContract, ScholarContractParty,
} from './admin-api/scholars'

// Org-owned versioned bursary contract templates.
export {
  getContractTemplates, createContractTemplate, getContractTemplate, updateContractConfig,
  putContractClauses, putContractSchedule, generateContractQuiz, recordContractVetting,
  getContractValidation, submitContractTemplate, revertContractTemplate, deployContractTemplate,
  getContractQuizPreview, fetchContractPreviewHtml, importContractDocx, fetchContractPreviewPdf,
} from './admin-api/contracts'
export type {
  ContractStatus, ContractQuizPayload, ContractClauseData, ContractScheduleRowData,
  ContractTemplateSummary, ContractTemplateDetail, ContractValidation,
} from './admin-api/contracts'

// What this admin's scope is, and the layered organisation/programme settings.
export {
  getAdminScopes, getProgrammeConfiguration, saveProgrammeConfiguration,
  getOrganisationConfiguration, saveOrganisationConfiguration,
} from './admin-api/orgConfig'
export type {
  AdminScopeOrg, AdminScopeProgramme, AdminScopes, ProgrammeItemState, ProgrammeConfigItem,
  ProgrammeConfigSource, ProgrammeConfigFixedSource, ProgrammeConfiguration, OrganisationConfigSetting,
  OrganisationConfiguration,
} from './admin-api/orgConfig'

// Organisation → Settings → Student communications (student maintenance S4b; every email + switches S6a).
export { getStudentEmails, saveStudentEmail, setStudentEmailSwitch } from './admin-api/studentComms'
export type {
  StudentEmailGroup, StudentEmailKind, StudentEmailLanguage, StudentEmailRow, StudentEmailTemplate,
  StudentEmailsPayload, StudentEmailsSaved,
} from './admin-api/studentComms'

// The organisation's colours: draft, contrast check, publish, revert.
export {
  getOrganisationTheme, saveOrganisationThemeDraft, discardOrganisationThemeDraft,
  publishOrganisationTheme, revertOrganisationTheme,
} from './admin-api/theme'
export type { ThemeCheck, ThemeVersion, OrganisationTheme } from './admin-api/theme'

// Gift programmes, their apply copy, and their intake years.
export {
  getAdminProgrammes, createAdminProgramme, updateAdminProgramme, draftApplyCopy,
  deleteAdminProgramme, getAdminIntakeYears, createAdminIntakeYear, updateAdminIntakeYear,
  finishAdminIntakeYear,
} from './admin-api/programmes'
export type {
  ProgrammeRequirements, AdminApplyCopyBlock, AdminApplyCopy, AdminProgramme, AdminIntakeYear,
} from './admin-api/programmes'
export {
  getIntakeYearCriteria, saveIntakeYearCriteria, getProgrammeCriteria, saveProgrammeCriteria,
} from './admin-api/criteria'
export type { CriteriaPayload } from './admin-api/criteria'

// The source console (source sign-in S3 + S4): a signed-in SOURCE user's own pages, under
// `admin/source/` only — a source screen imports from here and never from the staff modules.
export {
  getSourceProfile, updateSourceProfile, getSourceOverview, getSourceApplications,
  getSourceApplication, getSourceAgreement, witnessAsSource, getSourceScholars, getSourceScholar,
} from './admin-api/sourceConsole'
export type {
  SourceStage, SourceGift, SourceContract, SourceProfile, SourceOverview, SourceApplicationRow,
  SourceApplicationList, SourceApplication, SourceAgreement, SourceScholarRow, SourceScholarList,
  SourceScholar,
} from './admin-api/sourceConsole'
