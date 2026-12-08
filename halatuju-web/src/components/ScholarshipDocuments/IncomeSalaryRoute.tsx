'use client'

/**
 * The salary-route block of the household-income wizard (`./IncomeWizard.tsx`), moved out whole:
 * one document block per ticked working member, then the optional IC cards. A MOVE ONLY: the JSX
 * is the JSX it was; the values it closed over now arrive as props.
 */
import type { ReactNode } from 'react'
import type { ApplicantDocument, ScholarshipApplication } from '@/lib/api'
import { clusterAnchorKey, clusterDocKey } from '@/lib/documentHelp'
import { declaredAmount, type MemberBlock, type WorkingMember } from '@/lib/incomeWizard'
import IncomeClusterCoach from '../IncomeClusterCoach'
import MemberIncomeGroup from '../scholarship/MemberIncomeGroup'
import { docKey } from './cards'
import { SaveFailedAlert } from './failedSaves'
import { CLUSTER_COACH_DOCS, type RenderCard } from './incomeWizardParts'

export default function IncomeSalaryRoute({
  blocks, docs, token, t, lang, iq, renderCard, memberHelp, memberTitle, memberIncomeShown,
  served, memberHasProof, hasSupportLetter, declared, saveDeclared, strIcMembers, strIcCard,
  saves, save,
}: {
  blocks: MemberBlock[]
  docs: ApplicantDocument[]
  token: string | null
  t: (key: string) => string
  lang: string
  iq: (k: string) => string
  renderCard: RenderCard
  memberHelp: (dt: string, m: string) => string | undefined
  memberTitle: (dt: string, m: string) => string | undefined
  memberIncomeShown: (m: WorkingMember) => boolean
  served: ScholarshipApplication['income_shown']
  memberHasProof: (m: WorkingMember) => boolean
  hasSupportLetter: (m: WorkingMember) => boolean
  declared: Partial<Record<WorkingMember, number>> | undefined
  saveDeclared: (m: WorkingMember, raw: string) => void
  strIcMembers: WorkingMember[]
  strIcCard: (m: WorkingMember) => ReactNode
  saves: Parameters<typeof SaveFailedAlert>[0]['saves']
  save: (patch: Record<string, unknown>) => void
}) {
  return (
        <div className="space-y-3 pt-1">
          {blocks.map((block) => {
            // This member's cluster coach rides under their most recently uploaded cluster doc.
            const salAnchor = clusterAnchorKey(docs, block.member, 'salary')
            const coach = (
              <div className="mt-2"><IncomeClusterCoach member={block.member} route="salary" docs={docs} token={token} t={t} lang={lang} /></div>
            )
            return (
            <div key={block.member} className="md:rounded-lg md:border md:border-ground-100 md:bg-ground-50/60 md:p-2.5 space-y-2">
              <p className="text-xs font-semibold text-ground-700">{iq(`member.${block.member}`)}</p>
              {block.compulsory.map(({ docType, member }) => (
                <div key={docKey(docType, member)}>
                  {renderCard(docType, { required: true, member,
                    helpOverride: memberHelp(docType, block.member),
                    titleOverride: memberTitle(docType, block.member),
                    suppressCoach: CLUSTER_COACH_DOCS.has(docType) })}
                  {clusterDocKey(docType, member) === salAnchor && coach}
                </div>
              ))}
              {/* Income — shown ANY ONE way (owner 2026-07-25); since TD-262 F2 the screen SAYS so:
                  three equal cards, the third opening in place to the cash/informal amount + its one
                  letter. Green once any one is shown. The group owns whether its cards are open. */}
              <MemberIncomeGroup
                block={block}
                t={t}
                iq={iq}
                shown={memberIncomeShown(block.member)}
                served={served}
                presenceFallback={memberHasProof(block.member)}
                declared={declaredAmount(declared, block.member)}
                hasSupportLetter={hasSupportLetter(block.member)}
                onDeclare={saveDeclared}
                renderCard={renderCard}
                memberHelp={memberHelp}
                memberTitle={memberTitle}
                clusterCoachDocs={CLUSTER_COACH_DOCS}
                docKeyOf={docKey}
                clusterDocKeyOf={clusterDocKey}
                salaryAnchor={salAnchor}
                coach={coach}
                docs={docs}
              />
            </div>
          )})}
          {strIcMembers.map((m) => (
            <div key={m} className="md:rounded-lg md:border md:border-ground-100 md:bg-ground-50/60 md:p-2.5 space-y-2">
              <p className="text-xs font-semibold text-ground-700">{iq(`member.${m}`)}</p>
              {strIcCard(m)}
            </div>
          ))}
          <SaveFailedAlert saves={saves} fields={['income_declared']} onRetry={save} iq={iq} />
        </div>
  )
}
