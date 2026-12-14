/**
 * Request #90 P2c/P2d1: the served card notes (`apps/scholarship/card_notes.py`), the rows under the
 * Identity, Academic, Pathway and (P2f2e, officers only) Income cards. Their own module so `documents.ts` stays under the size limit.
 */

/** Request #90 P2c (key document card-points-system.html v1.2, "The note under the cards"): ONE item of
 *  a card's "Found:" line. A missing document is one item (`chip` null, `state` 'missing'); a document on
 *  file that cannot be read at all is `state` 'unreadable'. */
export interface CardNoteFound {
  /** The document type (ic, results_slip, higher_results, offer_letter). */
  doc: string
  /** The chip track: ic, spm_slip, stpm, higher (Matric / Asasi / Diploma), offer. */
  track: string
  /** The chip key (type, name, ic_no, ic, subjects, results, kind, cgpa, pathway); null = the whole document. */
  chip: string | null
  state: 'amber' | 'red' | 'missing' | 'unreadable'
  /** Officers only, served for the record: no screen shows it (the point system is internal). */
  points?: number
  /** The chip's reason code ('' when none); 'unreadable' / 'not_readable' = it could not be read. */
  reason: string
  /** Income only: whose document it is (father, mother, guardian, brother, sister). */
  member?: string
  /** Income, the STR's Year chip only: the four-digit year read off the page (absent when none was read). */
  year?: string
}

/** What fixes the card: `upload` (not on file), `clearer` (on file, cannot be read), `check` (on file, a
 *  value does not match: the right document, or the entry corrected), `show_amount` (income: a paper
 *  that shows the monthly income). */
export interface CardNoteNeed { doc: string; action: 'upload' | 'clearer' | 'check' | 'show_amount'; member?: string }

/** One card's note row (`apps/scholarship/card_notes.py`). A Certain card has no row. */
export interface CardNote {
  card: 'identity' | 'academic' | 'pathway' | 'income'
  /** The card's band (a `FactBand` key). Officers only: a student's copy has none. */
  band?: string
  points?: number | null
  /** A document on the card is still being read (display only, never a band). */
  waiting: boolean
  blocks: boolean
  blockCode: string | null
  /** Biggest first. */
  found: CardNoteFound[]
  /** Rule not met: the rule codes that failed (pathway_offer_private, ..., academic_rule_not_met). */
  rules: string[]
  /** 'needed' when the card blocks consent, else 'toCertain'. */
  kind: 'needed' | 'toCertain'
  needed: CardNoteNeed[]
  /** Income only: the route the card scored on; '' = the income question is not answered yet. */
  route?: string
  /** Income only: why a card with nothing left to fix is still not Certain (a declared amount, a check not done). */
  held?: { code: string; params: Record<string, unknown> }[]
}

/** One served reason beside an income code. `member` and `doc_type` are set for an unreadable amount. */
export interface IncomeReason {
  code: string
  member?: string
  doc_type?: string
}
