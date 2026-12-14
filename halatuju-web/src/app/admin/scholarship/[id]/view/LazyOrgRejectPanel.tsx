'use client'

/**
 * The org-admin reject panel, fetched as its own chunk only for a case that can show it
 * (first-load trim, 14 Dec). It draws nothing unless the viewer may org-reject a shortlisted case,
 * or the case is rejected with a recorded reason; every other visit paid for it. The budget is
 * never raised; the weight is paid for here.
 *
 * Mounted under the panel's own two outer conditions (`orgRejectShows`); keep them identical.
 * The wizard state (`rejectStep`, `rejectComments`) lives in `view.tsx`, so the panel can mount,
 * unmount or load late without losing typed text.
 */
import { lazySource } from '@/components/source/LazySource'
import { canOrgReject } from '@/lib/officerCockpit'
import type { AdminScholarshipDetail } from '@/lib/admin-api'

import type { AdminRole } from './shared'

export const LazyOrgRejectPanel = lazySource(
  () => import('./OrgRejectPanel').then((m) => m.OrgRejectPanel),
)

export function orgRejectShows(app: AdminScholarshipDetail, role: AdminRole): boolean {
  return canOrgReject({ status: app.status, pageKeys: role?.page_keys })
    || (app.status === 'rejected' && !!app.rejection_comments)
}
