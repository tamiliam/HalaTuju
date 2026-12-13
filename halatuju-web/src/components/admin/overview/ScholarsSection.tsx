'use client'

/**
 * The Overview's Scholars section (S6e part 1b-list). Row 1: the Scholars tiles. Row 2: the Mentoring tiles,
 * only when the server served them (the Mentoring read). Drawn only when `data.scholars` is there: its
 * presence is the permission. ⚠ A TILE IS A LINK TO THE SCHOLARS LIST, FILTERED BY ITS SERVED `filter`
 * (nothing is rebuilt here), so the number on the tile and the list it opens are the server's one answer.
 */
import Link from 'next/link'
import type { JSX } from 'react'
import type { OverviewScholarTile } from '@/lib/admin-api'
import { listHref } from '@/lib/scholarsList'
import type { SectionProps } from './sectionTypes'

function Tiles({ tiles, label }: { tiles: OverviewScholarTile[]; label: (k: string) => string }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="scholar-tiles">
      {tiles.map((tile) => (
        <Link key={tile.key} href={listHref(tile.filter)} data-testid={`scholar-tile-${tile.key}`}
          className="min-w-0 rounded-xl border border-ground-200 bg-ground-0 p-4 hover:border-info-300 max-md:p-3">
          <div className="text-sm text-ground-600 max-md:break-words">{label(tile.key)}</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums text-ground-900">{tile.count}</div>
        </Link>
      ))}
    </div>
  )
}

export function ScholarsSection({ data, t }: SectionProps): JSX.Element | null {
  const s = data.scholars
  if (!s) return null
  const days = s.mentoring?.days
  const label = (k: string) => k === 'not_met' && typeof days === 'number'
    ? t('admin.programmeOverview.scholars.tiles.not_met_days', { days: String(days) })
    : t(`admin.programmeOverview.scholars.tiles.${k}`)
  return (
    <section aria-label={t('admin.programmeOverview.sections.scholars')} className="mb-6 space-y-4" data-testid="overview-scholars">
      <h2 className="text-lg font-semibold text-ground-900">{t('admin.programmeOverview.sections.scholars')}</h2>
      <Tiles tiles={s.scholars} label={label} />
      {s.mentoring && (
        <>
          <h3 className="text-sm font-semibold text-ground-700">{t('admin.programmeOverview.scholars.mentoringRow')}</h3>
          <Tiles tiles={s.mentoring.tiles} label={label} />
        </>
      )}
    </section>
  )
}
