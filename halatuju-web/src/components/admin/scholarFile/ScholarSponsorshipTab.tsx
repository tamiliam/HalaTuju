'use client'
// S6e part 1b-file: the file's Sponsorship tab (plan 3a, section 3, tab 2). Drawn only when the file serves
// `money` (a mentor's payload has none). Award / Paid / Remaining, the Disbursements table and the Spending card
// are `ScholarMoney` (each column / card on what the Money door served); the Sponsors block reads
// `GET admin/sponsorships/?application=<id>` and is simply not drawn when that door refuses this reader; the
// thank-you messages (approve / reject on the served `may_decide`) moved here from the old Overview.

import { useEffect, useState } from 'react'
import { PHONE_CARD_XL } from '@/lib/phoneConsole'
import { useT } from '@/lib/i18n'
import { formatDate } from '@/lib/formatDate'
import { rm } from '@/lib/programmeOverview'
import ScholarMoney from '@/components/admin/ScholarMoney'
import ScholarThanks from '@/components/admin/ScholarThanks'
import { getScholarSponsors, type ScholarSponsorRow } from '@/lib/admin-api/scholars'

const K = 'admin.scholars.file.sponsors'

export function ScholarSponsors({ id, token }: { id: number; token: string | null }) {
  const { t } = useT()
  const [rows, setRows] = useState<ScholarSponsorRow[] | null>(null)
  useEffect(() => {
    if (!token) return
    let live = true
    getScholarSponsors(id, { token })
      .then((d) => { if (live) setRows(d.sponsorships) })
      .catch(() => { if (live) setRows(null) })      // a door this reader cannot open: no block, no error
    return () => { live = false }
  }, [id, token])
  if (!rows) return null
  return (
    <section className={PHONE_CARD_XL} aria-label={t(`${K}.title`)} data-testid="sponsorship-sponsors">
      <h2 className="text-base font-semibold text-ground-900">{t(`${K}.title`)}</h2>
      {rows.length === 0 ? <p className="mt-1 text-sm text-ground-500">{t(`${K}.none`)}</p> : (
        <ul className="mt-1 divide-y divide-ground-100 text-sm">
          {rows.map((s) => (
            <li key={s.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
              <span className="text-ground-900">{s.sponsor.name || '—'}</span>
              <span className="text-ground-600">
                {t(`${K}.row`, { amount: `RM${rm(s.amount)}`, status: t(`${K}.status.${s.status}`),
                  date: (s.decided_at || s.offered_at) ? formatDate((s.decided_at || s.offered_at) as string) : '—' })}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default function ScholarSponsorshipTab({ id, token, links }: {
  id: number; token: string | null; links: { page: 'payments' | 'spending'; href: string }[]
}) {
  return (
    <div className="flex max-w-4xl flex-col gap-0 md:gap-4">
      <ScholarMoney id={id} token={token} links={links} />
      <ScholarSponsors id={id} token={token} />
      <ScholarThanks id={id} token={token} />
    </div>
  )
}
