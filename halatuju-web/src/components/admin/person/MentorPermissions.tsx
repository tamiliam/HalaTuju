'use client'

import { useEffect, useRef, useState } from 'react'
import PermissionHistory from '@/components/admin/PermissionHistory'
import { BoxShell, PermSaveBar, SwitchRow, type KeyState } from '@/components/admin/PermissionBox'
import { permName } from '@/components/admin/permName'
import { useT } from '@/lib/i18n'
import type { StaffPermissionChangeRow } from '@/lib/admin-api/admins'
import {
  getMentorDetail, patchMentorSwitches, type MentorSwitchesBox, type MentorSwitchesPlan,
} from '@/lib/admin-api/mentors'
import {
  MENTOR_SWITCH_DEFAULT_ON, MENTOR_SWITCH_I18N, MENTOR_SWITCH_NOT_ACTIVE_LINE, MENTOR_SWITCH_NOT_ACTIVE_TAG,
  mentorSwitchConsequence, mentorSwitchHintKey, mentorSwitchInactive, mentorSwitchRefusalText,
  type MentorSwitchKey,
} from '@/lib/mentorSwitches'

/**
 * S6d part 4 (owner, 10 Dec 2026: "mentoring similar to reviewing; consistency is key"): a mentor's
 * **Permissions** tab, laid out exactly like a reviewer's — the same card, the folding box with its count
 * (`BoxShell`), one switch row per key (`SwitchRow`, the editor's own `KeyRow`), the same footnote, the same
 * save bar (`PermSaveBar`: status line, Reset, Save, and the red refusal box) and, under it, the same
 * **Changes** card (`PermissionHistory`, shown only to a caller who may change). Every mentor gets it through
 * the ONE Mentors door (`GET admin/mentors/<id>/` `switches` + `history`; `PATCH …/switches/`).
 *
 * ⚠ THE SERVER DECIDES. Every change asks the door for a DRY RUN and the bar is worded from its answer; the
 * red box is the server's refusal, with the server's count (`has_scholars`, `affected_scholars`) — the browser
 * counts nothing. "Not active yet" is the box's own `inactive` list, never a key written here.
 * ⚠ THE PATCH ALWAYS SENDS THE WHOLE SET that should be ON (both keys as the switches show them): the server
 * stores any key not sent as OFF, so one switch's change must carry the other one unchanged.
 */
type Refusal = { message: string; code: string }

const sameSet = (a: readonly string[], b: readonly string[]) =>
  a.length === b.length && a.every((k) => b.includes(k))

export default function MentorPermissions({ mentorId, name, box, history, token, onSaved }: {
  mentorId: number
  /** Shown until the person block has a name, and in the bar's lines. */
  name: string
  box: MentorSwitchesBox
  /** The Mentors GET's `history` (absent on an older api: the list says "none"). */
  history?: StaffPermissionChangeRow[]
  token: string | null
  /** Told after a save lands, with the new switches and the re-read history, so the page keeps them. */
  onSaved?: (held: string[], history: StaffPermissionChangeRow[] | undefined) => void
}) {
  const { t } = useT()
  const [held, setHeld] = useState<string[]>(box.held)
  const [want, setWant] = useState<string[]>(box.held)
  const [plan, setPlan] = useState<MentorSwitchesPlan | null>(null)
  const [refusal, setRefusal] = useState<Refusal | null>(null)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  const [rows, setRows] = useState<StaffPermissionChangeRow[] | undefined>(history)
  // Only the LATEST dry run may paint the line: a slow answer to an older click must not overwrite it.
  const asked = useRef(0)
  const fixed = !box.may_change
  const dirty = !sameSet(want, held)
  // The words of a refusal are read through a ref, so the dry-run effect depends on the switches alone.
  const words = useRef(t)
  words.current = t
  const refuse = (e: unknown): Refusal => ({
    message: mentorSwitchRefusalText(e, words.current), code: (e as { code?: string } | null)?.code ?? '' })

  useEffect(() => {
    if (fixed || !dirty) { setPlan(null); setRefusal(null); return }
    const n = ++asked.current
    // The previous answer is about the previous set: drop it before asking, so Save can never act on it.
    setPlan(null); setRefusal(null)
    patchMentorSwitches(mentorId, want, { dryRun: true }, { token: token ?? undefined })
      .then((p) => { if (n === asked.current) { setPlan(p); setRefusal(null) } })
      .catch((e) => { if (n === asked.current) { setPlan(null); setRefusal(refuse(e)) } })
  }, [mentorId, token, want, dirty, fixed])

  const flip = (key: string, on: boolean) => {
    setSaved(false)
    // ONE key moves; every other key stays as the switches show it (the whole set is what the PATCH sends).
    setWant((cur) => (on ? (cur.includes(key) ? cur : [...cur, key]) : cur.filter((k) => k !== key)))
  }
  const state = (key: string): KeyState => {
    const on = want.includes(key)
    return { shown: true, on, lock: false, disabled: fixed || busy, changed: !fixed && on !== held.includes(key) }
  }

  const save = async () => {
    setBusy(true)
    try {
      const p = await patchMentorSwitches(mentorId, want, { dryRun: false }, { token: token ?? undefined })
      setHeld(p.mentor_switches); setWant(p.mentor_switches); setSaved(true); setPlan(null)
      // Re-read for the Changes list: the new line is the server's, with its own time and author. A failed
      // re-read leaves the saved card as it is — the save itself has landed.
      getMentorDetail(mentorId, { token: token ?? undefined })
        .then((d) => { setRows(d.history); onSaved?.(p.mentor_switches, d.history) })
        .catch(() => onSaved?.(p.mentor_switches, undefined))
    } catch (e) { setRefusal(refuse(e)) } finally { setBusy(false) }
  }

  const line = (): string => {
    if (saved) return t('admin.permEditor.saved', { name })
    if (!dirty) return t('admin.permEditor.noChange', { name })
    if (!plan) return ''
    const names = (keys: string[]) => keys.map((k) => `“${permName(t, k)}”`).join(', ')
    const added = plan.mentor_switches.filter((k) => !held.includes(k))
    const removed = held.filter((k) => box.keys.includes(k) && !plan.mentor_switches.includes(k))
    const parts: string[] = []
    if (added.length) parts.push(t('admin.permEditor.gives', { name, list: names(added) }))
    if (removed.length) parts.push(t('admin.permEditor.takes', { name, list: names(removed) }))
    if (plan.affected_scholars > 0) parts.push(mentorSwitchConsequence(plan, t))
    parts.push(t('admin.permEditor.nothingElse'))
    return parts.join(' ')
  }

  const keys = box.keys.filter((k): k is MentorSwitchKey => k in MENTOR_SWITCH_I18N)
  const resetTo = [...MENTOR_SWITCH_DEFAULT_ON]
  return (<>
    <section className="rounded-xl border bg-ground-0 px-4 pt-4 shadow-sm sm:px-5"
      aria-labelledby={`mentor-perm-${mentorId}`} data-testid="mentor-permissions">
      <h2 id={`mentor-perm-${mentorId}`} className="text-base font-semibold text-ground-900">
        {t('admin.permEditor.title', { name })}
      </h2>
      <p className="mt-0.5 text-sm text-ground-500" data-testid={fixed ? 'perm-fixed' : 'perm-intro'}>
        {fixed ? t('admin.permEditor.fixed', { name }) : t('admin.permEditor.intro', { name })}</p>
      <div className="mt-3 grid gap-3 pb-4">
        <BoxShell title={t('admin.mentors.switches.box')} testId="perm-section-mentors"
          on={keys.filter((k) => want.includes(k)).length} of={keys.length}>
          {keys.map((key) => {
            const soon = mentorSwitchInactive(box, key)
            const hint = t(mentorSwitchHintKey(key))
            return (
              <SwitchRow key={key} id={key} label={t(MENTOR_SWITCH_I18N[key])} k={state(key)}
                tag={soon ? t(MENTOR_SWITCH_NOT_ACTIVE_TAG) : undefined}
                desc={soon ? `${hint} ${t(MENTOR_SWITCH_NOT_ACTIVE_LINE)}` : hint}
                onFlip={(v) => flip(key, v)} />
            )
          })}
        </BoxShell>
        {!fixed && <p className="text-xs text-ground-500">{t('admin.permEditor.footnote')}</p>}
      </div>
      {!fixed && (
        <PermSaveBar refusal={refusal} text={line()} reset
          resetOff={busy || sameSet(want, resetTo)} onReset={() => { setSaved(false); setWant(resetTo) }}
          resetLabel={t('admin.permEditor.reset', { preset: t('admin.role.mentor') })}
          saveOff={!dirty || busy || !!refusal || !plan} onSave={save} />
      )}
    </section>
    {!fixed && <PermissionHistory rows={rows ?? []} name={name} role="mentor" />}
  </>)
}
