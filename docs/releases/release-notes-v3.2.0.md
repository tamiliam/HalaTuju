# HalaTuju v3.2.0 - Release Notes

**Released:** 17 December 2026, 16:01 MYT · **Release sha:** `00860fee2` · **Previous numbered version:** v3.1.0 (5 November 2026)

Written for the owner and for staff (officers and reviewers). Technical detail is in `CHANGELOG.md` and `docs/technical-debt.md`.

Note: "Release 1" (sha `72f0f85fe`) and a follow-up (sha `1abafe5be`) went live on 15 December without a version number of their own. They are part of v3.2.0. Items marked "(Release 1)" are already live. Many other parts of this version went live earlier, one release at a time, between 14 November and 14 December. This note names them all together for the first time.

## In one paragraph

v3.2.0 is a major feature release. Since v3.1.0 (5 November), HalaTuju has gained a new permission system for staff, a new Scholars page, a "chip" standard for document checks, a points system behind each decision card (the Key Document), and a document reader that tries fixed rules before the AI. Invitations, the Income card and the student help pages are much better. A final round of fixes closes the version.

## New features

### Staff and permissions (admins)

- **Permission management: every person has their own switches.**
  Before (v3.1.0): the Team page had hats and a catalogue of permissions, but some pages still let people in by their role name (admin, QC, reviewer).
  Now: what a person sees and does comes only from their switches. The menu, the buttons and the pages all follow them. Most areas have separate View and Change switches (Team, Spending, Settings, Invitations, Sources, Scholars, Programmes). The organisation admin can give most of its own powers to others, but never more than it holds. The Finance and QC labels are retired. Old people with those labels now read as Admin and Reviewer.
- **Team management.**
  Before: the Team page, Mentors and mentor detail existed.
  Now: they follow the new switches. "Team View" opens the Team page and the Mentors list. "Team Change" is needed to suspend or delete a member. Nobody can pause an organisation admin or themselves. A person who was invited but has not signed in no longer counts as an organisation admin.
- **Improved invitations.**
  Before: inviting an Admin or Reviewer needed the general "manage team" power.
  Now: it needs the Invitations switch. An inviter can only invite into a role whose powers they hold. Only an organisation admin can invite an Admin. "Cancel invitation" removes the invitee in one step. Each organisation can now write its own invitation and reviewer email wording. Only a super changes the platform default.
- **Allow more uploads for reviewers.**
  Before: only supers and managers could allow a student more uploads.
  Now: a reviewer can do it on their own assigned, open cases. The row shows only where an upload can still be allowed.

### Scholars, mentors and sponsors

- **The new Scholars page.**
  Before: scholars were reached through separate screens, and mentors had a "My students" list.
  Now: one Scholars list with filters (status, results, mentoring, mentor, intake) and a count. Each scholar has one file with four tabs: Profile, Sponsorship, Mentoring and Activity. Admins and mentors both use it. A mentor sees their own scholars. There are two switches: "View scholars" and "Manage scholar files". The Overview has a Scholars section, and the mentor cards open the matching filtered list.
- **Surveys, Development modules and Announcements** (students, admins).
  They were already in v3.1.0. What is new: someone with only the "view" switch can now open each page, see the list and results, and download the CSV. They see no New or Edit buttons. The pages use the same wide layout as Scholars.
- **Graduation thank-yous and mentor notes.**
  Now: a graduation thank-you can be approved from the scholar's file. Mentors can add plain notes on a scholar they mentor.
- **Sponsor credits and the Vircle ID** sit under their own Payments switches.

### Document checks (officers and reviewers)

- **Chip management: one standard for every document chip.**
  A chip is the small coloured label (green, amber, red, grey) on a document.
  Before: the officer screen and the student screen worked out their own chips, and they could disagree.
  Now: the server decides each chip once, and both screens only draw it. One standard covers IC, parent IC, bills, payslip, EPF, STR, support letters, results, relationship and offer letters. A catalogue of chip words and a test keep the wording from drifting.
- **The Key Document: the card points system.**
  Before: there was no written points system. Income and other cards were scored by older rules.
  Now: each card (Identity, Academic, Pathway, Income) is scored from its documents by points. The system is written down as a key document (`card-points-system.html`, version 1.4). The points set each band. A red card blocks. A red chip on its own does not. Staff and students no longer see the points. They see only the band and the reason.
- **The new Income card (Request #90).**
  Before: Income followed an older rule.
  Now: the Income band comes from the card points. The reasons sit in a row under the cards, per document and earner. Informal income can reach Probable at best. Every red chip in an opened document says what is wrong, in plain words.
- **Documents are read by fixed rules first.**
  Before (v3.1.0): offer letters were read by the AI, with exact-read rules for some letters.
  Now: the system keeps the OCR text (the machine-read text) of each new upload. For offer letters from more and more universities, it reads with fixed rules first and uses the AI only as a fallback. Many odd letter layouts are now read correctly. A tile now says "Rule not met" or "Can't verify". A scanned salary voucher is read past its first page (Request #88).

### Students

- **Clearer help in the application (help pages H1 to H9).** The student's Action Centre, the decline reasons and the next-steps screen give plainer words. Check 1 re-asks no longer say "This helps your case a lot".
- **Data Safety.** After Submit, signing in again fills only empty fields and never replaces a saved answer. A blank save never wipes a saved answer. Submitted cases are protected from deletes and silent resets. Every profile write leaves a trace of field names, never values.
- **Switches, not tick boxes.** Every on/off choice is now a switch. Agreements stay as tick boxes.

## Improvements to what v3.1.0 already had

- **The Overview and the admin menu** follow permissions and switches, not role names.
- **Tiles name their reason.** A red tile says "Rule not met" or "Can't verify".
- **Case page.** "Support Required" shows the scholarships applied for or held. The QC verdict has plainer wording.
- **A case whose reviewer has left can change hands.** A super can reopen it.
- **Phones.** Admin screens that were awkward on a phone now fit it (Scholars, Announcements, Surveys, Development).

## This week's fixes

- **A pension counts as income, like a payslip** (TD-1174). See "Things staff should know on the day".
- **A refused birth certificate no longer proves the family link.**
  Before: a paper the system refused could still tie a parent to the student if the names matched.
  Now: it proves nothing. The link stays grey (not decided) until a real proof arrives. The red chip reads: "The system could not accept this as the student's birth certificate." (TD-1053)
- **The cool-off no longer waits for optional papers.**
  Before: a submitted case waited for a reviewer (up to 5 days) while the student still owed any paper, even an optional one such as a bill.
  Now: only required asks hold the case. Optional ("Useful") asks do not. A system ticket that only our team can act on does not hold it either. The Reviewer Guide and FAQ say this.
  Effect: on live data, 4 cases move from "Not ready" to "Ready". No case moves back.
- **Results slips and higher-results pages check the IC they print** (part 1.9). The chip is green if it matches the student's, red if two or more digits differ, and grey if unsure.
- **An EPF figure that does not add up gives no salary** (part 2.5). The system says "cannot read the amount" and never guesses.
- **"UTMSPACE" is more careful** (part 2.7). Written as one word, it marks an offer as private only when it is the institution named on the letter.
- **A refused Submit says why** (part 2.8). For example: "this round has finished", or "your profile is incomplete". If a card turned red after the student signed, the page names it.
- **A paper we asked for can be uploaded after the interview is booked** (part 2.1). Until QC decides, the student can upload or replace only that paper, for that family member.
- **IC files we cannot open** (Release 1). The student is told the true reason (locked, could not open, busy). A busy system never counts as a failed try.
- **Age rule** (Release 1). A student may open an account until the day before their 26th birthday (it was by calendar year, up to 23).
- **Reviewer mail on a failed reschedule** says "Add to your calendar" when no Google invite was sent (TD-1126, part).
- **Behind the scenes.** Fixer batches 1 to 29 (many small fixes). Logs hold no personal data, and the Vircle import log no longer prints IC digits. Some Staff Guide and manual wording is corrected.

## Major bugs fixed

- A student whose IC PDF we could not open was told "blurry photo". Now the reason is true. (Release 1)
- A busy PDF reader counted as the student's failed try. It no longer does. (Release 1)
- A late card (an IC or payslip sent after the interview) that belonged to another person could replace the family's own paper. Now the family's own paper stays.
- An EPF statement sent in the payslip slot after the lock could be filed differently by the upload and by the hourly check. Both now follow one rule.
- A pensioner's EPF statement with no employer was read as their wage. (TD-1174)
- A refused birth certificate could close the ask for a birth certificate. It no longer does. (TD-1116)
- Staff typing on the case page, and a student's Profile edits, were wiped when the sign-in renewed. (TD-1073)
- A blank save could wipe a saved answer. (Data Safety)

## What did not change

- **Payslip part 1.8 is not in this version.** It moves to the next version.
- **Website and API:** this release changed both. 96 web files changed between `1abafe5be` (the last live release, 15 December) and `00860fee2` (this release), as well as the API. The web changes include the Submit reason and the line for an open ask after the lock.
- **Database:** no database change since 15 December. Earlier changes since v3.1.0 (up to migration 0230) are already live.
- **Pension rule:** no decision made before 11:00 on 17 December changes. No awarded or recommended case moves band because of it.

## Things staff should know on the day

1. **Pension rule starts at 11:00 on 17 December.**
   - It applies only to decisions made from that time. Earlier decisions read as before.
   - A pension paper of a retired or unable parent now counts as income, read like a payslip.
   - A pensioner's EPF statement with no employer is not their income. The system asks for their pension statement instead.
   - Please do not make decisions from 11:00 to 11:30 on 17 December, while the release goes live.
2. **Refused birth certificates.** A student may be asked for another proof when they press Submit. This is expected.
3. **Cool-off.** Optional asks no longer hold a case, so 4 cases become ready sooner. None goes back to "Not ready".
4. **Late uploads.** After the interview lock, a student may upload only the paper we asked for. Staff "Allow more uploads" works as before.
5. **Permissions.** People now see pages by their switches, not by role name. If someone cannot find a page, check their switches first.

## Release record

- Released 17 December 2026, 16:01 MYT.
- Live commit `00860fee23e388cc656c19dfc631ca1ca02a011d`, tag `v3.2.0`. Previous live commit: `1abafe5be`.
- Web gates on this commit passed before release: jest, tsc, next build, bundle budget, mobile-check. Thirteen mobile-check runs hit sandbox network timeouts. They were re-run and passed.
- Full API suite on this commit: 36026 passed, 0 failed (16 December).
- Web went live as `halatuju-web-01185-jqk`.
- The first API build (`d674d5d1`) timed out at 70 minutes in the cloud test step, at 99%. No test failed. Nothing was deployed.
- With the owner's ok, the API build was re-run with the cloud tests skipped (`_SKIP_TESTS=1`, the documented hotfix bypass). Build `c60bf7f0` succeeded. The API went live as `halatuju-api-01372-cjs`. Health is OK. No errors in the first 15 minutes.
- Follow-up (owner ok, 17 December): the cloud test step will run a short smoke set. The full local suite stays the release gate.
