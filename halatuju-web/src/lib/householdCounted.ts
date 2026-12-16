/**
 * TD-1054: the "Who we counted" line under a household-size ask. The server sends `counted` (who, n) only on
 * a household_size_confirm ask (whose list matches the number shown) or a household_roster_undercount ask ("Who else lives in your household?"); anywhere else it is null and we show
 * nothing. We never work the list out here: we only word what the server sent.
 */
export type HouseholdCounted = { who: string; n: number }[] | null | undefined
type Tr = (key: string, params?: Record<string, string>) => string

const KNOWN = ['you', 'father', 'mother', 'brother', 'sister', 'guardian', 'other', 'siblings'] as const

/** `staff` words the line about the student ("The student, Their father"); the default speaks to the student. */
export function householdCountedLine(counted: HouseholdCounted, t: Tr, audience: 'student' | 'staff' = 'student'): string {
  if (!Array.isArray(counted) || counted.length === 0) return ''
  const base = audience === 'staff' ? 'scholarship.actionCentre.householdCountedStaff' : 'scholarship.actionCentre.householdCounted'
  const parts: string[] = []
  for (const row of counted) {
    const who = row && typeof row.who === 'string' ? row.who : ''
    const n = Number(row?.n)
    if (!(KNOWN as readonly string[]).includes(who) || !Number.isFinite(n) || n < 1) continue   // unknown: skip, never crash
    const many = n > 1 && who !== 'siblings' ? t(`${base}.whoMany.${who}`) : ''   // plural where one exists; else the singular
    const label = many && !many.startsWith(base) ? many : t(`${base}.who.${who}`)
    if (!label || label.startsWith(base)) continue   // a missing key echoes its path
    parts.push(n > 1 || who === 'siblings' ? `${label} (${n})` : label)
  }
  return parts.length ? t(`${base}.line`, { list: parts.join(', ') }) : ''
}
