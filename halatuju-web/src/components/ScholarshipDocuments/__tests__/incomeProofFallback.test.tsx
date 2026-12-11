/**
 * @jest-environment jsdom
 */
/**
 * Finish 5 (TD-856): the IncomeProofCard fallback (no application loaded) keeps the PARKED web-computed
 * SupportingDocChip. A salary slip whose name was not found shows the name-missing line. Fake values only.
 */
import { render } from '@testing-library/react'
import type { ApplicantDocument } from '@/lib/api'
import { IncomeProofCard } from '../cards'
import en from '@/messages/en.json'

const t = (key: string) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v : key
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

jest.mock('@/components/DocumentHelpCoach', () => ({ __esModule: true, default: () => null, DocumentHelpCoach: () => null }))

describe('IncomeProofCard fallback', () => {
  it('draws the parked SupportingDocChip for a salary slip with the name not found', () => {
    const doc = {
      id: 11, doc_type: 'salary_slip', filename: 'slip.pdf', size: 1000, chips: [],
      vision_name_match: 'not_found', vision_address_match: null,
    } as unknown as ApplicantDocument
    const { container } = render(
      <IncomeProofCard docs={[doc]} busyKeys={new Set()} onUpload={jest.fn()} onDelete={jest.fn()}
        t={t} token="fake-token" lang="en" />,
    )
    expect(container.textContent).toContain(t('scholarship.docs.match.name-missing'))
  })
})
