import type { ManualChapter } from './types'

/** Reviewer chapter — the existing reviewer guide, re-homed as a role chapter.
 *  Sponsor-vetting is deliberately absent: that power moved to the org admin. */
export const roleReviewer: ManualChapter = {
  slug: 'role-reviewer',
  title: 'Reviewer',
  group: 'role',
  role: 'reviewer',
  blurb: 'Check the facts on your assigned applicants and recommend a decision.',
  sections: [
    {
      anchor: 'reviewer-overview',
      title: 'Where you land: your overview',
      body: (
        <>When you sign in you arrive at <strong>Overview</strong> — the first entry under your gift in the
        menu, and a page about <em>your</em> work and nobody else&rsquo;s. It answers the question you would
        otherwise have to go looking for: <strong>what is with me, and when is it due?</strong>
        <br /><br />
        At the top are three counts — <strong>open</strong> (everything currently with you),
        <strong> due soon</strong> and <strong>overdue</strong>. The last two are part of the first, not
        separate piles: a case does not stop being yours the moment it gets late. Underneath is the list
        itself, soonest first, with <strong>the date your verdict is due</strong> beside each name. That date
        is the same one the reminder emails quote, worked out from when the case was assigned to you and the
        time your organisation allows — so the page and the email can never tell you different things.
        <br /><br />
        There is also a short note on your <strong>pace</strong>: how many verdicts you have completed, and how
        long a student waited for them, on average. It is phrased that way on purpose. It is not a score, there
        is no ranking, and nobody is being compared with anybody — it is simply the student&rsquo;s side of the
        clock, which is the part worth knowing.
        <br /><br />
        <strong>You will not see money anywhere on this page</strong>, and you will not see the programme&rsquo;s
        overall figures. Those belong to the people who run the gift. What you see is your own cases, and
        nothing else. An <strong>intake year</strong> picker at the top narrows them to one round, if you
        want it.
        <br /><br />
        <strong>There is no AI prediction card on your Overview.</strong> It scores the AI, not you, and you
        see neither the AI prediction block nor the card. Your Pass or Fail tap records the student&rsquo;s fact; it never
        marks you.
        <br /><br />
        <em>Your organisation may have given you more than this role&rsquo;s usual set</em> &mdash; for
        example the Spending page. If it has, the parts of the Guide that describe it appear in the
        sidebar under the role they come from.</>
      ),
    },
    {
      anchor: 'reviewer-profile',
      title: 'Set up your profile',
      body: (
        <>Open your <strong>Profile</strong> and set your <strong>language fluency</strong> (English, Bahasa
        Melayu, Tamil) — we use it to assign you students you can speak with comfortably. While you&rsquo;re there,
        decide whether to <strong>share your phone number</strong> with your students (on by default; untick to opt
        out). It takes a minute and only needs doing once.</>
      ),
    },
    {
      anchor: 'reviewer-your-applicants',
      perm: 'review',
      title: 'Your applicants',
      body: (
        <>On <strong>Applications</strong> you&rsquo;ll see <strong>only the applicants assigned to you</strong>
        — not everyone&rsquo;s. Each row shows the name, source, qualification, merit score and status. The
        merit score is <strong>out of 100 for every student</strong>: an SPM student&rsquo;s comes from her SPM
        grades and co-curriculum, an STPM student&rsquo;s is her overall CGPA ÷ 4 × 100 (a CGPA of 3.70 shows as
        92.5) — and so is a Matriculation, Asasi or Diploma student&rsquo;s — so sorting by merit puts them all in one order. A dash means there are no results to score yet —
        it is not a zero, and it always sorts last. Click a
        name to open the review screen — everything is on that one page. For an STPM student, the Academic
        card also lists the <strong>SPM prerequisite grades</strong> she entered with her STPM results, when
        she has entered them. A small <strong>tick</strong> beside any value means a document she uploaded
        backs it. Her STPM grades carry <strong>one</strong> tick after the subjects when every grade matches
        her uploaded STPM results, as SPM grades do, and her CGPA a tick when it matches; her SPM prerequisite
        grades carry the tick when her SPM slip matches them. A small <strong>&ne;</strong> marker (hover for
        the document&rsquo;s figure) sits beside any grade or the CGPA that differs &mdash; the marker is always
        amber, so read how serious it is on the Academic card itself: there a difference of only + or &minus; on a
        slip the system read by AI is amber, to be checked by eye, and any other difference is red; a grade the
        read could not reach is named on the card with no tick; the CGPA says <strong>not calculated</strong> when she entered fewer than Pengajian Am
        + three grades &mdash; she is then asked to add the rest (and, where her co-curriculum score could not be
        worked out cleanly, to confirm it); both requests close by themselves when they save their STPM results page.
        For an STPM, Matriculation, Asasi or Diploma student, the Academic card&rsquo;s <strong>Pre-U
        institution</strong> slot, beside the merit score, shows where the student says they completed their pre-U
        (the form asks them). It has no tick yet; a later step will check it against their results slip. An older
        STPM case with nothing there shows the Form 6 school they gave earlier. A student bound for a degree with STPM, Matriculation, Asasi or Diploma
        results uploads those results instead of an SPM slip; the Documents drawer names them by kind
        (for example <strong>STPM results</strong>); STPM results are checked for genuineness like an SPM slip, and a screenshot of
        the online results-checker page is flagged as not the real slip. Matriculation and polytechnic transcripts are checked
        too, and only the final transcript counts: a semester result slip, a polytechnic student-portal screenshot or a
        transcript showing the programme still in progress reads as not yet on file (Academic at most Probable, the final
        transcript asked for); a transcript whose status line cannot be read stays not checked; and a Matriculation offer
        letter is flagged as not a results document. The facts line under her name shows icons: NRIC, <strong>place of
        birth</strong> (a map-pin icon, then the state her IC says she was born in), partner, Submitted, Applied and
        Assigned reviewer. Hover or tap an icon to read its name. On a phone the partner tag sits beside the status
        tag, under her name.</>
      ),
      img: '/reviewer-guide/step1-list.png',
      alt: 'The Applications list showing your assigned applicants',
    },
    {
      anchor: 'reviewer-scholars',
      perm: 'review',
      title: 'Your scholars',
      body: (
        <>Once a student you reviewed is <strong>funded</strong> &mdash; her award accepted and her eWallet live
        &mdash; she moves to <strong>Scholars</strong>, which your organisation&rsquo;s admins look after: they
        accept or query her semester results, write her letters and keep her activity log. Your work stays in
        <strong> Applications</strong>, where her case remains, and Scholars is not in your menu. If your
        organisation also gives you the <em>View scholars</em> permission, the admin guide&rsquo;s Scholars section
        describes what you can then do.</>
      ),
    },
    {
      anchor: 'reviewer-working-a-case',
      perm: 'review',
      title: 'Working a case',
      body: (
        <>Your review is the <strong>four checks</strong> (see Basics). Green tiles move past quickly; your real
        work is the amber and red ones. You have three tools, in order of effort: <strong>read the document
        yourself</strong>; <strong>raise a query or request a document</strong> (the student replies by email); or
        <strong> ask in the interview</strong>. Don&rsquo;t pass weak evidence through — it&rsquo;s fairer to ask
        for a clean upload. On a document, a grey <strong>Not read</strong> row means the page gave nothing usable
        there, so nothing was compared; a disagreement between a parent&rsquo;s IC and an income document shows red on
        the income document, and <strong>Wrong card</strong> on an IC means the card itself does not fit the birth
        certificate (see the FAQ).</>
      ),
      img: '/reviewer-guide/step2-overview.png',
      alt: 'The applicant review screen and details',
    },
    {
      anchor: 'reviewer-father-name-out-of-place',
      perm: 'review',
      title: 'A card in the father’s slot may be a sibling’s',
      body: (
        <>A student&rsquo;s name carries their father&rsquo;s name after <strong>A/L, A/P, S/O, D/O, BIN or
        BINTI</strong>. On the father&rsquo;s own MyKad that name is <em>his own name</em>, before his A/L or BIN.
        On a brother&rsquo;s or sister&rsquo;s card it sits <em>after</em> their A/L or BIN. If the card in the
        father&rsquo;s slot has his name in the sibling&rsquo;s place (for example ALI BIN AHMAD, when the student&rsquo;s
        father is AHMAD), you will see a note that the card may be a brother&rsquo;s or sister&rsquo;s. The same
        note appears the other way round: when a brother&rsquo;s or sister&rsquo;s slot holds a card shaped like the
        father&rsquo;s (the father&rsquo;s name before the A/L or BIN, not after it).
        <br /><br />
        The link stays <strong>pending</strong>: it does not say &ldquo;relationship confirmed&rdquo;, and
        the band does not go green on this card alone. The student sees nothing new and gets no ticket. Open the
        card and decide <strong>by eye</strong> whose card it is. If a birth certificate is on file, it names the
        father, so you can compare the names. A birth certificate <strong>does not clear this note</strong>: the
        link stays pending, and the decision is yours. If the card belongs to the person in that slot, carry on.
        If it does not, ask for the right card in the usual way.
        <br /><br />
        A child named BINTI ABDULLAH whose father is &ldquo;NAME BIN ABDULLAH&rdquo; can raise the same note.
        Compare the names by eye and decide.</>
      ),
    },
    {
      anchor: 'reviewer-notes-from-admin',
      perm: 'review',
      title: 'Notes with your org admin',
      body: (
        <>Your organisation admin may write down what they would like you to explore with a student, and you can
        answer them. The conversation sits on the student&rsquo;s page in <strong>Org admin and reviewer
        notes</strong>, directly under <strong>Reviewer assigned</strong>, oldest first. Each note shows who wrote
        it, their side (<em>Org admin</em>, or <em>Reviewer (you)</em> for yours, tinted) and the date. Type in
        <strong> Reply</strong> (up to 2,000 characters) and press <strong>Send reply</strong>. When your org admin writes, you get an email (it never
        contains the note) and a <strong>New note</strong> mark by the student&rsquo;s name in your list, plus a
        line in the bell; both clear when you open the student&rsquo;s page. A note written before the student
        was assigned to you shows as a New note once they are (the assignment email is the only email). Once
        you record your recommendation
        the notes close and stay on the file, read-only. QC can read them; the student and sponsors never see
        them, and they are never used in the AI-written profile or summary.</>
      ),
    },
    {
      anchor: 'reviewer-new-document',
      perm: 'review',
      title: 'New documents and answers from the student',
      body: (
        <>When a student answers something you asked for (an upload, a typed answer, a confirmation or &ldquo;I
        don&rsquo;t have this&rdquo;) on a case you hold, a <strong>New document</strong> mark shows by the
        student&rsquo;s name in your list, and the bell says how many students have something new. The mark clears
        when you open the case. A case drops off the list of new documents once it reaches <strong>Awaiting
        QC</strong> and stays off at every later stage; it comes back if the case is moved back before QC. At 08:00 each day you get one email, only on days with something new; it lists case numbers
        and counts and nothing else. Each file in <strong>Documents</strong> shows when it was uploaded and when
        it was read (&ldquo;not read yet&rdquo; if it has not been). In <strong>Outstanding</strong>, each item
        shows when it was asked and, once the student has answered, when they uploaded or answered. All times are
        Malaysia time.</>
      ),
    },
    {
      anchor: 'reviewer-allow-more',
      perm: 'review',
      title: 'Allow more uploads',
      body: (
        <>A student can send each document only a set number of times. When a student reaches that limit on a case
        assigned to you, the document&rsquo;s row in <strong>Documents</strong> reads <em>Upload limit
        reached.</em> followed by an <strong>Allow more uploads</strong> link. Choose how many more (up to 4 at a
        time, and 8 in all for that document, shared with anyone else who allows more), give a short reason and
        confirm. The row then says how many uploads are open again and lists who allowed them and when. The link
        shows only where a grant would work: never on a case that is rejected, closed, withdrawn or expired (unless
        its decision has been reopened), and from <strong> Awaiting QC</strong> on only for a document the student
        can still send at that stage (for example, higher results while the interview is being checked). When all 8 are used, the row says no extra uploads are left. If the
        case is moved to another reviewer, the link moves with it.</>
      ),
    },
    {
      anchor: 'reviewer-profile-card',
      perm: 'review',
      title: 'The student profile',
      body: (
        <>The <strong>Student profile (draft)</strong> is a short summary written automatically from the
        student&rsquo;s own application — a helpful starting point, not the final word. It updates as the student
        answers questions, and is rewritten into the final version when you save your verdict. You can expand
        <em> the student&rsquo;s own words</em> underneath.</>
      ),
      img: '/reviewer-guide/step5-profile.png',
      alt: 'The Student profile (draft) card',
    },
    {
      anchor: 'reviewer-queries',
      perm: 'review',
      title: 'Asking the student something',
      body: (
        <>If something&rsquo;s unclear, don&rsquo;t guess. <strong>Raise a query</strong> or <strong>request a
        document</strong> — the student gets an email and replies, and their answer appears in the
        <strong> Outstanding</strong> box. Best done before the interview so your conversation is focused.
        Results are asked for <strong>by name</strong>: under <strong>Results slip</strong> choose the SPM slip, or
        STPM, Matriculation, Asasi or Diploma results; her upload lands in that card and closes the request only
        when it is that kind of results. The system never asks for an SPM slip by itself. It does ask for
        the STPM, Matriculation, Asasi or Diploma results of a degree-bound student who submitted before those
        could be uploaded and has none on file; her upload closes that request. When she has no offer letter on file and her confirmation
        letter is older than your organisation&rsquo;s window (6 months unless changed) and her course should
        already have started, it asks her for a recent confirmation letter. The recent-letter request never fails a check and never
        changes the verdict; like other Important requests, it holds the case back from a reviewer until she answers or her answer window ends. If the household numbers change
        after the student confirmed her household size, her answer stays in the box with a grey note and no tick.
        A water or electricity bill is asked for only as an <strong>optional</strong> extra, worded &ldquo;only if you
        have one&rdquo;; the student may decline it, so a bill left open or declined in <strong>Outstanding</strong> is
        never a gap in itself. Because it is optional, an open bill ask never holds the case back from a reviewer; a bill you ask for by hand does, until she answers or her answer window ends. An EPF statement is asked only for an earner with a payslip on file, never for a parent with no income (a case submitted before the change still asks a retired or unable parent who has one).
        Any other document request can be declined too: the student taps <strong>I don&rsquo;t have this</strong> and
        picks a reason (with a note for &ldquo;Other&rdquo;). The request closes and is not asked again;
        <strong> Outstanding</strong> and the fact card show <strong>Student declined</strong> with her reason and note.
        A decline changes nothing else: a missing payslip is still missing on the verdict, so judge the reason yourself.
        Every ask is <strong>Important</strong> (worded firmly, shown first) or <strong>Useful</strong> (an EPF
        statement, a newer payslip, a school-leaving certificate or a bill: worded &ldquo;only if you have one&rdquo;,
        shown after, left out of her progress bar). In <strong>Outstanding</strong> a Useful ask carries a small
        <strong> Useful</strong> tag and can be declined like any other; the tier changes wording and order, and a Useful ask
        never holds the case (anything you ask for by hand does).
        <br /><br />
        <strong>Who works in the household</strong> is now read from the student&rsquo;s <strong>Your story</strong> family
        list; there are no &ldquo;who earns&rdquo; tick boxes. A member listed as <strong>Retired, gets a pension</strong>,
        <strong> Unable to work, gets an allowance</strong> or <strong>Unemployed, job ended in the last 12 months</strong>
        is an earner with a card. For <strong>Unemployed, job ended in the last 12 months</strong>, a payslip up to 12
        months old (or the PERKESO payment statement) is accepted and counted, even though the document chip may still
        show amber for a slip older than 3 months; an older payslip counts for nothing, and the paper is asked for as
        missing. The lines <strong>Retired, no pension</strong>,
        <strong> Unable to work, no allowance</strong> and <strong>Unemployed for more than 12 months, no income</strong>
        (like homemaker) get no card. On new applications the pension or benefit question is no longer asked for
        <strong> Retired, no pension</strong> or <strong>Unable to work, no allowance</strong>; an application submitted
        before the change keeps it. A case submitted before this change keeps its stored ticks. A case first
        submitted before the change shows the old job words on the officer screens. After a reopen, the earner list is the one saved at the
        first decision. An older case decided before the family list went live, when reopened, follows the new rule:
        its earner list is worked out from Your story and saved at its next decision. For the first week after go-live,
        a family ask on an older case (submitted before the family list went live) shows in the Action Centre only;
        it sends no email of its own. After that week, a student whose family ask is still open gets one catch-up
        email, and every new ask sends its own email as usual. Papers of a person who is not on
        the family list show as <strong>Archived (not on the family list)</strong> and do not count.</>
      ),
      img: '/reviewer-guide/step6-outstanding.png',
      alt: 'The Outstanding box and the raise-a-query controls',
    },
    {
      anchor: 'reviewer-scheduling',
      perm: 'review',
      title: 'Scheduling the interview',
      body: (
        <>On the applicant&rsquo;s page, use <strong>Interview scheduling</strong> to <strong>propose three
        times</strong> that suit you. The student picks one, and HalaTuju automatically creates a
        <strong> Google Meet</strong> link and sends both of you a confirmation, plus reminders the day before and
        an hour before. If the student reschedules or cancels, you&rsquo;ll see the change — just propose fresh
        times if needed. It&rsquo;s a short video call (about 30&ndash;45 minutes); parents are welcome to join.</>
      ),
      img: '/reviewer-guide/scheduling-1-propose.png',
      alt: 'The Interview scheduling card where you propose three times',
    },
    {
      anchor: 'reviewer-scheduling-proposed',
      perm: 'review',
      title: 'After you propose times',
      body: (
        <>Once you send your times, the card shows them as <strong>proposed</strong> while you wait for the
        student to choose. Nothing more is needed from you until they pick one.</>
      ),
      img: '/reviewer-guide/scheduling-2-proposed.png',
      alt: 'The Interview scheduling card showing the proposed times',
    },
    {
      anchor: 'reviewer-scheduling-booked',
      perm: 'review',
      title: 'When the student has booked',
      body: (
        <>When the student picks a time the card shows it as <strong>booked</strong>, with the Google Meet
        link. Both of you receive the confirmation and the reminders automatically.</>
      ),
      img: '/reviewer-guide/scheduling-3-booked.png',
      alt: 'The Interview scheduling card showing the booked time and Meet link',
    },
    {
      anchor: 'reviewer-interview-stage',
      perm: 'review',
      title: 'The interview stage',
      body: (
        <>When you&rsquo;re ready to talk to the student, the <strong>Interview Stage</strong> gathers your agenda
        in one place: the pre-interview flags, any <strong>carried-over queries</strong> the student didn&rsquo;t
        answer, the points the verdict marks <strong>&ldquo;confirm at interview&rdquo;</strong>, and a standing
        <strong> Motivation &amp; grit</strong> section. Tap <strong>Suggest interview questions</strong> (or
        <strong> Generate more</strong>) and ask your own. <strong>Every point needs an answer</strong> before you
        can submit: tap <strong>Resolved</strong>, jot <strong>one line</strong> on what you found (a short note
        such as &ldquo;See conclusion&rdquo; is fine), or <strong>Delete</strong> a point that does not apply —
        then <strong>Submit interview findings</strong>. Recommend and Decline stay greyed out until every point
        is answered; press either one and a <strong>Still to do</strong> list shows exactly what is missing, and
        each item takes you to the place to fix it. If a point mentions income above the line,
        that&rsquo;s for your judgement — explore the family&rsquo;s real situation, don&rsquo;t quote a figure.</>
      ),
      img: '/reviewer-guide/step7-interview.png',
      alt: 'The Interview Stage with suggested questions',
    },
    {
      anchor: 'reviewer-decision',
      perm: 'review',
      title: 'Your decision',
      body: (
        <>In the <strong>Reviewer Assessment</strong> box you tap <strong>Pass</strong> or
        <strong> Fail</strong> for each fact. You are assessing the student: mark <strong>Pass</strong> if this fact
        is true for them, and <strong>Fail</strong> if it is not true or not proven. It is separate from your
        recommendation.
          <span className="mt-2 block">Each fact is a statement you are asked to prove:</span>
          <span className="mt-1 block"><strong>Identity</strong> — the student is who they say they are.</span>
          <span className="block"><strong>Results</strong> — the results are real.</span>
          <span className="block"><strong>Pathway</strong> — a real offer for a course this programme funds: a public
          IPTA or ILKA, the right start year, not already funded, not abroad.</span>
          <span className="block"><strong>Income</strong> — the family is within the gift&rsquo;s own income cut-off: household
          income at most the gift&rsquo;s limit, or (above that) income per person at most its per-person limit.</span>
          <span className="mt-2 block">Every Fail asks <strong>Why?</strong> The reason is about the student, never
          about the AI. Tap one: <em>Proof is missing/unclear</em>, <em>Document looks false/altered</em>,
          <em> Document(s) show something different</em>, <em>Interview revealed something different</em>,
          or <em>Other</em>. <em>Other</em> is already chosen, so a Fail never stops you saving.</span>
          <span className="mt-2 block">If you choose <strong>Recommend</strong> while a fact is on
        Fail, a warning asks if you really want to accept; it does not stop you. <strong>Recommend needs the
        reporting date</strong>: when the reporting-date box shows and no date is saved, the <strong>Still to
        do</strong> list says <em>Record the reporting date</em> and Recommend stays greyed. Decline needs no date:
        once you choose Decline the line leaves the list, and a press on Recommend shows it again.
        QC sees a Fail on a green fact, or a Fail you still recommended, again under <strong>Facts in doubt</strong>
        and may give their own Pass or Fail on each (it is optional).
        QC cannot accept a recommendation while a fact is still red or shows <em>Rule not met</em>, unless QC
        records a reason for going ahead.</span>
          <span className="mt-2 block">In the <strong>Decision</strong>
        card you then set a <strong>recommended assistance amount</strong>, write a short
        <strong> conclusion</strong>, select <strong>Recommend</strong> or <strong>Decline</strong>, and click
        <strong> Save verdict &amp; generate final profile</strong>. You can Pass all four facts and still Decline
        (for example, income is verified but sits above the gift&rsquo;s income cut-off, or the Pathway card is red with
        &ldquo;Fully funded or overseas programme&rdquo;: the American Degree Program under MARA, or a preparation
        programme for study abroad run by MARA, JPA or another sponsor, or &ldquo;Course started in &hellip;&rdquo;:
        a start year the gift does not accept, or &ldquo;Offer from a private college or university (IPTS)&rdquo;:
        HalaTuju supports public courses only, so a private college, university or private wing such as UTM
        SPACE breaks the rule for every gift).</span>
          <span className="mt-2 block rounded-lg border border-caution-200 bg-caution-50 p-3"><strong>Save is a
          one-way step from your side.</strong> It records the decision and sends the case on for QC; only a
          someone with <em>Manage applications</em> can reopen it afterwards. Check the facts before you save.</span>
          <span className="mt-2 block">A <strong>Recommend</strong> goes on to QC only if the application is
        complete enough. Once the student has submitted and the case is with you for interview, that means three
        things the student can still fix in the Action Centre: the <strong>documents</strong>, the
        <strong> consent form</strong> and the <strong>guardian&rsquo;s documents</strong>. The interest quiz, the
        story, the address, the family details and the funding answers are not checked again at this stage.
        Before the interview stage, everything is still checked in full. If
        something is missing, the verdict is saved and a line names what is missing; the case stays with you
        until it is fixed.</span></>
      ),
      img: '/reviewer-guide/step8-decision.png',
      alt: 'The Decision card with the four facts, amount slider and buttons',
      float: true,
    },
    {
      anchor: 'reviewer-pause',
      title: 'Taking a break',
      body: (
        <>Life happens, and this is unpaid work. On <strong>My profile</strong> there is a
        <strong> Taking part</strong> card: tick <strong>Pause new cases</strong> and nobody new will be assigned
        to you. Untick it whenever you&rsquo;re ready and you go straight back into the rota — there is no
        application, and nobody has to approve it.
          <span className="mt-2 block rounded-lg border border-info-200 bg-info-50 p-3">Pausing is <strong>not
          </strong> leaving. You keep your account, you can still sign in, and <strong>any interview already
          yours stays yours</strong> — please do finish those, or tell the programme lead if you can&rsquo;t.
          If you have gone quiet, your organisation admin can pause you on your behalf; the same switch brings
          you back.</span></>
      ),
    },
  ],
}
