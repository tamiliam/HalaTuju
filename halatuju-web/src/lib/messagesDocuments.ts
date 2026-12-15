/**
 * THE STUDENT DOCUMENTS TAB'S OWN WORDS — third results route S3 (2026-10-26), the TD-360 slice
 * pattern (`lib/messagesAdmin.ts`) applied to one student surface.
 *
 * ⚠ IMPORTED FOR ITS SIDE EFFECT ONLY BY THE SEVEN COMPONENTS NAMED HERE, never by a page. First,
 * `components/ScholarshipDocuments.tsx`, which is reached
 * through `components/scholarship/LazyScholarshipDocuments.tsx` (an `import()`) on
 * `/scholarship/application` and statically by the design sandbox — so these words travel with the
 * Documents tab's CHUNK and are in no route's first-load JS. WHY: every core string moves every
 * route, and the higher-results card's words had left the median 0.12 kB under its budget.
 *
 * Since the student-help bundle trim (2026-11-17) it is ALSO imported by `components/ActionCentre.tsx`
 * (reached through `components/LazyActionCentre.tsx`, an `import()`) and `components/DocSample.tsx`
 * (reached only from those two chunks): the Action Centre's newer words and the sample viewer's live
 * under `documentsTab.actionCentre.*` / `documentsTab.sample.*`. The Action Centre waits for the
 * slice of the language on screen before it draws, so it never shows those words in English first.
 *
 * Also by `components/scholarship/ResultsRouteNote.tsx` (TD-773, `documentsTab.resultsNote.*`, reached
 * through `LazyResultsRouteNote.tsx`) and, since the #90 bundle trim (2026-12-12), by
 * `components/ScholarshipConsent.tsx` (`documentsTab.consent*`, reached through
 * `LazyScholarshipNextSteps.tsx`): the consent form's blocker list alone waits for its words. And
 * (TD-532, 2026-12-15) by `components/scholarship/InterviewBookingPanel.tsx`
 * (`documentsTab.interviewBooking.*`, reached through `LazyInterviewBookingPanel.tsx`, an `import()`). And (TD-932, 2026-12-15) by
 * `components/ScholarshipNextSteps.tsx` (`documentsTab.familyEmpty`, shown when a save would empty the
 * family list; the component is reached through `LazyScholarshipNextSteps.tsx`, an `import()`).
 *
 * What evaluating this module does (exactly what the admin slice does):
 *  1. merges the English `documentsTab` slice INTO the English catalogue, so the tab's first paint
 *     has every word;
 *  2. marks `documents` REQUIRED, so `loadCatalogue('ms' | 'ta')` waits for core AND this slice;
 *  3. announces it, so `I18nProvider` fetches the slice of the language ON SCREEN only — one
 *     locale per visitor still holds (`oneLocalePerVisitor.test.ts`).
 * A reader in Malay or Tamil sees the tab's new words in English for the moment that chunk is in
 * the air, the first time per tab only (the admin slice's accepted state).
 */
import enDocuments from '@/messages/en.json?slice=documents'
import { requireSlice } from '@/lib/messages'

requireSlice('documents', enDocuments)

export {}
