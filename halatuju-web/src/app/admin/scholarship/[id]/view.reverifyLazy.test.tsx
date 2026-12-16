/**
 * @jest-environment jsdom
 *
 * Income-train merge seam (2026-12-02): the Re-verify IC card (TD-378) loads as its own chunk, and only
 * for a case that needs it (`needsIcReverify`, the card's own render condition). Jest cannot measure
 * kilobytes (`npm run bundle-budget` does), so the import line is pinned too.
 */
import { readWeb } from '@/test/sourceGuard'

describe('the saving is the import line', () => {
  it('the view imports the lazy wrapper and never the card', () => {
    const view = readWeb('src/app/admin/scholarship/[id]/view.tsx', 'the cockpit view whose first-load budget this pays for')
    expect(view).toContain("from './view/LazyReverifyIcCard'")
    expect(view).not.toMatch(/from\s+'\.\/view\/ReverifyIcCard'/)
    expect(view).toContain('needsIcReverify(app, canQc && canWrite) && (')
  })

  it('the wrapper owns a LITERAL import() of the card and never a static one', () => {
    const lazy = readWeb('src/app/admin/scholarship/[id]/view/LazyReverifyIcCard.tsx', 'the lazy boundary itself')
    expect(lazy).toMatch(/import\('\.\/ReverifyIcCard'\)/)
    expect(lazy).not.toMatch(/^import (?!type)[^\n]*'\.\/ReverifyIcCard'/m)
  })

  it('the card keeps its early return on the same condition the cockpit mounts it under', () => {
    const card = readWeb('src/app/admin/scholarship/[id]/view/ReverifyIcCard.tsx', 'the card itself')
    expect(card).toContain("import { needsIcReverify } from './needsIcReverify'")
    expect(card).toContain('if (!needsIcReverify(app, canQc && canWrite)) return null')
  })

  it('TD-882: no import loop: the card never imports the wrapper, and the condition file imports neither', () => {
    const card = readWeb('src/app/admin/scholarship/[id]/view/ReverifyIcCard.tsx', 'the card itself')
    const lazy = readWeb('src/app/admin/scholarship/[id]/view/LazyReverifyIcCard.tsx', 'the lazy boundary itself')
    const cond = readWeb('src/app/admin/scholarship/[id]/view/needsIcReverify.ts', 'the render condition, shared by the cockpit and the card')
    expect(card).not.toMatch(/from\s+'\.\/LazyReverifyIcCard'/)
    expect(cond).not.toMatch(/from\s+'\.\/(Lazy)?ReverifyIcCard'/)
    expect(cond).toContain('export function needsIcReverify(')
    expect(lazy).not.toContain('function needsIcReverify')
  })
})
