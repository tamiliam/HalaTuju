/**
 * TD-805: the reviewer action button is "Recommend" on screen, so the reviewer Guide and the reviewer FAQ
 * never call it "Approve" / "approving" (the STR "approved" status and payment runs are other things).
 */
import { readFileSync } from 'fs'
import { join } from 'path'

test.each(['role-reviewer.tsx', 'faq-reviewer.tsx'])('%s calls the button Recommend, not Approve', (file) => {
  const src = readFileSync(join(__dirname, '..', file), 'utf8')
  expect(src).not.toMatch(/\bApprove\b/)
  expect(src).not.toMatch(/\bapproving\b/)
  expect(src).not.toMatch(/\bI approved\b/)
  expect(src).not.toMatch(/Fail you still approved/)
})
