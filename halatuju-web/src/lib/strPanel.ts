/**
 * THE OPENED STR PAGE'S "CHECKS" PANEL DATA (chip Sprint 4, Phase B) — the Name and IC No on the page
 * beside the family IC cards they were compared with, the Status word, and the Year against the rule.
 *
 * PRESENTING ONLY: built from fields the API already serves on the application detail the cockpit has
 * loaded (no new request, no new rule). Names and IC numbers live here and in the panel, never in the
 * drawer row (owner rule, 2026-11-26). Officer side only. Same shape as the income panel (`IncomeChecks`),
 * built in its own lazy chunk so the cockpit route does not grow.
 */
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import { shownName, type IncomeChecks } from '@/lib/incomePanel'
import { formatNric } from '@/lib/scholarship'

const uniq = (xs: string[]) => [...new Set(xs.filter(Boolean))]

/** `chips` = what the drawer row draws for `d` (a red Type chip = not an STR page: the page's reads are dropped). */
export function strChecksFor(d: AdminApplicantDocument, app: AdminScholarshipDetail,
  chips: DocChipData[] = d.chips ?? []): IncomeChecks | undefined {
  const c = d.str_check
  if (d.doc_type !== 'str' || !c) return undefined
  const capped = chips.some((x) => x.key === 'type' && x.state === 'red')
  const tag = (d.household_member || '').trim()
  // Every live family IC card the page could be matched against, the page's own member's card first.
  const cards = (app.documents ?? []).filter((x) => x.doc_type === 'parent_ic' && !x.superseded_at)
    .sort((a, b) => Number((b.household_member || '') === tag) - Number((a.household_member || '') === tag))
  const nric = (v: unknown) => (typeof v === 'string' && v.trim() ? formatNric(v.trim()) : '')
  return {
    docType: 'str',
    docName: capped ? '' : shownName(c.name),
    icName: uniq(cards.map((x) => shownName(x.vision_name))).join(' · '),
    docNric: capped ? '' : nric(c.nric),
    icNric: uniq(cards.map((x) => nric(x.vision_nric))).join(' · '),
    values: [
      { labelKey: 'fact.status', value: capped ? '' : String(c.status || '').trim(), chipKey: 'status' },
      { labelKey: 'fact.current', value: String(c.year || '').trim(), chipKey: 'current' },
      { labelKey: 'checks.bill.dateRule', value: '', valueKey: 'checks.str.yearRule' },
    ],
    figureRefused: false,
  }
}
