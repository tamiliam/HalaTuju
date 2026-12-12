'use client'

import { PHONE_CARD_XL } from '@/lib/phoneConsole'
import Link from 'next/link'
import { useEffect, useState } from 'react'
import { useT } from '@/lib/i18n'
import { formatDate } from '@/lib/formatDate'
import { rm } from '@/lib/programmeOverview'
import { getScholarMoney, type ScholarMoney as MoneyPayload } from '@/lib/admin-api'
import type { ScholarTranche } from '@/lib/admin-api/scholars'
import TableFrame from './TableFrame'

const CARD = PHONE_CARD_XL   // Mobile M7a (rule 15): a section on a phone, this card from md
const money = (v: string | null | undefined) => (v == null ? '—' : `RM${rm(v)}`)

/**
 * The scholar file's Money tab (student maintenance S5a). Design of record: the canvas file's Money
 * card — Award / Paid / Remaining, her last payments, spending this term by category, and the ways
 * into Payments and Spending.
 *
 * ⚠ NO ARITHMETIC HERE. Award, paid and remaining are the server's (`scholar_money`, THE Payments
 * rules), as strings; this screen formats them and nothing else, so it cannot disagree with the
 * Payments page, her My Bursary page or her sponsor's card.
 * ⚠ THE SPENDING BLOCK IS THE SERVER'S DECISION: it is absent from the payload unless the viewer
 * holds the `spending` permission, and this component draws it only when it is there.
 */
/** S6e part 1b-file (owner ruling 1, 12 Dec 2026): Date · Payment run · Amount · Status · Reference. The Payment
 *  run and Reference COLUMNS appear only when the server served them (the payment runs read); an older payload
 *  without `disbursements` falls back to the released list. */
function Disbursements({ data }: { data: MoneyPayload }) {
  const { t } = useT()
  const rows: ScholarTranche[] = data.disbursements ?? data.releases.map((r) => ({
    date: r.released_on, amount: r.amount, status: 'released', ...(r.reference !== undefined ? { reference: r.reference } : {}) }))
  if (rows.length === 0) return <p className="mt-1 text-sm text-ground-500">{t('admin.scholars.money.noPayment')}</p>
  const runs = rows.some((r) => 'payment_run' in r)
  const refs = rows.some((r) => 'reference' in r)
  const th = 'py-2 pr-3 text-left text-xs font-medium text-ground-500'
  return (
    <TableFrame bare phoneRows minWidth={480} className="mt-1" label={t('admin.scholars.moneyTab.disbursements')}>
      <table className="w-full text-sm" data-testid="money-disbursements">
        <thead><tr>
          <th className={th}>{t('admin.scholars.moneyTab.col.date')}</th>
          {runs && <th className={th} data-testid="col-run">{t('admin.scholars.moneyTab.col.run')}</th>}
          <th className={`${th} text-right`}>{t('admin.scholars.moneyTab.col.amount')}</th>
          <th className={th}>{t('admin.scholars.moneyTab.col.status')}</th>
          {refs && <th className={th} data-testid="col-reference">{t('admin.scholars.moneyTab.col.reference')}</th>}
        </tr></thead>
        <tbody className="divide-y divide-ground-100">
          {rows.map((r, i) => (
            <tr key={i}>
              <td className="py-2 pr-3 text-ground-700" data-label={t('admin.scholars.moneyTab.col.date')}>{r.date ? formatDate(r.date) : '—'}</td>
              {runs && <td className="py-2 pr-3 text-ground-700" data-label={t('admin.scholars.moneyTab.col.run')}>{r.payment_run?.name || '—'}</td>}
              <td className="py-2 pr-3 text-right tabular-nums font-medium text-ground-900" data-label={t('admin.scholars.moneyTab.col.amount')}>{money(r.amount)}</td>
              <td className="py-2 pr-3 text-ground-700" data-label={t('admin.scholars.moneyTab.col.status')}>{t(`admin.scholars.moneyTab.status.${r.status}`)}</td>
              {refs && <td className="py-2 pr-3 text-ground-700" data-label={t('admin.scholars.moneyTab.col.reference')}>{r.reference || '—'}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  )
}

export default function ScholarMoney({ id, token, links }: {
  id: number
  token: string | null
  /** The pages this viewer may open, already carrying the file's gift. */
  links: { page: 'payments' | 'spending'; href: string }[]
}) {
  const { t } = useT()
  const [data, setData] = useState<MoneyPayload | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!token) return
    getScholarMoney(id, { token }).then(setData).catch(() => setFailed(true))
  }, [id, token])

  if (failed) return <p className="text-sm text-critical-600">{t('admin.scholars.moneyTab.loadFailed')}</p>
  if (!data) return <p className="text-sm text-ground-400">{t('common.loading')}</p>
  const spending = data.spending

  return (
    <div className="flex flex-col gap-4">
      <section className={CARD} aria-label={t('admin.scholars.card.money')}>
        <div className="grid grid-cols-3 gap-3 text-sm max-md:grid-cols-1 max-md:gap-0 max-md:divide-y max-md:divide-ground-100">
          {(['award_amount', 'paid_to_date', 'remaining'] as const).map((k) => (
            <div key={k} className="max-md:flex max-md:items-baseline max-md:justify-between max-md:py-2">
              <div className="text-ground-600">{t(`admin.scholars.money.${k}`)}</div>
              <div className="text-xl font-semibold tabular-nums text-ground-900" data-testid={`money-${k}`}>
                {money(data[k])}
              </div>
            </div>
          ))}
        </div>
        <h3 className="mt-5 text-sm font-semibold text-ground-900">{t('admin.scholars.moneyTab.disbursements')}</h3>
        <Disbursements data={data} />
        {links.length > 0 && (
          <p className="mt-4 flex gap-4 text-sm">
            {links.map((l) => (
              <Link key={l.page} href={l.href} className="text-primary-600 hover:underline">
                {t(l.page === 'payments' ? 'admin.scholars.money.openPayments' : 'admin.scholars.money.openSpending')}
              </Link>
            ))}
          </p>
        )}
      </section>

      {spending && (
        <section className={CARD} aria-label={t('admin.scholars.moneyTab.spendingTitle')} data-testid="money-spending">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="text-sm font-semibold text-ground-900">{t('admin.scholars.moneyTab.spendingTitle')}</h3>
            <span className="text-xs text-ground-500">
              {spending.since
                ? t(`admin.scholars.moneyTab.since.${spending.basis}`, { date: formatDate(spending.since) })
                : t('admin.scholars.moneyTab.since.all')}
              {spending.as_at && ` · ${t('admin.scholars.moneyTab.asAt', { date: formatDate(spending.as_at) })}`}
            </span>
          </div>
          <p className="mt-2 text-xl font-semibold tabular-nums text-ground-900">{money(spending.spent)}</p>
          {spending.categories.length === 0 ? (
            <p className="mt-1 text-sm text-ground-500">{t('admin.scholars.moneyTab.noSpending')}</p>
          ) : (
            <ul className="mt-2 divide-y divide-ground-100 text-sm">
              {spending.categories.map((c) => (
                <li key={c.code} className="flex items-center justify-between py-1.5">
                  {/* By CODE, in her officer's language — never the server's English label. */}
                  <span className="text-ground-700">{t(`admin.scholars.moneyTab.category.${c.code}`)}</span>
                  <span className="tabular-nums text-ground-900">{money(c.total)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  )
}
