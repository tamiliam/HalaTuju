/**
 * @jest-environment jsdom
 *
 * Request #70 — SAY EXACTLY WHAT IS MISSING before Recommend or Decline. The list under the buttons names each
 * missing item and takes the reviewer to it; a press on a greyed button shows the same list as a focused alert and
 * never acts; the phone bar follows the same rule. (The pure rule is `decisionMissing`, tested in officerCockpit.)
 */
import { act, fireEvent, screen } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, settleCockpit } from '@/test/renderCockpit'
import { buildDocument, buildInterviewSession } from '@/test/adminApplicationDetail'
import { joinFacts } from './view/DecisionMissing'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

installCockpitConsoleGuard()
beforeAll(() => { Element.prototype.scrollIntoView = jest.fn() })   // jsdom has none

// The name appearing is not "settled": the load's passive effects (DecisionCard's reset of its alert on a changed
// list) are still queued, and on a slow machine a press made now has its alert wiped by that effect. Flush them
// in act before any press. (Cloud Build flake, 24, 26 and 30 Nov.)
const loaded = async () => {
  const name = await screen.findByText('Test Student 07')
  await settleCockpit()
  return name
}
const K = 'admin.scholarship.recordVerdict.'
const btn = (key: string) => screen.getByRole('button', { name: `admin.scholarship.${key}` }) as HTMLButtonElement
const outcome = () => (document.querySelector('[data-bar-outcome]') as HTMLElement).textContent

const nothingDone = () => ({
  officer_verdict: { identity: 'pass', academic: '', income: '', pathway: 'pass', overall: '' },
  verdict_reason: '',
  interview_session: buildInterviewSession({ status: 'draft' }),
})
const readyCase = () => ({
  officer_verdict: { identity: 'pass', academic: 'pass', income: 'pass', pathway: 'pass', overall: '' },
  verdict_reason: 'The evidence supports it.',
  interview_session: buildInterviewSession({ status: 'submitted', findings: {} }),
  interview_agenda: [],
})

describe('the "Still to do" list', () => {
  it('names each missing item, in the page order, and each takes you to its place', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: nothingDone() })
    await loaded()
    const list = document.getElementById('decision-missing') as HTMLElement
    expect(list.getAttribute('role')).toBeNull()   // plain until a press
    const items = Array.from(list.querySelectorAll('li button')) as HTMLButtonElement[]
    expect(items.map((b) => b.textContent)).toEqual([
      K + 'missing.submit', K + 'missing.rate', K + 'missing.conclusion'])
    const targets = ['interview-section', 'rate-fact-academic-pass', 'verdict-reason']
    items.forEach((b, i) => {
      const el = document.getElementById(targets[i]) as HTMLElement
      expect(el).not.toBeNull()
      fireEvent.click(b)
      expect(document.activeElement).toBe(el)
    })
  })

  it('draws each item as a block, so a wrapped item keeps its bullet on its first line', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: nothingDone() })
    await loaded()
    const items = Array.from(document.querySelectorAll('#decision-missing li button')) as HTMLButtonElement[]
    expect(items.length).toBeGreaterThan(0)
    items.forEach((b) => expect(b.className.split(' ')).toContain('block'))
  })

  it('reads in plain words in all three languages (owner wording, 23 Nov)', () => {
    const at = (m: Record<string, any>) => m.admin.scholarship.recordVerdict.missing
    expect([at(en).submit, at(en).conclusion]).toEqual(['Submit interview findings', 'Write your recommendation'])
    expect([at(ms).submit, at(ms).conclusion]).toEqual(['Hantar penemuan temu duga', 'Tulis cadangan anda'])
    expect([at(ta).submit, at(ta).conclusion]).toEqual(
      ['நேர்காணல் கண்டறிதல்களைச் சமர்ப்பியுங்கள்', 'உங்கள் பரிந்துரையை எழுதுங்கள்'])
  })

  it('is gone once everything is done', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: readyCase() })
    await loaded()
    expect(document.getElementById('decision-missing')).toBeNull()
  })

  it('is not drawn for a viewer with no write right (nor are the buttons or the phone bar)', async () => {
    renderCockpit({ role: 'reviewer', stage: 'interviewing', build: nothingDone() })
    await loaded()
    expect(document.getElementById('decision-missing')).toBeNull()
    expect(screen.queryByRole('button', { name: `admin.scholarship.recordVerdict.approve` })).toBeNull()
    expect(screen.queryByRole('button', { name: /admin\.scholarship\.decisionBar\.go/ })).toBeNull()
  })
})

describe('a press on a greyed Recommend or Decline', () => {
  it.each(['recordVerdict.approve', 'recordVerdict.decline'])('%s: shows the list as a focused alert and does not act', async (key) => {
    const { api } = renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: nothingDone() })
    await loaded()
    const b = btn(key)
    expect(b.disabled).toBe(false)                          // focusable and clickable
    expect(b.getAttribute('aria-disabled')).toBe('true')
    fireEvent.click(b)
    const alert = screen.getByRole('alert')
    expect(alert.textContent).toContain(K + 'missing.conclusion')
    expect(document.activeElement).toBe(alert)
    expect(outcome()).toBe('—')                             // nothing was chosen
    expect(api.recordVerdict).not.toHaveBeenCalled()
  })

  it('a second press focuses the alert again', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: nothingDone() })
    await loaded()
    fireEvent.click(btn('recordVerdict.approve'))
    const first = screen.getByRole('alert')
    expect(document.activeElement).toBe(first)
    ;(document.getElementById('verdict-reason') as HTMLElement).focus()
    expect(document.activeElement).not.toBe(first)
    fireEvent.click(btn('recordVerdict.decline'))
    expect(document.activeElement).toBe(screen.getByRole('alert'))
  })

  it('goes back to a plain list once an item is fixed, so it is not announced again on every fix', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: nothingDone() })
    await loaded()
    fireEvent.click(btn('recordVerdict.approve'))
    expect(screen.getByRole('alert')).toBeTruthy()
    fireEvent.change(document.getElementById('verdict-reason') as HTMLTextAreaElement,
      { target: { value: 'The evidence supports it.' } })
    expect(screen.queryByRole('alert')).toBeNull()
    const list = document.getElementById('decision-missing') as HTMLElement
    expect(list).not.toBeNull()
    expect(list.textContent).not.toContain(K + 'missing.conclusion')
  })

  it('a ready decision with no bursary amount: Recommend shows the reason as a focused alert and does not act', async () => {
    const { api } = renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing',
      build: { ...readyCase(), award_amount: null, proposed_award_amount: null } })
    await loaded()
    expect(btn('recordVerdict.approve').getAttribute('aria-disabled')).toBe('true')
    expect(screen.queryByRole('alert')).toBeNull()
    fireEvent.click(btn('recordVerdict.approve'))
    const alert = screen.getByRole('alert')
    expect(alert.textContent).toBe(K + 'approveNeedsAmount')
    expect(document.activeElement).toBe(alert)
    expect(outcome()).toBe('—')
    expect(api.recordVerdict).not.toHaveBeenCalled()
    // Decline needs no amount and still works.
    fireEvent.click(btn('recordVerdict.decline'))
    expect(outcome()).toBe('admin.scholarship.recordVerdict.decline')
  })

  it('a ready case still chooses the outcome on a press', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: readyCase() })
    await loaded()
    expect(btn('recordVerdict.approve').getAttribute('aria-disabled')).toBeNull()
    fireEvent.click(btn('recordVerdict.decline'))
    expect(outcome()).toBe('admin.scholarship.recordVerdict.decline')
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('the reporting date before Recommend (F3, I-12)', () => {
  const noDate = () => ({ ...readyCase(), reporting_date: null })

  it('names "Record the reporting date", which takes you to the date box', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: noDate() })
    await loaded()
    const items = Array.from(document.querySelectorAll('#decision-missing li button')) as HTMLButtonElement[]
    expect(items.map((b) => b.textContent)).toEqual([K + 'missing.reportingDate'])
    fireEvent.click(items[0])
    expect(document.activeElement).toBe(document.getElementById('reporting-date-input'))
  })

  it('blocks Recommend only: a press shows the alert and does not act; Decline still works', async () => {
    const { api } = renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: noDate() })
    await loaded()
    expect(btn('recordVerdict.approve').getAttribute('aria-disabled')).toBe('true')
    fireEvent.click(btn('recordVerdict.approve'))
    expect(screen.getByRole('alert').textContent).toContain(K + 'missing.reportingDate')
    expect(outcome()).toBe('—')
    expect(api.recordVerdict).not.toHaveBeenCalled()
    expect(btn('recordVerdict.decline').getAttribute('aria-disabled')).toBeNull()
    fireEvent.click(btn('recordVerdict.decline'))
    expect(outcome()).toBe('admin.scholarship.recordVerdict.decline')
  })

  it('is not asked once the date is saved', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: readyCase() })
    await loaded()
    expect(document.getElementById('decision-missing')).toBeNull()
  })

  it('the line is written in all three languages', () => {
    const at = (m: Record<string, any>) => m.admin.scholarship.recordVerdict.missing.reportingDate
    expect([at(en), at(ms), at(ta)]).toEqual(
      ['Record the reporting date', 'Rekodkan tarikh pendaftaran', 'பதிவு செய்யும் தேதியைப் பதிவு செய்யவும்'])
  })
})

describe('F3 review fixes: the date line and the served box answer', () => {
  const noDate = () => ({ ...readyCase(), reporting_date: null })
  const julaiLetter = () => [buildDocument('offer_letter', {
    pathway_check: { reporting_date: 'JULAI 2026' } as never })]

  it('with Decline chosen, "Record the reporting date" leaves Still to do (fix 4)', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: noDate() })
    await loaded()
    expect(document.getElementById('decision-missing')?.textContent).toContain(K + 'missing.reportingDate')
    fireEvent.click(btn('recordVerdict.decline'))
    expect(outcome()).toBe('admin.scholarship.recordVerdict.decline')
    expect(document.getElementById('decision-missing')).toBeNull()
    expect(document.body.textContent).not.toContain(K + 'missing.reportingDate')
  })

  it('with Decline chosen and only the date missing, a Recommend press still names the date (round 2)', async () => {
    const { api } = renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: noDate() })
    await loaded()
    fireEvent.click(btn('recordVerdict.decline'))
    expect(document.getElementById('decision-missing')).toBeNull()   // the resting list leaves it out
    fireEvent.click(btn('recordVerdict.approve'))
    const alert = screen.getByRole('alert')
    expect(Array.from(alert.querySelectorAll('li button')).map((b) => b.textContent))
      .toEqual([K + 'missing.reportingDate'])
    expect(document.activeElement).toBe(alert)
    expect(outcome()).toBe('admin.scholarship.recordVerdict.decline')   // Recommend did not act
    expect(api.recordVerdict).not.toHaveBeenCalled()
    // Choosing Decline again puts the resting rule back: the date line leaves.
    fireEvent.click(btn('recordVerdict.decline'))
    expect(document.getElementById('decision-missing')).toBeNull()
  })

  it('an unreadable letter date ("JULAI 2026"): the served answer shows the box and the line (fix 1)', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing',
      build: { ...noDate(), documents: julaiLetter(), shows_reporting_date_box: true } })
    await loaded()
    expect(document.getElementById('reporting-date-input')).not.toBeNull()
    expect(document.getElementById('decision-missing')?.textContent).toContain(K + 'missing.reportingDate')
    expect(btn('recordVerdict.approve').getAttribute('aria-disabled')).toBe('true')
  })

  it('a served false hides the box and the line', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing',
      build: { ...noDate(), shows_reporting_date_box: false } })
    await loaded()
    expect(document.getElementById('reporting-date-input')).toBeNull()
    expect(document.getElementById('decision-missing')).toBeNull()
  })

  it('an emptied assessment (what a cancelled pre-interview decline serves) asks "Complete your assessment" (fix 2)', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing',
      build: { ...readyCase(), officer_verdict: {} as never, reporting_date: '2026-06-22' } })
    await loaded()
    expect(document.getElementById('decision-missing')?.textContent).toContain(K + 'missing.rate')
  })
})

describe('the phone decision bar', () => {
  it('a press while something is missing shows the same list as an alert', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: nothingDone() })
    await loaded()
    expect(screen.queryByRole('alert')).toBeNull()
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /admin\.scholarship\.decisionBar\.go/ }))
    })
    expect(screen.getByRole('alert').textContent).toContain(K + 'missing.submit')
  })

  it('a press when ready only jumps', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: readyCase() })
    await loaded()
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /admin\.scholarship\.decisionBar\.go/ }))
    })
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('the fact list reads as the language does, with the real messages', () => {
  const cat = { en, ms, ta } as Record<string, any>
  const real = (loc: string) => (key: string, params: Record<string, string> = {}) => {
    const v = key.split('.').reduce((o, k) => o?.[k], cat[loc]) as string
    return Object.entries(params).reduce((acc, [k, x]) => acc.replace(`{${k}}`, x), v)
  }
  it.each([
    ['en', 'Complete your assessment: Academic and Income'],
    ['ms', 'Lengkapkan penilaian anda: Akademik dan Pendapatan'],
    ['ta', 'உங்கள் மதிப்பீட்டை நிறைவு செய்யுங்கள்: கல்வி மற்றும் வருமானம்'],
  ])('%s', (loc, expected) => {
    const t = real(loc)
    const facts = joinFacts(['academic', 'income'].map((f) => t(`admin.scholarship.verdict.fact.${f}`)), loc)
    expect(t(K + 'missing.rate', { facts })).toBe(expected)
  })
})
