/**
 * THE DRIFT TEST for `adminApplicationDetail.ts` — named by its `drift-test:` marker.
 *
 * The front-end fixture and `halatuju_api/apps/scholarship/tests/factories.py` describe the SAME
 * funnel from two sides. A stage added, renamed or removed on the Python side and not here would
 * leave the cockpit tested against a state the product no longer reaches — which is exactly the
 * class of defect (BrightPath #24) both files were built to stop.
 *
 * ⚠ IT COMPARES THE STAGE **NAMES**, AND DELIBERATELY NOTHING ELSE. The two sides carry different
 * shapes — a Django row versus the serialiser's JSON — so a field-by-field comparison would be a
 * second mapping to maintain and would rot faster than the thing it guards. What must never drift
 * is the vocabulary: the stages, which of them have two roads, and where each terminal branch
 * leaves the main line. All three are read out of the Python source below.
 *
 * ⚠ IT READS SOURCE TEXT, which the house rule otherwise reserves for structural claims. This IS
 * one: the subject is a literal tuple in another language's source, and there is nothing to
 * render. If the file cannot be found the test FAILS rather than skipping — a drift guard that
 * quietly passes when it cannot see its subject is worse than no guard.
 */
import { BRANCHES, buildApplicationDetail, OFFICER_QUERY_STATUSES, OUTCOME_STAGES, QUERYING_LOCKED_STATUSES, STAGES } from '@/test/adminApplicationDetail'
import { pySeq, readApi } from '@/test/apiSource'

// ⚠ `readApi` with a repo-relative literal, not a hand-rolled `path.resolve` (TD-276, code health
// H16). It throws a NAMED failure when the factory moves, and the api's own
// `test_web_guards_read_live_paths.py` extracts this literal — so a backend sprint that moves
// `factories.py` goes red in its OWN gate rather than killing this file silently (H13).
const FACTORY = 'apps/scholarship/tests/factories.py'

/** CRLF collapsed on read by `readApi`: the authoring machine is Windows and the gate is Linux. */
const source = (): string => readApi(FACTORY)

/** The quoted names inside the first `NAME = (...)` tuple, comments stripped. */
function pythonTuple(src: string, name: string): string[] {
  const at = src.indexOf(`\n${name} = (`)
  if (at < 0) throw new Error(`${name} is no longer a tuple in factories.py`)
  const open = src.indexOf('(', at)
  const close = src.indexOf('\n)', open)
  const body = src.slice(open, close).replace(/#[^\n]*/g, '')
  return (body.match(/'([a-z_]+)'/g) || []).map((q) => q.slice(1, -1))
}

/** The quoted names inside a `NAME = frozenset({...})` / `= {...}` literal. */
function pythonSet(src: string, name: string): string[] {
  const at = src.indexOf(`\n${name} = `)
  if (at < 0) throw new Error(`${name} is no longer defined in factories.py`)
  const open = src.indexOf('{', at)
  const close = src.indexOf('}', open)
  const body = src.slice(open, close).replace(/#[^\n]*/g, '')
  return (body.match(/'([a-z_]+)'/g) || []).map((q) => q.slice(1, -1))
}

describe('the fixture mirrors the backend factory', () => {
  it('can see the factory at all (the floor)', () => {
    // A path that resolved to nothing would make every assertion below vacuous. `readApi` throws
    // when the file is gone; this is the other half — a file that is there but hollow.
    expect(source().length).toBeGreaterThan(5_000)
  })

  it('⚠ NAMES THE SAME STAGES, IN THE SAME ORDER', () => {
    expect(pythonTuple(source(), 'STAGES')).toEqual([...STAGES])
  })

  it('agrees about which stages have two roads to QC', () => {
    // `verdict_recorded` and `awaiting_qc`, and nothing else. A third would mean the funnel grew
    // a decision point the fixture cannot describe.
    expect(pythonSet(source(), 'OUTCOME_STAGES').sort())
      .toEqual([...OUTCOME_STAGES].sort())
  })

  it('agrees where each terminal branch leaves the main line', () => {
    // `rejected` comes off the decline road at AWAITING QC; `expired` never got past
    // `shortlisted`. Getting this wrong is how a rejected fixture acquires `recommended_at`.
    const src = source()
    const at = src.indexOf('\nBRANCHES = {')
    expect(at).toBeGreaterThan(-1)
    const body = src.slice(src.indexOf('{', at), src.indexOf('}', at))
    const pairs: Record<string, string> = {}
    for (const m of body.matchAll(/'([a-z_]+)'\s*:\s*'([a-z_]+)'/g)) pairs[m[1]] = m[2]
    expect(pairs).toEqual(BRANCHES)
  })
})

describe('the fixture serves officer_requests by the server\'s rule (TD-415)', () => {
  const querying = () => readApi('apps/scholarship/services/querying.py')

  it('lists the same query stages and locked stages as services/querying.py', () => {
    expect(pySeq(querying(), 'OFFICER_QUERY_STATUSES')).toEqual([...OFFICER_QUERY_STATUSES])
    expect(pySeq(querying(), 'QUERYING_LOCKED_STATUSES')).toEqual([...QUERYING_LOCKED_STATUSES])
  })

  it('serves open only where the server lets an officer ask, documents_step before Documents, else closed', () => {
    const served = (stage: (typeof STAGES)[number]) => buildApplicationDetail(
      stage, ['verdict_recorded', 'awaiting_qc'].includes(stage) ? { outcome: 'recommend' } : {}).officer_requests
    expect(served('shortlisted')).toBe('documents_step')
    expect(served('profile_complete')).toBe('open')
    expect(served('interviewing')).toBe('open')
    expect(served('awaiting_qc')).toBe('closed')
    expect(served('expired')).toBe('closed')
  })
})
