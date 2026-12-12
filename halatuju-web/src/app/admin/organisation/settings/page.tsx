'use client'

// Organisation → Settings — the tabbed shell for what an ORGANISATION decides about itself
// (owner, 2026-09-03: "each Org would have its own config/setting, and each programme would
// likewise have its own config/setting").
//
// TWO TABS since Org Config Sprint A (2026-09-07): Colours (the tenant's brand colour, Layer 1
// A2/A3) and Configuration (the organisation-wide tunable values — the "second organisation-level
// setting" the one-tab shell was waiting for). Understated text tabs on a full-width rule,
// matching the Programme screen exactly — the two are siblings one level apart and a reader
// should recognise the second from the first.
//
// ⚠ THE TABS ARE NOT A FENCE. Both endpoints are org-fenced on the caller's own
// `owning_organisation`; `mayView` below only avoids rendering a page that would 403.

import { useState } from 'react'
import { useAdminAuth } from '@/lib/admin-auth-context'
import { PHONE_TAB, PHONE_TAB_BAR, PHONE_TAB_OFF, PHONE_TAB_ON } from '@/lib/phoneConsole'
import { useT } from '@/lib/i18n'
import { holdsDoor, mayOpen } from '@/lib/pageGuard'
import OrganisationColoursTab from '@/components/admin/OrganisationColoursTab'
import OrganisationConfigurationTab from '@/components/admin/OrganisationConfigurationTab'
import OrganisationBillingTab from '@/components/admin/OrganisationBillingTab'
import StudentCommsTab from '@/components/admin/StudentCommsTab'

// Billing joined on 2026-10-28: where this organisation's invoices are addressed and sent.
// Its scope is the organisation, so it belongs here rather than on Billing & usage, and the
// organisation may edit its own (owner ruling) — the server fences it to the caller's own.
// Student communications joined on 2026-10-29 (maintenance S4b): the organisation's wording for the
// emails its funded students receive about their results.
const TABS = ['colours', 'configuration', 'studentComms', 'billing'] as const
type Tab = (typeof TABS)[number]

export default function AdminOrganisationSettingsPage() {
  const { role } = useAdminAuth()
  const { t } = useT()
  const [tab, setTab] = useState<Tab>('colours')
  const mayView = mayOpen('/admin/organisation/settings', role)   // NAVKEYS: the served door, as the menu row and the server
  // NAVKEYS review: the Billing tab reads the bill-to on `billing.view` (`billing_read`), so a holder of
  // `settings.edit` without it is not offered a tab whose read would 403. Its edit controls ask
  // `billing_write` inside the tab.
  const tabs = TABS.filter((key) => key !== 'billing' || holdsDoor(role, 'billing_read'))
  // TD-965 B1 (owner 12 Dec 2026: every page is No access / View / View and change). The page opens on
  // Settings View (`settings_read`); Colours, Configuration and Student emails WRITE on Settings Change (the
  // door `settings`, `settings.edit` — the server's `settings_door` for a non-GET). A View holder sees the
  // three read-only: one native `<fieldset disabled>` stills every control inside. Billing keeps its own doors.
  const mayEdit = holdsDoor(role, 'settings')
  const asSettings = (panel: React.ReactNode) => (
    <fieldset disabled={!mayEdit} className="m-0 min-w-0 border-0 p-0" data-testid="settings-fieldset">{panel}</fieldset>
  )

  if (!mayView) return null

  return (
    <div>
      <h1 className="text-2xl font-semibold text-ground-900">{t('admin.orgSettings.title')}</h1>
      <p className="mt-1 text-sm text-ground-600">{t('admin.orgSettings.subtitle')}</p>

      <div role="tablist" aria-label={t('admin.orgSettings.title')}
        className={`mt-5 flex gap-6 border-b border-ground-200 ${PHONE_TAB_BAR}`}>
        {tabs.map((key) => (
          <button key={key} type="button" role="tab" id={`tab-${key}`}
            aria-selected={tab === key} aria-controls={`panel-${key}`}
            data-testid={`tab-${key}`} onClick={() => setTab(key)}
            className={`-mb-px border-b-2 pb-3 text-sm ${PHONE_TAB} ${
              tab === key
                ? `border-primary-600 font-semibold text-ground-900 ${PHONE_TAB_ON}`
                : `border-transparent font-medium text-ground-500 hover:text-ground-700 ${PHONE_TAB_OFF}`}`}>
            {t(`admin.orgSettings.tab.${key}`)}
          </button>
        ))}
      </div>

      {/* The inactive panel UNMOUNTS rather than hides — each tab re-fetches on mount, so a value
          saved on one visit is never shown stale on the next. */}
      {tab === 'colours' && (
        <div role="tabpanel" id="panel-colours" aria-labelledby="tab-colours">
          {asSettings(<OrganisationColoursTab />)}
        </div>
      )}
      {tab === 'configuration' && (
        <div role="tabpanel" id="panel-configuration" aria-labelledby="tab-configuration">
          {asSettings(<OrganisationConfigurationTab />)}
        </div>
      )}
      {tab === 'studentComms' && (
        <div role="tabpanel" id="panel-studentComms" aria-labelledby="tab-studentComms">
          {asSettings(<StudentCommsTab />)}
        </div>
      )}
      {tab === 'billing' && tabs.includes('billing') && (
        <div role="tabpanel" id="panel-billing" aria-labelledby="tab-billing">
          <OrganisationBillingTab />
        </div>
      )}
    </div>
  )
}
