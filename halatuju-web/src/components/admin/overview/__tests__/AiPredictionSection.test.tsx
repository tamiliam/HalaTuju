/**
 * @jest-environment jsdom
 *
 * F4b: the "AI prediction" card, scored in marks. Pinned here, with made-up figures and the REAL
 * English messages (so a key that does not exist shows up as the raw key in a failing assertion):
 *  * the figures the server sent are the figures printed — score %, points of best, points lost;
 *  * a score BELOW 0 prints with a minus sign;
 *  * a block exists because its data arrived: no `by_reviewer` = no reviewer table, no `ai_team` =
 *    no "For the AI team" fold (an org admin), `ai_team` present = the fold, open (a super);
 *  * an absent slice draws nothing (a reviewer gets no card) and a payload with no score does not crash;
 *  * facts with no mark show a small "not scored" count, never invented marks.
 */
import { fireEvent, render, screen, within } from '@testing-library/react'

import en from '@/messages/en.json'
import { AiPredictionBlock, AiPredictionSection, AiScoreTile } from '../AiPredictionSection'
import type { ProgrammeOverview, VerdictMetrics } from '@/lib/admin-api'
import { SECTION_RENDERERS } from '../OverviewSections'
import { block, leadMetrics, metrics, superMetrics } from '@/test/aiPredictionFixture'

const lookup = (key: string): string | undefined =>
  key.split('.').reduce<unknown>((o, k) => (o && typeof o === 'object' ? (o as Record<string, unknown>)[k] : undefined), en) as string | undefined

const t = (key: string, params?: Record<string, string>): string => {
  const raw = lookup(key)
  if (typeof raw !== 'string') return key
  return raw.replace(/\{(\w+)\}/g, (_m, p: string) => params?.[p] ?? `{${p}}`)
}

// TableFrame reads `useT` (for its own scroll hints only); the block's text comes from the `t` prop.
jest.mock('@/lib/i18n', () => ({
  ...jest.requireActual('@/lib/i18n'),
  useT: () => ({ t: (k: string) => k, locale: 'en' }),
}))

const overview = (over: Partial<ProgrammeOverview>): ProgrammeOverview => ({
  programme: null, generated_at: '2026-11-01T00:00:00Z', data_to: null, sections: ['ai_prediction'],
  intake: null, intakes: [], ...over,
})

describe('the card\'s figures (an organisation admin)', () => {
  it('prints the header, the graph caption and the legend from the served numbers (E13: the two tiles are gone)', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} />)
    const card = screen.getByTestId('overview-ai-prediction')
    expect(within(card).getByText('187 applications')).toBeTruthy()
    expect(screen.queryByTestId('ai-tile-score')).toBeNull()
    expect(screen.queryByTestId('ai-tile-lost')).toBeNull()
    expect(screen.getByTestId('ai-trend-caption').textContent)
      .toBe('Points lost so far: \u2212390 \u00b7 Most from Pathway (\u2212156)')
    fireEvent.click(screen.getByRole('button', { name: 'How scoring works' }))
    const legend = screen.getByTestId('ai-legend').textContent as string
    for (const w of ['Right, sure (+2)', 'Right, leaning (+1)', 'Unsure (0)', 'Wrong, leaning (−3 or −1)', 'Wrong, sure (−10)']) {
      expect(legend).toContain(w)
    }
  })

  it('prints each fact row: outcome counts, score, points of best, lost, and the top reasons as chips', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} />)
    const identity = screen.getByTestId('ai-fact-identity')
    expect(identity.textContent).not.toContain('200 facts')
    expect(identity.textContent).toContain('67%')
    expect(identity.textContent).not.toContain('+268 of +400')
    expect(identity.textContent).toContain('lost −52')
    const chips = within(screen.getByTestId('ai-reasons-identity')).getAllByRole('listitem')
    expect(chips.map((c) => c.textContent)).toEqual([
      'Document(s) show something different −30', 'Not given −20'])
  })

  it('shows the "By fact" columns in the design\'s order', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} />)
    const heads = within(screen.getByTestId('ai-by-fact')).getAllByRole('columnheader').map((h) => h.textContent)
    expect(heads).toEqual(['Fact', 'Score', 'Right, sure', 'Right, leaning', 'Unsure', 'Wrong, leaning', 'Wrong, sure',
      'Where it lost most points'])
  })

  it('draws no reviewer table and no AI-team fold for an organisation admin without those keys', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} />)
    expect(screen.queryByTestId('ai-by-reviewer')).toBeNull()
    expect(screen.queryByTestId('ai-team')).toBeNull()
    expect(screen.queryByText('For the AI team')).toBeNull()
    // The dropped blocks stay dropped.
    expect(screen.queryByTestId('ai-trend')).toBeNull()
    expect(screen.queryByTestId('ai-decision')).toBeNull()
    expect(screen.queryByTestId('ai-qc-checked')).toBeNull()
  })

  it('shows the extra note beside the heading when one is passed', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} note="All programmes together." />)
    expect(screen.getByText('All programmes together.')).toBeTruthy()
  })
})

describe('a negative score', () => {
  it('prints a score below 0% with a minus sign in a row', () => {
    const ai = metrics()
    ai.score = { ...ai.score, ...block({ facts: 100, points: -40, best: 200, lost: -90, score_pct: -20 }) }
    ai.score.by_fact = { ...ai.score.by_fact, pathway: { ...ai.score.by_fact.pathway, points: -12, score_pct: -6 } }
    render(<AiPredictionBlock ai={ai} t={t} />)
    expect(screen.getByTestId('ai-fact-pathway').textContent).toContain('−6%')
  })

  it('prints a dash, not 0%, for a served null score', () => {
    const ai = metrics()
    ai.score = { ...ai.score, by_month: [{ month: '2026-09', applications: 2, points: 0, best: 0, lost: 0, score_pct: null }] }
    render(<AiPredictionBlock ai={ai} t={t} />)
    expect(screen.getByRole('button', { name: /Sep 2026/ }).getAttribute('aria-label')).toContain('score –,')
  })
})

describe('blocks appear by presence, never by role', () => {
  it('draws the reviewer table with the two scores (no counts, no footnote) when by_reviewer arrived', () => {
    render(<AiPredictionBlock ai={leadMetrics()} t={t} />)
    const section = screen.getByTestId('ai-by-reviewer')
    const heads = within(section).getAllByRole('columnheader').map((h) => h.textContent)
    expect(heads).toEqual(['Reviewer', 'Applications', 'Reviewer score', 'QC score'])
    const rows = screen.getAllByTestId('ai-reviewer-row')
    expect(rows).toHaveLength(3)
    expect(rows[0].textContent).toContain('Test Reviewer One')
    expect(rows[0].textContent).toContain('12')
    expect(within(rows[0]).getByTestId('ai-reviewer-score').textContent).toBe('82%')
    expect(within(rows[0]).getByTestId('ai-qc-score').textContent).toBe('74%')
    expect(section.textContent).not.toContain('Counts only')
    for (const old of ['Green but failed', 'Unsure but passed', 'QC accepted', 'QC sent back', 'Facts marked', 'Points']) {
      expect(heads).not.toContain(old)
    }
  })

  it('shows a dash and the screen-reader words when QC has not looked, and a minus on a negative score', () => {
    render(<AiPredictionBlock ai={leadMetrics()} t={t} />)
    const rows = screen.getAllByTestId('ai-reviewer-row')
    const qc = within(rows[1]).getByTestId('ai-qc-score')
    expect(qc.textContent).toContain('–')
    expect(within(qc).getByText('No QC second look yet').className).toContain('sr-only')
    // Regression: the absolute sr-only text needs a positioned parent inside the scroll box, or it widens the page on a phone.
    expect(within(qc).getByText('No QC second look yet').parentElement?.className).toContain('relative')
    expect(within(rows[2]).getByTestId('ai-reviewer-score').textContent).toBe('−5%')
  })

  it('shows a dash for a null reviewer score and treats a missing score (an old server) the same', () => {
    const ai = leadMetrics()
    ai.by_reviewer = [{ ...ai.by_reviewer![0], reviewer_score_pct: null }, { ...ai.by_reviewer![0], reviewer_score_pct: undefined }]
    render(<AiPredictionBlock ai={ai} t={t} />)
    for (const r of screen.getAllByTestId('ai-reviewer-score')) expect(r.textContent).toBe('–')
  })

  it('shows the neutral label for a label_key row, not the served name', () => {
    render(<AiPredictionBlock ai={leadMetrics()} t={t} />)
    expect(screen.getByText('Reviewer not matched to an account')).toBeTruthy()
    expect(screen.getByText('Reviewer not named')).toBeTruthy()
  })

  it('draws the open "For the AI team" fold, with doubts and model versions, when ai_team arrived', () => {
    render(<AiPredictionBlock ai={superMetrics()} t={t} />)
    const fold = screen.getByTestId('ai-team')
    expect(within(fold).getByRole('button', { name: 'For the AI team' }).getAttribute('aria-expanded')).toBe('true')
    expect(fold.textContent).toContain('For the AI team')
    expect(fold.textContent).toContain('Only you see this part.')
    expect(within(fold).getByTestId('ai-doubts').textContent).toContain('18 passed')
    const rows = within(fold).getAllByTestId('ai-version-row')
    expect(rows).toHaveLength(2)
    expect(rows[0].textContent).toContain('v5.1')
    expect(rows[0].textContent).toContain('40%')
    expect(rows[0].textContent).toContain('+210 of +520')
    // A blank version is named, and its negative score prints.
    expect(rows[1].textContent).toContain('Unknown version')
    expect(rows[1].textContent).toContain('−3%')
  })

  it('says so, instead of drawing empty tiles, when there is nothing to count yet', () => {
    const ai = metrics({ applications: 0 })
    ai.score = { ...ai.score, ...block({ facts: 0, points: 0, best: 0, lost: 0, score_pct: null }) }
    render(<AiPredictionBlock ai={ai} t={t} />)
    expect(screen.getByTestId('ai-empty')).toBeTruthy()
    expect(screen.queryByTestId('ai-tile-score')).toBeNull()
  })
})

describe('the folding headers', () => {
  const headers = ['By fact', 'By reviewer', 'For the AI team', 'By model version']
  const fixture = superMetrics
  const btn = (name: string) => screen.getByRole('button', { name })

  it.each(headers)('%s is a real button that folds and unfolds by click', (name) => {
    render(<AiPredictionBlock ai={fixture()} t={t} />)
    expect(btn(name).tagName).toBe('BUTTON')
    expect(btn(name).getAttribute('aria-expanded')).toBe('true')
    fireEvent.click(btn(name))
    expect(btn(name).getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(btn(name))
    expect(btn(name).getAttribute('aria-expanded')).toBe('true')
  })

  // jsdom does not turn Enter or Space into a click, a browser does for a native button; so the
  // test pins what makes that true: a focusable <button type="button">, not a div with a handler.
  it.each(headers)('%s can be reached and worked from the keyboard (a native button)', (name) => {
    render(<AiPredictionBlock ai={fixture()} t={t} />)
    const b = btn(name)
    expect(b.getAttribute('type')).toBe('button')
    expect(b.getAttribute('role')).toBeNull()
    expect(b.tabIndex).toBeGreaterThanOrEqual(0)
    b.focus()
    expect(document.activeElement).toBe(b)
  })

  it('hides a part\'s table while it is folded', () => {
    render(<AiPredictionBlock ai={fixture()} t={t} />)
    fireEvent.click(btn('By reviewer'))
    expect(screen.queryAllByTestId('ai-reviewer-row')).toHaveLength(0)
    fireEvent.click(btn('By model version'))
    expect(screen.queryAllByTestId('ai-version-row')).toHaveLength(0)
  })

  it('starts with By fact open and "How scoring works" closed, and the legend opens', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} />)
    expect(btn('By fact').getAttribute('aria-expanded')).toBe('true')
    expect(btn('How scoring works').getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByTestId('ai-legend')).toBeNull()
    fireEvent.click(btn('How scoring works'))
    expect(btn('How scoring works').getAttribute('aria-expanded')).toBe('true')
    expect(within(screen.getByTestId('ai-legend')).getAllByRole('listitem')).toHaveLength(5)
  })

  it('shows the applications pill and none of the removed lines', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} />)
    expect(screen.getByTestId('ai-applications').textContent).toBe('187 applications')
    const text = screen.getByTestId('overview-ai-prediction').textContent as string
    expect(text).not.toContain('Counted over')
    expect(text).not.toContain('of a best')
    expect(text).not.toMatch(/\d+ facts/)
    expect(text).not.toMatch(/\+\d+ of \+\d+/)
  })

  it('puts Score second in By fact, with the percent and "lost" and no "+X of +Y" in the cell', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} />)
    const heads = within(screen.getByTestId('ai-by-fact')).getAllByRole('columnheader').map((h) => h.textContent)
    expect(heads[1]).toBe('Score')
    const cell = within(screen.getByTestId('ai-fact-identity')).getByTestId('ai-score-pct').parentElement as HTMLElement
    expect(cell.textContent).toContain('67%')
    expect(cell.textContent).toContain('lost −52')
    expect(cell.textContent).not.toMatch(/ of /)
  })
})

describe('facts with no mark', () => {
  it('shows a small "not scored" count when some decided facts could not be marked', () => {
    const ai = metrics()
    ai.score = { ...ai.score, not_scored: 4 }
    render(<AiPredictionBlock ai={ai} t={t} />)
    expect(screen.getByTestId('ai-not-scored').textContent).toContain('4 decided facts had no AI mark')
  })

  it('shows nothing about it when every fact was marked', () => {
    render(<AiPredictionBlock ai={metrics()} t={t} />)
    expect(screen.queryByTestId('ai-not-scored')).toBeNull()
  })
})

describe('the Overview renderer', () => {
  it('is registered under the key the server sends', () => {
    expect(SECTION_RENDERERS.ai_prediction).toBe(AiPredictionSection)
  })

  it('draws the section when the slice arrived', () => {
    render(<AiPredictionSection data={overview({ ai_prediction: metrics() })} t={t} />)
    expect(screen.getByTestId('overview-ai-prediction')).toBeTruthy()
  })

  it('draws nothing at all for a payload without the key (a reviewer: the server sends no section)', () => {
    const { container } = render(<AiPredictionSection data={overview({})} t={t} />)
    expect(container.innerHTML).toBe('')
  })

  it('draws nothing, and does not throw, for a slice with no score (an old or odd payload)', () => {
    const odd = { applications: 3 } as unknown as VerdictMetrics
    const { container } = render(<AiPredictionSection data={overview({ ai_prediction: odd })} t={t} />)
    expect(container.querySelector('[data-testid="overview-ai-prediction"]')).toBeNull()
  })
})

// e12: the AI score card (programme funnel and the Programmes page strip).
describe('the AI score card', () => {
  it('shows the label, the overall percent and the applications count', () => {
    render(<AiScoreTile ai={metrics()} t={t} />)
    expect(screen.getByTestId('ai-score-tile').textContent).toBe('AI score47%187 applications')
  })

  it('prints a minus for a negative score and a dash for a null one', () => {
    const { unmount } = render(<AiScoreTile ai={metrics({ score: { ...metrics().score, score_pct: -12 } })} t={t} />)
    expect(screen.getByTestId('ai-score-tile').textContent).toContain('−12%')
    unmount()
    render(<AiScoreTile ai={metrics({ score: { ...metrics().score, score_pct: null } })} t={t} />)
    expect(screen.getByTestId('ai-score-tile').textContent).toContain('–')
  })

  it('uses the larger figure on the Programmes strip and keeps the applications line; the plain card does not', () => {
    const { unmount } = render(<AiScoreTile ai={metrics()} t={t} strip />)
    const stripFigure = screen.getByText('47%')
    expect(stripFigure.className).toContain('text-2xl')
    expect(screen.getByText('187 applications')).toBeTruthy()
    unmount()
    render(<AiScoreTile ai={metrics()} t={t} />)
    expect(screen.getByText('47%').className).not.toContain('text-2xl')
    expect(screen.getByText('187 applications')).toBeTruthy()
  })

  it('draws nothing without the slice or without a score', () => {
    expect(render(<AiScoreTile ai={undefined} t={t} />).container.innerHTML).toBe('')
    expect(render(<AiScoreTile ai={{ applications: 3 } as unknown as VerdictMetrics} t={t} />).container.innerHTML).toBe('')
  })
})
