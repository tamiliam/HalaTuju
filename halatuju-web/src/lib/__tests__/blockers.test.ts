/**
 * Officer Blockers card — pure helpers (status gate, member-qualified codes, grouping into form
 * steps / red cards / document lines; request #90 P2d2).
 * The blocker LIST itself is the backend's consent gate; these only route it to copy.
 */
import {
  BLOCKER_BOX_STATUSES, showsBlockerBox, parseBlocker, stepOf, blockerLabelKey,
  blockerVars, isYearQualified, nudgeButton, NudgeState, groupBlockers, isCardBlock, formStepLabelKey,
  CARD_BLOCK_CODES, blockerLine,
} from '@/lib/blockers'

describe('showsBlockerBox', () => {
  test('shows for shortlisted only', () => {
    expect(showsBlockerBox('shortlisted')).toBe(true)
    // profile_complete = "Awaiting review": the student has SUBMITTED, so the submission gate is
    // behind them and the card could only read "Nothing outstanding" (owner 2026-07-25).
    for (const s of ['profile_complete', 'interviewing', 'interviewed', 'recommended', 'awarded',
      'active', 'declined', '']) {
      expect(showsBlockerBox(s)).toBe(false)
    }
    expect(showsBlockerBox(null)).toBe(false)
    expect(showsBlockerBox(undefined)).toBe(false)
  })

  test('the gate is driven by one editable list', () => {
    expect([...BLOCKER_BOX_STATUSES]).toEqual(['shortlisted'])
  })
})

describe('parseBlocker', () => {
  test('splits a member-qualified income code', () => {
    expect(parseBlocker('parent_ic_missing:mother')).toEqual({ code: 'parent_ic_missing', member: 'mother' })
    expect(parseBlocker('salary_slip_missing:father')).toEqual({ code: 'salary_slip_missing', member: 'father' })
  })
  test('leaves a bare code alone', () => {
    expect(parseBlocker('str_missing')).toEqual({ code: 'str_missing', member: '' })
  })
})

describe('blockerLabelKey', () => {
  test('member-qualified codes use the _member variant', () => {
    expect(blockerLabelKey('parent_ic_missing:mother'))
      .toBe('admin.scholarship.blockers.item.parent_ic_missing_member')
  })
  test('bare codes use the plain key', () => {
    expect(blockerLabelKey('str_missing')).toBe('admin.scholarship.blockers.item.str_missing')
  })
  test('TD-403: a year-qualified code uses the _year variant, never _member', () => {
    expect(blockerLabelKey('str_stale:2025')).toBe('admin.scholarship.blockers.item.str_stale_year')
    expect(blockerLabelKey('str_stale')).toBe('admin.scholarship.blockers.item.str_stale')
  })
})

describe('blockerVars', () => {
  const t = (key: string) => `T(${key})`
  test('a year-qualified code carries the year, untranslated', () => {
    expect(isYearQualified('str_stale')).toBe(true)
    expect(blockerVars('str_stale:2025', t)).toEqual({ year: '2025' })
  })
  test('a member-qualified code carries the translated member label', () => {
    expect(blockerVars('parent_ic_missing:mother', t))
      .toEqual({ member: 'T(scholarship.docs.income.wizard.member.mother)' })
  })
  test('a bare code carries nothing', () => {
    expect(blockerVars('str_missing', t)).toBeUndefined()
  })
})

describe('stepOf', () => {
  test('section codes map to their own step', () => {
    expect(stepOf('quiz_incomplete')).toBe('quiz')
    expect(stepOf('story_incomplete')).toBe('story')
    expect(stepOf('family_incomplete')).toBe('story')
    expect(stepOf('address_incomplete')).toBe('story')
    expect(stepOf('funding_incomplete')).toBe('funding')
  })
  test('every document / identity / income code falls to Documents', () => {
    for (const c of ['identity_unverifiable', 'academic_rule_not_met', 'pathway_unverifiable',
      'str_missing', 'parent_ic_missing', 'birth_certificate_missing', 'income_incomplete',
      'ic_service_down', 'checks_unavailable']) {
      expect(stepOf(c)).toBe('documents')
    }
  })
  test('an unknown//future code still lands on Documents rather than breaking', () => {
    expect(stepOf('some_new_code')).toBe('documents')
  })
})

describe('isCardBlock (request #90 P2d2)', () => {
  test('the card codes: the five the consent gate serves, and the Income card\'s two', () => {
    expect(Object.keys(CARD_BLOCK_CODES).sort()).toEqual([
      'academic_rule_not_met', 'academic_unverifiable', 'identity_unverifiable',
      'income_rule_not_met', 'income_unverifiable', 'pathway_rule_not_met', 'pathway_unverifiable',
    ])
    for (const c of Object.keys(CARD_BLOCK_CODES)) expect(isCardBlock(c)).toBe(true)
  })
  test('form steps, income and service codes are not card blocks', () => {
    for (const c of ['quiz_incomplete', 'str_missing', 'parent_ic_missing:mother', 'str_stale:2025',
      'ic_service_down', 'checks_unavailable', 'some_new_code']) {
      expect(isCardBlock(c)).toBe(false)
    }
  })
})

describe('groupBlockers (request #90 P2d2)', () => {
  test('nothing owed: three empty groups', () => {
    expect(groupBlockers([])).toEqual({ formSteps: [], cardBands: [], documents: [] })
    expect(groupBlockers(null)).toEqual({ formSteps: [], cardBands: [], documents: [] })
  })
  test('splits form steps, red cards and document lines, keeping the served order', () => {
    const g = groupBlockers(['pathway_rule_not_met', 'str_missing', 'quiz_incomplete',
      'identity_unverifiable', 'address_incomplete', 'parent_ic_missing:mother'])
    expect(g.formSteps).toEqual(['quiz_incomplete', 'address_incomplete'])
    expect(g.documents).toEqual(['str_missing', 'parent_ic_missing:mother'])
    // Mock v2: "Can't verify" before "Rule not met".
    expect(g.cardBands).toEqual([
      { band: 'unverifiable', cards: ['identity'] },
      { band: 'ruleNotMet', cards: ['pathway'] },
    ])
  })
  test('cards in one band are named in card order (Identity, Academic, Pathway)', () => {
    const g = groupBlockers(['pathway_unverifiable', 'academic_unverifiable', 'identity_unverifiable'])
    expect(g.cardBands).toEqual([{ band: 'unverifiable', cards: ['identity', 'academic', 'pathway'] }])
  })
  test('service codes and unknown codes stay as document lines, never dropped', () => {
    expect(groupBlockers(['ic_service_down', 'checks_unavailable', 'some_new_code']).documents)
      .toEqual(['ic_service_down', 'checks_unavailable', 'some_new_code'])
  })
})

describe('formStepLabelKey', () => {
  test('one key per form-step code', () => {
    expect(formStepLabelKey('quiz_incomplete')).toBe('admin.scholarship.blockers.formStep.quiz_incomplete')
  })
})

describe('nudgeButton', () => {
  const base: NudgeState = { applicable: true, sent_at: null, available: false, available_at: null }

  test('hidden unless the caller can manage AND the state is applicable', () => {
    expect(nudgeButton(base, false).show).toBe(false)              // not org-admin/super
    expect(nudgeButton({ ...base, applicable: false }, true).show).toBe(false)
    expect(nudgeButton(null, true).show).toBe(false)               // null-safe
  })

  test('before the auto nudge: shown, blocked, "send", pending note', () => {
    const v = nudgeButton({ ...base, available_at: '2026-07-24T10:30:00Z' }, true)
    expect(v).toEqual({ show: true, enabled: false, label: 'send', note: 'pending' })
  })

  test('sent but inside cooldown: blocked, "again", cooldown note', () => {
    const v = nudgeButton({ ...base, sent_at: '2026-07-24T10:00:00Z', available: false,
      available_at: '2026-07-25T10:00:00Z' }, true)
    expect(v).toEqual({ show: true, enabled: false, label: 'again', note: 'cooldown' })
  })

  test('available again: enabled, "again", sent note', () => {
    const v = nudgeButton({ ...base, sent_at: '2026-07-23T10:00:00Z', available: true }, true)
    expect(v).toEqual({ show: true, enabled: true, label: 'again', note: 'sent' })
  })
})

describe('blockerLine (request #90 P2f2d1c)', () => {
  const t = (key: string, vars?: Record<string, string>) =>
    key === 'admin.scholarship.blockers.item.income_incomplete' ? 'INCOMPLETE'
      : key === 'admin.scholarship.blockers.item.generic' ? 'GENERAL'
        : key === 'admin.scholarship.blockers.item.parent_ic_missing_member' ? `IC of ${vars?.member}` : key
  test('a labelled code reads its own line', () => {
    expect(blockerLine('income_incomplete', undefined, t)).toBe('INCOMPLETE')
    expect(blockerLine('parent_ic_missing:mother', { member: 'Mother' }, t)).toBe('IC of Mother')
  })
  test('an unlabelled code reads the general line', () => {
    expect(blockerLine('brand_new_code', undefined, t)).toBe('GENERAL')
    expect(blockerLine('brand_new_code:father', { member: 'Father' }, t)).toBe('GENERAL')
  })
  test('every code the sign step can send for Income is a card code or has a line in en, ms and ta', () => {
    for (const lang of ['en', 'ms', 'ta']) {
      const item = require(`@/messages/${lang}.json`).admin.scholarship.blockers.item
      for (const c of ['income_incomplete', 'ic_service_down', 'checks_unavailable', 'generic']) {
        expect(typeof item[c]).toBe('string')
      }
    }
    expect(isCardBlock('income_unverifiable')).toBe(true)
    expect(isCardBlock('income_rule_not_met')).toBe(true)
  })
  test('the old submit rule keeps its labels (services/blockers.income_doc_blockers is still live)', () => {
    for (const lang of ['en', 'ms', 'ta']) {
      const item = require(`@/messages/${lang}.json`).admin.scholarship.blockers.item
      for (const c of ['parent_ic_missing', 'salary_slip_missing_member', 'income_evidence_missing_member', 'str_missing']) {
        expect(typeof item[c]).toBe('string')
      }
    }
  })
})
