/**
 * THE OPENED OFFER LETTER'S "CHECKS" PANEL DATA (chip S7) - what the letter says, and what each read was
 * compared with. Officer side only.
 *
 * PRESENTING ONLY: built from the document's own payload (no new request, no new rule). Names, IC numbers,
 * schools and addresses live here and in the panel, never in the drawer row (owner rule, 2026-11-26). The
 * shape is the academic block's (`AcademicChecks`), so the same block draws it, in the viewer's lazy chunk.
 *
 * An issuer that prints no IC (`ic: 'not_printed'`) draws "This issuer prints no IC" in place of a number.
 * A course switch (owner Q2) draws "Switched from": the earlier offer and the one now live. A red Type chip
 * (not an offer letter) drops the course reads (Pathway is not compared then); Name and IC No keep theirs
 * (owner Q1). A letter not read yet (Name and IC both pending) or with no check draws nothing.
 */
import type { AdminApplicantDocument } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import type { AcademicChecks, AcademicRow } from '@/lib/academicChecks'
import { formatNric } from '@/lib/scholarship'

const str = (v: unknown) => (typeof v === 'string' ? v.trim() : '')
const nric = (v: unknown) => {
  const s = str(v)
  return s.replace(/\D/g, '').length === 12 ? formatNric(s) : s
}
const join = (...parts: unknown[]) => parts.map(str).filter(Boolean).join(' · ')
const O = 'checks.offer.'
const ON_DOC = 'checks.academic.onDoc'

/** `chips` = what the drawer row draws for `d`. */
export function offerChecksFor(d: AdminApplicantDocument, chips: DocChipData[] = d.chips ?? []): AcademicChecks | undefined {
  const c = d.pathway_check
  if (d.doc_type !== 'offer_letter' || !c || typeof c !== 'object') return undefined
  if (c.name === 'pending' && c.ic === 'pending') return undefined
  const notOffer = chips.some((x) => x.key === 'type' && x.state === 'red')
  const groups: AcademicRow[][] = []
  const onDoc = (field: string, value: string, chipKey?: string): AcademicRow => ({ labelKey: ON_DOC, field, value, chipKey })
  const plain = (labelKey: string, value: string, chipKey?: string): AcademicRow => ({ labelKey: O + labelKey, value, chipKey })
  groups.push([onDoc('name', str(c.candidate_name), 'name'),
    { labelKey: 'checks.academic.comparedWith', field: 'name', value: '', valueKey: 'checks.academic.theStudentName' }])
  groups.push(c.ic === 'not_printed'
    ? [{ labelKey: ON_DOC, field: 'ic_no', value: '', valueKey: O + 'noIcPrinted', chipKey: 'ic_no' }]
    : [onDoc('ic_no', nric(c.candidate_nric), 'ic_no'),
      { labelKey: 'checks.academic.comparedWith', field: 'ic_no', value: '', valueKey: O + 'theAppIc' }])
  if (!notOffer) {
    const course: AcademicRow[] = [plain('programme', str(c.programme), 'pathway'), plain('institution', str(c.institution), 'pathway')]
    const declared = join(c.declared_programme, c.declared_institution)
    if (declared) course.push(plain('declared', declared, 'pathway'))
    const from = c.switched_from && typeof c.switched_from === 'object' ? join(c.switched_from.programme, c.switched_from.institution) : ''
    if (c.switched_from && from) course.push(plain('switchedFrom', `${from} \u2192 ${join(c.programme, c.institution)}`, 'pathway'))
    groups.push(course)
  }
  groups.push([onDoc('reportingDate', str(c.reporting_date), 'reportingDate')])
  groups.push([plain('issuer', str(c.issuer)), plain('date', str(c.offer_date) || str(c.intake)), plain('address', str(c.address))])
  return { docType: d.doc_type, groups }
}
