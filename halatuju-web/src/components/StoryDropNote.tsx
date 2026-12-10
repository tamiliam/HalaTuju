'use client'

/**
 * Family list P4: the one plain grey line under "Saved" on the "Your story" tab, shown once, right
 * after the Save that took someone with papers off the earner list (`droppedBySave` in
 * `lib/familyRoster.ts` works out who). ONE note names everyone. Not an alarm: no box, no colour.
 * Documents shows no such note; its (i) tip says the same thing in general words.
 */
import { storyRoleKey } from '@/lib/familyRoster'

const N = 'scholarship.nextSteps.story.dropNote'

type T = (key: string, params?: Record<string, string>) => string

/** The note's words for these people, or '' when there is nobody. Exported for tests. */
export function dropNoteText(people: { role: string; name: string }[], t: T): string {
  if (!people.length) return ''
  const role = (p: { role: string }) => t(storyRoleKey(p.role)).toLowerCase()
  if (people.length === 1) {
    const p = people[0]
    const name = (p.name || '').trim()
    return name ? t(`${N}.one`, { role: role(p), name }) : t(`${N}.noName`, { role: role(p) })
  }
  const pairs = people.map((p) => {
    const name = (p.name || '').trim()
    return name ? t(`${N}.pair`, { role: role(p), name }) : t(`${N}.pairNoName`, { role: role(p) })
  })
  const names = `${pairs.slice(0, -1).join(', ')} ${t(`${N}.and`)} ${pairs[pairs.length - 1]}`
  return t(`${N}.many`, { names })
}

export default function StoryDropNote({ people, t }: { people: { role: string; name: string }[]; t: T }) {
  const text = dropNoteText(people, t)
  if (!text) return null
  return <p role="status" className="mt-1.5 text-sm text-ground-600">{text}</p>
}
