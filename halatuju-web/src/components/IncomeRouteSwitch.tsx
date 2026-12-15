'use client'

/**
 * Student self-serve income route toggle (post-submit Action Centre).
 *
 * A submitted student whose income route is wrong (e.g. they were told "Upload your
 * STR" but have no STR) can change it in place: pick STR (whose name) or the salary
 * route (who works), confirm, and the backend flips `income_route`, recomputes the
 * document tasks, and never re-blocks the submission. Asks the income wizard's
 * route question — see lib/incomeWizard.ts for the shared completeness rule.
 *
 * Family list (P4): the salary route no longer asks who works. The list comes from "Your story":
 * the served `income_working_members`, or (when that is empty) the people in the served
 * `household_earners` (a retired member is an earner like any other, owner ruling 8 Dec). Request #84's tick check is gone.
 *
 * The salary choice is never a dead end (review round 1): the api serves `household_earners` only
 * once the route IS salary, so a student switching from STR may have no list here. Confirm stays
 * enabled, the list we have (maybe []) is sent, and the api decides from "Your story". When it
 * refuses (400 on `income_working_members`: nobody in Your story works), that refusal is shown in
 * plain words in the error place.
 */

import { useState } from 'react'
import { useT } from '@/lib/i18n'
import { switchIncomeRoute } from '@/lib/api'
import type { HouseholdEarner, WorkingMemberRole } from '@/lib/api/application'

const EARNERS = ['father', 'mother', 'guardian'] as const          // STR route: one earner

// Module level (not inside the component), so a re-render keeps the same button and focus can return to it.
const Chip = ({ active, label, onClick }: { active: boolean; label: string; onClick: () => void }) => (
  <button
    type="button"
    aria-pressed={active}
    onClick={onClick}
    className={`rounded-full border px-3 py-1.5 text-sm transition-colors ${
      active ? 'border-brand-shape bg-primary-50 text-primary-700' : 'border-ground-200 text-ground-700 hover:border-ground-300'
    }`}
  >
    {label}
  </button>
)

export default function IncomeRouteSwitch({
  token,
  applicationId,
  onDone,
  salaryMembers,
  householdEarners,
}: {
  token: string | null
  applicationId: number
  /** Refetch the Action Centre tasks after a successful switch. */
  onDone: () => void
  /** The served `income_working_members` (who works, from "Your story"). */
  salaryMembers?: WorkingMemberRole[] | null
  /** The served `household_earners`: used when the list above is empty. */
  householdEarners?: HouseholdEarner[] | null
}) {
  const { t } = useT()
  const [open, setOpen] = useState(false)
  const [route, setRoute] = useState<'str' | 'salary' | ''>('')
  const [earner, setEarner] = useState('')
  // Who works comes from "Your story", never from ticks here (each role once).
  const members: WorkingMemberRole[] = salaryMembers?.length ? salaryMembers
    : Array.from(new Set((householdEarners || []).map((p) => p.role)))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // drift-test: halatuju-web/src/lib/__tests__/appMirrorDrift.test.ts
  // STR needs an earner (as wizardComplete). Salary: the api decides who works from "Your story".
  const valid = route === 'str' ? !!earner : route === 'salary'

  const reset = () => { setOpen(false); setRoute(''); setEarner(''); setError(null) }

  const confirm = async () => {
    if (!token || !valid) return
    setBusy(true)
    setError(null)
    try {
      await switchIncomeRoute(
        applicationId,
        route === 'str'
          ? { income_route: 'str', income_earner: earner }
          : { income_route: 'salary', income_working_members: members },
        { token },
      )
      reset()
      onDone()
    } catch (e) {
      // The api refuses the salary route when nobody in "Your story" works (400 on that field).
      const err = e as { status?: number; fieldErrors?: Record<string, unknown> }
      const nobody = route === 'salary' && err?.status === 400 && !!err.fieldErrors?.income_working_members
      setError(nobody
        ? t('scholarship.incomeRouteSwitch.nobodyWorks').replace(/\{story\}/g, t('scholarship.nextSteps.tab.story'))
        : t('scholarship.incomeRouteSwitch.error'))
      setBusy(false)
    }
  }

  // Collapsed: a quiet secondary link beneath the income tasks.
  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="text-sm font-medium text-primary-600 underline-offset-2 hover:underline"
      >
        {t('scholarship.incomeRouteSwitch.cta')}
      </button>
    )
  }

  return (
    <div className="rounded-2xl border border-ground-100 bg-ground-0 p-5 shadow-sm">
      <p className="text-xs font-medium text-ground-400">{t('scholarship.actionCentre.fromAssistant')}</p>
      <h3 className="font-semibold text-ground-900">{t('scholarship.incomeRouteSwitch.title')}</h3>
      <p className="mt-1 text-sm text-ground-500">{t('scholarship.incomeRouteSwitch.help')}</p>

      {/* Route choice */}
      <div className="mt-4 space-y-2">
        {(['str', 'salary'] as const).map((r) => (
          <button
            key={r}
            type="button"
            onClick={() => { if (r !== route) { setRoute(r); setError(null) } }}
            className={`flex w-full items-center gap-3 rounded-xl border px-4 py-3 text-left ${
              route === r ? 'border-brand-shape bg-primary-50 ring-1 ring-brand-shape' : 'border-ground-200 hover:border-ground-300'
            }`}
          >
            <span
              className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border-2 ${
                route === r ? 'border-brand-shape' : 'border-ground-300'
              }`}
            >
              {route === r && <span className="h-2 w-2 rounded-full bg-brand-shape" />}
            </span>
            <span className="text-sm font-medium text-ground-900">{t(`scholarship.incomeRouteSwitch.route.${r}`)}</span>
          </button>
        ))}
      </div>

      {/* STR → whose name */}
      {route === 'str' && (
        <div className="mt-4">
          <p className="text-sm font-medium text-ground-700">{t('scholarship.incomeRouteSwitch.earnerQ')}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {EARNERS.map((e) => (
              <Chip key={e} active={earner === e} label={t(`scholarship.incomeRouteSwitch.member.${e}`)} onClick={() => setEarner(e)} />
            ))}
          </div>
        </div>
      )}

      <p className="mt-3 text-xs text-ground-400">{t('scholarship.incomeRouteSwitch.note')}</p>
      {error && <p className="mt-2 text-sm text-critical-600">{error}</p>}

      <div className="mt-4 flex gap-3">
        <button
          type="button"
          onClick={reset}
          disabled={busy}
          className="flex-1 rounded-xl border border-ground-300 px-4 py-2.5 min-h-11 text-sm font-semibold text-ground-700 transition-colors hover:bg-ground-50 disabled:opacity-50"
        >
          {t('scholarship.incomeRouteSwitch.cancel')}
        </button>
        <button
          type="button"
          onClick={confirm}
          disabled={busy || !valid}
          className="flex-1 rounded-xl bg-brand-fill px-4 py-2.5 min-h-11 text-sm font-semibold text-brand-fill-ink transition-colors hover:bg-brand-fill-hover disabled:opacity-50"
        >
          {busy ? t('scholarship.incomeRouteSwitch.confirming') : t('scholarship.incomeRouteSwitch.confirm')}
        </button>
      </div>
    </div>
  )
}
