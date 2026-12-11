'use client'

import { useState, useEffect, useMemo } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { useT } from '@/lib/i18n'
import FlowHeader from '@/components/FlowHeader'
import { PHONE_GUTTER, PHONE_ROWS } from '@/lib/phoneSection'   // rule 15 (Mobile M4c)
import { calculateMerit } from '@/lib/api'
import {
  getSubjectName,
  SPM_CORE_SUBJECTS,
  SPM_STREAM_POOLS,
  SPM_ALL_ELECTIVE_SUBJECTS,
  MAX_SPM_ELECTIVES,
} from '@/lib/subjects'
import { gradedOnly } from '@/lib/gradeEntry'
import { markSpmSaved } from '@/lib/resultsSwitch'
import { KEY_STREAM, KEY_ALIRAN, KEY_ELEKTIF, KEY_GRADES, KEY_PROFILE, KEY_MERIT, KEY_EXAM_TYPE, KEY_RESULTS_EXAM_TYPE } from '@/lib/storage'
import { markResultsCleared } from '@/lib/resultsClears'

const GRADE_OPTIONS = ['A+', 'A', 'A-', 'B+', 'B', 'C+', 'C', 'D', 'E', 'G']

// Stream definitions — icons are inline SVGs (two-tone: primary-500 + primary-200)
const STREAMS = [
  { id: 'science' },
  { id: 'arts' },
  { id: 'technical' },
]

function StreamIcon({ stream, active }: { stream: string; active: boolean }) {
  // ⚠ SVG ATTRIBUTES, NOT CLASSES — invisible to every colour scan in the project, which is why
  // these were still raw hex three sprints into the migration. `#3b82f6`/`#bfdbfe` were also a
  // HARDCODED blue: this icon never followed a tenant's brand, even though it sits inside a
  // `bg-brand-shape` button. The vars make it do both — follow the tenant, and follow the theme.
  // White stays literal on the active chip, for the same reason `text-white` does everywhere.
  // ⚠ `--brand-shape`, not `--brand-500` (Layer 1 F7b). This stroke IS a shape's edge on a card,
  // and the identity stop cannot move between modes, so on a dark card a dark tenant colour drew
  // an invisible icon. The role lands on a paler stop in dark; the tenant's colour is unchanged.
  const stroke = active ? 'white' : 'rgb(var(--brand-shape))'
  const fill = active ? 'rgba(255,255,255,0.3)' : 'rgb(var(--brand-200))'
  if (stream === 'science') return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M9 3h6v6l4 8H5l4-8V3z" fill={fill} />
      <path d="M9 3h6M5 17h14" />
    </svg>
  )
  if (stream === 'arts') return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 19.5A2.5 2.5 0 016.5 17H20" />
      <path d="M6.5 2H20v20H6.5A2.5 2.5 0 014 19.5v-15A2.5 2.5 0 016.5 2z" fill={fill} />
    </svg>
  )
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z" fill={fill} />
    </svg>
  )
}

export default function GradesInputPage() {
  const router = useRouter()
  const { t } = useT()

  // Stream selection (merged into this page).
  // ⚠ NO DEFAULT — DO NOT PUT 'science' BACK. It used to start here, and the four stream slots
  // below were pre-filled from that stream's pool, so an arts student who never touched Section 3
  // still SAVED Physics/Chemistry/Biology/Add Maths as their stream subjects (see handleContinue).
  // Measured on production 2026-09-02: 15 profiles carried a stream subject they had no grade for.
  const [stream, setStream] = useState<string>('')
  const [grades, setGrades] = useState<Record<string, string>>({})

  // Aliran: 4 dropdown slots, EMPTY until the student names each one (see the note on `stream`).
  const [aliranSubjects, setAliranSubjects] = useState<string[]>(['', '', '', ''])

  // Elektif: dynamic 0-2 slots
  const [elektifSlots, setElektifSlots] = useState<string[]>([])

  // Load saved data — filter grades to only currently-selected subjects
  useEffect(() => {
    const savedStream = localStorage.getItem(KEY_STREAM)
    if (savedStream) setStream(savedStream)

    // Load aliran subjects (4 slots). A student with nothing saved starts with FOUR EMPTY slots —
    // the pool is never used to guess on their behalf.
    let aliranLoaded = ['', '', '', '']
    const savedAliran = localStorage.getItem(KEY_ALIRAN)
    if (savedAliran) {
      const a = JSON.parse(savedAliran)
      aliranLoaded = [a[0] || '', a[1] || '', a[2] || '', a[3] || '']
    }
    setAliranSubjects(aliranLoaded)

    // Load elective subjects
    let elektif: string[] = []
    const savedElektif = localStorage.getItem(KEY_ELEKTIF)
    if (savedElektif) {
      elektif = JSON.parse(savedElektif).filter(Boolean)
    }
    setElektifSlots(elektif)

    // Load grades — only keep grades for valid (currently selected) subjects
    const savedGrades = localStorage.getItem(KEY_GRADES)
    if (savedGrades) {
      const allGrades = JSON.parse(savedGrades)
      const validIds = new Set([
        ...SPM_CORE_SUBJECTS.map(s => s.id),
        ...aliranLoaded.filter(Boolean),
        ...elektif,
      ])
      const cleaned: Record<string, string> = {}
      for (const [key, val] of Object.entries(allGrades)) {
        if (validIds.has(key)) cleaned[key] = val as string
      }
      setGrades(cleaned)
    }
  }, [])

  const handleGradeChange = (subjectId: string, grade: string) => {
    setGrades((prev) => ({ ...prev, [subjectId]: grade }))
  }

  const handleGradeClear = (subjectId: string) => {
    setGrades((prev) => {
      const next = { ...prev }
      delete next[subjectId]
      return next
    })
  }

  // Changing stream empties the stream slots and clears their grades. It does NOT re-fill them
  // from the new pool — picking a stream says which subjects are OFFERED, never which were sat.
  const handleStreamChange = (newStream: string) => {
    aliranSubjects.forEach(id => { if (id) handleGradeClear(id) })
    setStream(newStream)
    localStorage.setItem(KEY_STREAM, newStream)
    setAliranSubjects(['', '', '', ''])
  }

  // Generic handler for any aliran slot
  const handleAliranChange = (index: number, newId: string) => {
    const oldId = aliranSubjects[index]
    if (oldId) handleGradeClear(oldId)
    setAliranSubjects(prev => prev.map((s, i) => i === index ? newId : s))
  }

  // CoQ score — editable on this page, persisted to profile localStorage
  const [coqInput, setCoqInput] = useState<string>('')
  useEffect(() => {
    const savedProfile = localStorage.getItem(KEY_PROFILE)
    if (savedProfile) {
      const parsed = JSON.parse(savedProfile)
      if (parsed.coqScore !== undefined && parsed.coqScore > 0) {
        setCoqInput(String(parsed.coqScore))
      }
    }
  }, [])

  const coqScore = coqInput ? parseFloat(coqInput) : 0

  const handleCoqChange = (val: string) => {
    if (val === '' || (parseFloat(val) >= 0 && parseFloat(val) <= 10)) {
      setCoqInput(val)
      // Persist to profile localStorage so dashboard can read it
      const savedProfile = localStorage.getItem(KEY_PROFILE)
      const profile = savedProfile ? JSON.parse(savedProfile) : {}
      profile.coqScore = val ? parseFloat(val) : 0
      localStorage.setItem(KEY_PROFILE, JSON.stringify(profile))
    }
  }

  // Stream dropdown options, sorted alphabetically by display name (locale-aware,
  // matching the elective dropdown). Pre-filled defaults read SPM_STREAM_POOLS
  // directly elsewhere, so the canonical first subjects are unaffected.
  const streamPool = useMemo(
    () =>
      [...(SPM_STREAM_POOLS[stream] || [])].sort((a, b) =>
        getSubjectName(a.id, 'ms').localeCompare(getSubjectName(b.id, 'ms'))
      ),
    [stream]
  )
  const selectedAliranIds = aliranSubjects.filter(Boolean)
  const coreIdsList = SPM_CORE_SUBJECTS.map((s) => s.id)

  // Elektif pool = all non-core subjects minus selected aliran
  const elektifPool = useMemo(() => {
    const excluded = new Set([...coreIdsList, ...selectedAliranIds])
    return SPM_ALL_ELECTIVE_SUBJECTS.filter((s) => !excluded.has(s.id)).sort((a, b) =>
      getSubjectName(a.id, 'ms').localeCompare(getSubjectName(b.id, 'ms'))
    )
  }, [selectedAliranIds])

  const addElektifSlot = () => {
    if (elektifSlots.length < MAX_SPM_ELECTIVES) {
      setElektifSlots((prev) => [...prev, ''])
    }
  }

  const removeElektifSlot = (index: number) => {
    const subjectId = elektifSlots[index]
    setElektifSlots((prev) => prev.filter((_, i) => i !== index))
    if (subjectId) {
      handleGradeClear(subjectId)
      markResultsCleared('grades', subjectId)     // Data Safety S2 (D2 a): removed on purpose, sent as a clear
    }
  }

  const updateElektifSubject = (index: number, newSubjectId: string) => {
    const oldSubjectId = elektifSlots[index]
    if (oldSubjectId) handleGradeClear(oldSubjectId)
    setElektifSlots((prev) => prev.map((s, i) => (i === index ? newSubjectId : s)))
  }

  // Live merit calculation — calls backend API with debounce
  const [meritResult, setMeritResult] = useState<{ academicMerit: number; finalMerit: number } | null>(null)
  const [meritLoading, setMeritLoading] = useState(false)

  useEffect(() => {
    const hasGrades = Object.values(grades).some(g => g !== '')
    if (!hasGrades) {
      setMeritResult(null)
      return
    }

    const timer = setTimeout(async () => {
      setMeritLoading(true)
      try {
        // TD-063: pass the student's explicit stream picks so the live merit
        // uses the 30% weight for exactly those subjects (not a guessed stream).
        // Same rule as the save (`gradedOnly`) so the number on screen is the number that gets
        // stored — an ungraded slot is not a subject, here or there.
        const result = await calculateMerit(grades, coqScore, gradedOnly(aliranSubjects, grades))
        setMeritResult({
          academicMerit: result.academic_merit,
          finalMerit: result.final_merit,
        })
      } catch {
        // Silently fail — merit display is informational
      } finally {
        setMeritLoading(false)
      }
    }, 400)

    return () => clearTimeout(timer)
  }, [grades, coqScore, aliranSubjects])

  const coreComplete = SPM_CORE_SUBJECTS.every((s) => grades[s.id])

  const handleContinue = () => {
    if (coreComplete) {
      localStorage.setItem(KEY_GRADES, JSON.stringify(grades))
      // ⚠ SAVE ONLY SUBJECTS THAT CARRY A GRADE — `filter(Boolean)` is not enough. It drops an
      // EMPTY slot; a slot naming a subject the student never graded survived it and was stored as
      // a subject they sat. The merit engine then scored that subject at G in the 30% stream band
      // (fixed at source in courses/engine.py, but a record claiming an unsat subject is wrong
      // whatever reads it). `gradedOnly` is the one rule; both lists go through it.
      localStorage.setItem(KEY_ALIRAN, JSON.stringify(gradedOnly(aliranSubjects, grades)))
      localStorage.setItem(KEY_ELEKTIF, JSON.stringify(gradedOnly(elektifSlots, grades)))
      // Save computed merit so backend uses the same value
      if (meritResult) {
        localStorage.setItem(KEY_MERIT, String(meritResult.finalMerit))
      }
      // ⚠ ASSERT THE EXAM TYPE AT COMPLETION, exactly as the STPM editor does (stpm-grades:227).
      // Without this, completing SPM results could not correct a wrong declaration: a student who
      // had tapped STPM could fill this form in perfectly, save, and still be declared STPM —
      // the sync would carry the stale value straight back. She would do the right thing,
      // completely, and stay broken with nothing on screen to explain it.
      localStorage.setItem(KEY_EXAM_TYPE, 'spm')
      localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'spm')
      markSpmSaved(sessionStorage)   // pre-U sprint: a confirmed STPM-to-SPM switch is now ready to send
      router.push('/onboarding/profile')
    }
  }

  return (
    <main className="min-h-screen bg-gradient-to-b from-primary-50 to-ground-0">
      <FlowHeader step={2} />

      {/* Content */}
      <div className={`container mx-auto ${PHONE_GUTTER} py-6 max-w-3xl md:py-8`}>
        <div className="text-center mb-6 md:mb-8">
          <h1 className="text-3xl font-bold text-ground-900 mb-3">
            {t('onboarding.gradesTitle')}
          </h1>
          <p className="text-ground-600">
            {t('onboarding.gradesSubtitleNew')}
          </p>
        </div>

        {/* Section 1: Select your Stream */}
        <div className="mb-6 md:mb-8">
          <div className="flex items-center gap-2 mb-3">
            <span className="w-6 h-6 bg-brand-fill text-brand-fill-ink rounded text-xs flex items-center justify-center font-bold">1</span>
            <h2 className="text-lg font-semibold text-ground-900">{t('onboarding.selectStream')}</h2>
          </div>
          <div className="grid grid-cols-3 gap-2">
            {STREAMS.map((s) => (
              <button
                key={s.id}
                onClick={() => handleStreamChange(s.id)}
                // Icon OVER the label on a phone (Mobile M2): side by side, the Tamil
                // "தொழில்நுட்பம்" filled its third of the row and pushed the icons out.
                className={`flex min-h-11 min-w-0 flex-col items-center justify-center gap-1 px-2 py-2 text-center rounded-xl text-sm font-medium break-words transition-all sm:flex-row sm:gap-2 sm:px-4 ${
                  stream === s.id
                    ? 'bg-brand-fill text-brand-fill-ink shadow-md'
                    : 'bg-ground-0 text-ground-700 border border-ground-200 shadow-sm hover:shadow-md hover:border-ground-300'
                }`}
              >
                <StreamIcon stream={s.id} active={stream === s.id} />
                {t('onboarding.' + s.id + 'Stream')}
              </button>
            ))}
          </div>
        </div>

        {/* Section 2: Core Subjects — button grid */}
        <div className="mb-6 md:mb-8">
          <div className="flex items-center gap-2 mb-1">
            <span className="w-6 h-6 bg-brand-fill text-brand-fill-ink rounded text-xs flex items-center justify-center font-bold">2</span>
            <h2 className="text-lg font-semibold text-ground-900">{t('onboarding.coreSubjects')}</h2>
          </div>
          <p className="text-sm text-ground-500 mb-4 ml-8">{t('onboarding.coreSubjectsCount')}</p>
          <div className={PHONE_ROWS}>
            {SPM_CORE_SUBJECTS.map((subject) => (
              <CoreSubjectGrade
                key={subject.id}
                label={getSubjectName(subject.id, 'ms')}
                value={grades[subject.id] || ''}
                onChange={(grade) => handleGradeChange(subject.id, grade)}
                onClear={() => handleGradeClear(subject.id)}
              />
            ))}
          </div>
        </div>

        {/* Section 3: Stream Subjects — compact dropdown rows */}
        <div className="mb-6 md:mb-8">
          <div className="flex items-center gap-2 mb-1">
            <span className="w-6 h-6 bg-brand-fill text-brand-fill-ink rounded text-xs flex items-center justify-center font-bold">3</span>
            <h2 className="text-lg font-semibold text-ground-900">
              {t('onboarding.streamSubjects')}
            </h2>
          </div>
          <p className="text-sm text-ground-500 mb-4 ml-8">{t('onboarding.pick4Stream')}</p>
          <div className={PHONE_ROWS}>
            {/* No stream chosen yet → say so, rather than offer four dropdowns with nothing in
                them. The pool is empty until Section 1 is answered (see `handleStreamChange`). */}
            {!stream && (
              <p className="py-2 text-sm text-ground-500 md:rounded-xl md:border-2 md:border-dashed md:border-ground-300 md:bg-ground-0 md:px-4 md:py-4">
                {t('onboarding.pickStreamFirst')}
              </p>
            )}
            {stream && aliranSubjects.map((subjectId, index) => (
              <CompactSubjectRow
                key={index}
                pool={streamPool}
                excludeIds={aliranSubjects.filter((_, i) => i !== index && aliranSubjects[i]).filter(Boolean)}
                selectedId={subjectId}
                onSubjectChange={(id) => handleAliranChange(index, id)}
                grade={subjectId ? grades[subjectId] || '' : ''}
                onGradeChange={(grade) => { if (subjectId) handleGradeChange(subjectId, grade) }}
                onRemove={() => { if (subjectId) handleGradeClear(subjectId); handleAliranChange(index, '') }}
              />
            ))}
          </div>
        </div>

        {/* Section 4: Elective Subjects — compact dropdown + add button */}
        <div className="mb-6 md:mb-8">
          <div className="flex items-center gap-2 mb-1">
            <span className="w-6 h-6 bg-brand-fill text-brand-fill-ink rounded text-xs flex items-center justify-center font-bold">4</span>
            <h2 className="text-lg font-semibold text-ground-900">{t('onboarding.electiveSubjects')}</h2>
          </div>
          <p className="text-sm text-ground-500 mb-4 ml-8">{t('onboarding.pickBest2Elective')}</p>
          <div className={PHONE_ROWS}>
            {elektifSlots.map((subjectId, index) => (
              <CompactSubjectRow
                key={index}
                pool={elektifPool}
                excludeIds={elektifSlots.filter((_, i) => i !== index && elektifSlots[i])}
                selectedId={subjectId}
                onSubjectChange={(id) => updateElektifSubject(index, id)}
                grade={subjectId ? grades[subjectId] || '' : ''}
                onGradeChange={(grade) => { if (subjectId) handleGradeChange(subjectId, grade) }}
                onRemove={() => removeElektifSlot(index)}
              />
            ))}
          </div>
          {/* Below the divided list, not in it: its dividers would restyle the dashed box (M4c review). */}
          {elektifSlots.length < MAX_SPM_ELECTIVES && (
            <button
              onClick={addElektifSlot}
              className={`${elektifSlots.length ? 'mt-2 md:mt-3 ' : ''}w-full py-3 rounded-xl border-2 border-dashed border-ground-300 text-ground-500 hover:border-primary-400 hover:text-primary-600 hover:shadow-sm transition-all text-sm font-medium`}
            >
              + {t('onboarding.addElective')}
            </button>
          )}
        </div>

        {/* Section 5: Co-curricular + Total Merit */}
        <div className="mb-6 md:mb-8">
          <div className="flex items-center gap-2 mb-1">
            <span className="w-6 h-6 bg-brand-fill text-brand-fill-ink rounded text-xs flex items-center justify-center font-bold">5</span>
            <h2 className="text-lg font-semibold text-ground-900">{t('onboarding.coqScore')}</h2>
          </div>
          <p className="text-sm text-ground-500 mb-4 ml-8">{t('onboarding.coqHint')}</p>

          <div className="md:rounded-2xl md:border md:border-ground-200 md:bg-ground-0 md:p-5 md:shadow-sm">
            <div className="flex items-center gap-6">
              {/* CoQ input — left */}
              <div className="flex-1">
                <div className="flex items-center gap-3">
                  <input
                    type="number" inputMode="decimal"
                    min="0"
                    max="10"
                    step="0.01"
                    value={coqInput}
                    onChange={(e) => handleCoqChange(e.target.value)}
                    placeholder="0.00"
                    className="w-28 px-3 py-2.5 border border-ground-300 rounded-lg text-sm bg-ground-0 focus:border-brand-shape focus:ring-1 focus:ring-brand-shape outline-none text-center font-medium"
                  />
                  <span className="text-sm text-ground-400">/ 10</span>
                </div>
              </div>

              {/* Total Merit — right */}
              {meritResult && (
                <div className="text-right">
                  <div className="text-xs text-ground-500 mb-1">{t('onboarding.meritTotal')}</div>
                  <div className="flex items-baseline gap-1 justify-end">
                    <span className="text-3xl font-bold text-ground-900">
                      {meritResult.finalMerit.toFixed(2)}
                    </span>
                    <span className="text-sm text-ground-400">/ 100</span>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Navigation */}
        <div className="flex justify-between items-center">
          <Link href="/onboarding/exam-type" className="px-6 py-3 text-ground-600 hover:text-ground-900">
            {t('common.back')}
          </Link>
          <button
            onClick={handleContinue}
            disabled={!coreComplete}
            className="btn-primary disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {t('common.continue')}
          </button>
        </div>

        {!coreComplete && (
          <p className="text-center text-sm text-ground-500 mt-4">
            {t('onboarding.enterAllCore')}
          </p>
        )}
      </div>
    </main>
  )
}

/** Rule 15 (Mobile M4c): each subject is a row divided by a hairline on a phone (the list is `PHONE_ROWS`);
 *  from `md` the white card it was. Its grade buttons and pickers are controls and keep their boxes. */
const SUBJECT_ROW = 'py-3 md:rounded-xl md:border md:border-ground-200 md:bg-ground-0 md:p-4 md:shadow-sm md:transition-shadow md:hover:shadow-md'
const COMPACT_ROW = 'py-2 md:rounded-xl md:border md:border-ground-200 md:bg-ground-0 md:p-3 md:shadow-sm md:transition-shadow md:hover:shadow-md'

/* Core Subject — button grid with checkmark and clear */
function CoreSubjectGrade({
  label,
  value,
  onChange,
  onClear,
}: {
  label: string
  value: string
  onChange: (grade: string) => void
  onClear: () => void
}) {
  const { t } = useT()
  return (
    <div className={SUBJECT_ROW}>
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          {value ? (
            <svg className="w-5 h-5 text-positive-700 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
          ) : (
            <div className="w-5 h-5 rounded-full border-2 border-ground-300 flex-shrink-0" />
          )}
          <span className="font-medium text-ground-900">{label}</span>
          <span className="text-critical-600 text-sm">*</span>
        </div>
        {value && (
          <button onClick={onClear} className="-my-2 -mr-2 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-ground-400 hover:bg-ground-50 hover:text-ground-600" aria-label={t('common.clear')}>
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        )}
      </div>
      {/* Desktop: 10 cols, Mobile: 5 cols (5+5 split) */}
      <div className="grid grid-cols-5 md:grid-cols-10 gap-1.5">
        {GRADE_OPTIONS.map((grade) => (
          <button
            key={grade}
            onClick={() => onChange(grade)}
            className={`h-11 md:h-9 rounded-lg text-xs font-medium transition-all ${
              value === grade
                ? 'bg-brand-fill text-brand-fill-ink shadow-md'
                : 'bg-ground-50 text-ground-700 shadow-sm hover:bg-ground-100 hover:shadow-md border border-ground-100'
            }`}
          >
            {grade}
          </button>
        ))}
      </div>
    </div>
  )
}

/* Compact subject row — dropdown + grade dropdown + remove */
function CompactSubjectRow({
  pool,
  excludeIds,
  selectedId,
  onSubjectChange,
  grade,
  onGradeChange,
  onRemove,
}: {
  pool: { id: string }[]
  excludeIds: string[]
  selectedId: string
  onSubjectChange: (id: string) => void
  grade: string
  onGradeChange: (grade: string) => void
  onRemove: () => void
}) {
  const { t } = useT()
  const excludeSet = new Set(excludeIds)
  const options = pool.filter((s) => !excludeSet.has(s.id))

  return (
    <div className={`flex items-center gap-2 ${COMPACT_ROW}`}>
      {/* Subject dropdown */}
      <select
        value={selectedId}
        onChange={(e) => onSubjectChange(e.target.value)}
        className="min-h-11 flex-1 min-w-0 px-3 py-2 border border-ground-300 rounded-lg text-sm bg-ground-0 focus:border-brand-shape focus:ring-1 focus:ring-brand-shape outline-none"
      >
        <option value="">{t('onboarding.selectSubject')}</option>
        {options.map((s) => (
          <option key={s.id} value={s.id}>{getSubjectName(s.id, 'ms')}</option>
        ))}
      </select>

      {/* Grade dropdown — styled as badge when selected */}
      {selectedId && (
        <select
          value={grade}
          onChange={(e) => onGradeChange(e.target.value)}
          className={`min-h-11 w-24 flex-shrink-0 px-3 py-2 rounded-lg text-sm font-medium border outline-none transition-all ${
            grade
              ? 'bg-primary-50 border-primary-200 text-primary-700'
              : 'bg-ground-50 border-ground-300 text-ground-500'
          }`}
        >
          <option value="">{t('onboarding.grade')}</option>
          {GRADE_OPTIONS.map((g) => (
            <option key={g} value={g}>{g}</option>
          ))}
        </select>
      )}

      {/* Remove button */}
      <button
        onClick={onRemove}
        className="-my-1 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-ground-400 hover:bg-ground-50 hover:text-critical-600"
        aria-label={t('common.remove')}
      >
        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    </div>
  )
}
