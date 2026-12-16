/**
 * TD-996: the Guide describes salary vouchers (request #88): what reads as an informal slip, the amber Type chip,
 * the approval rule, the red chip for aid or loan vouchers, and the month caveat. The words match
 * `salary_doc` 1.6.0 (`genuineness/salary_voucher*.py`); a change there needs this paragraph checked.
 */
import { readFileSync } from 'fs'
import { join } from 'path'

const src = readFileSync(join(__dirname, '..', 'basics-four-checks.tsx'), 'utf8').replace(/\s+/g, ' ')

describe('TD-996: the Reviewer Guide describes salary vouchers', () => {
  test('names the voucher and what makes it an informal slip', () => {
    expect(src).toContain('<strong>A salary voucher</strong>')
    expect(src).toContain('Baucar Gaji')
    expect(src).toContain('<strong>informal slip</strong>')
    expect(src).toContain('names the person paid, a pay month, an amount and a wage paid')
  })

  test('gives the chips: amber Type, red for aid or loan, and the approval rule', () => {
    expect(src).toContain('its Type chip is amber, never green')
    expect(src).toContain('has a letterhead (the issuing body) with a stamp, or a signature with a named approver')
    expect(src).toContain('a government letterhead does not lift it out of that rule')
    expect(src).toContain('A voucher for aid, a claim, a loan, an advance')
    expect(src).toContain('Type chip is red')
    expect(src).toContain('headed as a wage voucher')
    expect(src).toContain('only odd line is a loan, advance or claim deduction')
    expect(src).toContain('so its Type chip is amber')
  })

  test('warns that a late-paid wage can read as the next month', () => {
    expect(src).toContain('the newest one decides the Date')
    expect(src).toContain('can be read as that next month')
  })
})
