/**
 * THE OPENED STR PAGE'S "CHECKS" PANEL DATA (chip Sprint 4, Phase B) — the Name and IC No on the page
 * beside the IC on file for the family member it was checked against, the Status word, and the Year against the rule.
 *
 * PRESENTING ONLY: built from fields the API already serves on the application detail the cockpit has
 * loaded (no new request, no new rule). Names and IC numbers live here and in the panel, never in the
 * drawer row (owner rule, 2026-11-26). Officer side only. Same shape as the income panel (`IncomeChecks`),
 * built in its own lazy chunk so the cockpit route does not grow.
 */
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import { memberIcCard, shownName, type IncomeChecks } from '@/lib/incomePanel'
import { formatNric } from '@/lib/scholarship'

/** `chips` = what the drawer row draws for `d` (a red Type chip = not an STR page: the page's reads are dropped). */
export function strChecksFor(d: AdminApplicantDocument, app: AdminScholarshipDetail,
  chips: DocChipData[] = d.chips ?? []): IncomeChecks | undefined {
  const c = d.str_check
  if (d.doc_type !== 'str' || !c) return undefined
  const capped = chips.some((x) => x.key === 'type' && x.state === 'red')
  // Only the IC card of the member the page was checked against (the engine's matched member: name, then
  // IC No, then the tag), picked the way the slip panel picks it; never another card, never a card the
  // chips skip (a wrong card). No such card = "Not shown".
  const member = (c.member || d.household_member || '').trim()
  const card = memberIcCard(app, member)?.doc
  const ic = card && !card.income_ic_check?.display_wrong_card ? card : undefined
  const nric = (v: unknown) => (typeof v === 'string' && v.trim() ? formatNric(v.trim()) : '')
  return {
    docType: 'str',
    docName: capped ? '' : shownName(c.name),
    icName: ic ? shownName(ic.vision_name) : '',
    docNric: capped ? '' : nric(c.nric),
    icNric: ic ? nric(ic.vision_nric) : '',
    values: [
      { labelKey: 'fact.status', value: capped ? '' : String(c.status || '').trim(), chipKey: 'status' },
      { labelKey: 'fact.current', value: String(c.year || '').trim(), chipKey: 'current' },
      { labelKey: 'checks.bill.dateRule', value: '', valueKey: 'checks.str.yearRule' },
    ],
    figureRefused: false,
  }
}
