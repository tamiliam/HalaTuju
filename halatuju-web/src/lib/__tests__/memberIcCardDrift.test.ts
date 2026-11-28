/**
 * THE DRIFT TEST for `memberIcCard` in `incomePanel.ts` — named by its `drift-test:` marker.
 *
 * The opened income document's Checks panel sets beside a slip or EPF statement ONLY the parent IC the
 * engine compared it with: `income_engine.identity_checks._member_ic_doc` ->
 * `_cluster_docs(app, member, 'parent_ic').first()`, ordered by `document_snapshot.SNAPSHOT_ORDER`.
 * This reads those rules from the server's own source, so a change there fails here, and checks the
 * browser picks the same card on invented data. Display only: the server is the authority.
 */
import { memberIcCard } from '@/lib/incomePanel'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { readApi } from '@/test/apiSource'

const IDENTITY = 'apps/scholarship/income_engine/identity_checks.py'
const SNAPSHOT = 'apps/scholarship/document_snapshot.py'
const identity = readApi(IDENTITY)
const snapshot = readApi(SNAPSHOT)

function body(src: string, fn: string, file: string): string {
  const start = src.indexOf(`def ${fn}(`)
  if (start < 0) throw new Error(`drift test: no ${fn} in ${file}; the rule moved, follow it`)
  const next = src.indexOf('\ndef ', start + 1)
  return src.slice(start, next < 0 ? undefined : next)
}

const cluster = body(identity, '_cluster_docs', IDENTITY)
const memberIc = body(identity, '_member_ic_doc', IDENTITY)

describe('the server rules memberIcCard follows', () => {
  test('the IC is the FIRST parent_ic of the member cluster, and none without a member', () => {
    expect(memberIc).toMatch(/if not member:\s*\n\s*return None/)
    expect(memberIc).toContain("_cluster_docs(application, member, 'parent_ic').first()")
  })
  test('salary route: the member tag only; other routes: also untagged unless another earner is named', () => {
    expect(cluster).toMatch(/if route == 'salary':\s*\n\s*return live_docs\(application, doc_type, member=member\)/)
    expect(cluster).toMatch(/if earner and member != earner:\s*\n\s*allowed = \[member\]/)
    expect(cluster).toMatch(/allowed = \[member, ''\]/)
    expect(cluster).toContain("(getattr(application, 'income_route', '') or '').strip()")
    expect(cluster).toContain("(getattr(application, 'income_earner', '') or '').strip()")
  })
  test('live documents only, newest upload first, then the higher id', () => {
    expect(snapshot).toContain("SNAPSHOT_ORDER = ('-uploaded_at', '-id')")
    expect(body(snapshot, 'live_docs', SNAPSHOT)).toMatch(/LIVE \(not superseded\)/)
  })
})

describe('the browser picks the same card', () => {
  const card = (id: number, member: string, at: string, superseded: string | null = null) =>
    ({ id, doc_type: 'parent_ic', household_member: member, uploaded_at: at, superseded_at: superseded })
  const app = (docs: unknown[], route = 'salary', earner = '') =>
    ({ income_route: route, income_earner: earner, documents: docs }) as unknown as AdminScholarshipDetail
  const pick = (a: AdminScholarshipDetail, member: string) => memberIcCard(a, member)?.doc.id ?? null

  test('no member, no card', () => {
    expect(memberIcCard(app([card(1, 'father', '2026-10-01T00:00:00Z')]), '')).toBeUndefined()
  })
  test('salary: the tag only', () => {
    expect(pick(app([card(1, '', '2026-10-02T00:00:00Z'), card(2, 'father', '2026-10-01T00:00:00Z')]), 'father')).toBe(2)
  })
  test('other routes: untagged counts unless another earner is named', () => {
    const docs = [card(1, '', '2026-10-02T00:00:00Z'), card(2, 'father', '2026-10-01T00:00:00Z')]
    expect(pick(app(docs, 'str'), 'father')).toBe(1)
    expect(pick(app(docs, 'str', 'father'), 'father')).toBe(1)
    expect(pick(app(docs, 'str', 'mother'), 'father')).toBe(2)
  })
  test('superseded skipped; newest first; tie on time goes to the higher id', () => {
    expect(pick(app([card(3, 'father', '2026-10-05T00:00:00Z', '2026-10-06T00:00:00Z'),
      card(2, 'father', '2026-10-01T00:00:00Z')]), 'father')).toBe(2)
    expect(pick(app([card(4, 'father', '2026-10-01T00:00:00Z'), card(2, 'father', '2026-10-01T00:00:00Z')]), 'father')).toBe(4)
  })
})
