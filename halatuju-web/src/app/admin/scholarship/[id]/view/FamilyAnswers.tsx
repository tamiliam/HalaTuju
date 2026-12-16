'use client'

/**
 * THE STUDENT'S "ABOUT YOUR FAMILY" ANSWERS, read-only, inside the Family & finances card
 * (request #45, 2026-10-25).
 *
 * The student fills these after shortlisting — father / mother / other members and their
 * occupations, who earns, a declared monthly wage, and why and since when a member is not
 * working — and the cockpit used to show none of it: only the parent CONTACT box, which officers
 * then read as "the family". This lists what the student said, in the student form's own words
 * (`scholarship.nextSteps.story.cardA.*`), with no ticks: these are claims, not checked facts.
 * On an old case (`family_old_words`, owner ruling S4 = A) the three re-worded jobs read in the
 * old words (`cardA.profOld.*`), as on live.
 *
 * ⚠ NO NEW AUDIENCE. It sits in the same card as the household income and is gated exactly as
 * that is: by the page gate. The payload is role-invariant by owner decision
 * (`test_admin_detail_payload.py`), so nothing here is shown to anyone who could not already read
 * the income beside it.
 */
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import type { T } from './shared'

const CA = 'scholarship.nextSteps.story.cardA'
const FA = 'admin.scholarship.familyAnswers'
const OTHER_ROLES = new Set(['brother', 'sister', 'guardian'])
/** The job codes whose words changed at the job-list split (`cardA.profOld` holds the old words). */
const OLD_WORD_CODES = new Set(['retired', 'unemployed', 'unable'])

type Member = { key: string; role: string; name?: string; occupation?: string; occupationOther?: string }

/** The members the student listed, in the form's order. Empty = the section is not filled in. */
export function familyMembers(app: AdminScholarshipDetail): Member[] {
  const out: Member[] = []
  for (const who of ['father', 'mother'] as const) {
    const name = (app[`${who}_name`] || '').trim()
    const occupation = app[`${who}_occupation`] || ''
    if (name || occupation) {
      out.push({ key: who, role: who, name, occupation, occupationOther: app[`${who}_occupation_other`] || '' })
    }
  }
  ;(Array.isArray(app.other_family_members) ? app.other_family_members : []).forEach((m, i) => {
    if (!m || !OTHER_ROLES.has(m.role || '')) return
    out.push({ key: `other-${i}`, role: m.role!, name: (m.name || '').trim(), occupation: m.occupation || '', occupationOther: m.occupation_other || '' })
  })
  return out
}

/** Who the income wizard names as earning: the STR route's one earner, or the salary route's
 *  working members. `null` when the student has not answered it yet. An empty list = the student
 *  answered and nobody earns: the only case that shows the "Household earners" line (TD-962). */
export function householdEarners(app: AdminScholarshipDetail): string[] | null {
  if (app.income_route === 'str') return app.income_earner ? [app.income_earner] : []
  if (app.income_route === 'salary') return Array.isArray(app.income_working_members) ? app.income_working_members : []
  return null
}

const sameName = (a?: string, b?: string) => (a || '').trim().toLowerCase() === (b || '').trim().toLowerCase()

/** TD-939: the keys of the listed members who earn. On the salary route with a served
 *  `household_earners` the earner is matched by role AND name, each served earner used once, so
 *  two brothers with one working get one chip (the name match comes first; an earner with no
 *  name match takes the first unmarked member of the same role). Otherwise (STR route, an older
 *  api) the role alone decides, as before. */
export function earningKeys(app: AdminScholarshipDetail, members: Member[], earners: string[] | null): Set<string> {
  const keys = new Set<string>()
  const served = app.income_route === 'salary' && Array.isArray(app.household_earners) ? app.household_earners : null
  if (!served) {
    members.forEach((m) => { if (earners?.includes(m.role)) keys.add(m.key) })
    return keys
  }
  const left = served.filter((e) => e && typeof e.role === 'string')
  const take = (m: Member, match: (e: { role: string; name?: string }) => boolean) => {
    const i = left.findIndex(match)
    if (i >= 0) { left.splice(i, 1); keys.add(m.key) }
  }
  members.forEach((m) => { if (m.name) take(m, (e) => e.role === m.role && sameName(e.name, m.name)) })
  // An earner with no name goes to an unnamed member of the role first, then to the first unmarked one.
  const unmarked = (named: boolean) => (m: Member) => !keys.has(m.key) && (named || !m.name)
  for (const pass of [false, true]) {
    members.filter(unmarked(pass)).forEach((m) => take(m, (e) => e.role === m.role))
  }
  return keys
}

/** 'YYYY-MM' → 'MM/YYYY' (language-neutral); anything else is shown as typed. */
const monthYear = (s: string) => (/^\d{4}-\d{2}$/.test(s) ? `${s.slice(5)}/${s.slice(0, 4)}` : s)

export function FamilyAnswers({ app, t }: { app: AdminScholarshipDetail; t: T }) {
  const members = familyMembers(app)
  const earners = householdEarners(app)
  const earning = earningKeys(app, members, earners)
  // Family list P5: no tick warnings any more (the list of who works is worked out from "Your story",
  // so there is nothing to disagree with).
  const declared = app.income_declared || {}
  const nonEarning = app.income_nonearning || {}
  const roleLabel = (role: string) => t(OTHER_ROLES.has(role) ? `${CA}.role.${role}` : `${CA}.${role}`)
  // Owner ruling S4 = A: a case first submitted before the job-list split shows the OLD job words
  // for the three codes that kept their code but changed their words, so it reads as on live.
  const oldWords = app.family_old_words === true
  const occupationLabel = (m: Member) => {
    if (!m.occupation) return null
    if (m.occupation === 'other' && m.occupationOther?.trim()) return m.occupationOther.trim()
    if (oldWords && OLD_WORD_CODES.has(m.occupation)) return t(`${CA}.profOld.${m.occupation}`)
    return t(`${CA}.prof.${m.occupation}`)
  }

  return (
    <div className="mt-4 border-t border-ground-100 pt-3" data-testid="family-answers">
      <p className="mb-2 text-xs text-ground-400 uppercase tracking-wider">{t(`${FA}.title`)}</p>
      {members.length === 0 ? (
        <p className="text-sm text-ground-400">{t(`${FA}.notFilled`)}</p>
      ) : (
        <ul className="space-y-2">
          {members.map((m) => {
            const earns = earning.has(m.key)
            const amount = declared[m.role]
            const gone = nonEarning[m.role]
            return (
              <li key={m.key} className="text-sm text-ground-800">
                <span className="font-medium">{roleLabel(m.role)}</span>
                {m.name && <span> · {m.name}</span>}
                {occupationLabel(m) && <span className="text-ground-500"> · {occupationLabel(m)}</span>}
                {earns && <span className="ml-1.5 rounded bg-positive-50 px-1.5 py-0.5 text-xs text-positive-700">{t(`${FA}.earns`)}</span>}
                {typeof amount === 'number' && amount > 0 && (
                  <p className="text-xs text-ground-500">{t(`${FA}.declared`, { amount: Number(amount).toLocaleString('en-US') })}</p>
                )}
                {gone && (gone.since || gone.reason) && (
                  <p className="text-xs text-ground-500">
                    {gone.since && t(`${FA}.notWorkingSince`, { since: monthYear(gone.since) })}
                    {gone.since && gone.reason && ' · '}
                    {gone.reason && t(`${FA}.reason`, { reason: gone.reason })}
                  </p>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {/* TD-962: this line shows ONLY when the student answered and nobody earns. When somebody
          earns, the "Earns" tags above say who. An earner who is not in the family list above is
          not named on this card ([B] owner question 2, still open). */}
      {earners && earners.length === 0 && (
        <p className="mt-2 text-sm text-ground-800" data-testid="no-earner-line">
          <span className="text-xs text-ground-400 uppercase tracking-wider">{t(`${FA}.earners`)}: </span>
          {t(`${FA}.noEarner`)}
        </p>
      )}
    </div>
  )
}
