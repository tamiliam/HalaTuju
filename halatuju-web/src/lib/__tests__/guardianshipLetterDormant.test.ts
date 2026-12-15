/**
 * TD-1113: the guardianship-letter wording stays dormant until the owner rules on the guardianship-letter rule.
 *
 * The legacy Type reasons wrong_type and not_an_ic share one word table with the birth certificate and say "Not a
 * birth certificate." (relNotBc). They are dormant for a guardianship letter because, on the doc-chip path, the server
 * gives that letter NO Type chip (`doc_chips_relationship.guardianship_rows`, held on the server by
 * `test_req90_p2f1_income_chips.py::GuardianshipTests::test_live_has_no_type_row`). The officer card-chip path
 * (`v11_guardianship_rows` via `card_chips_income.py:78,246`) can serve a Type row; see TD-1113. This file holds the web half:
 * every reason a guardianship letter chip can be served with resolves to something other than the birth-certificate
 * word, the two legacy reasons are the only way to reach it, and the mapping itself is neither changed nor removed.
 * Words only; no personal data.
 */
import { reasonKeyFor, reasonWordsFor } from '@/lib/reasonWords'

const R = 'admin.scholarship.docsDrawer.reason.'

/** Every [chip key, reason] the server can send for a guardianship letter (the served reds in redReasonGuard, plus
 *  the amber words of the shared relationship table). The server sends no `type` chip for it today. */
const SERVED: [string, string][] = [
  ['guardian', 'mismatch'], ['guardian', 'unreadable'], ['ward', 'mismatch'], ['ward', 'unreadable'],
  ['relationship', 'mismatch'], ['relationship', 'unreadable'], ['relationship', 'not_found'],
  ['guardian', 'not_guardianship_letter'], ['ward', 'not_guardianship_letter'], ['relationship', 'not_guardianship_letter'],
  ['guardian', 'check'], ['ward', 'check_name'], ['guardian', 'partial'], ['ward', 'uncertain'],
]

describe('TD-1113: the guardianship-letter legacy Type words stay dormant', () => {
  it('no served guardianship-letter chip reaches the birth-certificate word', () => {
    for (const state of ['red', 'amber']) {
      for (const [key, reason] of SERVED) {
        expect(reasonKeyFor('guardianship_letter', key, state, reason)).not.toBe(`${R}relNotBc`)
      }
    }
  })

  it('a guardianship letter has its own Type word for the reason it would be served with', () => {
    expect(reasonKeyFor('guardianship_letter', 'type', 'red', 'not_guardianship_letter')).toBe(`${R}relNotGuardianship`)
    expect(reasonKeyFor('guardianship_letter', 'type', 'amber', 'not_guardianship_letter')).toBe(`${R}relNotGuardianship`)
  })

  it('the dormant mapping is held as it is: the legacy reasons still give the birth-certificate word', () => {
    // Do not "fix" this without the owner's ruling on the guardianship-letter rule: a guardianship scorer would need
    // its own plain red words first (TD-1113). This pin makes the change a deliberate one.
    const words = reasonWordsFor('guardianship_letter')
    expect(words['type.wrong_type']).toBe(`${R}relNotBc`)
    expect(words['type.not_an_ic']).toBe(`${R}relNotBc`)
    expect(reasonKeyFor('guardianship_letter', 'type', 'amber', 'wrong_type')).toBe(`${R}relNotBc`)
    expect(reasonKeyFor('guardianship_letter', 'type', 'amber', 'not_an_ic')).toBe(`${R}relNotBc`)
  })

  it('only the two legacy Type reasons map to the birth-certificate word besides its own', () => {
    const toBc = Object.entries(reasonWordsFor('guardianship_letter'))
      .filter(([, v]) => v === `${R}relNotBc`).map(([k]) => k).sort()
    expect(toBc).toEqual(['type.not_an_ic', 'type.not_birth_certificate', 'type.wrong_type'])
  })
})
