/**
 * S6e part 1c-web (2026-12-12) — THE ONLY CELLS 1c-web MOVES in the console access matrices
 * (`teamTablesMatrix`, `teamTablesT5cDoors`, `navkeysPresetPin`). Their BEFORE fixtures stay exactly as they were
 * made; this states the move instead (the S1 / M2a precedent, `test/s1Moves.ts`, `test/m2aMoves.ts`).
 *
 * My students is gone: its row (`myStudents`, the mentor's own `mentoring` group) leaves every menu, and its
 * address (`/admin/my-students`) is no longer a menu address at all (a permanent redirect to Scholars in
 * `next.config.js`), so its cell goes. A mentor reads its scholars in Scholars, whose row and gate did not move.
 * Nothing else moves.
 */
const S6E_GONE_ROW = 'myStudents:'
const S6E_GONE_HREF = '/admin/my-students'
const MENUS = ['menu', 'menuNoGift', 'menuNothingProbed'] as const

/** The cells after 1c-web, from the cells the shape would have without it. */
export function s6eMoves(cells: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = { ...cells }
  for (const m of MENUS) {
    if (Array.isArray(cells[m])) out[m] = (cells[m] as string[]).filter((id) => !id.startsWith(S6E_GONE_ROW))
  }
  delete out[`open ${S6E_GONE_HREF}`]
  return out
}
