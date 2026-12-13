/** @jest-environment jsdom */
/** Data Safety S2 (owner D2 a): a subject removed on purpose reaches the server as a named clear. */
import { KEY_RESULTS_CLEARS } from '@/lib/storage'
import { forgetResultsClears, markResultsCleared, resultsClearFields } from './resultsClears'

beforeEach(() => localStorage.clear())

test('each removed subject is named once with its map, and forgotten after the sync', () => {
  markResultsCleared('spm_prereq_grades', 'addmath')
  markResultsCleared('spm_prereq_grades', 'addmath')
  markResultsCleared('grades', 'phy')
  expect(resultsClearFields(localStorage)).toEqual(['spm_prereq_grades:addmath', 'grades:phy'])
  forgetResultsClears(localStorage)
  expect(resultsClearFields(localStorage)).toEqual([])
})

test('an old whole-map marker names nothing (it could wipe every elective)', () => {
  localStorage.setItem(KEY_RESULTS_CLEARS, JSON.stringify(['grades']))
  expect(resultsClearFields(localStorage)).toEqual([])
})

test('nothing removed, or a damaged marker, names nothing', () => {
  expect(resultsClearFields(localStorage)).toEqual([])
  localStorage.setItem(KEY_RESULTS_CLEARS, '{not json')
  expect(resultsClearFields(localStorage)).toEqual([])
  localStorage.setItem(KEY_RESULTS_CLEARS, JSON.stringify({ grades: 1 }))
  expect(resultsClearFields(localStorage)).toEqual([])
})

test('the marker is a student key: sign-out clears it with the rest', () => {
  expect(KEY_RESULTS_CLEARS.startsWith('halatuju_')).toBe(true)
})
