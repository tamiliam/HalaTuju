/**
 * @jest-environment jsdom
 *
 * First-load budget (4 Dec 2026): the post-award panels (bursary agreement, tranche ledger, scholar-file
 * link, close card) load as their own chunk, and only for a case that can draw one of them
 * (`postAwardShows`, wider than the blocks' own conditions). Jest cannot measure kilobytes
 * (`npm run bundle-budget` does), so the import line is pinned too.
 */
import { fireEvent, screen, within } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'
import { readWeb } from '@/test/sourceGuard'
import { postAwardShows } from './view/LazyPostAwardPanels'
import { buildApplicationDetail } from '@/test/adminApplicationDetail'

installCockpitConsoleGuard()

const loaded = () => cockpitLoaded()
const CLOSER = { can_write: true, can_cancel_decline: true, can_tranche: true, can_close_pre_award: true }

describe('the post-award panels arrive on demand', () => {
  it('a funded case shows the tranche ledger after the lazy load', async () => {
    renderCockpit({ role: 'admin', stage: 'maintenance', writes: true })
    await loaded()
    expect(await screen.findByText('admin.disbursement.title')).toBeTruthy()
  })

  it('a case that can be closed shows the Close card, and its first click still asks', async () => {
    renderCockpit({ role: 'super', writes: CLOSER, stage: 'submitted' })
    await loaded()
    const title = await screen.findByText('admin.closure.title')
    const card = title.parentElement as HTMLElement
    fireEvent.change(within(card).getByRole('combobox'), { target: { value: 'stalled' } })
    fireEvent.click(within(card).getByRole('button', { name: 'admin.closure.close' }))
    expect(await screen.findByTestId('close-confirm')).toBeTruthy()
  })

  it('a case with nothing to draw never mounts the wrapper (no loading line, no panel)', async () => {
    renderCockpit({ role: 'admin', stage: 'shortlisted', writes: true })
    await loaded()
    await Promise.resolve()
    expect(screen.queryByText('common.loading')).toBeNull()
    expect(screen.queryByText('admin.closure.title')).toBeNull()
    expect(screen.queryByText('admin.disbursement.title')).toBeNull()
  })
})

describe('the wrapper condition is never narrower than a block that draws', () => {
  const at = (status: string, over: Record<string, unknown> = {}) =>
    ({ ...buildApplicationDetail('submitted', {}), status, ...over }) as never
  it.each(['awarded', 'active', 'maintenance', 'closed'])('%s shows', (s) => {
    expect(postAwardShows(at(s), false)).toBe(true)
  })
  it('a closeable pre-award stage shows only when the viewer may close it', () => {
    expect(postAwardShows(at('submitted'), true)).toBe(true)
    expect(postAwardShows(at('submitted'), false)).toBe(false)
  })
  it('a scholar file or a served sub-state control shows', () => {
    expect(postAwardShows(at('shortlisted', { has_file: true }), false)).toBe(true)
    expect(postAwardShows(at('shortlisted', { maintenance_controls: { can_set_substate: true } }), false)).toBe(true)
  })
  it('nothing to draw hides', () => {
    expect(postAwardShows(at('shortlisted', { has_file: false, maintenance_controls: null }), true)).toBe(false)
  })
})

describe('the saving is the import line', () => {
  it('the view imports the lazy wrapper and never the panels', () => {
    const view = readWeb('src/app/admin/scholarship/[id]/view.tsx', 'the cockpit view whose first-load budget this pays for')
    expect(view).toContain("from './view/LazyPostAwardPanels'")
    expect(view).not.toMatch(/from\s+'\.\/view\/PostAwardPanels'/)
  })

  it('the wrapper owns a LITERAL import() of the panels', () => {
    const lazy = readWeb('src/app/admin/scholarship/[id]/view/LazyPostAwardPanels.tsx', 'the lazy boundary itself')
    expect(lazy).toMatch(/import\('\.\/PostAwardPanels'\)/)
    expect(lazy).not.toMatch(/^import (?!type)[^\n]*'\.\/PostAwardPanels'/m)
  })
})
