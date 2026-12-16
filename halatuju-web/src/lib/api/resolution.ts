/**
 * Resolution tickets — the Student Action Centre: what we have asked the student for, and
 * what they send back.
 *
 * ⚠ `ResolutionItem` is one half of a keep-in-sync pair with `AdminResolutionItem` in
 * `admin-api/resolution.ts`; since TD-266 (2026-10-04) both declare exactly what the one
 * serializer sends.
 * drift-test: halatuju-web/src/lib/__tests__/webMirrorDrift.test.ts
 */
import { apiRequest } from './client'
import type { ApiOptions } from './client'

// ── Resolution tickets — the Student Action Centre (Sprint 4) ────────────
// A self-service "things to finish" queue. The backend raises a ticket for each
// verification gap (a missing/unreadable document, a mismatch the student must
// explain, or a fact to re-check). Officers can also raise free-text tickets.
// Each ticket carries a `kind` that decides how the student resolves it:
//   doc         → upload the named `doc_type`
//   explanation → type a short reply (POST /resolve/ with { text })
//   confirm     → review/fix the relevant section; the ticket auto-clears
//                 server-side once the underlying gap closes.
export interface ResolutionItem {
  id: number
  fact: string
  code: string
  // string[] supports the income reason codes' `members` list (e.g. ['father','brother']);
  // boolean supports flags like `needs_officer_eye` (the circuit-breaker escalation).
  params: Record<string, string | number | boolean | string[]>
  // TD-1054: who the household-size ask counted, e.g. [{who:'you',n:1},{who:'siblings',n:2}]; null on every other ask.
  counted?: { who: string; n: number }[] | null
  prompt: string
  // 'clarify'/'human' added by Check 2 STEP 2 (an AI student query / a reviewer-only item).
  kind: 'doc' | 'confirm' | 'explanation' | 'clarify' | 'human'
  doc_type: string
  status: string
  source: 'system' | 'officer' | 'check2'
  resolution_text: string
  created_at: string
  resolved_at: string | null
  // #74: when the STUDENT answered (upload, typed answer, confirm, "I don't have this"); null while open and for an admin or system close.
  answered_at?: string | null
  // Vircle setup task only: the account type Vircle's birth-year rule expects the student to
  // have registered ('principal' born ≤2008, 'child' after). null on every other item; a
  // payload predating the field degrades to 'principal' in the card (lib/vircleAccount.ts).
  vircle_expected?: 'principal' | 'child' | null
  // H7 + income S1b: the reasons a Check 2 document ask accepts for "I don't have this"; [] when it
  // cannot be declined (a post-award task, a question). `decline_list` names their label list
  // (a document type, or 'general'; null when not declinable). Read through lib/declineList.
  decline_reasons?: string[]
  decline_list?: string | null
  // Income S2: the owner-approved tier. 'useful' items sort after, fold, and stay out of the
  // progress bar; a payload predating the field reads as 'important' (lib/actionCentre isUseful).
  weight?: 'important' | 'useful'
  // A student-confirmed household_size_confirm whose live numbers have since changed (no tick).
  numbers_changed?: boolean
}

export async function getResolutionItems(
  options?: ApiOptions
): Promise<{ open: ResolutionItem[]; resolved: ResolutionItem[]; set_aside?: ResolutionItem[] }> {
  return apiRequest('/api/v1/scholarship/resolution-items/', options)   // trailing slash: no 301 on the hottest post-submit fetch
}

/** H7 + income S1b: "I don't have this" on a Check 2 document ask. `reason` is one of the item's
 *  `decline_reasons`; "other" needs a `note`. The ask closes and is never asked again. An ask that
 *  cannot be declined answers 400. */
export async function declineResolutionItem(
  id: number, reason: string, note: string, options?: ApiOptions,
): Promise<ResolutionItem> {
  return apiRequest(`/api/v1/scholarship/resolution-items/${id}/resolve/`, {
    method: 'POST',
    body: JSON.stringify({ reason, note }),
    ...options,
  })
}

export async function resolveResolutionItem(
  id: number,
  text: string,
  options?: ApiOptions,
  // The displayed question — sent so the backend can judge a typed answer's relevance
  // (Phase 2). Off-topic → response is `{ resolved: false, nudge }` (task stays open).
  question?: string,
  // V2a (2026-09-09): the eWallet ID now arrives via Vircle's Airtable callback, so the
  // Action Centre no longer sends this. Kept because the server still accepts (and
  // validates) a supplied value — an old cached bundle may send one.
  vircleId?: string,
  // Vircle setup only: the student's own claim of which account type they registered
  // ('principal'/'child') — stored on the item for the human reconciling a callback
  // `no_match`; the coaching happens in the card before this is sent.
  accountType?: string,
  // Vircle setup only (owner, 2026-09-10, off a real "confirmed but never registered" case):
  // the student's explicit tick that they installed AND registered before confirming. The
  // card refuses to send without it; the server stores the claim but does not require it,
  // so an old cached bundle keeps working.
  installedConfirmed?: boolean,
  // One-tap confirms only: the details the card SHOWED. The server refuses (409 params_changed)
  // when the ask's details have moved since the page loaded.
  shown?: Record<string, unknown>,
): Promise<ResolutionItem & { resolved?: boolean; nudge?: string }> {
  return apiRequest(`/api/v1/scholarship/resolution-items/${id}/resolve/`, {
    method: 'POST',
    body: JSON.stringify({
      text, question, vircle_id: vircleId, account_type: accountType,
      installed_confirmed: installedConfirmed, shown,
    }),
    ...options,
  })
}

