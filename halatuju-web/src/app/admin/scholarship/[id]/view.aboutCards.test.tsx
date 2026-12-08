/**
 * @jest-environment jsdom
 *
 * TD-962 (owner, 8 Dec 2026): the About cards stay as they were before the new case header. There is
 * no Contact box. The email is on the About card. The parent phone is on the Family & finances card,
 * and only a viewer holding students.edit (super, org_admin: the page's `canAssign`) gets the two
 * icon buttons beside it, because the server refuses everybody else. The Support required card is
 * the last card of the right column, under Academic. Values are the shared test fixture's invented
 * ones.
 */
import { screen, within } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'

installCockpitConsoleGuard()

const phone = () => within(screen.getByTestId('parent-phone'))
const EDIT = 'admin.scholarship.header.editParentPhone'
const CALL = 'admin.scholarship.call.record'
const EMAIL = 'student07@example.test'
const PARENT_PHONE = '012-345 6788'
const follows = (a: Node, b: Node) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)

describe('the About cards on the case page (TD-962)', () => {
  it('there is no Contact box under the header', async () => {
    renderCockpit({ role: 'super', stage: 'awarded' })
    await cockpitLoaded()
    expect(screen.queryByTestId('contact-box')).toBeNull()
    expect(screen.queryByText('admin.scholarship.header.contact')).toBeNull()
  })

  it.each(['super', 'org_admin', 'admin', 'reviewer', 'qc', 'finance'] as const)(
    '%s reads the email once, on the About card, and the parent phone once, on the Family card', async (role) => {
      renderCockpit({ role, stage: 'awarded' })
      await cockpitLoaded()
      const emails = screen.getAllByText(EMAIL)
      expect(emails).toHaveLength(1)
      expect(emails[0].closest('a')!.getAttribute('href')).toBe(`mailto:${EMAIL}`)
      expect(screen.getAllByText(PARENT_PHONE)).toHaveLength(1)
      expect(phone().getByText(PARENT_PHONE)).toBeTruthy()
      // The email sits between the About title and the Family title; the phone sits after the Family title.
      const about = screen.getByText('admin.scholarship.sec.contact')
      const family = screen.getByText('admin.scholarship.sec.family')
      expect(follows(about, emails[0])).toBe(true)
      expect(follows(emails[0], family)).toBe(true)
      expect(follows(family, screen.getByTestId('parent-phone'))).toBe(true)
    })

  it.each(['super', 'org_admin'] as const)('%s (students.edit) sees both icon buttons beside the parent phone', async (role) => {
    renderCockpit({ role, stage: 'awarded' })
    await cockpitLoaded()
    expect(phone().getAllByRole('button').map((b) => b.getAttribute('aria-label'))).toEqual([EDIT, CALL])
    // Icons only: the words are the accessible name, never visible text, and no hover-only title
    // (mobile rule 4: a phone has no hover).
    for (const name of [EDIT, CALL]) {
      expect(phone().getByRole('button', { name }).textContent).toBe('')
      expect(phone().getByRole('button', { name }).hasAttribute('title')).toBe(false)
    }
  })

  it.each(['admin', 'reviewer', 'qc', 'finance'] as const)('%s (no students.edit) sees neither', async (role) => {
    renderCockpit({ role, stage: 'awarded' })
    await cockpitLoaded()
    expect(phone().queryAllByRole('button')).toHaveLength(0)
  })

  it('the Support required card shows once, as the last card: after About, Family and Academic', async () => {
    renderCockpit({ role: 'super', stage: 'awarded' })
    await cockpitLoaded()
    const support = screen.getAllByText('admin.scholarship.sec.support')
    expect(support).toHaveLength(1)
    for (const title of ['sec.contact', 'sec.family', 'sec.academic']) {
      expect(follows(screen.getByText(`admin.scholarship.${title}`), support[0])).toBe(true)
    }
    // The owner-approved line stays inside the Support required card.
    expect(follows(support[0], screen.getByText('admin.scholarship.scholarshipAppliedHold'))).toBe(true)
  })
})
