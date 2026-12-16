import { billChecksFor } from '@/lib/billChecks'
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'

// A stored bill month that arrives as a number must not throw (TD-1083). Values are invented.
const mk = (bill_month: unknown) => ({
  doc_type: 'water_bill',
  utility_check: { name: 'X', address: '', monthly_bill: 10, unpaid_balance: '', bill_month,
    address_status: 'found', current_status: 'current', reasonable_status: 'reasonable',
    reasonable_detail: '', outstanding_status: '', name_note: '' },
} as unknown as AdminApplicantDocument)
const app = { name: 'A', documents: [] } as unknown as AdminScholarshipDetail

describe('billChecksFor with numeric stored figures', () => {
  it('a numeric bill_month gives the same text as the string and does not throw', () => {
    expect(() => billChecksFor(mk(2026), app)).not.toThrow()
    expect(billChecksFor(mk(2026), app)?.billMonth).toBe(billChecksFor(mk('2026'), app)?.billMonth)
    expect(billChecksFor(mk(2026), app)?.billMonth).toBe('2026')
    expect(billChecksFor(mk(0), app)?.billMonth).toBe('')
  })
})
