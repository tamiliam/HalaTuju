'use client'

/**
 * The Quality Control panel, fetched as its own chunk only for a case that can show it
 * (chip S3 first-load trim, 2026-11-29). Most visits never reach QC, yet the panel and the
 * facts-in-doubt boxes rode in every one. The budget is never raised; the weight is paid for here.
 *
 * Mounted under the panel's own outer condition: the case is `interviewed` and the viewer may QC.
 * Keep that identical (`qcShows`). The panel keeps its refusal note and form logic inside.
 */
import { lazySource } from '@/components/source/LazySource'
import type { AdminScholarshipDetail } from '@/lib/admin-api'

export const LazyQcPanel = lazySource(
  () => import('./QcPanel').then((m) => m.QcPanel),
)

export function qcShows(app: AdminScholarshipDetail, canQc: boolean): boolean {
  return app.status === 'interviewed' && canQc
}
