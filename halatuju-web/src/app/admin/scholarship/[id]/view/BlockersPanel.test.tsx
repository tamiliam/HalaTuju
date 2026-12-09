/**
 * @jest-environment jsdom
 *
 * Request #80: the Blockers box says what the student still has to do. Three states
 * (owes / awaiting consent / everything in) and the box is drawn for shortlisted only.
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
const tReal = ((k: string) => lookup(en, k)) as unknown as T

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
    expect(screen.queryByText(`${KEY}.owes`)).toBeNull()
  })

  it('shortlisted, nothing owed, consent not given: shows awaitingConsent, not "none"', () => {
    draw(mk('shortlisted', [], false), tKey)
    expect(screen.getByText(`${KEY}.awaitingConsent`)).toBeTruthy()
    expect(screen.queryByText(`${KEY}.none`)).toBeNull()
  })

  it('shortlisted with one blocker: shows owes, not "none"', () => {
    draw(mk('shortlisted', ['quiz_incomplete'], true), tKey)
    expect(screen.getByText(`${KEY}.owes`)).toBeTruthy()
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
