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
