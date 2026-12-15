/**
 * The render condition of the "Re-verify IC" card (TD-378), in a file of its own (TD-882): the cockpit
 * (`view.tsx`) tests it without loading the card, and both the lazy wrapper and the card import it from
 * here, so the two conditions are the same function and neither imports the other.
 */
import type { AdminScholarshipDetail } from '@/lib/admin-api'

/** Shown only at AWAITING QC, to a QC holder, on a ruled intake whose IC is not locked. */
export function needsIcReverify(app: AdminScholarshipDetail, canQc: boolean): boolean {
  return app.status === 'interviewed' && canQc && app.birth_state?.meets_rule != null && !app.nric_verified
}
