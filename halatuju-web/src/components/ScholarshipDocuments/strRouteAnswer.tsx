/**
 * Request #88 Part 1, Fix 3 — Q1 "Do you have an STR document?" no longer sets the STR route
 * by itself. The uploaded documents decide the route (owner ruling, "documents decide route").
 *
 * - Yes with an STR document on file saves 'str' as before.
 * - Yes with NO STR on file only opens the STR upload (a local answer, never saved), with one line
 *   under Q1 saying so (`documentsTab.income.strUploadBelow`). The server refuses the save anyway
 *   (`income_route_guard.refuses_str_route`, code `str_not_on_file`).
 * - Once an STR lands on file while Yes is showing, the route is saved ONCE ('str').
 * - No ('salary') always saves.
 * - If the server still refuses 'str' (400 `str_not_on_file`), that is an answer, not a failed
 *   save: the line under Q1 says to upload the STR (`documentsTab.income.strNotOnFile`), the
 *   general "Not saved / Try again" alert stays away (retrying would only be refused again), and
 *   the rest of the patch is saved without the route (only fields not saved again since).
 *
 * "On file" is an STR in the student's documents list, which shows LIVE documents only. A first
 * STR upload is created staged and goes live when its read promotes it, so it shows here only
 * after the read. An application already on 'str' is never touched.
 */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { updateScholarshipDetails, type ApplicantDocument } from '@/lib/api'
import type { SaveTicket } from './failedSaves'

type Answers = { income_route: string }
type Patch = Record<string, unknown>
const STR_NOT_ON_FILE = 'str_not_on_file'

/** Whether an STR document is on file. */
export function strOnFile(docs: readonly ApplicantDocument[] | undefined): boolean {
  return (docs ?? []).some((d) => d.doc_type === 'str')
}

/** Whether a route may be SAVED now: anything but 'str', or 'str' with an STR on file. */
export function routeSaveable(route: string, docs: readonly ApplicantDocument[] | undefined): boolean {
  return route !== 'str' || strOnFile(docs)
}

/** Q1's pick handler, the guarded save (for Q1's "Try again" too) and the line under Q1. */
export function useStrRouteAnswer<A extends Answers>({ appId, token, savedRoute, docs, route, save, setAns, saves, onChange, t }: {
  appId: number
  token: string | null
  savedRoute: string
  docs: readonly ApplicantDocument[] | undefined
  route: string
  save: (patch: Patch) => unknown
  setAns: (f: (a: A) => A) => void
  saves: {
    begin: (patch: Patch) => SaveTicket
    settle: (ticket: SaveTicket, ok: boolean) => void
    isLatest: (ticket: SaveTicket, k: string) => boolean
  }
  onChange?: () => void
  t: (key: string) => string
}): { pick: (v: string) => void; save: (patch: Patch) => unknown; note: ReactNode } {
  const persisted = useRef(false)
  const refusedFor = useRef('')   // the STR ids the server refused; a NEW STR re-arms the save once
  const [refused, setRefused] = useState(false)
  const onFile = strOnFile(docs)
  const strKey = (docs ?? []).filter((d) => d.doc_type === 'str').map((d) => d.id).join(',')

  const guarded = async (patch: Patch) => {
    if (patch.income_route !== 'str' || !token) return save(patch)
    setAns((a) => ({ ...a, ...patch }))
    const ticket = saves.begin(patch)
    try {
      await updateScholarshipDetails(appId, patch, { token })
      saves.settle(ticket, true)
      setRefused(false)
      onChange?.()
    } catch (e) {
      const no = (e as { bodyCode?: string }).bodyCode === STR_NOT_ON_FILE
      saves.settle(ticket, no)   // a refusal is settled, so no "Try again" loop
      if (!no) return
      setRefused(true)
      refusedFor.current = strKey
      persisted.current = false
      // The whole PATCH was refused; keep the other answers, but only those not changed since (a
      // newer save of a field speaks for it, so the old value must not overwrite it).
      const rest = Object.fromEntries(Object.entries(patch)
        .filter(([k]) => k !== 'income_route' && saves.isLatest(ticket, k)))
      if (Object.keys(rest).length) save(rest)
    }
  }

  const latest = useRef(guarded)   // the effect calls this render's save without re-running for it
  latest.current = guarded
  useEffect(() => {
    if (persisted.current || route !== 'str' || savedRoute === 'str' || !onFile) return
    if (strKey === refusedFor.current) return
    persisted.current = true
    latest.current({ income_route: 'str' })
  }, [route, savedRoute, onFile, strKey])

  const pick = (v: string) => {
    setRefused(false)
    refusedFor.current = ''
    if (!routeSaveable(v, docs) && savedRoute !== 'str') return setAns((a) => ({ ...a, income_route: v }))
    persisted.current = v === 'str'   // saved here, so the effect must not save it again; No re-arms it
    guarded({ income_route: v })
  }

  const open = route === 'str' && savedRoute !== 'str'
  const key = !open ? '' : refused ? 'strNotOnFile' : !onFile ? 'strUploadBelow' : ''
  const note = key
    ? <p className="mt-2 text-sm text-ground-600" data-testid="str-route-note">{t(`documentsTab.income.${key}`)}</p>
    : null
  return { pick, save: guarded, note }
}
