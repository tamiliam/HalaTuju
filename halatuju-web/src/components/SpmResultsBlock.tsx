'use client'

/**
 * THE SPM RESULTS BLOCK — one component, two results pages (third results route S2b, 2026-10-26).
 *
 * Lifted VERBATIM out of `onboarding/stpm-grades/page.tsx` (its "Section 4", TD-069's rebuild
 * included) so the STPM page and the Matriculation / Asasi / Diploma page (`onboarding/higher-grades`)
 * ask for SPM results the same way, store them under the same keys (`KEY_SPM_PREREQ`,
 * `KEY_SPM_STREAM`, `KEY_SPM_ALIRAN`, `KEY_SPM_ELEKTIF` → the profile's `spm_prereq_grades`,
 * `spm_stream`, `spm_elective_subjects`) and judge it complete by one rule.
 *
 * ⚠ REQUIRED ON BOTH PAGES (owner ruling D4, 2026-10-25): `spmBlockComplete` — the four compulsory
 * SPM subjects graded, the same bar the SPM results page sets (`enterAllCore`). Until it holds,
 * each page keeps Continue disabled. That is the ONLY behaviour the STPM page gained here; what it
 * renders is unchanged (the `step` it passes is the "4" it always showed).
 *
 * The state lives in `useSpmResultsBlock`, so a page keeps owning its Continue: it reads `complete`
 * and calls `save()` when it stores its own results.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { useT } from '@/lib/i18n'
import {
  SPM_PREREQ_COMPULSORY,
  SPM_PREREQ_STREAM_POOLS,
  SPM_ALL_ELECTIVE_SUBJECTS,
  SPM_GRADE_OPTIONS,
  MAX_SPM_ELECTIVES,
  getSubjectName,
} from '@/lib/subjects'
import { KEY_GRADES, KEY_SPM_PREREQ, KEY_SPM_STREAM, KEY_SPM_ALIRAN, KEY_SPM_ELEKTIF } from '@/lib/storage'
import { useSavedResultsReady } from '@/lib/authContextCore'
import { markResultsCleared } from '@/lib/resultsClears'

/** D4: the block is complete when the four compulsory SPM subjects carry a grade. */
export function spmBlockComplete(grades: Record<string, string>): boolean {
  return SPM_PREREQ_COMPULSORY.every((s) => !!grades[s.id])
}

const CORE_IDS = SPM_PREREQ_COMPULSORY.map(s => s.id)

/**
 * Data Safety S1 v2: the stream (aliran) slots, rebuilt so EVERY saved SPM grade sits in a slot.
 * This browser's own picks (`saved`, in its order) come first; then every graded subject that is
 * neither compulsory nor an elective — the server keeps the grades, never the aliran picks (TD-069).
 * Before this, a stale aliran key (even `[]`) hid saved stream grades behind blank slots, and Save
 * then sent the four compulsory grades alone, replacing the eight on file.
 */
export function spmAliranFromSaved(
  prereq: Record<string, string>, electives: string[], saved: string[] | null,
): string[] {
  const out: string[] = []
  const add = (id: string) => {
    if (id && !CORE_IDS.includes(id) && !electives.includes(id) && !out.includes(id)) out.push(id)
  }
  for (const id of saved ?? []) add(id)
  for (const id of Object.keys(prereq)) if (prereq[id]) add(id)
  return out
}

/** The SPM stream whose pool holds most of these stream subjects ('science' when none does) —
 *  only when this browser has no saved stream pill (the server's `spm_stream` is copied in first). */
export function spmStreamFor(aliran: string[]): string {
  let best = 'science'
  let bestCount = 0
  for (const [stream, pool] of Object.entries(SPM_PREREQ_STREAM_POOLS)) {
    const n = aliran.filter(id => pool.some(s => s.id === id)).length
    if (n > bestCount) { best = stream; bestCount = n }
  }
  return best
}

/**
 * Data Safety S1 v2 — a save never drops a stored grade the block did not show. `shown` is every
 * subject the block loaded; a stored grade outside it (written after the block loaded — a later
 * profile refresh, another tab) is kept. A subject the student saw and removed is NOT kept: that
 * is their edit.
 */
export function keepUnshownGrades(
  stored: Record<string, string>, current: Record<string, string>, shown: ReadonlySet<string>,
): Record<string, string> {
  const out = { ...current }
  for (const [id, grade] of Object.entries(stored)) {
    if (grade && !(id in out) && !shown.has(id)) out[id] = grade
  }
  return out
}

function readJson<T>(key: string, fallback: T): T {
  try { const raw = localStorage.getItem(key); return raw ? (JSON.parse(raw) ?? fallback) : fallback } catch { return fallback }
}

export function useSpmResultsBlock() {
  const [spmGrades, setSpmGrades] = useState<Record<string, string>>({})
  const [spmStream, setSpmStream] = useState<string>('science')
  const [spmAliranSubjects, setSpmAliranSubjects] = useState<string[]>(['', '', '', ''])
  const [spmElektifSlots, setSpmElektifSlots] = useState<string[]>([])
  // Data Safety S1 v2: read the saved block ONCE, as the SPM results page does — but only once this
  // browser's cache holds the server's copy (`useSavedResultsReady`). Until then `loaded` is false
  // and the page shows a loading line, so nothing the student types can be overwritten by the read.
  const savedReady = useSavedResultsReady()
  const [loaded, setLoaded] = useState(false)
  const shown = useRef<Set<string>>(new Set())

  useEffect(() => {
    if (!savedReady || loaded) return
    const savedSpm = localStorage.getItem(KEY_SPM_PREREQ)
    const prereq: Record<string, string> = savedSpm ? JSON.parse(savedSpm) : {}
    // S2b review (D4 prefill): a compulsory grade the block lacks is taken from the SPM `grades`
    // already on file (live, 17 STPM profiles hold them there, not here) so making the block
    // required never means retyping them. NB the server reads ONLY `spm_prereq_grades` for a
    // tertiary student (`spm_grades_for`, request #62), so the prefill must be SAVED to count.
    // Only the four compulsory subjects, and only to fill a gap: what the block holds wins.
    let spmOnFile: Record<string, string> = {}
    try { spmOnFile = JSON.parse(localStorage.getItem(KEY_GRADES) || '{}') || {} } catch { /* absent */ }
    const filled = { ...prereq }
    for (const { id } of SPM_PREREQ_COMPULSORY) if (!filled[id] && spmOnFile[id]) filled[id] = spmOnFile[id]
    if (savedSpm || Object.keys(filled).length > 0) setSpmGrades(filled)
    shown.current = new Set(Object.keys(filled))
    const savedElektif = localStorage.getItem(KEY_SPM_ELEKTIF)
    const elektif: string[] = readJson<string[]>(KEY_SPM_ELEKTIF, []).filter(Boolean)
    if (savedElektif) setSpmElektifSlots(elektif)
    // TD-069: the server keeps the grades and the elective picks, not the aliran picks — after a
    // login (no saved key) they are exactly what is left: grades minus the core minus electives.
    // S1 v2: and a saved aliran key never hides a graded subject (`spmAliranFromSaved`).
    const savedAliran = localStorage.getItem(KEY_SPM_ALIRAN) ? readJson<string[]>(KEY_SPM_ALIRAN, []) : null
    const aliran = spmAliranFromSaved(prereq, elektif, savedAliran)
    // Pad to 4 slots (more only if more were saved: every saved subject shows)
    if (aliran.length > 0) setSpmAliranSubjects([...aliran, '', '', '', ''].slice(0, Math.max(4, aliran.length)))
    // No saved pill: the stream whose pool holds the saved subjects, so none shows as blank.
    const savedSpmStream = localStorage.getItem(KEY_SPM_STREAM)
    if (savedSpmStream) setSpmStream(savedSpmStream)
    else if (aliran.length > 0) setSpmStream(spmStreamFor(aliran))
    setLoaded(true)
  }, [savedReady, loaded])

  const handleSpmGradeChange = (subjectId: string, grade: string) => {
    setSpmGrades(prev => ({ ...prev, [subjectId]: grade }))
  }

  const handleSpmStreamChange = (newStream: string) => {
    // Clear old aliran subject grades
    spmAliranSubjects.filter(Boolean).forEach(id => {
      setSpmGrades(prev => { const next = { ...prev }; delete next[id]; return next })
    })
    setSpmStream(newStream)
    setSpmAliranSubjects(['', '', '', ''])
    setSpmElektifSlots([])
  }

  const handleSpmAliranChange = (index: number, newId: string) => {
    const oldId = spmAliranSubjects[index]
    if (oldId) {
      setSpmGrades(prev => { const next = { ...prev }; delete next[oldId]; return next })
    }
    setSpmAliranSubjects(prev => prev.map((s, i) => i === index ? newId : s))
  }

  const addSpmElektifSlot = () => {
    if (spmElektifSlots.length < MAX_SPM_ELECTIVES) setSpmElektifSlots(prev => [...prev, ''])
  }

  const removeSpmElektifSlot = (index: number) => {
    const id = spmElektifSlots[index]
    if (id) {
      setSpmGrades(prev => { const next = { ...prev }; delete next[id]; return next })
      markResultsCleared('spm_prereq_grades', id)     // Data Safety S2 (D2 a): removed on purpose
    }
    setSpmElektifSlots(prev => prev.filter((_, i) => i !== index))
  }

  const updateSpmElektifSubject = (index: number, newId: string) => {
    const oldId = spmElektifSlots[index]
    if (oldId) {
      setSpmGrades(prev => { const next = { ...prev }; delete next[oldId]; return next })
    }
    setSpmElektifSlots(prev => prev.map((s, i) => i === index ? newId : s))
  }

  // Computed pools for SPM prereq stream/elective dropdowns.
  // Stream options sorted alphabetically by display name (locale-aware).
  const spmStreamPool = useMemo(() => {
    return [...(SPM_PREREQ_STREAM_POOLS[spmStream] || [])].sort((a, b) =>
      getSubjectName(a.id, 'ms').localeCompare(getSubjectName(b.id, 'ms'))
    )
  }, [spmStream])

  const spmAllSelectedPrereq = useMemo(() => {
    const coreIds = SPM_PREREQ_COMPULSORY.map(s => s.id)
    return [...coreIds, ...spmAliranSubjects.filter(Boolean), ...spmElektifSlots.filter(Boolean)]
  }, [spmAliranSubjects, spmElektifSlots])

  // Elective pool = every non-core subject minus the core and the aliran picks. The OTHER elective
  // slots are excluded per row below. (Excluding every elective pick here also removed each row's
  // own pick from its own dropdown, so a chosen elective showed as unselected — TD-069.)
  const spmElektifPool = useMemo(() => {
    const coreIds = SPM_PREREQ_COMPULSORY.map(s => s.id)
    const taken = [...coreIds, ...spmAliranSubjects.filter(Boolean)]
    return SPM_ALL_ELECTIVE_SUBJECTS.filter(s => !taken.includes(s.id)).sort((a, b) =>
      getSubjectName(a.id, 'ms').localeCompare(getSubjectName(b.id, 'ms'))
    )
  }, [spmAliranSubjects])

  /** Store the block under the shared keys (the profile sync reads them). */
  const save = () => {
    // S1 v2: never drops a stored grade the block did not show (see `keepUnshownGrades`).
    const stored = readJson<Record<string, string>>(KEY_SPM_PREREQ, {})
    localStorage.setItem(KEY_SPM_PREREQ, JSON.stringify(keepUnshownGrades(stored, spmGrades, shown.current)))
    localStorage.setItem(KEY_SPM_STREAM, spmStream)
    localStorage.setItem(KEY_SPM_ALIRAN, JSON.stringify(spmAliranSubjects.filter(Boolean)))
    localStorage.setItem(KEY_SPM_ELEKTIF, JSON.stringify(spmElektifSlots.filter(Boolean)))
  }

  return {
    spmGrades, spmStream, spmAliranSubjects, spmElektifSlots, spmStreamPool, spmAllSelectedPrereq,
    spmElektifPool, handleSpmGradeChange, handleSpmStreamChange, handleSpmAliranChange,
    addSpmElektifSlot, removeSpmElektifSlot, updateSpmElektifSubject, save,
    complete: spmBlockComplete(spmGrades),
    /** S1 v2: the saved block has been read; the page shows its form only after this. */
    loaded,
  }
}

export type SpmResultsBlockState = ReturnType<typeof useSpmResultsBlock>

/** The block itself. `step` is the section number the page shows beside its heading. */
export default function SpmResultsBlock({ block, step }: { block: SpmResultsBlockState; step: number }) {
  const { t } = useT()
  const {
    spmGrades, spmStream, spmAliranSubjects, spmElektifSlots, spmStreamPool, spmAllSelectedPrereq,
    spmElektifPool, handleSpmGradeChange, handleSpmStreamChange, handleSpmAliranChange,
    addSpmElektifSlot, removeSpmElektifSlot, updateSpmElektifSubject,
  } = block

  return (
    <div className="mb-6 md:mb-8">
      <div className="flex items-center gap-2 mb-1">
        <span className="w-6 h-6 bg-brand-fill text-brand-fill-ink rounded text-xs flex items-center justify-center font-bold">{step}</span>
        <h2 className="text-lg font-semibold text-ground-900">{t('onboarding.spmPrerequisites')}</h2>
      </div>
      <p className="text-sm text-ground-500 mb-4 ml-8">{t('onboarding.spmPrereqHint')}</p>

      {/* Rule 15 (Mobile M4c): plain on a phone, the white card from md. */}
      <div className="md:rounded-2xl md:border md:border-ground-200 md:bg-ground-0 md:p-5 md:shadow-sm">
        {/* A) SPM Stream pills */}
        <div className="mb-4">
          <div className="text-xs font-semibold text-ground-500 uppercase tracking-wide mb-2">{t('onboarding.spmStream')}</div>
          <div className="flex gap-2">
            {([
              { id: 'science', key: 'spmSains' },
              { id: 'arts', key: 'spmSastera' },
              { id: 'technical', key: 'spmTeknikal' },
            ] as const).map(s => (
              <button
                key={s.id}
                onClick={() => handleSpmStreamChange(s.id)}
                className={`min-h-11 min-w-0 flex-1 break-words py-2 px-2 rounded-lg text-xs font-medium transition-all ${
                  spmStream === s.id
                    ? 'bg-brand-fill text-brand-fill-ink shadow-sm'
                    : 'bg-ground-0 text-ground-600 border border-ground-200 hover:bg-ground-50'
                }`}
              >
                {t(`onboarding.${s.key}`)}
              </button>
            ))}
          </div>
        </div>

        {/* B) Core subjects — 2-col grid */}
        <div className="mb-4">
          <div className="text-xs font-semibold text-ground-500 uppercase tracking-wide mb-2">{t('onboarding.spmCompulsory')}</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {SPM_PREREQ_COMPULSORY.map(subject => (
              <div key={subject.id} className="flex items-center gap-3">
                <span className="text-sm font-medium text-ground-700 flex-1">{subject.name}</span>
                <select
                  value={spmGrades[subject.id] || ''}
                  onChange={(e) => handleSpmGradeChange(subject.id, e.target.value)}
                  className={`min-h-11 w-24 flex-shrink-0 px-2 py-2 rounded-lg text-sm font-medium border outline-none transition-all ${
                    spmGrades[subject.id]
                      ? 'bg-primary-50 border-primary-200 text-primary-700'
                      : 'bg-ground-50 border-ground-300 text-ground-500'
                  }`}
                >
                  <option value="">{t('onboarding.grade')}</option>
                  {SPM_GRADE_OPTIONS.map(g => <option key={g} value={g}>{g}</option>)}
                </select>
              </div>
            ))}
          </div>
        </div>

        {/* C) Stream subjects — 4 dropdown rows */}
        <div className="mb-4">
          <div className="text-xs font-semibold text-ground-500 uppercase tracking-wide mb-2">
            {t('onboarding.spmStreamHint')}
          </div>
          <div className="space-y-2">
            {spmAliranSubjects.map((subjectId, index) => (
              <div key={`aliran-${index}`} className="flex items-center gap-2">
                <select
                  value={subjectId}
                  onChange={(e) => handleSpmAliranChange(index, e.target.value)}
                  className="min-h-11 flex-1 min-w-0 px-3 py-2 border border-ground-300 rounded-lg text-sm bg-ground-0 focus:border-brand-shape focus:ring-1 focus:ring-brand-shape outline-none"
                >
                  <option value="">{t('onboarding.selectSubject')}</option>
                  {/* S1 v2: a saved pick outside this stream's pool is still offered, so it never
                      shows as a blank slot (the slot's value must be one of its options). */}
                  {subjectId && !spmStreamPool.some(s => s.id === subjectId) && (
                    <option value={subjectId}>{getSubjectName(subjectId, 'ms')}</option>
                  )}
                  {spmStreamPool
                    .filter(s => !spmAllSelectedPrereq.includes(s.id) || s.id === subjectId)
                    .map(s => (
                      <option key={s.id} value={s.id}>{getSubjectName(s.id, 'ms')}</option>
                    ))}
                </select>
                {subjectId && (
                  <select
                    value={spmGrades[subjectId] || ''}
                    onChange={(e) => handleSpmGradeChange(subjectId, e.target.value)}
                    className={`min-h-11 w-24 flex-shrink-0 px-2 py-2 rounded-lg text-sm font-medium border outline-none transition-all ${
                      spmGrades[subjectId]
                        ? 'bg-primary-50 border-primary-200 text-primary-700'
                        : 'bg-ground-50 border-ground-300 text-ground-500'
                    }`}
                  >
                    <option value="">{t('onboarding.grade')}</option>
                    {SPM_GRADE_OPTIONS.map(g => <option key={g} value={g}>{g}</option>)}
                  </select>
                )}
                <button
                  onClick={() => handleSpmAliranChange(index, '')}
                  className="-my-1 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-ground-400 hover:bg-ground-50 hover:text-critical-600"
                  aria-label={t('common.remove')}
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* D) Electives — 0 to MAX_SPM_ELECTIVES slots + add button */}
        <div>
          <div className="text-xs font-semibold text-ground-500 uppercase tracking-wide mb-2">{t('onboarding.spmOptional')}</div>
          <div className="space-y-2">
            {spmElektifSlots.map((subjectId, index) => (
              <div key={`elektif-${index}`} className="flex items-center gap-2">
                <select
                  value={subjectId}
                  onChange={(e) => updateSpmElektifSubject(index, e.target.value)}
                  className="min-h-11 flex-1 min-w-0 px-3 py-2 border border-ground-300 rounded-lg text-sm bg-ground-0 focus:border-brand-shape focus:ring-1 focus:ring-brand-shape outline-none"
                >
                  <option value="">{t('onboarding.selectSubject')}</option>
                  {spmElektifPool
                    .filter(s => !spmElektifSlots.includes(s.id) || s.id === subjectId)
                    .map(s => (
                      <option key={s.id} value={s.id}>{getSubjectName(s.id, 'ms')}</option>
                    ))}
                </select>
                {subjectId && (
                  <select
                    value={spmGrades[subjectId] || ''}
                    onChange={(e) => handleSpmGradeChange(subjectId, e.target.value)}
                    className={`min-h-11 w-24 flex-shrink-0 px-2 py-2 rounded-lg text-sm font-medium border outline-none transition-all ${
                      spmGrades[subjectId]
                        ? 'bg-primary-50 border-primary-200 text-primary-700'
                        : 'bg-ground-50 border-ground-300 text-ground-500'
                    }`}
                  >
                    <option value="">{t('onboarding.grade')}</option>
                    {SPM_GRADE_OPTIONS.map(g => <option key={g} value={g}>{g}</option>)}
                  </select>
                )}
                <button
                  onClick={() => removeSpmElektifSlot(index)}
                  className="-my-1 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-ground-400 hover:bg-ground-50 hover:text-critical-600"
                  aria-label={t('common.remove')}
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
            ))}
            {spmElektifSlots.length < MAX_SPM_ELECTIVES && (
              <button
                onClick={addSpmElektifSlot}
                className="w-full py-2.5 rounded-lg border-2 border-dashed border-ground-300 text-ground-500 hover:border-primary-400 hover:text-primary-600 text-sm transition-all"
              >
                {t('onboarding.spmAddElective')}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
