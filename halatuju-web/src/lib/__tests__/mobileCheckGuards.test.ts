/**
 * TD-450 part b: the pure checks behind `npm run mobile-check` that decide whether a cell landed on the
 * page it asked for, and whether the baseline still matches the targets. No browser needed.
 */
import * as fs from 'fs'
import * as path from 'path'
import { LIVE_API, liveApi, currentCellKeys, errorShellProblem, landedProblem, selectTargets, staleBaselineKeys, warmLine, type Target } from '../../../mobile-check/targets'
import { DEV_ENV_FILES, dummySupabaseEnv } from '../../../mobile-check/supabaseEnv'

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

describe('dummySupabaseEnv (TD-450 batch 18)', () => {
  it('lists exactly the four env files Next loads, in its load order', () => {
    expect([...DEV_ENV_FILES]).toEqual(['.env.development.local', '.env.local', '.env.development', '.env'])
  })

  it('sets both dummies when no dev env file exists and the vars are unset', () => {
    expect(dummySupabaseEnv({}, false)).toEqual({
      NEXT_PUBLIC_SUPABASE_URL: 'http://localhost:54321',
      NEXT_PUBLIC_SUPABASE_ANON_KEY: 'mobile-check-dummy',
    })
  })

  it('treats an empty value as unset', () => {
    expect(Object.keys(dummySupabaseEnv({ NEXT_PUBLIC_SUPABASE_URL: '' }, false)).sort())
      .toEqual(['NEXT_PUBLIC_SUPABASE_ANON_KEY', 'NEXT_PUBLIC_SUPABASE_URL'])
  })

  it('sets nothing when any dev env file exists (.env.local, .env.development.local, .env.development or .env)', () => {
    expect(dummySupabaseEnv({}, true)).toEqual({})
  })

  it('never overrides a value already in the environment', () => {
    expect(dummySupabaseEnv({ NEXT_PUBLIC_SUPABASE_URL: 'https://real.invalid' }, false))
      .toEqual({ NEXT_PUBLIC_SUPABASE_ANON_KEY: 'mobile-check-dummy' })
    expect(dummySupabaseEnv({ NEXT_PUBLIC_SUPABASE_URL: 'a', NEXT_PUBLIC_SUPABASE_ANON_KEY: 'b' }, false)).toEqual({})
  })
})

describe('errorShellProblem (TD-450 batch 18)', () => {
  it('accepts a normal page', () => {
    expect(errorShellProblem('', 'http://localhost:3100/about')).toBeNull()
    expect(errorShellProblem(null, 'http://localhost:3100/about')).toBeNull()
    expect(errorShellProblem(undefined, 'http://localhost:3100/about')).toBeNull()
  })

  it('refuses the Next error shell and names the page errors', () => {
    const msg = errorShellProblem('__next_error__', 'http://localhost:3100/about', ['Supabase credentials not configured'])
    expect(msg).toMatch(/error shell/)
    expect(msg).toMatch(/http:\/\/localhost:3100\/about/)
    expect(msg).toMatch(/Supabase credentials not configured/)
  })

  it('says so when no page error was captured', () => {
    expect(errorShellProblem('__next_error__', 'http://localhost:3100/about')).toMatch(/No page error was captured/)
  })
})

describe('warmLine', () => {
  it('names the language, the position, the path and the seconds', () => {
    expect(warmLine('ms', 7, 38, '/about', 12_400)).toBe('warm ms 7/38 /about 12 s')
  })

  it('rounds to whole seconds', () => {
    expect(warmLine('en', 1, 2, '/', 499)).toBe('warm en 1/2 / 0 s')
    expect(warmLine('ta', 2, 2, '/x', 1_500)).toBe('warm ta 2/2 /x 2 s')
  })
})

describe('mobile-check reads no env file (TD-NEW-mobile-check-envfileapi-reads-env)', () => {
  const src = fs.readFileSync(path.join(__dirname, '../../../mobile-check/targets.ts'), 'utf8')
  // Drop comments, so the explanation above may name the files; only code is judged.
  const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')

  it('holds no env file name in its code', () => {
    expect(code).not.toMatch(/['"`/]\.env[\w.]*/)
    expect(code).not.toMatch(/envFileApi/)
  })

  it('the live API constant equals the Dockerfile ARG default, and liveApi() returns it', () => {
    const docker = fs.readFileSync(path.join(__dirname, '../../../Dockerfile'), 'utf8').match(/^ARG API_URL=(\S+)$/m)
    expect(docker?.[1]).toBe(LIVE_API)
    expect(liveApi()).toBe(LIVE_API)
  })
})
