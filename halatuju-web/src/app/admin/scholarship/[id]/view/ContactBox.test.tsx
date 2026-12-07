/**
 * @jest-environment jsdom
 *
 * The Contact box: email and parent phone for everyone; the two icon slots are whatever the page passes.
 * Values are invented.
 */
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { ContactBox } from './ContactBox'
import type { T } from './shared'

const t = ((k: string, p?: Record<string, string>) => (p?.role ? `${k}:${p.role}` : k)) as unknown as T
const mk = (extra: Record<string, unknown> = {}) => ({
  id: 1, verified_email: 'sample.a@example.test', guardians: [{ name: 'Sample Parent A', phone: '0123456789' }], ...extra,
}) as unknown as AdminScholarshipDetail

describe('ContactBox', () => {
  it('shows the email and the parent phone, with the role in the label', () => {
    render(<ContactBox app={mk()} t={t} personLabel="Parent" />)
    expect(screen.getByTestId('contact-email').textContent).toBe('sample.a@example.test')
    expect(screen.getByTestId('contact-phone').textContent).toBe('012-345 6789')
    expect(screen.getByText('admin.scholarship.guardianPhone:Parent')).toBeTruthy()
    expect(screen.getByText('admin.scholarship.header.contact')).toBeTruthy()
  })

  it('shows dashes when there is no email and no guardian', () => {
    render(<ContactBox app={mk({ verified_email: '', guardians: [] })} t={t} personLabel="Parent" />)
    expect(screen.getByTestId('contact-email').textContent).toBe('—')
    expect(screen.getByTestId('contact-phone').textContent).toBe('—')
  })

  it('draws the slots it is given, in order, and none when it is given none', () => {
    const { rerender } = render(<ContactBox app={mk()} t={t} personLabel="Parent"
      editControl={<button>edit-slot</button>} callControl={<button>call-slot</button>} />)
    const names = screen.getAllByRole('button').map((b) => b.textContent)
    expect(names).toEqual(['edit-slot', 'call-slot'])
    rerender(<ContactBox app={mk()} t={t} personLabel="Parent" />)
    expect(screen.queryAllByRole('button')).toHaveLength(0)
  })

  it('holds the box in a positioned ancestor for its screen-reader-only label', () => {
    render(<ContactBox app={mk()} t={t} personLabel="Guardian" />)
    expect(screen.getByTestId('contact-box').className).toContain('relative')
  })
})
