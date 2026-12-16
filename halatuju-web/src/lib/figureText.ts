/** A stored figure as trimmed text: strings are trimmed, a finite non-zero number becomes its text,
 *  anything else (null, 0, NaN, boolean, object) becomes ''. A figure saved as a number must not
 *  crash the shared chip code (TD-1083). */
export function figureText(v: unknown): string {
  if (typeof v === 'string') return v.trim()
  if (typeof v === 'number' && Number.isFinite(v) && v !== 0) return String(v)
  return ''
}
