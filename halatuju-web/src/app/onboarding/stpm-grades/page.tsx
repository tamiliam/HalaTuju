'use client'

import { useState, useEffect, useMemo } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { useT } from '@/lib/i18n'
import FlowHeader from '@/components/FlowHeader'
import { PHONE_GUTTER, PHONE_ROWS } from '@/lib/phoneSection'   // rule 15 (Mobile M4c)
import StpmSubjectRow, { StpmCountTag } from '@/components/StpmSubjectRow'
import { MUET_BANDS } from '@/lib/subjects'
import { STPM_SUBJECTS, STPM_GRADES, deriveStpmStream, stpmSlotsFromSaved } from '@/lib/stpmResultsSubjects'
import { useSavedResultsReady } from '@/lib/auth-context'
import { calculateCgpa, type StpmCgpaResult } from '@/lib/api'
import SpmResultsBlock, { useSpmResultsBlock } from '@/components/SpmResultsBlock'
import { keepOneHigherLocally } from '@/lib/resultsLocal'
import { KEY_STPM_STREAM, KEY_STPM_GRADES, KEY_MUET_BAND, KEY_KOKO_SCORE, KEY_STPM_KOKO_CONFIRMED, KEY_STPM_CGPA, KEY_EXAM_TYPE, KEY_RESULTS_EXAM_TYPE } from '@/lib/storage'
import { forgetSpmSwitch } from '@/lib/resultsSwitch'
import { markTertiaryCompleted } from '@/lib/heldResultsLocal'
import { setOnboardingReturn } from '@/lib/scholarship'

type Stream = 'science' | 'arts'

export default function StpmGradesPage() {
  const router = useRouter()
  const { t } = useT()

  const [stream, setStream] = useState<Stream | null>(null)
  const [stpmGrades, setStpmGrades] = useState<Record<string, string>>({ PA: '' })
  const [selectedSubjects, setSelectedSubjects] = useState<string[]>(['', '', ''])
  const [electiveSubject, setElectiveSubject] = useState('')
  const [showElective, setShowElective] = useState(false)
  const [muetBand, setMuetBand] = useState<number | null>(null)
  const [kokoScore, setKokoScore] = useState<string>('')
  // The SPM results block (Section 4) — its state, rebuild and storage are the shared block's.
  const spm = useSpmResultsBlock()

  // Data Safety S1 v2: the saved results are read ONCE, the SPM results page's way — but only once
  // this browser's cache holds the server's copy (`useSavedResultsReady`). Opened from a link or a
  // refresh, the page used to read an empty cache before the profile arrived and stay empty. Until
  // `loaded`, the page shows a loading line, so the read can never overwrite what the student types.
  const savedReady = useSavedResultsReady()
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    if (!savedReady || loaded) return
    let saved: Record<string, string> = {}
    try { saved = JSON.parse(localStorage.getItem(KEY_STPM_GRADES) || '{}') || {} } catch { /* malformed */ }
    const keys = Object.keys(saved).filter(k => saved[k])
    // The stream is stored only by this page's own save; with none, it comes from the subjects.
    const savedStream = localStorage.getItem(KEY_STPM_STREAM)
    const s: Stream | null = savedStream === 'science' || savedStream === 'arts' ? savedStream : deriveStpmStream(keys)
    setStream(s)
    if (keys.length > 0) {
      setStpmGrades(prev => ({ ...prev, ...saved }))
      // Every saved subject gets a slot, a mixed set included (`stpmSlotsFromSaved`).
      const slots = stpmSlotsFromSaved(keys, s)
      setSelectedSubjects(slots.main)
      if (slots.elective) { setElectiveSubject(slots.elective); setShowElective(true) }
    }
    const savedMuet = localStorage.getItem(KEY_MUET_BAND)
    if (savedMuet) setMuetBand(parseInt(savedMuet))
    const savedKoko = localStorage.getItem(KEY_KOKO_SCORE)
    if (savedKoko) setKokoScore(savedKoko)
    setLoaded(true)
  }, [savedReady, loaded])

  // Stream-specific subjects for the 3 main slots
  const streamSubjects = useMemo(() => {
    if (!stream) return []
    return STPM_SUBJECTS.filter(
      s => s.stream === stream || s.stream === 'both'
    ).sort((a, b) => a.name.localeCompare(b.name))
  }, [stream])

  // All non-PA subjects for the elective slot (any stream)
  const allOptionalSubjects = useMemo(() => {
    return STPM_SUBJECTS.filter(s => s.id !== 'PA').sort((a, b) => a.name.localeCompare(b.name))
  }, [])

  const handleStreamChange = (newStream: Stream) => {
    setStream(newStream)
    // Clear subject selections when stream changes
    setSelectedSubjects(['', '', ''])
    setElectiveSubject('')
    setStpmGrades({ PA: stpmGrades.PA || '' })
  }

  const handleSubjectChange = (index: number, newId: string) => {
    const oldId = selectedSubjects[index]
    if (oldId) {
      setStpmGrades(prev => {
        const next = { ...prev }
        delete next[oldId]
        return next
      })
    }
    setSelectedSubjects(prev => prev.map((s, i) => i === index ? newId : s))
  }

  const handleElectiveChange = (newId: string) => {
    if (electiveSubject) {
      setStpmGrades(prev => {
        const next = { ...prev }
        delete next[electiveSubject]
        return next
      })
    }
    setElectiveSubject(newId)
  }

  const handleStpmGradeChange = (subjectId: string, grade: string) => {
    setStpmGrades(prev => ({ ...prev, [subjectId]: grade }))
  }

  // STPM CGPA sprint C2 (owner ruling 2026-10-28): the CGPA is the PNGK the SERVER works out from the
  // grades (Pengajian Am + best three, never typed), and the merit is SEPARATE — 0.9 x PNGK + 0.04 x
  // koko, so co-curriculum stays in merit. Both come from `/calculate/cgpa/`; nothing is derived here.
  const [calc, setCalc] = useState<StpmCgpaResult | null>(null)

  // The co-curriculum score, 0-10, or null when blank or out of range (the merit needs one).
  const kokoNum = kokoScore.trim() === '' ? NaN : Number(kokoScore)
  const koko = Number.isFinite(kokoNum) && kokoNum >= 0 && kokoNum <= 10 ? kokoNum : null

  useEffect(() => {
    const gradesWithValues = Object.fromEntries(
      Object.entries(stpmGrades).filter(([, v]) => v !== '')
    )
    if (Object.keys(gradesWithValues).length === 0) {
      setCalc(null)
      return
    }

    const timer = setTimeout(async () => {
      try {
        setCalc(await calculateCgpa(gradesWithValues, koko))
      } catch {
        // Silently fail
      }
    }, 400)

    return () => clearTimeout(timer)
  }, [stpmGrades, koko])

  const gradedSubjects = Object.entries(stpmGrades).filter(([, v]) => v !== '')
  const cgpa = calc?.cgpa ?? null
  // PA + three graded subjects (the PNGK needs them), a co-curriculum score, and the server's PNGK.
  const isComplete = stpmGrades.PA !== '' && stpmGrades.PA !== undefined
    && gradedSubjects.length >= 4
    && koko !== null
    && cgpa !== null
    && muetBand !== null
    && stream !== null
    && spm.complete          // D4 (third results route S2b): the SPM results block is REQUIRED

  const handleContinue = () => {
    if (!isComplete) return
    const cleanGrades = Object.fromEntries(
      Object.entries(stpmGrades).filter(([, v]) => v !== '')
    )
    localStorage.setItem(KEY_STPM_STREAM, stream!)
    localStorage.setItem(KEY_STPM_GRADES, JSON.stringify(cleanGrades))
    localStorage.setItem(KEY_STPM_CGPA, String(cgpa))
    localStorage.setItem(KEY_MUET_BAND, String(muetBand))
    localStorage.setItem(KEY_KOKO_SCORE, String(koko))
    localStorage.setItem(KEY_STPM_KOKO_CONFIRMED, '1')   // C4: the student saved it here — the sync says so
    spm.save()
    localStorage.setItem(KEY_EXAM_TYPE, 'stpm')
    // Completed, so it is a RESULT and not merely a selection — see results_exam_type.
    localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'stpm')
    markTertiaryCompleted(localStorage)   // round 2: newer than a switch to SPM, so it is kept
    forgetSpmSwitch(sessionStorage)   // pre-U sprint: completing STPM cancels a pending switch to SPM
    // One higher qualification at a time (S3a, D11/D13): the server clears the third route's too.
    keepOneHigherLocally('stpm', localStorage)
    // TD-706 review round 1: sent here by the STPM quiz on its way back to the scholarship form.
    // The profile step still runs (it saves the grades to the server), then its return marker sends
    // the student back to the quiz, which returns to the form. Only the literal 'application' is
    // honoured, mapped to a fixed path; the query value is never used as a URL.
    if (new URLSearchParams(window.location.search).get('return') === 'application') {
      setOnboardingReturn('/stpm/quiz?return=application')
    }
    router.push('/onboarding/profile')
  }

  // All currently selected subject IDs (for filtering dropdowns)
  const allSelected = [...selectedSubjects, electiveSubject].filter(Boolean)

  // Whether a graded subject counts towards the PNGK — the server's `counted` list (mock approved
  // 2026-10-28). Nothing is shown until there is a PNGK; ungraded rows show nothing.
  const countTag = (id: string) => {
    if (cgpa === null || !stpmGrades[id]) return null
    const counts = calc?.counted?.includes(id)   // optional: an API answering before C2 has no list
    return <StpmCountTag testId={`count-${id}`} kind={id === 'PA' ? 'always' : counts ? 'counted' : 'notCounted'} />
  }

  const gradeCls = (graded: boolean) => `min-h-11 w-24 flex-shrink-0 px-2 py-2 rounded-lg text-sm font-medium border outline-none transition-all ${
    graded ? 'bg-primary-50 border-primary-200 text-primary-700' : 'bg-ground-50 border-ground-300 text-ground-500'}`
  const gradeSelect = (id: string) => (
    <select value={stpmGrades[id] || ''} onChange={(e) => handleStpmGradeChange(id, e.target.value)}
      className={gradeCls(!!stpmGrades[id])}>
      <option value="">{t('onboarding.stpmGrade')}</option>
      {STPM_GRADES.map(g => <option key={g} value={g}>{g}</option>)}
    </select>
  )
  const subjectCls = 'min-h-11 w-full min-w-0 px-3 py-2 border border-ground-300 rounded-lg text-sm bg-ground-0 focus:border-brand-shape focus:ring-1 focus:ring-brand-shape outline-none'

  // S1 v2: nothing to type into until the saved results are on the page.
  if (!loaded || !spm.loaded) {
    return (
      <main className="min-h-dvh bg-gradient-to-b from-primary-50 to-ground-0">
        <FlowHeader step={2} />
        <p role="status" className="py-12 text-center text-sm text-ground-500">{t('common.loading')}</p>
      </main>
    )
  }

  return (
    <main className="min-h-screen bg-gradient-to-b from-primary-50 to-ground-0">
      <FlowHeader step={2} />

      <div className={`container mx-auto ${PHONE_GUTTER} py-6 max-w-3xl md:py-8`}>
        <div className="text-center mb-6 md:mb-8">
          <h1 className="text-3xl font-bold text-ground-900 mb-3">
            {t('onboarding.stpmGradesTitle')}
          </h1>
          <p className="text-ground-600">
            {t('onboarding.stpmGradesSubtitle')}
          </p>
        </div>

        {/* Section 0: Stream Selection */}
        <div className="mb-6 md:mb-8">
          <div className="flex items-center gap-2 mb-4">
            <span className="w-6 h-6 bg-brand-fill text-brand-fill-ink rounded text-xs flex items-center justify-center font-bold">1</span>
            <h2 className="text-lg font-semibold text-ground-900">{t('onboarding.stpmStream')}</h2>
          </div>
          <div className="flex gap-3">
            {(['science', 'arts'] as Stream[]).map(s => (
              <button
                key={s}
                onClick={() => handleStreamChange(s)}
                className={`flex-1 py-3 px-4 rounded-xl text-sm font-medium transition-all ${
                  stream === s
                    ? 'bg-brand-fill text-brand-fill-ink shadow-md'
                    : 'bg-ground-0 text-ground-700 border border-ground-200 hover:bg-ground-50'
                }`}
              >
                {s === 'science' ? t('onboarding.stpmScience') : t('onboarding.stpmArts')}
              </button>
            ))}
          </div>
        </div>

        {/* Section 1: STPM Subjects & Grades */}
        {stream && (
          <div className="mb-6 md:mb-8">
            <div className="flex items-center gap-2 mb-1">
              <span className="w-6 h-6 bg-brand-fill text-brand-fill-ink rounded text-xs flex items-center justify-center font-bold">2</span>
              <h2 className="text-lg font-semibold text-ground-900">{t('onboarding.stpmSubjects')}</h2>
            </div>
            <p className="text-sm text-ground-500 mb-4 ml-8">{t('onboarding.stpmSubjectsHint')}</p>

            <div className={PHONE_ROWS}>
              {/* PA — compulsory. Rows restack on a phone (StpmSubjectRow, Mobile M2). */}
              <StpmSubjectRow
                subject={
                  <span className="flex items-center gap-2">
                    <svg className="w-4 h-4 text-primary-600 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                    </svg>
                    <span className="font-medium text-ground-900">Pengajian Am</span>
                    <span className="text-critical-600 text-xs">*</span>
                  </span>
                }
                grade={gradeSelect('PA')}
                tag={countTag('PA')}
              />

              {/* 3 stream-specific subject slots */}
              {selectedSubjects.map((subjectId, index) => (
                <StpmSubjectRow key={`stream-${index}`}
                  subject={
                    <select value={subjectId} onChange={(e) => handleSubjectChange(index, e.target.value)} className={subjectCls}>
                      <option value="">{t('onboarding.stpmSelectSubject')}</option>
                      {/* S1 v2: a saved subject from the other stream is still offered in its own
                          slot, so it shows rather than a blank (a mixed set, a derived stream). */}
                      {subjectId && !streamSubjects.some(s => s.id === subjectId) && (
                        <option value={subjectId}>{STPM_SUBJECTS.find(s => s.id === subjectId)?.name ?? subjectId}</option>
                      )}
                      {streamSubjects
                        .filter(s => !allSelected.includes(s.id) || s.id === subjectId)
                        .map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                  }
                  grade={subjectId ? gradeSelect(subjectId) : undefined}
                  tag={subjectId ? countTag(subjectId) : undefined}
                  onRemove={() => handleSubjectChange(index, '')}
                />
              ))}

              {/* Elective slot — click to add (the add button sits BELOW the divided list: a list's
                  dividers restyle every child, and the button must keep its dashed box, M4c review). */}
              {showElective && (
                <StpmSubjectRow dashed
                  subject={
                    <select value={electiveSubject} onChange={(e) => handleElectiveChange(e.target.value)} className={subjectCls}>
                      <option value="">{t('onboarding.stpmElective')}</option>
                      {allOptionalSubjects
                        .filter(s => !allSelected.includes(s.id) || s.id === electiveSubject)
                        .map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                  }
                  grade={electiveSubject ? gradeSelect(electiveSubject) : undefined}
                  tag={electiveSubject ? countTag(electiveSubject) : undefined}
                  onRemove={() => { handleElectiveChange(''); setShowElective(false) }}
                />
              )}
            </div>
            {!showElective && (
              <button
                onClick={() => setShowElective(true)}
                className="mt-2 md:mt-3 w-full py-3 rounded-xl border-2 border-dashed border-ground-300 text-ground-500 hover:border-primary-400 hover:text-primary-600 hover:shadow-sm transition-all text-sm font-medium"
              >
                + {t('onboarding.addElective')}
              </button>
            )}
          </div>
        )}

        {/* Section 2: MUET + Co-curriculum + CGPA */}
        <div className="mb-6 md:mb-8">
          <div className="flex items-center gap-2 mb-1">
            <span className="w-6 h-6 bg-brand-fill text-brand-fill-ink rounded text-xs flex items-center justify-center font-bold">3</span>
            <h2 className="text-lg font-semibold text-ground-900">{t('onboarding.muetBand')}</h2>
          </div>
          <p className="text-sm text-ground-500 mb-4 ml-8">{t('onboarding.muetHint')}</p>

          {/* Rule 15 (Mobile M4c): plain on a phone, the white card from md. */}
          <div className="md:rounded-2xl md:border md:border-ground-200 md:bg-ground-0 md:p-5 md:shadow-sm">
            {/* MUET band pills */}
            <div className="mb-5">
              <label className="text-sm font-medium text-ground-700 mb-2 block">MUET</label>
              <div className="flex gap-2 flex-wrap">
                {MUET_BANDS.map(band => (
                  <button
                    key={band}
                    onClick={() => setMuetBand(band)}
                    className={`w-11 h-11 rounded-lg text-sm font-medium transition-all ${
                      muetBand === band
                        ? 'bg-brand-fill text-brand-fill-ink shadow-md'
                        : 'bg-ground-50 text-ground-700 border border-ground-200 hover:bg-ground-100'
                    }`}
                  >
                    {band}
                  </button>
                ))}
              </div>
            </div>

            {/* Co-curriculum score */}
            <div className="mb-5">
              <label className="text-sm font-medium text-ground-700 mb-2 block">
                {t('onboarding.kokoScore')}
              </label>
              <input
                type="number"
                min="0"
                max="10"
                step="0.01"
                value={kokoScore}
                onChange={(e) => setKokoScore(e.target.value)}
                placeholder="0.00 – 10.00"
                className="min-h-11 md:min-h-0 w-32 px-3 py-2 border border-ground-300 rounded-lg text-sm bg-ground-0 focus:border-brand-shape focus:ring-1 focus:ring-brand-shape outline-none"
              />
              <p className="text-xs text-ground-400 mt-1">{t('onboarding.kokoHint')}</p>
            </div>

            {/* The CGPA (PNGK) and the merit, SEPARATELY (owner ruling 2026-10-28) */}
            {gradedSubjects.length > 0 && (
              <div className="border-t pt-4 space-y-4">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <div className="text-xs text-ground-500">{t('onboarding.stpmCgpaLabel')}</div>
                    <div className="text-xs text-ground-400">{t('onboarding.stpmCgpaFormula')}</div>
                  </div>
                  <div className="text-right">
                    <div className="flex items-baseline gap-1 justify-end">
                      <span data-testid="stpm-cgpa" className={`text-3xl font-bold ${cgpa === null ? 'text-ground-400' : 'text-ground-900'}`}>
                        {cgpa === null ? '—' : cgpa.toFixed(2)}
                      </span>
                      {cgpa !== null && <span className="text-sm text-ground-400">/ 4.00</span>}
                    </div>
                    <div className="text-xs text-ground-400 mt-0.5">
                      {t(cgpa === null ? 'onboarding.stpmCgpaNotYet' : 'onboarding.stpmCgpaCheck')}
                    </div>
                  </div>
                </div>
                {cgpa === null && (
                  <p className="text-sm rounded-lg px-3 py-2 bg-caution-50 text-caution-700">{t('onboarding.stpmCgpaNeedMore')}</p>
                )}
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <div className="text-xs text-ground-500">{t('onboarding.meritLabel')}</div>
                    <div className="text-xs text-ground-400">{t('onboarding.cgpaFormula')}</div>
                  </div>
                  <span data-testid="stpm-merit" className="text-2xl font-bold text-ground-900">
                    {calc?.merit_percent == null ? '—' : calc.merit_percent.toFixed(2)}
                  </span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Section 4: SPM results — the shared block (third results route S2b), REQUIRED (D4) */}
        <SpmResultsBlock block={spm} step={4} />

        {/* Navigation */}
        <div className="flex justify-between items-center">
          <Link href="/onboarding/exam-type" className="px-6 py-3 text-ground-600 hover:text-ground-900">
            {t('common.back')}
          </Link>
          <button
            onClick={handleContinue}
            disabled={!isComplete}
            className="btn-primary disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {t('common.continue')}
          </button>
        </div>

      </div>
    </main>
  )
}
