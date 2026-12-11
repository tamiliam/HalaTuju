/**
 * @jest-environment jsdom
 *
 * S6d part 4: a mentor's Permissions tab, the same as the reviewer's (`PermissionEditorPages.test.tsx` and
 * `GroupPages.test.tsx` are the pattern). The count, a flip's status line, the red box and a disabled Save
 * when the server refuses (`has_scholars`), "Not active yet", the Changes card, read-only when `may_change` is
 * false — and the whole set on every PATCH.
 */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import MentorPermissions from './MentorPermissions'
import * as api from '@/lib/admin-api/mentors'
import type { StaffPermissionChangeRow } from '@/lib/admin-api/admins'

jest.mock('@/lib/i18n', () => ({
  useT: () => ({
    t: (k: string, p?: Record<string, string>) =>
      p ? `${k}(${Object.entries(p).map(([a, b]) => `${a}=${b}`).join(';')})` : k,
  }),
}))
jest.mock('@/lib/admin-api/mentors')
const mock = api as jest.Mocked<typeof api>

const BOX: api.MentorSwitchesBox = {
  keys: ['mentor.assigned', 'mentor.super'], held: ['mentor.assigned'], inactive: ['mentor.super'], may_change: true,
}
const plan = (on: string[], over: Partial<api.MentorSwitchesPlan> = {}): api.MentorSwitchesPlan => ({
  id: 3, admin_id: 9, dry_run: true, changed: true, mentor_switches: on, affected_scholars: 0, ...over,
})
const ROW: StaffPermissionChangeRow = {
  kind: 'edit', role: 'mentor', before: ['mentor.assigned'], after: ['mentor.assigned', 'mentor.super'],
  added: ['mentor.super'], removed: [], at: '2026-12-10T08:00:00Z', by: 'Admin B', by_super: false,
}
const sw = (name: string) => screen.getByRole('switch', { name }) as HTMLButtonElement
const draw = (box = BOX, history: StaffPermissionChangeRow[] = []) => render(
  <MentorPermissions mentorId={3} name="Mentor A" box={box} history={history} token="tok" />)

beforeEach(() => jest.clearAllMocks())
// Let any dry run still in flight land inside act, so no test leaves a state update outside it.
afterEach(async () => { await act(async () => {}) })

describe('the Mentor permissions box', () => {
  it('counts the switches on, one row each, in the reviewer\'s box', () => {
    draw()
    expect(screen.getByTestId('perm-section-mentors-count').textContent).toBe('admin.permEditor.boxCount(n=1;m=2)')
    expect(sw('admin.mentors.switches.assigned').getAttribute('aria-checked')).toBe('true')
    expect(sw('admin.mentors.switches.super').getAttribute('aria-checked')).toBe('false')
    expect(screen.getByTestId('perm-intro')).toBeTruthy()
    expect(screen.getByText('admin.permEditor.footnote')).toBeTruthy()
  })

  it('tags the keys the server serves as `inactive` "Not active yet", and nothing else', () => {
    const { unmount } = draw()
    expect(screen.getByTestId('perm-tag-mentor.super').textContent).toBe('admin.mentors.switches.notActiveYet')
    expect(screen.queryByTestId('perm-tag-mentor.assigned')).toBeNull()
    unmount()
    // The tag follows the served list, not a key written in the component.
    draw({ ...BOX, inactive: [] })
    expect(screen.queryByTestId('perm-tag-mentor.super')).toBeNull()
  })

  it('a flip shows "changed" and the status line from the server\'s dry run', async () => {
    mock.patchMentorSwitches.mockResolvedValue(plan(['mentor.assigned', 'mentor.super']))
    draw()
    expect(screen.getByRole('status').textContent).toBe('admin.permEditor.noChange(name=Mentor A)')
    fireEvent.click(sw('admin.mentors.switches.super'))
    expect(screen.getByText('admin.permEditor.changed')).toBeTruthy()
    await waitFor(() => expect(screen.getByRole('status').textContent)
      .toContain('admin.permEditor.gives(name=Mentor A;list=“admin.mentors.switches.super”)'))
    expect(screen.getByRole('status').textContent).toContain('admin.permEditor.nothingElse')
    expect((screen.getByText('admin.permEditor.save') as HTMLButtonElement).disabled).toBe(false)
  })
})

describe('the whole set goes on every PATCH', () => {
  it('toggling Super mentor sends Mentor assigned students unchanged, on the dry run and the save', async () => {
    mock.patchMentorSwitches.mockImplementation(async (_id, on, { dryRun }) => plan(on, { dry_run: dryRun }))
    draw()
    fireEvent.click(sw('admin.mentors.switches.super'))
    await waitFor(() => expect(mock.patchMentorSwitches).toHaveBeenLastCalledWith(
      3, ['mentor.assigned', 'mentor.super'], { dryRun: true }, { token: 'tok' }))
    fireEvent.click(await screen.findByText('admin.permEditor.save'))
    await waitFor(() => expect(mock.patchMentorSwitches).toHaveBeenLastCalledWith(
      3, ['mentor.assigned', 'mentor.super'], { dryRun: false }, { token: 'tok' }))
  })

  it('switching Mentor assigned students off keeps Super mentor as the switches show it (ON stays ON)', async () => {
    mock.patchMentorSwitches.mockImplementation(async (_id, on) => plan(on))
    draw({ ...BOX, held: ['mentor.assigned', 'mentor.super'] })
    fireEvent.click(sw('admin.mentors.switches.assigned'))
    await waitFor(() => expect(mock.patchMentorSwitches).toHaveBeenLastCalledWith(
      3, ['mentor.super'], { dryRun: true }, { token: 'tok' }))
  })
})

describe('the block', () => {
  const blocked = Object.assign(new Error('x'), { status: 409, code: 'has_scholars', body: { affected_scholars: 3 } })

  it('a refused dry run shows the red box with the server\'s count and disables Save', async () => {
    mock.patchMentorSwitches.mockRejectedValue(blocked)
    draw()
    fireEvent.click(sw('admin.mentors.switches.assigned'))
    const box = await screen.findByRole('alert')
    expect(box.textContent).toBe('admin.mentors.switches.error.has_scholars.many(n=3)')
    expect(box.className).toContain('bg-critical-50')                 // the reviewer's own red box (PermSaveBar)
    expect((screen.getByText('admin.permEditor.save') as HTMLButtonElement).disabled).toBe(true)
    // The count is the server's: the browser only asked, and never saved.
    expect(mock.patchMentorSwitches.mock.calls.every((c) => c[2].dryRun)).toBe(true)
  })

  it('one scholar reads singular; switching it back on clears the box', async () => {
    mock.patchMentorSwitches.mockRejectedValue(Object.assign(new Error('x'),
      { status: 409, code: 'has_scholars', body: { affected_scholars: 1 } }))
    draw()
    fireEvent.click(sw('admin.mentors.switches.assigned'))
    expect((await screen.findByRole('alert')).textContent).toBe('admin.mentors.switches.error.has_scholars.one(n=1)')
    fireEvent.click(sw('admin.mentors.switches.assigned'))
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  })

  it('a save refused after the dry run shows the box', async () => {
    mock.patchMentorSwitches.mockImplementation(async (_id, on, { dryRun }) => {
      if (dryRun) return plan(on)
      throw blocked
    })
    draw()
    fireEvent.click(sw('admin.mentors.switches.assigned'))
    fireEvent.click(await screen.findByText('admin.permEditor.save'))
    expect((await screen.findByRole('alert')).textContent).toContain('has_scholars.many')
  })
})

describe('Reset, Save and the Changes card', () => {
  it('Reset goes to the Mentor set: assigned on, super off', async () => {
    mock.patchMentorSwitches.mockImplementation(async (_id, on) => plan(on))
    draw({ ...BOX, held: ['mentor.assigned', 'mentor.super'] })
    const reset = screen.getByTestId('perm-reset') as HTMLButtonElement
    expect(reset.textContent).toBe('admin.permEditor.reset(preset=admin.role.mentor)')
    fireEvent.click(reset)
    expect(sw('admin.mentors.switches.super').getAttribute('aria-checked')).toBe('false')
    expect(reset.disabled).toBe(true)
  })

  it('a save says saved, then re-reads the Changes list', async () => {
    mock.patchMentorSwitches.mockImplementation(async (_id, on, { dryRun }) => plan(on, { dry_run: dryRun }))
    mock.getMentorDetail.mockResolvedValue({ history: [ROW] } as never)
    const onSaved = jest.fn()
    render(<MentorPermissions mentorId={3} name="Mentor A" box={BOX} history={[]} token="tok" onSaved={onSaved} />)
    expect(screen.getByText('admin.permHistory.empty(name=Mentor A;role=admin.role.mentor)')).toBeTruthy()
    fireEvent.click(sw('admin.mentors.switches.super'))
    fireEvent.click(await screen.findByText('admin.permEditor.save'))
    await waitFor(() => expect(screen.getByRole('status').textContent).toBe('admin.permEditor.saved(name=Mentor A)'))
    await waitFor(() => expect(within(screen.getByTestId('permission-history')).getAllByTestId('perm-history-row'))
      .toHaveLength(1))
    expect(onSaved).toHaveBeenCalledWith(['mentor.assigned', 'mentor.super'], [ROW])
  })

  it('draws the Changes card from the served history, the Mentor key named', () => {
    draw(BOX, [ROW])
    const card = screen.getByTestId('permission-history')
    expect(within(card).getByText(/admin\.permHistory\.on\(perm=admin\.mentors\.switches\.super\)/)).toBeTruthy()
  })
})

describe('read-only', () => {
  it('may_change false: locked switches under the fixed line, no Save, no Reset, no dry run', () => {
    draw({ ...BOX, may_change: false }, [ROW])
    expect(screen.getByTestId('perm-fixed').textContent).toBe('admin.permEditor.fixed(name=Mentor A)')
    for (const b of screen.getAllByRole('switch')) expect((b as HTMLButtonElement).disabled).toBe(true)
    expect(screen.queryByText('admin.permEditor.save')).toBeNull()
    expect(screen.queryByTestId('perm-reset')).toBeNull()
    expect(mock.patchMentorSwitches).not.toHaveBeenCalled()
    // Round 4 LOW 3: no Changes card on a read-only box (the server serves no rows to it; no false "no changes yet").
    expect(screen.queryByTestId('permission-history')).toBeNull()
  })
})
