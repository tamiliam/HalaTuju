import { loadCatalogue } from '@/lib/messages'

/** Resolves once the on-screen language holds every required slice (English always does); never rejects. */
export async function wordsReady(locale: string | undefined): Promise<void> {
  if (!locale || locale === 'en') return
  try { await loadCatalogue(locale as Parameters<typeof loadCatalogue>[0]) } catch { /* English fallback */ }
}
