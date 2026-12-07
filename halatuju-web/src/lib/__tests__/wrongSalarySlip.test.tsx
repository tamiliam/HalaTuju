/**
 * @jest-environment jsdom
 *
 * Request #88 Part 1, Fix 2 — a wrong-type income document says why, and on the salary route the
 * earner's income box points to the "Paid in cash or works informally?" card, which opens.
 * `t` echoes its key, so text is found by its i18n key.
 */
import { render, screen } from '@testing-library/react'
import MemberIncomeGroup from '@/components/scholarship/MemberIncomeGroup'
import type { ApplicantDocument } from '@/lib/api'
import type { DocChipData } from '@/lib/docChips'
import { incomeActionKey } from '@/lib/incomeStudentChips'
import { hasWrongSalarySlip, NOT_SALARY_SLIP } from '@/lib/wrongSalarySlip'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

const chip = (over: Partial<DocChipData>): DocChipData => ({
  key: 'type', status: 'not', state: 'red', student_action: 'reupload', reason: NOT_SALARY_SLIP, kind: 'fact',
  ...over,
} as DocChipData)

const doc = (over: Partial<ApplicantDocument> & { chips?: DocChipData[] }): ApplicantDocument => ({
  id: 1, doc_type: 'salary_slip', household_member: 'father', original_filename: 'x.png',
  ...over,
} as unknown as ApplicantDocument)

describe('hasWrongSalarySlip', () => {
  it('is true only for this earner’s salary slip with a served not_salary_slip Type chip', () => {
    const wrong = doc({ chips: [chip({})] })
    expect(hasWrongSalarySlip([wrong], 'father')).toBe(true)
    expect(hasWrongSalarySlip([wrong], 'mother')).toBe(false)
    expect(hasWrongSalarySlip([doc({ doc_type: 'epf', chips: [chip({})] })], 'father')).toBe(false)
    expect(hasWrongSalarySlip([doc({ chips: [chip({ reason: 'other' })] })], 'father')).toBe(false)
    expect(hasWrongSalarySlip([doc({ chips: [chip({ key: 'name' })] })], 'father')).toBe(false)
    expect(hasWrongSalarySlip([doc({})], 'father')).toBe(false)          // an old payload: no chips
    expect(hasWrongSalarySlip(undefined, 'father')).toBe(false)
  })
})

describe('incomeActionKey', () => {
  it('a not_salary_slip Type chip says why; other chips keep their action lines', () => {
    expect(incomeActionKey(chip({}))).toBe('documentsTab.income.notSalarySlip')
    expect(incomeActionKey(chip({ reason: 'unreadable' }))).toBe('scholarship.docs.incomeProofCheck.action.reupload')
    expect(incomeActionKey(chip({ key: 'name', student_action: 'fix_entry', reason: '' })))
      .toBe('scholarship.docs.incomeProofCheck.action.fixName')
  })

  it('the new words exist in en, ms and ta', () => {
    for (const m of [en, ms, ta] as unknown as { documentsTab: { income: Record<string, string> } }[]) {
      for (const k of ['notSalarySlip', 'cashPointer', 'strNotOnFile', 'strUploadBelow']) {
        expect(m.documentsTab.income[k]?.trim()).toBeTruthy()
      }
    }
  })
})

describe('MemberIncomeGroup — the cash card pointer', () => {
  const group = (docs: ApplicantDocument[]) => render(
    <MemberIncomeGroup
      block={{ member: 'father', compulsory: [], optional: [], relDoc: '' }}
      t={(k) => k} iq={(k) => k} shown={false} served={null} presenceFallback={false}
      declared={0} hasSupportLetter={false} onDeclare={() => {}} renderCard={() => null}
      memberHelp={() => undefined} memberTitle={() => undefined} clusterCoachDocs={new Set()}
      docKeyOf={(d) => d} clusterDocKeyOf={(d) => d} salaryAnchor="" coach={null}
      docs={docs} />,
  )

  it('a wrong-type salary slip shows the pointer and opens the cash card', () => {
    group([doc({ chips: [chip({})] })])
    expect(screen.getByTestId('wrong-slip-cash-pointer').textContent).toBe('documentsTab.income.cashPointer')
    expect(screen.getByRole('button', { expanded: true })).toBeTruthy()
    expect(screen.getByText('declared.prompt')).toBeTruthy()
  })

  it('no wrong slip: no pointer and the card stays closed', () => {
    group([doc({ chips: [chip({ reason: 'unreadable' })] })])
    expect(screen.queryByTestId('wrong-slip-cash-pointer')).toBeNull()
    expect(screen.getByRole('button', { expanded: false })).toBeTruthy()
  })

  it('another earner’s wrong slip does not point this earner to the cash card', () => {
    group([doc({ household_member: 'mother', chips: [chip({})] })])
    expect(screen.queryByTestId('wrong-slip-cash-pointer')).toBeNull()
  })
})
