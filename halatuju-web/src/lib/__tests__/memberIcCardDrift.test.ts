/**
 * THE DRIFT TEST for `memberIcCard` in `incomePanel.ts` — named by its `drift-test:` marker.
 *
 * The opened income document's Checks panel sets beside a slip or EPF statement ONLY the parent IC the
 * engine compared it with: `income_engine.identity_checks._member_ic_doc` ->
 * `_cluster_docs(app, member, 'parent_ic').first()`, ordered by `document_snapshot.SNAPSHOT_ORDER`.
 * This reads those rules from the server's own source, so a change there fails here, and checks the
 * browser picks the same card on invented data. Display only: the server is the authority.
 * It also pins `shownName`'s copy of `name_guard.clean_person_name` (word lists, letter floor, strips).
 */
import { memberIcCard, NAME_JOINING_WORDS, NAME_LABEL_WORDS, NAME_MIN_LETTERS } from '@/lib/incomePanel'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { pySeq, readApi } from '@/test/apiSource'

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
    // Each return line is anchored to the end of its line, so anything chained on (an .exclude(...)) fails here.
    expect(cluster).toMatch(/if route == 'salary':[ \t]*\n[ \t]*return live_docs\(application, doc_type, member=member\)[ \t]*$/m)
    expect(cluster).toMatch(/if earner and member != earner:\s*\n\s*allowed = \[member\]/)
    expect(cluster).toMatch(/allowed = \[member, ''\]/)
    expect(cluster).toMatch(/^[ \t]*return live_docs\(application, doc_type, members=allowed\)[ \t]*$/m)
    expect(cluster).toContain("(getattr(application, 'income_route', '') or '').strip()")
    expect(cluster).toContain("(getattr(application, 'income_earner', '') or '').strip()")
  })
  test('live documents only, newest upload first, then the higher id', () => {
    expect(snapshot).toContain("SNAPSHOT_ORDER = ('-uploaded_at', '-id')")
    const live = body(snapshot, 'live_docs', SNAPSHOT)
    expect(live).toMatch(/LIVE \(not superseded\)/)
    // The snapshot path keeps live rows only, and never re-sorts; the database path filters live rows once.
    expect(live).toMatch(/^[ \t]*out = _live\(rows\)[ \t]*$/m)
    expect(body(snapshot, '_live', SNAPSHOT))
      .toMatch(/^[ \t]*return \[d for d in rows if getattr\(d, 'superseded_at', None\) is None\][ \t]*$/m)
    expect(live).toMatch(/^[ \t]*\*\*_filter_kwargs\(doc_type, doc_types, member, members\)\)\.order_by\(\*SNAPSHOT_ORDER\)[ \t]*$/m)
    expect(body(snapshot, '_filter_kwargs', SNAPSHOT)).toMatch(/^[ \t]*kwargs = \{'superseded_at__isnull': True\}[ \t]*$/m)
  })
})

const NAME_GUARD = 'apps/scholarship/name_guard.py'
const guard = readApi(NAME_GUARD)

describe('the server name guard shownName follows (name_guard.clean_person_name)', () => {
  test('the same label words, joining words and letter floor', () => {
    const labels = pySeq(guard, 'LABEL_WORDS')
    const joining = pySeq(guard, 'JOINING_WORDS')
    expect(labels.length).toBeGreaterThan(30)
    expect(joining.length).toBeGreaterThan(5)
    expect([...NAME_LABEL_WORDS].sort()).toEqual([...labels].sort())
    expect([...NAME_JOINING_WORDS].sort()).toEqual([...joining].sort())
    expect(guard).toMatch(new RegExp(`^MIN_LETTERS = ${NAME_MIN_LETTERS}[ \\t]*$`, 'm'))
  })
  test('the same strips, in the same order', () => {
    expect(guard).toContain("_NRIC_RE = re.compile(r'\\d{6}\\s*-?\\s*\\d{2}\\s*-?\\s*\\d{4}')")
    expect(guard).toContain("_LEAD_JUNK = re.compile(r'^[\\W\\d_]+')")
    expect(guard).toContain("_TRAIL_JUNK = re.compile(r'[\\s:;,|()\\-]+$')")
    expect(guard).toContain("_LABEL_PREFIX = re.compile(r'^NAMA(\\s+(PENERIMA|AHLI|PENUH|PASANGAN))?\\s*:\\s*', re.IGNORECASE)")
    const clean = body(guard, 'clean_person_name', NAME_GUARD)
    for (const line of ["s = _NRIC_RE.sub(' ', str(raw or ''))", "s = _LABEL_PREFIX.sub('', ' '.join(s.split()))",
      "s = _TRAIL_JUNK.sub('', _LEAD_JUNK.sub('', s))", 'if sum(ch.isalpha() for ch in s) < MIN_LETTERS:',
      'words = _LATIN_WORD.findall(s.upper())',
      'if words and all(w in LABEL_WORDS or w in JOINING_WORDS for w in words):']) {
      expect(clean).toContain(line)
    }
    expect(guard).toContain("_LATIN_WORD = re.compile(r'[A-Za-z]+')")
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
