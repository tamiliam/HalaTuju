'use client'

/**
 * THE OFFICER COCKPIT — the screen itself: the case it loads and the layout that arranges the panels.
 *
 * ⚠ THE PANELS MOVED TO `./view/` AT CODE HEALTH H14, AND NOTHING ELSE HAPPENED TO THEM. This
 * file was 3,599 lines; thirteen panel modules and one shared-furniture module now sit beside
 * it, and every moved line is byte-identical to the line it was. The FILE stayed at its own
 * path deliberately (H13's rule): `./page.tsx`, `@/sandbox/surfaces` and `@/test/renderCockpit`
 * still import `AdminScholarshipDetailView` from here, unchanged.
 *
 * ⚠ AUDIT A3.3 THEN MOVED THE STATE AND THE HANDLERS OUT TOO, by concern, with no change to them:
 * `view/useVerdict` (the decision, QC and the org reject), `view/useInterview`,
 * `view/useRequests` (queries, document requests, referees, vision), `view/usePostAward`
 * (witness, bursary, disbursement, closure) and `view/useCaseActions` (remind, cool-off, assign,
 * reporting date); what the page works out from the case is `view/deriveCockpit`. They share one
 * `CockpitCtx`. What stays here is the case itself, its load, and the layout.
 *
 * ⚠ THE DECISION / RECOMMENDATION PANEL DID NOT MOVE, AND THAT IS A RULING, NOT AN OVERSIGHT.
 * It reads thirty-five names out of this component and writes through nine handlers; the
 * roadmap's Phase 4 says untangling it is DESIGN work, not a move, so it is still drawn inline
 * below. Do not lift it out without that design.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type Dispatch, type SetStateAction } from 'react'
import type { AssignCandidate } from '@/lib/assignOptions'
import { useLatest } from '@/lib/useLatest'
import { useParams } from 'next/navigation'
import { useAdminAuth } from '@/lib/admin-auth-context'
import { useT } from '@/lib/i18n'
import { effectiveRole } from '@/lib/navigation'
import { holdsDoor, mayOpen } from '@/lib/pageGuard'
import { usePinProgramme } from '@/lib/programmeScopeCore'
import { LazyInterviewScheduleCard } from './view/LazyInterviewSchedule'   // first-load budget, 25 Nov
import RecordState from '@/components/admin/RecordState'
import {
  getScholarshipApplication,
  getVerdictCaseSummary,
  type VerdictCaseSummary,
  getAssignableAdmins,
  type AdminScholarshipDetail,
  type AdminSponsorProfile,
} from '@/lib/admin-api'
import { PRE_INTERVIEW_CATEGORY } from '@/lib/applicationStatus'
import { nudgeButton } from '@/lib/blockers'
import { showsNotesCard, showsNotesCardIfAny, showsDocumentsAndPredictionBoxes } from '@/lib/cockpitStages'
import type { ViewerDoc } from '@/components/DocViewer'
import { LazyDocViewer } from './view/LazyDocViewer'

import { GroupLabel } from './view/shared'
import { HeaderBanners } from './view/HeaderBanners'
import { CaseHeader } from './view/CaseHeader'
import { ApplicantCards, householdFigures } from './view/ApplicantCards'
import { VerificationVerdict } from './view/VerificationVerdict'
import { GeneratedProfile, StudentOwnWords } from './view/GeneratedProfile'
import { OutstandingPanel } from './view/OutstandingPanel'
import { RefereesPanel, InterviewStage } from './view/InterviewPanels'
import { DocumentsDrawer } from './view/DocumentsDrawer'
import { RateAndEstimate } from './view/RateAndEstimate'
import { BlockersPanel } from './view/BlockersPanel'
import { LazyQcPanel, qcShows } from './view/LazyQcPanel'   // chip S3 bundle trim
import { LazyReverifyIcCard } from './view/LazyReverifyIcCard'   // TD-378, bundle trim
import { needsIcReverify } from './view/needsIcReverify'   // TD-882
import { LazyOrgRejectPanel, orgRejectShows } from './view/LazyOrgRejectPanel'   // first-load trim, 14 Dec
import { AssignAndWitness } from './view/AssignAndWitness'
import { LazyPreInterviewOption, LazyPreInterviewRecord } from './view/LazyPreInterview'   // request #75
import { ReviewerNotesCard } from './view/ReviewerNotesCard'
import { LazyPostAwardPanels, postAwardShows } from './view/LazyPostAwardPanels'   // first-load budget, 4 Dec
import { LazyWithdrawAwardCard } from './view/LazyWithdrawAwardCard'
import { withdrawCardShows } from './view/withdrawCardShows'   // TD-686: the one show rule
import { DecisionCard } from './view/DecisionCard'
import { DecisionBar, decisionBarShows } from './view/DecisionBar'
import { ConfirmSheet } from './view/ConfirmSheet'
import { deriveCockpit } from './view/deriveCockpit'
import { askCopy, useCaseActions } from './view/useCaseActions'
import { useInterview } from './view/useInterview'
import { usePostAward } from './view/usePostAward'
import { useRequests } from './view/useRequests'
import { useVerdict } from './view/useVerdict'
import type { CockpitCtx } from './view/cockpitCtx'

/**
 * ⚠ `applicationId` EXISTS SO THE SANDBOX CAN MOUNT THIS PAGE (Layer 1 F7c), and it is the only
 * concession made for it. The route supplies the id in production and always wins; the sandbox
 * lives at `/sandbox/[surface]`, where `useParams()` has no `id` at all and `Number(undefined)` is
 * NaN. The alternative was stubbing `useParams` — mocking the framework, which would mean the
 * sandbox exercised a different code path from production and could no longer prove anything.
 *
 * That is the sandbox's own rule applied: fix the component so it can be MOUNTED rather than
 * re-implementing it, and keep the concession to the one thing the route cannot provide.
 *
 * ⚠ AND IT IS A NAMED EXPORT WITH A THIN DEFAULT WRAPPER, which `next build` insisted on and no
 * other gate would have. Next type-checks a page's default export against its own `PageProps` and
 * rejects BOTH a defaulted parameter (`= {}` makes the type `… | undefined`) and any extra prop at
 * all (`OmitWithTag<…, keyof PageProps>` must be empty). So the id cannot ride on the page — the
 * component takes it, and the route hands it nothing. **The body below is untouched: this is a
 * rename plus a four-line wrapper at the end of the file, not the section extraction F5 declined.**
 * All three of `tsc --noEmit`, `jest` and `next lint` were green while this was still broken.
 */
export function AdminScholarshipDetailView({ applicationId }: { applicationId?: number }) {
  const params = useParams()
  const id = applicationId ?? Number(params?.id)
  // ⚠ ONE MOUNT PER CASE (#75 re-check 4, TD-216; wording corrected in re-check 5). In production a
  // new `[id]` already remounts this page: Next 15's layout-router keys each segment by
  // `createRouterCacheKey`, and prev/next (arrows and arrow keys) navigate to `/admin/scholarship/<id>`.
  // The `applicationId` prop (the tests, the sandbox) changes `id` in place, and there every form,
  // message and choice below carried to the next student (a half-made reject sent for case 8 with case
  // 7's reason). Keyed on the id, the case's tree starts fresh on every path, shows its loading state
  // until its own record arrives, and a reply for the case before lands on an unmounted tree: defence
  // in depth for the prop path and any future in-place navigation. The two viewing preferences live
  // out here, so an in-place change keeps them; a production route change resets them, as it always has.
  const [genLang, setGenLang] = useState('en')
  // Consolidation: the student's own words (note/story/funding) are collapsed by
  // default under the Sponsor profile — the reviewer checks the AI draft first.
  const [showOwnWords, setShowOwnWords] = useState(true)
  const prefs = { genLang, setGenLang, showOwnWords, setShowOwnWords }
  return <CaseCockpit key={id} id={id} prefs={prefs} />
}

type SetPref<T> = Dispatch<SetStateAction<T>>
function CaseCockpit({ id, prefs }: { id: number; prefs: {
  genLang: string; setGenLang: SetPref<string>; showOwnWords: boolean; setShowOwnWords: SetPref<boolean>
} }) {
  const { genLang, setGenLang, showOwnWords, setShowOwnWords } = prefs
  const { token, role } = useAdminAuth()
  const { t } = useT()
  const isSuper = effectiveRole(role) === 'super'
  // Assignment (F7): the server's door `assign` (`students.edit`, M3c list W) — an org admin's own reviewers.
  const canAssign = holdsDoor(role, 'assign')
  // The Witness card: the Applications page's own Change (owner, 12 Dec 2026, P1 / TD-967) — the server's
  // door `students_write` (`students.edit`), read from the served `page_keys`. It asked Sources Change
  // (`sources.edit`) before. TD-623: no role fallback.
  const canSetWitness = holdsDoor(role, 'students_write')
  const [app, setRawApp] = useState<AdminScholarshipDetail | null>(null)
  // ⚠ #75 re-check 3 (TD-216 class): where `id` changes in place (the prop path; production remounts on a
  // new `[id]`, see above), a request sent for the case before could land after the next one loaded.
  // Every write of `app` goes through this setter, which drops a payload for any case but the live one
  // (`liveId` is read when the update lands). Defence in depth: within one keyed mount it always passes.
  // Re-check 4 (L1): the page's own ref, set after commit, so no render that is thrown away moves it.
  const liveId = useRef(id)
  useLayoutEffect(() => { liveId.current = id }, [id])
  const isLive = useCallback((d: { id: number }) => d.id === liveId.current, [liveId])
  const setApp: CockpitCtx['setApp'] = useCallback((next) => setRawApp((prev) => {
    const d = typeof next === 'function' ? next(prev) : next
    return d && !isLive(d) ? prev : d
  }), [isLive])
  // ⚠ The crumb names THIS case's gift, from the payload — `app.programme` (the gift), never
  // `chosen_programme` (the course). A fresh tab opened from a run pins it too (2026-09-28).
  usePinProgramme(app?.programme)
  // Execute (verify/verdict/interview/etc.): SERVED, never derived here — `can_write` is the server's one
  // rule (`views_admin.base.may_write_case`, POST-AWARD-CUT: an open case is super, `qc` org-wide or the
  // assignee; past the award super or a `scholars` holder; ended before it super or a `students.approve`
  // holder). A write reply that omits it keeps the last value served; so do `can_cancel_decline` and
  // `can_tranche` (the tranche steps). Sprint S1 (TD-664 a-c), served beside them: `can_qc` (the QC door's key,
  // `may_qc`; the backend separation guard still answers `qc_refusal`), `can_close_pre_award` (the close door's
  // pre-award test) and `case_stage` (the decision bar shows only on an open case: the verdict door answers
  // `case_closed` otherwise). drift-test: halatuju-web/src/lib/__tests__/appMirrorDrift.test.ts
  const served = useRef({ write: false, cancelDecline: false, tranche: false, qc: false, closePreAward: false, canReopen: false, grantUploads: false, caseOpen: false })
  if (typeof app?.can_write === 'boolean') served.current = { write: app.can_write, cancelDecline: app.can_cancel_decline === true, tranche: app.can_tranche === true, qc: app.can_qc === true, closePreAward: app.can_close_pre_award === true, canReopen: app.can_reopen_decision === true, grantUploads: app.can_grant_uploads === true, caseOpen: app.case_stage === 'open' }
  const canWrite = served.current.write, canTranche = served.current.tranche, canQc = served.current.qc
  const [caseSummary, setCaseSummary] = useState<VerdictCaseSummary | null>(null)
  const [profile, setProfile] = useState<AdminSponsorProfile | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [viewerDoc, setViewerDoc] = useState<ViewerDoc | null>(null)   // in-cockpit doc viewer
  const [admins, setAdmins] = useState<AssignCandidate[]>([])
  // #75 re-check: the reject-before-interview refusal lives HERE, so it survives the reload that a
  // stale refusal triggers even when that reload takes the door (and its component) away. It is
  // kept WITH its case, so it never follows to another one even where `id` changes in place (the prop
  // path; defence in depth, as the key above already starts each case afresh).
  const [preInterviewRefusal, setPreInterviewRefusal] = useState<{ appId: number; text: string } | null>(null)
  const preInterviewErr = app && preInterviewRefusal?.appId === app.id ? preInterviewRefusal.text : ''
  const setPreInterviewErr = (text: string) => setPreInterviewRefusal(text && app ? { appId: app.id, text } : null)
  // #75 re-check 3 (L-a): the page's refusal takes focus only on the reload its own refusal asked for
  // (`onStale`), for that one commit; any other reload, and a success, clears the words.
  const focusRefusal = useRef(false)
  useEffect(() => { focusRefusal.current = false })
  const focusOnArrival = useCallback((el: HTMLElement | null) => {
    if (el && focusRefusal.current) { focusRefusal.current = false; el.focus() }
  }, [])
  const reload = async (afterRefusal: boolean) => {
    if (!token) return
    const d = await getScholarshipApplication(liveId.current, { token })
    if (!isLive(d)) return   // re-check 4 (L2): a dropped payload leaves the refusal as it was
    focusRefusal.current = afterRefusal
    // A stale refusal (has_reviewer, bad_status) reloads the ONE box too, so no unsaved taps sit beside
    // a recommendation that is already in (fix round, 23 Nov).
    if (afterRefusal) loadVerdictState(d); else setPreInterviewRefusal(null)
    setApp(d)
  }
  const refreshApp = () => reload(false)
  // The hooks' handlers keep the ctx of the render they were made in, so these drop what a request
  // for an earlier case brings back (busy is never guarded: it must always clear).
  const forThisCase = <A,>(set: (a: A) => void) => (a: A) => { if (id === liveId.current) set(a) }
  const ctx: CockpitCtx = {
    id, token, t, app, setApp, isLive, setProfile: forThisCase(setProfile), setBusy,
    setError: forThisCase(setError), refreshApp,
  }
  const verdict = useVerdict(ctx, genLang)
  const interview = useInterview(ctx)
  const requests = useRequests(ctx)
  // The witness door also asks the case's own write scope (P1 fix round 1): the served `can_write`, never derived.
  const postAward = usePostAward(ctx, canSetWitness && canWrite)
  const { officerVerdict, loadVerdictState } = verdict
  // A reply that may change the assessment (a reject before interview, a Cancel decline, an IC
  // re-check): put it on the page AND reload the ONE assessment box from it (owner 23 Nov). The
  // reject's refusal needs no clearing here: the panel clears it (`setErr('')`) before it sends.
  const showReply = (a: AdminScholarshipDetail) => { setApp(a); loadVerdictState(a) }
  const actions = useCaseActions(ctx, admins, showReply)
  const { findings, loadInterviewState } = interview
  // The load below needs the CURRENT hooks' handlers, `t` and token, but must fire on "signed in" / `id`
  // alone: the hook objects are new every render, so listing them would re-read the case on every keystroke.
  // TD-1073: the token itself is read from the box, NOT listed. A sign-in renewal (about hourly) hands
  // over a new token string; listing it re-ran this load, which clears and refills the boxes and wiped
  // whatever the officer had typed and not yet saved.
  const live = useLatest({ interview, loadInterviewState, loadVerdictState, postAward, t, token })
  const hasToken = !!token
  // TD-1073: a DIFFERENT staff account signing in from another tab must reload the case (the first
  // account's case and edit rights would otherwise stay). The id is the last KNOWN one: `role` is null
  // for a moment at start and when a renewal's role check fails, and that must not count as a change.
  const lastUserId = useRef<number | null>(null)
  if (role?.admin_id != null) lastUserId.current = role.admin_id
  const userId = lastUserId.current

  useEffect(() => {
    if (!hasToken || !id) return
    const { interview, loadInterviewState, loadVerdictState, postAward, t, token } = live.current
    if (!token) return
    // ⚠ CLEAR THE INTERVIEW BOXES BEFORE FETCHING THE NEXT STUDENT (TD-216). The prev/next arrows
    // move between applicants WITHOUT remounting this page, so without this the previous student's
    // typed findings stay in state until their replacement arrives — and a save in that window
    // writes one student's interview onto another's record. The load below refills them.
    interview.setFindings({})
    interview.setRubric({})
    interview.setNote('')
    setPreInterviewRefusal(null)
    setError('')
    getScholarshipApplication(id, { token })
      .then((d) => {
        if (id !== liveId.current) return   // a later prev/next superseded this load
        setApp(d)
        setProfile(d.sponsor_profile)
        loadInterviewState(d)
        loadVerdictState(d)
        // TD-144: seed the bursary panel from the real loaded agreement so the four-party
        // ticks are accurate on first paint (the action responses refresh it after a sign).
        postAward.setBursary(d.bursary_agreement ?? null)
      })
      .catch(() => { if (id === liveId.current) setError(t('admin.scholarship.loadFailed')) })
    // Check-2 case summary — fetched lazily (in parallel), server-cached; dark-flag aware.
    getVerdictCaseSummary(id, { token })
      .then((s) => { if (id === liveId.current) setCaseSummary(s) }).catch(() => {})
  }, [hasToken, userId, id, live, liveId, setApp])
  // TD-851: the picker's list sits behind the assign door, so a viewer without it never asks for it.
  useEffect(() => {
    if (!token || !id || !canAssign) return
    getAssignableAdmins({ token }, id).then((r) => setAdmins(r.admins)).catch(() => {})   // TD-634: per case
  }, [token, id, canAssign])

  // Re-check 4: nothing is drawn against a record that is not this case's (the key makes it so).
  if (!app || app.id !== id) return <RecordState loading={!error} />

  const d = deriveCockpit(app, t, findings, officerVerdict, verdict.verdictReason)
  const { vtip, decisionReopened, decisionLocked, decisionRecorded } = d
  // Household income + size (request #54: the declared figures, ticked on a document match).
  const household = householdFigures(app, t)
  const q = actions.ask ? askCopy(actions.ask, nudgeButton(app.nudge, true).label) : null
  const {
    verdictReason, setVerdictReason, verdictMsg, verdictMsgTone, reopenOpen, setReopenOpen,
    reopenReason, setReopenReason, qcReopenOpen, setQcReopenOpen, qcComments, setQcComments,
    qcRejectMode, setQcRejectMode, qcOverrideOpen, setQcOverrideOpen, qcOverrideReason,
    setQcOverrideReason, rejectStep, setRejectStep, rejectComments, setRejectComments, rejectErr,
    closeReject, doReject, doOrgReject, selectApprove, selectDecline, doSave, doReopenDecision,
    doCancelReopen, doQcDecision, setOfficerVerdict,
  } = verdict
  const {
    note, setNote, setFindings, interviewMsg, interviewError, doSuggestGaps,
    doSaveInterview, doSubmitInterview, doReopenInterview, doDeleteAgendaItem,
  } = interview
  const {
    requestError, refForm, setRefForm, infoNote, setInfoNote, reqCategory, reqQualifier, reqDocNote,
    setReqDocNote, reqResolved, onReqCategory, onReqQualifier, doRaiseQuery, doRequestDoc,
    doActionResolution, doAddReferee, doDeleteReferee, doReRunVision,
  } = requests
  const {
    nudgeMsg, doNudge, doCancelDecline, doHoldAward, reportingDateInput, setReportingDateInput,
    reportingDateMsg, doSetReportingDate, doAssign,
  } = actions
  const {
    reviewerName, reviewerDate, hasQc, qcName, qcDate, queryingLocked, lockReason, interviewSubmitted,
    interviewLocked, recordedOutcome, stuckAfterVerdict, agendaItems, editableAgenda,
    interviewUnansweredCount, recommendMissingItems, decisionReady, hasAssistance, approveReady, canSave,
  } = d
  const {
    bursary, bursaryMsg, doCountersignBursary, doWitnessBursary, witnessCardVisible, activeSources,
    witnessSel, setWitnessSel, witnessBusy, witnessMsg, setWitnessMsg, witnessEditing,
    setWitnessEditing, doAssignWitness, disbAmount, setDisbAmount, disbLabel, setDisbLabel, disbMsg,
    doScheduleTranche, doDisbursementAction, doSetSubstate, closeReason, setCloseReason, closeMsg,
    doClose,
  } = postAward
  return (
    <div className="space-y-4 pb-10">
      {viewerDoc && <LazyDocViewer doc={viewerDoc} onClose={() => setViewerDoc(null)} />}
      {q && (
        <ConfirmSheet
          t={t} title={t(q.title)} question={t(q.question)} confirmLabel={t(q.title)}
          busy={!!busy} dismissible={q.dismissible}
          onCancel={() => actions.setAsk(null)} onConfirm={actions.confirmAsk}
        />
      )}
      <HeaderBanners
        app={app} t={t} busy={busy} canWrite={canWrite} canCancelDecline={served.current.cancelDecline}
        doCancelDecline={doCancelDecline} doHoldAward={doHoldAward}
      />
      <CaseHeader app={app} t={t} vtip={vtip} canWrite={canWrite} />

      <ApplicantCards app={app} t={t} vtip={vtip} {...household} canCorrectGuardian={canAssign} onGuardianCorrected={refreshApp} />


      {/* Review & actions — interactive panels. Hidden only for PRE-shortlist
          rejections (merit/need/ineligible): those applicants were declined by the
          engine before any human review, so documents/verify/interview/profile are
          irrelevant. Post-shortlist rejections (interview/contractual) KEEP the
          panel so the documents + interview record that justified the decision stay
          visible. The summary cards above always show. */}
      {!(app.status === 'rejected' && ['merit', 'need', 'ineligible'].includes(app.rejection_category)) && (<>
      <GroupLabel>{t('admin.scholarship.reviewActions')}</GroupLabel>

      {/* ── COCKPIT: two-column layout — left (wider) + right sticky ───────────── */}
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">

      {/* ═══════════════════════ LEFT COLUMN ═══════════════════════════════════ */}
      {/* min-w-0 (via minmax(0,1fr) above + here): long verdict text must not stop
          the column shrinking, or it pushes the 340px Record panel off-screen. */}
      <div className="space-y-4 min-w-0">

      {showsDocumentsAndPredictionBoxes(app.status) && <VerificationVerdict app={app} t={t} caseSummary={caseSummary} />}


      <GeneratedProfile
        app={app} t={t} profile={profile} genLang={genLang} setGenLang={setGenLang}
        busy={busy} error={error} decisionReopened={decisionReopened}
      />
      <StudentOwnWords app={app} t={t} showOwnWords={showOwnWords} setShowOwnWords={setShowOwnWords} />


      <OutstandingPanel
        app={app} t={t} busy={busy} canWrite={canWrite} decisionReopened={decisionReopened}
        queryingLocked={queryingLocked} lockReason={lockReason}
        infoNote={infoNote} setInfoNote={setInfoNote} doRaiseQuery={doRaiseQuery}
        doActionResolution={doActionResolution}
        reqCategory={reqCategory} reqQualifier={reqQualifier} reqDocNote={reqDocNote}
        setReqDocNote={setReqDocNote} reqResolved={reqResolved}
        onReqCategory={onReqCategory} onReqQualifier={onReqQualifier} doRequestDoc={doRequestDoc}
        requestError={requestError}
      />


      <RefereesPanel
        app={app} t={t} busy={busy} refForm={refForm} setRefForm={setRefForm}
        doAddReferee={doAddReferee} doDeleteReferee={doDeleteReferee}
      />


      {/* Interview scheduling — the assigned reviewer proposes times (dark behind the flag) */}
      {app.interview_schedule?.enabled && app.assigned_to_id != null &&
        ['profile_complete', 'interviewing'].includes(app.status) && (
        <LazyInterviewScheduleCard
          appId={id} token={token || ''} schedule={app.interview_schedule}
          onChange={(s) => setApp((prev) => (prev?.id === app.id ? { ...prev, interview_schedule: s } : prev))}
        />
      )}

      <InterviewStage
        app={app} t={t} busy={busy} canWrite={canWrite}
        decisionReopened={decisionReopened} decisionRecorded={decisionRecorded}
        interviewLocked={interviewLocked} interviewMsg={interviewMsg}
        interviewError={interviewError} interviewUnansweredCount={interviewUnansweredCount}
        agendaItems={agendaItems} editableAgenda={editableAgenda}
        findings={findings} setFindings={setFindings} note={note} setNote={setNote}
        doSuggestGaps={doSuggestGaps} doReopenInterview={doReopenInterview}
        doDeleteAgendaItem={doDeleteAgendaItem}
        doSaveInterview={doSaveInterview} doSubmitInterview={doSubmitInterview}
      />



      {showsDocumentsAndPredictionBoxes(app.status) && (
        <DocumentsDrawer
          app={app} t={t} busy={busy} canWrite={canWrite} canGrantUploads={served.current.grantUploads} token={token} setViewerDoc={setViewerDoc} doReRunVision={doReRunVision}
        />
      )}


      </div>{/* end LEFT column */}

      {/* ═══════════════════════ RIGHT COLUMN (sticky) ══════════════════════════ */}
      <div id="record-verdict-panel" className="space-y-4 lg:sticky lg:top-4">

      <RateAndEstimate
        app={app} t={t} busy={busy} canWrite={canWrite}
        decisionReopened={decisionReopened} decisionRecorded={decisionRecorded}
        decisionLocked={decisionLocked}
        officerVerdict={officerVerdict} setOfficerVerdict={setOfficerVerdict}
        failReasons={verdict.failReasons} setFailReason={verdict.setFailReason}
        reportingDateInput={reportingDateInput} setReportingDateInput={setReportingDateInput}
        reportingDateMsg={reportingDateMsg} doSetReportingDate={doSetReportingDate}
      />


      <DecisionCard
        app={app} t={t} busy={busy} canWrite={canWrite} canReopen={served.current.canReopen} error={error}
        decisionLocked={decisionLocked} decisionReopened={decisionReopened} decisionRecorded={decisionRecorded} caseOpen={served.current.caseOpen}
        reopenOpen={reopenOpen} setReopenOpen={setReopenOpen} reopenReason={reopenReason}
        setReopenReason={setReopenReason} doReopenDecision={doReopenDecision} doCancelReopen={doCancelReopen}
        doCancelDecline={doCancelDecline} verdictReason={verdictReason} setVerdictReason={setVerdictReason}
        reviewerName={reviewerName} reviewerDate={reviewerDate} hasQc={hasQc} qcName={qcName} qcDate={qcDate}
        recordedOutcome={recordedOutcome} doReject={doReject} stuckAfterVerdict={stuckAfterVerdict}
        officerVerdict={officerVerdict} selectApprove={selectApprove} selectDecline={selectDecline}
        approveReady={approveReady} decisionReady={decisionReady}
        missing={recommendMissingItems} hasAssistance={hasAssistance} doSave={doSave} canSave={canSave}
        verdictMsg={verdictMsg} verdictMsgTone={verdictMsgTone}
      />

      <BlockersPanel
        app={app} t={t} busy={busy} isSuper={isSuper} role={role}
        nudgeMsg={nudgeMsg} doNudge={doNudge}
      />


      {needsIcReverify(app, canQc && canWrite) && (
        <LazyReverifyIcCard app={app} t={t} token={token} busy={busy} canQc={canQc} canWrite={canWrite} onDone={showReply} />
      )}
      {qcShows(app, canQc) && (
        <LazyQcPanel
          app={app} t={t} busy={busy} canQc={canQc} doQcDecision={doQcDecision}
          qcReopenOpen={qcReopenOpen} setQcReopenOpen={setQcReopenOpen}
          qcComments={qcComments} setQcComments={setQcComments}
          qcRejectMode={qcRejectMode} setQcRejectMode={setQcRejectMode}
          qcOverrideOpen={qcOverrideOpen} setQcOverrideOpen={setQcOverrideOpen}
          qcOverrideReason={qcOverrideReason} setQcOverrideReason={setQcOverrideReason}
        />
      )}


      {/* Owner 2026-11-23: a reject before interview shows its record FIRST, the "Rejection
          reason" below it, and nothing else (`cockpitStages.isRejectedBeforeReview`). */}
      {app.status === 'rejected' && app.rejection_category === PRE_INTERVIEW_CATEGORY && <LazyPreInterviewRecord app={app} t={t} />}
      {orgRejectShows(app, role) && (
        <LazyOrgRejectPanel
          app={app} t={t} busy={busy} role={role}
          rejectStep={rejectStep} setRejectStep={setRejectStep}
          rejectComments={rejectComments} setRejectComments={setRejectComments}
          rejectErr={rejectErr} closeReject={closeReject} doOrgReject={doOrgReject}
        />
      )}
      {preInterviewErr && !app.pre_interview && (
        <p className="text-sm text-critical-600" role="alert" data-testid="pre-interview-refused"
          tabIndex={-1} ref={focusOnArrival}>{preInterviewErr}</p>
      )}


      <AssignAndWitness
        app={app} t={t} busy={busy} isSuper={isSuper} canAssign={canAssign}
        decisionLocked={decisionLocked} admins={admins} doAssign={doAssign}
        witnessCardVisible={witnessCardVisible} activeSources={activeSources}
        witnessSel={witnessSel} setWitnessSel={setWitnessSel}
        witnessBusy={witnessBusy} witnessMsg={witnessMsg} setWitnessMsg={setWitnessMsg}
        witnessEditing={witnessEditing} setWitnessEditing={setWitnessEditing}
        doAssignWitness={doAssignWitness}
        notesCard={(() => {
          const gate = { status: app.status, assignedToId: app.assigned_to_id, decisionReopened, rejectionCategory: app.rejection_category }
          const always = showsNotesCard(gate)
          if (!always && !showsNotesCardIfAny(gate)) return undefined
          return <ReviewerNotesCard key={app.id} appId={app.id} token={token} t={t} hideWhenEmpty={!always}
            refreshKey={`${app.status}|${app.verdict_decided_at ?? ''}|${app.decision_reopened_at ?? ''}|${app.assigned_to_id ?? ''}`} />
        })()}
        preInterview={<LazyPreInterviewOption key={app.id} app={app} t={t} token={token} busy={busy} canAssign={canAssign}
          box={verdict}
          err={preInterviewErr} setErr={setPreInterviewErr} onDone={showReply} onStale={() => reload(true)} />}
      />


      </div>{/* end RIGHT column */}

      </div>{/* end cockpit grid */}

      {postAwardShows(app, served.current.closePreAward) && <LazyPostAwardPanels
        app={app} t={t} busy={busy} isSuper={isSuper} canWrite={canWrite} canTranche={canTranche} canClosePreAward={served.current.closePreAward} mayOpenFile={mayOpen('/admin/scholars', role)}
        bursary={bursary} bursaryMsg={bursaryMsg}
        doCountersignBursary={doCountersignBursary} doWitnessBursary={doWitnessBursary}
        disbAmount={disbAmount} setDisbAmount={setDisbAmount}
        disbLabel={disbLabel} setDisbLabel={setDisbLabel} disbMsg={disbMsg}
        doScheduleTranche={doScheduleTranche} doDisbursementAction={doDisbursementAction}
        doSetSubstate={doSetSubstate}
        closeReason={closeReason} setCloseReason={setCloseReason}
        closeMsg={closeMsg} doClose={doClose}
      />}
      {withdrawCardShows(app) && <LazyWithdrawAwardCard app={app} t={t} token={token} onChanged={setApp} />}

      {/* Mobile M6b: a phone's way back to the decision. It jumps; it never saves (see DecisionBar). */}
      {decisionBarShows({ app, decisionReopened, decisionRecorded, decisionLocked, canWrite, caseOpen: served.current.caseOpen }) && (
        <DecisionBar t={t} outcome={officerVerdict.overall} canSave={canSave && !busy} />
      )}
      </>)}

      {/* F1 / I-7: engine-rejected cases hide the panel above, but the student's note still shows when it has text. */}
      {app.status === 'rejected' && ['merit', 'need', 'ineligible'].includes(app.rejection_category) && (
        <StudentOwnWords app={app} t={t} showOwnWords={showOwnWords} setShowOwnWords={setShowOwnWords} noteOnly />
      )}
    </div>
  )
}

