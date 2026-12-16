/** The reviewer FAQ — moved out of `faq.tsx` whole (2026-10-30) when that file passed the 600-line
 *  standard. Moves only: every Q&A below is the line it was. */
import type { QA } from './types'
import { INCOME_DOC_CURRENT_MONTHS } from '@/lib/incomeChecks'
import { REVIEWER_FAQ_LATER } from './faq-reviewer-later'

export const REVIEWER_FAQ: QA[] = [
    {
      q: <>I land on an <strong>Overview</strong> now instead of the list. What is it?</>,
      a: <>It is your own work, gathered on one page: the cases currently with you, <strong>the date each
        verdict is due</strong>, and how many are due soon or already overdue. It is the first entry under your
        gift in the menu, and you can go straight to <strong>Applications</strong> from there as before &mdash;
        nothing was taken away. The due dates are the same ones the reminder emails quote. You will not find
        money or the programme&rsquo;s overall figures on it; those belong to the people who run the gift.</>,
    },
    {
      q: <>Who sets the <strong>rules</strong> a student must pass, and can they change mid-round?</>,
      a: <>Your organisation admin sets them on the gift&rsquo;s Rules tab. A change applies from the moment it
        is saved, to students already in as well, so a student may be shortlisted, or not, under the new
        rules. A student outside the gift&rsquo;s course-start years is flagged for you to look at, never
        declined.</>,
    },
    {
      q: <>An STPM student&rsquo;s Academic card now shows <strong>SPM prerequisites</strong>. What are they?</>,
      a: <>The SPM grades an STPM student enters alongside her STPM results, because many degree courses also
        set SPM requirements. Since 2 October 2026 they are saved to her profile instead of only to her
        browser, so they appear on the card once she has entered or re-saved them. They are what she typed;
        check them against her SPM slip as you would her other grades. A student who has not entered any
        shows none.</>,
    },
    {
      q: <>What does each slot of the <strong>Academic card</strong> show, and what does <strong>N/A</strong> mean?</>,
      a: <>Every student&rsquo;s Academic card is a set of rows in the same order for their route, each with a thin
        line above it; two slots share a row on a wider screen and stack on a phone. <strong>SPM:</strong>
        <strong> Secondary school</strong> and <strong>Merit score</strong>; their <strong>SPM grades</strong>;
        <strong> Chosen programme</strong> and <strong>Reporting date</strong>; <strong>Institution</strong>.
        <strong> STPM, Matriculation, Asasi or Diploma</strong> (since 26 November 2026): Secondary school on a
        row of its own; <strong>Pre-U institution</strong> and Merit score; <strong>CGPA</strong> and <strong>MUET</strong>;
        their <strong>STPM grades</strong> (STPM only); their <strong>SPM prerequisites</strong>; then the programme,
        reporting date and institution rows. <strong>Pre-U institution</strong> is where the student says they
        completed their STPM, Matriculation, Asasi or Diploma &mdash; the form asks them. It carries no tick yet (a
        later step will tick it against their results slip). An older STPM case with this field empty shows the
        Form 6 school they gave earlier. Secondary school is always in capitals, as their documents print it. The
        merit score carries its exam and, where we have read it, the year in brackets on the same line &mdash;
        <em>85.4 (SPM 2024)</em> from their SPM slip, <em>92.1 (STPM 2025)</em> from their STPM results, and for a
        Matriculation, Asasi or Diploma student their qualification and the year their transcript&rsquo;s session ends,
        e.g. <em>85.4 (Matriculation 2025)</em> for a 2024/2025 session; a year off the expected sitting is shown in amber.
        When no year has been read, the merit shows as the number alone, with no bracket; documents read before
        25 November 2026 show a Matriculation, Asasi or Diploma year only when their title prints the session. A grey
        <strong> Stated by student</strong> line under the programme or institution means no offer letter confirms it
        yet. For a Matriculation, Asasi or Diploma student, the college they typed is the next one they plan to attend,
        so it appears on the institution row as <strong>Stated by student</strong>. That is not the
        <strong> Pre-U institution</strong> slot, which is where they completed their pre-U. <strong>N/A</strong> in a muted colour means the slot is required but empty: nothing was entered or read.
        It is not a mismatch. The reporting date always shows, and reads N/A until a date is stored or read from their
        offer letter.</>,
    },
    {
      q: <>What is a <strong>Matriculation, Asasi or Diploma</strong> student on the Academic card?</>,
      a: <>Since 26 October 2026 a student may enter Matriculation, Asasi (Foundation) or Diploma results
        instead of STPM. They count as <strong>STPM-equivalent</strong>: the gift&rsquo;s minimum CGPA is
        tested on their overall CGPA, and their merit is their overall figure ÷ 4 × 100 (Matriculation and Asasi count the co-curriculum score in, as STPM does; Diploma uses the CGPA itself). The card
        uses the same slots as every other student (see the next question): their merit score, with their qualification
        and transcript year in brackets where we can read it, a <strong>Pre-U institution</strong> slot (where they
        say they completed it, as asked on the form; no tick yet), their <strong>CGPA</strong> as printed on their results
        (Matriculation and Asasi: their overall CGPA is 90% CGPA and 10% co-curriculum; a Diploma&rsquo;s overall
        CGPA is its CGPA as it is &mdash; the co-curriculum score no longer has a line of its own), their
        <strong> MUET</strong> band and the SPM grades they entered, under <strong>SPM prerequisites</strong>
        (as on an STPM card). Only a diploma from a <strong>public</strong> institution counts; a
        private-college diploma does not qualify. Their results document is the separate
        <strong> STPM / Matriculation / Asasi / Diploma results</strong> upload (see the next question).</>,
    },
    {
      q: <>Which <strong>results</strong> must a student upload, and what does the Academic card check?</>,
      a: <>It follows the course they have chosen. Bound for a <strong>university degree</strong> with STPM,
        Matriculation, Asasi or Diploma results, they upload those results (<strong>required</strong>); their SPM
        slip is <strong>optional</strong> and never stops them submitting. A student with only SPM results who
        chose a degree must upload higher results too (a degree needs them), as well as their SPM slip. On a <strong>post-SPM pathway</strong>
        (Matriculation, Form 6, Polytechnic, ILKBS, PISMP and so on) only the <strong>SPM results slip</strong> is
        required. With no course chosen yet, it follows the results they hold. An application keeps the
        requirement it was submitted under &mdash; but one submitted before the higher-results upload existed (26 October 2026) by a degree-bound student holding STPM, Matriculation, Asasi or Diploma results, with none uploaded, shows that slot as <strong>Missing</strong>, its Academic card is at most <strong>Probable</strong> (&ldquo;STPM results not on file&rdquo;), and the system asks her for them (raised while the case is Completed, instead of the semester-result request); nothing sends it back to her. The Academic card checks the higher results&rsquo; name, which
        results they are and the CGPA (and, for STPM, the subject grades) against what she entered; an SPM slip
        is compared only if one is on file. STPM results (slip or certificate) are checked for genuineness like an SPM slip: a screenshot of the online results-checker page is flagged, and her Documents page asks her to re-upload the real document (after she submits, request it yourself); a printout of the MPM results web page (PDF, scan or photo) or a certified copy is fine. On the cockpit, an STPM student&rsquo;s grades carry <strong>one tick</strong> after the subjects when every grade matches her STPM results (as SPM grades do), and her CGPA (worked out from her grades: Pengajian Am + her best three others) a tick when it matches; a small <strong>&ne;</strong> marker sits beside a grade or the CGPA that differs &mdash; hover over it for the document&rsquo;s grade or PNGK; no tick means no results read yet, or a subject not on the document, and <strong>not calculated</strong> beside the CGPA means fewer than Pengajian Am + three grades were entered, so the figure shown is the one she typed. A marker is a prompt to read the document yourself; it does not change the verdict on its own. After she submits, the system also asks her (in her Action Centre, while the case is Completed) to <strong>add her remaining STPM subjects</strong> when she entered fewer than Pengajian Am + three, and to <strong>confirm her co-curriculum score</strong> when the one on file could not be worked out cleanly; each opens her STPM results page and closes by itself once she saves there. An STPM CGPA counts as matching the document only within 0.01 (since 28 October 2026); Matriculation, Asasi and Diploma keep 0.05, as their prints may round to one decimal.
        A Matriculation academic transcript and a polytechnic Diploma academic transcript are checked too (since 29 October 2026): a clear one counts as genuine, and anything the check is unsure of stays <strong>not checked</strong> &mdash; it is never called fake. By the owner&rsquo;s ruling, only the <strong>final</strong> result counts: for Matriculation and a Diploma, the final academic transcript (a <strong>provisional</strong> transcript that prints its completion status and final CGPA counts as final). A <strong>semester result slip</strong> (a final &ldquo;Lulus dan Tamat&rdquo; slip included), a screenshot of the <strong>polytechnic student portal</strong>, or a transcript that shows the programme still in progress does not count: the card reads as if the final results are not yet on file &mdash; Academic is at most <strong>Probable</strong>, the card says the final transcript is still owed, her Documents page asks her for her final academic transcript, and once she has submitted the system asks her for it too (when her programme asks for higher results). Only what the page itself shows decides this: a transcript whose status line is missing from the page or cannot be read stays <strong>not checked</strong> and nobody is asked to upload it again. A <strong>Matriculation offer letter</strong> uploaded here is not a results document and is flagged as such. Asasi and other Diploma results (UiTM, private colleges) are <strong>not checked</strong> yet &mdash; read the document yourself. When the document looks like a different kind of results, or an SPM slip, the card
        says so and the student was shown a note; none of these stops her application. Since 27 October 2026 a higher result uploaded as her
        <strong> SPM slip</strong> is recognised too: the card says it is a higher result, not an SPM slip, nothing is compared with her SPM
        grades and she is never told to change them; where her page shows the higher-results card she is offered a one-tap move into it.</>,
    },
    {
      q: <>The Academic card says a grade <strong>could not be checked</strong>, or a ± difference needs <strong>checking by eye</strong>. Why is it not a tick or a red mark?</>,
      a: <>Since 13 November 2026 the SPM and STPM checks follow the same rules. When the read of her slip
        <strong> missed rows</strong> (for STPM: Pengajian Am was not read, or a row was not recognised), the card
        names the subjects it could not check, gives no tick, and the case stays at most <strong>Probable</strong>
        &mdash; read those grades on the slip yourself. When the SPM slip prints more subjects than the read caught,
        the card says so and gives no Subjects tick, even when every subject she entered was found. On an STPM slip
        the system read exactly (not by AI), a subject she entered that the slip does not print is a
        <strong> red</strong> difference, as it is for SPM; on an AI read it is named as not checked (amber), because
        the read may simply have skipped that row. When her STPM grade and the slip differ only
        by the <strong>+ or &minus;</strong> (A against A&minus;, B+ against B), the card shows it in amber and asks you to
        check it by eye, because the read can be wrong about a small sign; it stays red when the system read the
        slip&rsquo;s text exactly rather than by AI. A different letter is always red. A higher result she put
        in the SPM slip card no longer holds a clean Academic card back from <strong>Certain</strong> when her
        higher-results card is clean. And a course counts as a <strong>degree</strong> by the same test everywhere:
        if its name says it is a degree, she is asked for her higher results before she submits, even when an old
        Form Six pathway is saved with it. Three keep the earlier rule, with no new ask before submit: a PISMP pathway, a preparatory
        programme (&ldquo;Persediaan&rdquo;) and the &ldquo;American Degree Programme&rdquo; (spelt either way). A saved
        catalogue course decides by the course, not by its name. The award and the
        funding estimate treat every course as they did before. One change by the owner&rsquo;s ruling of
        14 November 2026: a <strong>PISMP</strong> student (the IPG teacher-training degree &mdash; a PISMP,
        &ldquo;Perguruan&rdquo; or &ldquo;Bachelor of Teaching&rdquo; programme, or an Institut Pendidikan Guru,
        IPG, IPGM or IPGK) who holds <strong>only SPM</strong> is never owed higher results, before or after she
        submits, so her Academic card is not held back for them. A PISMP student who has entered her STPM or
        Matriculation results is checked on them as before. An &ldquo;Ijazah Sarjana Muda Pendidikan&rdquo; at a
        university (such as UPSI) is not PISMP, even if a PISMP pathway is saved with it.</>,
    },
    {
      q: <>The Academic card says the student <strong>only has SPM results</strong>, or <strong>moved</strong> a slip between the results cards. What happened?</>,
      a: <>Before submitting, she either chose &ldquo;Continue with SPM results only&rdquo; &mdash; the STPM,
        Matriculation, Asasi or Diploma results she had entered were removed, her SPM results were kept, and
        she is now assessed on SPM &mdash; or moved an SPM slip she had put in the higher-results card into the
        SPM slot. The note gives the date (and, for the first, which results went and their CGPA). She may
        have been shortlisted on the results she removed: the shortlist was <strong>not</strong> run again, so
        judge the change yourself and ask at interview if it is unclear. Once an application is submitted
        these actions are closed &mdash; request any document you need instead. A higher result moved OUT of the SPM card (by her, or by the HalaTuju team on 26 October 2026) is noted the same way, naming the card it came from (the SPM card or the semester result).</>,
    },
    {
      q: <>Why did STPM students move up the list when I sort by <strong>merit</strong>?</>,
      a: <>The merit score is now <strong>out of 100 for every student</strong>. An SPM student&rsquo;s is
        worked out from her SPM grades and co-curriculum, exactly as before. An STPM student&rsquo;s used to be
        her CGPA as it stands (for example 3.70), so every STPM student sorted below every SPM student; it is
        now her overall figure ÷ 4 × 100 (her CGPA with her co-curriculum score counted in, so an overall of 3.70 shows as 92.5), the same conversion the course guide uses. Her
        CGPA itself has not changed: it has its own <strong>CGPA</strong> slot on the Academic card. A dash means there are no
        results to score yet &mdash; it is not a zero, and it always sorts last.</>,
    },
    {
      q: <>Where do I see what the student told us about their <strong>family</strong>?</>,
      a: <>In <strong>Family &amp; finances</strong>, under <strong>About your family</strong>: each family member
        the student listed, their occupation, an <strong>Earns</strong> tag for those who work, any monthly income they declared, and why and since
        when someone is not working. These are the student&rsquo;s own answers, not checked facts. The
        <strong> Parent contact</strong> line above them is only the person we call &mdash; it is not the whole
        family. The small tick beside that name appears only when the name matches a parent&rsquo;s or
        guardian&rsquo;s IC the student uploaded; no tick means it does not match, or no such IC has been read.</>,
    },
    {
      q: <>How is the list of <strong>who works</strong> in the household decided, and what happens after a reopen?</>,
      a: <>It is read from the student&rsquo;s <strong>Your story</strong> family list; there are no &ldquo;who
        earns&rdquo; tick boxes. After a reopen, the earner list is the one saved at the first decision. An older
        case decided before the family list went live, when reopened, follows the new rule: its earner list is worked
        out from Your story and saved at its next decision. For the first week after go-live, a family ask on an older
        case (submitted before the family list went live) shows in the Action Centre only; it sends no email of its
        own. After that week, a student whose family ask is still open gets one catch-up email, and every new ask
        sends its own email as usual. Papers of a person who is not on the family list
        show as <strong>Archived (not on the family list)</strong> in the Documents drawer and do not count.</>,
    },
    {
      q: <>What does the small blue <strong>tick</strong> beside a value mean?</>,
      a: <>That the value is backed by a document they uploaded. The <strong>school</strong> is ticked from their
        school-leaving certificate <strong>or their SPM results slip</strong> (the school where they sat SPM; the
        certificate is used first when both match); the slip&rsquo;s school is a tick only, never a chip in the
        Documents drawer. Their <strong>SPM grades</strong> are ticked from their SPM results slip (one tick after the
        subjects); their <strong>programme</strong>, <strong>institution</strong> and <strong>reporting date</strong> from
        their own offer letter &mdash; including when we filled them in from that letter for them. No tick means
        no such document has been read yet, or it shows something different; it is never a sign of a problem on
        its own. The school is always shown in capitals, as the documents print it. When they named no
        institution, the card shows the one on their offer letter.</>,
    },
    {
      q: <>I pressed <strong>Re-run</strong> on an old copy and it became the live one. Why?</>,
      a: <>Re-run on a copy under <strong>Old / Replaced</strong> reads it again and then compares it with the live
        copy for the same person and the same request, using the same rule as a new upload. If the old copy now
        reads better, it takes the live copy&rsquo;s place; if not, nothing changes. No other document moves.
        It does not compare offer letters, salary slips (an upload may file a salary slip as an EPF statement
        once it reads it), bank statements, income support documents or other documents, nor a copy the system
        marked as a sample: for those, ask the student to upload again, as before. It never brings back a copy older than the live one or an STR in
        a stranger&rsquo;s name, and does nothing once the case is decided. It also leaves a copy where it is when
        the copy names a different family member from the one it is filed under (say, an EPF statement filed
        under the father that reads the mother&rsquo;s name): check whose document it is.</>,
    },
    {
      q: <>What is the <strong>place-of-birth</strong> icon on the case header?</>,
      a: <>The state the student was born in (for example <em>Perak</em>). It shows as a map-pin icon on the
        facts line under her name; hover or tap the icon to read its name. It is read from the place-of-birth
        code in her IC number (the two digits in the middle). A gift can accept only students born in certain
        states; one born elsewhere, born outside Malaysia, with &ldquo;place of birth unknown&rdquo; (code 82), or
        whose IC number cannot be read does not pass that rule. The rule is checked again every time the case
        opens: if the IC number was changed after she applied and no longer meets it, a red <em>state</em> chip
        shows beside her status, and QC can accept the case only with a recorded reason. Where you are in doubt, request her birth
        certificate.</>,
    },
    {
      q: <>Why do I only see some applicants?</>,
      a: <>You see <strong>only the applicants assigned to you</strong>, so you can focus on your own. That&rsquo;s
        normal.</>,
    },
    {
      q: <>Why does my profile ask for my languages?</>,
      a: <>So we can assign you students you can speak with comfortably. Set your fluency in English, Bahasa Melayu
        and Tamil on your <strong>Profile</strong> — we match you to applicants whose preferred language you
        share.</>,
    },
    {
      q: <>Will my phone number be shared with students?</>,
      a: <>Your number may be shared with the students assigned to you, so they know to expect your call. It&rsquo;s
        on by default — you can <strong>opt out anytime</strong> on your Profile. Your <strong>home address is
        never shown to anyone</strong>, including the programme lead.</>,
    },
    {
      q: <>I need a break. How do I stop being given new students?</>,
      a: <>On <strong>My profile</strong>, in the <strong>Taking part</strong> card, tick <strong>Pause new
        cases</strong>. Nobody new will be assigned to you until you untick it. You don&rsquo;t need permission
        and nobody is judging — this is unpaid work and life happens.</>,
    },
    {
      q: <>If I pause, do I lose my account or the students I already have?</>,
      a: <>No. Pausing is <strong>not</strong> leaving: you keep your account, you can still sign in, and
        <strong> any interview already yours stays yours</strong> — please finish those, or tell the programme
        lead if you can&rsquo;t. Only <em>new</em> assignments stop.</>,
    },
    {
      q: <>Can somebody pause me without asking?</>,
      a: <>Your organisation admin can, and it is meant kindly — usually when someone has gone quiet and cases are
        waiting. It takes nothing away from you, and the same switch brings you back whenever you want.</>,
    },
    {
      q: <>What is the &ldquo;Student profile (draft)&rdquo;?</>,
      a: <>A short summary written automatically from the student&rsquo;s own application. A helpful starting point
        — always check it against the uploaded documents before relying on it.</>,
    },
    {
      q: <>How do I judge the Income check? It&rsquo;s the hardest one.</>,
      a: <>Two routes. <strong>STR route:</strong> the proof is an <em>approved</em> MySTR record — a
        <strong> SALINAN application-record is not proof</strong>, and nor is a page whose status only says
        &ldquo;Permohonan Diterima&rdquo; or &ldquo;Dalam Proses&rdquo; (incl. &ldquo;Dalam Proses Kelulusan&rdquo;;
        anyone can apply: the Status chip is red and the salary documents are judged instead; such a page
        never replaces an approved, rejected or amber STR already on file, and an approved STR whose name or IC
        number matches a family member&rsquo;s IC card is kept even against a rejection or an unread page uploaded
        for another family member; any other
        approved STR (someone outside the family, a parent whose IC is not uploaded yet, or a match found only
        through the birth certificate) holds no such place,
        so the usual order decides: a dated page first, then the newest), nor an application details page that lists the
        applicant&rsquo;s age and address with no status (its Status chip is red: &ldquo;Not an STR approval page (no
        approval shown)&rdquo;); if the status isn&rsquo;t clearly
        &ldquo;Lulus&rdquo;, ask for the MySTR Semakan Status page (with Maklumat Pembayaran open), or the approval letter.
        <strong> Salary route:</strong> payslips / EPF, judged against the gift&rsquo;s own income cut-off, which has
        two tests: household income at most the gift&rsquo;s limit, and income per person at most its per-person
        limit. Usually passing either one is enough; a gift set to &ldquo;all of these&rdquo; needs both.
        Exactly on a limit counts as a pass. A household close to the cut-off
        (less than one person&rsquo;s share of the gift&rsquo;s limit to spare) shows amber, because one
        undeclared earner could tip it over. A gift with only one of the two limits is judged on that one.
        When it&rsquo;s genuinely borderline, that&rsquo;s what the interview is for — don&rsquo;t force a verdict on weak
        evidence.</>,
    },
    {
      q: <>What do the <strong>Problem</strong>, <strong>Check</strong> and <strong>Unread</strong> pills on a document mean, and what are the ticks and crosses?</>,
      a: <><strong>Problem</strong> (red) means at least one check on the document failed. <strong>Check</strong>
        (amber) means nothing failed but something needs your eye. <strong>Verified</strong> means every check is
        green, and <strong>Unread</strong> means nothing could be checked yet. A chip shows a tick (green),
        an exclamation mark (amber) or a cross (red); a grey chip has no symbol and means not checked yet, or
        nothing to compare. A plain value is the value shown with no colour. Document chips and the pill come from the server. The student screen still works out three things itself: the supporting-document chip, the genuineness note, and when the IC and SPM results cards fold into a green done summary. The officer screen works out none of them. When the server sends no chips, the officer screen shows a grey Unread pill and no chips, and the student screen shows no status apart from those three. The drawer shows when the document was read (the year only when it is not
        this year), and the <strong>Checks</strong> panel beside an opened document lists every check with the
        full read and upload times. The reading is a starting point: a person decides.</>,
    },
    {
      q: <>What do the chips on a water or electricity bill mean, and where are the names and addresses?</>,
      a: <>A bill shows <strong>Type</strong>, <strong>Name</strong>, <strong>Address</strong> and
        <strong> Date</strong>, then the amount as a plain value. Only a wrong type (the wrong kind of bill) turns the other
        chips red. <strong>Name</strong> is green when the holder is the student or a family member, grey when
        the bill shows no name, and red when it is in an unrelated person&rsquo;s name.
        <strong> Address</strong> is green on a match, red on a mismatch and amber when it could not be
        checked. <strong>Date</strong> is green up to 3 months, amber from 3 to 6 months or when no date shows,
        and red over 6 months. The drawer shows the chips only, with no reason line. Open the bill to see why:
        the <strong>Checks</strong> panel gives the reason under each amber or red chip and shows the bill beside
        the application (names and addresses are only there), with the amount, and the period only when it differs from
        the bill date, and the notes when only one of the two bills was given.</>,
    },
    {
      q: <>What do the chips on a salary slip, EPF statement or support document mean, and where are the names?</>,
      a: <>A slip or EPF statement shows <strong>Type</strong>, <strong>Name</strong> and <strong>IC No</strong>,
        checked against the IC on file for the same person; a slip also shows <strong>Date</strong>. Name and
        IC No are green for a match and red for a mismatch. Grey means nothing was compared: a name or IC No
        not read on one side, or no IC on file for that person. IC No is amber only when the whole document
        could not be read or reads as a different document, so an unreadable slip shows IC No amber but Name
        grey. When the document&rsquo;s own IC No was not read and the document itself was read, there is no
        IC No chip at all. A wrong type turns Name red, and IC No red when an IC No was read. A slip&rsquo;s <strong>Date</strong> is green when the
        pay period is within the last {INCOME_DOC_CURRENT_MONTHS} months, amber when it is older or not shown,
        and never red. An EPF statement date is a plain value, because
        nothing checks it. The amount and any other copied value have no colour. An amount that looks misread,
        or a document that could not be read, is amber. The drawer shows the chips only:
        open the document and the <strong>Checks</strong> panel gives the reason under each amber or red chip and shows the name and IC No on the document beside
        the IC on file, and the values with their field names.</>,
    },
    {
      q: <>What do the chips on an STR page mean, and where are the names?</>,
      a: <>An STR page shows <strong>Type</strong> (only when the page may not be a real STR page: amber when unsure, red when it is not one), <strong>Name</strong>,
        <strong> IC No</strong> (only when a number was read), <strong>Status</strong> and <strong>Year</strong>.
        Name and IC No are checked against the family&rsquo;s IC cards: green for a match, red for a mismatch,
        grey when nothing could be compared. <strong>Status</strong> is green when an approval is shown. A
        page that only says <em>Permohonan Diterima</em> or <em>Dalam Proses</em> is not an approval: its Status is
        red and the pill reads <strong>Problem</strong>. A real MySTR page with no approval shown is red too. Status is grey when
        the page is another year&rsquo;s, which is why an older page shows grey rather than red: it is not this
        year&rsquo;s proof, and the Year chip says so. <strong>Year</strong> is green for this year&rsquo;s
        approval and amber when the page is older, for a later year, not proven, or its status could not be read; it is never
        red. An approved page with no date shows Year amber and reads <strong>Check</strong>, not Verified:
        the approval is there but the page does not prove this year. The drawer shows the chips only: open the page and the <strong>Checks</strong> panel gives the reason under each amber or red chip (when the Type
        chip is red, its reason explains the chips it turns red) and shows the name
        and IC No on the page beside the IC on file for the family member it was checked against, the status, and the year.</>,
    },
    {
      q: <>A student has used every upload for a document. Can I let them send it again?</>,
      a: <>Yes, on a case assigned to you that is still open. In <strong>Documents</strong>, the row reads
        <em> Upload limit reached.</em> with an <strong>Allow more uploads</strong> link: choose how many more and
        give a short reason. Each document can be given up to 8 extra uploads in all. The link shows only where a
        grant would work: never on a rejected, closed, withdrawn or expired case (unless its decision has been
        reopened), and from <strong>Awaiting QC</strong> on only for a document the student can still send at that
        stage (for example, higher results while the interview is being checked). See
        <em> Allow more uploads</em> in the Guide.</>,
    },
    ...REVIEWER_FAQ_LATER,
]
