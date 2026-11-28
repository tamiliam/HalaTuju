'use client'

/** THE ACADEMIC BLOCK OF THE OPENED DOCUMENT'S "CHECKS" PANEL (chip Sprint 5, Phase D) — a results slip,
 *  higher results, semester result or school-leaving certificate: what the document says beside what
 *  the application says. The rows are built by `lib/academicChecks.ts`; both ride in the viewer's lazy
 *  chunk with `DocChecksPanel` (no chunk of their own). Names, IC numbers and schools appear here only,
 *  never in the drawer row. */
import { useMemo } from 'react'
import { useT } from '@/lib/i18n'
import { STATE_COLOURS, type DocChipData } from '@/lib/docChips'
import { academicChecksFor, type AcademicChecks, type AcademicRow, type AcademicSource } from '@/lib/academicChecks'

const P = 'admin.scholarship.docsDrawer.'

export function AcademicBlock({ academic, chips }: { academic: AcademicChecks; chips: DocChipData[] }) {
  const { t } = useT()
  const none = t(`${P}checks.bill.none`)
  const label = (r: AcademicRow) => t(`${P}${r.labelKey}`, r.field ? { field: t(`${P}fact.${r.field}`) } : undefined)
  const value = (r: AcademicRow) => {
    if (r.items) {
      return r.items.map((x) => (typeof x === 'string' ? x
        : t(`${P}checks.academic.gradePair`, { subject: x.subject, typed: x.typed || none, slip: x.slip || none }))).join(' · ')
    }
    return r.valueKey ? t(`${P}${r.valueKey}`) : r.value || none
  }
  if (academic.groups.length === 0) return null
  return (
    <div className="mt-4 space-y-3 border-t border-ground-100 pt-3" data-academic-checks data-doc-type={academic.docType}>
      {academic.groups.map((g, i) => (
        <dl key={i} className="space-y-1.5">
          {g.map((r, j) => {
            const st = r.chipKey ? chips.find((c) => c.key === r.chipKey)?.state : undefined
            return (
              <div key={j} className="text-xs" data-academic-row={r.field ? `${r.labelKey}.${r.field}` : r.labelKey}>
                <dt className="text-ground-400">{label(r)}</dt>
                <dd className="text-ground-700 break-words"><span className={st ? STATE_COLOURS[st].text : ''}>{value(r)}</span></dd>
              </div>
            )
          })}
        </dl>
      ))}
    </div>
  )
}

/** Builds the block from the document and its application; nothing when the document is not read. */
export function AcademicSection({ source, chips }: { source: AcademicSource; chips: DocChipData[] }) {
  const academic = useMemo(() => academicChecksFor(source.doc, source.app, chips), [source, chips])
  return academic ? <AcademicBlock academic={academic} chips={chips} /> : null
}
