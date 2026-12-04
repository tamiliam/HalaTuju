'use client'

/**
 * The "Re-verify IC" card (TD-378), fetched as its own chunk only for a case that needs it.
 *
 * WHY (income-train merge seam, 2026-12-02): `/admin/scholarship/[id]` read 250.152 kB first-load
 * against a 250 kB ceiling. The card draws nothing unless the case is at AWAITING QC on a ruled intake
 * with an unlocked IC and the viewer holds QC, yet it rode in every visit. The budget is never raised;
 * the weight is paid for here. `needsIcReverify` lives in this wrapper so the cockpit can test the
 * condition without loading the card; the card imports it from here and keeps its own early return,
 * so the two conditions are the same function.
 *
 * The import is owned by `lazySource` (a failed chunk says so in place; `next/dynamic` would throw),
 * with a LITERAL specifier so the bundler emits a real chunk.
 */
import { lazySource } from '@/components/source/LazySource'
import type { AdminScholarshipDetail } from '@/lib/admin-api'

/** Shown only at AWAITING QC, to a QC holder, on a ruled intake whose IC is not locked. */
export function needsIcReverify(app: AdminScholarshipDetail, canQc: boolean): boolean {
  return app.status === 'interviewed' && canQc && app.birth_state?.meets_rule != null && !app.nric_verified
}

export const LazyReverifyIcCard = lazySource(
  () => import('./ReverifyIcCard').then((m) => m.ReverifyIcCard),
)
