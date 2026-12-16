'use client'

import { useEffect, useState } from 'react'
import { useT } from '@/lib/i18n'
// TD-532: its `documentsTab.interviewBooking.*` words ride in this lazy chunk (LazyInterviewBookingPanel),
// never in the scholarship slice the first load of /scholarship/apply and /scholarship/application carries.
import '@/lib/messagesDocuments'
import { formatMyt, withinCutoff, interviewGracePassed, INTERVIEW_GRACE_HOURS } from '@/lib/interviewTime'
import {
  getInterview, bookInterviewSlot, cancelInterview, requestInterviewAlternatives,
  sendInterviewMessage,
  type InterviewSchedule,
} from '@/lib/api'

/** Student-facing "Your interview" panel: pick one of the reviewer's proposed
 *  times, then see the confirmed time + Google Meet link, with self-service
 *  reschedule/cancel up to a cutoff. Hidden until the reviewer proposes times
 *  (and entirely dark unless the feature flag is on). */
export default function InterviewBookingPanel({
  applicationId, token,
}: { applicationId: number; token: string | null }) {
  const { t } = useT()
  const [sched, setSched] = useState<InterviewSchedule | null>(null)
  const [picked, setPicked] = useState<number | null>(null)
  const [rescheduling, setRescheduling] = useState(false)
  const [confirmingCancel, setConfirmingCancel] = useState(false)
  const [requesting, setRequesting] = useState(false)
  const [note, setNote] = useState('')
  const [cancelReason, setCancelReason] = useState('')
  const [messaging, setMessaging] = useState(false)
  const [msgText, setMsgText] = useState('')
  const [msgSent, setMsgSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setErrorText] = useState('')
  // TD-1125: true while the shown error is the bad_slot refusal; cleared by any other error or clear.
  const [refused, setRefused] = useState(false)
  const setError = (msg: string) => { setErrorText(msg); setRefused(false) }

  useEffect(() => {
    if (!token) return
    let active = true
    getInterview(applicationId, { token })
      .then((s) => { if (active) setSched(s) })
      .catch(() => {})
    return () => { active = false }
  }, [applicationId, token])

  if (!sched || !sched.enabled || !token) return null
  // Nothing to show until the reviewer proposes times (and not booked/cancelled).
  // (TD-1125: unless a refusal message is waiting to be read, e.g. after a bad_slot reload left no times.)
  if (sched.status !== 'booked' && sched.status !== 'cancelled' && sched.slots.length === 0 && !error) return null

  const book = async (slotId: number) => {
    setBusy(true); setError('')
    try {
      setSched(await bookInterviewSlot(applicationId, slotId, { token }))
      setRescheduling(false); setPicked(null)
    } catch (e) {
      const code = (e as Error & { code?: string }).code
      setError(
        code === 'too_late' ? t('scholarship.application.interview.tooLateNote')
        : code === 'past_slot' ? t('scholarship.application.interview.slotPassed')
        : code === 'case_closed' ? t('documentsTab.interviewBooking.caseClosed')  // TD-532
        : code === 'bad_slot' ? t('documentsTab.interviewBooking.badSlot')  // TD-1125
        : t('scholarship.application.interview.error'))
      // TD-1125: the withdrawn time must leave the menu, so load the times again.
      if (code === 'bad_slot') {
        setRefused(true)
        setPicked(null)  // the time is gone; the Book button must wait for a new pick
        getInterview(applicationId, { token }).then(setSched).catch(() => {})
      }
    } finally { setBusy(false) }
  }

  const cancel = async () => {
    setBusy(true); setError('')
    try {
      setSched(await cancelInterview(applicationId, cancelReason, { token }))
      setCancelReason('')
    } catch (e) {
      setError((e as Error & { code?: string }).code === 'too_late'
        ? t('scholarship.application.interview.tooLateNote')
        : t('scholarship.application.interview.error'))
    } finally { setBusy(false) }
  }

  const requestAlt = async () => {
    setBusy(true); setError('')
    try {
      setSched(await requestInterviewAlternatives(applicationId, note, { token }))
      setRequesting(false); setNote('')
    } catch { setError(t('scholarship.application.interview.error')) }
    finally { setBusy(false) }
  }

  const sendMsg = async () => {
    if (!msgText.trim()) return
    setBusy(true); setError('')
    try {
      setSched(await sendInterviewMessage(applicationId, msgText, { token }))
      setMessaging(false); setMsgText(''); setMsgSent(true)
    } catch (e) {
      setError((e as Error & { code?: string }).code === 'rate_limited'
        ? t('scholarship.application.interview.msgRateLimited')
        : t('scholarship.application.interview.error'))
    } finally { setBusy(false) }
  }

  const cutoffH = sched.reschedule_cutoff_hours
  const locked = sched.status === 'booked' && withinCutoff(sched.start, cutoffH)
  // Once we're past the interview + the grace window, the interview is over: retire the
  // Join/reschedule/cancel card so a past interview stops looking upcoming.
  const over = sched.status === 'booked' && interviewGracePassed(sched.start, INTERVIEW_GRACE_HOURS)

  // Only offer slots whose time hasn't already passed — a past slot can't be booked
  // (book_slot → 'past_slot'), so it must never appear as a choice.
  const isFuture = (iso: string) => new Date(iso).getTime() > Date.now()
  const reschedulable = sched.slots.filter((s) => s.id !== sched.booked_slot_id && isFuture(s.start))
  const pickable = sched.slots.filter((s) => isFuture(s.start))
  // Any UI toggle clears a stale error (it lingered after "Keep my booked time" etc.).
  const toggleReschedule = () => { setError(''); setRescheduling((v) => !v) }

  return (
    <section className="mb-6 rounded-2xl border border-info-200 bg-info-50/40 p-5">
      <h2 className="text-lg font-semibold text-ground-900">{t('scholarship.application.interview.title')}</h2>

      {sched.status === 'booked' && over ? (
        <div className="mt-2">
          <p className="text-sm text-ground-700">{t('scholarship.application.interview.bookedPast')}:</p>
          <p className="mt-1 text-base font-semibold text-ground-900">{formatMyt(sched.start)}</p>
          <p className="mt-3 text-sm text-ground-700">{t('scholarship.application.interview.completedNote')}</p>
        </div>
      ) : sched.status === 'booked' ? (
        <div className="mt-2">
          <p className="text-sm text-ground-700">{t('scholarship.application.interview.booked')}:</p>
          <p className="mt-1 text-base font-semibold text-ground-900">{formatMyt(sched.start)}</p>
          {sched.meeting_url
            ? <a href={sched.meeting_url} target="_blank" rel="noreferrer"
                 className="mt-3 inline-block rounded-lg bg-brand-fill px-4 py-2 text-sm font-medium text-brand-fill-ink hover:bg-brand-fill-hover">
                {t('scholarship.application.interview.joinMeet')}
              </a>
            : <p className="mt-2 text-xs text-ground-500">{t('scholarship.application.interview.noLinkYet')}</p>}
          <p className="mt-3 text-xs text-ground-500">{t('scholarship.application.interview.parentsNote')}</p>

          {locked ? (
            <p className="mt-3 text-xs text-caution-700">{t('scholarship.application.interview.tooLateNote')}</p>
          ) : confirmingCancel ? (
            <div className="mt-3 rounded-lg border border-critical-200 bg-critical-50/60 p-3">
              <p className="text-sm text-ground-800">{t('scholarship.application.interview.cancelConfirm')}</p>
              <label className="mt-2 block text-xs font-medium text-ground-600">
                {t('scholarship.application.interview.cancelReasonLabel')}
              </label>
              <textarea value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} rows={2} maxLength={1000}
                placeholder={t('scholarship.application.interview.cancelReasonPlaceholder')}
                className="mt-1 w-full rounded-lg border border-ground-300 px-3 py-2 text-sm" />
              <div className="mt-2 flex flex-wrap items-center gap-3">
                <button type="button" onClick={cancel} disabled={busy}
                  className="rounded-lg bg-critical-fill px-3 py-1.5 text-sm font-medium text-critical-fill-ink hover:bg-critical-fill-hover disabled:opacity-50">
                  {t('scholarship.application.interview.cancelYes')}
                </button>
                <button type="button" onClick={() => { setError(''); setConfirmingCancel(false) }} disabled={busy}
                  className="text-sm text-ground-600 hover:text-ground-800">
                  {t('scholarship.application.interview.cancelKeep')}
                </button>
              </div>
            </div>
          ) : (
            <div className="mt-3 flex flex-wrap items-center gap-3">
              {reschedulable.length > 0 && (
                <button type="button" onClick={toggleReschedule}
                  className="text-sm text-primary-600 hover:underline">
                  {t(rescheduling
                    ? 'scholarship.application.interview.rescheduleKeep'
                    : 'scholarship.application.interview.reschedule')}
                </button>
              )}
              <button type="button" onClick={() => { setError(''); setConfirmingCancel(true) }} disabled={busy}
                className="text-sm text-ground-500 hover:text-critical-600 disabled:opacity-50">
                {t('scholarship.application.interview.cancelInterview')}
              </button>
            </div>
          )}

          {rescheduling && (
            <ul className="mt-3 space-y-2">
              {reschedulable.map((s) => (
                <li key={s.id}>
                  <button type="button" onClick={() => book(s.id)} disabled={busy}
                    className="w-full rounded-lg border border-ground-300 bg-ground-0 px-3 py-2 text-left text-sm hover:border-info-400 disabled:opacity-50">
                    {formatMyt(s.start)}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : sched.status === 'cancelled' ? (
        <p className="mt-2 text-sm text-caution-700">{t('scholarship.application.interview.cancelledNote')}</p>
      ) : (
        <div className="mt-2">
          {pickable.length > 0 ? (
            <>
              {/* ⚠ "about 30 minutes" was written into the sentence. The length is the
                  organisation's now and rides on this same payload, so the promise is made
                  from the value the calendar invitation will actually carry. */}
              <p className="text-sm text-ground-700">
                {t('scholarship.application.interview.pickIntro', {
                  minutes: String(sched.interview_duration_min ?? 30),
                })}
              </p>
              <ul className="mt-3 space-y-2">
                {pickable.map((s) => (
                  <li key={s.id}>
                    <label className="flex items-center gap-3 rounded-lg border border-ground-300 bg-ground-0 px-3 py-2 text-sm hover:border-info-400">
                      <input type="radio" name="slot" checked={picked === s.id}
                        onChange={() => { setError(''); setPicked(s.id) }} className="accent-info-600" />
                      <span>{formatMyt(s.start)}</span>
                    </label>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-ground-500">{t('scholarship.application.interview.parentsNote')}</p>
              <button type="button" disabled={busy || picked == null}
                onClick={() => picked != null ? book(picked) : setError(t('scholarship.application.interview.selectFirst'))}
                className="mt-3 rounded-lg bg-brand-fill px-4 py-2 text-sm font-medium text-brand-fill-ink hover:bg-brand-fill-hover disabled:opacity-50">
                {t('scholarship.application.interview.book')}
              </button>
            </>
          ) : refused ? null  // TD-1125: the withdrawn-time line below says it all
          : (
            <p className="text-sm text-caution-700">{t('scholarship.application.interview.allPassed')}</p>
          )}

          {/* "None of these work" — request other times (notifies the interviewer). */}
          {sched.alternatives_requested ? (
            <p className="mt-4 rounded-lg bg-ground-0/70 px-3 py-2 text-xs text-ground-600">
              {t('scholarship.application.interview.altRequested')}
            </p>
          ) : requesting ? (
            <div className="mt-4 space-y-2">
              <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={1000}
                placeholder={t('scholarship.application.interview.altNotePlaceholder')}
                className="w-full rounded-lg border border-ground-300 px-3 py-2 text-sm" />
              <div className="flex items-center gap-3">
                <button type="button" onClick={requestAlt} disabled={busy}
                  className="rounded-lg bg-ground-800 px-3 py-1.5 text-sm font-medium text-white hover:bg-ground-900 disabled:opacity-50">
                  {t('scholarship.application.interview.altSubmit')}
                </button>
                <button type="button" onClick={() => { setRequesting(false); setNote('') }}
                  className="text-sm text-ground-500 hover:text-ground-700">
                  {t('scholarship.application.interview.altCancel')}
                </button>
              </div>
            </div>
          ) : (
            <button type="button" onClick={() => { setError(''); setRequesting(true) }}
              className="mt-4 block text-sm text-primary-600 hover:underline">
              {t('scholarship.application.interview.altAsk')}
            </button>
          )}
        </div>
      )}

      {/* Message your interviewer — the always-open channel. Deliberately rendered in
          EVERY state (proposed / booked / locked-inside-cutoff / cancelled): when
          reschedule and cancel are closed, this is how "I'm running late" or "I'm
          sick" still reaches the interviewer — even an hour before the call. */}
      <div className="mt-4 border-t border-info-100 pt-3">
        {msgSent && !messaging && (
          <p className="mb-2 rounded-lg bg-ground-0/70 px-3 py-2 text-xs text-ground-600">
            {t('scholarship.application.interview.msgSent')}
          </p>
        )}
        {messaging ? (
          <div className="space-y-2">
            <p className="text-xs text-ground-600">{t('scholarship.application.interview.msgIntro')}</p>
            <textarea value={msgText} onChange={(e) => setMsgText(e.target.value)} rows={2} maxLength={1000}
              placeholder={t('scholarship.application.interview.msgPlaceholder')}
              className="w-full rounded-lg border border-ground-300 px-3 py-2 text-sm" />
            <div className="flex items-center gap-3">
              <button type="button" onClick={sendMsg} disabled={busy || !msgText.trim()}
                className="rounded-lg bg-ground-800 px-3 py-1.5 text-sm font-medium text-white hover:bg-ground-900 disabled:opacity-50">
                {t('scholarship.application.interview.msgSend')}
              </button>
              <button type="button" onClick={() => { setMessaging(false); setMsgText('') }}
                className="text-sm text-ground-500 hover:text-ground-700">
                {t('scholarship.application.interview.altCancel')}
              </button>
            </div>
          </div>
        ) : (
          <button type="button" onClick={() => { setError(''); setMessaging(true) }}
            className="block text-sm text-primary-600 hover:underline">
            {t('scholarship.application.interview.msgAsk')}
          </button>
        )}
      </div>

      {error && <p className="mt-2 text-xs text-critical-600">{error}</p>}
    </section>
  )
}
