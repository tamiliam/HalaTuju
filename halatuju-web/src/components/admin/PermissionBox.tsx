'use client'

import { useId, useState, type ReactNode } from 'react'
import Toggle from '@/components/Toggle'
import { useT } from '@/lib/i18n'
import { controlKeys, layoutPlace, type PermBox, type PermRow, type PermSub } from '@/lib/permissionLayout'
import { permName } from './permName'

/**
 * Sprint M2d: one BOX of the Permissions tab (D5) and the rows the layout puts in it (D2, D4) — split
 * out of `PermissionEditor` (file cap), travelling in the same lazy chunk (`'ad'`): only the editor
 * imports it.
 *
 * It draws; it decides nothing. Every key's state (`KeyState`) is the editor's, worked out from the
 * server's answer; a click goes back to the editor (`onSwitch`, `onTri`), which keeps the working set.
 */

/** One key as the card draws it. `lock` = the server will not let this viewer give it (M3c A12, `not_held`:
 *  they do not hold it themselves): a padlock, never a reason. `disabled` adds the card's own reasons (fixed, busy, Quality check). */
export interface KeyState {
  shown: boolean
  on: boolean
  lock: boolean
  disabled: boolean
  changed: boolean
  /** TD-965 B2: an i18n key for one line under the words saying why the switch is disabled (an extra
   *  switch whose row is at No access: `admin.permEditor.needsView`). */
  note?: string
}

export type KeyStates = (key: string) => KeyState

/** The padlock (D4). Decorative: the control is disabled, and the one legend line says why. */
export function Padlock({ className = 'h-3.5 w-3.5' }: { className?: string }) {
  return (
    <svg className={`shrink-0 ${className}`} viewBox="0 0 16 16" fill="none" stroke="currentColor"
      strokeWidth="1.6" aria-hidden="true" data-testid="perm-padlock">
      <rect x="3" y="7" width="10" height="7" rx="1.5" />
      <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" />
    </svg>
  )
}

export function ChangedPill() {
  const { t } = useT()
  return (
    <span className="rounded-full bg-primary-50 px-2 py-px text-[11px] font-semibold text-primary-700">
      {t('admin.permEditor.changed')}
    </span>
  )
}

/** D5: a collapsible box — a button with `aria-expanded` and a chevron, open on load, with "N of M on".
 *  Collapsing only hides the rows; the working set lives in the editor and is kept. */
export function BoxShell({ title, on, of, testId, children }: {
  title: string
  on: number
  of: number
  testId: string
  children: ReactNode
}) {
  const { t } = useT()
  const [open, setOpen] = useState(true)
  const rowsId = useId()
  return (
    <section className="overflow-hidden rounded-lg border border-ground-200 bg-ground-0" data-testid={testId}>
      <button type="button" aria-expanded={open} aria-controls={rowsId} onClick={() => setOpen(!open)}
        className="flex min-h-11 w-full items-center gap-2.5 px-4 py-3 text-left hover:bg-ground-50">
        <svg className={`h-4 w-4 shrink-0 text-ground-500 transition-transform motion-reduce:transition-none ${
          open ? '' : '-rotate-90'}`} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2"
          aria-hidden="true">
          <path d="M5 7.5l5 5 5-5" />
        </svg>
        <h3 className="flex-1 text-[15px] font-semibold text-ground-900">{title}</h3>
        <span className="whitespace-nowrap rounded-full bg-primary-50 px-2 py-0.5 text-xs font-semibold text-primary-700"
          data-testid={`${testId}-count`}>
          {t('admin.permEditor.boxCount', { n: String(on), m: String(of) })}
        </span>
      </button>
      <div id={rowsId} hidden={!open} className="divide-y divide-ground-100 border-t border-ground-200">
        {children}
      </div>
    </section>
  )
}

const SEGMENTS = 'flex w-full gap-1 rounded-lg bg-ground-100 p-1 sm:w-auto'
const segment = (on: boolean) => `inline-flex min-h-11 min-w-0 flex-auto items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-2.5 text-center text-sm font-medium leading-tight disabled:cursor-not-allowed ${
  on ? 'bg-ground-0 text-ground-900 shadow-sm' : 'text-ground-600 hover:text-ground-900 disabled:text-ground-400 disabled:hover:text-ground-400'}`

/** D2: "No access / View / View and change" over a page's `.view` and `.edit` — the 44 px segmented
 *  pattern of `DisplaySegments` (copied, not imported: that module carries the theme and the toast).
 *  TD-965 B2: an option is disabled when picking it would add or take away a key that is disabled — a locked
 *  key (the ceiling, `not_held`, also over today's keys), Applications under Quality check — or, for "No
 *  access", take away one of the row's extra switches that is (`subs`, the ones on screen). */
function Tri({ label, view, edit, subs, onPick }: {
  label: string
  view: KeyState
  edit: KeyState
  subs: readonly KeyState[]
  onPick: (level: 0 | 1 | 2) => void
}) {
  const { t } = useT()
  const value = edit.on ? 2 : view.on ? 1 : 0
  const blocked = (level: 0 | 1 | 2) => (level === value ? view.disabled && edit.disabled
    : (((level >= 1) !== view.on) && view.disabled) || (((level === 2) !== edit.on) && edit.disabled)
      || (level === 0 && subs.some((s) => s.on && s.disabled)))
  const options = [
    { level: 0 as const, text: t('admin.permEditor.level.none'), key: view },
    { level: 1 as const, text: t('admin.permEditor.level.view'), key: view },
    { level: 2 as const, text: t('admin.permEditor.level.edit'), key: edit },
  ]
  return (
    <div role="radiogroup" aria-label={label} className={SEGMENTS}>
      {options.map((o) => (
        <button key={o.level} type="button" role="radio" aria-checked={value === o.level}
          disabled={blocked(o.level)} onClick={() => { if (value !== o.level) onPick(o.level) }}
          className={segment(value === o.level)}>
          {o.level > 0 && o.key.lock && <Padlock />}
          {o.text}
        </button>
      ))}
    </div>
  )
}

/** One switch, with its padlock when locked (D4). */
function Switch({ label, k, onSwitch }: { label: string; k: KeyState; onSwitch: (on: boolean) => void }) {
  const toggle = <Toggle on={k.on} disabled={k.disabled} label={label} onChange={onSwitch} />
  if (!k.lock) return toggle
  return <span className="inline-flex items-center gap-1 text-ground-400"><Padlock />{toggle}</span>
}

function Words({ name, desc, changed, locked, note }: {
  name: string; desc: string; changed: boolean; locked: boolean; note?: string
}) {
  return (
    <div className="min-w-0 flex-[1_1_16rem]">
      <div className={`flex flex-wrap items-center gap-2 text-sm font-semibold ${locked ? 'text-ground-500' : 'text-ground-900'}`}>
        {name}
        {changed && <ChangedPill />}
      </div>
      <div className="text-[13px] text-ground-500">{desc}</div>
      {note && <div className="text-xs text-ground-500" data-testid="perm-needs-view-note">{note}</div>}
    </div>
  )
}

/** S2 / M4a: rows WORDED instead of switched on this card (row id -> the i18n key of its words): no control,
 *  no sub-items. An organisation admin's Payments row: it comes with Organisation admin powers. */
export type RowWords = Readonly<Record<string, string>>

/** A box's count (D5): M = its enabled controls (a three-way once, sub-items each), N = those on. A worded
 *  row counts nothing. */
export function countBox(box: PermBox, ks: KeyStates, worded?: RowWords): { on: number; of: number } {
  const counted = box.rows.filter((r) => !worded?.[r.id]).flatMap((r) => [
    ...(r.control.kind === 'info' ? [] : [ks(controlKeys(r.control)[0])]),
    ...(r.subs ?? []).map((s) => ks(s.key)),
  ]).filter((k) => k.shown && !k.lock)
  return { on: counted.filter((k) => k.on).length, of: counted.length }
}

/** A row is drawn when its control or one of its sub-items is served; an Overview row always. */
const rowShown = (r: PermRow, ks: KeyStates) => (r.control.kind === 'info' && !r.subs)
  || controlKeys(r.control).some((k) => ks(k).shown) || (r.subs ?? []).some((s) => ks(s.key).shown)

export function LayoutBox({ box, ks, onSwitch, onTri, worded }: {
  box: PermBox
  ks: KeyStates
  onSwitch: (key: string, on: boolean) => void
  /** `subs`: the row's extra switches and their companions, which "No access" clears. */
  onTri: (view: string, edit: string, level: 0 | 1 | 2, subs: readonly string[]) => void
  worded?: RowWords
}) {
  const { t } = useT()
  const rows = box.rows.filter((r) => !!worded?.[r.id] || rowShown(r, ks))
  const { on, of } = countBox(box, ks, worded)
  const sub = (s: PermSub) => {
    const k = ks(s.key)
    if (!k.shown) return null
    return (
      <div key={s.key} data-key={s.key} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-1.5">
        <Words name={t(s.name)} desc={t(s.desc)} changed={k.changed} locked={k.lock} note={k.note && t(k.note)} />
        <Switch label={t(s.name)} k={k} onSwitch={(v) => onSwitch(s.key, v)} />
      </div>
    )
  }
  const control = (r: PermRow) => {
    const c = r.control
    if (c.kind === 'tri' && ks(c.view).shown) {
      const subs = r.subs ?? []
      return <Tri label={t(r.name)} view={ks(c.view)} edit={ks(c.edit)} subs={subs.map((s) => ks(s.key)).filter((k) => k.shown)}
        onPick={(level) => onTri(c.view, c.edit, level, subs.flatMap((s) => [s.key, ...(s.also ?? [])]))} />
    }
    if (c.kind === 'switch' && ks(c.key).shown) {
      return <Switch label={t(r.name)} k={ks(c.key)} onSwitch={(v) => onSwitch(c.key, v)} />
    }
    return null
  }
  return (
    <BoxShell title={t(box.title)} on={on} of={of} testId={`perm-box-${box.id}`}>
      {rows.map((r) => {
        const words = worded?.[r.id]
        if (words) {
          return (
            <div key={r.id} data-row={r.id} data-worded="true" className="grid gap-2 px-4 py-3">
              <Words name={t(r.name)} desc={t(words)} changed={false} locked={false} />
            </div>
          )
        }
        const keys = controlKeys(r.control).map(ks)
        const subs = (r.subs ?? []).filter((s) => ks(s.key).shown)
        return (
          <div key={r.id} data-row={r.id} className="grid gap-2 px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
              <Words name={t(r.name)} desc={t(r.desc)} changed={keys.some((k) => k.changed)}
                locked={keys.length > 0 && keys.every((k) => k.lock)} />
              {control(r)}
            </div>
            {subs.length > 0 && (
              <div className="ml-3 grid border-l-2 border-ground-200 pl-3">{subs.map(sub)}</div>
            )}
          </div>
        )
      })}
    </BoxShell>
  )
}

type Translate = ReturnType<typeof useT>['t']

/** TD-965 B2: where a power can be given, worded from the served keys (`given_as`) and the layout's own names:
 *  "<row>: View", "<row>: View and change" (a row named at both reads once, at the higher) or "<row>: <switch>".
 *  No keys: the organisation admin's alone. */
export function givenTag(t: Translate, keys: readonly string[] | undefined): string {
  if (!keys?.length) return t('admin.permLayout.orgAdminPowers.kept')
  const places = keys.map(layoutPlace)
  const where = keys.flatMap((key, i) => {
    const p = places[i]
    if (!p) return [permName(t, key)]
    if (p.at === 'view' && places.some((q) => q?.row === p.row && q.at === 'edit')) return []
    const what = p.at === 'sub' ? t(p.sub.name) : t(`admin.permEditor.level.${p.at}`)
    return [t('admin.permLayout.orgAdminPowers.at', { page: t(p.row.name), what })]
  })
  return t('admin.permLayout.orgAdminPowers.givable', { where: where.join(', ') })
}

/** Not a power the server lists (it is a Team door), so not in `given_as`: the organisation admin's alone. */
const INVITE_ADMIN = 'invite_admin'

/** S2 / M4a (owner Q1): an organisation admin's card — the "Organisation admin powers" switch, with the plain
 *  list of what it brings (the server's `org_admin_powers.powers`, in its order, then Invite an Admin). Only a
 *  super edits the card; on any other it is drawn as held, disabled (the card's own line says why). TD-965 B2:
 *  each power carries where it can be given (`givenTag`), once the server serves `given_as`. */
export function PowersRow({ powers, givenAs, k, onSwitch }: {
  powers: readonly string[]
  givenAs?: Readonly<Record<string, readonly string[]>>
  k: KeyState
  onSwitch: (on: boolean) => void
}) {
  const { t } = useT()
  const name = t('admin.permLayout.orgAdminPowers.name')
  const listed = powers.includes(INVITE_ADMIN) ? powers : [...powers, INVITE_ADMIN]
  return (
    <section className="rounded-lg border border-ground-200 bg-ground-0 px-4 py-3" data-testid="perm-org-admin-powers">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <Words name={name} desc={t('admin.permLayout.orgAdminPowers.desc')} changed={k.changed} locked={false} />
        <Switch label={name} k={k} onSwitch={onSwitch} />
      </div>
      <ul className="mt-2 ml-3 list-disc pl-4 text-[13px] text-ground-600" data-testid="perm-org-admin-powers-list">
        {listed.map((p) => (
          <li key={p} data-power={p}>
            {t(`admin.permLayout.orgAdminPowers.power.${p}`)}
            {(givenAs || p === INVITE_ADMIN) && (
              <span className="ml-2 inline-block rounded-full bg-ground-100 px-2 py-px text-[11px] font-semibold text-ground-600"
                data-testid={`perm-given-${p}`}>{givenTag(t, givenAs?.[p])}</span>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** One switch row of a plain list (a Reviewers key, a Mentor key): name, hint, the "changed" pill, an optional
 *  tag ("Not active yet") and extra lines, and the switch. The editor's `KeyRow` and the Mentors tab share it. */
export function SwitchRow({ id, label, desc, tag, k, onFlip, children }: {
  id: string
  label: string
  desc?: string
  tag?: string
  k: KeyState
  onFlip: (on: boolean) => void
  children?: ReactNode
}) {
  return (
    <div data-key={id} className="flex items-center justify-between gap-4 px-4 py-3">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ground-900">
          {label}
          {tag && (
            <span className="rounded-full bg-ground-100 px-2 py-px text-[11px] font-semibold text-ground-600"
              data-testid={`perm-tag-${id}`}>{tag}</span>
          )}
          {k.changed && <ChangedPill />}
        </div>
        {desc && <div className="text-[13px] text-ground-500">{desc}</div>}
        {children}
      </div>
      <Toggle on={k.on} disabled={k.disabled} label={label} onChange={onFlip} />
    </div>
  )
}

/** D8: the consequence line, Reset and Save in a bar that stays in view at the foot of the card while it
 *  scrolls (sticky, safe-area aware; the admin shell has no bottom bar to collide with). */
export function PermSaveBar({ refusal, text, reset, resetOff, onReset, resetLabel, saveOff, onSave }: {
  refusal: { message: string } | null
  text: string
  reset: boolean
  resetOff: boolean
  onReset: () => void
  resetLabel: string
  saveOff: boolean
  onSave: () => void
}) {
  const { t } = useT()
  return (
    <div data-testid="perm-save-bar"
      className="sticky bottom-0 z-10 -mx-4 grid gap-2.5 border-t border-ground-200 bg-ground-0 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:-mx-5 sm:px-5">
      {refusal ? (
        <div role="alert" className="rounded-lg bg-critical-50 px-3.5 py-2.5 text-sm text-critical-700">
          {refusal.message}
        </div>
      ) : text ? (
        <div role="status" className="rounded-lg bg-primary-50 px-3.5 py-2.5 text-sm text-ground-900">{text}</div>
      ) : null}
      <div className="flex flex-wrap justify-end gap-2.5">
        {/* T3 review: no "back to the preset" for somebody not active or sitting in no table. */}
        {reset && (
          <button type="button" disabled={resetOff} data-testid="perm-reset" onClick={onReset}
            className="min-h-11 rounded-lg border border-ground-300 px-4 text-sm font-medium text-ground-700 hover:bg-ground-50 disabled:opacity-50">
            {resetLabel}
          </button>)}
        <button type="button" onClick={onSave} disabled={saveOff}
          className="min-h-11 rounded-lg bg-brand-fill px-4 text-sm font-medium text-brand-fill-ink hover:bg-brand-fill-hover disabled:opacity-50">
          {t('admin.permEditor.save')}
        </button>
      </div>
    </div>
  )
}
