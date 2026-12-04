import * as fs from 'fs'
import * as path from 'path'

describe('Check 1 re-asks do not end with the Important closing line', () => {
  const CHECK1 = [
    'ic_missing', 'ic_unreadable', 'results_slip_missing', 'results_slip_unreadable',
    'income_proof_missing', 'earner_ic_missing', 'earner_ic_unreadable', 'birth_cert_missing',
    'birth_cert_unreadable', 'guardianship_letter_missing', 'guardianship_letter_unreadable',
    'str_not_current', 'offer_unreadable', 'offer_no_identity', 'offer_letter_missing',
    'higher_results_missing', 'higher_results_unreadable',
  ]
  const LINE: Record<string, string> = {
    en: 'This helps your case a lot',
    ms: 'Ini sangat membantu permohonan anda',
    ta: 'இது உங்கள் விண்ணப்பத்துக்குப் பெரிதும் உதவும்',
  }
  const load = (loc: string) => {
    const f = path.join(__dirname, '..', '..', 'messages', `${loc}.json`)
    return JSON.parse(fs.readFileSync(f, 'utf-8')).scholarship.actionCentre.item
  }
  for (const loc of ['en', 'ms', 'ta']) {
    it(`${loc}: the 17 Check 1 bodies lack the line, a Check 2 Important body keeps it`, () => {
      const item = load(loc)
      for (const k of CHECK1) {
        expect(item[k].desc).not.toContain(LINE[loc])
        expect(item[k].desc.endsWith('.')).toBe(true)
        expect(item[k].desc.endsWith(' ')).toBe(false)
      }
      expect(item.sister_ic_for_str_missing.desc.endsWith(LINE[loc] + '.')).toBe(true)
      // All 23 Check 2 Important bodies keep the line, and nothing else has it.
      const keep = Object.keys(item).filter(
        (k) => typeof item[k]?.desc === 'string' && item[k].desc.includes(LINE[loc]),
      )
      expect(keep).toHaveLength(23)
      for (const k of keep) expect(item[k].desc.endsWith(LINE[loc] + '.')).toBe(true)
      for (const k of CHECK1) expect(keep).not.toContain(k)
    })
  }
})
