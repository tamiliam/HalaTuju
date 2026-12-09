'use client'

// Shared structured-family-roster editor — Father/Mother (name + coded profession),
// an optional brother/sister/guardian pool, and the two sibling steppers (which
// derive first-in-family). Used by BOTH the /scholarship/application "Your story"
// step AND the /profile Family & Background card, against the SAME field names, so
// the two surfaces are identical and agree. i18n reuses the existing
// `scholarship.nextSteps.story.cardA.*` keys — no new strings.
import { PROFESSION_GROUPS, FAMILY_ROLES, MAX_OTHER_MEMBERS, MEMBER_NAME_MAX, isValidPersonName, memberNameMissing, type FamilyRole, type OtherMember } from '@/lib/familyRoster'
import FieldLabel from '@/components/FieldLabel'
import InfoTip from '@/components/InfoTip'

type TFn = (key: string) => string
const CA = 'scholarship.nextSteps.story.cardA'

/** The roster sub-form shared by DetailsFormState (Story) and the /profile page. */
export interface FamilyRosterForm {
  fatherName: string
  fatherOccupation: string
  fatherOccupationOther: string
  motherName: string
  motherOccupation: string
  motherOccupationOther: string
  otherFamilyMembers: OtherMember[]
  siblingsInSchool: number
  siblingsInTertiary: number          // "in college or university NOW"
  // null = not answered yet (an old answer); never defaulted to 0 on save.
  siblingsFinishedTertiary: number | null
  siblingsFinishedAway: number | null
}

/** Profession <select> with grouped options (employed / informal / not-working).
 *  Codes mirror the backend family.PROFESSION_CHOICES; labels are i18n.
 *  drift-test: halatuju-web/src/lib/__tests__/familyRosterDrift.test.ts */
function ProfessionSelect({ value, onChange, t }: { value: string; onChange: (v: string) => void; t: TFn }) {
  return (
    <select className="input" value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t(`${CA}.professionPlaceholder`)}</option>
      {PROFESSION_GROUPS.map((g) => g.groupKey === null
        ? g.codes.map((code) => (
          <option key={code} value={code}>{t(`${CA}.prof.${code}`)}</option>
        ))
        : (
          <optgroup key={g.groupKey} label={t(`${CA}.group.${g.groupKey}`)}>
            {g.codes.map((code) => (
              <option key={code} value={code}>{t(`${CA}.prof.${code}`)}</option>
            ))}
          </optgroup>
        ))}
    </select>
  )
}

/** Phase 2B — the contextual sub-panel shown when a roster member's occupation is
 *  'unemployed': why + since-when + a soft EPF nudge. Reason/since save to income_nonearning
 *  (application-scoped), so it only appears when the caller supplies the nonEarning props. */
function UnemployedPanel({ member, detail, onChange, t }: {
  member: string
  detail?: { reason?: string; since?: string }
  onChange: (member: string, patch: { reason?: string; since?: string }) => void
  t: TFn
}) {
  const U = `${CA}.unemployed`
  return (
    <div className="rounded-md bg-info-50 ring-1 ring-info-100 p-3 space-y-2">
      <div>
        <FieldLabel>{t(`${U}.since`)}</FieldLabel>
        <input type="month" className="input" value={detail?.since || ''}
          onChange={(e) => onChange(member, { since: e.target.value })} />
      </div>
      <div>
        <FieldLabel>{t(`${U}.reason`)}</FieldLabel>
        <input className="input" maxLength={200} placeholder={t(`${U}.reasonPlaceholder`)}
          value={detail?.reason || ''} onChange={(e) => onChange(member, { reason: e.target.value })} />
      </div>
      <p className="flex items-start gap-1.5 text-xs text-ground-500">
        <span aria-hidden>ⓘ</span> {t(`${U}.epfNudge`)}
      </p>
    </div>
  )
}

/** One quiet hint under the select for 'unemployed_recent' (job ended in the last 12 months). */
function RecentUnemployedHint({ t }: { t: TFn }) {
  return (
    <p className="flex items-start gap-1.5 text-xs text-ground-500">
      <span aria-hidden>ⓘ</span> {t(`${CA}.recentUnemployedHint`)}
    </p>
  )
}

/** A +/− stepper for a sibling count. null reads as 0 on screen but is not saved as 0. `max` caps it.
 *  Each button is a 44 px tap area around a 36 px circle (phone standard). */
function CountStepper({ value, onChange, max, name }: {
  value: number | null; onChange: (v: number) => void; max?: number; name?: string
}) {
  const n = value ?? 0
  const btn = 'flex items-center justify-center max-md:min-h-11 max-md:min-w-11 md:h-9 md:w-9'
  const ring = 'flex h-9 w-9 items-center justify-center rounded-full border border-ground-300 text-lg leading-none text-ground-600 hover:bg-ground-100'
  return (
    <div className="flex items-center gap-1">
      <button type="button" aria-label={name ? `${name} -` : 'decrease'} className={btn}
        onClick={() => onChange(Math.max(0, n - 1))}><span className={ring}>−</span></button>
      <span className="w-6 text-center text-sm font-semibold tabular-nums">{n}</span>
      <button type="button" aria-label={name ? `${name} +` : 'increase'} className={btn}
        disabled={max != null && n >= max}
        onClick={() => onChange(max != null ? Math.min(max, n + 1) : n + 1)}><span className={ring}>+</span></button>
    </div>
  )
}

export default function FamilyRosterFields({
  form, onUpdate, onUpdateMember, onAddMember, onRemoveMember, t, profileStyle = false,
  nonEarning, onUpdateNonEarning,
}: {
  form: FamilyRosterForm
  // Phase 2B — unemployment detail {member: {reason, since}}, application-scoped. Supplied only
  // by the /apply Story tab (has an application); omitted on /profile, so the sub-panel is dark there.
  nonEarning?: Record<string, { reason?: string; since?: string }>
  onUpdateNonEarning?: (member: string, patch: { reason?: string; since?: string }) => void
  // Non-generic so both callers' updaters (Story's wider DetailsFormState updater and
  // /profile's FamilyRosterForm updater) are assignable. The roster only updates string
  // (name/occupation) and number (sibling counts) fields via this; the member-pool
  // array goes through onUpdateMember.
  onUpdate: (key: keyof FamilyRosterForm, value: string | number | null) => void
  onUpdateMember: (i: number, patch: Partial<OtherMember>) => void
  onAddMember: () => void
  onRemoveMember: (i: number) => void
  t: TFn
  // /profile variant: nothing here is compulsory (no required asterisks), Father/Mother
  // render as small uppercase grey sub-headings (matching "YOUR BROTHERS & SISTERS"),
  // and the top separator above the siblings block is dropped. Story (/apply) keeps the
  // default (required + plain labels + separator).
  profileStyle?: boolean
}) {
  const req = !profileStyle
  const parentLabelClass = profileStyle
    ? 'text-[11px] font-semibold uppercase tracking-wider text-ground-500'
    : 'text-sm font-medium text-ground-700'
  return (
    <div className="space-y-5">
      {/* ── Parents / guardians ─────────────────────────────────────────── */}
      <div className="space-y-4">
        {(['father', 'mother'] as const).map((who) => {
          const nameKey = `${who}Name` as const
          const occKey = `${who}Occupation` as const
          const otherKey = `${who}OccupationOther` as const
          return (
            <div key={who} className="space-y-2">
              <p className={parentLabelClass}>{t(`${CA}.${who}`)}</p>
              <div className="grid gap-2 sm:grid-cols-2">
                <div>
                  <FieldLabel required={req}>{t(`${CA}.name`)}</FieldLabel>
                  <input className="input" maxLength={200}
                    value={form[nameKey]} onChange={(e) => onUpdate(nameKey, e.target.value)} />
                  {!isValidPersonName(form[nameKey]) && (
                    <p className="mt-1 text-xs text-critical-600">{t(`${CA}.nameInvalid`)}</p>
                  )}
                </div>
                <div>
                  <FieldLabel required={req}>{t(`${CA}.profession`)}</FieldLabel>
                  <ProfessionSelect value={form[occKey]} onChange={(v) => onUpdate(occKey, v)} t={t} />
                </div>
              </div>
              {form[occKey] === 'unemployed_recent' && <RecentUnemployedHint t={t} />}
              {form[occKey] === 'other' && (
                <input className="input" maxLength={120}
                  placeholder={t(`${CA}.otherSpecify`)}
                  value={form[otherKey]} onChange={(e) => onUpdate(otherKey, e.target.value)} />
              )}
              {form[occKey] === 'unemployed' && onUpdateNonEarning && (
                <UnemployedPanel member={who} detail={nonEarning?.[who]}
                  onChange={onUpdateNonEarning} t={t} />
              )}
            </div>
          )
        })}

        {/* Optional member pool */}
        {form.otherFamilyMembers.map((m, i) => (
          <div key={i} className="space-y-2 border-t border-ground-100 pt-3 md:rounded-lg md:border md:border-ground-200 md:bg-ground-0 md:p-3">
            <div className="flex items-start gap-2">
              <div className="flex-1 grid gap-2 sm:grid-cols-2">
                <select className="input" value={m.role}
                  onChange={(e) => onUpdateMember(i, { role: e.target.value as FamilyRole })}>
                  {FAMILY_ROLES.map((r) => {
                    const guardianTaken = r === 'guardian'
                      && form.otherFamilyMembers.some((mm, j) => j !== i && mm.role === 'guardian')
                    return <option key={r} value={r} disabled={guardianTaken}>{t(`${CA}.role.${r}`)}</option>
                  })}
                </select>
                <ProfessionSelect value={m.occupation} onChange={(v) => onUpdateMember(i, { occupation: v })} t={t} />
              </div>
              <button type="button" onClick={() => onRemoveMember(i)} aria-label={t(`${CA}.remove`)}
                className="mt-1.5 shrink-0 text-ground-400 hover:text-critical-600 text-lg leading-none">×</button>
            </div>
            <div>
              <FieldLabel required={req}>{t(`${CA}.memberName`)}</FieldLabel>
              <input className={memberNameMissing(m) ? 'input border-critical-500' : 'input'} maxLength={MEMBER_NAME_MAX}
                aria-label={t(`${CA}.memberName`)} value={m.name ?? ''}
                onChange={(e) => onUpdateMember(i, { name: e.target.value })} />
              {memberNameMissing(m) && <p className="mt-1 text-xs text-critical-600">{t(`${CA}.memberNameRequired`)}</p>}
              {!isValidPersonName(m.name) && <p className="mt-1 text-xs text-critical-600">{t(`${CA}.nameInvalid`)}</p>}
            </div>
            {m.occupation === 'unemployed_recent' && <RecentUnemployedHint t={t} />}
            {m.occupation === 'other' && (
              <input className="input" maxLength={120}
                placeholder={t(`${CA}.otherSpecify`)}
                value={m.occupation_other || ''}
                onChange={(e) => onUpdateMember(i, { occupation_other: e.target.value })} />
            )}
            {m.occupation === 'unemployed' && m.role && onUpdateNonEarning && (
              <UnemployedPanel member={m.role} detail={nonEarning?.[m.role]}
                onChange={onUpdateNonEarning} t={t} />
            )}
          </div>
        ))}
        {form.otherFamilyMembers.length < MAX_OTHER_MEMBERS && (
          <div className="flex items-center gap-2">
            <button type="button" onClick={onAddMember}
              className="flex-1 rounded-lg border border-dashed border-ground-300 py-2 text-sm font-medium text-primary-600 hover:bg-ground-0 max-md:min-h-11">
              + {t(`${CA}.addMember`)}
            </button>
            <InfoTip text={t(`${CA}.addMemberTip`)} />
          </div>
        )}
      </div>

      {/* ── Brothers & sisters (compulsory steppers; derive first-in-family) ── */}
      <div className={profileStyle ? 'space-y-3 pt-4' : 'space-y-3 border-t border-ground-200 pt-4'}>
        <p className="text-[11px] font-semibold uppercase tracking-wider text-ground-500">
          {t(`${CA}.siblingsHeading`)}
        </p>
        <p className="text-xs text-ground-500">{t(`${CA}.siblingsHint`)}</p>
        <div className="flex items-center justify-between gap-3">
          <span className="text-sm text-ground-700">{t(`${CA}.siblingsSchool`)}</span>
          <CountStepper name={t(`${CA}.siblingsSchool`)} value={form.siblingsInSchool} onChange={(v) => onUpdate('siblingsInSchool', v)} />
        </div>
        <div className="flex items-center justify-between gap-3">
          <span className="text-sm text-ground-700">{t(`${CA}.siblingsTertiaryNow`)}</span>
          <CountStepper name={t(`${CA}.siblingsTertiaryNow`)} value={form.siblingsInTertiary} onChange={(v) => {
            onUpdate('siblingsInTertiary', v)
            // An old answer (finished = null) stays null until a sibling count changes; the student
            // saw the Finished stepper at 0, so from here on 0 is their answer.
            if (form.siblingsFinishedTertiary == null) onUpdate('siblingsFinishedTertiary', 0)
          }} />
        </div>
        <div className="flex items-center justify-between gap-3">
          <div>
            <span className="text-sm text-ground-700">{t(`${CA}.siblingsTertiaryFinished`)}</span>
            <p className="text-xs text-ground-500">{t(`${CA}.siblingsFinishedHint`)}</p>
          </div>
          <CountStepper name={t(`${CA}.siblingsTertiaryFinished`)} value={form.siblingsFinishedTertiary}
            onChange={(v) => {
              onUpdate('siblingsFinishedTertiary', v)
              // Moved out can never pass the finished count; finished 0 means none moved out.
              if (form.siblingsFinishedAway != null && form.siblingsFinishedAway > v) onUpdate('siblingsFinishedAway', v)
            }} />
        </div>
        {(form.siblingsFinishedTertiary ?? 0) > 0 && (
          <div className="space-y-2 rounded-lg bg-ground-100 p-3">
            <div className="flex items-center justify-between gap-3">
              <span className="text-sm text-ground-700">{t(`${CA}.siblingsFinishedAway`)}</span>
              <CountStepper name={t(`${CA}.siblingsFinishedAway`)} value={form.siblingsFinishedAway}
                max={form.siblingsFinishedTertiary ?? 0} onChange={(v) => onUpdate('siblingsFinishedAway', v)} />
            </div>
            <p className="text-xs text-ground-500">{t(`${CA}.siblingsAwayTip`)}</p>
          </div>
        )}
        {form.siblingsInTertiary === 0 && (form.siblingsFinishedTertiary ?? 0) === 0 && (
          <div className="flex items-center gap-1.5 rounded-lg border border-positive-200 bg-positive-50 p-2 text-sm text-positive-700">
            <span aria-hidden>✓</span> {t(`${CA}.firstInFamilyNote`)}
          </div>
        )}
      </div>
    </div>
  )
}
