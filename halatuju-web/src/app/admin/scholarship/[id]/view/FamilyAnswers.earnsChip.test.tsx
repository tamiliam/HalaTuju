/**
 * @jest-environment jsdom
 *
 * TD-939: the "Earns" chip is matched on role AND name from the served `household_earners`, so two
 * brothers (one works, one studies) do not both get it. Every name below is invented.
 */
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { FamilyAnswers } from './FamilyAnswers'
import type { T } from './shared'

const t = ((k: string) => k) as unknown as T
const FA = 'admin.scholarship.familyAnswers'

const BROTHERS = {
  father_name: '', father_occupation: '', mother_name: '', mother_occupation: '',
  other_family_members: [
    { role: 'brother', name: 'Sample Name A', occupation: 'student' },
    { role: 'brother', name: 'Sample Name B', occupation: 'factory' },
  ],
  income_route: 'salary', income_working_members: ['brother'],
}

const show = (extra: Record<string, unknown>) =>
  render(<FamilyAnswers app={{ ...BROTHERS, ...extra } as unknown as AdminScholarshipDetail} t={t} />)

describe('TD-939: the Earns chip follows role and name', () => {
  it('only the brother named in the earner list gets the chip', () => {
    const { container } = show({ household_earners: [{ role: 'brother', name: 'Sample Name B', kind: 'work' }] })
    expect(screen.getAllByText(`${FA}.earns`)).toHaveLength(1)
    const items = container.querySelectorAll('li')
    expect(items[0].textContent).not.toContain(`${FA}.earns`)
    expect(items[1].textContent).toContain(`${FA}.earns`)
  })

  it('an older api (no earner list) still matches on role alone', () => {
    show({})
    expect(screen.getAllByText(`${FA}.earns`)).toHaveLength(2)
  })

  it('a worked-out empty list gives no chip', () => {
    show({ household_earners: [] })
    expect(screen.queryByText(`${FA}.earns`)).toBeNull()
  })

  it('an earner with no name takes one member of the role, not all', () => {
    show({ household_earners: [{ role: 'brother', name: '', kind: 'work' }] })
    expect(screen.getAllByText(`${FA}.earns`)).toHaveLength(1)
  })

  it('a nameless earner goes to the nameless brother, not the named one who studies', () => {
    const { container } = show({
      other_family_members: [
        { role: 'brother', name: 'Sample Name A', occupation: 'student' },
        { role: 'brother', name: '', occupation: 'factory' },
      ],
      household_earners: [{ role: 'brother', name: '', kind: 'work' }],
    })
    const items = container.querySelectorAll('li')
    expect(items[0].textContent).not.toContain(`${FA}.earns`)
    expect(items[1].textContent).toContain(`${FA}.earns`)
  })

  it('two same-role members with the same name: the first listed gets the chip', () => {
    const same = { role: 'brother', name: 'Sample Name A', occupation: 'factory' }
    const { container } = show({
      other_family_members: [same, { ...same }],
      household_earners: [{ role: 'brother', name: 'Sample Name A', kind: 'work' }],
    })
    const items = container.querySelectorAll('li')
    expect(items[0].textContent).toContain(`${FA}.earns`)
    expect(items[1].textContent).not.toContain(`${FA}.earns`)
  })
})
