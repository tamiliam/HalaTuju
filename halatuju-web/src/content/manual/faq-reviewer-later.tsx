/** The reviewer FAQ, second half — moved out of `faq-reviewer.tsx` whole (income Sprint 1b) when that
 *  file reached the 600-line standard. Moves only: every Q&A below is the line it was, in the same
 *  order; `REVIEWER_FAQ` spreads this list in at its end. */
import type { QA } from './types'

export const REVIEWER_FAQ_LATER: QA[] = [
    {
      q: <>What do the chips on a results slip or higher result mean, and where did the subject count go?</>,
      a: <>A results slip shows <strong>Name</strong>, <strong>Subjects</strong>, <strong>Results</strong> and the
        exam year (such as <strong>SPM 2025</strong>); a higher result shows <strong>Name</strong>,
        <strong> Qualification</strong>, <strong>CGPA</strong>, <strong>Results</strong> and the year (such as
        <strong> STPM 2025</strong>). Green is a match, amber needs
        your eye, red does not match and grey means nothing to compare. <strong>Results</strong> and
        <strong> CGPA</strong> go by what it means for the student: red when it cannot be read or the result
        breaks the gift&rsquo;s results rule, amber when it differs from what the student typed (something the student can fix),
        green when it matches. A <strong>Type</strong> chip shows only
        when the document may not be genuine; a red one turns the other chips red. The old count of subjects
        (such as &ldquo;(8/9)&rdquo;) has gone from the drawer: the Subjects chip says whether the subjects match.
        Open the document and the <strong>Checks</strong> panel shows the name on it beside the application, the
        number of subjects read, and the subjects not entered, not on the document or with a different grade.</>,
    },
    {
      q: <>A higher result on the <strong>SPM slot</strong> shows a red Type chip, but the other chips are not red. Why?</>,
      a: <>The student uploaded an STPM, matriculation, foundation or diploma result where the SPM slip belongs. The
        red Type chip is the sign: open it and the Checks panel says so (&ldquo;A higher result was uploaded as the SPM
        slip.&rdquo;). It is a results document, so its name is still checked and nothing else turns red. Ask for the
        SPM slip. An amber Type whose Checks panel says the final one is still owed means the page is not the final
        result: ask for the final transcript.</>,
    },
    {
      q: <>Why is a semester result&rsquo;s <strong>CGPA</strong> not coloured, and what do the school-leaving chips mean?</>,
      a: <>Nothing checks a semester CGPA, so it is a plain value with no colour; only its <strong>Name</strong> and
        <strong> IC No</strong> are checked. On a semester result read by the newer reader, a blank says why: amber
        <strong> Not on this page</strong> (the student is asked for the full slip); grey <strong>This institution&rsquo;s
        slips do not print the IC</strong> (UMPSA and UMT only: nobody is asked); a grey CGPA &ldquo;Not printed on this
        slip&rdquo;. The CGPA is amber in two cases: a file of more than one page where the CGPA came from page 1
        (a semester result, a stage or year result or a transcript), and a file of more than four pages, where
        the reader did not see every page. It says &ldquo;May not be the latest semester. Check the latest
        semester.&rdquo; Only you see it; the student is
        asked nothing. The <strong>Checks</strong> panel shows the term the CGPA was printed for beside it.
        Only you see the <strong>Institution</strong> chip (amber when it is not shown or the page cannot be tied
        to the student). A red <strong>Type</strong> &ldquo;Not a semester result&rdquo; with no CGPA turns Name and IC No red
        and asks the student for the right slip again. A school-leaving certificate shows <strong>School</strong>,
        <strong> Name</strong>, <strong>IC No</strong> and <strong>Behaviour</strong>: good is green, a concern is
        amber, bad is red, and a rating the system could not place is amber. Names, IC numbers and schools are not
        in the drawer: the <strong>Checks</strong> panel shows them beside the application. The
        school-leaving notes are read there too. AI notes are not shown on the drawer row either: a small grey note
        icon with a count shows instead, and you open the document to read them under <strong>AI notes</strong>.</>,
    },
    {
      q: <>An offer letter shows <strong>IC No</strong> grey, <strong>Pathway</strong> amber, or a red <strong>Type</strong>. What does each mean?</>,
      a: <><strong>IC No grey with no symbol</strong>: the issuer prints no IC on its letters, so there was nothing to compare; it is not
        a fault. <strong>IC No amber</strong>: the IC could not be read, or the student&rsquo;s profile has no IC to compare it with. <strong>Pathway amber</strong>: the course differs from the student&rsquo;s choice, or the letter replaces an earlier
        offer for another course (the Checks panel shows the course it switched from); the student confirms the final course on
        submitting. Pathway is never red. A <strong>Reporting date</strong> chip is green when the letter&rsquo;s date is an official reporting summons and amber when the letter shows none. A date that is not an official summons shows as a plain date, grey with no tick. <strong>A red Type</strong>: the page is not an offer letter from a public institution, so
        Pathway and a Reporting date status chip (green or amber) go grey, a plain date stays plain; Name and IC No keep their own colours. The names, IC numbers, schools and addresses are not in the
        drawer: open the document and the <strong>Checks</strong> panel shows them, with the reason under each amber or red chip.</>,
    },
    {
      q: <>A birth certificate shows <strong>Father</strong> grey, or every name amber, or a red <strong>Type</strong>. What does each mean?</>,
      a: <><strong>Father grey</strong>: the certificate names no father, so there was nothing to compare; it is not
        a fault. <strong>Every name amber</strong>: nothing could be read off the page (the old single &ldquo;Could not
        read&rdquo; chip is gone), so ask for a clearer copy. <strong>A red Type</strong>: the page is not a birth
        certificate, so Child, Mother and Father are red too; nothing read off a wrong document counts. A guardianship
        letter has no Type chip. The names are not in the drawer: open the document and the <strong>Checks</strong> panel
        shows each name read off the document and what it was compared with (Mother and Guardian with the IC uploaded for
        them, Child with the student&rsquo;s name and IC number, Ward with the student&rsquo;s name, Father with the
        student&rsquo;s name), with the reason under each amber or red chip.</>,
    },
    {
      q: <>A row on an STR, payslip or EPF statement is <strong>grey</strong>. And what does a parent&rsquo;s IC show when it looks like the wrong card?</>,
      a: <>A <strong>grey</strong> row (no tick, no cross) means we could not read one side of that check: either this document
        gave us nothing usable for that row, or the parent&rsquo;s IC it is checked against did not &mdash; a blank,
        or a stray mark such as a colon or a form label in place of a name. Nothing was compared, so there is no
        tick, and it never turns another document amber or red. If the family&rsquo;s IC numbers already link the
        documents (the birth certificate, the parent&rsquo;s IC and the income proof), the case is unaffected; read the
        name on the page yourself if you want to be sure. When a parent&rsquo;s IC and an income document really
        disagree, the red shows on the <strong>income document</strong>, not on the IC: the IC&rsquo;s Name and IC No stay
        grey (see the income document). When the card looks like another family member&rsquo;s (or a number was misread),
        Name and IC No are both amber with a reason line, and the student
        sees &ldquo;We will check this for you&rdquo;. This changes only what the chips show: the case&rsquo;s checks and
        verdict are worked out exactly as before.</>,
    },
    {
      q: <>A note says the card in the <strong>father&rsquo;s slot</strong> may be a brother&rsquo;s or sister&rsquo;s. What do I do?</>,
      a: <>The student&rsquo;s name carries their father&rsquo;s name after A/L, A/P, S/O, D/O, BIN or BINTI. On the
        father&rsquo;s own MyKad that name is <em>his own name</em>; on a sibling&rsquo;s card it sits <em>after</em>
        their A/L or BIN. This card has the name in the sibling&rsquo;s place (for example ALI BIN AHMAD, when the
        student&rsquo;s father is AHMAD). The same note appears when a brother&rsquo;s or sister&rsquo;s slot holds a
        card shaped like the father&rsquo;s. The link stays <strong>pending</strong>, with no &ldquo;relationship
        confirmed&rdquo;, and the band does not go green on this card alone. The student sees nothing and gets no
        ticket. Open the card and decide <strong>by eye</strong> whose card it is. If a birth certificate is on
        file, it names the father, so you can compare the names. A birth certificate <strong>does not clear this
        note</strong>: the link stays pending, and the decision is yours. If the card belongs to the person in
        that slot, carry on. If not, ask for the right card in the usual way.
        A child named BINTI ABDULLAH whose father is &ldquo;NAME BIN ABDULLAH&rdquo; can raise the same note, so
        compare the names by eye and decide.</>,
    },
    {
      q: <>How do I ask the student a question?</>,
      a: <>Use <strong>Raise a query</strong> or <strong>Request a document</strong>. They get an email; their
        reply shows in the <strong>Outstanding</strong> box. While the student is still completing their
        documents, a note takes the place of both: what they still owe is listed under <strong>Blockers</strong>,
        and they are already being asked for it. On an optional document (an EPF statement, a utility bill, a
        school-leaving certificate) the student may tap <strong>I don&rsquo;t have this</strong>: the ask closes
        and the reason shows in <strong>Outstanding</strong>.</>,
    },
    {
      q: <>Why is there no EPF question for an unemployed parent?</>,
      a: <>An EPF statement is asked only for an earner with a payslip on file, and not when the payslip shows no
        KWSP line: it is there to confirm that person&rsquo;s income. A parent with no income has nothing for it to
        confirm, so the student is not asked, and an EPF question still open for such a parent closes by itself.
        Nothing about the verdict changes. For <strong>Unemployed for more than 12 months, no income</strong> the
        family is asked instead to say briefly why and since when. That line, <strong>Retired, no pension</strong> and
        <strong> Unable to work, no allowance</strong> get no card and no EPF question. A member with <strong>Retired,
        gets a pension</strong>, <strong> Unable to work, gets an allowance</strong> or <strong>Unemployed, job ended in
        the last 12 months</strong> is an earner with a card; for the last one a payslip up to 12 months old (or the
        PERKESO payment statement) is accepted, and the Date chip can be amber. An older payslip counts for nothing, so
        it raises no EPF question and the paper is asked for as missing. On new applications the pension or benefit
        question is no longer asked for <strong>Retired, no pension</strong> or <strong>Unable to work, no
        allowance</strong>. A case submitted before the change keeps that question, its EPF question and its stored
        ticks. A case first submitted before the change shows the old job words on the officer screens.</>,
    },
    {
      q: <>Why does the student see a water or electricity bill as &ldquo;optional&rdquo;?</>,
      a: <>A bill says little about need, so it is asked softly: &ldquo;Optional: only if you have one&rdquo;. The
        wording no longer claims we could not use a bill the student never sent. The student may tap <strong>I
        don&rsquo;t have this</strong> and give a reason. A bill left open, or declined, is never a gap against the
        student; read the reason in <strong>Outstanding</strong> and judge it yourself. An optional
        bill ask never holds the case; a bill you ask for by hand holds it until the student answers or her answer window ends.</>,
    },
    {
      q: <>What if the student says they don&rsquo;t have it?</>,
      a: <>Every document request (a payslip, a letter, anything the system, Check 2 or you asked for) has an
        <strong> I don&rsquo;t have this</strong> button. The student picks a reason: she does not have it, cannot get
        it now, chooses not to give it, or <strong>Other</strong> with a note. The request closes and is never asked
        again by itself; <strong>Outstanding</strong> and the fact card show <strong>Student declined</strong> with the
        reason and note. A decline changes nothing else: the document is still missing, so the gap stays on the
        verdict, and the case is no longer held for that request. Weigh the reason at interview. To ask for it
        again, raise a new document request.</>,
    },
    {
      q: <>What does the small <strong>Useful</strong> tag in Outstanding mean?</>,
      a: <>Every ask is <strong>Important</strong> or <strong>Useful</strong>. Important asks (a payslip, a MyKad, a
        results slip, anything you request by hand) are worded firmly and
        the student sees them first; the Check 2 ones end with &ldquo;This helps your case a lot&rdquo;, but the Check 1
        re-asks of a required document do not, because that document is required, not a bonus. Useful asks (an EPF statement, a newer payslip, a school-leaving certificate, a
        water or electricity bill) are worded &ldquo;Optional: only if you have one&rdquo;, come after, and are left out
        of her progress bar. Only a Useful ask carries the tag. She may decline it with <strong>I don&rsquo;t have
        this</strong>, like any other. The tier changes wording, order and the wait: a Useful ask never holds the case; most do until she answers or her window ends. No verdict, stage or score moves.</>,
    },
    {
      q: <>What does &ldquo;Save verdict &amp; generate final profile&rdquo; do?</>,
      a: <>It records your decision and creates the final, polished profile — and sends the case on for
        <strong> QC</strong>. The student becomes visible to sponsors only once QC accepts it.</>,
    },
    {
      q: <>I recommended, but it says &ldquo;NOT sent to QC — still missing&rdquo;. What is checked?</>,
      a: <>Your verdict is saved; the case just cannot go to QC yet. Once the student has submitted and the case
        is at interview, only what the student can still fix in the Action Centre is checked: the
        <strong> documents</strong>, the <strong>consent form</strong> and the <strong>guardian&rsquo;s
        documents</strong>. The line names which one is missing. The interest quiz, the story, the address, the
        family details and the funding answers are not checked again then, because the student can no longer
        change them. Before the interview stage (a case not submitted yet, or one still waiting for its
        interview) everything is still checked in full.</>,
    },
    {
      q: <>What&rsquo;s the difference between rating Pass/Fail and recommending?</>,
      a: <>The <strong>Pass/Fail</strong> on each fact records whether <em>that fact is right for the student</em>.
        <strong> Recommend / Decline</strong> is your actual recommendation. They&rsquo;re separate: you can Pass all
        four facts and still <strong>Decline</strong> — for instance, income verified but above the gift&rsquo;s income cut-off.
        A Pass or Fail tap records the student&rsquo;s fact; it does not rate the AI. You are assessing
        the student: mark <strong>Pass</strong> if this fact is true for them, and <strong>Fail</strong> if it is
        not true or not proven. Every Fail asks <strong>Why?</strong>, with
        <em> Other</em> already chosen; change it if a better reason fits. If you Recommend
        while a fact is on Fail, you see a warning, but you can still go ahead. QC then takes a second look at
        those facts (a Fail on a green fact, or a Fail you still recommended) and may give their own
        <strong> Pass</strong> or <strong>Fail</strong>; it is optional. Leads see a Reviewer score and a QC score
        beside your name; both measure how often the AI agreed with the calls, not you. You do not see the AI
        prediction card yourself.</>,
    },
    {
      q: <>What does each of the four facts ask me to prove?</>,
      a: <><strong>Identity</strong>: the student is who they say they are. <strong>Results</strong>: the results
        are real. <strong>Pathway</strong>: a real offer for a course this programme funds (a public IPTA or ILKA,
        the right start year, not already funded, not abroad). <strong>Income</strong>: the family is within the
        gift&rsquo;s own income cut-off (household income at most the gift&rsquo;s limit, or, above that, income
        per person at most its per-person limit).</>,
    },
    {
      q: <>Which reasons can I give when I <strong>Fail</strong> a fact?</>,
      a: <>Five, all about the student, never the AI: <em>Proof is missing/unclear</em>, <em>Document looks
        false/altered</em>, <em>Document(s) show something different</em>, <em>Interview revealed something
        different</em>, and <em>Other</em>. Every Fail takes one; <em>Other</em> is chosen for you until
        you pick another.</>,
    },
    {
      q: <>Why is <strong>Recommend</strong> greyed with &ldquo;Record the reporting date&rdquo;?</>,
      a: <>A recommendation needs the date the student reports to her course. When the reporting-date box shows
        and no date is saved, enter it in that box (the <strong>Still to do</strong> line takes you there). Decline
        needs no date. If the offer letter&rsquo;s date can be read and is already saved, the box does not show and
        nothing is asked. A letter whose date cannot be read (only a month and year, say) still shows the box.</>,
    },
    {
      q: <>Can QC accept my recommendation while a fact is red?</>,
      a: <>Not without a reason. While a fact is still red or shows <em>Rule not met</em>, QC&rsquo;s Accept is
        blocked; QC can resolve it, reopen it to you, or record a reason for going ahead, which is kept on the
        case.</>,
    },
    {
      q: <>Can I undo a decision after I Save?</>,
      a: <>Not as a reviewer — <strong>Save is final from your side</strong>. If something needs changing, contact
        the HalaTuju team (<strong>help@halatuju.xyz</strong>); someone with <em>Manage applications</em> can reopen the case. Check the facts
        before you save.</>,
    },
    {
      q: <>What&rsquo;s the recommended amount for?</>,
      a: <>It&rsquo;s your suggestion of how much assistance would help, set on the slider. It guides the
        sponsor.</>,
    },
    {
      q: <>The offer letter doesn&rsquo;t match the stated pathway — what do I do?</>,
      a: <>Note it and ask in the interview (or raise a query). They may have updated their plan; you can also ask
        them to upload the latest offer letter, which replaces the old one.</>,
    },
    {
      q: <>When is the student asked to pick her course?</>,
      a: <>Only when her offer letter does not match <strong>one</strong> course in our list (owner&rsquo;s ruling,
        18 November 2026). When the letter names exactly one course, nothing is asked: if she had not chosen a
        course, the letter&rsquo;s course is recorded for her; if she named up to three top choices while waiting
        for offers and the letter is for another course, that is fine too. She is asked &ldquo;is this your final
        pathway?&rdquo; only when she picked one course herself and the letter is for a different one. A course
        name with options in brackets (&ldquo;Sains Kemasyarakatan [Ekonomi / Sains Politik / &hellip;]&rdquo;)
        matches a letter naming the course alone or with one of those options. For an STPM or diploma student
        with no offer letter yet, the Pathway card shows the degree she named as context.</>,
    },
    {
      q: <>A card is red. How do I tell <strong>&ldquo;Can&rsquo;t verify&rdquo;</strong> from <strong>&ldquo;Rule not met&rdquo;</strong>?</>,
      a: <>Read the word under the card name. <strong>Can&rsquo;t verify</strong> means proof is missing or
        unreadable: ask for it or read the document yourself. <strong>Rule not met</strong> means a gift rule is
        broken (income above the gift&rsquo;s income cut-off, a fully funded or overseas programme, a course starting outside the
        allowed years, an offer from a private college or university (IPTS), or an offer that is not official). A card with a broken rule is always red, even when its
        status is Review. The legend under the cards explains both.</>,
    },
    {
      q: <>The Pathway card is red with <strong>&ldquo;Fully funded or overseas programme&rdquo;</strong>. Why?</>,
      a: <>Her chosen programme is the <strong>American Degree Program</strong> under MARA, which is fully funded,
        or a preparation programme for study abroad (&ldquo;Program Persediaan &hellip; Luar Negara&rdquo;, run by
        MARA, JPA or another sponsor). This gift supports neither (owner&rsquo;s ruling, 14 November 2026). It works like income above the
        gift&rsquo;s income cut-off: the case is flagged and the usual recommendation is to decline, but it is not declined for you
        and the amount is unchanged. Confirm at interview &mdash; if she is in fact on a different programme,
        say so in your conclusion. The &ldquo;American Degree Transfer Program&rdquo; and an ordinary
        &ldquo;Degree Programme&rdquo; are not affected.</>,
    },
    {
      q: <>The Pathway card is red with <strong>&ldquo;Offer from a private college or university (IPTS)&rdquo;</strong>. Why?</>,
      a: <>HalaTuju supports public courses only, so an offer letter from a private college or university (an
        IPTS) breaks the rule for every gift (owner&rsquo;s ruling, 18 November 2026). That includes a public
        university&rsquo;s private wing, such as UTM SPACE, a Pendidikan Berterusan centre, UM&rsquo;s Saluran
        Terbuka (SATU), UMS PPPL or a Sdn Bhd operator, and named private bodies such as KPTM, UniKL and GMI. We
        flag it when the letter names one of these, or when our document check called the letter an IPTS offer
        and the institution on it is not a public one we know. It works like the other broken rules: the case is
        flagged and the usual recommendation is to decline, but it is not declined for you, the amount is
        unchanged, and the student is not told or asked anything new. If the letter is in fact from a public
        institution, say so in your conclusion: a wrong flag helps us improve the check.</>,
    },
    {
      q: <>The Pathway card is red with <strong>&ldquo;Course started in &hellip;&rdquo;</strong>. Why?</>,
      a: <>Some gifts accept only students whose course started in certain years (for example 2025 and
        2026). The start year is read from her offer letter only, never from a date typed on the application:
        first the letter&rsquo;s reporting date; if it has none, a single year on the intake line; if it shows
        a session, a plain year straight after an intake word counts only when it is one of the
        session&rsquo;s two years (&ldquo;Ambilan 2023 Sesi 2025/2026&rdquo; is left for you to check: 2023 may
        name a group of school leavers, not her intake); otherwise the session&rsquo;s first year (&ldquo;2024/25&rdquo; means 2024), or its second year
        when it says Sesi 2, Sesi II, Semester 2, Semester II or Ambilan 2. A month or date beside the
        session is never ignored. It counts only after an admission phrase (Tarikh Kemasukan, Tarikh
        Mendaftar, Tarikh Pendaftaran, Lapor Diri, Ambilan, Pengambilan, Kemasukan, Intake, Admission, Date
        of Registration, Date of Admission; an admission number such as &ldquo;No. Kemasukan&rdquo; is not
        one): a full date inside the session gives its year (&ldquo;Tarikh Kemasukan:
        10/03/2025&rdquo; means 2025), and a month with no year, on a line with such a phrase and no event
        or deadline word (cuti, exam, ujian, yuran, tutup, bertarikh, dikemaskini, hingga, tamat, until and
        the like), gives the second year for
        January to April and the first for May to December (&ldquo;Ambilan Sesi 2024-25 Mac&rdquo; means 2025).
        Words such as mulai, bermula, commencing or Semester start nothing. Any other month or date on that
        line (&ldquo;Sesi 2024/2025 bermula Februari&rdquo;, a closing or letter date, a date with no year or
        a two-digit year such as &ldquo;16 Feb 25&rdquo;) makes it unclear. A plainly misspelt month
        (&ldquo;Febuary&rdquo;, &ldquo;Febuari&rdquo;, &ldquo;Agust&rdquo;) counts as that month. An unclear date is left for
        you to check. So is a reporting date with no full year (&ldquo;16 Februari&rdquo;). An exam year (SPM, STPM, SKM,
        MUET and the like, also &ldquo;SPMs&rdquo; or &ldquo;SPMleavers&rdquo;) is never taken as the start year. It is left for you to check when the letter names a later semester or
        year (Year 2, Semester 3, final year, Upper Six, &ldquo;Part 4&rdquo;), even in the programme name;
        says readmission or credit transfer; is a confirmation letter that does not name her intake (Year 1,
        Lower Six, or an intake month and year: &ldquo;Semester 1&rdquo; is only her current semester); has
        several years, or only an exam year, and no reporting date; or has a misprinted year
        (&ldquo;2O25&rdquo;). Nothing is shown until the letter has been read. Hers
        is outside the gift&rsquo;s years, so the case is flagged like income above the gift&rsquo;s income cut-off: the usual
        recommendation is to decline, but it is not declined for you and the amount is unchanged. Confirm at
        interview. She sees a short line on her offer letter card naming the gift&rsquo;s years; it tells her a
        reviewer still decides. If the line says instead that the start year <strong>could not be read</strong>, nothing is
        flagged: check the year on the letter yourself.</>,
    },
    {
      q: <>Why was the student asked for a <strong>recent confirmation letter</strong>?</>,
      a: <>Her confirmation-of-studies letter (not an offer letter) is older than your organisation&rsquo;s window (6 months unless
        your organisation admin changed it under Organisation settings) and her course should already have
        started, so the system asked her for her offer letter or a recent confirmation-of-studies letter. It is only a request: it never fails a check, never changes the
        verdict or the amount. Like other Important requests, it holds the case back from a reviewer until she answers or
        her answer window ends.
        It is not asked when the letter&rsquo;s date cannot be read, while the reporting date on the letter is
        still to come (or cannot be read and may still be to come), when the letter gives no reporting date and the
        date recorded on the case is today or later (unless another letter on file gives that same day), or when a
        recent confirmation letter is already on file (from any institution). It is never asked when she has an offer letter on file: a confirmation letter only stands in for a missing offer letter.
        Her upload of an offer letter or a recent confirmation letter closes it; an old confirmation letter sent again leaves it open.
        To close it for good without a letter, use Waive, not Resolve: Resolve lets the next sync re-open it
        and email the student again.</>,
    },
    {
      q: <>The student has completed a semester or two — should I ask for more?</>,
      a: <>If they have their results (CGPA), you may ask them to upload the latest result. If it&rsquo;s
        satisfactory (above 3.0), you may consider recommending them for support.</>,
    },
    {
      q: <>How do the suggested interview questions work?</>,
      a: <>In the <strong>Interview Stage</strong>, tap <strong>Suggest interview questions</strong> — the system
        proposes a few from this student&rsquo;s record; tap <strong>Generate more</strong> for others. A prompt,
        not a script: ask your own too, and jot <strong>one line</strong> per point before you submit. Every
        point needs an answer — <strong>Resolved</strong>, a short note (even &ldquo;See conclusion&rdquo;), or
        <strong> Delete</strong> — or the submit is refused and Recommend and Decline stay greyed out. Press either greyed button and the <strong>Still to do</strong> list names what is missing and links to it.</>,
    },
    {
      q: <>Why is there always a &ldquo;Motivation &amp; grit&rdquo; point on the agenda?</>,
      a: <>Motivation is deliberately a human judgement — the system never scores it — so it&rsquo;s always on the
        agenda, and flagged for extra attention when the statement of intent is thin.</>,
    },
    {
      q: <>How do I schedule the interview?</>,
      a: <>On the applicant&rsquo;s page, use <strong>Interview scheduling</strong> to propose three times.
        The student picks one and a <strong>Google Meet</strong> link is created automatically — you both get a
        confirmation, plus reminders the day before and an hour before. The Guide&rsquo;s <strong>Scheduling the
        interview</strong> steps show each screen.</>,
    },
    {
      q: <>What if the student needs a different time, or doesn&rsquo;t book?</>,
      a: <>They can <strong>reschedule or cancel</strong> up to 12 hours before (your organisation may set another cut-off), and you&rsquo;ll see the
        change. If they cancel, just propose fresh times.</>,
    },
    {
      q: <>The student stops responding, or tells me they no longer want the scholarship. What do I do?</>,
      a: <>Write it in your <strong>interview findings</strong>, such as &ldquo;Did not attend twice&rdquo;.
        Answer or delete each agenda item, and mark the four facts Pass or Fail. Then select
        <strong> Decline</strong> and submit. The decline goes to <strong>Quality
        check</strong> like any other. Nobody can decline a case at this stage without QC, and it cannot be
        closed instead: Close works before an award only at Submitted and Recommended.</>,
    },
    {
      q: <>What is <strong>Org admin and reviewer notes</strong> on a student&rsquo;s page?</>,
      a: <>A conversation between you and your organisation admin about this student: the points they would like
        you to explore, and your replies (<strong>Reply</strong>, then <strong>Send reply</strong>). You can write
        until you record your recommendation.
        A <strong>New note</strong> mark by the student&rsquo;s name means your org admin has written since you
        last opened the page. The student and sponsors never see the notes, and they are not used in the
        AI-written profile.</>,
    },
    {
      q: <>What is the <strong>New document</strong> mark, and when does it go?</>,
      a: <>A student has answered something you asked for (an upload, a typed answer, a confirmation or
        &ldquo;I don&rsquo;t have this&rdquo;) on a case you hold. The mark shows by the name in your list, with a
        line in the bell, and clears when you open the case. A case drops off once it reaches Awaiting QC and stays off at every later stage. At
        08:00 each day you get one email, only on days with something new, with case numbers and counts only.
        In Documents each file shows its upload and read times, and in Outstanding each item shows when it was
        asked and when the student uploaded or answered. All times are Malaysia time.</>,
    },
]
