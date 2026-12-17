'use client'

/** THE OPENED DOCUMENT'S "CHECKS" PANEL — each chip with its state and reason, plus the full read and upload time.
 *  A water or electricity bill also shows what the bill says beside what the application says (chip Sprint 2):
 *  the only place a name or an address appears. An income or STR document's block is built on demand;
 *  an academic document's block is built in this (lazy) chunk. */
import { useEffect, useMemo, useState } from 'react'
import { useT } from '@/lib/i18n'
import { formatReadTime, STATE_COLOURS, type ChipPillWord, type DocChipData } from '@/lib/docChips'
import type { BillChecks } from '@/lib/billChecks'
import type { IncomeChecks } from '@/lib/incomePanel'
import { mismatchNote, type AcademicSource } from '@/lib/academicChecks'
import { AcademicBlock, AcademicSection } from '@/components/AcademicChecksBlock'
import { relationshipChecksFor } from '@/lib/relationshipChecks'
import { offerChecksFor } from '@/lib/offerChecks'
import { identityChecksFor } from '@/lib/identityChecks'
import { DocChip, DocPill } from '@/components/DocChip'
import { chipFieldName, chipText } from '@/app/admin/scholarship/[id]/view/docChipRow'
import { NOTE_WORDS, reasonKeyFor } from '@/lib/reasonWords'

export interface DocChecks {
  chips: DocChipData[]
  pill: ChipPillWord
  /** null = never read; undefined = an old payload (say nothing). */
  readAt?: string | null
  uploadedAt?: string | null
  /** A bill only: the bill read beside the application. */
  bill?: BillChecks
  /** A salary slip, EPF statement, support document or STR page only (chip Sprints 3 and 4): the document read beside the IC on file. */
  income?: IncomeChecks
  /** The same, built on demand: the income panel builder is a separate chunk, fetched only when an income document opens. */
  loadIncome?: () => Promise<IncomeChecks | undefined>
  /** A results slip, higher results, semester result or school-leaving certificate (chip Sprint 5): the
   *  document read beside the application, built here in the viewer's lazy chunk (`lib/academicChecks.ts`). */
  academic?: AcademicSource
  /** A birth certificate or guardianship letter (chip S6): the names read beside the application's, built here (`lib/relationshipChecks.ts`). */
  relationship?: AcademicSource
  /** An offer letter (chip S7): the name, IC No, course and dates read, built here (`lib/offerChecks.ts`). */
  offer?: AcademicSource
  /** An IC or an earner's IC (chip Doc 7): the Name and IC No read beside what they were compared with, built here (`lib/identityChecks.ts`). */
  identity?: AcademicSource
  /** The AI's free-text warnings for this document (any type), one per line (TD-817): read only here, never in the drawer row. */
  notes?: string[]
  /** The document's type: the panel picks its reason words from it (`lib/reasonWords.ts`, this lazy chunk); the shared ones when absent. */
  docType?: string
  /** An IC's stored read error (`vision_error`): a PDF that could not be opened gives its own true reason, not "a clearer photo". */
  visionError?: string
}

const P = 'admin.scholarship.docsDrawer.'
const RULE_KEY = `${P}reason.ruleResult`
const PDF_WORDS: Record<string, string> = { pdf_password: 'pdfLocked', pdf_gate_refused: 'pdfRefused', pdf_render_busy: 'pdfBusy' }

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="text-xs">
      <dt className="text-ground-400">{label}</dt>
      <dd className="text-ground-700 break-words">{children}</dd>
    </div>
  )
}

function BillBlock({ bill, chips }: { bill: BillChecks; chips: DocChipData[] }) {
  const { t } = useT()
  const dateState = chips.find((c) => c.key === 'date')?.state
  const none = t(`${P}checks.bill.none`)
  return (
    <div className="mt-4 space-y-3 border-t border-ground-100 pt-3" data-bill-checks>
      <dl className="space-y-1.5">
        <Row label={t(`${P}checks.bill.holder`)}>{bill.holder || none}</Row>
        <Row label={t(`${P}checks.bill.appNames`)}>{bill.appNames.length ? bill.appNames.join(' · ') : none}</Row>
      </dl>
      <dl className="space-y-1.5">
        <Row label={t(`${P}checks.bill.billAddress`)}>{bill.billAddress || none}</Row>
        <Row label={t(`${P}checks.bill.appAddress`)}>{bill.appAddress || none}</Row>
      </dl>
      <dl className="space-y-1.5">
        <Row label={t(`${P}checks.bill.billDate`)}>
          <span className={dateState ? STATE_COLOURS[dateState].text : ''}>{bill.billMonth || none}</span>
        </Row>
      </dl>
      <dl className="space-y-1.5">
        <Row label={t(`${P}billValue.amount`)}>{bill.amount || none}</Row>
        {bill.period !== bill.billMonth && <Row label={t(`${P}billValue.period`)}>{bill.period || none}</Row>}
      </dl>
      {/* TD-1458 (owner, request #1219): a bill in another person's name is fine, so the note is neutral grey, never red. */}
      {bill.nameNote === 'unrelated' && (
        <p className="text-xs text-ground-500" data-bill-other-name>{t(`${P}utilityNote.unrelated`, { name: bill.holder })}</p>
      )}
      {(bill.reasonableDetail === 'water_only' || bill.reasonableDetail === 'electricity_only') && (
        <p className="text-xs text-ground-400">{t(`${P}utilityNote.${bill.reasonableDetail}`)}</p>
      )}
    </div>
  )
}

function IncomeBlock({ income, chips }: { income: IncomeChecks; chips: DocChipData[] }) {
  const { t } = useT()
  const none = t(`${P}checks.bill.none`)
  const dateState = chips.find((c) => c.key === 'date')?.state
  // A support document is compared with no IC (the engine has none for it), so no IC rows.
  const support = income.docType === 'income_support_doc'
  return (
    <div className="mt-4 space-y-3 border-t border-ground-100 pt-3" data-doc-checks data-doc-type={income.docType}>
      <dl className="space-y-1.5">
        <Row label={t(`${P}checks.income.docName`)}>{income.docName || none}</Row>
        {!support && <Row label={t(`${P}checks.income.icName`)}>{income.icName || none}</Row>}
      </dl>
      {!support && (
        <dl className="space-y-1.5">
          <Row label={t(`${P}checks.income.docNric`)}>{income.docNric || none}</Row>
          <Row label={t(`${P}checks.income.icNric`)}>{income.icNric || none}</Row>
        </dl>
      )}
      {income.limitMonths !== undefined && (
        <dl className="space-y-1.5">
          <Row label={t(`${P}checks.income.payPeriod`)}>
            <span className={dateState ? STATE_COLOURS[dateState].text : ''}>{income.period || none}</span>
          </Row>
        </dl>
      )}
      {income.values.length > 0 && (
        <dl className="space-y-1.5">
          {income.values.map((v) => {
            const st = v.chipKey ? chips.find((c) => c.key === v.chipKey)?.state : undefined
            return (
              <Row key={v.labelKey} label={t(`${P}${v.labelKey}`)}>
                <span className={st ? STATE_COLOURS[st].text : ''}>{v.value || none}</span>
              </Row>
            )
          })}
        </dl>
      )}
      {income.figureRefused && (
        <div className="space-y-1.5" data-figure-refused>
          {income.refused && <dl><Row label={t(`${P}${income.refused.labelKey}`)}>{income.refused.value}</Row></dl>}
          <p className={`text-xs ${STATE_COLOURS.amber.line}`}>{t(`${P}checks.income.figureRefused`)}</p>
        </div>
      )}
    </div>
  )
}

/** Holds the income block's place (same rhythm of rows, no words) while its chunk loads: no jump, and no blank that reads as "no checks". */
function IncomeLoader({ load, chips }: { load: () => Promise<IncomeChecks | undefined>; chips: DocChipData[] }) {
  const [income, setIncome] = useState<IncomeChecks | undefined>()
  const [done, setDone] = useState(false)
  const [failed, setFailed] = useState(false)
  const { t } = useT()
  useEffect(() => {
    let live = true
    setIncome(undefined); setDone(false); setFailed(false)
    load().then((v) => { if (live) { setIncome(v); setDone(true) } }, () => { if (live) { setFailed(true); setDone(true) } })
    return () => { live = false }
  }, [load])
  if (income) return <IncomeBlock income={income} chips={chips} />
  if (failed) return <p role="alert" className="mt-4 text-sm text-critical-600">{t('admin.sourceConsole.loadFailed')}</p>
  if (done) return null
  return (
    <div className="mt-4 space-y-3 border-t border-ground-100 pt-3" data-doc-checks-loading aria-busy="true">
      {[2, 2, 2, 2].map((n, i) => (
        <div key={i} className="space-y-1.5">
          {Array.from({ length: n }, (_, j) => (
            <div key={j} className="space-y-1"><div className="h-3 w-1/3 rounded bg-ground-100" /><div className="h-3 w-2/3 rounded bg-ground-100" /></div>
          ))}
        </div>
      ))}
    </div>
  )
}

function OfferSection({ source, chips }: { source: AcademicSource; chips: DocChipData[] }) {
  const offer = useMemo(() => offerChecksFor(source.doc, chips), [source, chips])
  return offer ? <AcademicBlock academic={offer} chips={chips} /> : null
}

function RelationshipSection({ source, chips }: { source: AcademicSource; chips: DocChipData[] }) {
  const rel = useMemo(() => relationshipChecksFor(source.doc, chips), [source, chips])
  return rel ? <AcademicBlock academic={rel} chips={chips} /> : null
}

function IdentitySection({ source, chips }: { source: AcademicSource; chips: DocChipData[] }) {
  const id = useMemo(() => identityChecksFor(source, chips), [source, chips])
  return id ? <AcademicBlock academic={id} chips={chips} /> : null
}

export default function DocChecksPanel({ checks }: { checks: DocChecks }) {
  const { t, locale } = useT()
  const p = P
  const read = formatReadTime(checks.readAt, { full: true, locale })
  const typeRed = checks.chips.some((x) => (x.key === 'type' || x.key === 'wrongType') && x.state === 'red')
  const up = formatReadTime(checks.uploadedAt, { full: true, locale })
  return (
    <aside className="w-full shrink-0 overflow-auto border-t border-ground-100 bg-ground-0 p-4 max-md:max-h-[40dvh] md:w-72 md:border-l md:border-t-0"
      data-checks-panel aria-label={t(`${p}checks.title`)}>
      <div className="mb-2 flex items-center gap-2">
        <h3 className="text-[11px] font-semibold uppercase tracking-widest text-ground-400">{t(`${p}checks.title`)}</h3>
        <DocPill pill={checks.pill}>{t(`${p}pill.${checks.pill}`)}</DocPill>
      </div>
      <p className="text-xs text-ground-500">
        {read ? t(`${p}checks.readAt`, { datetime: read }) : checks.readAt === null ? t(`${p}readAtNone`) : null}
      </p>
      {up && <p className="mb-3 text-xs text-ground-500">{t(`${p}checks.uploadedAt`, { datetime: up })}</p>}
      {checks.chips.length === 0 ? (
        <p className="mt-3 text-xs text-ground-400">{t(`${p}checks.empty`)}</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {checks.chips.map((c, i) => {
            // The server sends reason '' for a busy own IC and 'not_readable' on a parent IC: all three mean "could not be read".
            const pdf = (checks.docType === 'ic' || checks.docType === 'parent_ic') && (c.key === 'name' || c.key === 'ic_no')
              && (c.reason === '' || c.reason === 'unreadable' || c.reason === 'not_readable') ? PDF_WORDS[checks.visionError ?? ''] : undefined
            const word = pdf ? `${P}reason.${pdf}` : reasonKeyFor(checks.docType, c.key, c.state, c.reason, typeRed)
            // Request #90: a red Subjects / Results / CGPA mismatch says what differs, from the served lists.
            const detail = c.state === 'red' && c.reason === 'mismatch' && checks.academic ? mismatchNote(checks.academic.doc, c.key, t) : null
            // Request #90 round 2: the difference alone is amber on the card; a red Results / CGPA mismatch is red because
            // the card's own row for this key says the gift's results rule is broken (`rule_not_met`): say the rule first.
            const ruleFirst = c.state === 'red' && c.reason === 'mismatch' && (c.key === 'results' || c.key === 'cgpa')
              && !!checks.academic?.doc.card_chips?.rows.some((r) => r.key === c.key && r.reason === 'rule_not_met')
            const note = c.state === 'green' && c.note ? NOTE_WORDS[c.reason] : undefined
            return (
              <li key={`${c.key}-${i}`} className="rounded-lg border border-ground-100 px-2.5 py-2" data-check={c.state}>
                <DocChip state={c.state} plain={c.kind === 'plain'}>
                  {chipFieldName(c, t) ? `${chipFieldName(c, t)}: ` : null}{chipText(c, t)}
                </DocChip>
                {word && <p className={`mt-1 text-[11.5px] leading-snug ${STATE_COLOURS[c.state].line}`} data-check-reason>{ruleFirst ? `${t(RULE_KEY)} ` : ''}{detail ? t(detail.key, detail.params) : t(word)}</p>}
                {note && <p className={`mt-1 text-[11.5px] leading-snug ${STATE_COLOURS.green.line}`} data-check-note>{t(`${p}noteGreen`, { note: t(note) })}</p>}
              </li>
            )
          })}
        </ul>
      )}
      {checks.bill && <BillBlock bill={checks.bill} chips={checks.chips} />}
      {checks.income && <IncomeBlock income={checks.income} chips={checks.chips} />}
      {!checks.income && checks.loadIncome && <IncomeLoader load={checks.loadIncome} chips={checks.chips} />}
      {checks.academic && <AcademicSection source={checks.academic} chips={checks.chips} />}
      {checks.relationship && <RelationshipSection source={checks.relationship} chips={checks.chips} />}
      {checks.offer && <OfferSection source={checks.offer} chips={checks.chips} />}
      {checks.identity && <IdentitySection source={checks.identity} chips={checks.chips} />}
      {checks.notes && checks.notes.length > 0 && (
        <div className="mt-4 border-t border-ground-100 pt-3" data-ai-notes>
          <h4 className="text-[11px] font-semibold uppercase tracking-widest text-ground-400">{t(`${p}checks.aiNotes`)}</h4>
          <ul className="mt-1.5 space-y-1">
            {checks.notes.map((n, i) => <li key={i} className="text-xs text-caution-700 break-words">{n}</li>)}
          </ul>
        </div>
      )}
    </aside>
  )
}
