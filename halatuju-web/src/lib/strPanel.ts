/**
 * THE OPENED STR PAGE'S "CHECKS" PANEL DATA (chip Sprint 4, Phase B) — the Name and IC No on the page
 * beside the IC on file for the family member it was checked against, the Status word, and the Year.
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
  // The card's own check must be for the same member (TD-808): an untagged card the chips did not use is not shown.
  const ic = card && !card.income_ic_check?.display_wrong_card
    && (card.income_ic_check?.member || '').trim() === member ? card : undefined
  const nric = (v: unknown) => (typeof v === 'string' && v.trim() ? formatNric(v.trim()) : '')
  const cards = ic ? [ic, ...(capped ? [] : otherCards(app, c.nric, member, ic, chips))] : []   // TD-809
  return {
    docType: 'str',
    docName: capped ? '' : shownName(c.name),
    icName: cardsText(cards, (k) => shownName(k.vision_name)),
    docNric: capped ? '' : nric(c.nric),
    icNric: cardsText(cards, (k) => nric(k.vision_nric)),
    values: [
      { labelKey: 'fact.status', value: capped ? '' : String(c.status || '').trim(), chipKey: 'status' },
      { labelKey: 'fact.current', value: String(c.year || '').trim(), chipKey: 'current' },
    ],
    figureRefused: false,
  }
}

// TD-809 (display only; the engine is unchanged). The engine's household rule makes the IC No chip green
// when the page's number is on ANY family member's card, but the panel shows the card of the member the
// NAME matched. When that card does not carry the number, the name and the number matched different
// members, or the panel cannot tell whose number it is: the other members' cards are listed after it
// (only the one carrying the number when exactly one does), the same order in both IC rows.
const MEMBERS = ['father', 'mother', 'guardian', 'brother', 'sister']
const digits = (v: unknown) => (typeof v === 'string' ? v.replace(/\D/g, '') : '')

function otherCards(app: AdminScholarshipDetail, pageNric: unknown, member: string, ic: AdminApplicantDocument,
  chips: DocChipData[]): AdminApplicantDocument[] {
  const want = digits(pageNric)
  if (!want || digits(ic.vision_nric) === want || !chips.some((x) => x.key === 'ic_no' && x.state === 'green')) return []
  const seen = new Set([ic.id])
  const others: AdminApplicantDocument[] = []
  for (const m of MEMBERS) {
    const k = m === member ? undefined : memberIcCard(app, m)?.doc
    if (!k || seen.has(k.id) || k.income_ic_check?.display_wrong_card || k.income_ic_check?.deferred) continue
    if ((k.income_ic_check?.member || '').trim() !== m) continue   // TD-808: only a card checked for this member
    seen.add(k.id)
    others.push(k)
  }
  const hit = others.filter((k) => digits(k.vision_nric) === want)
  return hit.length === 1 ? hit : others
}

/** One card: its value ('' = "Not shown"). Several: each value in order, '-' for a blank one. */
function cardsText(cards: AdminApplicantDocument[], f: (k: AdminApplicantDocument) => string): string {
  return cards.length === 1 ? f(cards[0]) : cards.map((k) => f(k) || '-').join(' · ')
}
