/**
 * @jest-environment jsdom
 *
 * Family list P4: the "Your story" drop note. ONE plain grey line under "Saved", shown once, right
 * after a Save that took someone with papers off the earner list. One person: "your mother Sample
 * Name B". Many: every name in the same single note. No name: the role alone. Nobody dropped: no
 * note. `droppedBySave` works out who, by comparing `archived_earners` before and after the save.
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
  const salary = (archived: { role: string; name: string; document_ids: number[] }[]) =>
    ({ income_route: 'salary', archived_earners: archived })

  it('only people new to the archive, and only those with papers', () => {
    const before = { archived_earners: [{ role: 'father', name: 'Sample Name A', document_ids: [1] }] }
    const after = salary([
      { role: 'father', name: 'Sample Name A', document_ids: [1] },     // already archived before: no note
      { role: 'mother', name: 'Sample Name B', document_ids: [2, 3] },  // new, with papers: noted
      { role: 'sister', name: 'Sample Name C', document_ids: [] },      // new, no papers: no note
    ])
    expect(droppedBySave(before, after).map((p) => p.name)).toEqual(['Sample Name B'])
  })

  it('nothing dropped: an empty list (no note)', () => {
    const same = [{ role: 'father', name: 'Sample Name A', document_ids: [1] }]
    expect(droppedBySave({ archived_earners: same }, salary(same))).toEqual([])
    expect(droppedBySave({ archived_earners: null }, { income_route: 'salary', archived_earners: null })).toEqual([])
  })

  it('a repeated role is counted: a second unnamed brother is still new', () => {
    const one = [{ role: 'brother', name: '', document_ids: [4] }]
    const two = salary([...one, { role: 'brother', name: '', document_ids: [5] }])
    expect(droppedBySave({ archived_earners: one }, two)).toEqual([{ role: 'brother', name: '', document_ids: [5] }])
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
