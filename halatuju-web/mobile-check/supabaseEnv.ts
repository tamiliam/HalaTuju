/**
 * TD-450 batch 18. A fresh worktree has no env file, so `NEXT_PUBLIC_SUPABASE_URL` and
 * `NEXT_PUBLIC_SUPABASE_ANON_KEY` are missing and the AuthProvider throws "Supabase credentials not
 * configured" on mount: the page falls to Next's error shell (`<html id="__next_error__">`, no `lang`)
 * and every cell dies at the `<html lang>` wait. The run never talks to Supabase (auth calls are
 * aborted), so dummy values are enough.
 *
 * ⚠ GUARD. Next gives `process.env` priority over `.env.local`, so dummies must NEVER be passed when
 * any dev env file exists (`.env.development.local`, `.env.local`, `.env.development`, `.env`: they would
 * override the real values), and never replace a value already set. Only existence is checked, never contents.
 */
/** The env files `next dev` loads, in Next's load order. Existence is checked; they are never opened. */
export const DEV_ENV_FILES = ['.env.development.local', '.env.local', '.env.development', '.env'] as const

export function dummySupabaseEnv(
  env: NodeJS.ProcessEnv | Record<string, string | undefined>,
  anyDevEnvFileExists: boolean,
): Record<string, string> {
  if (anyDevEnvFileExists) return {}
  const dummies: Record<string, string> = {
    NEXT_PUBLIC_SUPABASE_URL: 'http://localhost:54321',
    NEXT_PUBLIC_SUPABASE_ANON_KEY: 'mobile-check-dummy',
  }
  const out: Record<string, string> = {}
  for (const [key, value] of Object.entries(dummies)) {
    if (!env[key]) out[key] = value
  }
  return out
}
