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
 * Request #84: a "who works" tick the family details disagree with is asked about before it is
 * held (the same question as the income step, `useEarnerTickCheck`); the disagreement is the
 * SERVED `earner_tick_conflicts`, never re-derived here.
 */

import { useState } from 'react'
import { useT } from '@/lib/i18n'
import { switchIncomeRoute } from '@/lib/api'
import type { EarnerTickConfirmation, EarnerTickConflicts, WorkingMemberRole } from '@/lib/api/application'
import { useEarnerTickCheck } from '@/components/ScholarshipDocuments/EarnerTickCheck'

const EARNERS = ['father', 'mother', 'guardian'] as const          // STR route: one earner
const MEMBERS = ['father', 'mother', 'guardian', 'brother', 'sister'] as const  // salary route: many

// Module level (not inside the component), so a re-render keeps the same button and focus can return to it.
const Chip = ({ active, label, onClick }: { active: boolean; label: string; onClick: (el: HTMLButtonElement) => void }) => (
  <button
    type="button"
    aria-pressed={active}
    onClick={(e) => onClick(e.currentTarget)}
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
  earnerTickConflicts,
}: {
  token: string | null
  applicationId: number
  /** Refetch the Action Centre tasks after a successful switch. */
  onDone: () => void
  /** #84: the served `earner_tick_conflicts` (absent → nothing is asked). */
  earnerTickConflicts?: EarnerTickConflicts | null
}) {
  const { t } = useT()
  const [open, setOpen] = useState(false)
  const [route, setRoute] = useState<'str' | 'salary' | ''>('')
  const [earner, setEarner] = useState('')
  const [members, setMembers] = useState<WorkingMemberRole[]>([])
  const [confirmed, setConfirmed] = useState<EarnerTickConfirmation[]>([])   // TD-754: the "yes, they work" answers
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // drift-test: halatuju-web/src/lib/__tests__/appMirrorDrift.test.ts
  // Mirrors backend wizardComplete: STR needs an earner, salary needs ≥1 member.
  const valid = route === 'str' ? !!earner : route === 'salary' ? members.length > 0 : false

  const reset = () => { setOpen(false); setRoute(''); setEarner(''); setMembers([]); setConfirmed([]); setError(null) }
  // #84: the local choice is the "save"; a disagreeing tick is asked about first (and a route change drops the question).
  const tickCheck = useEarnerTickCheck({ conflicts: earnerTickConflicts, members, t, route, saveMembers: (next, yes) => { setMembers(next); if (yes) setConfirmed((c) => [...c.filter((x) => x.member !== yes.member), yes]) },
    whoKey: 'scholarship.incomeRouteSwitch.who' })   // the switch's own member labels, sentence case

  const confirm = async () => {
    if (!token || !valid) return
    setBusy(true)
    setError(null)
    try {
      await switchIncomeRoute(
        applicationId,
        route === 'str'
          ? { income_route: 'str', income_earner: earner }
          : { income_route: 'salary', income_working_members: members,
              earner_tick_confirmed: confirmed.filter((c) => members.includes(c.member)) },   // only those still ticked
        { token },
      )
      reset()
      onDone()
    } catch {
      setError(t('scholarship.incomeRouteSwitch.error'))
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
            onClick={() => setRoute(r)}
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

      {/* Salary → who works */}
      {route === 'salary' && (
        <div className="mt-4">
          <p className="text-sm font-medium text-ground-700">{t('scholarship.incomeRouteSwitch.membersQ')}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {MEMBERS.map((m) => (
              <Chip key={m} active={members.includes(m)} label={t(`scholarship.incomeRouteSwitch.member.${m}`)} onClick={(el) => tickCheck.toggle(m, el)} />
            ))}
          </div>
          {tickCheck.node}
        </div>
      )}

      <p className="mt-3 text-xs text-ground-400">{t('scholarship.incomeRouteSwitch.note')}</p>
      {error && <p className="mt-2 text-sm text-critical-600">{error}</p>}

      <div className="mt-4 flex gap-3">
        <button
          type="button"
          onClick={reset}
          disabled={busy}
          className="flex-1 rounded-xl border border-ground-300 px-4 py-2.5 text-sm font-semibold text-ground-700 transition-colors hover:bg-ground-50 disabled:opacity-50"
        >
          {t('scholarship.incomeRouteSwitch.cancel')}
        </button>
        <button
          type="button"
          onClick={confirm}
          disabled={busy || !valid || tickCheck.open}   // #84: never send while a tick question is open
          className="flex-1 rounded-xl bg-brand-fill px-4 py-2.5 text-sm font-semibold text-brand-fill-ink transition-colors hover:bg-brand-fill-hover disabled:opacity-50"
        >
          {busy ? t('scholarship.incomeRouteSwitch.confirming') : t('scholarship.incomeRouteSwitch.confirm')}
        </button>
      </div>
    </div>
  )
}
