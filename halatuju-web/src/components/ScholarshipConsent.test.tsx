/**
 * @jest-environment jsdom
 *
 * Audit sprint A2.8a (TD-400): when the parent's IC was only half read during our outage, the consent
 * refusal says "try later" (the existing blocker words), never the generic "something went wrong".
 */
import { act, fireEvent, render, screen } from '@testing-library/react'
import ScholarshipConsent from './ScholarshipConsent'
import * as api from '@/lib/api'
import { wordsReady } from '@/lib/wordsReady'

// Resolve real en copy (with {placeholders}); a missing key comes back as the key, like the real hook.
jest.mock('@/lib/i18n', () => {
  const en = require('@/messages/en.json')
  const look = (k: string): string | undefined =>
    k.split('.').reduce((o: any, p: string) => (o == null ? o : o[p]), en)
  const t = (k: string, p?: Record<string, string>) => {
    const v = look(k)
    return typeof v !== 'string' ? k : v.replace(/\{(\w+)\}/g, (_m, n) => p?.[n] ?? '')
  }
  // #90 P2d2: the card rows use tOr (a missing key falls back), same as the real one.
  const tOr = (tt: typeof t, k: string, fallback: string, p?: Record<string, string>) => {
    const v = tt(k, p)
    return v === k ? fallback : v
  }
  return { useT: () => ({ t, locale: 'en' }), tOr }
})
jest.mock('@/lib/api')
jest.mock('@/lib/wordsReady', () => ({ wordsReady: jest.fn(() => Promise.resolve()) }))
const mockApi = api as jest.Mocked<typeof api>

const STATUS = {
  is_minor: true, consent_version: 'v', consents: [], student_name: 'PELAJAR CONTOH',
  student_nric: '030303-14-5678', student_gender: '', parent_ic_vision_nric: '', parent_ic_vision_name: '',
  blockers: [],
} as unknown as api.ConsentStatus

async function fillAndSubmit(code: string) {
  mockApi.getConsentStatus.mockResolvedValue(STATUS)
  mockApi.listDocuments.mockResolvedValue({ documents: [{ doc_type: 'parent_ic' }] } as never)
  mockApi.recordConsent.mockRejectedValueOnce(Object.assign(new Error('400'), { code }))
  render(<ScholarshipConsent token="tok" locale="en" />)
  // The switch renders before the status loads; wait for the minor-only textboxes (slow under load).
  const [name, nric] = await screen.findAllByRole('textbox')
  fireEvent.change(name, { target: { value: 'IBU CONTOH' } })
  fireEvent.change(nric, { target: { value: '030303140202' } })
  fireEvent.change(screen.getByRole('combobox'), { target: { value: 'mother' } })
  fireEvent.click(screen.getByRole('switch'))
  await act(async () => { fireEvent.submit(screen.getByRole('switch').closest('form') as HTMLFormElement) })
}

beforeEach(() => jest.clearAllMocks())

it('TD-400: a half-read parent IC refusal says try later', async () => {
  await fillAndSubmit('parent_ic_service_down')
  expect(await screen.findByText(/temporarily unavailable/)).toBeTruthy()
  expect(mockApi.recordConsent).toHaveBeenCalledTimes(1)
})

it('any other refusal keeps the generic line', async () => {
  await fillAndSubmit('parent_ic_nric_mismatch')
  expect(await screen.findByText(/Could not record your consent/)).toBeTruthy()
})

async function renderWith(blockers: string[], cardNotes: api.CardNote[] = [], incomeReasons?: unknown[]) {
  mockApi.getConsentStatus.mockResolvedValue(
    { ...STATUS, is_minor: false, blockers, card_notes: cardNotes, income_reasons: incomeReasons } as never)
  mockApi.listDocuments.mockResolvedValue({ documents: [] } as never)
  render(<ScholarshipConsent token="tok" locale="en" />)
  await screen.findByRole('switch')
  // The switch renders before the status loads: wait for the list itself, or the first case
  // can read the page before its blockers arrive.
  if (blockers.length) await screen.findByText(/Before you can give consent/)
  else await act(async () => { await Promise.resolve() })
}

describe('Fix 4a: each blocker names the document, the person and the action', () => {
  it.each([
    ['parent_ic_missing:father', /clear photo of the front of Father's IC/],
    ['salary_slip_missing:mother', /Mother's latest salary slip/],
    ['str_needs_recipient_ic:guardian', /Legal guardian's STR page that shows their IC number/],
    ['income_evidence_missing:brother', /Elder brother's income/],
    ['income_doc_unapproved:sister', /Elder sister's income document signed and stamped/],
    ['str_stale:2025', /Your STR is from 2025/],
  ])('%s', async (code, text) => {
    await renderWith([code])
    expect(screen.getByText(text)).toBeTruthy()
  })

  it('an unknown code shows the safe generic line, never a raw key', async () => {
    await renderWith(['brand_new_code:father'])
    expect(screen.getByText(/One item in the Documents step still needs your attention/)).toBeTruthy()
    expect(screen.queryByText(/scholarship\.consent/)).toBeNull()
  })

  it('shows the Partial match note under the list', async () => {
    await renderWith(['identity_unverifiable'])
    expect(screen.getByText(/"Partial match" mark on your own IC does not stop you giving consent/)).toBeTruthy()
  })

  it('shows the Partial match note for a parent IC item too', async () => {
    await renderWith(['parent_ic_missing:father'])
    expect(screen.getByText(/Partial match/)).toBeTruthy()
  })

  it('#90 P2c: a red Identity card (identity_unverifiable) shows its line and the Partial match note', async () => {
    await renderWith(['identity_unverifiable'])
    expect(screen.getByText(/We can't confirm your identity from your IC yet/)).toBeTruthy()
    expect(screen.getByText(/Partial match/)).toBeTruthy()
  })

  it.each([
    ['academic_unverifiable', /We can't confirm your results yet/],
    ['academic_rule_not_met', /do not meet this scholarship's results rule/],
    ['pathway_unverifiable', /We can't confirm your place of study yet/],
    ['pathway_rule_not_met', /or the course you chose breaks a scholarship rule/],
  ])('#90 P2c: %s has its own line and no Partial match note', async (code, text) => {
    await renderWith([code])
    expect(screen.getByText(text)).toBeTruthy()
    expect(screen.queryByText(/Partial match/)).toBeNull()
  })

  it('no IC item listed: no Partial match note', async () => {
    await renderWith(['str_missing', 'str_needs_recipient_ic'])
    expect(screen.getByText(/Before you can give consent/)).toBeTruthy()
    expect(screen.queryByText(/Partial match/)).toBeNull()
  })

  it('no blockers: no list and no note', async () => {
    await renderWith([])
    expect(screen.queryByText(/Before you can give consent/)).toBeNull()
    expect(screen.queryByText(/Partial match/)).toBeNull()
  })
})

describe('#90 P2d2: a red card reads its served note row, in the officer words without points', () => {
  const identityNote = {
    card: 'identity', band: 'unverifiable', points: 70, waiting: false, blocks: true,
    blockCode: 'identity_unverifiable', rules: [], kind: 'needed',
    found: [{ doc: 'ic', track: 'ic', chip: 'name', state: 'red', reason: 'mismatch', points: 30 }],
    needed: [{ doc: 'ic', action: 'check' }],
  } as unknown as api.CardNote
  const pathwayNote = {
    card: 'pathway', band: 'ruleNotMet', points: null, waiting: false, blocks: true,
    blockCode: 'pathway_rule_not_met', rules: ['pathway_offer_private'], kind: 'needed',
    found: [], needed: [{ doc: 'offer_letter', action: 'check' }],
  } as unknown as api.CardNote

  it('Identity: the card name, Found and Needed, and no points', async () => {
    await renderWith(['identity_unverifiable'], [identityNote])
    const row = screen.getByTestId('consent-note-identity')
    expect(row.textContent).toBe('Identity' +
      'Found: On the IC, Name does not match.' +
      "Needed: The student's own IC, or the entries corrected to match it.")
    expect(row.textContent).not.toMatch(/point/i)
    // The note row replaces the P2c line, it is not added to it.
    expect(screen.queryByText(/We can't confirm your identity from your IC yet/)).toBeNull()
    expect(screen.getByText(/Partial match/)).toBeTruthy()
  })

  it('Pathway Rule not met: the rule sentence and the rule\'s own Needed line', async () => {
    await renderWith(['pathway_rule_not_met', 'str_missing'], [pathwayNote])
    const row = screen.getByTestId('consent-note-pathway')
    expect(row.textContent).toContain('Found: The offer letter is from a private institution.')
    expect(row.textContent).toContain('Needed: An offer letter from a public institution (public university, polytechnic, community college, matriculation, Form 6, IKBN, IKM or ILP), if the student has one.')
    // Income lines are unchanged until Sprint 3.
    expect(screen.getByText(/Upload your STR document/)).toBeTruthy()
  })

  it('a non-blocking note (To make it Certain) is not shown to the student', async () => {
    await renderWith(['str_missing'], [{ ...identityNote, blocks: false, blockCode: null, kind: 'toCertain' } as api.CardNote])
    expect(screen.queryByTestId('consent-note-identity')).toBeNull()
  })

  it('a card code without a note keeps its own P2c line', async () => {
    await renderWith(['academic_unverifiable'], [pathwayNote])
    expect(screen.getByText(/We can't confirm your results yet/)).toBeTruthy()
    expect(screen.queryByTestId('consent-note-pathway')).toBeNull()
  })
})

describe('#90 bundle trim: only the list waits for the words of the language on screen', () => {
  const ready = wordsReady as jest.MockedFunction<typeof wordsReady>
  const LIST = /Before you can give consent/
  const note = (blocks: boolean) => ({
    card: 'identity', band: blocks ? 'unverifiable' : 'review', points: 0, waiting: false, blocks,
    blockCode: blocks ? 'identity_unverifiable' : '', rules: [], kind: 'needed',
    found: [{ doc: 'ic', track: 'ic', chip: null, state: 'missing', reason: '', points: 60 }],
    needed: [{ doc: 'ic', action: 'upload' }],
  } as unknown as api.CardNote)
  const BLOCKED = { is_minor: false, blockers: ['identity_unverifiable'], card_notes: [note(true)] }
  const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 0)) })
  let arrive: Record<string, () => void>

  const show = async (over: object, docs: object[] = []) => {
    mockApi.getConsentStatus.mockResolvedValue({ ...STATUS, ...over } as never)
    mockApi.listDocuments.mockResolvedValue({ documents: docs } as never)
    const onChange = jest.fn()
    const view = render(<ScholarshipConsent token="tok" locale="ms" onChange={onChange} />)
    await settle()
    return { ...view, onChange }
  }
  const button = () => screen.getByRole('button', { name: /Give consent|Saving/ }) as HTMLButtonElement

  // Every language's words stay in the air until the test lands them.
  beforeEach(() => {
    arrive = {}
    ready.mockImplementation((l) => new Promise<void>((r) => { arrive[String(l)] = r }))
  })
  afterEach(() => { ready.mockImplementation(() => Promise.resolve()) })

  it('(a) words pending: the status is already in force, only the list is missing', async () => {
    await show(BLOCKED)
    expect(ready).toHaveBeenCalledWith('ms')
    expect(screen.queryByText(LIST)).toBeNull()
    expect(screen.getByText(/PELAJAR CONTOH/)).toBeTruthy()
    fireEvent.click(screen.getByRole('switch'))
    expect(button().disabled).toBe(true)
    fireEvent.click(button())
    await settle()
    expect(mockApi.recordConsent).not.toHaveBeenCalled()
  })

  it('(b) the words arrive: the list is drawn, the card row with it', async () => {
    await show(BLOCKED)
    await act(async () => { arrive.ms() })
    expect(screen.getByText(LIST)).toBeTruthy()
    expect(screen.getByTestId('consent-note-identity')).toBeTruthy()
    expect(button().disabled).toBe(true)
  })

  it('(b) a plain blocker line (no card row) waits too', async () => {
    await show({ ...BLOCKED, card_notes: [] })
    expect(screen.queryByText(LIST)).toBeNull()
    await act(async () => { arrive.ms() })
    expect(screen.getByText(/We can't confirm your identity from your IC yet/)).toBeTruthy()
  })

  it('(c) an amber-only note is never drawn, so nothing is waited for', async () => {
    await show({ is_minor: false, blockers: [], card_notes: [note(false)] })
    expect(ready).not.toHaveBeenCalled()
    expect(screen.getByText(/PELAJAR CONTOH/)).toBeTruthy()
    expect(screen.queryByText(LIST)).toBeNull()
  })

  it('(d) a minor sees the guardian form while the words are pending', async () => {
    await show({ ...BLOCKED, is_minor: true })
    expect(screen.queryByText(LIST)).toBeNull()
    expect(screen.getAllByRole('textbox')).toHaveLength(2)
    expect(screen.getByRole('combobox')).toBeTruthy()
  })

  it('(e) a language switch while pending: the list follows the new language, not the old answer', async () => {
    const { rerender } = await show(BLOCKED)
    rerender(<ScholarshipConsent token="tok" locale="ta" />)
    await settle()
    expect(ready).toHaveBeenLastCalledWith('ta')
    await act(async () => { arrive.ms() })
    expect(screen.queryByText(LIST)).toBeNull()
    await act(async () => { arrive.ta() })
    expect(screen.getByText(LIST)).toBeTruthy()
    // A later switch waits again for its own words.
    rerender(<ScholarshipConsent token="tok" locale="ms" />)
    expect(screen.queryByText(LIST)).toBeNull()
    await act(async () => { arrive.ms() })
    expect(screen.getByText(LIST)).toBeTruthy()
    expect(mockApi.getConsentStatus).toHaveBeenCalledTimes(1)
  })

  it('(f) a POST answered with words pending: Saving ends and the parent is told', async () => {
    const { onChange } = await show({ is_minor: false, blockers: [] })
    mockApi.recordConsent.mockResolvedValueOnce({} as never)
    mockApi.getConsentStatus.mockResolvedValue({ ...STATUS, ...BLOCKED } as never)
    fireEvent.click(screen.getByRole('switch'))
    fireEvent.click(button())
    await settle()
    expect(mockApi.recordConsent).toHaveBeenCalledTimes(1)
    expect(ready).toHaveBeenCalledWith('ms')
    expect(screen.queryByText(/Saving/)).toBeNull()
    expect(onChange).toHaveBeenCalledTimes(1)
  })

  it('a service-outage item keeps its own sentence, and says the IC can be sent again', async () => {
    await show({ is_minor: false, blockers: ['ic_service_down'] })
    await act(async () => { arrive.ms() })
    expect(screen.getByText(/document-check service is temporarily unavailable/)).toBeTruthy()
  })
})

describe('#90 P2f2d1c: the words of a red Income card at the sign step', () => {
  const lines = () => screen.getAllByTestId('consent-income-line').map((e) => e.textContent || '')
  const RULE = /The income on the documents is above this programme's limit for a household of this size\. If a document or the household size is wrong, please correct it\./

  it('income_unverifiable with an unreadable amount names the earner and the document', async () => {
    await renderWith(['income_unverifiable'], [], [{ code: 'income_amount_unreadable', member: 'father', doc_type: 'salary_slip' }])
    expect(lines()).toEqual([
      "We could not read the income amount on Father's document. Please upload a clear copy that shows the amount."])
  })

  it('two earners give one line each', async () => {
    await renderWith(['income_unverifiable'], [], [
      { code: 'income_amount_unreadable', member: 'father', doc_type: 'salary_slip' },
      { code: 'income_amount_unreadable', member: 'mother', doc_type: 'epf' }])
    expect(lines().map((l) => l.match(/on (\w+)'s document/)?.[1])).toEqual(['Father', 'Mother'])
  })

  it('income_rule_not_met says the household is over the programme limit', async () => {
    await renderWith(['income_rule_not_met'], [], [{ code: 'income_over_limit' }])
    expect(lines()).toHaveLength(1)
    expect(lines()[0]).toMatch(RULE)
  })

  it.each(['brother', 'sister'])('the STR of a %s: says it does not count and what to send', async (member) => {
    await renderWith(['income_unverifiable'], [], [{ code: 'income_str_sibling', member, doc_type: 'str' }])
    expect(lines()).toEqual(["The STR is in a brother's or sister's name, so it does not count. Please upload the STR of a parent or guardian, or a parent's or guardian's latest payslip."])
  })

  it('income_rule_not_met with no reasons (an older API) still gives its own sentence', async () => {
    await renderWith(['income_rule_not_met'])
    expect(lines()[0]).toMatch(RULE)
  })

  it('income_unverifiable with no reasons gives the general income sentence', async () => {
    await renderWith(['income_unverifiable'], [], [])
    expect(lines()[0]).toMatch(/We cannot confirm your household income from your documents yet/)
  })

  it('income_incomplete points to the Household income section', async () => {
    await renderWith(['income_incomplete'])
    expect(screen.getByText('Complete the Household income section in the Documents step.')).toBeTruthy()
  })

  it.each([
    ['ic_service_down', /document-check service is temporarily unavailable.*You can also send that IC again/],
    ['checks_unavailable', /This is on our side/],
  ])('%s keeps its own sentence', async (code, text) => {
    await renderWith([code])
    expect(screen.getByText(text)).toBeTruthy()
  })

  it('an unknown reason falls back to the general income sentence, never a raw key or an empty line', async () => {
    await renderWith(['income_unverifiable'], [], [{ code: 'brand_new_reason' }, { code: 'income_amount_unreadable', member: 'cousin' }, null])
    const got = lines()
    expect(got.every((l) => l.trim().length > 0)).toBe(true)
    expect(got.join(' ')).not.toMatch(/documentsTab|consentBlocker|reason_|brand_new/)
    expect(got[0]).toMatch(/One of your income documents needs your attention/)
  })

  it('an unknown member falls back to "your family member"', async () => {
    await renderWith(['income_unverifiable'], [], [{ code: 'income_amount_unreadable', member: 'cousin' }])
    expect(lines()[0]).toMatch(/on your family member's document/)
  })

  it('shows no points, no money figure and no limit figure, whatever the API carries', async () => {
    await renderWith(['income_unverifiable', 'income_rule_not_met'], [], [
      { code: 'income_amount_unreadable', member: 'father', doc_type: 'salary_slip', points: 5, amount: 'RM 4,200', limit: 'RM 5,000' },
      { code: 'income_over_limit', points: 6, amount: 4200, limit: 5000 }])
    const text = lines().join(' ')
    expect(text).not.toMatch(/\d/)
    expect(text).not.toMatch(/RM|points?\b/i)
  })
})
