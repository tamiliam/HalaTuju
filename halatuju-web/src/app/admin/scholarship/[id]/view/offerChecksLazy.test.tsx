/**
 * @jest-environment jsdom
 */
/**
 * Bundle trim (chip S7): the offer letter's Checks code (`lib/offerChecks.ts`) and the reason-word tables
 * (`lib/reasonWords.ts`) belong to the viewer's lazy chunk, so a visit to the case page pays for neither. The
 * drawer passes the document's type, and the opened panel picks its words itself, with no extra load step:
 * nothing new flashes, and the chips and words draw as they did when the drawer built them.
 */
import fs from 'fs'
import path from 'path'
import { render, screen } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import DocChecksPanel from '@/components/DocChecksPanel'
import type { ViewerDoc } from '@/components/DocViewer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { reasonWordsFor } from '@/lib/reasonWords'
import en from '@/messages/en.json'

const t = (key: string, vars?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (_m, k) => vars?.[k] ?? '') : key
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

// --- the static import graph of the case page's drawer ---------------------------------------------------
const SRC = path.resolve(__dirname, '../../../../..')   // halatuju-web/src
const FROM = /(?:^|\n)\s*(?:import|export)\s+(?!type\b)[^'"\n;]*?from\s+['"]([^'"]+)['"]|(?:^|\n)\s*import\s+['"]([^'"]+)['"]/g
function resolve(spec: string, from: string): string | null {
  const base = spec.startsWith('@/') ? path.join(SRC, spec.slice(2)) : spec.startsWith('.') ? path.resolve(path.dirname(from), spec) : null
  if (!base) return null
  return ['', '.ts', '.tsx', '/index.ts', '/index.tsx'].map((e) => base + e).find((f) => fs.existsSync(f) && fs.statSync(f).isFile()) ?? null
}
function staticGraph(entry: string): Set<string> {
  const seen = new Set<string>()
  const walk = (f: string) => {
    if (seen.has(f)) return
    seen.add(f)
    const text = fs.readFileSync(f, 'utf8')
    for (const m of text.matchAll(FROM)) {
      const r = resolve(m[1] ?? m[2], f)
      if (r) walk(r)
    }
  }
  walk(entry)
  return seen
}
const names = (g: Set<string>) => [...g].map((f) => path.relative(SRC, f).replace(/\\/g, '/'))

test('the case page drawer never imports the offer Checks code or the reason words statically', () => {
  const g = names(staticGraph(path.join(__dirname, 'DocumentsDrawer.tsx')))
  expect(g).toContain('app/admin/scholarship/[id]/view/docChipRow.tsx')   // the walker does see the drawer's real imports
  for (const lazy of ['lib/offerChecks.ts', 'lib/identityChecks.ts', 'lib/reasonWords.ts', 'components/DocChecksPanel.tsx', 'components/DocViewer.tsx']) {
    expect(g).not.toContain(lazy)
  }
})

test('the viewer wrapper reaches the panel through a dynamic import only', () => {
  const g = names(staticGraph(path.join(__dirname, 'LazyDocViewer.tsx')))
  expect(g).not.toContain('components/DocChecksPanel.tsx')
  expect(g).not.toContain('lib/offerChecks.ts')
})

// --- the lazy path draws what it drew before -------------------------------------------------------------
const base = { household_member: '', original_filename: 'offer.pdf', storage_path: 'x', uploaded_at: '2026-12-01T00:00:00Z',
  superseded_at: null, download_url: 'https://example.test/offer.pdf', content_type: 'application/pdf' }
const offer = { ...base, id: 9, doc_type: 'offer_letter', chip_pill: 'problem', authenticity: null,
  chips: [
    { key: 'name', status: 'not', state: 'red', student_action: 'fix_entry', reason: 'mismatch', kind: 'fact' },
    { key: 'ic_no', status: 'verified', state: 'green', student_action: 'none', reason: 'match', kind: 'fact' },
    { key: 'pathway', status: 'partial', state: 'amber', student_action: 'we_check', reason: 'switched', kind: 'fact' },
    { key: 'reportingDate', status: 'verified', state: 'green', student_action: 'none', reason: 'official', kind: 'fact', value: '20 Jul 2026' },
  ],
  pathway_check: { name: 'mismatch', ic: 'match', candidate_name: 'SAMPLE OFFER NAME', candidate_nric: '000000-00-0000',
    programme: 'Sample Programme', institution: 'Sample University', issuer: 'Sample Office', offer_date: '1 Jun 2026',
    address: '1 Sample Road', reporting_date: '20 Jul 2026', reporting_official: true, pathway: 'match',
    switched_from: { programme: 'Earlier Programme', institution: 'Earlier College' } } }

function open(doc: unknown) {
  const app = { name: 'SAMPLE STUDENT', father_name: '', mother_name: '', other_family_members: [], income_route: 'salary',
    documents: [doc], verdict: [] } as unknown as AdminScholarshipDetail
  let viewer: ViewerDoc | null = null
  const r = render(<DocumentsDrawer app={app} t={t as never} busy="" canWrite={false}
    setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
  ;(r.container.querySelector('button[title]') as HTMLButtonElement).click()
  r.unmount()
  return viewer as unknown as ViewerDoc
}

test('an opened offer letter draws the same chip rows, states and words on the first render, with no loading placeholder', () => {
  const checks = open(offer).checks!
  expect(checks.docType).toBe('offer_letter')
  expect(checks.loadIncome).toBeUndefined()
  const { container } = render(<DocChecksPanel checks={checks} />)
  // Same rows, same order, same colour states as the served chips.
  const states = [...container.querySelectorAll('[data-check]')].map((el) => el.getAttribute('data-check'))
  expect(states).toEqual(['red', 'green', 'amber', 'green'])
  // The words: the red Name and the amber Pathway carry theirs, the green ones carry none.
  const words = [...container.querySelectorAll('[data-check-reason]')].map((el) => el.textContent)
  expect(words).toEqual([t('admin.scholarship.docsDrawer.reason.offerNameMismatch'), t('admin.scholarship.docsDrawer.reason.offerPathwaySwitched')])
  // The offer block itself (names read, switched course) is there at once; nothing is aria-busy.
  expect(screen.getByText('SAMPLE OFFER NAME')).toBeTruthy()
  expect(container.textContent).toContain('Earlier Programme')
  expect(container.querySelector('[aria-busy="true"]')).toBeNull()
  expect(container.querySelector('[data-income-checks-loading]')).toBeNull()
})

test('the panel picks the same words the drawer used to hand it, for any type', () => {
  for (const dt of ['offer_letter', 'str', 'salary_slip', 'results_slip', 'birth_certificate', 'water_bill', undefined]) {
    const { container } = render(<DocChecksPanel checks={{ chips: [], pill: 'verified', docType: dt }} />)
    expect(container.querySelector('[data-checks-panel]')).not.toBeNull()
    expect(Object.keys(reasonWordsFor(dt)).length).toBeGreaterThan(0)
  }
  expect(reasonWordsFor('offer_letter')['name.mismatch']).toBe('admin.scholarship.docsDrawer.reason.offerNameMismatch')
  expect(reasonWordsFor('water_bill')['name.mismatch']).toBeUndefined()
})

test('an opened IC (chip Doc 7) draws the Name and IC No read beside the application in the panel only', () => {
  const ic = { ...base, id: 10, doc_type: 'ic', chip_pill: 'problem', authenticity: null, vision_run_at: '2026-12-01T00:00:00Z',
    vision_name: 'TEST STUDENT ONF', vision_nric: '030303140009',
    chips: [
      { key: 'name', status: 'partial', state: 'amber', student_action: 'we_check', reason: 'check_near', kind: 'fact' },
      { key: 'ic_no', status: 'not', state: 'red', student_action: 'fix_entry', reason: 'mismatch', kind: 'fact' },
    ] }
  const app = { name: 'TEST STUDENT ONE', nric: '030303-14-0001', father_name: '', mother_name: '', other_family_members: [],
    income_route: 'salary', documents: [ic], verdict: [] } as unknown as AdminScholarshipDetail
  let viewer: ViewerDoc | null = null
  const r = render(<DocumentsDrawer app={app} t={t as never} busy="" canWrite={false}
    setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
  // The drawer row: chips only, no name, no IC number.
  expect(r.container.textContent).not.toMatch(/TEST STUDENT|030303/)
  ;(r.container.querySelector('button[title]') as HTMLButtonElement).click()
  r.unmount()
  const checks = (viewer as unknown as ViewerDoc).checks!
  expect(checks.identity?.doc.doc_type).toBe('ic')
  const { container } = render(<DocChecksPanel checks={checks} />)
  expect(container.textContent).toContain('TEST STUDENT ONF')
  expect(container.textContent).toContain('TEST STUDENT ONE')
  expect(container.textContent).toContain('030303-14-0009')
  const words = [...container.querySelectorAll('[data-check-reason]')].map((el) => el.textContent)
  expect(words).toEqual([t('admin.scholarship.docsDrawer.reason.acadPartial'), t('admin.scholarship.docsDrawer.reason.acadMismatch')])
  for (const w of words) expect(w).not.toMatch(/TEST|\d{6}/)
})
