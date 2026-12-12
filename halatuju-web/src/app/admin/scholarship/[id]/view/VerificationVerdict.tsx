'use client'

/**
 * THE VERIFICATION VERDICT — four horizontal fact tiles with their confidence band, the
 * course-switch banner, the Check-2 case summary and the expanded evidence for whatever is not
 * yet green.
 *
 * ⚠ Lifted out of `view.tsx` whole at code health H14. Every line below is the line it was.
 * F2 (fix plan): the band of each tile is the SERVED one (`app.ai_fact_bands`, computed once in
 * `apps/scholarship/fact_bands.py`); this file only draws it.
 * Request #90 P2d1 (mock v2, owner "mock ok"): the four tiles show the band
 * only (a grey "Waiting" tile while a card is still being read), and their reasons are one row each
 * under "Why the cards are not Certain", from the served `ai_card_notes` (Income since P2f2e). A card
 * with no served note (an older api) keeps today's tile and list.
 */
import {
  BAND_ORDER, BAND_TONE, INTERVIEW_SIGNALS, NOTE_CARDS, cardNoteLines, declaredCourse, factBandOf, factDetailItems,
  factSubtitleItem, interviewSignals, isWaitingTile, verdictItemKey,
} from '@/lib/officerCockpit'
import type { FactBand } from '@/lib/officerCockpit'
import { localiseParams } from '@/lib/actionCentre'
import { declineList } from '@/lib/declineList'
import type { AdminScholarshipDetail, AdminVerdictFact, AdminVerdictItem, VerdictCaseSummary } from '@/lib/admin-api'

import type { T } from './shared'

// Today's detail list, for every card WITHOUT a served note (a card it could not score by
// points, an older API, the serializer's fallback), so its reason (#804) is never lost. The soft
// signals move to "For the interview".
const legacyDetail = (f: AdminVerdictFact, band: FactBand) => {
  const d = factDetailItems(f, band)
  return { unresolved: d.unresolved, evidence: d.evidence.filter((e) => !INTERVIEW_SIGNALS.has(e.code)) }
}
const hasDetail = (f: AdminVerdictFact, band: FactBand, noted: ReadonlySet<string>) => {
  if (noted.has(f.fact)) return false
  const d = legacyDetail(f, band)
  return d.unresolved.length + d.evidence.length > 0
}

export function VerificationVerdict({ app, t, caseSummary }: {
  app: AdminScholarshipDetail
  t: T
  caseSummary: VerdictCaseSummary | null
}) {
  const bandOf = (f: AdminVerdictFact) => factBandOf(app.ai_fact_bands, f.fact, f.status)
  // Income S1b: a finding whose ticket the student declined ("I don't have this") says so on the
  // fact card too, with the reason and note (the same words as the Outstanding panel).
  const declined = new Map((app.resolution_items || [])
    .filter((r) => typeof r.params?.declined_reason === 'string').map((r) => [r.code, r] as const))
  const declinedLine = (code: string) => {
    const d = declined.get(code)
    if (!d) return null
    const note = typeof d.params.declined_note === 'string' && d.params.declined_note ? `, ${d.params.declined_note}` : ''
    return `${t('admin.scholarship.caveats.declined')}: ${t(`admin.scholarship.caveats.declinedReasons.${declineList(d)}.${String(d.params.declined_reason)}`)}${note}`
  }
  const resolve = (it: AdminVerdictItem) =>
    t(`admin.scholarship.verdict.item.${verdictItemKey(it)}`, localiseParams(it.params, t))
  const course = declaredCourse(app.verdict, t)
  const notes = (app.ai_card_notes || []).filter((n) => NOTE_CARDS.includes(n.card))
  // A card is note-driven only when a note is served FOR it; any other card keeps today's look.
  const noted: ReadonlySet<string> = new Set(notes.map((n) => n.card))
  const soft = interviewSignals(app.verdict, noted.has('income'))
  return (<>

      {/* ── Verification verdict — four horizontal tiles ───────────────────────── */}
      <div className="border-b border-ground-100 py-4 md:rounded-2xl md:border md:border-ground-200 md:bg-ground-0 md:p-5 md:shadow-sm">
        <div className="flex items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-base font-semibold tracking-tight text-ground-900">{t('admin.scholarship.verdict.title')}</h2>
            <p className="text-xs text-ground-500">{t('admin.scholarship.verdict.intro')}</p>
          </div>
        </div>
        {/* Horizontal tile row */}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {(app.verdict || []).map((f) => {
            const band = bandOf(f)
            // A card still being read waits (grey), unless its band is red: a red card blocks.
            const waiting = isWaitingTile(f, band)
            const tone = waiting ? 'grey' : BAND_TONE[band]
            const tileColour = {
              green: 'border-positive-200 bg-positive-50',
              amber: 'border-caution-200 bg-caution-50',
              blue: 'border-primary-200 bg-primary-50',
              red: 'border-critical-200 bg-critical-50',
              grey: 'border-ground-200 bg-ground-50',
            }[tone]
            const dotColour = {
              green: 'bg-positive-500',
              amber: 'bg-caution-500',
              blue: 'bg-brand-shape',
              red: 'bg-critical-500',
              grey: 'bg-ground-400',
            }[tone]
            const labelColour = {
              green: 'text-positive-700',
              amber: 'text-caution-700',
              blue: 'text-primary-700',
              red: 'text-critical-700',
              grey: 'text-ground-600',
            }[tone]
            // A card with a served note shows the band only: its reasons are its row below, so nothing
            // is cut off. A card with no note keeps today's
            // subtitle (#804: the confident disqualifier leads). A Certain card shows none, even while waiting.
            const subItem = factSubtitleItem(f, band)
            const subtitle = subItem ? resolve(subItem) : t(`admin.scholarship.verdict.status.${f.status}`)
            const showSubtitle = tone !== 'green' && band !== 'certain' && !noted.has(f.fact)
            const isGreen = tone === 'green'
            return (
              <div key={f.fact} data-testid={`verdict-tile-${f.fact}`}
                className={`min-w-0 rounded-lg border p-3 flex flex-col gap-1.5 ${tileColour}`}>
                <div className="flex items-center gap-1.5 min-w-0">
                  <span className={`h-2 w-2 rounded-full shrink-0 ${dotColour}`} aria-hidden />
                  <span className={`truncate text-xs font-semibold uppercase tracking-wide ${labelColour}`}>
                    {t(`admin.scholarship.verdict.fact.${f.fact}`)}
                  </span>
                  {isGreen && (
                    <span className="ml-auto shrink-0 text-positive-700 text-sm font-bold"
                      aria-label={t('admin.scholarship.verdict.status.verified')}>✓</span>
                  )}
                </div>
                {/* The estimative-probability band (Kent scale) the colour stands for. */}
                <p className={`text-xs md:text-[10px] font-semibold uppercase tracking-wide max-md:break-words ${labelColour}`}>
                  {waiting ? t('admin.scholarship.verdict.waiting') : t(`admin.scholarship.verdict.band.${band}`)}
                </p>
                {showSubtitle && (
                  <p className="text-xs md:text-[11px] text-ground-700 leading-tight line-clamp-2 break-words">{subtitle}</p>
                )}
              </div>
            )
          })}
          {(app.verdict || []).length === 0 && (
            <p className="col-span-4 text-sm text-ground-400 italic">{t('admin.scholarship.none')}</p>
          )}
        </div>
        {/* Legend — the confidence scale the tile colours encode (green→red). */}
        {(app.verdict || []).length > 0 && (
          <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs md:text-[10px] text-ground-400">
            {BAND_ORDER.map((key) => {
              const tn = BAND_TONE[key]
              return (
                <span key={key} className="flex items-center gap-1"
                  title={t(`admin.scholarship.verdict.bandHint.${key}`)}>
                  <span className={`h-2 w-2 rounded-full ${ {green:'bg-positive-500',blue:'bg-brand-shape',amber:'bg-caution-500',red:'bg-critical-500'}[tn] }`} aria-hidden />
                  {t(`admin.scholarship.verdict.band.${key}`)}
                  <span className="hidden md:inline normal-case"> — {t(`admin.scholarship.verdict.bandHint.${key}`)}</span>
                </span>
              )
            })}
          </div>
        )}
        {/* Course-switch banner (owner 2026-07-10): the live offer replaced a genuinely different
            prior offer (any→any). ALWAYS shown — survives the green-collapse — so a switch is never
            missed. Info (blue) not warning: a PUBLIC switch is acceptable; the pathway tile itself
            (red if it landed on a private/IPTS arm) carries the accept/reject. */}
        {(() => {
          const sw = (app.documents || []).find(
            (d) => d.doc_type === 'offer_letter' && d.pathway_check?.switched_from)
          const from = sw?.pathway_check?.switched_from
          if (!from) return null
          const pc = sw!.pathway_check!
          return (
            <div className="mt-3 flex items-start gap-2 rounded-lg border border-primary-100 bg-primary-50 p-2.5 text-xs text-primary-800">
              <span aria-hidden>⇄</span>
              <span>{t('admin.scholarship.verdict.item.pathway_switched', {
                from_programme: from.programme || '—',
                from_institution: from.institution || '—',
                to_programme: pc.programme || '—',
                to_institution: pc.institution || '—',
              })}</span>
            </div>
          )
        })()}
        {/* Check-2 case summary — the LLM briefing that "talks to the reviewer" (dark-flag aware;
            empty when every fact is Certain). Sits above the checklist, which is the audit trail.

            INFO, not a category swatch (Layer 1 F5). The indigo here was picked to say "a model
            wrote this, not a person" — but that is what the panel's own heading says, and the
            panel's JOB is to inform the reviewer. A category colour would have made provenance a
            decorative property of a block of prose. The capture chips further down ARE a category
            (deterministic vs model-derived) and do take a swatch. */}
        {caseSummary?.enabled && (caseSummary.summary || '').trim() && (
          <div className="mt-3 rounded-lg border border-info-100 bg-info-50/60 p-3 text-sm text-ground-700">
            {caseSummary.summary}
          </div>
        )}
        {/* "Why the cards are not Certain" (#90 P2d1, mock v2): one row per card
            that is not Certain, from the served card notes (Found / Needed, or "To
            make it Certain" for a card that does not block). A Certain card gets no row. A
            card with no served note keeps today's list, below the rows. */}
        {(notes.length > 0 || (app.verdict || []).some((f) => bandOf(f) !== 'certain' && hasDetail(f, bandOf(f), noted)) || soft.length > 0) && (
          <div className="mt-3 space-y-2 border-t border-ground-100 pt-3" data-testid="verdict-why">
            {(notes.length > 0 || (app.verdict || []).some((f) => bandOf(f) !== 'certain' && hasDetail(f, bandOf(f), noted))) && (
              <h3 className="text-xs font-semibold text-ground-700">{t('admin.scholarship.verdict.notes.title')}</h3>
            )}
            {(app.verdict || []).filter((f) => noted.has(f.fact)).map((f) => {
              const note = notes.find((n) => n.card === f.fact)
              if (!note) return null
              const lines = cardNoteLines(note, t, { declaredCourse: course })
              return (
                <div key={`note-${f.fact}`} data-testid={`verdict-row-${f.fact}`}
                  className="grid gap-1 text-xs text-ground-700 sm:grid-cols-[6.5rem_1fr]">
                  <span className="font-semibold text-ground-900">{t(`admin.scholarship.verdict.fact.${f.fact}`)}</span>
                  <div className="min-w-0 space-y-0.5 break-words">
                    {lines.found.length > 0 && (
                      <p>
                        <b>{t('admin.scholarship.verdict.notes.found')}</b>
                        {lines.found.map((s, i) => (
                          <span key={i}>{' '}{s.text}{s.points && <span className="text-ground-500"> ({s.points})</span>}.</span>
                        ))}
                      </p>
                    )}
                    {lines.needLabel && (
                      <p className="text-ground-600">
                        <b>{t(lines.needLabel)}</b> {lines.needed.join(' ')}
                      </p>
                    )}
                    {/* Income S1b: the student's "I don't have this" answer, kept from the old list. */}
                    {f.fact === 'income' && f.unresolved.map((it) => declinedLine(it.code)).filter(Boolean).map((why, i) => (
                      <p key={`d${i}`} className="text-primary-700">{why}</p>
                    ))}
                  </div>
                </div>
              )
            })}
            {(app.verdict || []).map((f) => {
              const band = bandOf(f)
              if (band === 'certain' || !hasDetail(f, band, noted)) return null
              const detail = legacyDetail(f, band)
              return (
                <div key={`detail-${f.fact}`} data-testid={`verdict-detail-${f.fact}`} className="text-xs text-ground-600">
                  <span className="font-medium text-ground-500 uppercase text-xs md:text-[10px] tracking-wide">
                    {t(`admin.scholarship.verdict.fact.${f.fact}`)}
                  </span>
                  {/* Findings first (the active reasoning — e.g. the STR verdict leads the
                      income story), then the supporting confirmations. */}
                  {detail.unresolved.map((it, i) => {
                    const why = declinedLine(it.code)
                    return (
                      <div key={`u${i}`} className="ml-2 flex items-start gap-1 mt-0.5">
                        <span className="text-caution-700 shrink-0">•</span>
                        <span>
                          {resolve(it)}
                          {why && <span className="block break-words text-primary-700">{why}</span>}
                        </span>
                      </div>
                    )
                  })}
                  {detail.evidence.map((it, i) => (
                    <div key={`e${i}`} className="ml-2 flex items-start gap-1 mt-0.5">
                      <span className="text-positive-700 shrink-0">✓</span>
                      <span>{resolve(it)}</span>
                    </div>
                  ))}
                </div>
              )
            })}
            {/* Soft signals cost no points: one line, for the interview (key doc v1.2). */}
            {soft.length > 0 && (
              <p className="text-xs text-ground-600" data-testid="verdict-interview">
                <b>{t('admin.scholarship.verdict.notes.forInterview')}</b> {soft.map(resolve).join(' ')}
              </p>
            )}
          </div>
        )}
      </div>

  </>)
}
