'use client'

/**
 * The family list on the application's "Your story" step, fetched as its own chunk.
 *
 * WHY: `/scholarship/application` sits at its first-load-JS budget (`code-standards.json`,
 * `first_load_js`), and the family list (parents, the brother / sister / guardian pool, the sibling
 * steppers) is only drawn once a student opens the Story step. The budget is never raised; the weight
 * is paid for here. The import is owned by `lazyPart`, not by `next/dynamic` — a failed chunk says so
 * in place instead of throwing the whole page away — and the specifier is a LITERAL so the bundler
 * emits a real chunk. While the chunk is in the air one plain "Loading..." line stands in (the same
 * words every lazy part uses); the values, the checks and the save all stay with the page.
 */
import { lazyPart } from '@/components/LazyPart'
import type FamilyRosterFields from '@/components/FamilyRosterFields'   // a type only: erased

type Props = Parameters<typeof FamilyRosterFields>[0]

const LazyFamilyRosterFields = lazyPart<Props>(
  () => import(/* webpackChunkName: 'sp' */ '@/components/FamilyRosterFields').then((m) => m.default),
  { failedKey: 'verifyEmail.networkError' },
)

export default LazyFamilyRosterFields
