/**
 * @jest-environment jsdom
 *
 * The new case header: nav row, name line, facts line. Values are invented. In tests t echoes the key.
 */
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { writeListNav } from '@/lib/listNav'
import { CaseHeader } from './CaseHeader'
import type { T, Vtip } from './shared'

jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn() }) }))

const t = ((k: string) => k) as unknown as T
const none: Vtip = () => undefined
const mk = (extra: Record<string, unknown> = {}) => ({
  id: 7, name: 'Sample Name A', status: 'interviewing', nric: '000101015555',
  assigned_to_name: 'Sample Reviewer A', submitted_at: '2026-11-01T00:00:00Z', birth_state: null, ...extra,
}) as unknown as AdminScholarshipDetail

beforeEach(() => { sessionStorage.clear(); document.body.innerHTML = '' })

describe('CaseHeader', () => {
  it('shows the name, the status chip and the facts line', () => {
    render(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Sample Name A')
    expect(screen.getByText('admin.scholarship.statuses.interviewing')).toBeTruthy()
    expect(screen.getByLabelText('admin.scholarship.header.nric')).toBeTruthy()
  })

  it('a long name stays whole and wraps', () => {
    const long = 'Sample Very Long Given Name And Another Long Family Name That Must Wrap Not Cut'
    render(<CaseHeader app={mk({ name: long })} t={t} vtip={none} canWrite />)
    const h = screen.getByRole('heading', { level: 1 })
    expect(h.textContent).toBe(long)
    expect(h.className).toContain('break-words')
  })

  it('the identity tick shows when verified', () => {
    render(<CaseHeader app={mk()} t={t} vtip={(f) => (f === 'name' ? 'Identity sample' : undefined)} canWrite />)
    expect(screen.getByRole('img', { name: 'Identity sample' })).toBeTruthy()
  })

  it('the rejection chip shows beside the status for a served chip, not otherwise', () => {
    const { rerender } = render(<CaseHeader app={mk({ rejection_chip: 'state' })} t={t} vtip={none} canWrite />)
    expect(screen.getByTestId('rejection-chip').textContent).toBe('admin.scholarship.rejectionChip.state')
    rerender(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    expect(screen.queryByTestId('rejection-chip')).toBeNull()
  })

  it('Record shows only for a writer on an open stage, and has an icon', () => {
    const { rerender } = render(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    const b = screen.getByRole('button', { name: /admin.scholarship.recordVerdict.title/ })
    expect(b.querySelector('svg')).toBeTruthy()
    expect(b.className).toContain('max-md:w-full')
    rerender(<CaseHeader app={mk()} t={t} vtip={none} canWrite={false} />)
    expect(screen.queryByRole('button', { name: /recordVerdict/ })).toBeNull()
    rerender(<CaseHeader app={mk({ status: 'interviewed' })} t={t} vtip={none} canWrite />)
    expect(screen.queryByRole('button', { name: /recordVerdict/ })).toBeNull()
  })

  it('Record scrolls to the verdict panel', () => {
    const panel = document.createElement('div')
    panel.id = 'record-verdict-panel'
    const scroll = jest.fn()
    panel.scrollIntoView = scroll
    document.body.appendChild(panel)
    render(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    screen.getByRole('button', { name: /recordVerdict/ }).click()
    expect(scroll).toHaveBeenCalled()
  })

  it('Back is a bare link to the whole list, with a short word on a phone', () => {
    render(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    const back = screen.getAllByRole('link').find((a) => a.getAttribute('href') === '/admin/scholarship')!
    expect(back.textContent).toContain('admin.scholarship.back')
    expect(back.textContent).toContain('admin.scholarship.header.backShort')
  })

  it('the phone Back link is a full 44 px tap target in both directions', () => {
    // Regression: the short English word "Back" made the link 38 px wide (mobile-check, small tap target).
    render(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    const back = screen.getAllByRole('link').find((a) => a.getAttribute('href') === '/admin/scholarship')!
    expect(back.className).toContain('max-md:min-h-11')
    expect(back.className).toContain('max-md:min-w-11')
  })

  it('steps through the list it came from, with its position, and greys an end', () => {
    writeListNav('scholarship', { ids: [5, 7], backHref: '/admin/scholarship', labelKey: 'x' })
    render(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    const nav = screen.getByTestId('cockpit-prev-next')
    expect(Array.from(nav.querySelectorAll('a')).map((a) => a.getAttribute('href'))).toEqual(['/admin/scholarship/5'])
    expect(screen.getByLabelText('admin.scholarship.next').tagName).toBe('SPAN')
    expect(screen.getByLabelText('admin.scholarship.prev').className).toContain('max-md:min-h-11')
    expect(screen.getByTestId('cockpit-position')).toBeTruthy()
  })

  it('the nav row sits above the header card, not inside it (TD-960)', () => {
    // Regression: Back and Previous / Next were drawn inside the white header card; mockup v4 has them above it.
    writeListNav('scholarship', { ids: [5, 7], backHref: '/admin/scholarship', labelKey: 'x' })
    const { container } = render(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    const card = container.querySelector('header')!
    const row = screen.getByTestId('case-nav-row')
    const back = screen.getAllByRole('link').find((a) => a.getAttribute('href') === '/admin/scholarship')!
    expect(row.contains(back)).toBe(true)
    expect(row.contains(screen.getByTestId('cockpit-prev-next'))).toBe(true)
    expect(card.contains(row)).toBe(false)
    expect(row.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    // The name line and the Record button stay inside the card
    expect(card.contains(screen.getByRole('heading', { level: 1 }))).toBe(true)
    expect(card.contains(screen.getByRole('button', { name: /recordVerdict/ }))).toBe(true)
  })

  it('on a phone the partner tag sits in the tag row under the name, not in the facts grid (TD-963)', () => {
    // Regression (owner's phone, 8 Dec 2026): the partner tag sat in the facts grid beside Born and
    // stretched into a big box. The board "Phone (390)" has it in the same row as the status tag.
    const app = mk({ rejection_chip: 'state', referral_source: 'sample_org', source: { id: 1, code: 'sample_org', name: 'Sample Org Name' } })
    const { container } = render(<CaseHeader app={app} t={t} vtip={none} canWrite />)
    const row = screen.getByTestId('case-name-row')
    const phoneTag = screen.getByTestId('partner-chip-phone')
    expect(container.querySelector('header')!.contains(row)).toBe(true)
    // One row: name, status, rejection chip, partner tag, in this order.
    expect(Array.from(row.children).map((c) => (c.tagName === 'H1' ? 'name' : c.getAttribute('data-testid') ?? c.textContent)))
      .toEqual(['name', 'admin.scholarship.statuses.interviewing', 'rejection-chip', 'partner-chip-phone'])
    expect(phoneTag.textContent).toBe('Sample Org Name')
    expect(phoneTag.className).toContain('md:hidden')
    // The desktop tag stays in the facts line, outside the name row, and is hidden on a phone.
    const desktopTag = screen.getByTestId('partner-chip')
    expect(row.contains(desktopTag)).toBe(false)
    expect(desktopTag.className).toContain('max-md:hidden')
    expect(desktopTag.getAttribute('title')).toBe('Sample Org Name')
  })

  it('on a phone the name takes its own row, so the tags sit under it (TD-963)', () => {
    render(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    expect(screen.getByRole('heading', { level: 1 }).className).toContain('max-md:basis-full')
    const row = screen.getByTestId('case-name-row')
    expect(row.className).toContain('flex-wrap')
    // 12 px between the name row and the tag row, 8 px between tags (the board).
    expect(row.className).toContain('max-md:gap-y-3')
    expect(row.className).toContain('max-md:gap-x-2')
    expect(screen.queryByTestId('partner-chip-phone')).toBeNull()
  })

  it('shows no steps for a case that is not in the record', () => {
    writeListNav('scholarship', { ids: [1, 2], backHref: '/admin/scholarship', labelKey: 'x' })
    render(<CaseHeader app={mk()} t={t} vtip={none} canWrite />)
    expect(screen.queryByTestId('cockpit-prev-next')).toBeNull()
  })

  it('a reopened decision shows Reopened', () => {
    render(<CaseHeader app={mk({ status: 'rejected', decision_reopened_at: '2026-12-01T00:00:00Z' })} t={t} vtip={none} canWrite />)
    expect(screen.getByText('admin.scholarship.statuses.reopened')).toBeTruthy()
  })
})
