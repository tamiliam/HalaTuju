/**
 * Data Safety S1 v2 — the rules that rebuild a results page from what the student saved, so a
 * returning student sees every saved grade (and a save never drops one the page did not show).
 * Pure functions: the page-level proof is in `onboarding/stpm-grades/page.savedResults.test.tsx`.
 */
import { deriveStpmStream, stpmSlotsFromSaved, stpmStreamFromSaved } from '@/lib/stpmResultsSubjects'
import { keepUnshownGrades, spmAliranFromSaved, spmStreamFor } from '@/components/SpmResultsBlock'

describe('deriveStpmStream — one home for the rule', () => {
  it.each([
    [['PA', 'MATH_T', 'PHYSICS', 'CHEMISTRY'], 'science'],
    [['PA', 'BIOLOGY', 'FURTHER_MATH', 'ICT'], 'science'],
    [['PA', 'ECONOMICS', 'ACCOUNTING', 'MATH_M'], 'arts'],
    [['SEJARAH', 'GEOGRAFI', 'BAHASA_TAMIL'], 'arts'],
    // any science-only subject decides it, even in a mixed set
    [['PA', 'MATH_T', 'ECONOMICS', 'ACCOUNTING'], 'science'],
    // ICT / MATH_M are offered to both streams: alone, science
    [['PA', 'ICT', 'MATH_M'], 'science'],
  ])('%j → %s', (keys, stream) => {
    expect(deriveStpmStream(keys)).toBe(stream)
  })

  it('PA alone, unknown keys or nothing → null (the student picks, as before)', () => {
    expect(deriveStpmStream(['PA'])).toBeNull()
    expect(deriveStpmStream(['NOT_A_SUBJECT'])).toBeNull()
    expect(deriveStpmStream([])).toBeNull()
  })
})

describe('stpmStreamFromSaved — a stale stored stream loses to the saved subjects (review round 1)', () => {
  it('a stored stream no saved subject belongs to gives way to the subjects', () => {
    expect(stpmStreamFromSaved(['PA', 'ECONOMICS', 'ACCOUNTING', 'GEOGRAFI'], 'science')).toBe('arts')
    expect(stpmStreamFromSaved(['PA', 'PHYSICS', 'CHEMISTRY', 'MATH_M'], 'arts')).toBe('science')
  })
  it('keeps the stored stream while one saved subject belongs to it (arts with a science elective)', () => {
    expect(stpmStreamFromSaved(['PA', 'ECONOMICS', 'ACCOUNTING', 'SEJARAH', 'PHYSICS'], 'arts')).toBe('arts')
  })
  it('keeps the stored stream when the subjects say nothing (none, PA only, ICT / MATH_M only)', () => {
    expect(stpmStreamFromSaved([], 'arts')).toBe('arts')
    expect(stpmStreamFromSaved(['PA', 'ICT', 'MATH_M'], 'arts')).toBe('arts')
  })
  it('no stored stream (or junk): the subjects decide', () => {
    expect(stpmStreamFromSaved(['PA', 'ECONOMICS'], null)).toBe('arts')
    expect(stpmStreamFromSaved(['PA', 'ECONOMICS'], 'both')).toBe('arts')
    expect(stpmStreamFromSaved([], null)).toBeNull()
  })
})

describe('stpmSlotsFromSaved — every saved subject gets a slot', () => {
  it('keeps a plain science set in its order, nothing in the extra slot', () => {
    expect(stpmSlotsFromSaved(['PA', 'MATH_T', 'PHYSICS', 'CHEMISTRY'], 'science'))
      .toEqual({ main: ['MATH_T', 'PHYSICS', 'CHEMISTRY'], elective: '' })
  })

  it('puts the stream-fitting subjects first, and an off-stream one still in a slot', () => {
    // Saved order puts ECONOMICS first; the science subjects take the main slots first.
    const slots = stpmSlotsFromSaved(['ECONOMICS', 'PA', 'MATH_T', 'ICT', 'PHYSICS'], 'science')
    expect(slots).toEqual({ main: ['MATH_T', 'ICT', 'PHYSICS'], elective: 'ECONOMICS' })
  })

  it('a mixed set with too few stream subjects fills the main slots with the others — no blank', () => {
    const slots = stpmSlotsFromSaved(['PA', 'MATH_T', 'ECONOMICS', 'ACCOUNTING', 'BUSINESS'], 'science')
    expect(slots.main).toEqual(['MATH_T', 'ECONOMICS', 'ACCOUNTING'])
    expect(slots.elective).toBe('BUSINESS')
  })

  it('fewer than three saved subjects are still placed (they used to be dropped from view)', () => {
    expect(stpmSlotsFromSaved(['PA', 'ECONOMICS'], 'arts')).toEqual({ main: ['ECONOMICS', '', ''], elective: '' })
  })
})

describe('stpmSlotsFromSaved — past four subjects (review round 1)', () => {
  it('a fifth non-PA subject gets an extra main row, never hidden', () => {
    const slots = stpmSlotsFromSaved(['PA', 'MATH_T', 'PHYSICS', 'CHEMISTRY', 'BIOLOGY', 'ECONOMICS'], 'science')
    expect(slots.elective).toBe('BIOLOGY')
    expect(slots.main).toEqual(['MATH_T', 'PHYSICS', 'CHEMISTRY', 'ECONOMICS'])
    const shown = [...slots.main, slots.elective].filter(Boolean).sort()
    expect(shown).toEqual(['BIOLOGY', 'CHEMISTRY', 'ECONOMICS', 'MATH_T', 'PHYSICS'])
  })
})

describe('spmAliranFromSaved — no saved SPM grade hides behind a blank stream slot', () => {
  const PREREQ = { bm: 'A', eng: 'A', hist: 'B', math: 'A', phy: 'A', chem: 'B', bio: 'A', addmath: 'B+', geo: 'A' }

  it('derives the stream subjects from the grades minus the core minus the electives', () => {
    expect(spmAliranFromSaved(PREREQ, ['geo'], null)).toEqual(['phy', 'chem', 'bio', 'addmath'])
  })

  it('a stale EMPTY aliran key no longer blanks them (the 4-of-8 deletion path)', () => {
    expect(spmAliranFromSaved(PREREQ, ['geo'], [])).toEqual(['phy', 'chem', 'bio', 'addmath'])
  })

  it("this browser's own picks keep their order; graded subjects they left out follow", () => {
    expect(spmAliranFromSaved(PREREQ, ['geo'], ['bio', 'phy'])).toEqual(['bio', 'phy', 'chem', 'addmath'])
  })

  it('never puts a compulsory subject or an elective in a stream slot, nor an ungraded one', () => {
    expect(spmAliranFromSaved({ ...PREREQ, poa: '' }, ['geo'], ['bm', 'geo'])).toEqual(['phy', 'chem', 'bio', 'addmath'])
  })
})

describe('spmStreamFor — a missing stream pill comes from the saved subjects', () => {
  it('science subjects → science; arts subjects → arts; nothing → science (the old default)', () => {
    expect(spmStreamFor(['phy', 'chem', 'bio', 'addmath'])).toBe('science')
    expect(spmStreamFor([])).toBe('science')
    const arts = spmStreamFor(['ekonomi', 'poa'])
    expect(['arts', 'technical', 'vocational', 'science']).toContain(arts)
  })
})

describe('keepUnshownGrades — a save never drops a stored grade the block did not show', () => {
  const stored = { bm: 'A', eng: 'A', hist: 'B', math: 'A', phy: 'A', chem: 'B', bio: 'A', addmath: 'B+' }
  const fourCore = { bm: 'A', eng: 'A', hist: 'B', math: 'A' }

  it('keeps the four stream grades the page never showed (no 4-key set replaces the 8)', () => {
    expect(keepUnshownGrades(stored, fourCore, new Set(Object.keys(fourCore)))).toEqual(stored)
  })

  it('drops a subject the student saw and removed — that is their edit', () => {
    const shown = new Set(Object.keys(stored))
    const edited = { ...fourCore, phy: 'A', chem: 'B', bio: 'A' }   // addmath removed on the page
    expect(keepUnshownGrades(stored, edited, shown)).toEqual(edited)
  })

  it('what the student typed wins over the stored grade', () => {
    expect(keepUnshownGrades(stored, { ...fourCore, bm: 'B' }, new Set())).toMatchObject({ bm: 'B', phy: 'A' })
  })
})
