/**
 * TD-917 (batch 60): the reviewer Guide's STPM merit line says what the code does. The merit is the overall
 * figure (CGPA with the co-curriculum score counted in) / 4 x 100, not the bare CGPA
 * (`apps/courses/exam_questions.py` merit_100, `stpm_pngk.py`).
 */
import { readFileSync } from 'fs'
import { join } from 'path'

const guide = readFileSync(join(__dirname, '..', 'role-reviewer.tsx'), 'utf8')

test('STPM merit is the overall figure with co-curriculum, not the bare CGPA', () => {
  expect(guide).toMatch(/overall figure ÷ 4 × 100/)
  expect(guide).toMatch(/co-curriculum score counted in/)
  expect(guide).not.toMatch(/a CGPA of 3\.70 shows as/)
})
