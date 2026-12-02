/**
 * @jest-environment jsdom
 *
 * TD-851: the plain `assignable-admins/` list is the assign picker's, and the server answers it only to a
 * viewer holding the assign door (`students.edit`). The case page asks for it only then: a viewer without
 * the door makes NO request (it would only be refused), and one with it asks exactly once.
 */
import { screen } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, settleCockpit } from '@/test/renderCockpit'

installCockpitConsoleGuard()

describe('the case page asks for the assign picker list only when the viewer may assign', () => {
  it.each(['reviewer', 'qc', 'admin'] as const)('a %s (no assign door) makes no request', async (role) => {
    const { api } = renderCockpit({ role, stage: 'profile_complete' })
    await screen.findByText('Test Student 07')
    await settleCockpit()
    expect(api.getScholarshipApplication).toHaveBeenCalledTimes(1)
    expect(api.getAssignableAdmins).not.toHaveBeenCalled()
  })

  it.each(['org_admin', 'super'] as const)('a %s (holds the assign door) asks once, for this case', async (role) => {
    const { api } = renderCockpit({ role, stage: 'profile_complete' })
    await screen.findByText('Test Student 07')
    await settleCockpit()
    expect(api.getAssignableAdmins).toHaveBeenCalledTimes(1)
    expect(api.getAssignableAdmins).toHaveBeenCalledWith({ token: 'test-token' }, 7)
  })
})
