'use client'

import { useEffect, useState } from 'react'
import { useT } from '@/lib/i18n'
import {
  resolveResolutionItem,
  signUploadDocument,
  uploadFileToSignedUrl,
  recordDocument,
  type ResolutionItem,
  type ApplicantDocument,
} from '@/lib/api'
import { icPdfCodeFor, titleSourceFor, localiseParams, itemCopy } from '@/lib/actionCentre'
import {
  iconFor,
  attributionFor,
  confirmTargetFor,
  clusterMemberOf,
  latestDocFor,
  needsOfficerEye,
  profilePickerHref,
  HOUSEHOLD_PROFILE_HREF,
  onboardingAskFor,
  whyKeyFor,
  type ConfirmTarget,
} from '@/lib/actionCentreTasks'
import DocumentHelpCoach, { CoachCard } from '@/components/DocumentHelpCoach'
import IncomeClusterCoach from '@/components/IncomeClusterCoach'
import { setOnboardingReturn } from '@/lib/scholarship'
import type { DocumentLimits, OpenAsk } from '@/lib/api'; import { PHONE_SECTION } from '@/lib/phoneSection'; import { PHONE_PILL_SM } from '@/lib/phonePill'
import { KindIcon } from './KindIcon'
import { UploadButtons } from './UploadButtons'
import { ReplaceDocument } from './ReplaceDocument'
import { DeclineOptional } from './DeclineOptional'
import { DocSample } from '@/components/DocSample'
import { docForItem, replaceLocked, replaceRefusalText } from '@/lib/documentReplace'
import { declineList } from '@/lib/declineList'
import { householdCountedLine } from '@/lib/householdCounted'
import { SetAsideCard, DoneCard, OfficerHoldCard } from './StatusCards'

// Confirm-kind queries the student answers with a single tap (resolved in place via onAffirm) —
// the pathway confirmation and the household-size confirmation. Every other confirm jumps the
// student to the form tab that fixes the underlying fact (or, once locked, a typed reply).
const ONE_TAP_CONFIRM = new Set(['pathway_confirm', 'household_size_confirm', 'pathway_type_switch'])
// The params those cards are built from: sent back as `shown`, so the server can refuse a stale page.
const SHOWN_KEYS = ['described', 'size', 'programme', 'institution', 'declared_programme',
  'declared_institution', 'declared_pathway', 'offer_pathway', 'bidang', 'course_id', 'course_name', 'aliran']

// ── Per-ticket card ───────────────────────────────────────────────────────

export function ActionCard({
  item,
  token,
  onResolved,
  onConfirm,
  formLocked = false,
  done = false,
  setAside = false,
  docs = [],
  incomeRoute = '',
  incomeEarner = '',
  showClusterCoach = true,
  limits = null,
  docsLocked = false,
  openDocTypes = [],
  openAsks = [],
  muted = false,
}: {
  /** H5: the documents stage lock (served with the list). Locked hides Upload and Take a photo,
   *  unless this item's type is one of `openDocTypes` (the post-lock asks stay uploadable). */
  docsLocked?: boolean
  openDocTypes?: string[]
  /** After the lock: the single papers we asked for that stay uploadable, for one person each (served). */
  openAsks?: OpenAsk[]
  item: ResolutionItem
  token: string | null
  onResolved: () => void
  onConfirm: (target: ConfirmTarget) => void
  /** Post-submit: the application form is locked, so a `confirm` ticket can't
   *  send the student back to a form tab. They respond with a typed reply instead. */
  formLocked?: boolean
  /** A resolved item — stays on the page as a green "Done" card (no action), so the
   *  student sees what they've completed. */
  done?: boolean
  /** A funded student's leftover review-phase query — shown struck-through (amber) as
   *  "Set aside" (no longer needed now they're awarded); not actionable, not deleted. */
  setAside?: boolean
  /** The student's fetched documents — lets Gopal's coach survive a reload (audit #15a)
   *  and lets an income task mount the per-earner cluster coach (audit #15b). */
  docs?: ApplicantDocument[]
  /** Income route + STR-route earner, so an income doc-task can key the cluster coach. */
  incomeRoute?: string
  incomeEarner?: string
  /** One cluster coach per earner: true only on the FIRST open income task of a member, so
   *  two tasks for the same earner don't render duplicate coaches. */
  showClusterCoach?: boolean
  limits?: DocumentLimits | null   // served upload limits; the docs tab's early refusal, loaded on a pick (M4)
  /** Income S2b: a Useful (optional) ask inside the fold. A quieter card: softer title and icon,
   *  no "To do" pill, ghost upload buttons. The sample link and every action stay. */
  muted?: boolean
}) {
  const { t, locale } = useT()
  const src = titleSourceFor(item, icPdfCodeFor(item.code, docs, item.params))
  const tParams = localiseParams(item.params, t)
  const countedLine = householdCountedLine(item.counted, t)   // TD-1054: who the household-size ask counted
  const { title, desc } = src.kind === 'raw' ? { title: src.text, desc: '' } : itemCopy(t, src, tParams)
  // Human-aware re-ask (#83, owner 2026-07-08): the backend stamps `attempts` on a doc-task when
  // an upload arrived but did NOT clear it (the student re-sent the same file, or a different-but-
  // still-wrong one). Acknowledge what happened before repeating the ask, like a human would.
  const attempts = Number(item.params?.attempts || 0)
  const retryNote = item.kind === 'doc' && attempts > 0
    ? t(item.params?.attempt_same_file
        ? 'documentsTab.actionCentre.retry.sameFile'
        : item.params?.attempt_rejected
          ? 'documentsTab.actionCentre.retry.keptPrevious'
          : 'documentsTab.actionCentre.retry.notAccepted')
    : ''
  // "From our review assistant" (system / Check 2) vs "From your reviewer" (officer) —
  // so the student knows who's asking, matching the tested Action-Centre design.
  const fromLabel = t(attributionFor(item) === 'reviewer'
    ? 'scholarship.actionCentre.fromReviewer'
    : 'scholarship.actionCentre.fromAssistant')

  const [busy, setBusy] = useState(false)
  const [declining, setDeclining] = useState(false)   // H7: the "I don't have this" reasons are showing
  const [error, setError] = useState<string | null>(null)
  const [text, setText] = useState('')
  // After an upload that DIDN'T clear the task (the scan flagged a mismatch/unreadable),
  // hold the uploaded doc so Cikgu Gopal can advise inline — the same contextual coach
  // as the Documents tab. Cleared on a clean upload (the card then unmounts on refresh).
  const [coachDoc, setCoachDoc] = useState<ApplicantDocument | null>(null)
  // A rare 'pending' verdict — the upload arrived but its scan hasn't finished (a true
  // read failure; the interactive upload normally reads synchronously). The task stays
  // open; we reassure calmly rather than showing Gopal's "this is wrong" coach.
  const [stillChecking, setStillChecking] = useState(false)
  // Phase 2: when a typed answer comes back judged TOTALLY off-topic, Gopal's gentle
  // one-line steer; the task stays open. Cleared as soon as the student edits the text.
  const [nudge, setNudge] = useState<string | null>(null)

  // Returned: an upload arrived and did not clear the ask (the backend stamped `attempts`), or the
  // latest file we hold reads as a problem. Not a fresh ask: say so, with the reason.
  const returned = item.kind === 'doc'
    && (attempts > 0 || (!!coachDoc && !!coachDoc.vision_fields?.student_verdict && coachDoc.vision_fields.student_verdict !== 'ok'))

  // Income tasks speak with the single per-earner cluster coach, not the per-document one
  // (audit #15b). Membership is derived once (module helper); a member-less income task or a
  // non-income doc uses the doc-anchored coach instead.
  const clusterMember = clusterMemberOf(item, incomeRoute, incomeEarner)
  const isClusterTask = !!clusterMember

  // TD-161: a PISMP pathway can't be settled by a one-tap Yes — the offer letter never states the
  // aliran (SK/SJKT/SJKC), so the student pins the exact course on the profile Aliran/Bidang picker
  // (which reconciles chosen_pathway + the catalogue link and auto-clears this query). This applies to
  // BOTH a PISMP type-switch AND an undeclared-PISMP offer; every other type switch (STPM →
  // diploma/degree/asasi/matric) is a plain one-tap confirm. The inferred aliran (from the student's
  // SPM vernacular subject) rides along as ?aliran so the picker can pre-select it.
  // A PISMP switch routes to the profile Aliran picker ONLY when the offer's bidang did NOT resolve to
  // a unique course (multi-aliran — English/BM/Maths). When it DID resolve (a vernacular bidang like
  // Bahasa Tamil → course_id present), it's a plain one-tap confirm that pins the named course.
  const pismpResolved = typeof item.params?.course_id === 'string' && !!item.params.course_id
  const isPismpSwitch = item.code === 'pathway_type_switch'
    && item.params?.offer_pathway === 'pismp' && !pismpResolved
  const routesToPicker = item.code === 'pathway_undeclared' || isPismpSwitch
  const pickerHref = profilePickerHref(item)
  // STPM CGPA C4: an ask answered on an onboarding page (the STPM results step), which then returns here.
  const onboardingAsk = onboardingAskFor(item.code)

  // #15a: re-surface the doc-anchored coach for a NON-cluster held task from the fetched
  // documents, so a page reload keeps Gopal's advice (not just the in-session upload).
  // DocumentHelpCoach self-hides if the latest doc actually reads clean. Cluster tasks use
  // the cluster coach instead, so clear any in-session coachDoc for them.
  useEffect(() => {
    if (isClusterTask) { setCoachDoc(null); return }
    setCoachDoc((prev) => prev ?? latestDocFor(docs, item.doc_type))
  }, [docs, isClusterTask, item.doc_type])

  // doc: refuse a file the server would (too big / not a photo or PDF — Mobile M4), else upload the named
  // doc_type, run its scan, re-fetch the tickets. A clean scan resolves the task server-side (this card
  // unmounts); a mismatch keeps it open and surfaces Gopal's advice for a clean re-upload.
  // Whose paper this upload is filed under. A named person wins; an IC ask that names exactly one family
  // member means that member (a blank person made the server answer 409). After the lock the server's own
  // open ask names the person, and it must be the only one: with several there is nothing to choose from.
  const named = typeof item.params?.household_member === 'string' ? item.params.household_member : ''
  const members = Array.isArray(item.params?.members) ? (item.params.members as unknown[]).filter((m): m is string => typeof m === 'string' && m !== '') : []
  const whose = named ? [named] : members
  const lockedAsks = docsLocked && !openDocTypes.includes(item.doc_type)
    ? openAsks.filter((a) => a.doc_type === item.doc_type && a.code === item.code && (whose.length === 0 || whose.includes(a.household_member))) : []
  const uploadMember = lockedAsks.length === 1 ? lockedAsks[0].household_member : named || (members.length === 1 ? members[0] : '')
  const askOpenAfterLock = lockedAsks.length === 1

  const onFile = async (file: File) => {
    const refusal = await import(/* webpackChunkName: 'mi' */ '@/lib/uploadCheck').then((m) => m.refusalFor(file, limits), () => null)
    if (!token || refusal) { setError(refusal ? t(refusal.key, refusal.params) : null); return }
    setBusy(true); setError(null)
    try {
      const { upload_url, storage_path } = await signUploadDocument(item.doc_type, { token })
      await uploadFileToSignedUrl(upload_url, file)
      // A per-person doc request (officer asked for e.g. the father's salary slip) carries
      // the target member in params — tag it so the upload lands in the right slot (closes
      // the salary-route Action-Centre tagging gap). STR-route income docs are re-tagged
      // server-side from income_earner regardless, so this only matters on the salary route.
      const member = uploadMember
      // A reviewer (officer_N) request gets its own document slot keyed by its code, so
      // multiple "Other" requests — and cross-person income docs — don't overwrite each
      // other. System items (e.g. results_slip_missing) keep the shared slot (no code).
      const requestCode = item.code.startsWith('officer_') ? item.code : ''
      const doc = await recordDocument(
        { doc_type: item.doc_type, household_member: member, request_code: requestCode, storage_path, original_filename: file.name, content_type: file.type, size: file.size },
        { token },
      )
      if (doc.match_verdict === 'pending') {
        // Not scanned yet — hold the task open, reassure (no red coach).
        setStillChecking(true)
        setCoachDoc(null)
      } else {
        setStillChecking(false)
        setCoachDoc(doc.match_verdict && doc.match_verdict !== 'ok' ? doc : null)
      }
      onResolved()
    } catch (e) {
      const code = (e as { code?: string })?.code
      if (code === 'documents_locked') onResolved()   // the stage moved on: the list drops this card
      setError(
        code === 'documents_locked' ? ((e as Error).message || t('scholarship.actionCentre.uploadError'))
        : code === 'replace_limit_reached' ? replaceRefusalText(e, t)   // H6 (support when shut before consent)
        : code === 'unsupported_format' || code === 'upload_incomplete' || code === 'bad_file'
          ? t('documentsTab.actionCentre.badFile')
        : code === 'file_too_large' ? t('scholarship.docs.file_too_large',
            { mb: String((e as { fieldErrors?: { max_mb?: number } })?.fieldErrors?.max_mb ?? limits?.max_doc_size_mb ?? 8) })
        : t('scholarship.actionCentre.uploadError'),
      )
    } finally {
      setBusy(false)
    }
  }

  // explanation: POST the typed reply (with the displayed question, for the relevance
  // check). A totally off-topic answer comes back with a Gopal nudge — keep the task
  // open and show his steer; otherwise it resolved and the card clears on re-fetch.
  const onSend = async () => {
    if (!token || !text.trim()) return
    setBusy(true)
    setError(null)
    try {
      const r = await resolveResolutionItem(item.id, text.trim(), { token }, title)
      if (r.nudge) setNudge(r.nudge || t('scholarship.actionCentre.relevanceNudge'))
      else onResolved()
    } catch {
      setError(t('scholarship.actionCentre.sendError'))
    } finally {
      setBusy(false)
    }
  }

  // pathway_confirm: the student answers Yes in place — the backend writes their
  // final chosen pathway (no navigate, no officer).
  const onAffirm = async () => {
    if (!token) return
    setBusy(true)
    setError(null)
    const params = (item.params || {}) as Record<string, unknown>
    const shown = Object.fromEntries(SHOWN_KEYS.filter((k) => k in params).map((k) => [k, params[k]]))
    try {
      await resolveResolutionItem(item.id, 'confirmed', { token }, undefined, undefined, undefined, undefined, shown)
      onResolved()
    } catch (e) {
      // The details moved since this page loaded: reload the cards so it shows the new ones.
      const changed = (e as { code?: string })?.code === 'params_changed'
      if (changed) onResolved()
      setError(t(changed ? 'scholarship.actionCentre.paramsChanged' : 'scholarship.actionCentre.sendError'))
    } finally {
      setBusy(false)
    }
  }

  if (setAside) return <SetAsideCard fromLabel={fromLabel} title={title} />

  if (done) {
    // H6: a cleared document can still be replaced until the documents lock (3 replaces per slot, served).
    const declined = typeof item.params?.declined_reason === 'string' ? item.params.declined_reason : ''
    const sent = item.kind === 'doc' && !declined && !replaceLocked(item.doc_type, docsLocked, openDocTypes) ? docForItem(docs, item) : null
    return (
      <DoneCard fromLabel={fromLabel} title={title}>
        {declined && (
          <p className="mt-1 break-words text-sm text-ground-600">
            {t('documentsTab.actionCentre.decline.youTold', { reason: t(`documentsTab.actionCentre.decline.reasons.${declineList(item)}.${declined}`) })}
            {typeof item.params?.declined_note === 'string' && item.params.declined_note ? ` ${item.params.declined_note}` : ''}
          </p>
        )}
        {sent && <ReplaceDocument doc={sent} token={token} limits={limits}
          requestCode={item.code.startsWith('officer_') ? item.code : ''}
          member={item.code.startsWith('officer_') ? (typeof item.params?.household_member === 'string' ? item.params.household_member : '') : undefined}
          onDone={onResolved} />}
      </DoneCard>
    )
  }

  if (needsOfficerEye(item)) return <OfficerHoldCard fromLabel={fromLabel} />

  return (
    <div className={PHONE_SECTION} data-muted={muted ? 'true' : undefined}>
      <div className="flex items-start gap-4">
        <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${muted ? 'bg-ground-100' : 'bg-brand-shape'}`}>
          <KindIcon icon={iconFor(item.kind)} />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium text-ground-400">{fromLabel}</p>
          <div className="flex items-start justify-between gap-3">
            <h3 className={`whitespace-pre-line ${muted ? 'font-medium text-ground-700' : 'font-semibold text-ground-900'}`}>{title}</h3>
            {!muted && (
              <span className={`shrink-0 rounded-full bg-caution-100 px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide text-caution-800 ${PHONE_PILL_SM}`}>
                {t('scholarship.actionCentre.toDo')}
              </span>
            )}
          </div>
          {/* A returned document: it is back in "Needs you" with the reason (owner 15 Nov: the bar and
              the list show the true state). The reason is the retry note; with a coach verdict but no
              note, the coach beneath explains. */}
          {returned && (
            <div role="status" className="mt-2 rounded-lg border border-caution-200 bg-caution-50 px-3 py-2">
              <p className="text-sm font-semibold text-caution-800">{t('documentsTab.actionCentre.needAgain')}</p>
              <p className="text-sm text-caution-800">{retryNote || t('documentsTab.actionCentre.needAgainBody')}</p>
            </div>
          )}
          {desc && <p className="mt-1 text-sm text-ground-500">{desc}</p>}
          {countedLine && <p className="mt-1 text-sm text-ground-500" data-household-counted>{countedLine}</p>}
          <p className="mt-1 text-sm text-ground-600">{t(whyKeyFor(item))}</p>
          {item.kind === 'doc' && <DocSample docType={item.doc_type} kind={typeof item.params?.results_kind === 'string' ? item.params.results_kind : null} />}

          {/* ── Action ─────────────────────────────────────────────── */}
          <div className="mt-4">
            {item.kind === 'doc' && (
              <>
                {!declining && (!(docsLocked && !openDocTypes.includes(item.doc_type)) || askOpenAfterLock) && <UploadButtons busy={busy} onFile={onFile} ghost={muted} />}
                {askOpenAfterLock && <p className="mt-2 text-sm text-ground-600">{t('documentsTab.actionCentre.lockedAskOpen')}</p>}
                {/* The server refuses "I don't have this" once querying is locked (querying_closed), whatever the
                    type, so it is hidden whenever documents are locked (not only for non-open types). */}
                {!docsLocked && (
                  <DeclineOptional item={item} token={token} open={declining} onOpen={() => setDeclining(true)}
                    onCancel={() => setDeclining(false)} onDone={onResolved} />
                )}
                {/* Contextual Cikgu Gopal. Income cluster docs (wrong-person slip/EPF, a
                    mismatching BC) speak through the single per-earner cluster coach — the
                    per-document coach returns null for them (audit #15b). Everything else uses
                    the doc-anchored coach, re-surfaced from the fetched docs on reload (#15a). */}
                {isClusterTask ? (
                  showClusterCoach && (
                    <div className="mt-3">
                      <IncomeClusterCoach
                        member={clusterMember}
                        route={incomeRoute || 'salary'}
                        docs={docs}
                        token={token}
                        t={t}
                        lang={locale}
                        coachLabelKey="scholarship.actionCentre.coachLabel"
                      />
                    </div>
                  )
                ) : coachDoc ? (
                  <DocumentHelpCoach doc={coachDoc} token={token} t={t} lang={locale} coachLabelKey="scholarship.actionCentre.coachLabel" />
                ) : null}
                {/* Rare: the upload landed but its scan hasn't finished yet — keep the task
                    open and reassure, rather than ticking it Done on an unchecked file. */}
                {stillChecking && (
                  <p className="mt-3 text-sm text-ground-500">{t('documentsTab.actionCentre.stillChecking')}</p>
                )}
              </>
            )}

            {/* Typed reply — explanation/clarify always, and (post-submit only) a
                non-pathway `confirm` ticket too: the form is locked, so the student
                can't go back and edit it; they respond in writing instead. */}
            {/* pathway_undeclared (owner 2026-07-15): an ambiguous offer we can't pin (a PISMP offer
                with no aliran) — the student picks their exact course on the profile page rather than
                typing a reply. The query auto-clears once a real course lands. */}
            {/* pathway_undeclared, and a PISMP type-switch (TD-161): both need the profile Aliran/Bidang
                picker to pin an exact course — a one-tap Yes can't choose the aliran the offer omits.
                The inferred aliran rides along as ?aliran for the picker to pre-select. */}
            {routesToPicker && (
              <a
                href={pickerHref}
                className="flex min-h-11 w-full items-center justify-center rounded-xl bg-brand-fill px-4 py-2.5 text-center text-sm font-semibold text-brand-fill-ink transition-colors hover:bg-brand-fill-hover"
              >
                {t(isPismpSwitch
                  ? 'scholarship.actionCentre.confirmPathwaySwitchOnProfile'
                  : 'scholarship.actionCentre.updatePathwayOnProfile')}
              </a>
            )}

            {onboardingAsk && (
              <a
                href={onboardingAsk.path}
                onClick={() => setOnboardingReturn('/scholarship/application')}
                className="flex min-h-11 w-full items-center justify-center rounded-xl bg-brand-fill px-4 py-2.5 text-center text-sm font-semibold text-brand-fill-ink transition-colors hover:bg-brand-fill-hover"
              >
                {t(onboardingAsk.buttonKey)}
              </a>
            )}

            {((item.kind === 'explanation' && item.code !== 'pathway_undeclared' && !onboardingAsk) || item.kind === 'clarify' ||
              (formLocked && item.kind === 'confirm' && !ONE_TAP_CONFIRM.has(item.code))) && (
              <div className="space-y-2">
                <textarea
                  className="input"
                  rows={3}
                  placeholder={t('scholarship.actionCentre.explanationPlaceholder')}
                  value={text}
                  onChange={(e) => { setText(e.target.value); if (nudge) setNudge(null) }}
                  disabled={busy}
                />
                <button
                  type="button"
                  onClick={onSend}
                  disabled={busy || !text.trim()}
                  className="min-h-11 w-full rounded-xl bg-brand-fill px-4 py-2.5 text-sm font-semibold text-brand-fill-ink transition-colors hover:bg-brand-fill-hover disabled:opacity-50"
                >
                  {busy ? t('scholarship.actionCentre.sending') : t('scholarship.actionCentre.send')}
                </button>
                {/* Phase 2: Gopal's gentle steer when the answer was totally off-topic. */}
                {nudge && <CoachCard t={t} loading={false} body={nudge} coachLabelKey="scholarship.actionCentre.coachLabel" />}
              </div>
            )}

            {/* One-tap confirm — but NOT a PISMP type-switch (that routes to the profile picker above). */}
            {item.kind === 'confirm' && ONE_TAP_CONFIRM.has(item.code) && !isPismpSwitch && (
              <button
                type="button"
                onClick={onAffirm}
                disabled={busy}
                className="min-h-11 w-full rounded-xl bg-brand-fill px-4 py-2.5 text-sm font-semibold text-brand-fill-ink transition-colors hover:bg-brand-fill-hover disabled:opacity-50"
              >
                {busy ? t('scholarship.actionCentre.sending')
                  : t(item.code === 'household_size_confirm'
                      ? 'scholarship.actionCentre.confirmHouseholdSizeYes'
                      : item.code === 'pathway_type_switch'
                        ? 'scholarship.actionCentre.confirmPathwaySwitchYes'
                        : 'scholarship.actionCentre.confirmPathwayYes')}
              </button>
            )}
            {/* Income S2b (owner item B): the card says "update your household size on your profile", so it
                links there, opening the household (family) section. */}
            {item.code === 'household_size_confirm' && (
              <a
                href={HOUSEHOLD_PROFILE_HREF}
                className="mt-2 flex min-h-11 w-full items-center justify-center rounded-xl border border-brand-shape px-4 py-2.5 text-center text-sm font-semibold text-primary-600 transition-colors hover:bg-primary-50"
              >
                {t('scholarship.actionCentre.updateHouseholdOnProfile')}
              </a>
            )}

            {/* Pre-submit only: a `confirm` ticket jumps the student to the form tab
                that resolves it. Post-submit (formLocked) uses the typed reply above. */}
            {!formLocked && item.kind === 'confirm' && !ONE_TAP_CONFIRM.has(item.code) && (
              <button
                type="button"
                onClick={() => onConfirm(confirmTargetFor(item.fact))}
                className="min-h-11 w-full rounded-xl border border-brand-shape px-4 py-2.5 text-sm font-semibold text-primary-600 transition-colors hover:bg-primary-50"
              >
                {t('scholarship.actionCentre.review')}
              </button>
            )}

            {error && <p className="mt-2 text-sm text-critical-600">{error}</p>}
          </div>
        </div>
      </div>
    </div>
  )
}
