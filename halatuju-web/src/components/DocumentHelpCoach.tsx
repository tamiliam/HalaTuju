'use client'

import { useEffect, useState, type ReactNode } from 'react'
import Link from 'next/link'
import { getDocumentHelp, type ApplicantDocument } from '@/lib/api'
import { shouldShowCoach, fallbackKeyFor, helpSignal, readHelpCache, writeHelpCache, wantsSample } from '@/lib/documentHelp'
import { DocSample } from '@/components/DocSample'

// Shared presentational shell for the document coach — the per-document coach and the
// per-earner income-cluster coach both render through this, so they look identical.
// The PERSONA label is parameterised: pre-consent it's "Cikgu Gopal" (the default,
// tolerant helper); the Action Centre passes the "Cikgu Guna" label (the details-check
// persona), so the student sees who is speaking shifts with the stage.
export function CoachCard({
  t,
  loading,
  body,
  children,
  coachLabelKey = 'scholarship.docs.help.coachLabel',
}: {
  t: (key: string) => string
  loading: boolean
  body: string
  children?: ReactNode
  coachLabelKey?: string
}) {
  return (
    <div className="mt-2 flex gap-2.5 rounded-xl bg-primary-50 ring-1 ring-primary-100 p-3">
      {/* Friendly mentor icon — distinct from the amber warning above. */}
      <div
        aria-hidden
        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-fill text-brand-fill-ink"
      >
        <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 14l9-5-9-5-9 5 9 5z" />
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 14v6m-5-9v4a5 5 0 0010 0v-4" />
        </svg>
      </div>
      <div className="min-w-0">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-primary-700">
          {t(coachLabelKey)}
        </p>
        {loading ? (
          <div className="mt-1.5 space-y-1.5" aria-hidden>
            <div className="h-2.5 w-48 max-w-full animate-pulse rounded bg-primary-100" />
            <div className="h-2.5 w-32 max-w-full animate-pulse rounded bg-primary-100" />
          </div>
        ) : (
          <p className="mt-0.5 text-sm leading-relaxed text-primary-900/90 whitespace-pre-line">{body}</p>
        )}
        {children}
      </div>
    </div>
  )
}

// "Cikgu Gopal" — a warm helper note shown beneath a document's amber/grey chip.
// Proactive (fires when there's a soft problem), never a chat box. Reacts to the
// already-decided verdict; degrades to pre-written i18n copy when the AI is off.
export default function DocumentHelpCoach({
  doc,
  token,
  t,
  lang,
  coachLabelKey,
}: {
  doc: ApplicantDocument
  token: string | null
  t: (key: string) => string
  lang: string
  coachLabelKey?: string
}) {
  const show = shouldShowCoach(doc)
  const [status, setStatus] = useState<'loading' | 'ai' | 'fallback' | 'none'>('loading')
  const [message, setMessage] = useState('')
  const [verdict, setVerdict] = useState<string | undefined>(undefined)
  const [gradeDiffs, setGradeDiffs] = useState<{ subject: string; typed: string; slip: string }[]>([])
  const [extraSubjects, setExtraSubjects] = useState<string[]>([])   // request #62, served

  // Cache key: the per-language verdict signal. Only a (re-)upload changes the signal,
  // so a plain page reload reuses the stored advice — Gopal sticks, never re-pops.
  const cacheSignal = `${helpSignal(doc)}|${lang}`

  useEffect(() => {
    if (!show) return
    if (!token) {
      setStatus('none')   // nothing to fetch with: end the shimmer rather than leave it loading
      return
    }
    // Advice STICKS: if we already have advice for this exact signal, reuse it — no
    // re-fetch, no re-pop on a plain reload. Gopal re-fires only after a real upload.
    const cached = readHelpCache(doc.id, cacheSignal)
    if (cached) {
      setVerdict(cached.verdict)
      setMessage(cached.message)
      setStatus(cached.source)
      setGradeDiffs(cached.gradeDiffs ?? [])
      setExtraSubjects(cached.extraSubjects ?? [])
      return
    }
    let cancelled = false
    setStatus('loading')
    getDocumentHelp(doc.id, lang, { token })
      .then((r) => {
        if (cancelled) return
        const diffs = r.grade_diffs ?? []
        const extra = r.extra_subjects ?? []
        const next =
          r.source === 'ai' && r.message
            ? { source: 'ai' as const, message: r.message, verdict: r.verdict, gradeDiffs: diffs, extraSubjects: extra }
            : r.source === 'none'
              ? { source: 'none' as const, message: '', verdict: r.verdict, gradeDiffs: diffs, extraSubjects: extra }
              : { source: 'fallback' as const, message: '', verdict: r.verdict, gradeDiffs: diffs, extraSubjects: extra }
        setVerdict(next.verdict)
        setMessage(next.message)
        setStatus(next.source)
        setGradeDiffs(diffs)
        setExtraSubjects(extra)
        writeHelpCache(doc.id, cacheSignal, next)
      })
      .catch(() => {
        if (!cancelled) setStatus('fallback')
      })
    return () => {
      cancelled = true
    }
  }, [show, token, doc.id, lang, cacheSignal])

  if (!show || status === 'none') return null

  const body = status === 'ai' ? message : t(fallbackKeyFor(verdict))
  const loading = status === 'loading'

  return (
    <CoachCard t={t} loading={loading} body={body} coachLabelKey={coachLabelKey}>
      {/* Direct path to the profile when the fix lives there:
          - IC name mismatch → edit the typed NAME (it may be a typo).
          - Slip subjects/grades disagree → the slip is authoritative, so update the
            PROFILE results to match it. (A wrong-file slip name mismatch gets NO
            profile link — the fix is to re-upload your own slip, not edit anything.) */}
      {!loading && verdict === 'name_mismatch' && (
        <Link
          href="/profile"
          className="mt-1.5 inline-flex items-center gap-1 text-sm font-semibold text-primary-700 underline underline-offset-2 hover:text-primary-800"
        >
          {t('scholarship.docs.help.editProfileName')}
          <span aria-hidden>→</span>
        </Link>
      )}
      {/* Name the exact subject(s) that differ, so the student isn't left hunting: e.g.
          "KIMIA: you entered G, but your slip shows E." */}
      {!loading && verdict === 'slip_grade_mismatch' && gradeDiffs.length > 0 && (
        <ul className="mt-1.5 space-y-0.5">
          {gradeDiffs.map((d) => (
            <li key={d.subject} className="text-sm text-ground-800">
              {t('scholarship.docs.help.gradeDiff')
                .replace('{subject}', d.subject)
                .replace('{typed}', d.typed)
                .replace('{slip}', d.slip)}
            </li>
          ))}
        </ul>
      )}
      {/* Request #62: name each entered subject the slip does not show — "please check", never
          "you are wrong" (the server serves the list; missing and extra can both be true). */}
      {!loading && extraSubjects.length > 0 && (
        <ul className="mt-1.5 space-y-0.5">
          {extraSubjects.map((s) => (
            <li key={s} className="text-sm text-ground-800">
              {t('scholarship.docs.help.extraSubject').replace('{subject}', s)}
            </li>
          ))}
        </ul>
      )}
      {!loading &&
        (verdict === 'slip_grade_mismatch' ||
          verdict === 'slip_subjects_missing' ||
          verdict === 'slip_subjects_extra' ||
          verdict === 'slip_grade_uncertain') && (
          <Link
            href="/onboarding/grades"
            className="mt-1.5 inline-flex items-center gap-1 text-sm font-semibold text-primary-700 underline underline-offset-2 hover:text-primary-800"
          >
            {t('scholarship.docs.help.adjustGrades')}
            <span aria-hidden>→</span>
          </Link>
        )}
      {/* H9: when the student is struggling with the file itself, show what a good one looks like. */}
      {!loading && wantsSample(verdict) && (
        <div className="mt-1">
          <DocSample docType={doc.doc_type} kind={doc.results_kind} />
        </div>
      )}
    </CoachCard>
  )
}
