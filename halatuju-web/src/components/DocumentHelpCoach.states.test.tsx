/**
 * @jest-environment jsdom
 *
 * TD-065 surface (11): DocumentHelpCoach mounted directly. Its render states (loading shimmer, the AI
 * message, the pre-written fallback, nothing) and its fetch effect (what it calls, with what, what it
 * keeps). Only the API layer is mocked. Real English words; made-up documents only.
 */
import { act, render, screen, waitFor } from '@testing-library/react'

import DocumentHelpCoach from './DocumentHelpCoach'
import * as api from '@/lib/api'
import type { ApplicantDocument } from '@/lib/api'
import { interpolateMessage } from '@/lib/branding'
import { fallbackKeyFor, helpSignal } from '@/lib/documentHelp'
import en from '@/messages/en.json'

const lookup = (key: string, params?: Record<string, string>): string => {
  const value = key.split('.').reduce<unknown>(
    (node, part) => (node && typeof node === 'object' ? (node as Record<string, unknown>)[part] : undefined), en)
  return typeof value === 'string' ? interpolateMessage(value, params) : key
}

jest.mock('@/lib/api', () => ({ __esModule: true, ...jest.requireActual('@/lib/api'), getDocumentHelp: jest.fn() }))
jest.mock('@/lib/i18n', () => ({ ...jest.requireActual('@/lib/i18n'), useT: () => ({ t: lookup, locale: 'en' }) }))
jest.mock('next/link', () => ({ __esModule: true, default: ({ children, ...p }: { children: React.ReactNode }) => <a {...p}>{children}</a> }))

const mockApi = api as jest.Mocked<typeof api>
type Help = Awaited<ReturnType<typeof api.getDocumentHelp>>
const served = (h: Record<string, unknown>) => h as unknown as Help

function doc(over: Partial<ApplicantDocument> = {}): ApplicantDocument {
  return {
    id: 501, doc_type: 'salary_slip', original_filename: 'x', content_type: '', size: 0,
    verification_status: 'pending', uploaded_at: '', download_url: null, vision_nric: '', vision_name: '',
    vision_run_at: '2026-11-01T09:00:00Z', vision_error: '', vision_nric_verdict: '', vision_name_verdict: '',
    vision_name_match: '', vision_address_match: '', vision_fields: { student_verdict: 'wrong_doc' },
    ...over,
  } as ApplicantDocument
}

const mount = (d: ApplicantDocument, over: { token?: string | null; lang?: string; coachLabelKey?: string } = {}) =>
  render(<DocumentHelpCoach doc={d} token={'token' in over ? over.token! : 'tok'} t={lookup}
    lang={over.lang ?? 'en'} coachLabelKey={over.coachLabelKey} />)

const shimmer = (c: HTMLElement) => c.querySelector('.animate-pulse')

beforeEach(() => { window.localStorage.clear(); mockApi.getDocumentHelp.mockReset() })

describe('DocumentHelpCoach: the fetch effect', () => {
  it('asks the server once for this document, in this language, with the token', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'ai', message: 'Try a clearer photo.', verdict: 'unreadable' }))
    mount(doc({ id: 777 }), { lang: 'ms' })
    await screen.findByText('Try a clearer photo.')
    expect(mockApi.getDocumentHelp).toHaveBeenCalledTimes(1)
    expect(mockApi.getDocumentHelp).toHaveBeenCalledWith(777, 'ms', { token: 'tok' })
  })

  it('does not ask for a document with no soft problem', () => {
    const { container } = mount(doc({ vision_fields: { student_verdict: 'ok' } }))
    expect(mockApi.getDocumentHelp).not.toHaveBeenCalled()
    expect(container.innerHTML).toBe('')
  })

  it('does not ask without a token', () => {
    mount(doc(), { token: null })
    expect(mockApi.getDocumentHelp).not.toHaveBeenCalled()
  })

  it('with no token the shimmer ends: nothing is shown, not a loading bar for ever', async () => {
    const { container } = mount(doc(), { token: null })
    await waitFor(() => expect(shimmer(container)).toBeNull())
    expect(container.innerHTML).toBe('')
  })

  it('keeps the advice in the browser under the document and signal, and reuses it with no second call', async () => {
    const d = doc({ id: 888 })
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'ai', message: 'Kept advice.', verdict: 'wrong_doc' }))
    const first = mount(d)
    await screen.findByText('Kept advice.')
    const key = `halatuju_doc_help_888_${helpSignal(d)}|en`
    expect(JSON.parse(window.localStorage.getItem(key)!)).toMatchObject({ source: 'ai', message: 'Kept advice.', verdict: 'wrong_doc' })
    first.unmount()
    mockApi.getDocumentHelp.mockClear()
    mount(d)
    expect(await screen.findByText('Kept advice.')).toBeTruthy()
    expect(mockApi.getDocumentHelp).not.toHaveBeenCalled()
  })

  it('asks again for another language (the cache is per language)', async () => {
    const d = doc()
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'ai', message: 'English advice.', verdict: 'wrong_doc' }))
    const first = mount(d, { lang: 'en' })
    await screen.findByText('English advice.')
    // the English advice has landed and is stored under the English key
    expect(window.localStorage.getItem(`halatuju_doc_help_${d.id}_${helpSignal(d)}|en`)).not.toBeNull()
    first.unmount()
    expect(mockApi.getDocumentHelp).toHaveBeenCalledTimes(1)
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'ai', message: 'Tamil advice.', verdict: 'wrong_doc' }))
    mount(d, { lang: 'ta' })
    expect(await screen.findByText('Tamil advice.')).toBeTruthy()
    expect(mockApi.getDocumentHelp).toHaveBeenCalledTimes(2)
    expect(mockApi.getDocumentHelp).toHaveBeenLastCalledWith(d.id, 'ta', { token: 'tok' })
  })

  it('advice stored for English only is never shown for another language', async () => {
    const d = doc()
    window.localStorage.setItem(`halatuju_doc_help_${d.id}_${helpSignal(d)}|en`,
      JSON.stringify({ source: 'ai', message: 'Stored English.', verdict: 'wrong_doc' }))
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'ai', message: 'Fresh Tamil.', verdict: 'wrong_doc' }))
    mount(d, { lang: 'ta' })
    expect(await screen.findByText('Fresh Tamil.')).toBeTruthy()
    expect(screen.queryByText('Stored English.')).toBeNull()
    expect(mockApi.getDocumentHelp).toHaveBeenCalledWith(d.id, 'ta', { token: 'tok' })
  })

  it('a reply that lands after the card is gone is dropped, not stored', async () => {
    let release!: (h: Help) => void
    mockApi.getDocumentHelp.mockReturnValue(new Promise<Help>((r) => { release = r }))
    const d = doc({ id: 999 })
    const view = mount(d)
    view.unmount()
    await act(async () => { release(served({ source: 'ai', message: 'Late.', verdict: 'wrong_doc' })) })
    expect(window.localStorage.getItem(`halatuju_doc_help_999_${helpSignal(d)}|en`)).toBeNull()
  })
})

describe('DocumentHelpCoach: what is drawn', () => {
  it('loading: the label and a shimmer, no words, until the server answers', async () => {
    let release!: (h: Help) => void
    mockApi.getDocumentHelp.mockReturnValue(new Promise<Help>((r) => { release = r }))
    const { container } = mount(doc())
    expect(shimmer(container)).not.toBeNull()
    expect(container.textContent).toContain('Helper')
    expect(container.querySelector('p.whitespace-pre-line')).toBeNull()
    await act(async () => { release(served({ source: 'ai', message: 'Done now.', verdict: 'wrong_doc' })) })
    expect(shimmer(container)).toBeNull()
    expect(screen.getByText('Done now.')).toBeTruthy()
  })

  it('the AI message is drawn as served', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'ai', message: 'Please upload your own slip.', verdict: 'wrong_doc' }))
    mount(doc())
    expect(await screen.findByText('Please upload your own slip.')).toBeTruthy()
  })

  it('fallback: the pre-written note for the served verdict', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'fallback', message: '', verdict: 'address_mismatch' }))
    const { container } = mount(doc())
    await waitFor(() => expect(container.textContent).toContain(lookup(fallbackKeyFor('address_mismatch'))))
    expect(shimmer(container)).toBeNull()
  })

  it('an AI reply with an empty message falls back to the pre-written note', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'ai', message: '', verdict: 'wrong_doc' }))
    const { container } = mount(doc())
    await waitFor(() => expect(container.textContent).toContain(lookup(fallbackKeyFor('wrong_doc'))))
  })

  it('an unknown verdict gets the warm generic note', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'fallback', message: '', verdict: 'something_new' }))
    const { container } = mount(doc())
    await waitFor(() => expect(container.textContent).toContain(lookup('scholarship.docs.help.fallback.generic')))
  })

  it('empty: source none draws nothing at all', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'none', message: '', verdict: '' }))
    const { container } = mount(doc())
    await waitFor(() => expect(mockApi.getDocumentHelp).toHaveBeenCalled())
    await waitFor(() => expect(container.innerHTML).toBe(''))
  })

  it('error: a failed call shows the generic pre-written note and no shimmer', async () => {
    mockApi.getDocumentHelp.mockRejectedValue(new Error('network down'))
    const { container } = mount(doc())
    await waitFor(() => expect(container.textContent).toContain(lookup('scholarship.docs.help.fallback.generic')))
    expect(shimmer(container)).toBeNull()
  })

  it('a custom label key replaces the default persona label', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'ai', message: 'Hi.', verdict: 'wrong_doc' }))
    const { container } = mount(doc(), { coachLabelKey: 'scholarship.docs.assist.ok' })
    await screen.findByText('Hi.')
    expect(container.textContent).toContain(lookup('scholarship.docs.assist.ok'))
    expect(container.textContent).not.toContain('Helper')
  })
})

describe('DocumentHelpCoach: the links and lists a verdict brings', () => {
  it('name_mismatch links to the profile name', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({ source: 'ai', message: 'Check the name.', verdict: 'name_mismatch' }))
    mount(doc())
    const link = await screen.findByText(/Edit your name in your profile/)
    expect(link.closest('a')!.getAttribute('href')).toBe('/profile')
  })

  it('slip_grade_mismatch names each differing subject and links to the grades', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({
      source: 'ai', message: 'A grade differs.', verdict: 'slip_grade_mismatch',
      grade_diffs: [{ subject: 'KIMIA', typed: 'G', slip: 'E' }, { subject: 'FIZIK', typed: 'C', slip: 'B' }],
    }))
    mount(doc())
    expect(await screen.findByText('KIMIA: you entered G, but your slip shows E.')).toBeTruthy()
    expect(screen.getByText('FIZIK: you entered C, but your slip shows B.')).toBeTruthy()
    expect(screen.getByText(/Adjust my grades/).closest('a')!.getAttribute('href')).toBe('/onboarding/grades')
  })

  it('served extra subjects are each named, with no grades link on a verdict that does not carry one', async () => {
    mockApi.getDocumentHelp.mockResolvedValue(served({
      source: 'ai', message: 'Check subjects.', verdict: 'review_manually', extra_subjects: ['SEJARAH'],
    }))
    mount(doc())
    expect(await screen.findByText(/You entered SEJARAH but it isn't on your results slip/)).toBeTruthy()
    expect(screen.queryByText(/Adjust my grades/)).toBeNull()
  })

  it('no profile or grades link while loading', () => {
    mockApi.getDocumentHelp.mockReturnValue(new Promise<Help>(() => {}))
    mount(doc({ vision_fields: { student_verdict: 'name_mismatch' } }))
    expect(screen.queryByText(/Edit your name in your profile/)).toBeNull()
    expect(screen.queryByText(/Adjust my grades/)).toBeNull()
  })
})
