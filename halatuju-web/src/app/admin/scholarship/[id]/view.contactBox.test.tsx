/**
 * @jest-environment jsdom
 *
 * Case header P3: the Contact box on the case page. Everyone who can open the case reads the email and
 * the parent phone; only a viewer holding students.edit (super, org_admin — the page's `canAssign`)
 * gets the two icon buttons beside the phone, because the server refuses everybody else. Values are
 * the shared test fixture's invented ones.
 */
import { screen, within } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'

installCockpitConsoleGuard()

const box = () => within(screen.getByTestId('contact-box'))
const EDIT = 'admin.scholarship.header.editParentPhone'
const CALL = 'admin.scholarship.call.record'

describe('the Contact box under the case header', () => {
  it.each(['super', 'org_admin', 'admin', 'reviewer', 'qc', 'finance'] as const)(
    '%s reads the email and the parent phone', async (role) => {
      renderCockpit({ role, stage: 'awarded' })
      await cockpitLoaded()
      expect(box().getByTestId('contact-email').textContent).toBe('student07@example.test')
      expect(box().getByTestId('contact-phone').textContent).toBe('012-345 6788')
    })

  it.each(['super', 'org_admin'] as const)('%s (students.edit) sees both icon buttons', async (role) => {
    renderCockpit({ role, stage: 'awarded' })
    await cockpitLoaded()
    expect(box().getAllByRole('button').map((b) => b.getAttribute('aria-label'))).toEqual([EDIT, CALL])
    // Icons only: the words are the accessible name, never visible text, and no hover-only title
    // (mobile rule 4: a phone has no hover).
    for (const name of [EDIT, CALL]) {
      expect(box().getByRole('button', { name }).textContent).toBe('')
      expect(box().getByRole('button', { name }).hasAttribute('title')).toBe(false)
    }
  })

  it.each(['admin', 'reviewer', 'qc', 'finance'] as const)('%s (no students.edit) sees neither', async (role) => {
    renderCockpit({ role, stage: 'awarded' })
    await cockpitLoaded()
    expect(box().queryAllByRole('button')).toHaveLength(0)
  })

  it('the Support card shows once, after the Contact box and before the About card', async () => {
    renderCockpit({ role: 'super', stage: 'awarded' })
    await cockpitLoaded()
    const support = screen.getAllByText('admin.scholarship.sec.support')
    expect(support).toHaveLength(1)
    const follows = (a: Node, b: Node) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)
    expect(follows(screen.getByTestId('contact-box'), support[0])).toBe(true)
    expect(follows(support[0], screen.getByText('admin.scholarship.sec.contact'))).toBe(true)
  })

  it('the email and the parent phone are no longer repeated on the About and Family cards', async () => {
    renderCockpit({ role: 'super', stage: 'awarded' })
    await cockpitLoaded()
    expect(screen.getAllByText('student07@example.test')).toHaveLength(1)
    expect(screen.getAllByText('012-345 6788')).toHaveLength(1)
  })
})
