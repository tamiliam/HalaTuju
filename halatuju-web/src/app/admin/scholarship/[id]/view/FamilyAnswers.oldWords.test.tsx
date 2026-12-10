/**
 * @jest-environment jsdom
 *
 * Owner ruling S4 = A (9 Dec 2026): on a case first submitted before the job-list split, the
 * officer's Family answers panel shows the OLD job words for the three codes that kept their code
 * but changed their words (retired, unemployed, unable), so an old case reads as on live. A new
 * case, or an older api that does not send `family_old_words`, keeps the new words. Every other
 * job reads the same on both. Every name below is invented.
 */
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import { FamilyAnswers } from './FamilyAnswers'
import type { T } from './shared'

const CA = 'scholarship.nextSteps.story.cardA'
const CODES = ['retired', 'unemployed', 'unable'] as const

/** A `t` that reads the real English file, so the test sees the words an officer sees. */
const t = ((k: string) => {
  let node: unknown = en
  for (const part of k.split('.')) node = (node as Record<string, unknown> | undefined)?.[part]
  return typeof node === 'string' ? node : k
}) as unknown as T

const OLD_EN = {
  retired: 'Retired / pensioner',
  unemployed: 'Unemployed',
  unable: 'Unable to work (illness / disability)',
}
const NEW_EN = {
  retired: 'Retired, no pension',
  unemployed: 'Unemployed for more than 12 months, no income',
  unable: 'Unable to work, no allowance',
}

const ROSTER = {
  father_name: 'Sample Name A', father_occupation: 'retired',
  mother_name: 'Sample Name B', mother_occupation: 'unable',
  other_family_members: [
    { role: 'brother', name: 'Sample Name C', occupation: 'unemployed' },
    { role: 'sister', name: 'Sample Name D', occupation: 'factory' },
  ],
}

function renderIt(extra: Record<string, unknown> = {}) {
  const app = { ...ROSTER, ...extra } as unknown as AdminScholarshipDetail
  return render(<FamilyAnswers app={app} t={t} />)
}

function cardA(file: unknown) {
  return (file as { scholarship: { nextSteps: { story: { cardA: Record<string, Record<string, string>> } } } })
    .scholarship.nextSteps.story.cardA
}

describe('the Family answers panel on an old case (owner ruling S4 = A)', () => {
  it('shows the OLD job words when the flag is true', () => {
    const { container } = renderIt({ family_old_words: true })
    expect(screen.getByTestId('family-answers')).toBeTruthy()
    for (const code of CODES) {
      expect(container.textContent).toContain(`· ${OLD_EN[code]}`)
      expect(container.textContent).not.toContain(NEW_EN[code])
    }
  })

  it('shows the NEW job words when the flag is false or absent', () => {
    for (const extra of [{ family_old_words: false }, { family_old_words: null }, {}]) {
      const { container, unmount } = renderIt(extra)
      for (const code of CODES) {
        expect(container.textContent).toContain(NEW_EN[code])
      }
      expect(container.textContent).not.toContain(OLD_EN.retired)
      unmount()
    }
  })

  it('every other job reads the same on both', () => {
    const factory = cardA(en).prof.factory
    for (const flag of [true, false]) {
      const { container, unmount } = renderIt({ family_old_words: flag })
      expect(container.textContent).toContain(factory)
      unmount()
    }
    const { container } = renderIt({ family_old_words: true, father_occupation: 'other',
      father_occupation_other: 'Sample job' })
    expect(container.textContent).toContain('Sample job')
  })
})

describe('the old job words exist in every language', () => {
  it.each([['en', en], ['ms', ms], ['ta', ta]])('%s has profOld for the three codes', (_lang, file) => {
    const a = cardA(file)
    expect(Object.keys(a.profOld).sort()).toEqual([...CODES].sort())
    for (const code of CODES) {
      expect(typeof a.profOld[code]).toBe('string')
      expect(a.profOld[code].trim()).not.toBe('')
      expect(a.profOld[code]).not.toBe(a.prof[code])     // the old words, not the new ones
    }
  })

  it('the English old words are the live words before the split', () => {
    expect(cardA(en).profOld).toEqual(OLD_EN)
    expect(t(`${CA}.prof.retired`)).toBe(NEW_EN.retired)
  })
})
