'use client'

/**
 * The STR-route block of the household-income wizard (`./IncomeWizard.tsx`), moved out whole: the
 * STR proof + the earner's IC cluster, the supplementary (salary slip / EPF) fold, and nothing
 * else. A MOVE ONLY: the JSX is the JSX it was; the values it closed over now arrive as props.
 */
import type { ReactNode } from 'react'
import type { ApplicantDocument } from '@/lib/api'
import { clusterDocKey } from '@/lib/documentHelp'
import type { WorkingMember } from '@/lib/incomeWizard'
import IncomeClusterCoach from '../IncomeClusterCoach'
import { docKey, CollapsibleSection } from './cards'
import { CLUSTER_COACH_DOCS, type RenderCard } from './incomeWizardParts'

export default function IncomeStrRoute({
  compulsory, optional, utilityDocs, ordered, strComplete, iq, t, renderCard,
  helpFor, titleFor, strEarnerDocs, e, strAnchor, strIcMembers, strIcCard, docs, token, lang,
}: {
  compulsory: string[]
  optional: string[]
  utilityDocs: string[]
  ordered: (docs: string[]) => string[]
  strComplete: boolean
  iq: (k: string) => string
  t: (key: string) => string
  renderCard: RenderCard
  helpFor: (dt: string) => string | undefined
  titleFor: (dt: string) => string | undefined
  strEarnerDocs: Set<string>
  e: string
  strAnchor: string
  strIcMembers: WorkingMember[]
  strIcCard: (m: WorkingMember) => ReactNode
  docs: ApplicantDocument[]
  token: string | null
  lang: string
}) {
  const STR_EARNER_DOCS = strEarnerDocs
  return (
        <div className="space-y-3 pt-1">
          {/* THE GROUP: the STR proof + the earner's IC (+ a relationship doc for mother/guardian).
              Each card names the earner ("Father's STR document", "Father's IC"), so the box needs no
              header. Green BORDER (no fill) + a "Complete" badge once every compulsory doc is on file.
              Supplementary income evidence (salary slip / EPF / utilities) renders BELOW, outside the box. */}
          <div className={`md:rounded-lg md:border md:bg-ground-50/60 md:p-2.5 space-y-2 ${
            strComplete ? 'border-positive-300' : 'border-ground-100'}`}>
            {strComplete && (
              <div className="flex justify-end">
                <span className="inline-flex items-center gap-1 rounded-full border border-positive-200 bg-positive-100 px-2 py-0.5 text-[10px] font-bold text-positive-700">
                  <svg className="h-2.5 w-2.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M20 6 9 17l-5-5" />
                  </svg>
                  {iq('clusterDone')}
                </span>
              </div>
            )}
            {ordered(compulsory).map((dt) => (
              <div key={dt}>
                {renderCard(dt, { required: true, helpOverride: helpFor(dt), titleOverride: titleFor(dt),
                  ...(STR_EARNER_DOCS.has(dt) ? { member: e, legacyBlank: true } : {}),
                  suppressCoach: CLUSTER_COACH_DOCS.has(dt) })}
                {/* The single cluster coach rides directly under the most recently uploaded cluster doc. */}
                {e && clusterDocKey(dt, '') === strAnchor && (
                  <div className="mt-2"><IncomeClusterCoach member={e} route="str" docs={docs} token={token} t={t} lang={lang} /></div>
                )}
              </div>
            ))}
            {strIcMembers.map((m) => <div key={docKey('parent_ic', m)}>{strIcCard(m)}</div>)}
          </div>
          {/* Supplementary income evidence (salary slip / EPF) — optional on the STR route (the STR
              already evidences income), so it folds into a quiet collapsible (default closed) like
              Utilities, so it never adds to the wall. Utilities render once in the shared block below. */}
          {(() => {
            const supp = ordered(optional).filter((dt) => !utilityDocs.includes(dt))
            if (supp.length === 0) return null
            return (
              <CollapsibleSection
                tone="optional"
                title={iq('supplementaryTitle')}
                summary={iq('supplementaryNote')}
                openLabel={t('scholarship.docs.add')}
                hideLabel={t('scholarship.docs.hide')}
              >
                <div className="space-y-3">
                  {supp.map((dt) => (
                    <div key={dt}>
                      {renderCard(dt, { required: false, helpOverride: helpFor(dt), titleOverride: titleFor(dt),
                        ...(STR_EARNER_DOCS.has(dt) ? { member: e, legacyBlank: true } : {}),
                        suppressCoach: CLUSTER_COACH_DOCS.has(dt) })}
                      {e && clusterDocKey(dt, '') === strAnchor && (
                        <div className="mt-2"><IncomeClusterCoach member={e} route="str" docs={docs} token={token} t={t} lang={lang} /></div>
                      )}
                    </div>
                  ))}
                </div>
              </CollapsibleSection>
            )
          })()}
        </div>
  )
}
