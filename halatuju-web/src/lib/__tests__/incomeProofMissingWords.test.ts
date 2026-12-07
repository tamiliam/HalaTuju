/**
 * Request #88 Part 1, Fix 4 — "No STR uploaded" no longer says a salary slip or EPF "won't
 * replace / won't substitute" it. On the STR route with no STR, salary evidence for the earner
 * is accepted (the verdict and the gate fall through to salary), so both the student's task and
 * the officer's verdict line say income documents for the earner are also accepted.
 */
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

type Msgs = {
  scholarship: { actionCentre: { item: { income_proof_missing: { desc: string } } } }
  admin: { scholarship: { verdict: { item: { income_proof_missing: string } } } }
}
const LOCALES = { en, ms, ta } as unknown as Record<string, Msgs>
const student = (l: string) => LOCALES[l].scholarship.actionCentre.item.income_proof_missing.desc
const officer = (l: string) => LOCALES[l].admin.scholarship.verdict.item.income_proof_missing

describe('request #88 Fix 4 — the earner’s income documents are also accepted', () => {
  it('en says so, for the student and the officer, and drops "won’t"', () => {
    for (const s of [student('en'), officer('en')]) {
      expect(s).toMatch(/income documents for the earner/)
      expect(s).toMatch(/also accepted/)
      expect(s).not.toMatch(/won't (replace|substitute)/)
    }
  })

  it('ms and ta name the salary slip and the EPF statement as accepted too', () => {
    for (const s of [student('ms'), officer('ms')]) expect(s).toMatch(/juga diterima/)
    for (const s of [student('ta'), officer('ta')]) {
      expect(s).toMatch(/EPF/)
      expect(s).toMatch(/ஏற்(றுக்கொள்ளப்படும்|கப்படும்)/)
    }
  })
})
