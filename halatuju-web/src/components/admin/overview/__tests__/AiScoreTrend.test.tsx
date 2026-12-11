/**
 * @jest-environment jsdom
 *
 * E13: the "AI score by month" line graph. Made-up figures, the REAL English messages. Pinned here:
 *  * the y axis is fixed 0 to 100 (ticks 0, 25, 50, 75, 100);
 *  * a month the server did not list is a GAP: the line does not bridge it;
 *  * one month is a dot, no months is the empty text;
 *  * one native button per month, in time order, each with the full sentence as its label;
 *  * hover and focus show the same box, blur and Escape hide it;
 *  * a score below 0 sits at 0 on the line while the box keeps the true figure.
 */
import { fireEvent, render, screen, within } from '@testing-library/react'

import en from '@/messages/en.json'
import type { MonthScore } from '@/lib/admin-api'
import { AiPredictionBlock } from '../AiPredictionSection'
import { AiScoreTrend, monthLabel } from '../AiScoreTrend'
import { metrics } from '@/test/aiPredictionFixture'

// TableFrame reads useT for its own scroll hints only; the text comes from the t prop.
jest.mock('@/lib/i18n', () => ({
  ...jest.requireActual('@/lib/i18n'),
  useT: () => ({ t: (k: string) => k, locale: 'en' }),
}))

const lookup = (key: string): string | undefined =>
  key.split('.').reduce<unknown>((o, k) => (o && typeof o === 'object' ? (o as Record<string, unknown>)[k] : undefined), en) as string | undefined

const t = (key: string, params?: Record<string, string>): string => {
  const raw = lookup(key)
  if (typeof raw !== 'string') return key
  return raw.replace(/\{(\w+)\}/g, (_m, p: string) => params?.[p] ?? `{${p}}`)
}

const month = (m: string, score: number | null, lost = -10, applications = 5): MonthScore => ({
  month: m, applications, points: 0, best: 0, lost, score_pct: score,
})

const draw = (months: MonthScore[], caption = 'Points lost so far: x') =>
  render(<AiScoreTrend t={t} months={months} caption={caption} />)

describe('the axis and the picture', () => {
  it('draws the five ticks 0 to 100 and the title, with an img role and a count in its label', () => {
    draw([month('2026-08', 52), month('2026-09', 55)])
    const svg = screen.getByRole('img')
    expect(svg.getAttribute('aria-label')).toBe('AI score by month, 2 months')
    const ticks = Array.from(svg.querySelectorAll('text')).map((x) => x.textContent)
    for (const v of ['0%', '25%', '50%', '75%', '100%']) expect(ticks).toContain(v)
    expect(screen.getByText('AI score by month')).toBeTruthy()
    expect(svg.getAttribute('viewBox')).toMatch(/^0 0 \d+ \d+$/)
  })

  it('prints the month in the short form', () => {
    expect(monthLabel('2026-08')).toBe('Aug 2026')
    expect(monthLabel('2026-12')).toBe('Dec 2026')
  })

  it('draws one line for neighbouring months', () => {
    draw([month('2026-08', 52), month('2026-09', 55), month('2026-10', 58)])
    expect(screen.getAllByTestId('ai-trend-seg')).toHaveLength(1)
    expect(screen.getAllByTestId('ai-trend-dot')).toHaveLength(3)
  })

  it('does not bridge a missing month: two separate segments', () => {
    draw([month('2026-06', 40), month('2026-07', 45), month('2026-09', 50), month('2026-10', 55)])
    expect(screen.getAllByTestId('ai-trend-seg')).toHaveLength(2)
    expect(screen.getAllByTestId('ai-trend-dot')).toHaveLength(4)
    // 4 months drawn, 4 buttons: the missing month has none.
    expect(screen.getAllByTestId('ai-trend-point')).toHaveLength(4)
  })

  it('draws no dot for a listed month with no score and does not bridge it (two lone dots, no line)', () => {
    draw([month('2026-08', 52), { ...month('2026-09', null, 0, 0), applications: 0 }, month('2026-10', 58)])
    // The null month ends the run: each side is one lone month, and a lone month is a dot with no segment.
    expect(screen.queryAllByTestId('ai-trend-seg')).toHaveLength(0)
    expect(screen.getAllByTestId('ai-trend-dot')).toHaveLength(2)
    // The server listed all three months, so all three keep a button.
    expect(screen.getAllByTestId('ai-trend-point')).toHaveLength(3)
  })

  it('draws a single month as a dot with no line', () => {
    draw([month('2026-09', 63)])
    expect(screen.queryAllByTestId('ai-trend-seg')).toHaveLength(0)
    expect(screen.getAllByTestId('ai-trend-dot')).toHaveLength(1)
  })

  it('says there are not enough months when there are none, and draws no graph', () => {
    draw([])
    expect(screen.getByTestId('ai-trend-empty').textContent).toBe('Not enough months to draw a line yet.')
    expect(screen.queryByRole('img')).toBeNull()
  })

  it('shows the caption beside the title', () => {
    draw([month('2026-08', 52)], 'Points lost so far: −431 · Most from Income (−186)')
    expect(screen.getByTestId('ai-trend-caption').textContent).toBe('Points lost so far: −431 · Most from Income (−186)')
  })
})

describe('the month buttons', () => {
  const months = [month('2026-09', 55, -64, 38), month('2026-08', 52, -38, 21), month('2026-10', 58, -142, 86)]

  it('is one native button per month, in time order, with the full sentence as its label', () => {
    draw(months)
    const buttons = screen.getAllByTestId('ai-trend-point')
    expect(buttons.map((b) => b.tagName)).toEqual(['BUTTON', 'BUTTON', 'BUTTON'])
    expect(buttons.every((b) => b.getAttribute('type') === 'button' && b.getAttribute('role') === null)).toBe(true)
    expect(buttons.map((b) => b.getAttribute('aria-label'))).toEqual([
      'Aug 2026: score 52%, points lost −38, 21 applications',
      'Sep 2026: score 55%, points lost −64, 38 applications',
      'Oct 2026: score 58%, points lost −142, 86 applications',
    ])
  })

  it('has a hit area at least 44 px wide', () => {
    draw(months)
    for (const b of screen.getAllByTestId('ai-trend-point')) {
      expect(parseFloat((b as HTMLElement).style.width)).toBeGreaterThanOrEqual(44)
    }
  })

  it('shows the box on focus with month, score, points lost and applications; blur hides it', () => {
    draw(months)
    expect(screen.queryByTestId('ai-trend-tip')).toBeNull()
    const sep = screen.getByRole('button', { name: /Sep 2026/ })
    fireEvent.focus(sep)
    const tip = screen.getByTestId('ai-trend-tip')
    expect(tip.textContent).toContain('Sep 2026')
    expect(tip.textContent).toContain('AI score 55%')
    expect(tip.textContent).toContain('lost −64')
    expect(tip.textContent).toContain('38 applications')
    fireEvent.blur(sep)
    expect(screen.queryByTestId('ai-trend-tip')).toBeNull()
  })

  it('shows the same box on hover and hides it when the pointer leaves', () => {
    draw(months)
    const aug = screen.getByRole('button', { name: /Aug 2026/ })
    fireEvent.mouseEnter(aug)
    expect(screen.getByTestId('ai-trend-tip').textContent).toContain('21 applications')
    fireEvent.mouseLeave(aug.parentElement as HTMLElement)
    expect(screen.queryByTestId('ai-trend-tip')).toBeNull()
  })

  it('hides the box on Escape', () => {
    draw(months)
    const oct = screen.getByRole('button', { name: /Oct 2026/ })
    fireEvent.focus(oct)
    expect(screen.getByTestId('ai-trend-tip')).toBeTruthy()
    fireEvent.keyDown(oct, { key: 'Escape' })
    expect(screen.queryByTestId('ai-trend-tip')).toBeNull()
  })

  it('keeps a score below 0 at the 0 line while the box and the label keep the true figure', () => {
    draw([month('2026-08', -12, -90, 7), month('2026-09', 0)])
    const dots = screen.getAllByTestId('ai-trend-dot')
    expect(dots[0].getAttribute('cy')).toBe(dots[1].getAttribute('cy'))
    const aug = screen.getByRole('button', { name: /Aug 2026/ })
    expect(aug.getAttribute('aria-label')).toBe('Aug 2026: score −12%, points lost −90, 7 applications')
    fireEvent.focus(aug)
    expect(within(screen.getByTestId('ai-trend-tip')).getByText('AI score −12%')).toBeTruthy()
  })

  it('keeps the box inside the graph at the right-hand edge', () => {
    draw([month('2026-08', 52), month('2026-09', 55)])
    fireEvent.focus(screen.getByRole('button', { name: /Sep 2026/ }))
    const tip = screen.getByTestId('ai-trend-tip')
    const left = parseFloat(tip.style.left)
    const svgW = Number(screen.getByRole('img').getAttribute('viewBox')?.split(' ')[2])
    expect(left).toBeGreaterThanOrEqual(0)
    expect(left + parseFloat(tip.style.width)).toBeLessThanOrEqual(svgW)
  })
})

describe('inside the AI prediction box', () => {
  const withMonths = (lost: number, most: boolean) => {
    const ai = metrics()
    ai.score = { ...ai.score, lost, most_lost: most ? ai.score.most_lost : null, by_month: [month('2026-08', 52)] }
    return ai
  }

  it('draws the graph in place of the two tiles', () => {
    render(<AiPredictionBlock ai={withMonths(-390, true)} t={t} />)
    expect(screen.getByTestId('ai-score-trend')).toBeTruthy()
    expect(screen.queryByTestId('ai-tile-score')).toBeNull()
    expect(screen.queryByTestId('ai-tile-lost')).toBeNull()
  })

  it('reads "No points lost" in the caption when nothing was lost', () => {
    render(<AiPredictionBlock ai={withMonths(0, false)} t={t} />)
    expect(screen.getByTestId('ai-trend-caption').textContent).toBe('No points lost')
  })

  it('shows the empty text, and does not crash, when an old server sent no by_month', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} />)
    expect(screen.getByTestId('ai-trend-empty')).toBeTruthy()
  })
})
