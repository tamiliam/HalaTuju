/**
 * THE STPM SUBJECT LIST (keys match backend `stpm_engine.py`) — the STPM results step
 * (`app/onboarding/stpm-grades`) and the STPM quiz read it. Its own module since 2026-10-28 (STPM
 * CGPA C1/C2): in `lib/subjects.ts` its three-language labels rode on every route importing an SPM
 * list and put `/scholarship/application` over its first-load budget.
 */
export interface StpmSubject {
  id: string
  /** The name MPM prints on the certificate (Malay) — also the Malay label. */
  name: string
  /** English label. */
  en: string
  /** Tamil label — first drafts (STPM CGPA sprint C1, 2026-10-28) for the owner to read. */
  ta: string
  stream: 'science' | 'arts' | 'both' | 'compulsory'
}

/**
 * Every subject on the MPM STPM syllabus (STPM CGPA sprint C1, 2026-10-28), plus Matematik
 * Lanjutan T, which only older certificates carry. Keys never change once stored. The server's
 * list is `halatuju_api/apps/courses/stpm_subjects.py`, kept in step by
 * drift-test: halatuju-web/src/lib/__tests__/stpmSubjectsDrift.test.ts
 */
export const STPM_SUBJECTS: StpmSubject[] = [
  { id: 'PA', name: 'Pengajian Am', en: 'General Studies', ta: 'பொதுக் கல்வி', stream: 'compulsory' },
  { id: 'MATH_T', name: 'Matematik (T)', en: 'Mathematics (T)', ta: 'கணிதம் (T)', stream: 'science' },
  { id: 'PHYSICS', name: 'Fizik', en: 'Physics', ta: 'இயற்பியல்', stream: 'science' },
  { id: 'CHEMISTRY', name: 'Kimia', en: 'Chemistry', ta: 'வேதியியல்', stream: 'science' },
  { id: 'BIOLOGY', name: 'Biologi', en: 'Biology', ta: 'உயிரியல்', stream: 'science' },
  { id: 'FURTHER_MATH', name: 'Matematik Lanjutan (T)', en: 'Further Mathematics (T)', ta: 'மேம்பட்ட கணிதம் (T)', stream: 'science' },
  { id: 'SAINS_SUKAN', name: 'Sains Sukan', en: 'Sports Science', ta: 'விளையாட்டு அறிவியல்', stream: 'arts' },
  { id: 'ECONOMICS', name: 'Ekonomi', en: 'Economics', ta: 'பொருளாதாரம்', stream: 'arts' },
  { id: 'ACCOUNTING', name: 'Perakaunan', en: 'Accounting', ta: 'கணக்கியல்', stream: 'arts' },
  { id: 'BUSINESS', name: 'Pengajian Perniagaan', en: 'Business Studies', ta: 'வணிகவியல்', stream: 'arts' },
  { id: 'GEOGRAFI', name: 'Geografi', en: 'Geography', ta: 'புவியியல்', stream: 'arts' },
  { id: 'SEJARAH', name: 'Sejarah', en: 'History', ta: 'வரலாறு', stream: 'arts' },
  { id: 'KESUSASTERAAN_MELAYU', name: 'Kesusasteraan Melayu Komunikatif', en: 'Communicative Malay Literature', ta: 'தொடர்பு மலாய் இலக்கியம்', stream: 'arts' },
  { id: 'LITERATURE_IN_ENGLISH', name: 'Literature in English', en: 'Literature in English', ta: 'ஆங்கில இலக்கியம்', stream: 'arts' },
  { id: 'BAHASA_MELAYU', name: 'Bahasa Melayu', en: 'Malay Language', ta: 'மலாய் மொழி', stream: 'arts' },
  { id: 'BAHASA_CINA', name: 'Bahasa Cina', en: 'Chinese Language', ta: 'சீன மொழி', stream: 'arts' },
  { id: 'BAHASA_TAMIL', name: 'Bahasa Tamil', en: 'Tamil Language', ta: 'தமிழ் மொழி', stream: 'arts' },
  { id: 'BAHASA_ARAB', name: 'Bahasa Arab', en: 'Arabic Language', ta: 'அரபு மொழி', stream: 'arts' },
  { id: 'SENI_VISUAL', name: 'Seni Visual', en: 'Visual Arts', ta: 'காட்சிக் கலை', stream: 'arts' },
  { id: 'SYARIAH', name: 'Syariah', en: 'Syariah', ta: 'ஷரீஆ', stream: 'arts' },
  { id: 'USULUDDIN', name: 'Usuluddin', en: 'Usuluddin', ta: 'உசுலுதீன்', stream: 'arts' },
  { id: 'TAHFIZ_AL_QURAN', name: 'Tahfiz Al-Quran', en: 'Tahfiz Al-Quran', ta: 'தஹ்ஃபிஸ் அல்-குர்ஆன்', stream: 'arts' },
  { id: 'ICT', name: 'Teknologi Maklumat dan Komunikasi', en: 'Information and Communications Technology', ta: 'தகவல் தொடர்பு தொழில்நுட்பம்', stream: 'both' },
  { id: 'MATH_M', name: 'Matematik (M)', en: 'Mathematics (M)', ta: 'கணிதம் (M)', stream: 'both' },
]

/** A subject's label in the reader's language (Malay is the certificate's own name). */
export function stpmSubjectLabel(s: StpmSubject, locale: string): string {
  return locale === 'en' ? s.en : locale === 'ta' ? s.ta : s.name
}

/**
 * Data Safety S1 v2 — the STPM stream, worked out from the saved subject keys when this browser has
 * no saved stream (the server has no stream column; only the page's own save stores it). Without
 * one, the page hid every saved STPM subject behind the stream question. The one home for the rule:
 * any science-only subject (MATH_T, PHYSICS, CHEMISTRY, BIOLOGY, FURTHER_MATH) → science; else any
 * arts-only subject → arts; only ICT / MATH_M (offered to both) → science; PA and unknown keys are
 * ignored; nothing to go on → null (the student picks, as before).
 */
export function deriveStpmStream(keys: string[]): 'science' | 'arts' | null {
  const streams = keys.map((k) => STPM_SUBJECTS.find((s) => s.id === k)?.stream)
  if (streams.includes('science')) return 'science'
  if (streams.includes('arts')) return 'arts'
  if (streams.includes('both')) return 'science'
  return null
}

/**
 * S1 v2 review round 1 — the stream the page opens on. This browser's stored stream (only the
 * page's own save writes it) stays while at least one saved subject belongs to that stream alone,
 * so an arts student with a science elective keeps arts. When no saved subject belongs to it and
 * one belongs to the other stream alone, it is stale (an older save on this device, the subjects
 * saved since elsewhere) and the other stream wins. PA, ICT and MATH_M (both streams) never decide.
 * No stored stream: the subjects decide, through `deriveStpmStream`.
 */
export function stpmStreamFromSaved(
  keys: string[], stored: string | null,
): 'science' | 'arts' | null {
  if (stored !== 'science' && stored !== 'arts') return deriveStpmStream(keys)
  const other = stored === 'science' ? 'arts' : 'science'
  const streams = keys.map((k) => STPM_SUBJECTS.find((s) => s.id === k)?.stream)
  return !streams.includes(stored) && streams.includes(other) ? other : stored
}

/**
 * Data Safety S1 v2 — where each saved STPM subject goes on the page: three main slots, then the
 * extra (elective) slot. Subjects that fit the stream fill the main slots first; a saved subject
 * from the other stream still gets a slot (the page offers a slot's own pick even when it is
 * outside the stream's list), so a mixed set never shows a blank slot. PA has its own row.
 * Review round 1: a fifth subject and beyond get extra main rows rather than being hidden, so no
 * saved grade is ever sent back that the student cannot see (or remove).
 */
export function stpmSlotsFromSaved(
  keys: string[], stream: 'science' | 'arts' | null,
): { main: string[]; elective: string } {
  const subjects = keys.filter((k) => k !== 'PA')
  const fits = (k: string) => {
    const s = STPM_SUBJECTS.find((x) => x.id === k)
    return !!s && (s.stream === stream || s.stream === 'both')
  }
  const ordered = [...subjects.filter(fits), ...subjects.filter((k) => !fits(k))]
  const main = [...ordered.slice(0, 3), '', '', ''].slice(0, 3)
  return { main: [...main, ...ordered.slice(4)], elective: ordered[3] ?? '' }
}

export const STPM_GRADES = ['A', 'A-', 'B+', 'B', 'B-', 'C+', 'C', 'C-', 'D+', 'D', 'F']

/** Map frontend subject IDs (localStorage) to backend API keys (stpm_quiz_engine). */
export const STPM_SUBJECT_TO_API_KEY: Record<string, string> = {
  MATH_T: 'mathematics_t',
  MATH_M: 'mathematics_m',
  PHYSICS: 'physics',
  CHEMISTRY: 'chemistry',
  BIOLOGY: 'biology',
  FURTHER_MATH: 'further_mathematics',
  ECONOMICS: 'economics',
  ACCOUNTING: 'accounting',
  BUSINESS: 'business_studies',
  GEOGRAFI: 'geography',
  SEJARAH: 'history',
  KESUSASTERAAN_MELAYU: 'kesusasteraan_melayu',
  BAHASA_MELAYU: 'bahasa_melayu',
  BAHASA_CINA: 'bahasa_cina',
  BAHASA_TAMIL: 'bahasa_tamil',
  SENI_VISUAL: 'visual_arts',
  SYARIAH: 'syariah',
  USULUDDIN: 'usuluddin',
  ICT: 'ict',
  PA: 'pengajian_am',
  // STPM CGPA sprint C1: the rest of the MPM list. `literature_english` is the quiz's existing key;
  // the other three have no quiz weighting yet and are ignored by the quiz engine (`.get`).
  LITERATURE_IN_ENGLISH: 'literature_english',
  BAHASA_ARAB: 'bahasa_arab',
  TAHFIZ_AL_QURAN: 'tahfiz_al_quran',
  SAINS_SUKAN: 'sports_science',
}
