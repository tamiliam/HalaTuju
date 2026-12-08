'use client'

/**
 * THE STUDENT'S DOCUMENTS TAB.
 *
 * ⚠ MOST OF THIS FILE MOVED TO `./ScholarshipDocuments/` AT CODE HEALTH H14, AND NOTHING ELSE
 * HAPPENED TO IT. It was 1,914 lines; the per-document checklists and the card furniture are
 * three modules beside it and every moved line is the line it was. The FILE stayed at its own
 * path deliberately (H13's rule): every `@/components/ScholarshipDocuments` import in the
 * product still resolves here, and the oversize ledger's key still names a real file.
 *
 * ⚠ `IncomeWizard` MOVED OUT TOO (TD-272, 2026-09-20) — see `./ScholarshipDocuments/IncomeWizard`.
 * It could not move at H14: its two reasonless `react-hooks/exhaustive-deps` disables were
 * recorded in `code-standards.json` under THIS file's path, and a frozen ledger keyed on a path
 * has nowhere to put a suppression that lives INSIDE a moved body. The standard now lets a ledger
 * key follow its code — a DECLARED move, in the `_moved` array of `code-standards.json` — so the
 * two entries travelled with the wizard and bought nothing on the way.
 */
import { useState, useEffect, useCallback, useRef, type ComponentType } from 'react'
import { useT } from '@/lib/i18n'
import {
  signUploadDocument,
  uploadFileToSignedUrl,
  recordDocument,
  listDocuments,
  deleteDocument,
  getConsentStatus,
  type ApplicantDocument,
  type ScholarshipApplication,
} from '@/lib/api'
import { asksForDocument, documentRequirement } from '@/lib/nextSteps'
import { limitsFrom, type ResolvedDocumentLimits } from '@/lib/documentLimits'
import { isTertiary } from '@/lib/qualification'
import { INCOME_PROOF_TYPES } from '@/lib/scholarship'
// The tab's own words (`documentsTab.*`) ride in THIS chunk, not in every route's core catalogue.
import '@/lib/messagesDocuments'

import { uploadRefusal } from '@/lib/uploadCheck'
import { isSettledDoc, replaceRefusalText } from '@/lib/documentReplace'
import {
  docKey,
  CollapsibleSection,
  SingleDocCard,
  IncomeProofCard,
} from './ScholarshipDocuments/cards'
import IncomeWizard from './ScholarshipDocuments/IncomeWizard'
import { PHONE_ROWS } from '@/lib/phoneSection'   // rule 15: document rows divided on a phone
import type { RemoveConfirmProps } from './ScholarshipDocuments/RemoveConfirm'

// ── Main component ────────────────────────────────────────────────────────

// onEditStory (family list P4): opens the "Your story" tab from the income earner list's Edit link.
export default function ScholarshipDocuments({ token, onChange, app, onEditStory }: { token: string | null; onChange?: () => void; app?: ScholarshipApplication | null; onEditStory?: () => void }) {
  const { t, locale } = useT()
  const [docs, setDocs] = useState<ApplicantDocument[]>([])
  // Mobile M4: busy PER CARD — the keys with an upload in flight. One shared key let a second upload
  // clear the first card's "Uploading…" while its file was still on the way.
  const [busyKeys, setBusyKeys] = useState<ReadonlySet<string>>(() => new Set())
  const markBusy = (key: string, on: boolean) => setBusyKeys((prev) => {
    const next = new Set(prev)
    if (on) next.add(key); else next.delete(key)
    return next
  })
  // Remove (Mobile M4): ASK first (a sheet), then ONE call however many taps — `removingRef` is the
  // in-flight latch, read synchronously, so a double tap cannot send two deletes.
  const [removing, setRemoving] = useState<ApplicantDocument | null>(null)
  const [deleting, setDeleting] = useState(false)
  const removingRef = useRef(false)
  const [Confirm, setConfirm] = useState<ComponentType<RemoveConfirmProps> | null>(null)
  const [error, setError] = useState<string | null>(null)
  // S17: minors get an additional Required card (parent_ic). is_minor is derived
  // backend-side from the profile's NRIC year and surfaced on the consent status
  // endpoint. The guardianship letter is now gated on the CONSENT relationship being a
  // NON-parent guardian (a father/mother consenting needs only their IC) and shown under
  // Income, not "Other" — see the income section below (#61: a father's family no longer
  // sees a needless guardian-letter slot).
  const [isMinor, setIsMinor] = useState(false)
  const [guardianRel, setGuardianRel] = useState('')
  // The organisation's upload limits, as SERVED with the document list — never a copy held
  // here (Org Config Sprint E). Starts at the platform default so the very first render, before
  // the list lands, still refuses an absurd file rather than letting it upload unchecked.
  const [limits, setLimits] = useState<ResolvedDocumentLimits>(() => limitsFrom(null))
  // A2.3: how many uploads the server is still reading (served with the list).
  const [reading, setReading] = useState(0)
  // H5: the documents stage lock, served with the list. `openTypes` are the few types still asked for.
  const [lock, setLock] = useState<{ locked: boolean; openTypes: string[] }>({ locked: false, openTypes: [] })

  const refresh = useCallback(async () => {
    if (!token) return
    try {
      const r = await listDocuments({ token })
      setDocs(r.documents)
      setLimits(limitsFrom(r.limits))
      setReading(r.reading || 0)
      setLock({ locked: !!r.lock?.locked, openTypes: r.lock?.open_doc_types ?? [] })
    } catch { /* ignore */ }
  }, [token])

  useEffect(() => { refresh() }, [refresh])

  useEffect(() => {
    if (!token) return
    getConsentStatus({ token }).then((s) => {
      setIsMinor(!!s.is_minor)
      setGuardianRel(s.consents?.find((c) => c.is_active)?.guardian_relationship || '')
    }).catch(() => { /* ignore */ })
  }, [token])

  const handleUpload = async (docType: string, file: File, member = '') => {
    if (!token) return
    // Guardrails: the served size cap and images + PDF only (TD-080) — instant feedback, no wasted
    // upload. One rule with the Action Centre (`@/lib/uploadCheck`).
    const refusal = uploadRefusal(file, limits)
    if (refusal) { setError(t(refusal.key, refusal.params)); return }
    const key = docKey(docType, member)
    markBusy(key, true)
    setError(null)
    try {
      const { upload_url, storage_path } = await signUploadDocument(docType, { token })
      await uploadFileToSignedUrl(upload_url, file)
      // H6: a file that reads fine and is being swapped is a counted Replace (3 at most, the server's
      // number); a returned one is the normal re-upload and is never counted.
      const replacing = docs.some((d) => d.doc_type === docType && (d.household_member || '') === member && isSettledDoc(d))
      await recordDocument(
        { doc_type: docType, storage_path, household_member: member, ...(replacing ? { replace: true } : {}),
          original_filename: file.name, content_type: file.type, size: file.size },
        { token },
      )
      await refresh()
      onChange?.()
    } catch (e) {
      const code = (e as { code?: string })?.code
      if (code === 'documents_locked' || code === 'replace_limit_reached') void refresh()   // the stage moved on / the count is used up: redraw
      setError(
        code === 'documents_locked' ? ((e as Error).message || t('documentsTab.lockedNote'))
        : code === 'replace_limit_reached' ? replaceRefusalText(e, t)
        : code === 'doc_limit_reached' ? t('scholarship.docs.doc_limit_reached')
        : code === 'file_too_large' ? t('scholarship.docs.file_too_large',
          // The server's OWN number on the refusal (a 400 body lands on `fieldErrors`),
          // so a stale served limit cannot make the message contradict the rejection.
          { mb: String((e as { fieldErrors?: { max_mb?: number } })?.fieldErrors?.max_mb
                       ?? limits.maxDocSizeMb) })
        : code === 'unsupported_format' ? t('scholarship.docs.unsupportedFormat')
        : code === 'upload_incomplete' ? t('scholarship.docs.uploadIncomplete')
        : t('scholarship.docs.uploadError'),
      )
    } finally {
      markBusy(key, false)
    }
  }

  // The delete itself — reached only through a confirmation. One call: the latch is taken before the
  // first await and given back only when the server has answered.
  const deleteNow = async (id: number) => {
    if (!token || removingRef.current) return
    removingRef.current = true
    setDeleting(true)
    try {
      await deleteDocument(id, { token })
      await refresh()
      onChange?.()
    } catch (e) {
      const locked = (e as { code?: string })?.code === 'documents_locked'
      if (locked) void refresh()
      setError(locked ? ((e as Error).message || t('documentsTab.lockedNote')) : t('scholarship.docs.deleteError'))
    } finally {
      removingRef.current = false
      setDeleting(false)
      setRemoving(null)
    }
  }

  // A card's Remove: open the confirm sheet. The sheet is a LAZY chunk (this tab rides on
  // /scholarship/application, the tightest bundle line) — and a lazy chunk that carries a way OUT
  // needs an eager fallback (lessons.md, Mobile M2): if it cannot load (a deploy between page load and
  // the tap), the phone's own confirm asks instead. Never a delete without a question.
  const handleDelete = (id: number) => {
    const doc = docs.find((d) => d.id === id)
    if (!doc || removingRef.current) return
    import('./ScholarshipDocuments/RemoveConfirm')
      .then((m) => { setConfirm(() => m.default); setRemoving(doc) })
      .catch(() => {
        if (window.confirm(t('documentsTab.card.removeTitle'))) void deleteNow(id)
      })
  }

  // A doc card with the shared handlers closed over — keeps the sections tidy.
  const card = (docType: string, extra: { showVisionChip?: boolean; required?: boolean; helpOverride?: string; titleOverride?: string; member?: string; legacyBlank?: boolean; higherKind?: string; higherSpmOnly?: boolean } = {}) => (
    <SingleDocCard
      key={docKey(docType, extra.member)}
      docType={docType}
      docs={docs}
      busyKeys={busyKeys}
      onUpload={handleUpload}
      onDelete={handleDelete}
      t={t}
      token={token}
      lang={locale}
      onChanged={() => { refresh(); onChange?.() }}
      locked={lock.locked && !lock.openTypes.includes(docType)}
      {...extra}
    />
  )

  // Section header: a bare title. Whether a document is needed is the PROGRAMME's answer, shown
  // on each card (a red * after its title). The section pills and notes this header could once
  // draw were never switched on, and were deleted 2026-10-30 — the pathway note told a student
  // her offer letter was optional ("if you already have one"), which the owner's rule is not.
  const sectionHead = (key: string) => (
    <h3 className="mb-2 text-sm font-semibold text-ground-800">{t(`scholarship.docs.section.${key}.title`)}</h3>
  )

  // The guardianship letter belongs to the INCOME cluster (it proves a guardian earner's
  // link to the student). A minor whose consenting guardian is a NON-parent also needs it
  // for consent — surfaced here under Income, gated on that relationship, so a father's /
  // mother's family never sees a needless slot (#61). When the income earner already IS a
  // guardian, the wizard renders the letter itself — don't double it.
  const PARENT_RELATIONSHIPS = new Set(['father', 'mother'])
  const incomeUsesGuardian = app?.income_earner === 'guardian'
    || !!app?.income_working_members?.includes('guardian')
  const needsConsentGuardianLetter = isMinor && !!guardianRel
    && !PARENT_RELATIONSHIPS.has(guardianRel) && !incomeUsesGuardian

  // Documents are grouped by the four verification facts (matching the officer's
  // verdict + Documents drawer) + an Other bucket:
  //   Identity (IC) · Academic (results slip) · Pathway (offer letter) ·
  //   Income (income proof + parent IC + utility bills) · Other (cert, intent, photo).
  //
  // ⚠ WHICH of these appear, and which carry the compulsory marker, is the PROGRAMME'S answer —
  // read from the payload, never decided here (Layer 0, Sprint 3b). Until then this JSX was the
  // real source of truth for "what we ask for", spelling out `required: true` inline while a
  // separate constant in lib/scholarship.ts claimed a different, shorter list. Adding a literal
  // `required` back to any card below re-opens that gap.
  //
  // A section whose only document is switched off collapses out entirely: a heading over nothing
  // reads as a page that failed to load.
  const req = app?.requirements
  const docState = (dt: string) => documentRequirement(req, dt)
  const section = (key: string, dt: string, extra: Record<string, unknown> = {}) => {
    const state = docState(dt)
    if (state === 'off') return null
    return (
      <section>
        {sectionHead(key)}
        <div className={PHONE_ROWS}>{card(dt, { ...extra, required: state === 'required' })}</div>
      </section>
    )
  }
  // Third results route S3a (D12): WHICH results upload is required follows the chosen course, and
  // arrives on the payload like every other requirement. With a higher-results card the section holds
  // two: higher results first (required, or offered), then the SPM slip — optional for a higher-results
  // applicant (D9, its own help line), required otherwise. `app.exam_type` is the served results held.
  // No block at all ("we were not told") draws every catalogue card — but `higher_results` is not a
  // catalogue card, it is the server's per-applicant relabelling, so with no block it stays off.
  const higherState = req ? docState('higher_results') : 'off'
  const slipState = docState('results_slip')
  const academic = higherState === 'off' ? section('academic', 'results_slip') : (
    <section>
      {sectionHead('academic')}
      <div className={PHONE_ROWS}>
        {card('higher_results', {
          required: higherState === 'required',
          helpOverride: t('documentsTab.help.higher_results'),
          higherKind: isTertiary(app?.exam_type) ? String(app?.exam_type) : '',
          // Owner ruling 2026-10-26: SPM only + a degree chosen → both cards required; say why.
          higherSpmOnly: higherState === 'required' && !isTertiary(app?.exam_type),
        })}
        {slipState !== 'off' && card('results_slip', {
          required: slipState === 'required',
          helpOverride: slipState === 'optional' ? t('documentsTab.help.results_slip_optional') : undefined,
        })}
      </div>
    </section>
  )
  // The Other bucket is a plain list, so it thins rather than disappears — unless every one of
  // its documents is off, in which case the collapsible would open onto nothing.
  const otherDocs = ['school_leaving_cert', 'statement_of_intent', 'photo']
    .filter((dt) => docState(dt) !== 'off')

  return (
    <div className="space-y-6">
      {reading > 0 && (
        <p role="status" className="rounded-lg bg-primary-50 px-3 py-2 text-sm text-ground-900">
          {t('scholarship.docs.stillReading', { count: String(reading) })}
        </p>
      )}
      {section('identity', 'ic', { showVisionChip: true })}
      {academic}
      {section('pathway', 'offer_letter')}

      {/* `income_proof` is ONE switch over the whole household-income route engine — see
          requirements.DOCUMENT_AGGREGATES. Off means this programme does not means-test at all,
          so the wizard, its per-member clusters and the utility bills all go together. Letting an
          organisation keep "the father's IC" while dropping "his payslip" would produce an
          assessment nobody designed. */}
      {asksForDocument(req, 'income_proof') && (
      <section id="income-wizard" className="scroll-mt-6">
        {sectionHead('income')}
        {app ? (
          /* Guided wizard → dynamic checklist (Check-1 item 3). */
          <IncomeWizard app={app} token={token} t={t} onChange={onChange}
            docs={docs} lang={locale} onEditStory={onEditStory}
            renderCard={(dt, opts) => card(dt, opts)} />
        ) : (
          /* Fallback (no application loaded): the original static income cards. */
          <div className="space-y-3">
            <IncomeProofCard
              docs={docs}
              busyKeys={busyKeys}
              onUpload={handleUpload}
              onDelete={handleDelete}
              t={t}
              token={token}
              lang={locale}
              locked={lock.locked && !INCOME_PROOF_TYPES.some((dt) => lock.openTypes.includes(dt))}
            />
            {card('parent_ic', { showVisionChip: false })}
            {card('water_bill')}
            {card('electricity_bill')}
          </div>
        )}
        {/* A minor with a NON-parent consenting guardian: the guardianship letter is an
            income-cluster relationship doc, shown here (not under "Other") and gated on
            that relationship. A father's/mother's family doesn't see it (#61). */}
        {needsConsentGuardianLetter && (
          <div className="space-y-3 mt-3">{card('guardianship_letter')}</div>
        )}
      </section>
      )}

      {otherDocs.length > 0 && (
      <section>
        {/* Additional documents are all optional — folded by default so they never read as a
            wall of extra tasks; the student opens it only if they have more to add. A programme
            MAY promote one to required; the card then carries the marker inside the fold. */}
        <CollapsibleSection
          tone="optional"
          title={t('scholarship.docs.section.other.title')}
          summary={t('scholarship.docs.section.other.note')}
          openLabel={t('scholarship.docs.add')}
          hideLabel={t('scholarship.docs.hide')}
        >
          <div className="space-y-3">
            {otherDocs.map((dt) => (
              <div key={dt}>{card(dt, { required: docState(dt) === 'required' })}</div>
            ))}
          </div>
        </CollapsibleSection>
      </section>
      )}

      {error && <p className="text-critical-600 text-sm">{error}</p>}

      {Confirm && removing && (
        <Confirm name={removing.original_filename || t(`scholarship.docs.type.${removing.doc_type}`)}
          busy={deleting} onCancel={() => setRemoving(null)} onConfirm={() => void deleteNow(removing.id)} />
      )}
    </div>
  )
}
