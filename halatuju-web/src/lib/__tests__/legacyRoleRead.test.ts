import { teamLabelRole } from '../staffRole'
import { roleBadgeClass } from '../roleBadge'
import { isProgrammeStaff } from '../adminStaff'

// S6c: finance and qc are retired as roles. A leftover row reads as its successor.
describe('legacy finance / qc rows read as Admin / Reviewer', () => {
  it('teamLabelRole maps the legacy labels', () => {
    expect(teamLabelRole('finance')).toBe('admin')
    expect(teamLabelRole('qc')).toBe('reviewer')
    expect(teamLabelRole('admin')).toBe('admin')
  })
  it('badge colours follow the successor', () => {
    expect(roleBadgeClass('finance')).toBe(roleBadgeClass('admin'))
    expect(roleBadgeClass('qc')).toBe(roleBadgeClass('reviewer'))
  })
  it('a leftover row is still programme staff', () => {
    expect(isProgrammeStaff('finance')).toBe(true)
    expect(isProgrammeStaff('qc')).toBe(true)
  })
})
