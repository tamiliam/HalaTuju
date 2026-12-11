'use client'

/**
 * The post-award panels, fetched as its own chunk only for a case that can draw any of them
 * (first-load budget, 4 Dec 2026). `/admin/scholarship/[id]` sat at 250.09 kB against the 250 kB
 * ceiling; the panels (bursary agreement, tranche ledger, scholar-file link, close, ~27 kB of source)
 * rode in every visit, yet a case that is not funded, has no file and cannot be closed draws nothing.
 * The budget is never raised; the weight is paid for here.
 *
 * The cockpit mounts this wrapper under `postAwardShows`, which is deliberately WIDER than the
 * panels' own conditions (it never hides a block that would draw); each block keeps its own check
 * inside `PostAwardPanels`. Keep it wider: add a status or flag here when a block gains one.
 * `quiet`: the chunk's short wait draws no "Loading..." line.
 *
 * The import is owned by `lazySource` (a failed chunk says so in place), with a LITERAL specifier so
 * the bundler emits a real chunk.
 */
import { lazySource } from '@/components/source/LazySource'
import { closeOffer } from '@/lib/closeOffer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'

export const LazyPostAwardPanels = lazySource(
  () => import('./PostAwardPanels').then((m) => m.PostAwardPanels),
  { quiet: true },
)

/** Could any post-award block draw for this case? Wider than the blocks' own conditions on purpose. */
export function postAwardShows(app: AdminScholarshipDetail, canClosePreAward: boolean): boolean {
  return !!app.has_file
    || !!app.maintenance_controls?.can_set_substate
    || (['awarded', 'active', 'maintenance', 'closed'] as string[]).includes(app.status)
    || closeOffer(app.status, canClosePreAward).show
}
