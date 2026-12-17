/**
 * TD-917 (batch 60, partial): the reviewer Guide and FAQ say what the merit code does. STPM, Matriculation and
 * Asasi merit is the overall figure (CGPA with the co-curriculum score counted in) / 4 x 100; Diploma uses the
 * CGPA itself (`apps/courses/exam_questions.py` merit_100, third_route_overall, overall_from).
 */
import { readFileSync } from 'fs'
import { join } from 'path'

const read = (f: string) => readFileSync(join(__dirname, '..', f), 'utf8')

test('Guide: STPM merit is the overall figure with co-curriculum, not the bare CGPA', () => {
  const g = read('role-reviewer.tsx')
  expect(g).toMatch(/overall figure ÷ 4 × 100/)
  expect(g).toMatch(/co-curriculum score counted in/)
  expect(g).not.toMatch(/a CGPA of 3\.70 shows as/)
})

test('FAQ: merit wording matches the code, for STPM and for the third route', () => {
  const f = read('faq-reviewer.tsx')
  expect(f).toMatch(/overall figure ÷ 4 × 100 \(her CGPA with her co-curriculum score counted in/)
  expect(f).not.toMatch(/overall CGPA ÷ 4 × 100 \(3\.70/)
  expect(f).toMatch(/Diploma uses the CGPA itself/)
  expect(f).not.toMatch(/that CGPA ÷ 4 × 100, as for an STPM student/)
})

test('FAQ chip answers (TD-917, batch 64): results colours by consequence, no retired "Not read" label', () => {
  const f = read('faq-reviewer-later.tsx')
  expect(f).toMatch(/breaks the gift&rsquo;s results rule, amber when it differs from what the student typed/)
  expect(f).not.toMatch(/<strong>Not read<\/strong>/)
  expect(f).toMatch(/<strong>Reporting date<\/strong> chip is green when the letter&rsquo;s date is an official/)
})

test('Guide: Working a case names no "Not read" row and no "Wrong card" chip (TD-1385)', () => {
  const g = read('role-reviewer.tsx')
  expect(g).not.toMatch(/<strong>Not read<\/strong>/)
  expect(g).not.toMatch(/<strong>Wrong card<\/strong>/)
  expect(g).toMatch(/<strong>Name<\/strong> and <strong>IC No<\/strong> both go amber with a reason line/)
})

test('FAQ + Guide: plain reporting date and grey-row words are pinned (batch 73)', () => {
  const f = read('faq-reviewer-later.tsx')
  expect(f).toMatch(/A date that is not an official summons shows as a plain date, grey with no tick/)
  expect(f).toMatch(/A <strong>grey<\/strong> row \(no tick, no cross\) means we could not read one side/)
  expect(read('role-reviewer.tsx')).toMatch(/a grey row \(no tick, no cross\) means the page gave nothing usable/)
})

test('FAQ + Guide: under a red Type a plain reporting date stays plain (TD-1440)', () => {
  expect(read('faq-reviewer-later.tsx')).toMatch(/Reporting date status chip \(green or amber\) go grey, a plain date stays plain/)
  expect(read('basics-four-checks.tsx')).toMatch(/Reporting date status chip \(green or amber\) grey, leaves a plain date plain/)
})
