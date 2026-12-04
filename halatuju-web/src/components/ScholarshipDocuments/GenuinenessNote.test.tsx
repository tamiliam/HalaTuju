/**
 * @jest-environment jsdom
 *
 * Matric/Diploma M4b (owner rulings 2026-10-29) — the student's note on a higher-results upload the
 * owner ruled is not the results asked for: a semester result slip or the polytechnic student portal
 * — any page that is not the final result (ruling B) — asks for the final academic transcript; a
 * Matriculation offer letter is not a results document;
 * every other non-genuine document keeps the general note. `t` echoes its key.
 *
 * The DRIFT half (the `doc_seen` codes and `final_owed` are the backend's own) is `GenuinenessNoteDrift.test.tsx`.
 */
import { render, screen } from '@testing-library/react'
import { GenuinenessNote, ICChecklist, genuinenessNoteKey } from './checklists'
import type { ApplicantDocument } from '@/lib/api'
import enMessages from '@/messages/en.json'
import msMessages from '@/messages/ms.json'
import taMessages from '@/messages/ta.json'

const t = (key: string) => key

function doc(status: string, doc_seen: string): ApplicantDocument {
  return { id: 1, doc_type: 'higher_results', authenticity: { status, reason: '', doc_seen } } as unknown as ApplicantDocument
}

describe('GenuinenessNote — the owner-ruled higher-results pages (M4b)', () => {
  test.each(['matric_result_slip', 'poly_result_slip', 'poly_portal_page', 'matric_transcript_not_final',
    'poly_transcript_not_final'])('%s asks for the final transcript', (seen) => {
    render(<GenuinenessNote doc={doc('final_owed', seen)} t={t} />)
    expect(screen.getByText('scholarship.docs.genuineness.askFinal')).toBeTruthy()
  })

  test('an offer letter is not a results document', () => {
    render(<GenuinenessNote doc={doc('not_higher_results', 'matric_offer_letter')} t={t} />)
    expect(screen.getByText('scholarship.docs.genuineness.notResults')).toBeTruthy()
  })

  test('every other non-genuine document keeps the general note; a genuine one shows none', () => {
    expect(genuinenessNoteKey('stpm_online_results_page')).toBe('scholarship.docs.genuineness.note')
    expect(genuinenessNoteKey(undefined)).toBe('scholarship.docs.genuineness.note')
    const { container } = render(<GenuinenessNote doc={doc('genuine', 'matric_transcript')} t={t} />)
    expect(container.textContent).toBe('')
  })
})

describe('GenuinenessNote — an offer letter (offer exact-read S6, owner rulings 2026-11-01)', () => {
  const offer = (status: string) =>
    ({ id: 2, doc_type: 'offer_letter', authenticity: { status, reason: '', doc_seen: 'ua_offer' } }) as unknown as ApplicantDocument
  test('a SUSPECT offer says "not an offer letter — upload yours if you have it" (never a blocker)', () => {
    render(<GenuinenessNote doc={offer('suspect')} t={t} />)
    expect(screen.getByText('scholarship.docs.genuineness.offerSuspect')).toBeTruthy()
  })
  test('a not_offer_letter offer gets the fail note, never "nothing is blocked"', () => {
    render(<GenuinenessNote doc={offer('not_offer_letter')} t={t} />)
    expect(screen.getByText('scholarship.docs.genuineness.offerNotOffer')).toBeTruthy()
  })
  test('a genuine offer shows no note', () => {
    const { container } = render(<GenuinenessNote doc={offer('genuine')} t={t} />)
    expect(container.textContent).toBe('')
  })
  test('the two notes exist in en / ms / ta, and only the suspect one says nothing is blocked', () => {
    for (const [m, blocked] of [[enMessages, 'Nothing is blocked'], [msMessages, 'Tiada apa-apa disekat'],
                                [taMessages, 'எதுவும் தடுக்கப்படவில்லை']] as const) {
      const g = m.scholarship.docs.genuineness
      expect(g.offerSuspect).toContain(blocked)
      expect(g.offerNotOffer).toBeTruthy()
      expect(g.offerNotOffer).not.toContain(blocked)
    }
  })
})

describe('GenuinenessNote — an uploaded sample (H9)', () => {
  test('a sample says so for every type, an offer letter included, in plain words', () => {
    for (const docType of ['str', 'offer_letter', 'salary_slip']) {
      expect(genuinenessNoteKey('sample_document', docType, `not_${docType}`)).toBe('scholarship.docs.genuineness.sampleDoc')
    }
    expect(enMessages.scholarship.docs.genuineness.sampleDoc).toBe(
      'This looks like a sample, not your real document. Please upload your own.')
  })

  // chip S9 B2: the IC card draws the note the SERVER served (key 'genuineness', kind 'note', its label).
  const ic = (chips: unknown[]) => ({
    id: 1, doc_type: 'ic', vision_run_at: '2026-11-01T09:00:00Z', vision_nric: '', vision_name: '',
    vision_nric_verdict: '', vision_name_verdict: '',
    authenticity: { status: 'not_ic', reason: '', doc_seen: 'sample_document' }, chips,
  }) as unknown as ApplicantDocument
  const note = (label: string) => ({ key: 'genuineness', status: 'partial', state: 'amber', student_action: 'none',
    kind: 'note', label: `scholarship.docs.${label}` })

  test('the IC checklist draws the served note: sample, or not a real MyKad', () => {
    const { unmount } = render(<ICChecklist doc={ic([note('genuineness.sampleDoc')])} t={t} />)
    expect(screen.getByText('scholarship.docs.genuineness.sampleDoc')).toBeTruthy()
    unmount()
    render(<ICChecklist doc={ic([note('icCheck.notGenuine')])} t={t} />)
    expect(screen.getByText('scholarship.docs.icCheck.notGenuine')).toBeTruthy()
  })

  test('B1: no served note chip, no amber note, even when the raw authenticity says not genuine', () => {
    const { container } = render(<ICChecklist doc={ic([])} t={t} />)
    expect(container.textContent).not.toContain('genuineness')
    expect(container.textContent).not.toContain('notGenuine')
    expect(container.querySelector('.bg-caution-50')).toBeNull()
  })
})
