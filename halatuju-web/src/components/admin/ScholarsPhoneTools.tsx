'use client'

/**
 * The Scholars list's phone tools (S6e part 1b-list): a "Filters" button with the count of set filters, which
 * opens the shared Sheet, and a Sort select beside it (the table's sortable headers are desktop-only).
 * ⚠ IT OWNS NO FILTER OR SORT: the page hands it its ONE set of filter controls and its sort state.
 */
import { useState, type ReactNode } from 'react'

import Sheet from '@/components/Sheet'
import { useT } from '@/lib/i18n'
import type { SortKey } from '@/lib/scholarsList'

export default function ScholarsPhoneTools({ filters, activeFilters, sortKeys, sort, sortDir, onSort, count }: {
  filters: ReactNode
  activeFilters: number
  sortKeys: SortKey[]
  sort: SortKey
  sortDir: 'asc' | 'desc'
  onSort: (key: SortKey, dir: 'asc' | 'desc') => void
  count: number | null
}) {
  const { t } = useT()
  const [open, setOpen] = useState(false)
  return (
    <>
      <div className="flex w-full gap-2 md:hidden" data-testid="list-phone-tools">
        <button type="button" onClick={() => setOpen(true)} aria-haspopup="dialog"
          className="inline-flex min-h-11 flex-1 items-center justify-center gap-1.5 rounded-lg border border-ground-300 bg-ground-0 px-3 text-sm font-medium text-ground-700">
          {t('admin.scholars.list.filters')}
          {activeFilters > 0 && <span className="rounded-full bg-brand-fill px-1.5 text-xs font-semibold text-brand-fill-ink">{activeFilters}</span>}
        </button>
        <select value={`${sort}:${sortDir}`} aria-label={t('admin.scholars.list.sortLabel')}
          onChange={(e) => { const [k, d] = e.target.value.split(':'); onSort(k as SortKey, d === 'desc' ? 'desc' : 'asc') }}
          className="min-h-11 min-w-0 flex-1 rounded-lg border border-ground-300 bg-ground-0 px-3 text-sm text-ground-700">
          {sortKeys.flatMap((k) => (['asc', 'desc'] as const).map((d) => (
            <option key={`${k}:${d}`} value={`${k}:${d}`}>{t(`admin.scholars.list.sort.${k}`)} {d === 'asc' ? '↑' : '↓'}</option>
          )))}
        </select>
      </div>
      <Sheet open={open} onClose={() => setOpen(false)} title={t('admin.scholars.list.filters')}
        footer={<button type="button" onClick={() => setOpen(false)} className="btn-primary w-full min-h-11">
          {count != null ? t('admin.scholars.list.countSubtitle', { count: String(count) }) : t('common.continue')}
        </button>}>
        <div className="flex flex-col gap-3 [&_select]:min-h-11 [&_select]:w-full" data-testid="list-filter-sheet">
          {filters}
        </div>
      </Sheet>
    </>
  )
}
