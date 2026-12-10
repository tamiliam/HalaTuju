'use client'

/**
 * Family list P4: the salary route's earner list on the Documents tab. It replaces request #84's
 * "who works" tick boxes: the list now comes from "Your story" (the served `household_earners`),
 * so the student only reads it here. A wrong or missing person is fixed in "Your story", which the
 * link opens. The (i) tip says where the list comes from, and that papers of a person who has left
 * the list are kept but not used. Read only: the pills are list items, not buttons.
 * A served EMPTY list says so in one plain sentence under the title (review round 1); the list is
 * named by its title for a screen reader.
 */
import { useId } from 'react'
import type { HouseholdEarner, WorkingMemberRole } from '@/lib/api/application'
import { storyRoleKey } from '@/lib/familyRoster'
import InfoTip from '../InfoTip'

const D = 'scholarship.docs.income'

export default function HouseholdEarners({ earners, fallbackRoles, t, onEditStory }: {
  /** The served list; null = not worked out (an older api), then the roles below are shown. */
  earners: HouseholdEarner[] | null | undefined
  fallbackRoles: WorkingMemberRole[]
  t: (key: string) => string
  /** Opens the "Your story" tab. */
  onEditStory?: () => void
}) {
  const story = t('scholarship.nextSteps.tab.story')
  const people: { role: string; name: string; kind: string; kept_label?: boolean }[] = Array.isArray(earners)
    ? earners : fallbackRoles.map((role) => ({ role, name: '', kind: 'work' }))
  const titleId = useId()
  return (
    <div>
      <div className="flex items-start gap-1.5">
        <p id={titleId} className="flex-1 text-sm font-medium text-ground-800">{t(`${D}.earnersTitle`)}</p>
        <InfoTip text={t(`${D}.earnersTip`).replace('{story}', story)} />
      </div>
      {Array.isArray(earners) && earners.length === 0 && (
        <p className="mt-1 text-sm text-ground-600">{t(`${D}.earnersNone`).replace('{story}', story)}</p>
      )}
      <p className="mt-2 text-sm text-ground-600">
        {t(`${D}.editStoryAsk`)}{' '}
        {onEditStory && (
          <button type="button" onClick={onEditStory}
            className="-my-3 inline-block py-3 font-medium text-primary-700 underline underline-offset-2">
            {t(`${D}.editStoryLink`).replace('{story}', story)}
          </button>
        )}
      </p>
      {people.length > 0 && (
        <ul aria-labelledby={titleId} className="mt-2 flex flex-wrap gap-2" data-testid="household-earners">
          {people.map((p, i) => (
            <li key={`${p.role}-${p.name}-${i}`}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-primary-600 bg-brand-fill px-4 py-2 text-sm text-brand-fill-ink">
              <svg aria-hidden="true" viewBox="0 0 20 20" className="h-4 w-4 shrink-0" fill="currentColor">
                <path fillRule="evenodd" d="M16.7 5.3a1 1 0 0 1 0 1.4l-8 8a1 1 0 0 1-1.4 0l-4-4a1 1 0 1 1 1.4-1.4L8 12.6l7.3-7.3a1 1 0 0 1 1.4 0Z" clipRule="evenodd" />
              </svg>
              <span>
                {t(storyRoleKey(p.role))}{p.name ? ` · ${p.name}` : ''}
                {/* Review round 1 (F2): a kept old tick shows the old words, as on live. */}
                {p.kind === 'pension' && ` (${t(p.kept_label
                  ? 'scholarship.nextSteps.story.cardA.earnerPensionKept'
                  : 'scholarship.nextSteps.story.cardA.prof.retired_pension')})`}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
