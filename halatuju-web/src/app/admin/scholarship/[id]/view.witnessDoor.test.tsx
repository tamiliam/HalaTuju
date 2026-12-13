/**
 * @jest-environment jsdom
 *
 * Permission slice P1 (owner, 12 Dec 2026, TD-967): the Witness card answers to the Applications page's
 * own Change (`students.edit`, the server's `students_write` door), no longer Sources Change. Its choices
 * come from the witness route itself (`getWitnessChoices`), so the card needs no Sources read.
 */
import { act, screen } from '@testing-library/react'

import { servedPageKeys } from '@/test/staffPresets'
import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'

installCockpitConsoleGuard()

const WITNESS = 'admin.sources.witness.title'
/** A funded, closed, sourceless case: the stage and source gates of the card are open. */
const SOURCELESS = { source: null, referral_source: null }

const loaded = async () => {
  await cockpitLoaded()
  await act(async () => { await import('./view/QcPanel'); await new Promise((r) => setTimeout(r, 0)) })
}

describe('the Witness card asks Applications Change (P1, TD-967)', () => {
  it('an organisation admin (holds Applications Change) sees it, with choices from the witness route', async () => {
    const { app, api } = renderCockpit({ role: 'org_admin', writes: true, stage: 'closed', build: SOURCELESS })
    await loaded()
    expect(screen.getByText(WITNESS)).toBeTruthy()
    expect(api.getWitnessChoices).toHaveBeenCalledWith(app.id, { token: 'test-token' })
    expect(api.getSources).not.toHaveBeenCalled()
  })

  it('the Admin preset (Sources Change, no Applications Change) no longer sees it', async () => {
    const { api } = renderCockpit({ role: 'admin', writes: true, stage: 'closed', build: SOURCELESS })
    await loaded()
    expect(screen.queryByText(WITNESS)).toBeNull()
    expect(api.getWitnessChoices).not.toHaveBeenCalled()
  })

  it('Applications Change on a case the viewer may not write (served can_write false) shows no card', async () => {
    const { api } = renderCockpit({ role: 'org_admin', writes: { can_write: false }, stage: 'closed', build: SOURCELESS })
    await loaded()
    expect(screen.queryByText(WITNESS)).toBeNull()
    expect(api.getWitnessChoices).not.toHaveBeenCalled()
  })

  it('a member granted Applications Change sees it without any Sources key', async () => {
    const keys = (servedPageKeys('admin') ?? []).filter((k) => !k.startsWith('sources.'))
    renderCockpit({ role: 'admin', writes: true, stage: 'closed', build: SOURCELESS,
      pageKeys: [...keys, 'students.edit'] })
    await loaded()
    expect(screen.getByText(WITNESS)).toBeTruthy()
  })
})
