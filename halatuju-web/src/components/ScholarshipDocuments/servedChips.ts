/**
 * Chip S9 B2: the student screens draw ONLY the chips the server served (`doc.chips`). A document
 * with none (the server could not work them out, or this type has none) draws no checks block and no
 * pill: the student card never drew a pill, only the officer screens do.
 */
import type { ApplicantDocument } from '@/lib/api'

/** The chips the server served for this document (none on an old payload or a failed chip run). */
export const servedChips = (doc: Pick<ApplicantDocument, 'chips'>) => doc.chips ?? []
