/**
 * @jest-environment jsdom
 *
 * LL sprint close (2026-11-19): the withdraw-award card loads as its own chunk, and only for a case
 * whose `withdrawal_request` carries a status or a step (the card's own render condition). Jest cannot
 * measure kilobytes (`npm run bundle-budget` does), so the import line is pinned too.
 */
import { screen } from '@testing-library/react'

import { withdrawCardShows } from './view/withdrawCardShows'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'
import { readWeb } from '@/test/sourceGuard'

// TD-686: count how many times the card's chunk is actually fetched. The factory runs only when the
// module is first required, so "never fetched" is proven by the counter, not by a wait that a fast
// lazy import would pass anyway. The two "no card" tests come FIRST: a module stays loaded for the file.
const mockCardFetched = jest.fn()
jest.mock('./view/WithdrawAwardCard', () => {
  mockCardFetched()
  return jest.requireActual('./view/WithdrawAwardCard')
})

installCockpitConsoleGuard()

const loaded = () => cockpitLoaded()
const REQUEST = {
  id: 7, status: 'pending' as const, your_step: null, requested_by_name: 'A Maker',
  requested_at: '2026-11-10T00:00:00Z', expires_at: '2026-11-24T00:00:00Z', explanation: 'Moved abroad',
}
const NONE = { id: null, status: null, your_step: null }

describe('the one show rule', () => {
  it.each([
    ['no request at all', undefined, false],
    ['a null request', null, false],
    ['the empty one (no status, no step)', NONE, false],
    ['an outcome with no step', REQUEST, true],
    ['the entry case: status null, step request', { ...NONE, your_step: 'request' as const }, true],
    ['a checker step', { ...NONE, your_step: 'decide' as const }, true],
  ])('%s -> %s', (_label, wr, shows) => {
    expect(withdrawCardShows({ withdrawal_request: wr } as never)).toBe(shows)
  })
})

describe('the withdraw card arrives on demand', () => {
  it('a case WITHOUT one never mounts the wrapper and never fetches the card chunk', async () => {
    renderCockpit({ role: 'admin', stage: 'awarded', build: { withdrawal_request: NONE } })
    await loaded()
    await Promise.resolve()
    expect(mockCardFetched).not.toHaveBeenCalled()
    expect(screen.queryByText('common.loading')).toBeNull()
    expect(screen.queryByTestId('withdrawal-outcome')).toBeNull()
    expect(screen.queryByTestId('withdrawal-pill')).toBeNull()
  })

  it('a case with a null request never fetches the card chunk either', async () => {
    renderCockpit({ role: 'admin', stage: 'awarded', build: { withdrawal_request: null } })
    await loaded()
    await Promise.resolve()
    expect(mockCardFetched).not.toHaveBeenCalled()
    expect(screen.queryByTestId('withdraw-award')).toBeNull()
  })

  it('the entry case (status null, your_step request) shows the ask form', async () => {
    renderCockpit({ role: 'admin', stage: 'awarded',
      build: { withdrawal_request: { ...NONE, your_step: 'request' as const } } })
    await loaded()
    expect(await screen.findByTestId('withdrawal-request')).toBeTruthy()
    expect(mockCardFetched).toHaveBeenCalledTimes(1)
  })

  it('a case WITH a withdraw request shows the card after the lazy load', async () => {
    renderCockpit({ role: 'admin', stage: 'awarded', build: { withdrawal_request: REQUEST } })
    await loaded()
    expect(await screen.findByTestId('withdrawal-outcome')).toBeTruthy()
  })
})

describe('the saving is the import line', () => {
  it('the cockpit and the card both ask the shared rule (TD-686)', () => {
    const view = readWeb('src/app/admin/scholarship/[id]/view.tsx', 'the cockpit view that mounts the lazy card')
    const card = readWeb('src/app/admin/scholarship/[id]/view/WithdrawAwardCard.tsx', 'the card with its own early return')
    expect(view).toContain('withdrawCardShows(app)')
    expect(card).toContain('withdrawCardShows(app)')
    expect(view).not.toMatch(/withdrawal_request\?\.(status|your_step)/)
  })

  it('the view imports the lazy wrapper and never the card', () => {
    const view = readWeb('src/app/admin/scholarship/[id]/view.tsx', 'the cockpit view whose first-load budget this pays for')
    expect(view).toContain("from './view/LazyWithdrawAwardCard'")
    expect(view).not.toMatch(/from\s+'\.\/view\/WithdrawAwardCard'/)
  })

  it('the wrapper owns a LITERAL import() of the card', () => {
    const lazy = readWeb('src/app/admin/scholarship/[id]/view/LazyWithdrawAwardCard.tsx', 'the lazy boundary itself')
    expect(lazy).toMatch(/import\('\.\/WithdrawAwardCard'\)/)
    expect(lazy).not.toMatch(/^import (?!type)[^\n]*'\.\/WithdrawAwardCard'/m)
  })
})
