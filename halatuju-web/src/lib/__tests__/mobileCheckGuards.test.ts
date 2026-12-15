/**
 * TD-450 part b: the pure checks behind `npm run mobile-check` that decide whether a cell landed on the
 * page it asked for, and whether the baseline still matches the targets. No browser needed.
 */
import { currentCellKeys, landedProblem, selectTargets, staleBaselineKeys, type Target } from '../../../mobile-check/targets'

const target = { url: 'http://localhost:3100/login?next=/x', finalPath: '/' }

describe('landedProblem', () => {
  it('accepts the page the target ends on, whatever the query or hash', () => {
    expect(landedProblem('http://localhost:3100/?a=1#top', target)).toBeNull()
  })

  it('refuses a redirect to a login or error page', () => {
    expect(landedProblem('http://localhost:3100/login', target)).toMatch(/landed on \/login/)
    expect(landedProblem('http://localhost:3100/404', target)).toMatch(/landed on \/404/)
  })

  it('refuses a bounce to another host, even on the right path', () => {
    expect(landedProblem('https://example.invalid/', target)).toMatch(/landed on https:\/\/example\.invalid\//)
  })

  it('refuses an address it cannot read', () => {
    expect(landedProblem('not a url', target)).toMatch(/could not be read/)
  })
})

describe('staleBaselineKeys', () => {
  const targets = [{ id: '/' }, { id: 'sandbox:one' }]
  const keys = currentCellKeys(targets)

  it('builds a key for every width and language of every target', () => {
    expect(keys).toHaveLength(2 * 2 * 3)
    expect(keys).toContain('/ @360 en')
  })

  it('finds a cell whose target was removed or renamed', () => {
    expect(staleBaselineKeys([...keys, '/old @360 en', '/ @375 en'], targets, true)).toEqual(['/ @375 en', '/old @360 en'])
  })

  it('finds nothing when every cell has its target', () => {
    expect(staleBaselineKeys(keys, targets, true)).toEqual([])
  })

  it('leaves sandbox cells alone when the sandbox is off (a live-site run has no sandbox targets)', () => {
    expect(staleBaselineKeys(['sandbox:gone @360 en', '/old @360 en'], [{ id: '/' }], false)).toEqual(['/old @360 en'])
    expect(staleBaselineKeys(['sandbox:gone @360 en'], [{ id: '/' }], true)).toEqual(['sandbox:gone @360 en'])
  })
})

describe('selectTargets (MOBILE_ONLY)', () => {
  const t = (id: string, finalPath: string, kind: Target['kind'] = 'public'): Target => ({ id, url: `http://x${finalPath}`, kind, finalPath })
  const all = [t('/', '/'), t('/about', '/about'), t('/contact', '/contact'), t('sandbox:one', '/sandbox/one', 'sandbox')]

  it('returns every target, in order, when unset or blank', () => {
    expect(selectTargets(all, undefined)).toBe(all)
    expect(selectTargets(all, '')).toBe(all)
    expect(selectTargets(all, ' , ')).toBe(all)
  })

  it('returns only the named targets, by id or by path, in the usual order', () => {
    expect(selectTargets(all, '/contact, /about').map((x) => x.id)).toEqual(['/about', '/contact'])
    expect(selectTargets(all, 'sandbox:one').map((x) => x.id)).toEqual(['sandbox:one'])
  })

  it('fails loudly on an unknown entry, naming it', () => {
    expect(() => selectTargets(all, '/about,/nope')).toThrow(/MOBILE_ONLY names no target for: \/nope/)
  })
})
