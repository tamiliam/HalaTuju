/**
 * THE ONE SHOW RULE of the withdraw-award card (TD-686). The cockpit mounts the lazy wrapper only when
 * this says yes, and the card's own early return asks the same function, so the two can never drift
 * apart and hide a card about award money. It lives in its own light module: the card cannot import it
 * from the lazy wrapper (the wrapper imports the card), and the cockpit must not import the card.
 *
 * A case shows the card when its `withdrawal_request` carries an outcome `status`, or a `your_step`
 * for this user (the entry case the server sends for a fresh award is `status` null, `your_step`
 * 'request').
 */
import type { AdminScholarshipDetail } from '@/lib/admin-api'

export function withdrawCardShows(app: Pick<AdminScholarshipDetail, 'withdrawal_request'>): boolean {
  const wr = app.withdrawal_request
  return !!wr && (!!wr.status || !!wr.your_step)
}
