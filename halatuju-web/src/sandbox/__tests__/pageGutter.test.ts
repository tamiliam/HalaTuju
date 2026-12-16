import { readFileSync, readdirSync } from 'fs'
import { join } from 'path'
import { PAGE_SURFACE_SLUGS, mainClassFor, MAIN_CLASS_COMPONENT, MAIN_CLASS_PAGE } from '@/sandbox/pageSurfaces'

describe('sandbox page gutter (TD-466 part 2)', () => {
  it('pins the classes', () => {
    expect(MAIN_CLASS_COMPONENT).toBe('mx-auto max-w-6xl px-4 py-6')
    expect(MAIN_CLASS_PAGE).toBe('py-6')
    expect(MAIN_CLASS_PAGE).not.toMatch(/px-/)
  })
  it('mounts a page without side padding and a component with it', () => {
    expect(mainClassFor('quiz')).toBe(MAIN_CLASS_PAGE)
    expect(mainClassFor('documents')).toBe(MAIN_CLASS_COMPONENT)
    expect(mainClassFor(undefined)).toBe(MAIN_CLASS_COMPONENT)
  })
  it('names only surfaces that exist', () => {
    // surfaces.tsx cannot load under jest (react-markdown is ESM), so read the slugs from source.
    const dir = join(__dirname, '..')
    const slugs = new Set<string>()
    for (const f of readdirSync(dir).filter((n) => /surfaces?\.tsx$/i.test(n))) {
      for (const m of readFileSync(join(dir, f), 'utf8').matchAll(/slug:\s*'([^']+)'/g)) slugs.add(m[1])
    }
    expect(slugs.size).toBeGreaterThan(50)
    const missing = [...PAGE_SURFACE_SLUGS].filter((s) => !slugs.has(s))
    expect(missing).toEqual([])
  })
  it('the layout uses the helper', () => {
    const src = readFileSync(join(__dirname, '..', '..', 'app', 'sandbox', 'layout.sandbox.tsx'), 'utf8')
    expect(src).toContain('mainClassFor(')
    expect(src).not.toContain('<main className="mx-auto max-w-6xl px-4 py-6">')
  })
})
