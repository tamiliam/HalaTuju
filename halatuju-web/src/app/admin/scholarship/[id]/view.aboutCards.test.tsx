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

  // The TD-962 phone-row fix (owner, 8 Dec 2026): two 44 px boxes (`min-h-11 min-w-11`) left a big
  // empty space on the row on a phone and pushed the call icon onto its own line. Now each button
  // is still 44 x 44 px to tap, but negative margins give all the padding back, so it takes only
  // its icon's 16 px of room, and the gaps are 4 px. The row then fits the phone's one column at
  // 360 wide, also for an 11-digit number. The two icons are 4 px apart, so each tap box is pushed
  // away from the other icon: the pencil's reaches left, the call icon's reaches right.
  it('on a phone each icon button takes only its icon room: a 44 px target with cancelling margins', async () => {
    renderCockpit({ role: 'org_admin', stage: 'awarded' })
    await cockpitLoaded()
    // [padding left, padding right] on a phone: 26 + 16 + 2 = 44 wide. The margins cancel them.
    const sides: Record<string, [number, number]> = { [EDIT]: [26, 2], [CALL]: [2, 26] }
    for (const name of [EDIT, CALL]) {
      const cls = phone().getByRole('button', { name }).className.split(' ')
      const [left, right] = sides[name]
      expect(left + 16 + right).toBe(44)
      expect(cls).toEqual(expect.arrayContaining([
        'p-1', 'max-md:py-[14px]', 'max-md:-my-[14px]',
        `max-md:pl-[${left}px]`, `max-md:-ml-[${left}px]`, `max-md:pr-[${right}px]`, `max-md:-mr-[${right}px]`,
      ]))
      expect(cls).not.toContain('max-md:min-h-11')
      expect(cls).not.toContain('max-md:min-w-11')
      // The grey hover box is for a mouse: a 44 px grey square must not stick under a thumb.
      expect(cls).toContain('md:hover:bg-ground-100')
      expect(cls).not.toContain('hover:bg-ground-100')
      // 16 px icon: 16 + 14 + 14 = 44 high.
      expect(phone().getByRole('button', { name }).querySelector('svg')!.getAttribute('class')).toContain('h-4 w-4')
    }
    // One column, one line: the row is not widened and the icons get no line of their own.
    const row = screen.getByTestId('parent-phone')
    expect(row.className.split(' ')).toEqual(expect.arrayContaining(['flex', 'items-center', 'gap-x-2', 'max-md:gap-x-1']))
    for (let el: HTMLElement | null = row; el && el.tagName !== 'DL'; el = el.parentElement) {
      expect(el.className).not.toContain('col-span-2')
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
