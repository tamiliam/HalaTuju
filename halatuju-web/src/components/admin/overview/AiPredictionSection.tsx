'use client'
/**
 * F4b: "AI prediction" — how good the AI's prediction was, in marks (owner design 2026-11-23).
 * Drawn on the Programme Overview (a section the server sends) and at the foot of the Programmes
 * page (all programmes together). One block, two homes: `AiPredictionBlock` is the whole thing.
 *
 * ⚠⚠ **THE BROWSER ONLY FORMATS** (`docs/domain-rules.md`, serve — never derive in the browser).
 * The score, the points, the five outcome counts, the top reasons and who may see what were all
 * decided on the server (`ai_score.py`, `prediction_metrics.py`). This file prints them.
 *
 * ⚠⚠ **EVERY BLOCK APPEARS BY PRESENCE, NEVER BY ROLE.** There is no role check in this file. The
 * reviewer table shows only when `by_reviewer` arrived; the "For the AI team" fold shows only when
 * `ai_team` arrived (a super's only); the whole section is `null` when its slice is absent (a
 * reviewer gets no card at all: the server refuses or omits it).
 */

import { useState, type JSX, type ReactNode } from 'react'
import type { AiOutcome, VerdictMetrics } from '@/lib/admin-api'
import { DoubtList, FactTable, ReviewerTable, VersionTable, factName, scorePct, signed } from './AiPredictionTables'
import { AiScoreTrend } from './AiScoreTrend'
import type { SectionProps, Translate } from './sectionTypes'

/** ⚠ The i18n guard resolves `${K}.` templates by this LITERAL name. */
const K = 'admin.programmeOverview.aiPrediction'

const H3 = 'text-sm font-semibold text-ground-900'
const HINT = 'mt-1.5 text-xs text-ground-500'

const LEGEND: ReadonlyArray<readonly [AiOutcome, string]> = [
  ['right_sure', 'text-positive-800'], ['right_leaning', 'text-positive-700'], ['unsure', 'text-ground-600'],
  ['wrong_leaning', 'text-caution-800'], ['wrong_sure', 'text-critical-800'],
]

/** "Points lost so far: −431 · most from Income (−186)", or the plain "No points lost". */
function trendCaption(t: Translate, score: VerdictMetrics['score']): string {
  if (!score.most_lost) return t(`${K}.nothingLost`)
  const most = t(`${K}.mostFrom`, { fact: factName(t, score.most_lost.fact), points: signed(score.most_lost.points) })
  return `${t(`${K}.pointsLostSoFar`, { points: signed(score.lost) })} · ${most}`
}

/** A folding part: a real button (native Enter and Space) with a chevron and `aria-expanded`. The
 *  state is local and stored nowhere; a closed fold does not draw its content. */
function Fold({ title, open: start = true, testId, box = '', btn = 'text-sm text-ground-900', small = false, children }: {
  title: string; open?: boolean; testId?: string; box?: string; btn?: string; small?: boolean; children: ReactNode
}) {
  const [open, setOpen] = useState(start)
  return (
    <div className={box} data-testid={testId}>
      <h3 className="m-0">
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className={`flex min-h-11 w-full items-center justify-between gap-3 text-left font-semibold focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-fill ${btn}`}>
          <span>{title}</span>
          <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
            strokeLinejoin="round" className={`shrink-0 transition-transform ${small ? 'h-4 w-4' : 'h-5 w-5'} ${open ? 'rotate-180' : ''}`}>
            <path d="m6 9 6 6 6-6" />
          </svg>
        </button>
      </h3>
      {open && children}
    </div>
  )
}

function Legend({ t }: { t: Translate }) {
  return (
    <Fold title={t(`${K}.howScoring`)} open={false} small testId="ai-legend-fold"
      box="mt-2 rounded-lg border border-ground-200 bg-ground-50 px-3" btn="text-sm text-ground-800">
      <ul className="space-y-1 pb-3 text-xs text-ground-600" data-testid="ai-legend">
        {LEGEND.map(([o, colour]) => (
          <li key={o}>
            <b className={colour}>{t(`${K}.outcome.${o}`)} ({t(`${K}.points.${o}`)}):</b>{' '}
            {t(`${K}.meaning.${o}`)}
          </li>
        ))}
      </ul>
    </Fold>
  )
}

function AiTeam({ ai, t }: { ai: NonNullable<VerdictMetrics['ai_team']>; t: Translate }) {
  return (
    <Fold title={t(`${K}.aiTeam`)} testId="ai-team" box="rounded-xl border border-brand-fill/30 bg-brand-fill/5 px-4"
      btn="text-sm text-brand-fill">
      <div className="space-y-5 pb-4 pt-1">
        <p className="text-xs text-ground-600">{t(`${K}.aiTeamOnly`)}</p>
        {ai.doubt_codes.length > 0 && (
          <div data-testid="ai-doubts">
            <h3 className={`${H3} mb-2`}>{t(`${K}.doubts`)}</h3>
            <DoubtList t={t} rows={ai.doubt_codes} />
          </div>
        )}
        {ai.by_version.length > 0 && (
          <Fold title={t(`${K}.byVersion`)} testId="ai-by-version">
            <div className="pb-2"><VersionTable t={t} versions={ai.by_version} /></div>
          </Fold>
        )}
      </div>
    </Fold>
  )
}

/** The whole section. `note` is the small grey words beside the heading ("All programmes together."). */
export function AiPredictionBlock({ ai, t, note }: { ai: VerdictMetrics; t: Translate; note?: string }) {
  const score = ai.score
  if (!score) return null
  const empty = score.facts === 0
  return (
    <section className="min-w-0 space-y-5 rounded-xl border border-ground-200 bg-ground-0 p-4" data-testid="overview-ai-prediction">
      <div>
        <h2 className="text-base font-semibold text-ground-900">
          {t(`${K}.title`)}
          {note && <span className="ml-2 text-xs font-normal text-ground-500">{note}</span>}
        </h2>
        <span className="mt-1.5 inline-block rounded-full bg-brand-fill/10 px-3 py-1 text-sm font-semibold text-brand-fill"
          data-testid="ai-applications">{t(`${K}.nApplications`, { n: String(ai.applications) })}</span>
        {score.not_scored > 0 && (
          <p className={HINT} data-testid="ai-not-scored">{t(`${K}.notScored`, { n: String(score.not_scored) })}</p>
        )}
      </div>

      {empty ? (
        <p className="text-sm text-ground-500" data-testid="ai-empty">{t(`${K}.empty`)}</p>
      ) : (
        <>
          <AiScoreTrend t={t} months={score.by_month ?? []} caption={trendCaption(t, score)} />

          <Fold title={t(`${K}.byFact`)} testId="ai-by-fact">
            <p className={HINT}>{t(`${K}.byFactHint`)}</p>
            <Legend t={t} />
            <div className="mt-3"><FactTable t={t} facts={score.by_fact} /></div>
          </Fold>

          {ai.by_reviewer && (
            <Fold title={t(`${K}.byReviewer`)} testId="ai-by-reviewer">
              <ReviewerTable t={t} rows={ai.by_reviewer} />
            </Fold>
          )}

          {ai.ai_team && <AiTeam ai={ai.ai_team} t={t} />}
        </>
      )}
    </section>
  )
}

/** e12: the "AI score" stat card: the last tile of the funnel, and the last card of the Programmes
 *  page strip (there with the strip's own `box`). `null` when the AI slice did not arrive. */
export function AiScoreTile({ ai, t, box = 'rounded-xl border border-ground-200 bg-ground-0 p-3.5 max-md:p-3', strip = false }: {
  ai?: VerdictMetrics | null; t: Translate; box?: string; strip?: boolean
}) {
  if (!ai?.score) return null
  // `strip`: the Programmes page's pending strip, where the label and figure match the tiles beside it.
  return (
    <div className={box} data-testid="ai-score-tile">
      <div className={strip ? 'text-xs font-semibold uppercase tracking-wider text-ground-500' : 'text-[11px] font-medium text-ground-500'}>{t(`${K}.scoreTile`)}</div>
      <div className={strip ? 'text-right sm:mt-1 sm:block sm:text-left' : undefined}>
        <div className={strip ? 'text-2xl font-semibold tabular-nums text-ground-900' : 'mt-0.5 text-xl font-semibold tabular-nums text-ground-900 max-md:text-base'}>{scorePct(ai.score.score_pct)}</div>
        <div className="mt-0.5 text-[11px] text-ground-400">{t(`${K}.nApplications`, { n: String(ai.applications) })}</div>
      </div>
    </div>
  )
}

/** The Programme Overview's renderer: this section, or nothing when the slice did not arrive. */
export function AiPredictionSection({ data, t }: SectionProps): JSX.Element | null {
  if (!data.ai_prediction) return null
  return (
    <div className="mt-6">
      <AiPredictionBlock ai={data.ai_prediction} t={t} />
    </div>
  )
}
