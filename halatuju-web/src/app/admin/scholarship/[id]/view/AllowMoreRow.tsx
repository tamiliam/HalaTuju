'use client'

/**
 * TD-921 [H] — "Allow more uploads" on a cockpit document row: what the ROW needs.
 *
 *  * `useAllowMoreSlots` fetches the case's upload slots ONCE, and only for who the case detail serves
 *    `can_grant_uploads` to (the route is kept off every other cockpit load).
 *  * `AllowMoreRow` is what the row shows: the limit line with its "Allow more uploads" link, the "N of M extra
 *    used" line, the grant trail. Since TD-NEW-grant-button-closed-case (owner, 12 Dec 2026: "no use showing
 *    them only to deny later") it draws NOTHING for a slot the server serves as not open to a grant
 *    (`grant_open`: a closed case, locked documents).
 *  * TD-1154: a slot with no live copy (emptied by Remove at its limit) carries the same line on its Missing
 *    row (`slotsForMissing`); rev52: each such line is named by its paper (`missingLines`), and every line's
 *    test ids are per slot (`slotTestId`).
 *  * TD-1375: a live row takes its OWN slot (`slotForDoc`): type, member and the served `request_code` exactly,
 *    with the server's pre-consent STR fold into the earner's slot. An officer request's copy carries that
 *    request's line, and a funded student's semester slip (`in_programme`, never open) carries none.
 *
 * The box the link opens is `AllowMoreDialog.tsx`, a chunk of its own (#90 bundle trim, 12 Dec 2026).
 * ⚠ Nothing here derives a rule: the most in all and what a slot still takes are SERVED (`getAllowMoreSlots`).
 */
import { useCallback, useEffect, useState } from 'react'

import { formatDateTime } from '@/lib/formatDate'
import { earnerMemberFor } from '@/lib/officerCockpit'
import { getAllowMoreSlots } from '@/lib/admin-api'
import type { AdminApplicantDocument, AllowMoreSlots, UploadSlot } from '@/lib/admin-api'

import type { T } from './shared'

/** The case's upload slots, fetched when `enabled` (the served `can_grant_uploads`). `reload` re-reads them. */
export function useAllowMoreSlots(appId: number, token: string | null | undefined, enabled: boolean) {
  const [data, setData] = useState<AllowMoreSlots | null>(null)
  const reload = useCallback(async () => {
    if (!enabled || !token) return
    try {
      const d = await getAllowMoreSlots(appId, { token })
      if (d && Array.isArray(d.slots)) setData(d)
    } catch { /* the row simply shows no button; the next load tries again */ }
  }, [appId, enabled, token])
  useEffect(() => { void reload() }, [reload])
  return { data: enabled ? data : null, reload }
}

/** TD-1375: the officer payload's stored `request_code` (declared here because `admin-api/applications.ts` is at
 *  its line limit). Absent (an older api) = blank, the student's own slot. */
type SlotDoc = AdminApplicantDocument & { request_code?: string | null }

/** What `slotForDoc` reads from the case to fold a pre-consent STR income row into the earner's slot. */
export type SlotApp = { income_route?: string | null; income_earner?: string | null; profile_completed_at?: string | null }

/** The types the server folds into the earner's slot (`document_replace._INCOME_EARNER_DOCS`). */
const EARNER_FOLD_TYPES = new Set(['str', 'parent_ic', 'salary_slip', 'epf'])

/** The member key of the slot a document row belongs to. A copy of the server's own fold,
 *  `document_replace.earner_tag` (read by `slot_members` and `SlotBook.slot_keys`, which serve the slots):
 *  PRE-CONSENT (`profile_completed_at` unset), on the STR route, a blank-request STR, parent IC, salary slip or
 *  EPF row is the earner's (`income_earner`), except a parent IC the student tagged to someone else, which keeps
 *  its tag. Every other row keeps its own tag. Never the name-resolved member: the server never serves a slot by it. */
function slotMember(d: SlotDoc, app: SlotApp): string {
  const member = d.household_member || ''
  const earner = (app.income_earner || '').trim()
  const fold = !d.request_code && (app.income_route || '').trim() === 'str' && EARNER_FOLD_TYPES.has(d.doc_type)
    && (d.doc_type !== 'parent_ic' || member === '' || member === earner)
    && app.profile_completed_at == null
  return fold ? earner : member
}

/** The slot a document row belongs to: its type, its member (`slotMember`) and its own request code exactly
 *  (TD-1375: an officer request's copy is that request's slot, a funded student's semester slip its
 *  `in_programme` slot, never the student's own blank-code slot). */
export function slotForDoc(data: AllowMoreSlots | null, d: SlotDoc, app: SlotApp): UploadSlot | null {
  if (!data) return null
  const member = slotMember(d, app)
  const code = d.request_code || ''
  return data.slots.find((x) => x.doc_type === d.doc_type && x.household_member === member && x.request_code === code) ?? null
}

/** A slot's key, as the drawer claims it (one line, button and trail per slot). */
export const slotKey = (s: UploadSlot) => `${s.doc_type}|${s.household_member}|${s.request_code}`

/** The slots a live (not replaced) document row already carries (`slotForDoc`): a Missing row never takes them. */
export function liveSlotKeys(data: AllowMoreSlots | null, docs: AdminApplicantDocument[], app: SlotApp): Set<string> {
  const out = new Set<string>()
  for (const d of docs) {
    const s = d.superseded_at ? null : slotForDoc(data, d, app)
    if (s) out.add(slotKey(s))
  }
  return out
}

/** The papers that show an earner's income: the panel's one `income_evidence` row stands for all three
 *  (`required_docs._EVIDENCE_TYPES`). */
const EVIDENCE_TYPES = ['salary_slip', 'epf', 'income_support_doc']

/** A slot's test-id tail: its type, then its member and request code when set (one id per slot, rev52). */
export const slotTestId = (s: UploadSlot) => [s.doc_type, s.household_member, s.request_code].filter(Boolean).join('-')

/** TD-1154: the slots a Missing row carries when no live copy does: a slot the student emptied (Remove) at its
 *  limit is still served (its counter row stays), and the server takes a grant on it, so its "Allow more
 *  uploads" line belongs on the Missing row. Matched by type (`income_evidence` = any of its three papers) and
 *  member; a row without a member takes the household slot (''), and the STR row also the CURRENT earner's STR
 *  slot (the served `income_earner`, read only on the STR route, as `earnerMemberFor` does: the api drops the STR
 *  row's member, while a pre-consent STR slot is the earner's; a former earner's STR slot is not this row's,
 *  rev52). Each slot is claimed once.
 *  ⚠ Nothing here decides whether a grant is possible: `AllowMoreRow` draws only what the server serves. */
export function slotsForMissing(data: AllowMoreSlots | null, docType: string, member: string | undefined,
  app: { income_route?: string | null; income_earner?: string | null }, live: Set<string>, claimed: Set<string>): UploadSlot[] {
  if (!data) return []
  const earner = earnerMemberFor('str', '', app.income_route || '', app.income_earner || '')
  const types = docType === 'income_evidence' ? EVIDENCE_TYPES : [docType]
  const out = data.slots.filter((s) => s.request_code === '' && types.includes(s.doc_type)
    && (member ? s.household_member === member
      : s.household_member === '' || (docType === 'str' && earner !== '' && s.household_member === earner))
    && !live.has(slotKey(s)) && !claimed.has(slotKey(s)))
  out.forEach((s) => claimed.add(slotKey(s)))
  return out
}

/** rev52: names each line a Missing row carries, so two lines on one row never read the same (an officer must
 *  not grant the wrong slot). `paper` is the slot's own paper where it is not the row's type ("EPF statement" on
 *  an income-evidence row); else its member where the row names none ("Mother" on the STR row, even alone) or
 *  carries two slots; else, with two slots, "No member named" for the blank one (each line has a heading, so
 *  none reads as the line above's). The link's `label` becomes "{row} — {paper}". A lone slot of the row's own
 *  type and member keeps the row's label. */
export function missingLines(slots: UploadSlot[], docType: string, member: string | undefined, label: string, t: T) {
  const many = slots.length > 1
  return slots.map((slot) => {
    const paper = slot.doc_type !== docType ? t(`admin.scholarship.docsDrawer.type.${slot.doc_type}`)
      : slot.household_member && (many || !member) ? t(`scholarship.docs.income.wizard.member.${slot.household_member}`)
      : many ? t('admin.scholarship.allowMore.noMember') : ''
    return { slot, paper, label: paper ? t('admin.scholarship.allowMore.paperOf', { doc: label, paper }) : label }
  })
}

/** Whether `AllowMoreRow` draws anything for a slot: the server serves it open to a grant (`grant_open`), and it
 *  is at its limit or has been granted before (TD-1315: the "Other upload slots" block lists only these). */
export const drawsLine = (s: UploadSlot) => s.grant_open && (s.allowed_left === 0 || s.granted > 0 || s.grants.length > 0)

/** What the row adds under a document at (or past) its limit: "Upload limit reached." with an inline "Allow more
 *  uploads" link (or, all extras used, the none-left words), or the open-again line; then the "N of M extra used"
 *  line and the trail. Draws nothing where a grant is not possible now (the served `grant_open`), and nothing
 *  for a slot that is neither at its limit nor granted. */
export function AllowMoreRow({ slot, data, t, label, paper, onAllow }: {
  slot: UploadSlot
  data: AllowMoreSlots
  t: T
  /** The document's own label (the row's title): names the link for a screen reader, one link per document. */
  label: string
  /** rev52: the slot's paper (or member), shown above the line when a Missing row carries it (`missingLines`). */
  paper?: string
  onAllow: () => void
}) {
  if (!drawsLine(slot)) return null
  const atLimit = slot.allowed_left === 0
  return (
    <div className="mt-1.5 space-y-1" data-testid={`allow-more-${slotTestId(slot)}`}>
      {paper && <p className="text-xs md:text-[11px] font-semibold text-ground-600" data-testid={`allow-more-paper-${slotTestId(slot)}`}>{paper}</p>}
      {atLimit ? (
        <p className="flex flex-wrap items-center gap-x-1 rounded-md bg-caution-50 px-2 text-xs md:text-[11px] font-medium text-caution-800">
          <span className="py-1">{t('admin.scholarship.allowMore.limitReachedShort')}</span>
          {slot.can_grant ? (
            <button type="button" onClick={onAllow} data-testid={`allow-more-link-${slotTestId(slot)}`}
              aria-label={t('admin.scholarship.allowMore.linkFor', { doc: label })}
              className="inline-flex min-h-11 items-center font-semibold text-primary-700 underline underline-offset-2 hover:text-primary-800 md:min-h-8">
              {t('admin.scholarship.allowMore.button')}
            </button>
          ) : (
            <span className="py-1">{t('admin.scholarship.allowMore.noneLeft')}</span>
          )}
        </p>
      ) : (
        <p className="rounded-md bg-positive-50 px-2 py-1 text-xs md:text-[11px] font-medium text-positive-800">
          {slot.allowed_left === 1 ? t('admin.scholarship.allowMore.openAgainOne') : t('admin.scholarship.allowMore.openAgain', { n: String(slot.allowed_left) })}
        </p>
      )}
      <p className="text-xs md:text-[11px] text-ground-500">
        {t('admin.scholarship.allowMore.given', { granted: String(slot.granted), total: String(data.grant_max_total) })}
      </p>
      {slot.grants.length > 0 && (
        <ul className="space-y-0.5" aria-label={t('admin.scholarship.allowMore.trail')}>
          {slot.grants.map((g, i) => (
            <li key={`${g.when}-${i}`} className="text-xs md:text-[11px] text-ground-600">
              {g.extra === 1 ? t('admin.scholarship.allowMore.trailLineOne', { name: g.by_name })
                : t('admin.scholarship.allowMore.trailLine', { name: g.by_name, n: String(g.extra) })}
              <span className="text-ground-400"> · {formatDateTime(g.when)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
