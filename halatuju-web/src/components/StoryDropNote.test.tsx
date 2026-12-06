/**
 * @jest-environment jsdom
 *
 * Family list P4: the "Your story" drop note. ONE plain grey line under "Saved", shown once, right
 * after a Save that took someone with papers off the earner list. One person: "your mother Sample
 * Name B". Many: every name in the same single note. No name: the role alone. Nobody dropped: no
 * note. `droppedBySave` works out which roles by the newly archived document ids, and who by the
 * people of that role who left `household_earners` with the save (review round 1: never by the
 * per-role archived name, which can be a brother who stayed).
 * Real English words are used (en.json), so the sentences themselves are checked.
 */
import { render, screen } from '@testing-library/react'
import StoryDropNote, { dropNoteText } from './StoryDropNote'
import { droppedBySave } from '@/lib/familyRoster'
import { interpolateMessage } from '@/lib/branding'
import { readWeb } from '@/test/sourceGuard'
import en from '@/messages/en.json'

const t = (key: string, params?: Record<string, string | number>): string => {
  const value = key.split('.').reduce<unknown>(
    (node, part) => (node && typeof node === 'object' ? (node as Record<string, unknown>)[part] : undefined), en)
  const p = params ? Object.fromEntries(Object.entries(params).map(([k, v]) => [k, String(v)])) : undefined
  return typeof value === 'string' ? interpolateMessage(value, p) : key
}

const TAIL = ' We keep them. If you change this back, we will use them again.'

describe('dropNoteText', () => {
  it('one person: role and name', () => {
    expect(dropNoteText([{ role: 'mother', name: 'Sample Name B' }], t)).toBe(
      `Because of this change, we will no longer use the documents of your mother Sample Name B.${TAIL}`)
  })

  it('one person with no name: the role alone', () => {
    expect(dropNoteText([{ role: 'brother', name: '  ' }], t)).toBe(
      `Because of this change, we will no longer use the documents of your brother.${TAIL}`)
  })

  it('two people: both in one note, joined by "and"', () => {
    expect(dropNoteText([{ role: 'father', name: 'Sample Name A' }, { role: 'sister', name: '' }], t)).toBe(
      `Because of this change, we will no longer use the documents of your father Sample Name A and your sister.${TAIL}`)
  })

  it('three people: commas, then "and" before the last; a repeated role is named twice', () => {
    expect(dropNoteText([
      { role: 'brother', name: 'Sample Name A' },
      { role: 'brother', name: 'Sample Name B' },
      { role: 'guardian', name: 'Sample Name C' },
    ], t)).toBe('Because of this change, we will no longer use the documents of your brother Sample Name A, '
      + `your brother Sample Name B and your guardian Sample Name C.${TAIL}`)
  })

  it('nobody: no words', () => {
    expect(dropNoteText([], t)).toBe('')
  })
})

describe('StoryDropNote', () => {
  it('many people make ONE grey line, not one per person', () => {
    render(<StoryDropNote t={t} people={[{ role: 'father', name: 'Sample Name A' }, { role: 'mother', name: 'Sample Name B' }]} />)
    const notes = screen.getAllByRole('status')
    expect(notes).toHaveLength(1)
    expect(notes[0].textContent).toContain('your father Sample Name A and your mother Sample Name B')
    expect(notes[0].className).toContain('text-ground-600')
  })

  it('draws nothing when nobody was dropped', () => {
    const { container } = render(<StoryDropNote t={t} people={[]} />)
    expect(container.innerHTML).toBe('')
  })
})

describe('droppedBySave', () => {
  type A = { role: string; name: string; document_ids: number[] }
  type E = { role: string; name: string; kind: string }
  const salary = (archived: A[], earners: E[] | null = []) =>
    ({ income_route: 'salary', archived_earners: archived, household_earners: earners })
  const work = (role: string, name: string): E => ({ role, name, kind: 'work' })

  it('only roles with newly archived papers; the name comes from who left the earner list', () => {
    const before = {
      archived_earners: [{ role: 'father', name: 'Sample Name A', document_ids: [1] }],
      household_earners: [work('mother', 'Sample Name B'), work('sister', 'Sample Name C')],
    }
    const after = salary([
      { role: 'father', name: 'Sample Name A', document_ids: [1] },     // already archived before: no note
      { role: 'mother', name: 'Sample Name B', document_ids: [2, 3] },  // new, with papers: noted
      { role: 'sister', name: 'Sample Name C', document_ids: [] },      // no papers: no note
    ])
    expect(droppedBySave(before, after)).toEqual([{ role: 'mother', name: 'Sample Name B' }])
  })

  it('nothing dropped: an empty list (no note)', () => {
    const same = [{ role: 'father', name: 'Sample Name A', document_ids: [1] }]
    expect(droppedBySave({ archived_earners: same }, salary(same))).toEqual([])
    expect(droppedBySave({ archived_earners: null }, { income_route: 'salary', archived_earners: null })).toEqual([])
  })

  it('two brothers: the working one is removed, the studying one stays; the note never names the one who stayed', () => {
    // The api names the archived brother role by its FIRST named brother: here the one who stayed.
    const before = { archived_earners: [], household_earners: [work('father', 'Sample Name A'), work('brother', 'Sample Name C')] }
    const after = salary([{ role: 'brother', name: 'Sample Name D', document_ids: [5, 6] }],
      [work('father', 'Sample Name A')])
    const gone = droppedBySave(before, after)
    expect(gone).toEqual([{ role: 'brother', name: 'Sample Name C' }])
    expect(gone.map((p) => p.name)).not.toContain('Sample Name D')
  })

  it('no list before the save: the role alone, never the archived (per-role) name', () => {
    const after = salary([{ role: 'brother', name: 'Sample Name D', document_ids: [5] }])
    expect(droppedBySave({ archived_earners: [] }, after)).toEqual([{ role: 'brother', name: '' }])
  })

  it('a rename of a person already archived shows no note', () => {
    const before = { archived_earners: [{ role: 'mother', name: 'Sample Name B', document_ids: [2, 3] }],
      household_earners: [work('father', 'Sample Name A')] }
    const after = salary([{ role: 'mother', name: 'Sample Name C', document_ids: [2, 3] }], [work('father', 'Sample Name A')])
    expect(droppedBySave(before, after)).toEqual([])
  })

  it('a repeated role: every removed person is named once; an unnamed one adds the role alone', () => {
    const before = { archived_earners: [],
      household_earners: [work('brother', 'Sample Name A'), work('brother', 'Sample Name B'), work('brother', '')] }
    const after = salary([{ role: 'brother', name: 'Sample Name A', document_ids: [4] }], [work('father', 'Sample Name C')])
    expect(droppedBySave(before, after)).toEqual([
      { role: 'brother', name: 'Sample Name A' }, { role: 'brother', name: 'Sample Name B' }, { role: 'brother', name: '' }])
  })

  it('the STR route never gets the note', () => {
    expect(droppedBySave({ archived_earners: [] },
      { income_route: 'str', archived_earners: [{ role: 'mother', name: 'Sample Name B', document_ids: [2] }] })).toEqual([])
  })
})

it('Your story wires the note under "Saved" and stays on the tab when someone was dropped', () => {
  const src = readWeb('src/components/ScholarshipNextSteps.tsx', 'the Your story save and its feedback')
  expect(src).toContain('droppedBySave(app, updated)')
  expect(src).toMatch(/isStepComplete\(tab, updated\.completeness\) && !gone\.length/)
  expect(src).toContain('{saved && <StoryDropNote people={dropped} t={t} />}')
  expect(src).toMatch(/useEffect\(\(\) => \{ setDropped\(\[\]\) \}, \[tab\]\)/)   // cleared when the tab is left
  expect(src).toMatch(/setDropped\(\[\]\); setForm/)                              // and on the next edit
  // Documents shows no drop-off box: only the Edit link reaches Your story from there.
  expect(src).toContain("onEditStory={() => goToStep('story')}")
  const docs = readWeb('src/components/ScholarshipDocuments/HouseholdEarners.tsx', 'the Documents earner list')
  expect(docs).not.toContain('dropNote')
})
