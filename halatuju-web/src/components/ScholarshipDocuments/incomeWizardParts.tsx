'use client'

/**
 * Small shared pieces of the household-income wizard (`./IncomeWizard.tsx`), moved out whole so
 * the wizard and its two route blocks (`./IncomeStrRoute.tsx`, `./IncomeSalaryRoute.tsx`) can each
 * stay well under the file-length standard. A MOVE ONLY: nothing here changed when it left.
 */
import type { ReactNode } from 'react'

// Income cluster docs whose per-file coach is suppressed — the one cluster coach speaks
// for the whole earner cluster instead.
export const CLUSTER_COACH_DOCS = new Set([
  'parent_ic', 'str', 'salary_slip', 'epf', 'birth_certificate', 'guardianship_letter',
])

/** The card renderer the Documents tab hands the wizard. */
export type RenderCard = (docType: string, opts?: { required?: boolean; helpOverride?: string; titleOverride?: string; member?: string; legacyBlank?: boolean; suppressCoach?: boolean }) => ReactNode

// ⚠ MODULE SCOPE ON PURPOSE (TD-288): declared inside the wizard they were a new type each render,
// so every answer remounted them and dropped keyboard focus to <body>. IncomeWizard.focus.test.tsx.
export function Pills({
  options,
  selected,
  onPick,
}: {
  options: { value: string; label: string }[]
  selected: string
  onPick: (v: string) => void
}) {
  return (
    <div className="flex flex-wrap gap-2 mt-1.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => onPick(o.value)}
          className={`min-h-11 text-sm px-4 py-2 rounded-full border transition-colors ${
            selected === o.value
              ? 'bg-brand-fill text-brand-fill-ink border-primary-600'
              : 'text-ground-600 border-ground-300 hover:border-primary-400'
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Question({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <p className="text-sm font-medium text-ground-800">{label}</p>
      {children}
    </div>
  )
}
