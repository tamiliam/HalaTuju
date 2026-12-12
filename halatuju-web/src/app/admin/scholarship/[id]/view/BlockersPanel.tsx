'use client'

/**
 * BLOCKERS — exactly what this student still owes, in the OFFICER's voice, plus the org-admin's
 * manual "you haven't submitted yet" reminder.
 *
 * ⚠ Lifted out of `view.tsx` whole at code health H14.
 *
 * Request #90 P2d2 (key doc v1.2 "The Blockers box", mock v2): under "Still needed before consent"
 * the box lists the unfinished form steps by name ("All done." when none), then the documents:
 * one sentence per red band naming the red cards ("See the cards"), then the gate's own income lines
 * (until the gate sends the Income card's codes; see `lib/blockers.ts`). No "stuck at" line.
 */
import {
  showsBlockerBox,
  groupBlockers,
  formStepLabelKey,
  blockerLabelKey,
  blockerVars,
  nudgeButton,
} from '@/lib/blockers'
import { formatDate } from '@/lib/formatDate'
import { holdsDoor } from '@/lib/pageGuard'
import type { AdminScholarshipDetail } from '@/lib/admin-api'

import type { T, AdminRole } from './shared'

export function BlockersPanel({ app, t, busy, role, nudgeMsg, doNudge }: {
  app: AdminScholarshipDetail
  t: T
  busy: string
  isSuper: boolean
  role: AdminRole
  nudgeMsg: string
  doNudge: () => void
}) {
  return (<>

      {/* ── Blockers — exactly what this student still owes, in the OFFICER's voice, so they can
            advise the student directly instead of asking for screenshots (owner 2026-07-22).
            Source: `consent_blockers` — the SAME gate the student's own submission enforces, so
            the officer and the student can never be told different things. Read-only (no write
            gate): a reviewer/QC needs the answer too. Shown for shortlisted + profile_complete
            (BLOCKER_BOX_STATUSES — drop `profile_complete` there to retire it). ── */}
      {showsBlockerBox(app.status) && (() => {
        const codes = app.consent_blockers || []
        const { formSteps, cardBands, documents } = groupBlockers(codes, app.ai_card_notes)
        const B = 'admin.scholarship.blockers'
        return (
          <div className="border-b border-ground-100 py-4 md:rounded-2xl md:border md:border-ground-200 md:bg-ground-0 md:p-5 md:shadow-sm space-y-3">
            <h2 className="text-base font-semibold tracking-tight text-ground-900">
              {t(`${B}.title`)}
            </h2>
            {codes.length > 0 ? (
              <div className="space-y-1.5 break-words rounded-lg border border-caution-200 bg-caution-50 p-3 text-sm text-caution-800">
                <p className="font-medium text-caution-900">{t(`${B}.stillNeeded`)}</p>
                <p className="pt-1 font-semibold text-caution-900">{t(`${B}.formSteps`)}</p>
                {formSteps.length > 0 ? (
                  <ul className="ml-5 list-disc space-y-1">
                    {formSteps.map((raw) => <li key={raw}>{t(formStepLabelKey(raw))}</li>)}
                  </ul>
                ) : (
                  <p>{t(`${B}.allDone`)}</p>
                )}
                <p className="pt-1 font-semibold text-caution-900">{t(`${B}.documents`)}</p>
                {cardBands.length > 0 && (
                  <p data-testid="blockers-cards">
                    {cardBands.map(({ band, cards }) => (
                      <span key={band}>
                        {t(`${B}.cardsInBand_${cards.length === 1 ? 'one' : 'other'}`, {
                          n: String(cards.length),
                          band: t(`admin.scholarship.verdict.band.${band}`),
                          cards: cards.map((c) => t(`admin.scholarship.verdict.fact.${c}`)).join(', '),
                        })}{' '}
                      </span>
                    ))}
                    {t(`${B}.seeCards`)}
                  </p>
                )}
                {documents.length > 0 && (
                  <ul className="ml-5 list-disc space-y-1">
                    {documents.map((raw) => {
                      // Income codes are member-qualified ("parent_ic_missing:mother") so the line
                      // names the person, or (TD-403) year-qualified ("str_stale:2025"), so it names
                      // the year; everything else is a plain code.
                      const vars = blockerVars(raw, t)
                      return (
                        <li key={raw}>
                          {vars ? t(blockerLabelKey(raw), vars) : t(blockerLabelKey(raw))}
                        </li>
                      )
                    })}
                  </ul>
                )}
                {cardBands.length === 0 && documents.length === 0 && <p>{t(`${B}.allDone`)}</p>}
              </div>
            ) : !app.completeness.consent_done ? (
              /* Nothing outstanding but consent not yet given — the gate never emits a
                 "consent missing" code (it IS the gate to consent), so say it plainly. */
              <p className="rounded-lg border border-info-200 bg-info-50 p-3 text-sm text-info-800">
                {t('admin.scholarship.blockers.awaitingConsent')}
              </p>
            ) : (
              <p className="rounded-lg border border-positive-200 bg-positive-50 p-3 text-sm text-positive-800">
                {t('admin.scholarship.blockers.none')}
              </p>
            )}
            {/* ── Reminder: org-admin manual nudge for a consented-but-unsubmitted student. The
                 auto nudge fires once ~30 min after consent; this is the human follow-up. The
                 whole state (show / enabled / label / note) is server-computed (app.nudge). ── */}
            {(() => {
              const nb = nudgeButton(app.nudge, holdsDoor(role, 'students_write'))   // M3c list W: `students.edit`
              if (!nb.show) return null
              const at = app.nudge.available_at ? formatDate(app.nudge.available_at) : ''
              const sent = app.nudge.sent_at ? formatDate(app.nudge.sent_at) : ''
              return (
                <div className="space-y-2 border-t border-ground-100 pt-3">
                  <button type="button" onClick={doNudge} disabled={!nb.enabled || !!busy}
                    className="w-full rounded-lg border border-info-300 px-3 py-2 text-sm font-medium
                               text-primary-700 hover:bg-primary-50 disabled:opacity-50 disabled:hover:bg-transparent max-md:min-h-11 max-md:inline-flex max-md:items-center max-md:justify-center">
                    {busy === 'nudge'
                      ? t('admin.scholarship.blockers.nudge.sending')
                      : t(`admin.scholarship.blockers.nudge.${nb.label}`)}
                  </button>
                  {nb.note === 'pending' && (
                    <p className="text-xs text-ground-500">{t('admin.scholarship.blockers.nudge.pending')}</p>
                  )}
                  {nb.note === 'cooldown' && (
                    <p className="text-xs text-ground-500">
                      {t('admin.scholarship.blockers.nudge.cooldown', { date: sent, next: at })}
                    </p>
                  )}
                  {nb.note === 'sent' && (
                    <p className="text-xs text-ground-500">
                      {t('admin.scholarship.blockers.nudge.sent', { date: sent })}
                    </p>
                  )}
                  {nudgeMsg && <p className="text-xs text-ground-600">{nudgeMsg}</p>}
                </div>
              )
            })()}
          </div>
        )
      })()}

  </>)
}
