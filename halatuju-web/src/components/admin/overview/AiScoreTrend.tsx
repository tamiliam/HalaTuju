'use client'
/**
 * E13: "AI score by month", one line graph, hand-made SVG (no library, the shared Charts.tsx is not used:
 * it cannot hold a fixed 0 to 100 axis or keyboard focus).
 *
 * ⚠⚠ **THE BROWSER ONLY DRAWS.** Every score, point and count was served (`score.by_month`, oldest first).
 * A month the server did not list is a GAP: no point, and the line does not bridge it. A score below 0
 * sits at 0 on the line; the box and the screen-reader text keep the true figure.
 *
 * ⚠ One native `<button>` per month sits over the picture, in time order. Hover and focus show the
 * same box; blur, mouse-leave and Escape hide it.
 */

import { useEffect, useRef, useState } from 'react'
import type { MonthScore } from '@/lib/admin-api'
import { scorePct, signed } from './AiPredictionTables'
import type { Translate } from './sectionTypes'

/** ⚠ The i18n guard resolves `${K}.` templates by this LITERAL name. */
const K = 'admin.programmeOverview.aiPrediction'

const PL = 44, PR = 12, PT = 16, PH = 170, H = 218, HIT = 44, TIP_W = 164
const TICKS = [0, 25, 50, 75, 100] as const
const NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const yOf = (v: number): number => PT + ((100 - v) / 100) * PH
const idx = (m: string): number => Number(m.slice(0, 4)) * 12 + Number(m.slice(5, 7)) - 1
/** "2026-08" as "Aug 2026" (fixed English short names: no locale call, no helper import). */
export const monthLabel = (m: string): string => `${NAMES[Number(m.slice(5, 7)) - 1] ?? m.slice(5, 7)} ${m.slice(0, 4)}`

interface Dot { m: MonthScore; slot: number; x: number; y: number | null }

function place(months: readonly MonthScore[], plotW: number, span: number): Dot[] {
  const first = idx(months[0].month)
  return months.map((m) => {
    const slot = idx(m.month) - first
    const y = m.score_pct === null ? null : yOf(Math.min(100, Math.max(0, m.score_pct)))
    return { m, slot, x: PL + ((slot + 0.5) * plotW) / span, y }
  })
}

/** Runs of neighbouring calendar months that each have a score: a gap or a null ends a run. */
function runs(dots: readonly Dot[]): Dot[][] {
  const out: Dot[][] = []
  dots.forEach((d, i) => {
    const prev = dots[i - 1]
    if (d.y === null) return
    if (prev && prev.y !== null && prev.slot === d.slot - 1) out[out.length - 1].push(d)
    else out.push([d])
  })
  return out
}

function Picture({ dots, width, step, active, label }: {
  dots: readonly Dot[]; width: number; step: number; active: number; label: string
}) {
  const last = dots.length - 1
  return (
    <svg role="img" aria-label={label} viewBox={`0 0 ${width} ${H}`} className="block h-auto w-full text-brand-fill"
      style={{ minHeight: 180 }} data-testid="ai-trend-svg">
      {TICKS.map((v) => (
        <g key={v}>
          <line x1={PL} x2={width - PR} y1={yOf(v)} y2={yOf(v)} className="stroke-ground-200" strokeWidth="1" />
          <text x={PL - 6} y={yOf(v) + 4} textAnchor="end" fontSize="11" className="fill-ground-500">{`${v}%`}</text>
        </g>
      ))}
      {runs(dots).map((r) => r.length > 1 && (
        <path key={r[0].m.month} data-testid="ai-trend-seg" fill="none" stroke="currentColor" strokeWidth="2"
          strokeLinejoin="round" strokeLinecap="round" d={r.map((d, i) => `${i ? 'L' : 'M'}${d.x},${d.y}`).join(' ')} />
      ))}
      {dots.map((d, i) => d.y !== null && (
        <circle key={d.m.month} data-testid="ai-trend-dot" cx={d.x} cy={d.y} r={i === active ? 6 : 4.5}
          fill="currentColor" className="stroke-ground-0" strokeWidth="2" />
      ))}
      {dots[last].y !== null && (
        <text x={dots[last].x} y={(dots[last].y as number) - 10} textAnchor="middle" fontSize="12" fontWeight="600"
          className="fill-ground-900">{scorePct(dots[last].m.score_pct)}</text>
      )}
      {dots.map((d) => d.slot % step === 0 && (
        <text key={d.m.month} x={d.x} y={H - 6} textAnchor="middle" fontSize="11" className="fill-ground-600">
          {monthLabel(d.m.month)}
        </text>
      ))}
    </svg>
  )
}

function Tip({ t, d, width }: { t: Translate; d: Dot; width: number }) {
  const left = d.x > width / 2 ? Math.max(4, d.x - 12 - TIP_W) : Math.min(d.x + 12, width - TIP_W - 4)
  return (
    <div className="pointer-events-none absolute top-1 flex flex-col gap-0.5 rounded-lg bg-ground-900 px-3 py-2 text-xs text-ground-0"
      style={{ left, width: TIP_W }} data-testid="ai-trend-tip">
      <span className="font-semibold">{monthLabel(d.m.month)}</span>
      <span>{t(`${K}.scoreTile`)} {scorePct(d.m.score_pct)}</span>
      <span>{t(`${K}.lost`, { points: signed(d.m.lost) })}</span>
      <span>{t(`${K}.nApplications`, { n: String(d.m.applications) })}</span>
    </div>
  )
}

export function AiScoreTrend({ t, months, caption }: { t: Translate; months: readonly MonthScore[]; caption: string }) {
  const [active, setActive] = useState(-1)
  const [measured, setMeasured] = useState(640)
  const box = useRef<HTMLDivElement>(null)
  const has = months.length > 0
  useEffect(() => {
    const read = () => { const w = box.current?.clientWidth ?? 0; if (w > 0) setMeasured(w) }
    read()
    window.addEventListener('resize', read)
    return () => window.removeEventListener('resize', read)
  }, [has])

  const sorted = [...months].sort((a, b) => a.month.localeCompare(b.month))
  const span = has ? idx(sorted[sorted.length - 1].month) - idx(sorted[0].month) + 1 : 1
  const width = Math.max(measured, span * HIT + PL + PR)
  const plotW = width - PL - PR
  const dots = has ? place(sorted, plotW, span) : []
  const step = Math.ceil(64 / (plotW / span))
  return (
    <div className="space-y-2" data-testid="ai-score-trend">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h3 className="m-0 text-sm font-semibold text-ground-900">{t(`${K}.trendTitle`)}</h3>
        <span className="text-xs text-ground-600" data-testid="ai-trend-caption">{caption}</span>
      </div>
      {has ? (
        <div ref={box} className="overflow-x-auto">
          <div className="relative" style={{ width }} onKeyDown={(e) => { if (e.key === 'Escape') setActive(-1) }}>
            <Picture dots={dots} width={width} step={step} active={active}
              label={t(`${K}.trendAria`, { n: String(dots.length) })} />
            <div className="absolute inset-0" onMouseLeave={() => setActive(-1)}>
              {dots.map((d, i) => {
                const hit = Math.max(HIT, plotW / span)
                return (
                  <button key={d.m.month} type="button" data-testid="ai-trend-point"
                    aria-label={t(`${K}.trendPoint`, { month: monthLabel(d.m.month), score: scorePct(d.m.score_pct),
                      lost: signed(d.m.lost), n: String(d.m.applications) })}
                    onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(-1)}
                    className="absolute bottom-0 top-0 cursor-default border-0 bg-transparent p-0 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-fill"
                    style={{ left: d.x - hit / 2, width: hit }} />
                )
              })}
            </div>
            {active >= 0 && dots[active] && <Tip t={t} d={dots[active]} width={width} />}
          </div>
        </div>
      ) : (
        <p className="text-sm text-ground-500" data-testid="ai-trend-empty">{t(`${K}.trendEmpty`)}</p>
      )}
    </div>
  )
}
