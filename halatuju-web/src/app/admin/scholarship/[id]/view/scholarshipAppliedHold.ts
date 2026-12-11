/**
 * The "Scholarship(s) applied for/awarded" line of the Support Required card: what the student ticked
 * and typed under "other scholarships" in the application. Display only, plain text.
 *
 * Ticked keys are shown by the apply form's own words (`scholarship.apply.scholarship.<key>`); a key
 * with no words shows as the raw key (`t` echoes an unknown key, so `tOr` swaps it back). The
 * student's note follows after " · ", or stands alone when nothing was ticked. Nothing at all gives
 * `null`, so the Field shows its own dash.
 */
import { tOr } from '@/lib/i18n'

type Say = (key: string, params?: Record<string, string>) => string

export function scholarshipAppliedHold(
  keys: readonly string[] | null | undefined,
  text: string | null | undefined,
  t: Say,
): string | null {
  const names = (keys ?? []).filter((k) => !!k).map((k) => tOr(t, `scholarship.apply.scholarship.${k}`, k))
  const note = (text ?? '').trim()
  const ticked = names.join(', ')
  if (ticked && note) return `${ticked} · ${note}`
  return ticked || note || null
}
