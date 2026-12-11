import { MENTOR_SWITCH_I18N, MENTOR_SWITCH_KEYS, type MentorSwitchKey } from '@/lib/mentorSwitches'

/**
 * Sprint M2b: a permission key's name for the screen. Today's keys (`see_all`) have their own words
 * (`admin.perm.<key>.name`); a v2 page key (`sponsors.view`, since M2b stored beside them) reads
 * "<page>: <level>" — the part before the dot names the page, the part after it the level. The server
 * serves the keys (the editor's `v2_keys`, the chips' `permissions_added`, the history's `added`); this
 * only words them. Organisation admin powers (S2 / M4a) is named as itself.
 */
export function permName(t: (key: string, params?: Record<string, string>) => string, key: string): string {
  // S2 / M4a: Organisation admin powers has its own name (it opens no page).
  if (key === 'organisation.admin') return t('admin.permLayout.orgAdminPowers.name')
  // S6d part 3b: the Mentor switch (a Mentors door's history row) has its own name, not "<page>: <level>".
  if ((MENTOR_SWITCH_KEYS as readonly string[]).includes(key)) return t(MENTOR_SWITCH_I18N[key as MentorSwitchKey])
  const dot = key.indexOf('.')
  if (dot < 0) return t(`admin.perm.${key}.name`)
  return t('admin.permV2.name', {
    page: t(`admin.permV2.page.${key.slice(0, dot)}`),
    level: t(`admin.permV2.level.${key.slice(dot + 1)}`),
  })
}
