'use client'

/**
 * THE PATHWAY CHECKLISTS — the offer letter's clinical facts, and the soft chip a supporting
 * document earns from the name/address read.
 *
 * ⚠ THE SAME MOVE AS `./checklists.tsx` (code health H14) and split off it only because one file
 * holding both would have been 615 lines, over the 600-line standard a NEW file may not cross.
 * The row drawing (`chipRows`) is shared and comes from there.
 */
import type { ReactNode } from 'react'
import type { ApplicantDocument } from '@/lib/api'

import { CHIP_SYMBOL, STATE_COLOURS, type ChipState } from '@/lib/docChips'
import { offerActionKey, offerStudentChips } from '@/lib/offerStudentChips'

import { chipRows } from './checklists'

// ── Offer-letter chips (chip S7, 1 Dec 2026) ─────────────────────────────
// ONE rule for both screens: the served chips (or the web fallback in `@/lib/offerStudentChips`) are drawn
// as rows, in order: Type (only when the letter is not genuine), Name, IC No, Course, Reporting date (the
// field name only; an amber / red one has the line saying what the student does next), then the values
// copied off the letter (programme, institution, issued by, date, address) as plain values, the value only.
// The Reporting date read comes ONLY from its chip's `value` (the server sends it on a green chip, and on a
// grey one under a red Type), never from `pathway_check` again: one source, no double date.

export function OfferLetterChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.pathway_check
  if (!chk) return null

  const chips = offerStudentChips(doc)
  const value: Record<string, string | undefined> = { name: chk.candidate_name, icNo: chk.candidate_nric, reportingDate: '' }
  const row = (label: string, text: string) => (
    <div className="flex items-start justify-between gap-2 py-1.5">
      <p className="min-w-0 text-xs text-ground-700">
        <span className="font-medium text-ground-600">{label}: </span>
        <span className="break-words">{text || '—'}</span>
      </p>
    </div>
  )

  // The offer is for a genuinely different college/programme than declared. The Course chip is AMBER, never
  // red (owner's chip table, 2026-11-02: a different pathway is not a fault in the letter), and it is NEVER a
  // block: Cikgu Gopal reassures, and the student confirms which is final when they submit (Check 2).
  const isMismatch = chk.pathway === 'mismatch'

  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {chipRows(chips, t, value, offerActionKey, 'scholarship.docs.offerCheck.')}
      {chips.filter((c) => c.kind === 'plain').map((c) => <div key={c.key}>{row(t(c.label ?? `scholarship.docs.offerCheck.${c.key}`), String(c.value ?? ''))}</div>)}
      {isMismatch && (chk.declared_programme || chk.declared_institution) ? (
        <p className="py-1.5 text-xs text-caution-700">
          {t('scholarship.docs.pathwayCheck.declaredNote')}{' '}
          <span className="font-medium">
            {[chk.declared_programme, chk.declared_institution].filter(Boolean).join(' · ')}
          </span>
        </p>
      ) : null}
      {startYearLine(chk.start_year_note?.years, t)}
    </div>
  )
}

/** H3a, owner ruling "1A" (2026-11-15): the short reason a student sees when their course started
 *  outside the gift's years. Not a block (a reviewer still decides). Nothing without years. */
export function startYearLine(years: number[] | undefined, t: (key: string) => string): ReactNode {
  if (!years || years.length === 0) return null
  const text =
    years.length === 1
      ? t('documentsTab.pathwayCheck.startYearOne').replace('{year}', String(years[0]))
      : t('documentsTab.pathwayCheck.startYearMany')
          .replace('{years}', years.slice(0, -1).join(', '))
          .replace('{last}', String(years[years.length - 1]))
  return (
    <p className="py-1.5 text-xs text-caution-700" data-testid="offer-start-year-note">
      {text}
    </p>
  )
}

// ── Supporting-doc soft chip (name/address presence, S) ──────────────────

function supportingChipVariant(doc: ApplicantDocument): 'good' | 'name-missing' | 'address-missing' | 'unreadable' | null {
  const nm = doc.vision_name_match
  if (!nm) return null   // not a checked supporting doc, or Vision hasn't run
  const am = doc.vision_address_match
  if (nm === 'unreadable' || am === 'unreadable') return 'unreadable'
  if (nm === 'not_found') return 'name-missing'
  if (am === 'not_found') return 'address-missing'
  return 'good'   // name found; address found or not applicable
}

// Document-assist verdict (Gemini extraction) takes precedence over the
// deterministic presence chip when it has run — it's richer + more specific.
function assistTone(verdict: string): 'good' | 'warn' | 'info' {
  if (verdict === 'ok') return 'good'
  if (verdict === 'unreadable' || verdict === 'review_manually') return 'info'
  return 'warn'   // name_mismatch / address_mismatch / wrong_doc
}

export function SupportingDocChip({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  // The one colour map: good = green, the warnings = amber, the rest grey.
  const toneState = (tone: string): ChipState =>
    tone === 'good' ? 'green' : tone === 'info' || tone === 'unreadable' ? 'grey' : 'amber'
  const chip = (tone: string, text: string) => (
    <div className="mt-2">
      <span className={`inline-flex items-start gap-1.5 rounded-full px-3 py-1.5 text-xs ring-1 ${STATE_COLOURS[toneState(tone)].chip}`}>
        {CHIP_SYMBOL[toneState(tone)] && <span aria-hidden>{CHIP_SYMBOL[toneState(tone)]}</span>}
        <span>{text}</span>
      </span>
      <p className="mt-1 text-xs text-ground-400">{t('scholarship.docs.vision.note')}</p>
    </div>
  )
  // Prefer the Gemini doc-assist verdict when it ran.
  const av = doc.vision_fields?.student_verdict
  if (av) {
    const tone = assistTone(av)
    return chip(tone, t(`scholarship.docs.assist.${av}`))
  }
  // Fallback: the deterministic name/address presence chip.
  const variant = supportingChipVariant(doc)
  if (!variant) return null
  return chip(variant, t(`scholarship.docs.match.${variant}`))
}