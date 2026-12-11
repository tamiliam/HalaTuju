/**
 * THE OPENED IDENTITY CARD'S "CHECKS" PANEL DATA (chip Doc 7) - the Name and IC No the card says, and what
 * each was compared with. Officer side only.
 *
 * PRESENTING ONLY: built from the document's own payload and the application (no new request, no new rule).
 * Names and IC numbers live here and in the panel, never in the drawer row or a reason line (owner rule,
 * 2026-11-26). The shape is the academic block's (`AcademicChecks`), so the same block draws it, in the
 * viewer's lazy chunk.
 *
 * Your own IC (`ic`): the card's Name and IC No beside the application's. The earner's IC (`parent_ic`): its
 * Name and IC No are compared with that person's income document, whose reads are NOT in this payload, so the
 * second row says what it was compared with in words and shows no typed value that could disagree with the
 * chip. A red Type chip (not an IC) drops the card's reads, as the other panels do (TD-817). A card not read
 * yet draws nothing.
 */
import type { AdminApplicantDocument } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import type { AcademicChecks, AcademicRow, AcademicSource } from '@/lib/academicChecks'
import { formatNric } from '@/lib/scholarship'

export const IDENTITY_DOC_TYPES = ['ic', 'parent_ic']

const str = (v: unknown) => (typeof v === 'string' ? v.trim() : '')
const nric = (v: unknown) => {
  const s = str(v)
  return s.replace(/\D/g, '').length === 12 ? formatNric(s) : s
}
const ON_DOC = 'checks.academic.onDoc'

/** `chips` = what the drawer row draws for `src.doc`. */
export function identityChecksFor(src: AcademicSource, chips: DocChipData[] = src.doc.chips ?? []): AcademicChecks | undefined {
  const d: AdminApplicantDocument = src.doc
  if (!IDENTITY_DOC_TYPES.includes(d.doc_type) || !d.vision_run_at) return undefined
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  const doc = (v: string) => (capped ? '' : v)
  const groups: AcademicRow[][] = []
  if (d.doc_type === 'ic') {
    const pair = (field: string, docValue: string, appValue: string) => groups.push([
      { labelKey: ON_DOC, field, value: docValue, chipKey: field },
      { labelKey: 'checks.academic.onApp', field, value: appValue }])
    pair('name', doc(str(d.vision_name)), str(src.app.name))
    pair('ic_no', doc(nric(d.vision_nric)), nric(src.app.nric))
  } else {
    const c = d.income_ic_check
    if (!c) return undefined
    const pair = (field: string, docValue: string) => groups.push([
      { labelKey: ON_DOC, field, value: docValue, chipKey: field },
      { labelKey: 'checks.academic.comparedWith', field, value: '', valueKey: 'checks.identity.theProof' }])
    pair('name', doc(str(c.name)))
    pair('ic_no', doc(nric(c.nric)))
    // Request #87 (b): a hint only, never a link (owner: no green from the name pattern).
    if (c.display_name_pattern && !capped) {
      groups.push([{ labelKey: 'checks.identity.namePattern', value: '', valueKey: 'checks.identity.namePatternFits' }])
    }
  }
  return { docType: d.doc_type, groups }
}
