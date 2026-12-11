/**
 * Data Safety S2 (F16, owner D2): send only what this edit changed, and name every field the student
 * emptied on purpose. ONE home for the rule, used by /profile (`app/profile/profilePayload.ts`) and the
 * scholarship story page (`lib/scholarshipDetails.ts`). The server keeps a saved answer against any
 * blank that is not named in `clear_fields`, and clears only optional fields even when named.
 */

const same = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null)

/** The server's `blank_guard.is_empty`: null, a blank string, an empty list, or an object with no
 * value that is not blank (`{}` or `{course_name: ''}`; review round 2). 0 and false are answers. */
export function isBlank(v: unknown): boolean {
  if (v == null) return true
  if (typeof v === 'string') return v.trim() === ''
  if (Array.isArray(v)) return v.length === 0
  return typeof v === 'object' && Object.values(v as object).every(isBlank)
}

/** Only the keys this edit changed (a key in one of `groups` brings its whole group), plus
 * `clear_fields` naming every sent key the student took from an answer to blank. */
export function changedPayload(
  full: Record<string, unknown>, base: Record<string, unknown>, groups: readonly (readonly string[])[] = [],
): Record<string, unknown> {
  const differs = (k: string) => (k in full || k in base) && !same(full[k], base[k])
  const out: Record<string, unknown> = {}
  const clear: string[] = []
  for (const [k, value] of Object.entries(full)) {
    const group = groups.find((g) => g.includes(k))
    if (!(group ? group.some(differs) : differs(k))) continue
    out[k] = value
    if (isBlank(value) && !isBlank(base[k])) clear.push(k)
  }
  if (clear.length) out.clear_fields = clear
  return out
}
