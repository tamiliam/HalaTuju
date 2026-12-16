/**
 * TD-466 part 2: which sandbox surfaces mount a WHOLE student page (not a component).
 *
 * A real page brings its own width and side padding. Wrapping it in the sandbox's `px-4` put it
 * 32 px from the edge instead of the 16 px a phone shows, so mobile-check measured it narrower
 * than real. Page surfaces are mounted without the wrapper's side padding; component surfaces
 * keep it (they have no container of their own). Admin and sponsor pages sit in their own shells
 * and are not listed here.
 */
export const PAGE_SURFACE_SLUGS: ReadonlySet<string> = new Set([
  'dashboard', 'profile', 'settings',
  'bursary-overview', 'bursary-news', 'bursary-surveys',
  'onboarding-exam-type', 'onboarding-grades', 'onboarding-stpm-grades',
  'onboarding-higher-grades', 'onboarding-profile',
  'pathway-matric', 'pathway-stpm', 'quiz',
  'award-quiz', 'award-quiz-question', 'award-signed', 'award-sign-adult', 'award-sign-minor', 'award-plain-minor',
  'apply-results', 'apply-results-stpm', 'apply-results-form-six',
  'scholarship-onboarding-welcome', 'scholarship-onboarding-questions',
  'scholarship-onboarding-done',
  'stpm-quiz', 'stpm-quiz-list', 'verify-email-done', 'verify-email-failed',
])

/** Classes for the sandbox's `<main>`. Pages bring their own gutter; components get `px-4`. */
export const MAIN_CLASS_COMPONENT = 'mx-auto max-w-6xl px-4 py-6'
export const MAIN_CLASS_PAGE = 'py-6'

export function mainClassFor(slug: string | undefined): string {
  return slug && PAGE_SURFACE_SLUGS.has(slug) ? MAIN_CLASS_PAGE : MAIN_CLASS_COMPONENT
}
