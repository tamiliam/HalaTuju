'use client'
// S6e part 1b-file: the file's Profile tab (plan 3a, section 3, tab 1). Each box shows from what the server
// SERVED: About only when `anon_profile` is a non-empty string (published only, `pool.profile_published`);
// Asked for help only when `asked_for_help` is served; Contract and Letters only when `contract` / `letters`
// are served (a mentor's payload has neither, `MENTOR_FILE_KEYS`). Results (was its own tab) fold in here.

import { PHONE_CARD_XL } from '@/lib/phoneConsole'
import { useT } from '@/lib/i18n'
import { formatDate } from '@/lib/formatDate'
import ScholarResults from '@/components/admin/ScholarResults'
import ScholarContract from '@/components/admin/ScholarContract'
import ScholarLetters from '@/components/admin/ScholarLetters'
import { helpWords } from './ScholarFileHeader'
import type { ScholarFile } from '@/lib/admin-api'

const K = 'admin.scholars.file'

function Box({ title, children, testId, note }: { title: string; children: React.ReactNode; testId: string; note?: string }) {
  return (
    <section className={`${PHONE_CARD_XL} flex flex-col gap-2`} data-testid={testId} aria-label={title}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold text-ground-900">{title}</h2>
        {note && <span className="text-xs text-ground-500">{note}</span>}
      </div>
      {children}
    </section>
  )
}

export default function ScholarProfileTab({ file, token, onChanged, onGoToClose }: {
  file: ScholarFile
  token: string | null
  onChanged: () => void
  onGoToClose: () => void
}) {
  const { t } = useT()
  const about = typeof file.anon_profile === 'string' ? file.anon_profile.trim() : ''
  const helpWhat = helpWords(file, t)
  const studies: [string, string | null | undefined][] = [
    [t(`${K}.studies.course`), file.course],
    [t(`${K}.studies.institution`), file.institution],
    [t(`${K}.studies.gift`), file.gift?.name],
    [t(`${K}.studies.fundedSince`), (file.vircle_activated_at || file.awarded_at)
      ? formatDate((file.vircle_activated_at || file.awarded_at) as string) : null],
    [t(`${K}.studies.resultsDue`), file.next_due ? formatDate(file.next_due) : null],
  ]

  return (
    <div className="flex max-w-4xl flex-col gap-0 md:gap-4">
      {about && (
        <Box title={t(`${K}.about.title`)} testId="profile-about" note={t(`${K}.about.note`)}>
          <p className="whitespace-pre-line text-sm text-ground-700">{about}</p>
        </Box>
      )}
      <Box title={t(`${K}.studies.title`)} testId="profile-studies">
        <dl className="grid grid-cols-1 gap-x-6 gap-y-1 text-sm md:grid-cols-2">
          {studies.filter(([, v]) => v).map(([label, value]) => (
            <div key={label} className="flex justify-between gap-3 md:block">
              <dt className="text-ground-500">{label}</dt><dd className="text-ground-900">{value}</dd>
            </div>
          ))}
        </dl>
      </Box>
      <Box title={t('admin.scholars.card.results')} testId="profile-results">
        {file.thresholds && (
          <p className="text-xs text-ground-500">
            {t(`${K}.thresholds`, { min: file.thresholds.minimum, failing: file.thresholds.failing })}
          </p>
        )}
        <ScholarResults id={file.id} token={token} canReview={!!file.controls?.can_review_results} onChanged={onChanged} />
      </Box>
      {file.asked_for_help && (
        <Box title={t(`${K}.help.title`)} testId="profile-help">
          <p className="text-sm text-ground-700">
            {helpWhat || (file.asked_for_help.flagged ? t('admin.scholars.mentoring.help.flaggedChip') : t(`${K}.help.none`))}
          </p>
        </Box>
      )}
      {file.contract && (
        <Box title={t('admin.scholars.card.contract')} testId="profile-contract">
          <ScholarContract id={file.id} token={token} />
        </Box>
      )}
      {file.letters && (
        <Box title={t('admin.scholars.card.letters')} testId="profile-letters">
          <ScholarLetters id={file.id} token={token} canClose={(file.controls?.close_reasons.length ?? 0) > 0}
            onGoToClose={onGoToClose} onChanged={onChanged} />
        </Box>
      )}
    </div>
  )
}
