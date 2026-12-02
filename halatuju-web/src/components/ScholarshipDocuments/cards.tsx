'use client'

/**
 * THE DOCUMENT CARD AND ITS FURNITURE — the upload trigger, the file chip, the "done" collapse,
 * the single-document card and the income-proof card.
 *
 * ⚠ MOVED OUT OF `ScholarshipDocuments.tsx` WHOLE at code health H14. These draw the card; the
 * checklists that go inside it are `./checklists.tsx` and `./checklistsPathway.tsx`.
 */
import { useState, type ReactNode } from 'react'
import type { ApplicantDocument } from '@/lib/api'
import { INCOME_PROOF_TYPES, docFileLayout, formatFileSize } from '@/lib/scholarship'
import { replaceLimitKey, replacesLeft } from '@/lib/documentReplace'
import DocumentHelpCoach from '../DocumentHelpCoach'

import {
  ICChecklist,
  IncomeIcChecklist,
  IncomeProofChecklist,
  UtilityChecklist,
  GenuinenessNote,
  genuinenessNoteKey,
  StrChecklist,
  BcChecklist,
  GuardianshipChecklist,
  AcademicChecklist,
  ACADEMIC_TYPES,
} from './checklists'
import { OfferLetterChecklist, ServedSoftChips, SupportingDocChip } from './checklistsPathway'
import { servedChips } from './servedChips'
import { LazyHigherDetails, LazyKindLine, LazySlipHigherNote } from './LazyHigherResults'
import { DocSample } from '@/components/DocSample'
import { docDone } from './docDone'

// Busy/filter key for a doc card. Salary-route income docs are scoped to a household
// member, so two members' salary slips don't share one busy spinner or file list.
// member '' → just the doc type (backward-compatible with every non-income card).
export function docKey(docType: string, member = ''): string {
  return member ? `${docType}:${member}` : docType
}

// ── Shared sub-components ─────────────────────────────────────────────────

// Accept images + PDF only (TD-080) — the rule moved to the leaf `@/lib/uploadCheck` (Mobile M4) so
// the Action Centre refuses the same files before uploading them; re-exported for existing imports.
export { isAcceptedUpload } from '@/lib/uploadCheck'

// Mobile M4: the trigger is a BUTTON, never a 20 px text link — `primary` (the empty card: the camera
// glyph, full width, 48 px) or `outline` (Replace, 44 px). The phone's own chooser opens: on an iPhone
// it offers Take Photo, Photo Library or Choose File. Never `capture` — that forces the camera and
// would refuse the PDF a student downloaded.
const TRIGGER_FACE = {
  primary: 'min-h-12 w-full bg-brand-fill text-brand-fill-ink font-semibold hover:bg-brand-fill-hover',
  outline: 'min-h-11 border border-brand-shape text-primary-600 font-medium hover:bg-primary-50',
} as const

function UploadTrigger({
  docType,
  busy,
  onUpload,
  label,
  variant = 'outline',
}: {
  docType: string
  busy: boolean
  onUpload: (docType: string, file: File) => void
  label: string
  variant?: keyof typeof TRIGGER_FACE
}) {
  return (
    <label className={`inline-flex cursor-pointer items-center justify-center gap-2 rounded-xl px-4 text-sm focus-within:ring-2 focus-within:ring-info-500 ${TRIGGER_FACE[variant]} ${busy ? 'opacity-50' : ''}`}>
      {variant === 'primary' && (
        <svg className="h-5 w-5 shrink-0" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24" aria-hidden>
          <path strokeLinecap="round" strokeLinejoin="round" d="M3 8h3l2-3h8l2 3h3v11H3z" /><circle cx="12" cy="13" r="3.5" />
        </svg>
      )}
      {label}
      <input
        type="file"
        // Accept photos + PDFs (scan-to-PDF, EPF/payslip downloads). A hint only —
        // the backend allowlist is the real guard (TD-080). Excludes video/junk.
        accept="image/*,application/pdf,.pdf"
        // `sr-only`, NOT `hidden`: several Android browsers refuse to open the
        // native file picker for a display:none input triggered via its label.
        // sr-only keeps the input rendered (just visually hidden) so the picker
        // reliably opens — matching the Funding step's sr-only radio pills.
        className="sr-only"
        disabled={busy}
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) onUpload(docType, f)
          e.target.value = ''
        }}
      />
    </label>
  )
}

// An uploaded file as one tidy bordered row (icon + name + size, the name opening the file), with
// its actions as full-width 44 px buttons underneath (Mobile M4). THE one file presentation for
// every document card — `onUpload` omitted (a card holding more than one file) simply drops
// Replace, so the rows still look the same.
function FileChip({
  doc,
  docType,
  busy,
  onUpload,
  onDelete,
  t,
}: {
  doc: ApplicantDocument
  docType: string
  busy: boolean
  onUpload?: (docType: string, file: File) => void
  onDelete?: (id: number) => void   // omitted once documents are locked (H5): the file shows, nothing changes it
  t: (key: string, params?: Record<string, string>) => string
}) {
  // H6: a slot takes the first upload and 3 replaces, every upload counted by the server (a copy that
  // needs a fix too, Remove included); after that the button gives way to one plain line until a
  // person asks again (before consent, up to four more while the copy holds the consent gate; a slot
  // shut before consent names support). `replaces_left` / `replace_support` are the server's own answers.
  const left = replacesLeft(doc)
  const canReplace = !!onUpload && left > 0
  return (
    <div>
    <div className="flex min-h-11 items-center md:rounded-lg md:border md:border-ground-200 md:bg-ground-50/60 md:px-3 md:py-2">
      <span className="flex min-w-0 items-center gap-2 text-sm text-ground-600">
        <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0 text-primary-600" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
          <path strokeLinecap="round" strokeLinejoin="round" d="M7 3h7l5 5v13a1 1 0 01-1 1H7a1 1 0 01-1-1V4a1 1 0 011-1z" />
          <path strokeLinecap="round" strokeLinejoin="round" d="M14 3v5h5" />
        </svg>
        <span className="truncate">
          {doc.download_url ? (
            <a href={doc.download_url} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center text-primary-600 hover:underline">
              {doc.original_filename || doc.doc_type}
            </a>
          ) : (
            doc.original_filename || doc.doc_type
          )}
          {doc.size ? <span className="text-ground-400"> · {formatFileSize(doc.size)}</span> : null}
        </span>
      </span>
    </div>
      {/* Mobile M4: two full-width 44 px buttons, never 20 px links side by side. Remove ASKS first
          (the parent's confirm sheet) and is off while this card uploads. */}
      {onDelete && (
      <div className={`mt-2 grid gap-2 ${canReplace ? 'grid-cols-2' : 'grid-cols-1'}`}>
        {canReplace && onUpload && (
          <UploadTrigger docType={docType} busy={busy} onUpload={onUpload}
            label={busy ? t('scholarship.docs.uploading') : t('scholarship.docs.replace')} />
        )}
        <button type="button" onClick={() => onDelete(doc.id)} disabled={busy}
          className="inline-flex min-h-11 items-center justify-center rounded-xl border border-critical-200 px-4 text-sm font-medium text-critical-600 hover:bg-critical-50 disabled:opacity-50">
          {t('scholarship.docs.remove')}
        </button>
      </div>
      )}
      {onDelete && onUpload && (
        <p className="mt-2 text-sm text-ground-600">
          {left === 0 ? t(replaceLimitKey(doc))
            : t(left === 1 ? 'documentsTab.actionCentre.replacesLeftOne' : 'documentsTab.actionCentre.replacesLeft', { n: String(left) })}
        </p>
      )}
    </div>
  )
}
// ── "Done" collapse ───────────────────────────────────────────────────────
// A finished document folds to a calm green summary (title + a word of reassurance),
// re-openable on tap. It collapses ONLY when genuinely finished: a verified doc reads
// all-green, or an unverifiable optional (photo / statement of intent) is simply
// uploaded. Anything amber / red / pending / suspect stays OPEN so the student still
// sees what needs doing. Income-cluster docs are excluded at the call site (the shared
// cluster coach speaks across them) via `suppressCoach`.

// ── Collapsible section ───────────────────────────────────────────────────
// Folds a whole stage behind a summary so the Documents tab never reads as a wall of
// uploads. `tone='done'` = a green, reassuring header (a finished stage); `tone='optional'`
// = a quiet dashed shell the student opens only if they have more to add. Nothing REQUIRED
// and unmet is ever put behind one — only finished or genuinely-optional stages.

export function CollapsibleSection({
  tone,
  title,
  summary,
  defaultOpen = false,
  openLabel,
  hideLabel,
  children,
}: {
  tone: 'done' | 'optional'
  title: ReactNode
  summary: string
  defaultOpen?: boolean
  openLabel: string
  hideLabel: string
  children: ReactNode
}) {
  const [open, setOpen] = useState(defaultOpen)
  const done = tone === 'done'
  return (
    <div className={`rounded-lg border overflow-hidden ${done ? 'border-positive-200' : 'border-dashed border-ground-200'}`}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className={`flex w-full items-center gap-3 px-3 py-2.5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-positive-500 ${
          done ? (open ? 'bg-positive-50' : 'bg-positive-50/70') : 'bg-ground-50/60'}`}
      >
        <span aria-hidden className={`grid h-5 w-5 shrink-0 place-items-center rounded-full ${
          done ? 'bg-positive-fill text-positive-fill-ink' : 'border border-ground-200 bg-ground-100 text-ground-400'}`}>
          {done ? (
            <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth={3}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
            </svg>
          ) : (
            <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth={2.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 5v14M5 12h14" />
            </svg>
          )}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium text-ground-800">{title}</span>
          <span className={`mt-0.5 block text-xs ${done ? 'text-positive-700' : 'text-ground-500'}`}>{summary}</span>
        </span>
        <span className="shrink-0 text-xs font-medium text-ground-400">{open ? hideLabel : openLabel}</span>
        <svg aria-hidden viewBox="0 0 24 24" className={`h-4 w-4 shrink-0 text-ground-400 transition-transform ${open ? 'rotate-180' : ''}`} fill="none" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M6 9l6 6 6-6" />
        </svg>
      </button>
      {open && <div className={`border-t p-3 ${done ? 'border-positive-100' : 'border-ground-100'}`}>{children}</div>}
    </div>
  )
}

// ── Single-type upload card ───────────────────────────────────────────────

// Chip S9 B2: which checklist draws which document, and the check object it needs (the chips come from the server).
const CHECKLIST: Record<string, [keyof ApplicantDocument, (p: { doc: ApplicantDocument; t: (key: string) => string }) => ReactNode]> = {
  offer_letter: ['pathway_check', OfferLetterChecklist], parent_ic: ['income_ic_check', IncomeIcChecklist],
  salary_slip: ['income_proof_check', IncomeProofChecklist], epf: ['income_proof_check', IncomeProofChecklist],
  str: ['str_check', StrChecklist], water_bill: ['utility_check', UtilityChecklist], electricity_bill: ['utility_check', UtilityChecklist],
  birth_certificate: ['bc_check', BcChecklist], guardianship_letter: ['guardianship_check', GuardianshipChecklist],
}
// These Type chips carry the plain genuineness note, so no second note under them (chip Sprints 2-5).
const TYPE_CARRIES_NOTE = new Set(['water_bill', 'electricity_bill', 'salary_slip', 'epf', 'str'])

/**
 * WHICH CHECKLIST A DOCUMENT GETS, exported so the jest parity test renders THIS, not a copy. The FIRST
 * read IC on a card gets `ICChecklist` (in `SingleDocCard`); every other document comes here. It draws ONLY
 * the chips the server served (chip S9 B2); none served = no checks block and no pill.
 * `lazyHigher` false leaves the two lazy higher-results components out (a test without a token).
 */
export function DocChecks({ doc: d, t, token, onChanged, lazyHigher = true }: {
  doc: ApplicantDocument
  t: (key: string, vars?: Record<string, string>) => string
  token: string | null; onChanged?: () => void; lazyHigher?: boolean
}) {
  const chips = servedChips(d)
  const has = (k: string) => chips.some((c) => c.key === k)
  // An academic document draws its SERVED chips (any list, even a lone Type chip); a not-read one whose
  // server sends the supporting chip keeps today's chip and note.
  const served = ACADEMIC_TYPES.includes(d.doc_type) && chips.length > 0 && !has('assist') && !has('match')
  const [field, Checklist] = CHECKLIST[d.doc_type] ?? []
  const own = !!Checklist && chips.length > 0 && !!d[field]
  // A checklist type the server sent no chips for draws nothing at all (no chip, no note): the server
  // serves these types' chips and notes itself, and the checklist rows have no value-only drawing.
  const bare = !!Checklist && chips.length === 0
  const lazyOwn = (d.doc_type === 'results_slip' && d.academic_check) || (d.doc_type === 'higher_results' && d.higher_check)
  const noteKey = genuinenessNoteKey(d.authenticity?.doc_seen, d.doc_type, d.authenticity?.status ?? '')
  // The birth certificate's Type chip carries the plain note (a sample copy stays); the offer letter's gives way to the offer note.
  const typeNote = own && has('type') && (d.doc_type === 'birth_certificate' ? noteKey === 'scholarship.docs.genuineness.note'
    : d.doc_type === 'offer_letter' && /genuineness\.offer(Suspect|NotOffer)$/.test(noteKey))
  return (
    <>
    {served && <AcademicChecklist doc={d} t={t} />}
    {lazyHigher && d.doc_type === 'results_slip' && d.academic_check?.higher_kind ? (
      <LazySlipHigherNote doc={d} chk={d.academic_check} token={token} onChanged={onChanged} />
    ) : lazyHigher && d.doc_type === 'higher_results' && d.higher_check ? (
      <LazyHigherDetails doc={d} chk={d.higher_check} token={token} onChanged={onChanged} />
    ) : null}
    {served || lazyOwn || bare ? null : own ? <Checklist doc={d} t={t} /> : d.doc_type === 'ic' ? <SupportingDocChip doc={d} t={t} /> : <ServedSoftChips doc={d} t={t} />}
    {served || bare || !(own || lazyOwn || d.doc_type === 'ic') || (own && TYPE_CARRIES_NOTE.has(d.doc_type)) || typeNote ? null : <GenuinenessNote doc={d} t={t} />}
    </>
  )
}

export function SingleDocCard({
  docType,
  docs,
  busyKeys,
  onUpload,
  onDelete,
  t,
  token,
  lang,
  showVisionChip = false,
  required = false,
  helpOverride,
  titleOverride,
  member = '',
  legacyBlank = false,
  suppressCoach = false,
  higherKind,
  higherSpmOnly = false,
  onChanged,
  locked = false,
}: {
  docType: string
  docs: ApplicantDocument[]
  busyKeys: ReadonlySet<string>
  onUpload: (docType: string, file: File, member?: string) => void
  onDelete: (id: number) => void
  t: (key: string) => string
  token: string | null
  lang: string
  showVisionChip?: boolean
  required?: boolean
  helpOverride?: string
  titleOverride?: string
  member?: string
  // Slot model (TD-115): an STR earner's income doc may carry the legacy blank tag during the
  // backfill — show it under the earner's card too (uploads still tag the earner).
  legacyBlank?: boolean
  // Income cluster docs suppress their per-file coach — one cluster coach speaks for them.
  suppressCoach?: boolean
  // Third results route S3a: the higher-results card's read-only "Type of results" (results held).
  higherKind?: string
  // …and, for an SPM-only holder bound for a degree, why the card is required (owner ruling).
  higherSpmOnly?: boolean
  // A card action that changed the documents server-side (the higher card's "Move it …").
  onChanged?: () => void
  // H5: the interview stage has started (the server's `lock`, minus the types it still asks for) — no
  // Upload, Replace or Remove; the card says why. The server refuses anyway (409 documents_locked).
  locked?: boolean
}) {
  const [open, setOpen] = useState(false)
  // Busy is PER CARD (Mobile M4): two uploads at once each keep their own "Uploading…".
  const busy = busyKeys.has(docKey(docType, member))
  // Member-scoped income docs match on the (type, member) pair so each earner's card shows only
  // their file; STR cards also accept the legacy untagged copy during the slot backfill.
  const existing = docs.filter((d) => d.doc_type === docType
    && ((d.household_member || '') === member || (legacyBlank && !(d.household_member || ''))))
  const visionDoc = showVisionChip ? existing.find((d) => d.vision_run_at) : null
  const onPick = (dt: string, f: File) => onUpload(dt, f, member)

  // Collapse to a green "done" summary once finished — but never mid-upload (show the
  // full card so the "Uploading…" state is visible), and never for income-cluster docs.
  const doneDoc = docType === 'ic' ? (visionDoc ?? existing[0]) : existing[0]
  const done = !suppressCoach && existing.length > 0 && !busy && docDone(docType, doneDoc)
  // One file → the tidy chip with Replace + Remove inside it; more than one (an STR earner's
  // legacy untagged copy beside the tagged one) → the list, Replace back in the header. No doc
  // type is exempt — see `docFileLayout`.
  const layout = docFileLayout(existing.length)

  const title = (
    <>
      {titleOverride ?? t(`scholarship.docs.type.${docType}`)}
      {required && <span className="text-critical-600"> *</span>}
    </>
  )

  // The uploaded file(s) — the same bordered row either way; only Replace's home differs.
  const fileBlock = layout === 'chip' ? (
    <div className="mt-2">
      <FileChip doc={existing[0]} docType={docType} busy={busy} onUpload={locked ? undefined : onPick} onDelete={locked ? undefined : onDelete} t={t} />
    </div>
  ) : layout === 'list' ? (
    <ul className="mt-2 space-y-1">
      {existing.map((d) => (
        <li key={d.id}>
          <FileChip doc={d} docType={docType} busy={busy} onDelete={locked ? undefined : onDelete} t={t} />
        </li>
      ))}
    </ul>
  ) : null

  // The per-type fact checklists + coach — everything below the file row. Shared by both
  // the normal and the collapsed-"done" layouts.
  const checks = (
    <>
      {visionDoc && (
        <>
          <ICChecklist doc={visionDoc} t={t} />
          {!suppressCoach && <DocumentHelpCoach doc={visionDoc} token={token} t={t} lang={lang} />}
        </>
      )}
      {existing.filter((d) => d !== visionDoc).map((d) => (
        <div key={`m${d.id}`}>
          <DocChecks doc={d} t={t} token={token} onChanged={onChanged} />
          {!suppressCoach && <DocumentHelpCoach doc={d} token={token} t={t} lang={lang} />}
        </div>
      ))}
    </>
  )

  // ── Collapsed "done" card: green summary, tap to reveal the detail. ──
  if (done) {
    return (
      <div className="rounded-lg border border-positive-200 overflow-hidden" data-doc-card={docType}>
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className={`flex w-full items-center gap-3 px-3 py-2.5 text-left ${open ? 'bg-positive-50' : 'bg-positive-50/70'} focus:outline-none focus-visible:ring-2 focus-visible:ring-positive-500`}
        >
          <span aria-hidden className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-positive-fill text-positive-fill-ink">
            <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth={3}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
            </svg>
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-sm font-medium text-ground-800">{title}</span>
            <span className="mt-0.5 block text-xs text-positive-700">{t(`scholarship.docs.done.${docType}`)}</span>
          </span>
          <span className="shrink-0 text-xs font-medium text-ground-400">
            {open ? t('scholarship.docs.hide') : t('scholarship.docs.view')}
          </span>
          <svg aria-hidden viewBox="0 0 24 24" className={`h-4 w-4 shrink-0 text-ground-400 transition-transform ${open ? 'rotate-180' : ''}`} fill="none" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M6 9l6 6 6-6" />
          </svg>
        </button>
        {open && (
          <div className="border-t border-positive-100 p-3">
            <p className="text-xs text-ground-500">{helpOverride ?? t(`scholarship.docs.help.${docType}`)}</p>
            <DocSample docType={docType} kind={higherKind} />
            {fileBlock}
            {checks}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="py-3 md:rounded-lg md:border md:p-3" data-doc-card={docType}>
      <div className="flex items-start justify-between gap-2">
        <div>
          <span className="text-sm font-medium text-ground-800">{title}</span>
          <p className="text-xs text-ground-500 mt-0.5">
            {helpOverride ?? t(`scholarship.docs.help.${docType}`)}
          </p>
          {higherKind !== undefined && <LazyKindLine kind={higherKind} spmOnly={higherSpmOnly} />}
          <DocSample docType={docType} kind={higherKind} />
        </div>
      </div>
      {fileBlock}
      {/* With one file, Replace lives under it (beside Remove). Otherwise ONE full-width button: CHOOSE a
          first file (the big camera-friendly one), or Replace when the card holds more than one. */}
      {locked && <p className="mt-3 text-sm text-ground-600">{t('documentsTab.lockedNote')}</p>}
      {layout !== 'chip' && !locked && !(existing.length > 0 && existing.every((d) => replacesLeft(d) === 0)) && (
        <div className="mt-3 flex">
          <UploadTrigger
            docType={docType}
            busy={busy}
            onUpload={onPick}
            variant={existing.length > 0 ? 'outline' : 'primary'}
            label={
              busy
                ? t('scholarship.docs.uploading')
                : existing.length > 0
                ? t('scholarship.docs.replace')
                : t('documentsTab.card.choose')
            }
          />
        </div>
      )}
      {checks}
    </div>
  )
}

// ── Combined income-proof card ────────────────────────────────────────────

export function IncomeProofCard({
  docs,
  busyKeys,
  onUpload,
  onDelete,
  t,
  token,
  lang,
  locked = false,
}: {
  docs: ApplicantDocument[]
  busyKeys: ReadonlySet<string>
  onUpload: (docType: string, file: File) => void
  onDelete: (id: number) => void
  t: (key: string) => string
  token: string | null
  lang: string
  /** H5: documents are locked: files show, nothing uploads or is removed; the card says why. */
  locked?: boolean
}) {
  const incomeTypes = [...INCOME_PROOF_TYPES] as string[]
  const existing = docs.filter((d) => incomeTypes.includes(d.doc_type))
  const [activeType, setActiveType] = useState<string>(INCOME_PROOF_TYPES[0])
  const busy = busyKeys.has(activeType)

  return (
    <div className="py-3 md:rounded-lg md:border md:p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="flex-1">
          <span className="text-sm font-medium text-ground-800">
            {t('scholarship.docs.income.title')}
          </span>
          <p className="text-xs text-ground-500 mt-0.5">
            {t('scholarship.docs.help.income')}
          </p>
          {/* Type selector */}
          <div className="flex flex-wrap gap-2 mt-2">
            {INCOME_PROOF_TYPES.map((dt) => (
              <button
                key={dt}
                type="button"
                onClick={() => setActiveType(dt)}
                className={`min-h-11 text-sm px-3 rounded-lg border transition-colors ${
                  activeType === dt
                    ? 'bg-brand-fill text-brand-fill-ink border-primary-600'
                    : 'text-ground-600 border-ground-300 hover:border-primary-400'
                }`}
              >
                {t(`scholarship.docs.type.${dt}`)}
              </button>
            ))}
          </div>
          <DocSample docType={activeType} />
        </div>
      </div>
      {!locked && (
        <div className="mt-3 flex">
          <UploadTrigger
            docType={activeType}
            busy={busy}
            onUpload={onUpload}
            variant="primary"
            label={
              busy ? t('scholarship.docs.uploading') : t('documentsTab.card.choose')
            }
          />
        </div>
      )}
      {locked && <p className="mt-3 text-sm text-ground-600">{t('documentsTab.lockedNote')}</p>}
      {existing.length > 0 && (
        <ul className="mt-2 space-y-1">
          {existing.map((d) => (
            <li key={d.id}>
              <div className="flex items-center justify-between text-sm text-ground-600">
                <span className="truncate">
                  <span className="text-ground-400 text-xs mr-1">
                    [{t(`scholarship.docs.type.${d.doc_type}`)}]
                  </span>
                  {d.download_url ? (
                    <a
                      href={d.download_url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-primary-600 hover:underline"
                    >
                      {d.original_filename || d.doc_type}
                    </a>
                  ) : (
                    d.original_filename || d.doc_type
                  )}
                  {d.size ? (
                    <span className="text-ground-400"> · {formatFileSize(d.size)}</span>
                  ) : null}
                </span>
                {!locked && (
                  <button
                    type="button"
                    onClick={() => onDelete(d.id)}
                    className="ml-2 inline-flex min-h-11 shrink-0 items-center rounded-xl border border-critical-200 px-3 text-sm font-medium text-critical-600 hover:bg-critical-50"
                  >
                    {t('scholarship.docs.remove')}
                  </button>
                )}
              </div>
              {/* PARKED (TD-856): the web-computed chip, kept until the owner rules */}
              <SupportingDocChip doc={d} t={t} />
              <DocumentHelpCoach doc={d} token={token} t={t} lang={lang} />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}