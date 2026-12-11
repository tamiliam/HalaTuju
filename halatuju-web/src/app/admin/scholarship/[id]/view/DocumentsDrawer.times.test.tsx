/**
 * @jest-environment jsdom
 *
 * Request #74: each file row reads "(name cut at 20 + ...) · [upload] time · [scan] time" in Malaysia time. The
 * full name is on hover, an unread file keeps "not read yet", and the two icons say Uploaded / Read.
 */
import { render, screen } from '@testing-library/react'
import { DocTimes, cutFileName } from './docChipRow'
import { DocumentsDrawer } from './DocumentsDrawer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string, vars?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (_, k) => vars?.[k] ?? '') : key
}
// Text the eye reads: the icons' <title> words (their hover) are not part of it.
const seen = (n: Element | null) => (n ? Array.from(n.querySelectorAll('title')).reduce((txt, el) => txt.replace(el.textContent ?? '', ''), n.textContent ?? '') : '')
const NOW = new Date('2026-12-10T00:00:00Z')
const LONG = 'payslip_father_november_2026.pdf'

describe('cutFileName', () => {
  it('cuts a long name to 20 characters plus ...', () => expect(cutFileName(LONG)).toBe('payslip_father_novem...'))
  it('leaves 20 characters or fewer whole', () => {
    expect(cutFileName('12345678901234567890')).toBe('12345678901234567890')
    expect(cutFileName('ic_front.jpg')).toBe('ic_front.jpg')
  })
})

describe('DocTimes', () => {
  it('reads name, upload icon and time, scan icon and time, in Malaysia time', () => {
    const { container } = render(<DocTimes now={NOW} t={t as never}
      doc={{ original_filename: LONG, uploaded_at: '2026-12-09T13:47:00Z', read_at: '2026-12-09T13:49:00Z' }} />)
    expect(seen(container)).toBe('(payslip_father_novem...) · 9 Dec, 21:47 · 9 Dec, 21:49')
    const name = screen.getByText('(payslip_father_novem...)')
    expect(name.getAttribute('title')).toBe(LONG)
    const icons = Array.from(container.querySelectorAll('svg[role="img"]'))
    expect(icons.map((i) => i.getAttribute('aria-label'))).toEqual(['Uploaded', 'Read'])
    expect(icons.map((i) => i.querySelector('title')?.textContent)).toEqual(['Uploaded', 'Read'])
    expect(seen(container.querySelector('[data-uploaded-at]'))).toBe('9 Dec, 21:47')
    expect(seen(container.querySelector('[data-read-at]'))).toBe('9 Dec, 21:49')
  })
  it('a short name is not cut', () => {
    render(<DocTimes now={NOW} t={t as never}
      doc={{ original_filename: 'ic_front.jpg', uploaded_at: '2026-12-09T13:47:00Z', read_at: null }} />)
    expect(screen.getByText('(ic_front.jpg)').getAttribute('title')).toBe('ic_front.jpg')
  })
  it('an unread file keeps "not read yet" in place of the read time', () => {
    const { container } = render(<DocTimes now={NOW} t={t as never}
      doc={{ original_filename: 'a.pdf', uploaded_at: '2026-12-09T13:47:00Z', read_at: null }} />)
    expect(seen(container.querySelector('[data-read-at]'))).toBe('not read yet')
    expect(container.querySelector('[data-read-at] svg')?.getAttribute('aria-label')).toBe('Read')
  })
  it('an old payload (no read_at, no uploaded_at) draws only the name', () => {
    const { container } = render(<DocTimes now={NOW} t={t as never} doc={{ original_filename: 'a.pdf' }} />)
    expect(container.textContent).toBe('(a.pdf)')
  })
})

it('the drawer draws the times row under each document', () => {
  const doc = { id: 1, doc_type: 'salary_slip', household_member: 'father', original_filename: LONG,
    uploaded_at: '2026-12-09T13:47:00Z', read_at: '2026-12-09T13:49:00Z',
    content_type: 'application/pdf', download_url: null, verification_status: 'pending', vision_fields: null }
  const app = { documents: [doc], verdict: [], income_route: 'salary' }
  render(<DocumentsDrawer app={app as unknown as AdminScholarshipDetail} t={t as never} busy=""
    setViewerDoc={() => {}} doReRunVision={() => {}} canWrite={false} />)
  expect(screen.getByText('(payslip_father_novem...)').getAttribute('title')).toBe(LONG)
  expect(screen.getByLabelText('Uploaded')).toBeTruthy()
  expect(screen.getByLabelText('Read')).toBeTruthy()
})
