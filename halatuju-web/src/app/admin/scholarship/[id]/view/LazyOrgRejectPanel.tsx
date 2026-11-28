'use client'

/**
 * The org-admin reject panel and the record of a decline, fetched as their own chunk only for a case
 * that can draw them.
 *
 * WHY (chip Sprint 3, 2026-11-29): the income checks added about 1.4 kB to `/admin/scholarship/[id]`
 * after its own lazy panel, which put it over its 250 kB ceiling. The budget is never raised; the weight
 * is paid for here. The panel draws nothing unless the viewer may org-reject at this status, or the case
 * was rejected with a reason, yet its ~4 kB rode in every visit.
 *
 * `orgRejectShows` is the SAME condition as the panel's two blocks (`OrgRejectPanel.tsx`): keep them
 * identical. The cockpit mounts the wrapper only when it is true, so it never hides a block that would
 * draw. The import is owned by `lazySource`, with a LITERAL specifier.
 */
import { canOrgReject } from '@/lib/officerCockpit'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { lazySource } from '@/components/source/LazySource'

import type { AdminRole } from './shared'

export const LazyOrgRejectPanel = lazySource(
  () => import('./OrgRejectPanel').then((m) => m.OrgRejectPanel),
)

/** True when `OrgRejectPanel` would draw something: the reject wizard, or the record of a decline. */
export function orgRejectShows(app: AdminScholarshipDetail, role: AdminRole): boolean {
  return canOrgReject({ status: app.status, pageKeys: role?.page_keys })
    || (app.status === 'rejected' && !!app.rejection_comments)
}
