/**
 * @jest-environment jsdom
 *
 * Family list P5: a paper whose id is in the served `archived_earners[].document_ids` (a person who is
 * not on the family list) carries the "Archived (not on the family list)" label; other papers do not.
 */
import { render, screen } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v : key
}
const doc = (id: number, member: string) => ({
  id, doc_type: 'salary_slip', household_member: member, original_filename: `Sample Name ${id}.pdf`,
  content_type: 'application/pdf', download_url: null, verification_status: 'pending', vision_fields: null,
})

function drawer(extra: Record<string, unknown>) {
  const app = { documents: [doc(11, 'father'), doc(12, 'brother')], verdict: [], income_route: 'salary', ...extra }
  render(<DocumentsDrawer app={app as unknown as AdminScholarshipDetail} t={t as never} busy=""
    setViewerDoc={() => {}} doReRunVision={() => {}} canWrite={false} />)
}

describe('P5: archived papers are labelled in the Documents drawer', () => {
  it('shows the label on the archived paper only', () => {
    drawer({ archived_earners: [{ role: 'brother', name: 'Sample Name A', document_ids: [12] }] })
    expect(screen.getByTestId('archived-12').textContent).toBe('Archived (not on the family list)')
    expect(screen.queryByTestId('archived-11')).toBeNull()
  })
  it('no archived_earners (older api or none) = no label', () => {
    drawer({})
    expect(screen.queryByTestId(/^archived-/)).toBeNull()
  })
})
