/**
 * @jest-environment jsdom
 *
 * The Support Required card: its title and two old lines are unchanged, and one new line,
 * "Scholarship applied for/hold", shows what the student ticked and typed under other scholarships.
 * Plain text only. Every value below is invented.
 */
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { ApplicantCards } from './ApplicantCards'
import { scholarshipAppliedHold } from './scholarshipAppliedHold'
import type { T } from './shared'

// Like the real t: known keys give words, an unknown key is echoed back.
const WORDS: Record<string, string> = {
  'scholarship.apply.scholarship.jpa': 'JPA',
  'scholarship.apply.scholarship.petronas': 'Petronas',
  'scholarship.apply.scholarship.maybank': 'Maybank',
}
const say = (k: string) => WORDS[k] ?? k
const t = say as unknown as T

const LABEL = 'admin.scholarship.scholarshipAppliedHold'

function renderCard(extra: Partial<AdminScholarshipDetail> = {}) {
  const app = {
    status: 'interviewing', qualification: 'spm', grades: {}, documents: [], guardians: [],
    consents: [], top_choices: [], chosen_pathway: '', chosen_programme: {},
    pathways_considered: [], uncertainty_reasons: [],
    help_university: 'yes', help_scholarship: 'no',
    ...extra,
  } as unknown as AdminScholarshipDetail
  return render(
    <ApplicantCards
      app={app} t={t} vtip={() => undefined}
      incomeValue={null} incomeTip={undefined} incomeNote={undefined}
      sizeValue={null} sizeTip={undefined} sizeNote={undefined} sizeNoteTone="muted"
      perCapita={null}
    />,
  )
}

/** The value cell beside the new label. */
const newValue = () => screen.getByText(LABEL).parentElement!.querySelector('dd')!.textContent

describe('Support Required card', () => {
  it('keeps its title and its two old lines', () => {
    renderCard()
    expect(screen.getByText('admin.scholarship.sec.support')).toBeTruthy()
    expect(screen.getByText('admin.scholarship.helpUniversity')).toBeTruthy()
    expect(screen.getByText('admin.scholarship.helpScholarship')).toBeTruthy()
    expect(screen.getByText('scholarship.apply.help.yes')).toBeTruthy()
    expect(screen.getByText('scholarship.apply.help.no')).toBeTruthy()
  })

  it('shows the ticked scholarships, comma separated', () => {
    renderCard({ other_scholarships: ['jpa', 'petronas'], other_scholarships_text: '' })
    expect(newValue()).toBe('JPA, Petronas')
  })

  it('adds the student note after the ticked ones', () => {
    renderCard({ other_scholarships: ['jpa'], other_scholarships_text: '  Waiting for the result.  ' })
    expect(newValue()).toBe('JPA · Waiting for the result.')
  })

  it('shows the note alone when nothing was ticked', () => {
    renderCard({ other_scholarships: [], other_scholarships_text: 'A state foundation' })
    expect(newValue()).toBe('A state foundation')
  })

  it('shows a dash when nothing was ticked or typed', () => {
    renderCard({ other_scholarships: [], other_scholarships_text: '' })
    expect(newValue()).toBe('—')
  })

  it('shows an unknown key as the raw key', () => {
    renderCard({ other_scholarships: ['yayasan_negeri'] })
    expect(newValue()).toBe('yayasan_negeri')
  })

  it('is plain text: no pill on the line', () => {
    renderCard({ other_scholarships: ['jpa'], other_scholarships_text: 'x' })
    const dd = screen.getByText(LABEL).parentElement!
    expect(dd.innerHTML).not.toContain('rounded-full')
  })
})

describe('scholarshipAppliedHold', () => {
  it('maps keys, joins with a comma and a note after a dot', () => {
    expect(scholarshipAppliedHold(['jpa', 'maybank'], 'note', say)).toBe('JPA, Maybank · note')
  })
  it('gives the note alone, or null when empty', () => {
    expect(scholarshipAppliedHold([], ' hi ', say)).toBe('hi')
    expect(scholarshipAppliedHold([], '   ', say)).toBeNull()
    expect(scholarshipAppliedHold(undefined, undefined, say)).toBeNull()
    expect(scholarshipAppliedHold(null, null, say)).toBeNull()
  })
  it('falls back to the raw key when the words are missing', () => {
    expect(scholarshipAppliedHold(['zzz'], '', say)).toBe('zzz')
  })
  it('ignores empty keys', () => {
    expect(scholarshipAppliedHold(['', 'jpa'], '', say)).toBe('JPA')
  })
})
