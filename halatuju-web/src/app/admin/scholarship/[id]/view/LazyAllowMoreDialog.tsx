'use client'

/**
 * The "Allow more uploads" box (`AllowMoreDialog.tsx`), fetched as its own chunk the first time somebody
 * presses the button (#90 bundle trim, 12 Dec 2026). Same arrangement as `LazyMerchantFlagDialog.tsx`: the
 * import is owned here, not by `next/dynamic` (which re-throws a failed chunk load), and the specifier is a
 * LITERAL so the bundler emits a real chunk.
 *
 * WHY: most visits to a case never open the box, and `/admin/scholarship/[id]` sits at its ceiling
 * (`npm run bundle-budget`). The budget is never raised; the weight is paid for by whoever presses the button.
 *
 * ⚠ WHEN THE CHUNK FAILS (a tab held open across a deploy asks for a hash that is gone), the person pressed a
 * button and must be told — a small alert with a way out, never a silent nothing.
 */
import { useEffect, useState, type ComponentType } from 'react'
import Sheet from '@/components/Sheet'
import type { AllowMoreDialogProps } from './AllowMoreDialog'

export function LazyAllowMoreDialog(props: AllowMoreDialogProps) {
  const { t, onClose } = props
  const [Dialog, setDialog] = useState<ComponentType<AllowMoreDialogProps> | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let live = true
    import(/* webpackChunkName: 'am' */ './AllowMoreDialog')
      .then((m) => { if (live) setDialog(() => m.AllowMoreDialog) })
      .catch(() => { if (live) setFailed(true) })
    return () => { live = false }
  }, [])
  if (Dialog) return <Dialog {...props} />
  if (!failed) return null
  const title = t('admin.scholarship.allowMore.title')
  return (
    <Sheet open role="alertdialog" size="sm" onClose={onClose} title={title} label={title} footer={
      <button type="button" onClick={onClose}
        className="min-h-12 w-full rounded-xl border border-ground-300 px-4 font-medium text-ground-700 hover:bg-ground-50">
        {t('common.cancel')}
      </button>
    }>
      <p className="text-sm text-critical-600">{t('errors.somethingWentWrong')}</p>
    </Sheet>
  )
}
