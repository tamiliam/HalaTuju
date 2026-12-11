'use client'

/**
 * The shortlisted student's next-steps form, fetched when her status shows it instead of riding in
 * the first-load JS of `/scholarship/application` for every student (bundle trim, 2026-12-10).
 *
 * WHY: only a SHORTLISTED application draws this form, yet its code (the five steps, consent,
 * review) was a static import of the one student route that sits on its first-load line. Request
 * #87's two longer help lines left that route 0.246 kB of room, under the 0.25 the budget script
 * asks for. The budget is never raised; the weight is paid for here.
 *
 * ⚠ THE IMPORT IS OWNED HERE, NOT BY `next/dynamic` — the `LazyActionCentre` reason: a failed
 * chunk (a tab held across a deploy) says so in place instead of throwing the page away.
 *
 * ⚠ WHILE THE CHUNK IS IN THE AIR the student sees the page's own "loading" line, the one she was
 * reading a moment before while her application was fetched. So she sees loading, then the form,
 * as before. The specifier is a LITERAL so the bundler emits a real chunk.
 */
import { useEffect, useState, type ComponentProps, type ComponentType } from 'react'
import { useT } from '@/lib/i18n'

type Steps = typeof import(/* webpackChunkName: 'ns' */ '@/components/ScholarshipNextSteps')['default']
type Props = ComponentProps<Steps>

export default function LazyScholarshipNextSteps(props: Props) {
  const { t } = useT()
  const [Loaded, setLoaded] = useState<ComponentType<Props> | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let live = true
    import(/* webpackChunkName: 'ns' */ '@/components/ScholarshipNextSteps')
      .then((m) => { if (live) setLoaded(() => m.default) })
      .catch(() => { if (live) setFailed(true) })
    return () => { live = false }
  }, [])

  if (failed) {
    return (
      <p role="alert" className="rounded-lg border border-caution-200 bg-caution-50 px-4 py-3 text-sm text-caution-800">
        {t('verifyEmail.networkError')}
      </p>
    )
  }
  return Loaded ? <Loaded {...props} /> : <p className="text-ground-500">{t('scholarship.apply.loading')}</p>
}
