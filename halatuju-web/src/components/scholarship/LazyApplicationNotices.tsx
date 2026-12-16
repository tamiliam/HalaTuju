'use client'

/**
 * The application page's signed-out, several and received cards, fetched only when one is drawn (see
 * `ApplicationNotices`).
 *
 * ⚠ THE IMPORT IS OWNED HERE, NOT BY `next/dynamic` — the `LazyGiftChooser` reason: a failed chunk
 * says so in place instead of throwing the whole page away. Nothing is drawn while the chunk is in
 * the air (a moment, once per visit). The specifier is a LITERAL so the bundler emits a real chunk.
 */
import { useEffect, useState } from 'react'

import { useT } from '@/lib/i18n'
import type { ApplicationNoticeProps } from './ApplicationNotices'   // a type only: erased

type Notice = typeof import('./ApplicationNotices')['default']

export default function LazyApplicationNotices(props: ApplicationNoticeProps) {
  const { t } = useT()
  const [Loaded, setLoaded] = useState<Notice | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let live = true
    import(/* webpackChunkName: 'ann' */ './ApplicationNotices')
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
  return Loaded ? <Loaded {...props} /> : null
}
