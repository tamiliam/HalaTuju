'use client'

/**
 * THE DOCUMENTS DRAWER — every document on file, grouped by the FACT it carries, with the
 * income route's compulsory slots drawn as Missing placeholders when nothing fills them.
 *
 * ⚠ Lifted out of `view.tsx` whole at code health H14. Every line below is the line it was.
 */
import {
  groupDocumentsByFact,
  groupRequiredRows,
  type RequiredDocRow,
  schoolLeavingValues,
  incomeSubSections,
  docIconFor,
  earnerMemberFor,
  viewerKind,
  type IncomeSlot,
} from '@/lib/officerCockpit'
import { useState } from 'react'
import type { AdminScholarshipDetail, AdminApplicantDocument, UploadSlot } from '@/lib/admin-api'
import type { ViewerDoc } from '@/components/DocViewer'

import { billChecksFor } from '@/lib/billChecks'
import { INCOME_DOC_TYPES } from '@/lib/incomeChecks'
import { PILL_STATE, STATE_COLOURS } from '@/lib/docChips'
import { DocPill } from '@/components/DocChip'

import { missingHigherKind, type T } from './shared'
import { AllowMoreRow, liveSlotKeys, missingLines, slotForDoc, slotKey, slotsForMissing, useAllowMoreSlots } from './AllowMoreRow'
import { OtherUploadSlots, otherSlots, slotName } from './AllowMoreOther'   // TD-1315
import { LazyAllowMoreDialog } from './LazyAllowMoreDialog'   // #90 bundle trim
import { PHONE_PILL_SM, PHONE_PILL_XS } from '@/lib/phonePill'   // pills on a phone (Mobile M8)
import { ACADEMIC_DOC_TYPES } from '@/lib/docCategory'
import { ChipLine, DocTimes, NotesIcon, drawerChips, drawerPill } from './docChipRow'

/** The AI's free-text warnings for a document (any type), blanks dropped. Counted on the row, read in the Checks panel (TD-817). */
const warningsOf = (d: AdminApplicantDocument): string[] =>
  // A slip recognised as a higher result: its SPM read warnings stay hidden (fe48cd362, #388).
  d.academic_check?.higher_kind ? [] : (Array.isArray(d.vision_fields?.warnings) ? d.vision_fields!.warnings! : []).filter((w) => typeof w === 'string' && w.trim())

/** Family list P5: the served `archived_earners` (papers of a person NOT on the family list), declared here
 *  because `admin-api/applications.ts` is at its line limit. Absent (an older api) = nothing archived. */
type ArchivedDetail = AdminScholarshipDetail & {
  archived_earners?: { role: string; name: string; document_ids?: number[] | null }[] | null
  /** Request #90 P2e: every required document, uploaded or not (declared here for the same reason). Absent = an older api. */
  required_doc_rows?: RequiredDocRow[] | null
}

export function DocumentsDrawer({ app, t, busy, canWrite, canGrantUploads, token, setViewerDoc, doReRunVision }: {
  app: AdminScholarshipDetail
  t: T
  busy: string
  /** The served `can_write` (POST-AWARD-CUT): Re-run is a write, so it shows only to who may write. */
  canWrite: boolean
  /** The served `can_grant_uploads` (TD-921 [H]): the Allow more uploads button and its slots exist only when true. */
  canGrantUploads?: boolean
  /** The admin's token, for the allow-more route only (a drawer outside the cockpit passes none and never calls it). */
  token?: string | null
  setViewerDoc: (doc: ViewerDoc | null) => void
  doReRunVision: (docId: number) => void
}) {
  const slots = useAllowMoreSlots(app.id, token, canGrantUploads === true)
  const [allowing, setAllowing] = useState<{ slot: UploadSlot; label: string } | null>(null)
  const required = groupRequiredRows((app as ArchivedDetail).required_doc_rows)
  const rowsServed = Array.isArray((app as ArchivedDetail).required_doc_rows)
  return (<>

      {/* ── Documents drawer — grouped by fact ────────────────────────────────── */}
      <div className="border-b border-ground-100 py-4 md:rounded-2xl md:border md:border-ground-200 md:bg-ground-0 md:p-5 md:shadow-sm">
        <div className="mb-3">
          <h2 className="text-base font-semibold tracking-tight text-ground-900">{t('admin.scholarship.docsDrawer.title')}{' '}
            {required.total > 0
              ? <span data-testid="uploaded-count">({t('admin.scholarship.docsDrawer.uploadedCount', { uploaded: String(required.uploaded), total: String(required.total) })})</span>
              : <>({app.documents.length})</>}</h2>
          <p className="text-xs text-ground-400">{t('admin.scholarship.docsDrawer.subtitle')}</p>
        </div>
        {(() => {
          const groups = groupDocumentsByFact(app.documents)
          const sectionKeys = ['identity', 'academic', 'pathway', 'income', 'additional', 'other'] as const
          // Standard, student-independent label per doc type (the actual filename is shown
          // muted in brackets below). parent_ic → "Mother's IC" etc. when the earner is known.
          const TYPE_KEYS = new Set(['ic', 'parent_ic', 'results_slip', 'offer_letter', 'str',
            'salary_slip', 'epf', 'income_support_doc', 'school_leaving_cert', 'semester_result',
            'water_bill', 'electricity_bill', 'birth_certificate', 'guardianship_letter',
            'statement_of_intent', 'photo', 'bank_statement', 'reference_letter', 'other'])
          // Income-earner docs are person-qualified from their slot ("Mother's STR proof",
          // "Father's salary slip"); the IC keeps its own possessive ("Mother's IC").
          // `income_support_doc` is here because it is that earner's INCOME EVIDENCE (2026-07-25's
          // fourth way), so it must read "Mother's income letter" like her payslip would — not a
          // bare type name that gives no clue whose income it proves.
          const INCOME_MEMBER_DOCS = new Set(['parent_ic', 'str', 'salary_slip', 'epf',
                                              'income_support_doc'])
          const docLabel = (d: AdminApplicantDocument) => {
            // A declaration or letter in the payslip slot: named for what it is, never as a payslip.
            if (d.is_income_declaration) {
              const m = earnerMemberFor(d.doc_type, d.household_member || '',
                app.income_route || '', app.income_earner || '')
              return m
                ? t('admin.scholarship.docsDrawer.incomeDeclarationOf', { member: t(`scholarship.docs.income.wizard.member.${m}`) })
                : t('admin.scholarship.docsDrawer.incomeDeclaration')
            }
            if (INCOME_MEMBER_DOCS.has(d.doc_type)) {
              const m = earnerMemberFor(d.doc_type, d.household_member || '',
                app.income_route || '', app.income_earner || '')
              const base = t(`admin.scholarship.docsDrawer.type.${d.doc_type}`)
              if (!m) return base
              const member = t(`scholarship.docs.income.wizard.member.${m}`)
              return d.doc_type === 'parent_ic'
                ? t('admin.scholarship.docsDrawer.parentIcOf', { member })
                : t('admin.scholarship.docsDrawer.ofMember', { member, doc: base })
            }
            // Third results route S3a: the higher-results upload is named by its kind ("STPM results").
            if (d.doc_type === 'higher_results') {
              return d.results_kind
                ? t(`admin.scholarship.docsDrawer.higherKind.${d.results_kind}`)
                : t('admin.scholarship.docsDrawer.type.higher_results')
            }
            return TYPE_KEYS.has(d.doc_type)
              ? t(`admin.scholarship.docsDrawer.type.${d.doc_type}`)
              : (d.original_filename || d.doc_type)
          }
          // Open the document in the in-cockpit viewer (embedded, never a download).
          const openViewer = (d: AdminApplicantDocument) => {
            if (!d.download_url) return
            // The income panel builder is its own chunk: fetched only for a salary slip, EPF, support document or STR page (the STR one is its own chunk too).
            const chips = drawerChips(d)
            const loadIncome = INCOME_DOC_TYPES.includes(d.doc_type)
              ? () => import('@/lib/incomePanel').then((m) => m.incomeChecksFor(d, app, chips))
              : d.doc_type === 'str' ? () => import('@/lib/strPanel').then((m) => m.strChecksFor(d, app, chips)) : undefined
            // The academic block (chip S5) is built inside the viewer's lazy chunk (no chunk of its own: a new
            // chunk grows every route's runtime): a results slip, higher results, semester result or school-leaving certificate.
            const academic = ACADEMIC_DOC_TYPES.includes(d.doc_type) ? { doc: d, app } : undefined
            const relationship = d.doc_type === 'birth_certificate' || d.doc_type === 'guardianship_letter' ? { doc: d, app } : undefined
            const offer = d.doc_type === 'offer_letter' ? { doc: d, app } : undefined
            // Chip Doc 7: an IC's Name and IC No are read only in the opened panel, never on the drawer row.
            const identity = d.doc_type === 'ic' || d.doc_type === 'parent_ic' ? { doc: d, app } : undefined
            setViewerDoc({
              label: docLabel(d), filename: d.original_filename || '', url: d.download_url,
              kind: viewerKind(d.content_type || '', d.original_filename || ''),
              checks: { chips, loadIncome, academic, relationship, offer, identity, pill: drawerPill(d), readAt: d.read_at, uploadedAt: d.uploaded_at ?? null,
                bill: billChecksFor(d, app), notes: warningsOf(d), docType: d.doc_type, visionError: d.vision_error },
            })
          }
          const subLabel = 'text-xs md:text-[10px] font-semibold uppercase tracking-widest text-ground-400 mb-1.5'
          // Placeholder label for a missing compulsory income doc (+ the member, salary route).
          const slotLabel = (docType: string, member: string) => slotName(docType, member, t)
          // `unusable` (TD-262) is a SERVED reason code: this document was offered as an earner's
          // income evidence and cannot carry it. The row still shows — the officer must see what
          // the family sent — with a red "not usable" line naming why, and the Missing row beside.
          const archivedIds = new Set<number>(((app as ArchivedDetail).archived_earners || []).flatMap((a) => a.document_ids || []))
          // TD-921 [H]: the first live row of a slot carries its limit line, button and trail (a replaced copy never does).
          // TD-1375: a row's slot is its own type, member and request code (`slotForDoc`, with the server's STR fold).
          const claimed = new Set<string>()
          // TD-1154: a slot no live copy carries (emptied at its limit) draws its line on its Missing row.
          const live = liveSlotKeys(slots.data, app.documents, app)
          const missingAllow = (docType: string, member: string | undefined, label: string) =>
            missingLines(slotsForMissing(slots.data, docType, member, app, live, claimed), docType, member, label, t)
              .map((l) => <AllowMoreRow key={slotKey(l.slot)} {...l} data={slots.data!} t={t}
                onAllow={() => setAllowing({ slot: l.slot, label: l.label })} />)
          const docRow = (d: AdminApplicantDocument, unusable = '') => {
            const p = drawerPill(d)
            const chips = drawerChips(d)
            return (
              <li key={d.id} className="flex items-start gap-2 py-2.5 md:rounded-lg md:border md:border-ground-100 md:p-2.5 md:hover:bg-ground-50">
                <span className={`shrink-0 mt-0.5 flex h-7 w-7 items-center justify-center rounded-md text-sm ${STATE_COLOURS[PILL_STATE[p]].badge}`} aria-hidden>
                  {docIconFor(d.doc_type)}
                </span>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    {d.download_url ? (
                      <button type="button" onClick={() => openViewer(d)}
                        title={t('admin.scholarship.docsDrawer.view')}
                        className="text-left text-sm font-medium text-ground-800 hover:text-primary-600 hover:underline truncate max-w-[200px] max-md:max-w-full max-md:whitespace-normal max-md:break-words max-md:min-h-11 max-md:min-w-11 max-md:inline-flex max-md:items-center max-md:justify-center">
                        {docLabel(d)} <span aria-hidden className="text-[10px] text-ground-400">↗</span>
                      </button>
                    ) : (
                      <span className="text-sm font-medium text-ground-800 truncate max-w-[200px] max-md:max-w-full max-md:whitespace-normal max-md:break-words">
                        {docLabel(d)}
                      </span>
                    )}
                    <DocPill pill={p} className={PHONE_PILL_SM}>{t(`admin.scholarship.docsDrawer.pill.${p}`)}</DocPill>
                    {archivedIds.has(d.id) && (
                      <span className="rounded bg-ground-100 px-1.5 py-0.5 text-xs text-ground-600" data-testid={`archived-${d.id}`}>
                        {t('admin.scholarship.familyAnswers.archived')}
                      </span>
                    )}
                    {/* No file link = the row cannot be opened, so the notes could not be read: no icon. */}
                    <NotesIcon count={d.download_url ? warningsOf(d).length : undefined} t={t} />
                    {/* Capture confidence: read deterministically (fixed labels) or by AI? Shown on
                        every read doc — field-extracted docs AND the identity ICs (read via the MyKad
                        OCR path). The stored `capture` tag wins; when absent (older extractions) the
                        default is doc-type-aware: an IC/parent_ic is deterministic Vision OCR → 'Exact',
                        everything else → 'AI' (the safe "please verify" label). So no read doc is ever
                        unlabelled, and a later Re-run stamps the precise tag. */}
                    {(d.vision_fields?.fields || d.doc_type === 'ic' || d.doc_type === 'parent_ic') && (() => {
                      const stored = d.vision_fields?.capture
                      // The stored tag always wins. When absent (older extractions), default by the
                      // doc type's PRIMARY read method: the deterministic-first types (a label/positional
                      // parser runs before any Gemini fallback) default to 'Exact'; the rest — read by
                      // Gemini — default to 'AI'. A Re-run stamps the precise tag either way.
                      const DETERMINISTIC_FIRST = ['ic', 'parent_ic', 'results_slip', 'birth_certificate', 'str', 'epf', 'school_leaving_cert']
                      const cap = stored === 'deterministic' ? 'deterministic'
                        : stored === 'ai' ? 'ai'
                        : stored === 'mixed' ? 'mixed'   // TD-320: identity exact, contribution AI
                        : DETERMINISTIC_FIRST.includes(d.doc_type) ? 'deterministic' : 'ai'
                      return (
                        <span
                          title={t(`admin.scholarship.docsDrawer.capture.${cap}.hint`)}
                          className={`rounded-full px-1.5 py-0.5 text-[9px] font-medium ${PHONE_PILL_XS} ${
                            cap === 'deterministic'
                              // A CATEGORY: how the value was produced — read deterministically, or
                              // derived by a model. Two kinds, so the neutral one keeps the ground
                              // and the other takes one swatch. Not a tone: "a model read this" is
                              // neither good news nor a warning, it is a provenance.
                              ? 'bg-ground-100 text-ground-500'
                              : 'bg-category-1-surface text-category-1-ink'}`}>
                          {t(`admin.scholarship.docsDrawer.capture.${cap}.label`)}
                        </span>
                      )
                    })()}
                  </div>
                  <DocTimes doc={d} t={t} />
                  <ChipLine chips={chips} t={t} />
                  {/* TD-157: a Singapore payslip is counted in ringgit — say at what, and at which rate. */}
                  {d.sgd_conversion && (
                    <p className="mt-0.5 text-xs md:text-[11px] text-ground-600" data-testid="sgd-conversion">
                      {t('admin.scholarship.docsDrawer.sgdConverted', d.sgd_conversion)}
                    </p>
                  )}
                  {(() => {
                    const slot = d.superseded_at ? null : slotForDoc(slots.data, d, app)
                    if (!slot || !slots.data || claimed.has(slotKey(slot))) return null
                    claimed.add(slotKey(slot))
                    return <AllowMoreRow slot={slot} data={slots.data} t={t} label={docLabel(d)} onAllow={() => setAllowing({ slot, label: docLabel(d) })} />
                  })()}
                  {unusable && (
                    <p className="text-xs md:text-[11px] font-medium text-critical-600 mt-0.5">
                      {t('admin.scholarship.docsDrawer.notUsable.label')}
                      {' — '}
                      {t(`admin.scholarship.docsDrawer.notUsable.reason.${unusable}`)}
                    </p>
                  )}
                  {/* School-leaving cert values (owner 2026-07-15): a middling or poor conduct rating
                      under the chips (the notes moved to the Checks panel, TD-817). The school name moved to the
                      opened Checks panel at chip S5 Phase D. */}
                  {(() => {
                    const vals = schoolLeavingValues(d)
                    return vals.length > 0 ? (
                      <p className="text-xs md:text-[11px] text-ground-500 mt-0.5">
                        {vals.map((v, i) => (
                          <span key={v.labelKey}>
                            {i > 0 && <span className="text-ground-300"> · </span>}
                            <span className="text-ground-400">{t(`admin.scholarship.docsDrawer.certValue.${v.labelKey}`)} </span>
                            {v.value}
                          </span>
                        ))}
                      </p>
                    ) : null
                  })()}
                  {/* Chip Sprint 2: a bill's holder name, the unrelated-name note, the water/electricity-only note
                      and its amount values moved to the opened Checks panel (`DocChecksPanel`); the drawer shows no
                      name or address. */}
                  {/* TD-817: the AI's free-text warnings and the school-leaving notes show only in the opened
                      document's Checks panel (a grey note icon with a count marks them here). */}
                </div>
                {canWrite && (
                  <div className="shrink-0 flex flex-col items-end gap-0.5 mt-0.5">
                    <button onClick={() => doReRunVision(d.id)} disabled={busy === 'vision'}
                      className="text-xs md:text-[11px] text-ground-500 hover:text-ground-700 hover:underline disabled:opacity-50 max-md:min-h-11 max-md:min-w-11 max-md:inline-flex max-md:items-center max-md:justify-center">
                      {busy === 'vision' ? t('common.loading') : t('admin.scholarship.docsDrawer.rerun')}
                    </button>
                  </div>
                )}
              </li>
            )
          }
          const placeholderRow = (s: IncomeSlot) => (
            <li key={`ph-${s.docType}-${s.member}`}
              className="flex items-center gap-2 py-2.5 md:rounded-lg md:border md:border-dashed md:border-ground-200 md:p-2.5">
              <span className="shrink-0 text-ground-300 text-base" aria-hidden>
                {s.docType === 'parent_ic' ? '🪪' : '📄'}
              </span>
              <div className="flex-1 min-w-0">
                <span className="text-sm font-medium text-ground-500">{slotLabel(s.docType, s.member)}</span>
                <span className="text-xs md:text-[11px] text-ground-400"> — {t('admin.scholarship.docsDrawer.notUploaded')}</span>
                {missingAllow(s.docType, s.member, slotLabel(s.docType, s.member))}
              </div>
              <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold bg-critical-100 text-critical-600 ${PHONE_PILL_SM}`}>
                {t('admin.scholarship.docsDrawer.pill.missing')}
              </span>
            </li>
          )
          // Request #90 P2e: a REQUIRED document the programme asks for. Missing = not on file (red);
          // Waiting = cannot be asked yet because the income route is not chosen (neutral).
          const INCOME_SLOT_TYPES = new Set(['str', 'parent_ic', 'income_evidence', 'birth_certificate', 'guardianship_letter'])
          const ODD_INCOME_TYPES = new Set(['str_needs_recipient_ic', 'income_document_unreadable', 'income_checking'])
          // #90 integration (P2e S2): our card check could not run (the gate's checks_unavailable) - a neutral Checking row.
          const SYSTEM_ROW_TYPES = new Set(['checks_unavailable'])
          // Review round 4 (B2, S1): why a copy on file is still Missing (the gate refuses it); an unknown reason reads 'refused'.
          const REFUSED_REASONS = new Set(['unreadable', 'not_household', 'str_wrong', 'not_approved', 'stale', 'not_this_year',
            'wrong_person', 'link', 'refused'])
          const requiredLabel = (r: RequiredDocRow) => (
            r.doc_type === 'income_proof' ? t('admin.scholarship.docsDrawer.routeNotChosen')
              : r.doc_type === 'str_needs_recipient_ic' && r.member
                ? t('admin.scholarship.docsDrawer.strRecipientIcOf', { member: t(`scholarship.docs.income.wizard.member.${r.member}`) })
              : r.doc_type === 'income_incomplete' || ODD_INCOME_TYPES.has(r.doc_type) || SYSTEM_ROW_TYPES.has(r.doc_type)
                ? t(`admin.scholarship.docsDrawer.type.${r.doc_type}`)
              : r.card === 'income' && r.member !== undefined && INCOME_SLOT_TYPES.has(r.doc_type) ? slotLabel(r.doc_type, r.member)
              : TYPE_KEYS.has(r.doc_type) || r.doc_type === 'higher_results' || r.doc_type === 'semester_result' || r.doc_type === 'income_evidence'
                ? t(`admin.scholarship.docsDrawer.type.${r.doc_type}`)
              : t('admin.scholarship.docsDrawer.otherRequired'))
          const requiredRow = (r: RequiredDocRow) => (
            <li key={`req-${r.card}-${r.doc_type}-${r.member || ''}`} data-testid={`required-${r.state}-${r.doc_type}${r.member ? `-${r.member}` : ''}`}
              className="flex items-center gap-2 py-2.5 md:rounded-lg md:border md:border-dashed md:border-ground-200 md:p-2.5">
              <span className="shrink-0 text-ground-300 text-base" aria-hidden>{r.doc_type === 'ic' ? '🪪' : '📄'}</span>
              <div className="flex-1 min-w-0">
                <span className="text-sm font-medium text-ground-500">{requiredLabel(r)}</span>
                <span className="text-xs md:text-[11px] text-ground-400"> — {r.state === 'waiting'
                  ? t('admin.scholarship.docsDrawer.routeNotChosenNote')
                  : r.state === 'checking' ? t('admin.scholarship.docsDrawer.stillChecking')
                  : r.reason === 'unapproved' ? t('admin.scholarship.docsDrawer.needsSigning')
                  : r.reason ? t(`admin.scholarship.docsDrawer.refused.${REFUSED_REASONS.has(r.reason) ? r.reason : 'refused'}`)
                  : t('admin.scholarship.docsDrawer.notUploaded')}</span>
                {r.state === 'missing' && missingAllow(r.doc_type, r.member, requiredLabel(r))}
              </div>
              <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${r.state === 'waiting' || r.state === 'checking' ? 'bg-ground-100 text-ground-600' : 'bg-critical-100 text-critical-600'} ${PHONE_PILL_SM}`}>
                {t(`admin.scholarship.docsDrawer.pill.${r.state === 'waiting' ? 'waiting' : r.state === 'checking' ? 'checking' : 'missing'}`)}
              </span>
            </li>
          )
          return (
            // Fixed-height, scrollable FROM md: a long document list (11+) no longer pushes the
            // rest of the cockpit down — the header stays put and the groups scroll. ⚠ NOT on a phone
            // (Mobile M6b): a scroll box inside a scrolling page traps the thumb, so there the list runs
            // in the page. `relative`: the chips' sr-only words are position:absolute; without a positioned
            // box here they escape the scroll box and grow the PAGE on desktop (owner, case 196, 11 Dec).
            <div className="relative space-y-4 md:max-h-[28rem] md:overflow-y-auto md:pr-1" data-docs-list>
              {sectionKeys.map((key) => {
                const docs = groups[key]
                if (key === 'income') {
                  // Income splits into STR ROUTE / SALARY ROUTE / UTILITY sub-sections. STR is
                  // shown only on the STR route with an STR doc; SALARY + UTILITY always (when
                  // they have content). A missing compulsory slot renders a "Missing" placeholder.
                  const sub = incomeSubSections(app, docs)
                  const subHead = 'text-xs md:text-[9px] font-semibold uppercase tracking-wider text-ground-300 mb-1 mt-2'
                  const subSection = (headKey: string, all: IncomeSlot[]) => {
                    // With the rows served, a Missing slot is drawn from them (the gate's own list), not from here.
                    const slots = rowsServed ? all.filter((s) => s.doc) : all
                    return (
                    slots.length === 0 ? null : (
                      <div key={headKey}>
                        <p className={subHead}>{t(`admin.scholarship.docsDrawer.group.${headKey}`)}</p>
                        <ul className="max-md:divide-y max-md:divide-ground-100 md:space-y-1.5">
                          {slots.map((s) => (s.doc ? docRow(s.doc, s.unusable) : placeholderRow(s)))}
                        </ul>
                      </div>
                    )
                    )
                  }
                  // Waiting (route not chosen) and a REQUIRED bill not on file (Missing) are drawn as required rows.
                  const waiting = required.by.income.filter((r) => r.state !== 'uploaded')
                  if (docs.length === 0 && !sub.str && sub.salary.length === 0 && sub.utility.length === 0 && waiting.length === 0) return null
                  return (
                    <div key={key}>
                      <p className={subLabel}>{t('admin.scholarship.docsDrawer.group.income')}</p>
                      {waiting.length > 0 && <ul className="max-md:divide-y max-md:divide-ground-100 md:space-y-1.5">{waiting.map(requiredRow)}</ul>}
                      {sub.str && subSection('incomeStr', sub.str)}
                      {subSection('incomeSalary', sub.salary)}
                      {subSection('incomeUtility', sub.utility)}
                    </div>
                  )
                }
                // The higher-results slot the served Academic fact says is missing (S3, and #388's
                // pre-S3 submissions that owe them) — a Missing row like a compulsory income slot.
                const higherMissing = key === 'academic' ? missingHigherKind(app) : null
                // Required and not on file. The higher-results Missing row above already names the
                // academic one when the served Academic fact says so, so it is not drawn twice.
                // Only the higher-results row is dropped: a Missing SPM slip beside it is still drawn (review round 4, B1).
                const reqMissing = required.by[key].filter((r) => r.state !== 'uploaded' && r.state !== 'waiting'
                  && !(key === 'academic' && higherMissing !== null && r.doc_type === 'higher_results'))
                if (docs.length === 0 && higherMissing === null && reqMissing.length === 0) return null
                return (
                  <div key={key}>
                    <p className={subLabel}>{t(`admin.scholarship.docsDrawer.group.${key}`)}</p>
                    <ul className="max-md:divide-y max-md:divide-ground-100 md:space-y-1.5">
                      {higherMissing !== null && (
                        <li key="ph-higher" data-testid="higher-missing"
                          className="flex items-center gap-2 py-2.5 md:rounded-lg md:border md:border-dashed md:border-ground-200 md:p-2.5">
                          <span className="shrink-0 text-ground-300 text-base" aria-hidden>📄</span>
                          <div className="flex-1 min-w-0">
                            <span className="text-sm font-medium text-ground-500">
                              {higherMissing ? t(`admin.scholarship.docsDrawer.higherKind.${higherMissing}`)
                                : t('admin.scholarship.docsDrawer.type.higher_results')}
                            </span>
                            <span className="text-xs md:text-[11px] text-ground-400"> — {t('admin.scholarship.docsDrawer.notUploaded')}</span>
                            {missingAllow('higher_results', '', higherMissing ? t(`admin.scholarship.docsDrawer.higherKind.${higherMissing}`)
                              : t('admin.scholarship.docsDrawer.type.higher_results'))}
                          </div>
                          <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold bg-critical-100 text-critical-600 ${PHONE_PILL_SM}`}>
                            {t('admin.scholarship.docsDrawer.pill.missing')}
                          </span>
                        </li>
                      )}
                      {reqMissing.map(requiredRow)}
                      {docs.map((d) => docRow(d))}
                    </ul>
                  </div>
                )
              })}
              {/* TD-1315: served slots no row above drew (read after every group has claimed its own). */}
              <OtherUploadSlots slots={otherSlots(slots.data, live, claimed)} items={app.resolution_items} data={slots.data} t={t}
                onAllow={(slot, label) => setAllowing({ slot, label })} />
              {/* Phase 2: replaced documents — version history, muted, kept out of every fact
                  group so a superseded doc never reads as a live verification input. */}
              {groups.superseded.length > 0 && (
                <div key="superseded" className="pt-2 mt-2 border-t border-ground-100">
                  <p className={subLabel}>{t('admin.scholarship.docsDrawer.group.superseded')}</p>
                  <ul className="max-md:divide-y max-md:divide-ground-100 md:space-y-1.5 opacity-60">{groups.superseded.map((d) => docRow(d))}</ul>
                </div>
              )}
              {app.documents.length === 0 && required.by.identity.length + required.by.academic.length + required.by.pathway.length + required.by.income.length + required.by.additional.length + required.by.other.length === 0 && (
                <p className="text-sm text-ground-400">{t('admin.scholarship.none')}</p>
              )}
            </div>
          )
        })()}
      </div>

      {allowing && slots.data && (
        <LazyAllowMoreDialog appId={app.id} token={token} slot={allowing.slot} data={slots.data} label={allowing.label} t={t}
          onClose={() => setAllowing(null)}
          onDone={() => { setAllowing(null); void slots.reload() }} />
      )}
  </>)
}
