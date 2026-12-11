import { declineList } from '../declineList'

describe('declineList (income S1b)', () => {
  it('reads the list a declined ask was declined from', () => {
    expect(declineList({ params: { declined_list: 'general' }, decline_list: 'general', doc_type: 'payslip' })).toBe('general')
  })
  it('reads the served list on an open ask', () => {
    expect(declineList({ params: {}, decline_list: 'epf', doc_type: 'epf' })).toBe('epf')
    expect(declineList({ params: {}, decline_list: 'general', doc_type: 'payslip' })).toBe('general')
  })
  it('falls back to the document type for an ask declined before S1b', () => {
    expect(declineList({ params: { declined_reason: 'lost_bill' }, decline_list: null, doc_type: 'water_bill' })).toBe('water_bill')
  })
})
