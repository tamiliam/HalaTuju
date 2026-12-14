/**
 * Malaysian NRIC utilities.
 * Format: YYMMDD-SS-NNNN
 */

// Valid Malaysian place-of-birth codes (digits 7-8). ⚠ EVERY STATE CODE, 01-16 and 21-59
// (request #31 review, 2026-10-08): this stopped at 24, so a real IC born in Sabah under 47-49 —
// or anywhere under 25-59 — was refused before it reached the server. Plus 71/72 (abroad) and 82
// (unknown), as before. drift-test: halatuju-web/src/lib/__tests__/icStateCodesDrift.test.ts
export const VALID_STATE_CODES = new Set([
  '01', '02', '03', '04', '05', '06', '07', '08', '09', '10',
  '11', '12', '13', '14', '15', '16',
  '21', '22', '23', '24', '25', '26', '27', '28', '29', '30',
  '31', '32', '33', '34', '35', '36', '37', '38', '39', '40',
  '41', '42', '43', '44', '45', '46', '47', '48', '49', '50',
  '51', '52', '53', '54', '55', '56', '57', '58', '59',
  '71', '72', // born abroad
  '82', // unknown
])

/** Strip dashes from NRIC string */
export function stripDashes(value: string): string {
  return value.replace(/-/g, '')
}

/** Format raw digits as XXXXXX-XX-XXXX */
export function formatIc(digits: string): string {
  const d = digits.replace(/\D/g, '').slice(0, 12)
  if (d.length <= 6) return d
  if (d.length <= 8) return `${d.slice(0, 6)}-${d.slice(6)}`
  return `${d.slice(0, 6)}-${d.slice(6, 8)}-${d.slice(8)}`
}

/** Mask NRIC for display: ****-**-1234 */
export function maskIc(nric: string): string {
  const digits = stripDashes(nric)
  if (digits.length < 12) return nric
  return `****-**-${digits.slice(8)}`
}

/** Malaysia is UTC+8 all year, with no daylight saving. */
const MALAYSIA_OFFSET_MS = 8 * 60 * 60 * 1000

/** Today's date in MALAYSIA as YYYY-MM-DD, wherever the phone is, so the browser and the server
 *  (`timezone.localdate()`) turn over at the same midnight. */
function malaysiaToday(): string {
  return new Date(Date.now() + MALAYSIA_OFFSET_MS).toISOString().slice(0, 10)
}

export type IcAgeRefusal = 'bad_date' | 'too_young' | 'too_old'

/**
 * Why the birth date in an IC (its first six digits) may not open an account, or null when it may.
 *
 * Owner ruling Q2, 14 Dec 2026: the OLDEST age is 25, counted by the birthday, so an account may be
 * opened until the day before the 26th birthday. The lower limit was NOT ruled on: it stays at 15 by
 * CALENDAR YEAR, as it always was, so a student who turns 15 later this year is still let in.
 *
 * The same rule as the server's `halatuju_api/apps/courses/ic_age.py`; both are held to one table of
 * cases. `today` is a YYYY-MM-DD date in Malaysia. drift-test: halatuju-web/src/lib/__tests__/icAgeParity.test.ts
 */
export function icAgeRefusal(yymmdd: string, today: string = malaysiaToday()): IcAgeRefusal | null {
  const yy = parseInt(yymmdd.slice(0, 2), 10)
  const mm = parseInt(yymmdd.slice(2, 4), 10)
  const dd = parseInt(yymmdd.slice(4, 6), 10)
  const thisYear = parseInt(today.slice(0, 4), 10)

  // The century comes from today, never from a fixed cut-off: the 2000s unless that year has not
  // started yet. A fixed cut-off (00-11) read a person born in 2012 as born in 1912.
  const year = 2000 + yy <= thisYear ? 2000 + yy : 1900 + yy

  // Check the date actually exists (a day too many rolls into the next month)
  const dob = new Date(Date.UTC(year, mm - 1, dd))
  if (dob.getUTCFullYear() !== year || dob.getUTCMonth() !== mm - 1 || dob.getUTCDate() !== dd) {
    return 'bad_date'
  }

  if (thisYear - year < 15) return 'too_young'
  // MM-DD text compares in date order. Born on 29 February: a year older on 1 March in a common year.
  const hadBirthday = today.slice(5) >= `${yymmdd.slice(2, 4)}-${yymmdd.slice(4, 6)}`
  return thisYear - year - (hadBirthday ? 0 : 1) > 25 ? 'too_old' : null
}

export type IcError = 'bad_length' | 'bad_date' | 'age_range' | 'bad_state'

/** The words for each IcError: existing keys, written in English, Malay and Tamil (`apiErrors.*`). */
export const IC_ERROR_KEYS: Record<IcError, string> = {
  bad_length: 'apiErrors.invalidNricFormat',
  bad_date: 'apiErrors.invalidNricDate',
  age_range: 'apiErrors.nricAgeRange',
  bad_state: 'apiErrors.invalidStateCode',
}

/** Validate NRIC. Returns an error CODE (show it with `IC_ERROR_KEYS`) or null if valid. */
export function validateIc(value: string): IcError | null {
  const digits = stripDashes(value).replace(/\D/g, '')

  if (digits.length !== 12) {
    return 'bad_length'
  }

  const refusal = icAgeRefusal(digits.slice(0, 6))
  if (refusal === 'bad_date') {
    return 'bad_date'
  }
  if (refusal) {
    return 'age_range'
  }

  // State code check
  const stateCode = digits.slice(6, 8)
  if (!VALID_STATE_CODES.has(stateCode)) {
    return 'bad_state'
  }

  return null
}
