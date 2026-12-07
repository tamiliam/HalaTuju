/**
 * Request #88 Part 1, Fix 3 — Q1 "Do you have an STR document?" no longer sets the STR route
 * by itself. The uploaded documents decide the route (owner ruling, "documents decide route").
 *
 * - Yes with an STR document on file saves 'str' as before.
 * - Yes with NO STR on file only opens the STR upload (a local answer, never saved). The server
 *   refuses the save anyway (`income_route_guard.refuses_str_route`, code `str_not_on_file`).
 * - Once an STR lands on file while Yes is showing, the route is saved ONCE ('str').
 * - No ('salary') always saves.
 *
 * "On file" is any STR document the student can see, read or not: the read comes after the
 * upload, and the gate and verdict already judge a failed STR (it falls through to salary).
 * An application already on 'str' is never touched.
 */
import { useEffect, useRef } from 'react'
import type { ApplicantDocument } from '@/lib/api'

type Answers = { income_route: string }

/** Whether an STR document is on file. */
export function strOnFile(docs: readonly ApplicantDocument[] | undefined): boolean {
  return (docs ?? []).some((d) => d.doc_type === 'str')
}

/** Whether a route may be SAVED now: anything but 'str', or 'str' with an STR on file. */
export function routeSaveable(route: string, docs: readonly ApplicantDocument[] | undefined): boolean {
  return route !== 'str' || strOnFile(docs)
}

/** Q1's pick handler. Saves when it may; otherwise only opens the STR branch locally. */
export function useStrRouteAnswer<A extends Answers>({ savedRoute, docs, route, save, setAns }: {
  savedRoute: string
  docs: readonly ApplicantDocument[] | undefined
  route: string
  save: (patch: Record<string, unknown>) => unknown
  setAns: (f: (a: A) => A) => void
}): (v: string) => void {
  const persisted = useRef(false)
  const onFile = strOnFile(docs)
  useEffect(() => {
    if (persisted.current || route !== 'str' || savedRoute === 'str' || !onFile) return
    persisted.current = true
    save({ income_route: 'str' })
  }, [route, savedRoute, onFile, save])
  return (v: string) => {
    if (!routeSaveable(v, docs) && savedRoute !== 'str') return setAns((a) => ({ ...a, income_route: v }))
    persisted.current = v === 'str'   // saved here, so the effect must not save it again; No re-arms it
    save({ income_route: v })
  }
}
