'use client'

/**
 * The application page's plain cards: signed out, several applications, and the "received" card with what
 * happens next. Fetched through `LazyApplicationNotices` only when one is drawn, so none of this markup is
 * in the first load of /scholarship/application (audit fix 2.1c, page weight). Moved unchanged.
 */
import { useT } from '@/lib/i18n'
import { PHONE_SECTION } from '@/lib/phoneSection'

export type ApplicationNoticeProps =
  | { kind: 'signin'; onSignIn: () => void }
  | { kind: 'several'; count: number }
  | { kind: 'received'; email: string }

export default function ApplicationNotices(props: ApplicationNoticeProps) {
  const { t } = useT()
  if (props.kind === 'signin') {
    const { onSignIn } = props
    return (
      <div className={PHONE_SECTION} data-testid="application-signin">
        <h2 className="mb-2 font-semibold text-ground-900">{t('scholarship.application.signInTitle')}</h2>
        <p className="text-ground-600 text-sm mb-4">{t('scholarship.application.signInBody')}</p>
        <button onClick={() => onSignIn()} className="btn-primary w-full flex items-center justify-center gap-2">
          <svg className="w-5 h-5" viewBox="0 0 24 24"><path fill="currentColor" d="M21.35 11.1h-9.18v2.92h5.27c-.23 1.46-1.64 4.28-5.27 4.28-3.17 0-5.76-2.62-5.76-5.85s2.59-5.85 5.76-5.85c1.81 0 3.02.77 3.71 1.43l2.53-2.44C16.46 3.6 14.43 2.7 12.17 2.7 6.91 2.7 2.7 6.91 2.7 12.45s4.21 9.75 9.47 9.75c5.47 0 9.09-3.84 9.09-9.26 0-.62-.07-1.1-.16-1.84z"/></svg>
          {t('scholarship.apply.signInButton')}
        </button>
      </div>
    )
  }
  if (props.kind === 'several') {
    const { count: severalCount } = props
    return (
      <div className={`${PHONE_SECTION} text-center`}>
        <p className="mb-2 font-semibold text-ground-900">
          {t('scholarship.application.multiple.title')}
        </p>
        <p className="text-ground-700">
          {t('scholarship.application.multiple.body', { count: String(severalCount) })}
        </p>
      </div>
    )
  }
  const { email } = props
  return (
    <>
      <div className="rounded-2xl border border-positive-200 bg-positive-50 p-6">
        <h2 className="mb-2 font-semibold text-ground-900">{t('scholarship.application.receivedTitle')}</h2>
        <p className="text-ground-700">{t('scholarship.application.receivedBody')}</p>
      </div>
      <div className={`mt-6 ${PHONE_SECTION}`}>
        <h3 className="mb-3 font-semibold text-ground-900">{t('scholarship.nextSteps.whatNext.title')}</h3>
        <ol className="space-y-3">
          {['step1', 'step2', 'step3', 'step4'].map((s, i) => (
            <li key={s} className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary-100 text-primary-700 text-xs font-semibold">
                {i + 1}
              </span>
              <span className="text-sm text-ground-700">{t(`scholarship.nextSteps.whatNext.${s}`)}</span>
            </li>
          ))}
        </ol>
        <div className="mt-4 flex items-start gap-2 rounded-lg bg-primary-50 p-3">
          <span className="shrink-0 text-primary-600" aria-hidden>✉️</span>
          <p className="text-sm text-ground-700">
            {t('scholarship.nextSteps.whatNext.emailNote', {
              email: email || t('scholarship.nextSteps.whatNext.yourEmail'),
            })}
          </p>
        </div>
      </div>
    </>
  )
}
