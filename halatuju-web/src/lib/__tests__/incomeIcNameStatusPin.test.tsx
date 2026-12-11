/**
 * @jest-environment jsdom
 *
 * OCR-15 part B review fix 2 (light pin, no serializer change; TD-802). A parent card whose
 * parentage marker sits out of place now arrives with `income_ic_check.name_status` 'pending'
 * where it used to say 'match'. The owner's rule: the student side stays exactly as today. The
 * serializer is shared, so this pins the READERS instead:
 *
 *   1. what the student sees off a parent card (the IncomeIcChecklist rows, the coach trigger, the
 *      coach re-fetch signal) is identical for 'match' and 'pending';
 *   2. no student-side file reads `name_status` off an `income_ic_check`; only the admin readers
 *      listed below do (the reviewer side, which is meant to see the pending).
 *
 * `t` echoes its key. Fake values only.
 */
import path from 'path'
import { render } from '@testing-library/react'
import { IncomeIcChecklist } from '@/components/ScholarshipDocuments/checklists'
import { helpSignal, shouldShowCoach } from '@/lib/documentHelp'
import type { ApplicantDocument, IncomeIcCheck } from '@/lib/api'
import { WEB_ROOT, floorCount, readWeb, walkFloor } from '@/test/sourceGuard'

const t = (key: string) => key

function icDoc(nameStatus: string): ApplicantDocument {
  const income_ic_check = {
    member: 'father', name: 'TEST PARENT ONE', nric: '030303-14-0002', address: '',
    name_status: nameStatus, readable: true, proof_kind: 'salary_slip',
    proof_name_status: 'match', proof_nric_status: 'match', cluster_status: '',
  } as unknown as IncomeIcCheck
  // chip Doc 7: the card draws the SERVED chips, and the server serves the same ones for match and pending
  const chips = ['icNo', 'name'].map((key) => ({ key, status: 'verified', state: 'green', student_action: 'none',
    reason: 'match', kind: 'fact', label: `scholarship.docs.icCheck.${key}` }))
  return { id: 7, doc_type: 'parent_ic', household_member: 'father', vision_run_at: '2026-11-29T00:00:00Z',
    income_ic_check, chips } as unknown as ApplicantDocument
}

describe('a marker-only pending changes nothing the student sees off the parent card', () => {
  test('the card rows render the same for match and pending', () => {
    const a = render(<IncomeIcChecklist doc={icDoc('match')} t={t} />).container.innerHTML
    const b = render(<IncomeIcChecklist doc={icDoc('pending')} t={t} />).container.innerHTML
    expect(a).not.toBe('')
    expect(b).toBe(a)
  })

  test('the coach trigger and its re-fetch signal are the same', () => {
    expect(shouldShowCoach(icDoc('pending'))).toBe(shouldShowCoach(icDoc('match')))
    expect(helpSignal(icDoc('pending'))).toBe(helpSignal(icDoc('match')))
  })
})

/** The reviewer-side files that may read the relationship status off a parent card. */
const ADMIN_READERS = ['src/lib/cockpitDocFacts.ts']

function readsIcNameStatus(src: string): boolean {
  if (/income_ic_check[?!]?\.\s*name_status\b/.test(src)) return true
  if (/\{[^}]*\bname_status\b[^}]*\}\s*=\s*[\w.?!]*income_ic_check\b/.test(src)) return true
  const vars = [...src.matchAll(/(?:const|let|var)\s+(\w+)\s*=\s*[\w.?!]*income_ic_check\b/g)].map((m) => m[1])
  return vars.some((v) => new RegExp(`\\b${v}[?!]?\\.name_status\\b`).test(src))
}

describe('no student-side file reads name_status off income_ic_check', () => {
  const why = 'a marker-only pending must not reach the student (OCR-15 part B, owner option A)'
  const files = walkFloor(path.join(WEB_ROOT, 'src'), 500, why, { exts: ['.ts', '.tsx'] })
    .map((f) => path.relative(WEB_ROOT, f).split(path.sep).join('/'))
    .filter((f) => !/\.test\.tsx?$/.test(f) && !f.includes('/__tests__/') && !f.startsWith('src/test/'))
  const readers = floorCount(
    files.filter((f) => {
      const src = readWeb(f, why)
      return src.includes('income_ic_check') && readsIcNameStatus(src)
    }), 1, 'readers of income_ic_check.name_status', why)

  test('only the admin readers read it', () => {
    const outside = readers.filter((f) => !f.startsWith('src/app/admin/') && !ADMIN_READERS.includes(f))
    expect(outside).toEqual([])
  })

  test('the admin reader is reached by no student page for that status', () => {
    // checklists.tsx (the student card) borrows two helpers from cockpitDocFacts, neither of which
    // reads a parent card: the card relationship row lives in `documentFacts`, used by the cockpit.
    const src = readWeb('src/components/ScholarshipDocuments/checklists.tsx', why)
    const m = src.match(/import\s*\{([^}]*)\}\s*from\s*'@\/lib\/cockpitDocFacts'/)
    const names = (m ? m[1] : '').split(',').map((s) => s.trim()).filter(Boolean).sort()
    expect(names).not.toContain('documentFacts')
  })

  test('the scan would notice a reader', () => {
    expect(readsIcNameStatus('const c = doc.income_ic_check\nif (c?.name_status === "match") {}')).toBe(true)
    expect(readsIcNameStatus('x = d.income_ic_check?.name_status')).toBe(true)
    expect(readsIcNameStatus('const c = doc.income_ic_check\nc.display_proof_name_status')).toBe(false)
  })
})
