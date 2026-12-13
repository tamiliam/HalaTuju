/**
 * @jest-environment jsdom
 *
 * Request #80: the Blockers box says what the student still has to do. Three states
 * (still needed / awaiting consent / everything in) and the box is drawn for shortlisted only.
 * Request #90 P2d2: "still needed" lists form steps by name, then the red cards in one sentence per
 * band, then today's income lines (key doc v1.2 "The Blockers box", mock v2).
 */
import * as fs from 'fs'
import * as path from 'path'
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { BlockersPanel } from './BlockersPanel'
import type { T, AdminRole } from './shared'

const KEY = 'admin.scholarship.blockers'
const NEW_EN = 'Everything is in. The student only needs to press Submit.'
const OLD_MS = 'Tiada perkara tertunggak.'
const OLD_TA = 'நிலுவையில் எதுவும் இல்லை.'

const tKey = ((k: string) => k) as unknown as T

function load(name: string): Record<string, unknown> {
  const file = path.join(__dirname, '..', '..', '..', '..', '..', 'messages', `${name}.json`)
  return JSON.parse(fs.readFileSync(file, 'utf8')) as Record<string, unknown>
}

function lookup(messages: Record<string, unknown>, dotted: string): string {
  let node: unknown = messages
  for (const part of dotted.split('.')) {
    node = (node as Record<string, unknown>)[part]
  }
  return node as string
}

const en = load('en')
const tReal = ((k: string, vars?: Record<string, string>) =>
  lookup(en, k).replace(/\{(\w+)\}/g, (_m, v: string) => vars?.[v] ?? `{${v}}`)) as unknown as T

function mk(status: string, codes: string[], consentDone: boolean) {
  return {
    id: 1,
    status,
    consent_blockers: codes,
    completeness: { consent_done: consentDone },
    nudge: { applicable: false, sent_at: null, available: false, available_at: null },
  } as unknown as AdminScholarshipDetail
}

function draw(app: AdminScholarshipDetail, t: T) {
  return render(
    <BlockersPanel app={app} t={t} busy="" isSuper={false} role={null as unknown as AdminRole}
      nudgeMsg="" doNudge={jest.fn()} />,
  )
}

describe('BlockersPanel (request #80)', () => {
  it('shortlisted, nothing owed, consent given: shows the "none" line only', () => {
    draw(mk('shortlisted', [], true), tKey)
    expect(screen.getByText(`${KEY}.none`)).toBeTruthy()
    expect(screen.queryByText(`${KEY}.awaitingConsent`)).toBeNull()
    expect(screen.queryByText(`${KEY}.stillNeeded`)).toBeNull()
  })

  it('shortlisted, nothing owed, consent not given: shows awaitingConsent, not "none"', () => {
    draw(mk('shortlisted', [], false), tKey)
    expect(screen.getByText(`${KEY}.awaitingConsent`)).toBeTruthy()
    expect(screen.queryByText(`${KEY}.none`)).toBeNull()
  })

  it('shortlisted with one blocker: shows "still needed", not "none"', () => {
    draw(mk('shortlisted', ['quiz_incomplete'], true), tKey)
    expect(screen.getByText(`${KEY}.stillNeeded`)).toBeTruthy()
    expect(screen.queryByText(`${KEY}.none`)).toBeNull()
  })

  it('a status that is not shortlisted: the box is not drawn', () => {
    draw(mk('profile_complete', [], true), tKey)
    expect(screen.queryByText(`${KEY}.title`)).toBeNull()
    expect(screen.queryByText(`${KEY}.none`)).toBeNull()
  })

  it('with the real English file, the "none" state reads the owner wording', () => {
    const { container } = draw(mk('shortlisted', [], true), tReal)
    expect(container.textContent).toContain(NEW_EN)
    expect(screen.getByText(NEW_EN)).toBeTruthy()
  })
})

describe('BlockersPanel: form steps, red cards, documents (request #90 P2d2)', () => {
  it('mock v2 case: form steps by name, one sentence per red band, then the income lines', () => {
    const { container } = draw(mk('shortlisted', ['quiz_incomplete', 'address_incomplete',
      'identity_unverifiable', 'pathway_rule_not_met', 'str_missing'], false), tReal)
    const text = container.textContent || ''
    expect(text).toContain('Still needed before consent')
    expect(screen.getByText('Quiz: not finished.')).toBeTruthy()
    expect(screen.getByText('Your Story: Home address.')).toBeTruthy()
    expect(screen.getByTestId('blockers-cards').textContent).toBe(
      "1 card is in Can't verify state: Identity. 1 card is in Rule not met state: Pathway. See the cards.")
    expect(screen.getByText(lookup(en, `${KEY}.item.str_missing`))).toBeTruthy()
    // Form steps come before Documents; no "stuck at" line any more.
    expect(text.indexOf('Form steps')).toBeLessThan(text.indexOf('Documents'))
    expect(text).not.toMatch(/stuck/i)
    expect(screen.queryByText('All done.')).toBeNull()
  })

  it('two cards in one band are counted and named in card order', () => {
    draw(mk('shortlisted', ['pathway_unverifiable', 'academic_unverifiable'], true), tReal)
    expect(screen.getByTestId('blockers-cards').textContent).toBe(
      "2 cards are in Can't verify state: Academic, Pathway. See the cards.")
  })

  it('no form step owed: "All done." under Form steps', () => {
    draw(mk('shortlisted', ['academic_rule_not_met'], true), tReal)
    expect(screen.getAllByText('All done.')).toHaveLength(1)
    expect(screen.getByTestId('blockers-cards').textContent).toBe(
      '1 card is in Rule not met state: Academic. See the cards.')
  })

  it('only form steps owed: "All done." under Documents, no card sentence', () => {
    draw(mk('shortlisted', ['funding_incomplete'], true), tReal)
    expect(screen.getByText('Funding: not finished.')).toBeTruthy()
    expect(screen.getAllByText('All done.')).toHaveLength(1)
    expect(screen.queryByTestId('blockers-cards')).toBeNull()
  })

  it('member-qualified and service codes keep their own lines', () => {
    draw(mk('shortlisted', ['parent_ic_missing:mother', 'ic_service_down'], true), tKey)
    expect(screen.getByText(`${KEY}.item.parent_ic_missing_member`)).toBeTruthy()
    expect(screen.getByText(`${KEY}.item.ic_service_down`)).toBeTruthy()
  })

  it.each(['en', 'ms', 'ta'])('%s has every new Blockers word', (code) => {
    const m = load(code)
    for (const k of ['stillNeeded', 'formSteps', 'documents', 'allDone', 'cardsInBand_one',
      'cardsInBand_other', 'seeCards', 'formStep.quiz_incomplete', 'formStep.story_incomplete',
      'formStep.family_incomplete', 'formStep.address_incomplete', 'formStep.funding_incomplete',
      'item.ic_service_down', 'item.checks_unavailable']) {
      const v = lookup(m, `${KEY}.${k}`)
      expect(typeof v).toBe('string')
      expect(v.trim().length).toBeGreaterThan(0)
    }
    for (const k of ['cardsInBand_one', 'cardsInBand_other']) {
      for (const ph of ['{band}', '{cards}']) expect(lookup(m, `${KEY}.${k}`)).toContain(ph)
    }
    expect(lookup(m, `${KEY}.cardsInBand_other`)).toContain('{n}')
  })
})

describe('admin.scholarship.blockers.none wording (request #80)', () => {
  const key = `${KEY}.none`

  it('en is exactly the owner wording', () => {
    expect(lookup(en, key)).toBe(NEW_EN)
  })

  it.each([['ms', OLD_MS], ['ta', OLD_TA]])('%s is a new non-empty draft, not en and not the old line', (code, old) => {
    const v = lookup(load(code), key)
    expect(typeof v).toBe('string')
    expect(v.trim().length).toBeGreaterThan(0)
    expect(v).not.toBe(NEW_EN)
    expect(v).not.toBe(old)
  })
})
