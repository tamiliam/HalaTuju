'use client'

/**
 * TD-1315 — "Allow more uploads" for a slot no row draws. A live copy's row carries its slot's line, and a Missing
 * row its emptied slot's (TD-1154); some served slots have neither: a slot an officer's request opened (its own
 * request code) with no live copy (TD-1375: a live copy carries its request's line on its own row, matched by the
 * served `request_code`), a former earner's parent IC or STR slot, an optional paper (a photo) removed at its limit, a
 * household-level paper when the Missing row asks for a member's. The server still serves each one and takes a
 * grant on it, so the drawer lists them after its groups in one "Other upload slots" block.
 *
 *  * `otherSlots`: the served slots no live copy carries and no row claimed (the drawer's `claimed` set, read
 *    AFTER every group is drawn), and that `AllowMoreRow` would draw (`drawsLine`).
 *  * `otherLines`: names each line by its paper and member ("Mother's IC"), a request slot also by the officer's
 *    own words; two lines that would still read the same are numbered, so no two lines read the same.
 *  * The grant posts the slot as served (type, member, request code): the line names exactly the slot it grants.
 * ⚠ Nothing here decides whether a grant is possible: `AllowMoreRow` draws only what the server serves.
 */
import type { AdminResolutionItem, AllowMoreSlots, UploadSlot } from '@/lib/admin-api'

import { AllowMoreRow, drawsLine, slotKey } from './AllowMoreRow'
import type { T } from './shared'

/** A slot's own name: its paper, with its member when it has one ("Mother's IC", "Father's salary slip"). */
export function slotName(docType: string, member: string, t: T): string {
  const base = t(`admin.scholarship.docsDrawer.type.${docType}`)
  if (!member) return base
  const m = t(`scholarship.docs.income.wizard.member.${member}`)
  return docType === 'parent_ic' ? t('admin.scholarship.docsDrawer.parentIcOf', { member: m })
    : t('admin.scholarship.docsDrawer.ofMember', { member: m, doc: base })
}

/** The served slots no row drew: no live copy (`live`), no row claimed them (`claimed`), and a line to draw. */
export function otherSlots(data: AllowMoreSlots | null, live: Set<string>, claimed: Set<string>): UploadSlot[] {
  if (!data) return []
  return data.slots.filter((s) => !live.has(slotKey(s)) && !claimed.has(slotKey(s)) && drawsLine(s))
}

/** The officer's words, cut to a short line. */
export const clip = (s: string) => {
  const text = s.replace(/\s+/g, ' ').trim()
  // Grapheme clusters, so a Tamil vowel sign is never cut from its consonant; code points where Intl.Segmenter is missing.
  const Seg = (Intl as unknown as { Segmenter?: new (l: string, o: { granularity: string }) => { segment(t: string): Iterable<{ segment: string }> } }).Segmenter
  const c = Seg ? Array.from(new Seg('und', { granularity: 'grapheme' }).segment(text), (x) => x.segment) : Array.from(text)
  return c.length > 60 ? `${c.slice(0, 59).join('')}…` : c.join('')
}

/** Each slot's line name: its paper and member; a request slot adds the officer's words: the slot's served
 *  `prompt` first (an accepted request leaves the case detail), then the case's open request (or "Officer's
 *  request" when neither has words). Names that still repeat are numbered "(1)", "(2)" in served order. */
export function otherLines(slots: UploadSlot[], items: AdminResolutionItem[] | null | undefined, t: T) {
  const named = slots.map((slot) => {
    const name = slotName(slot.doc_type, slot.household_member, t)
    if (!slot.request_code) return { slot, name }
    const what = slot.prompt?.trim()
      || (items || []).find((i) => i.source === 'officer' && i.code === slot.request_code)?.prompt?.trim()
    const paper = what ? t('admin.scholarship.allowMore.requestOf', { what: clip(what) }) : t('admin.scholarship.allowMore.request')
    return { slot, name: t('admin.scholarship.allowMore.paperOf', { doc: name, paper }) }
  })
  return named.map((l) => {
    const same = named.filter((x) => x.name === l.name)
    return same.length > 1 ? { ...l, name: t('admin.scholarship.allowMore.nth', { doc: l.name, n: String(same.indexOf(l) + 1) }) } : l
  })
}

/** The "Other upload slots" block: one named line per slot, in served order; nothing when there is none. */
export function OtherUploadSlots({ slots, items, data, t, onAllow }: {
  slots: UploadSlot[]
  items: AdminResolutionItem[] | null | undefined
  data: AllowMoreSlots | null
  t: T
  onAllow: (slot: UploadSlot, label: string) => void
}) {
  if (!data || slots.length === 0) return null
  return (
    <div data-testid="allow-more-other">
      <p className="text-xs md:text-[10px] font-semibold uppercase tracking-widest text-ground-400 mb-1">{t('admin.scholarship.allowMore.otherTitle')}</p>
      <p className="text-xs md:text-[11px] text-ground-400 mb-1.5">{t('admin.scholarship.allowMore.otherNote')}</p>
      <ul className="max-md:divide-y max-md:divide-ground-100 md:space-y-1.5">
        {otherLines(slots, items, t).map((l) => (
          <li key={slotKey(l.slot)} className="py-2.5 md:rounded-lg md:border md:border-dashed md:border-ground-200 md:p-2.5">
            <AllowMoreRow slot={l.slot} data={data} t={t} label={l.name} paper={l.name} onAllow={() => onAllow(l.slot, l.name)} />
          </li>
        ))}
      </ul>
    </div>
  )
}
