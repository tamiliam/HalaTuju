/**
 * The QC door's refusal words, apart from `QcPanel` so the verdict hook can name them without
 * pulling the whole panel into the first load (chip S3 bundle trim).
 */
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import type { T } from './shared'

/** TD-483: the cockpit's words for a QC-door refusal code (`qc_separation.MESSAGES`), or null for a
 * code it does not know (the caller then shows the server's English sentence). */
export function qcRefusalText(code: string | null | undefined, t: T): string | null {
  const known = ['self_qc_forbidden', 'self_verdict_qc_forbidden', 'self_assigned_qc_forbidden',
    'self_interview_qc_forbidden', 'self_review_qc_forbidden',
    'profile_pending',   // A2.1: the final profile is still being written
    'profile_failed']    // A2.1: the final profile could not be written (reopen for the reviewer)
  return code && known.includes(code) ? t(`admin.scholarship.qcDecision.refusal.${code}`) : null
}

/** TD-483: why the QC door would refuse this viewer, or null. Served, never derived (S1, TD-664 b):
 * the server's `qc_refusal` is the same separation rule the door asks, and every reply that carries
 * the case carries it (`_detail_payload`). */
export function qcRefusalFor(app: AdminScholarshipDetail): string | null {
  return app.qc_refusal || null
}
