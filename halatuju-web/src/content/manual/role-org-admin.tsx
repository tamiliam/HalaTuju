import type { ManualChapter } from './types'

/** Org admin chapter — running the programme. Every power traces to role-matrix.md. */
export const roleOrgAdmin: ManualChapter = {
  slug: 'role-org-admin',
  title: 'Organisation admin',
  group: 'role',
  role: 'org_admin',
  blurb: 'Run your programme: your team, your cases, your sponsors and your money.',
  sections: [
    {
      anchor: 'org-admin-overview',
      title: 'Running your programme',
      body: (
        <>As the <strong>organisation admin</strong> you run your programme end-to-end within your own
        organisation. You see every application, you manage your team, you can act on and QC cases, and you vet
        sponsors. Everything you do is scoped to <strong>your organisation only</strong> — you never see or touch
        another organisation&rsquo;s data.</>
      ),
    },
    {
      anchor: 'org-admin-scholars',
      title: 'Scholars',
      body: (
        <><strong>Scholars</strong>, directly under Applications in a gift&rsquo;s menu, is every funded
        student from award acceptance to closure. Each has a <strong>file</strong>: her latest result, what has
        been paid and what remains, the contract, and an <strong>Activity</strong> log that records holds,
        payments, results and closures by itself, and the notes, calls and meetings your team adds. The file&rsquo;s
        header is where you change her <strong>maintenance status</strong> (on track, probation, on hold, ready to
        close) and <strong>close the file</strong> with a reason; the review screen keeps a summary and a link
        here. Placing or lifting a <strong>hold</strong> stops or restarts payments, so it needs payment-run
        rights. A student whose award still holds the sponsor&rsquo;s offer cannot be closed here &mdash; the file
        says so; ask the platform owner. Funded students see their own <strong>My Bursary</strong> page: what they
        have received of their award, their spending since their award began as totals by category (their sponsor sees
        only those totals &mdash; never the shops or what was bought), and their signed contract. The file&rsquo;s
        Money tab shows spending for <strong>this term</strong>, so the two Spent figures differ on purpose.
        <p className="mt-2">The file&rsquo;s <strong>Results</strong> tab lists every result she sends, with her
        slip. <strong>Accept</strong> it, or <strong>Query</strong> it with a note she will see. Only an accepted
        result counts &mdash; for her standing (performing, underperforming or failing, against the minimum and
        failing CGPA you set under <strong>Organisation &rarr; Settings &rarr; Configuration</strong>) and for
        anything a sponsor sees. A student must upload her slip <strong>here, at the portal</strong>: a result
        without one cannot be sent or accepted, slips sent by email are not accepted, and staff cannot attach
        one for her &mdash; query her to upload it.</p>
        <p className="mt-2">Each student&rsquo;s results are <strong>due</strong> on a schedule counted from the day she
        was funded (two terms a year by default, due 45 days after a term ends &mdash; all set under Configuration).
        A result past its due date and the grace shows as <strong>Not submitted</strong>, and the list&rsquo;s
        <strong> Results overdue</strong> filter finds those students.</p>
        <p className="mt-2"><strong>Organisation &rarr; Settings &rarr; Student communications</strong> lists every
        email a student receives from us, from applying to the end of her bursary, under headings: her account,
        applying, interview, award and contract, results, and closure. Each row says when it is sent and when it
        was last sent, and shows a chip for each language it goes out in. Some you may <strong>switch off</strong>
        &mdash; the courtesy notices and reminders &mdash; and switching one off really stops it. The rest carry a
        padlock and say why they always go: a sign-in code, a decision, an offer, an interview link, or a step her
        application waits on. The three results emails (due soon, overdue, and your query) are your own wording:
        <strong> Edit wording</strong> opens a tab for each of English, Malay and Tamil, and &ldquo;Use the
        default&rdquo; brings back ours. For the others, <strong>Show wording</strong> shows what she receives.</p>
        <p className="mt-2">The file&rsquo;s <strong>Letters</strong> tab holds the formal letters you send her:
        general, discipline, close-out &mdash; and suspension and termination, which only a super admin or an
        organisation admin may issue. <strong>Issue a letter</strong> shows a draft of the letter (a PDF in English
        or Malay) and of the email she gets in her own language; for a discipline or termination letter you type
        her full name to issue it. A letter is a document only: it never changes her status or her payments
        &mdash; after a termination letter the tab offers to take you to the file&rsquo;s <strong>Close</strong>
        control. A letter is never edited or deleted; an organisation admin can <strong>Withdraw</strong> it, with
        a reason. Each row says whether the email went (<strong>Resend email</strong> if it did not) and whether
        she has acknowledged it by the reply date &mdash; she presses &ldquo;I have read this letter&rdquo; on My
        Bursary, which does not mean she agrees. The letters&rsquo; wording is yours, under <strong>Student
        communications &rarr; Letters</strong>; the reply time is under <strong>Configuration</strong>.</p>
        <p className="mt-2">The file&rsquo;s <strong>Money</strong> tab shows her award, what has been paid and what
        remains &mdash; the same figures as the Payments page &mdash; with her last three payments and, for anyone
        who may open Spending, what she has spent this term by category. The <strong>Contract</strong> tab shows a
        contract signed on the platform: the date it took effect, who signed it, and the signed PDF. Anything else
        reads &ldquo;No contract on file&rdquo;.</p>
        <p className="mt-2">The file&rsquo;s <strong>Mentoring</strong> tab is where you give a student a
        mentor from <strong>Team &rarr; Mentors</strong> &mdash; one at a time. <strong>Change
        mentor</strong> ends the current one (with a reason only staff see; it stays in the history) and starts the
        new one; <strong>End mentoring</strong> ends it. You invite a mentor from <strong>Invitations &rarr;
        Mentor</strong>, like a source; Team &rarr; Mentors lists the mentors who have signed in, and the wording
        of their invitation &mdash; the only email a mentor receives &mdash; is under <strong>Team &rarr;
        Emails</strong> (the same letter as on Invitations &rarr; Emails).
        A mentor who is invited but has not signed in yet can be assigned; a deactivated one cannot, and nobody can be mentor to their own application. Leave
        <strong> Email the student</strong> on and the student is sent &ldquo;You have a mentor&rdquo; with the
        mentor&rsquo;s name and contact (the phone only if the mentor shares it) &mdash; the system never emails
        the mentor. <strong>Log a meeting</strong> records the date, how you met and notes; notes and next steps
        are for staff only. On My Bursary the student sees the mentor, the Email button (and Call, if the phone is
        shared) and the meetings as dates. Deactivating a mentor, or closing the file, ends the mentoring. The
        Scholars list has a <strong>Mentor</strong> column and two filters, <strong>No mentor</strong> and
        <strong> Asked for help</strong> (the student asked for help with university or scholarship applications,
        or was flagged for mentoring). &ldquo;You have a mentor&rdquo; is under <strong>Student communications
        &rarr; Mentoring</strong>, where you can switch it off or change its wording. Mentors and meetings never
        reach sponsors or partners.</p>
        <p className="mt-2"><strong>For mentors:</strong> a mentor signs in to <strong>Scholars</strong>, their
        current students only, and logs their own meetings on each scholar&rsquo;s file. On the Mentoring tab you read their notes, and
        the meeting says &ldquo;logged by &hellip; (mentor)&rdquo;. If the mentor says they are worried, the
        scholar shows <strong>Mentor concerned</strong> on the tab and on the Scholars list, which has a filter of
        that name. <strong>Mark as handled</strong> clears it, and a new concern raises it again. Nobody is
        emailed when a mentor logs a meeting.</p>
        <p className="mt-2"><strong>Staff who also mentor:</strong> on Team &rarr; Mentors, <strong>Add
        Mentor</strong> lists your organisation admins, admins and reviewers who are not
        mentors yet. They keep their role and every page; their own scholars show on Scholars, and they gain a
        Mentoring card on their profile; no email is sent, so tell them yourself. Their row&rsquo;s &ldquo;Also in&rdquo;
        names their other tables. <strong>Stop mentoring</strong> ends their mentoring and leaves their staff sign-in
        alone; <strong>Mentor again</strong> (under Inactive) brings it back, with no students. Revoking them,
        or cancelling their invitation also ends it, and restoring them does not bring
        it back. Once they have mentored anybody they can be revoked, never deleted.</p></>
      ),
    },
    {
      anchor: 'org-admin-team',
      title: 'Your team',
      body: (
        <>Open <strong>Invitations</strong> from the menu to bring new people in. You invite an
        <strong> Admin</strong>, a <strong>Reviewer</strong>, a <strong>Mentor</strong>, a <strong>Source</strong> or
        a <strong>Sponsor</strong>. Someone newly invited as an Admin starts with <em>Applications</em> and <em>View
        scholars</em> (reading every scholar&rsquo;s file); you switch on <em>Manage scholar files</em> and more
        admin permissions on Team once they have joined. There is no separate
        &ldquo;Finance&rdquo; or &ldquo;QC&rdquo; role: a person who approves money is an Admin with
        <em> Approve payment runs</em>, and a QC person is a Reviewer with <em>Quality check</em>.
          <span className="mt-2 block"><strong>Team</strong> has a table for each hat &mdash;
          <strong> Admins</strong>, <strong>Reviewers</strong> and <strong>Mentors</strong> &mdash; and one person can
          sit in more than one. &ldquo;Also in&rdquo; names the person&rsquo;s other tables; their permissions are
          on their own page (click the name).</span>
          <span className="mt-2 block">Someone who has been invited but has not signed in yet is not on Team at
          all: they wait on <strong>Invitations</strong> until they sign in, and only then appear on Team. They
          cannot be given a case until they have joined.</span>
          <span className="mt-2 block"><strong>Add Admin</strong> and <strong>Add Reviewer</strong> (top right of
          the table) add somebody who is <em>already</em> in your team: added to Admins they get <em>See all
          students</em>, added to Reviewers they get <em>Review assigned students</em>. Nothing they had is taken
          away, their sign-in is not touched and no email is sent. You can add yourself to Reviewers to be
          assigned cases; you will never quality-check a case you reviewed.</span>
          <span className="mt-2 block"><strong>Remove from Admins</strong> or <strong>Remove from
          Reviewers</strong> takes away only that table&rsquo;s permissions, and asks first. It is not offered on
          somebody&rsquo;s only table (revoke them instead), while they still have cases assigned (hand the cases
          on first), or to take you out of Admins. Somebody removed from Reviewers who is still in Admins stays an
          Admin and will open the admin work pages (Announcements, Surveys, Sources and the like); the question
          says so. Somebody who also mentors can leave their last staff table and stay on as a mentor only
          (they keep their sign-in and their scholars, and see only their Profile and, on Scholars, the files of
          the scholars they mentor now) &mdash; if
          they have signed in and hold no cases; otherwise revoke them or stop their mentoring instead.</span>
          <span className="mt-2 block"><strong>Team &rarr; Mentors</strong> lists the mentors who have signed in
          and the staff who also mentor, with their scholars now, meetings in the last 90 days, the last meeting
          and any open concerns. <strong>Add Mentor</strong> makes somebody already in your team a mentor too (no
          email). New mentors are invited on <strong>Invitations &rarr; Mentor</strong>. Click a mentor&rsquo;s name
          for their page: their scholars now and before, meetings, the average gap between meetings (per scholar),
          concerns raised and still open, and each scholar&rsquo;s standing &mdash; never the meeting notes, which
          stay on each scholar&rsquo;s file.</span>
          <span className="mt-2 block"><strong>Team &rarr; Emails</strong> has three sections. <strong>Admin
          emails</strong> lists what your admins are sent today &mdash; the payment run approval and check,
          the payment instruction to Vircle, questions and quotes on your requests, a badly overdue verdict,
          agreements waiting for countersignature and fully signed, invoices and receipts &mdash; with when each is
          sent and who receives it; their wording cannot be edited yet. <strong>Reviewer emails</strong> are the
          five you can edit and switch off (with Team <em>View and change</em>), with the six we maintain. <strong>Mentor emails</strong> is the
          mentor&rsquo;s invitation, the same letter Invitations &rarr; Emails edits. <strong>Team &rarr;
          Terms</strong> has the same three sections, each marked Soon: nobody signs terms on Team yet.</span>
          <span className="mt-2 block">On Team you can <strong>Revoke</strong> (and later restore) access &mdash; it asks
          you first. To <strong>Resend</strong> a sign-in invite, use the Invitations table. One safeguard: you
          can&rsquo;t revoke the <strong>last</strong> organisation admin &mdash; the Revoke option simply isn&rsquo;t
          offered on the sole admin, so your organisation is never left without one. An invited admin counts
          only once they have signed in.</span>
          <span className="mt-2 block"><strong>Delete</strong> sits next to Revoke on every Team table and on
          each person&rsquo;s own page. It works for anybody who has done no work yet: an admin, a reviewer, QC
          or a mentor. You type their email address to confirm, and it removes their sign-in and their
          invitation history. Anybody with work on record is revoked instead: their Delete is greyed, and
          pointing at it or tapping it says what work is recorded. Only a super admin can delete an organisation
          admin. Cancelling an
          invitation on <strong>Invitations</strong> stops its emailed password working, and you can invite the
          same address again afterwards &mdash; they get a fresh password.</span></>
      ),
      img: '/manual/org-admin-team.png',
      alt: 'The Invitations page with invite and revoke controls (placeholder)',
    },
    {
      anchor: 'org-admin-permissions',
      title: 'Changing what someone can do',
      body: (
        <>What somebody can do is their <strong>permissions</strong>, and you can change them. On
        <strong> Team</strong>, click the person&rsquo;s name and open the <strong>Permissions</strong> tab on their
        page (the Team tables themselves show no permissions). The card <strong>What &hellip; can do</strong> has one
        section for each table they sit in &mdash; <strong>Admin permissions</strong> (Applications, Scholars, Spending,
        Prepare, Check and Approve payment runs) if they are in Admins, <strong>Reviewer permissions</strong> (Review
        assigned students and Quality check) if they are in Reviewers, <strong>Mentor permissions</strong> (Mentor assigned
        students, and Super mentor, which is <em>Not active yet</em>) for every mentor. Switch one on or off and the line underneath says what saving would do
        &mdash; for example that giving someone <em>Approve payment runs</em> makes them the approver, so you
        stop approving runs. Nothing changes until you press <strong>Save changes</strong>; <strong>Reset</strong>
        puts the role&rsquo;s usual set back. A person whose set differs from their role shows a
        <strong> Custom</strong> chip on Team, with what was added or taken away.
          <ul className="mt-2 list-disc space-y-1 pl-5">
            <li><strong>Quality check</strong> needs the Admin permission <em>Applications</em>: a checker
            reads every decision. For somebody who is only a Reviewer, it is switched on with Quality check.</li>
            <li>Somebody who still has cases assigned keeps <em>Review assigned students</em> (and an admin
            holding cases keeps <em>Applications</em>) until the cases are handed to someone else.</li>
            <li>Nobody signs a payment run twice: a person may prepare <em>and</em> approve runs, never both on the
            same run &mdash; and nobody checks or approves a run they created.</li>
            <li>Somebody who is only a Reviewer keeps <em>Review assigned students</em> or <em>Quality
            check</em>; to take both away, use <strong>Remove from Reviewers</strong> (or revoke them).</li>
            <li>A mentor who still has current scholars keeps <em>Mentor assigned students</em>: a red box says how many,
            and Save stays off until the scholars are handed to another mentor.</li>
            <li>A revoked person&rsquo;s permissions can&rsquo;t be changed until you restore them.</li>
            <li>You cannot change your own permissions, another organisation admin&rsquo;s, or give anyone
            <em> Manage the team</em> &mdash; that stays with you.</li>
            <li>You can only give a permission you hold yourself. One you do not hold shows a padlock.</li>
            <li>Your own permissions are set the same way, by the platform team. Three stay with your role and are
            never given to anyone: changing your team&rsquo;s permissions, paying the platform bill, and approving
            requests that use paid hours.</li>
            <li>Payments come with your role until payments move to permissions: you start payment runs and
            approve one when nobody else can, but you never prepare one. Your card says so on the Payments row.</li>
            <li>Scholars has four switches. <em>View scholars</em> opens the Scholars page and every
            scholar&rsquo;s file, read only. <em>Manage scholar files</em> changes them: results, activity notes,
            thank-you messages, every letter (suspension and termination included) and updating or closing the file.
            It brings <em>View scholars</em>, which stays on while it is on. The other two ask for and approve an
            award&rsquo;s withdrawal. Team members who could already change scholar files were given
            <em> Manage scholar files</em> on 25 November 2026, so Team shows them as <strong>Custom</strong>, with
            &ldquo;+ Manage scholar files&rdquo;.</li>
          </ul>
          <span className="mt-2 block">The change takes effect on the person&rsquo;s next page. Every change is
          recorded &mdash; who changed what, from what to what, and when &mdash; and the latest changes are listed
          under <strong>Changes</strong>, below the card.</span></>
      ),
    },
    {
      anchor: 'org-admin-assigning',
      title: 'Assigning applicants',
      body: (
        <>On <strong>Applications</strong> you get an <strong>Assigned</strong> column. Once a reviewer
        has the case, the column shows the reviewer&rsquo;s name. For a student at <strong>Awaiting review</strong>
        with nobody yet, it shows <strong>Ready</strong>, with the applicant&rsquo;s language underneath (English,
        Tamil or B. Malaysia), when a reviewer can take the case, or <strong>Not ready yet</strong> with a short
        date (for example Dec 4) when it will be ready. At any other stage with nobody it shows a dash. The column
        is only a read-out: open the applicant&rsquo;s page to assign or reassign a reviewer there, or to reject
        before interview (see below). You can only assign your own organisation&rsquo;s active reviewers, and never to yourself. A case can only change hands
        while a review is live (Awaiting review / Interviewing) — the control is disabled otherwise.
        <span className="mt-2 block">The reviewer filter on Applications (it starts at <strong>Anyone</strong>)
        lists, under <strong>By reviewer</strong>, the reviewers of the gift you chose, then <strong>Past
        reviewers</strong>: people who still hold one of that gift&rsquo;s cases but are no longer its reviewers.
        Use it to find their cases; they are not offered when you assign.</span>
        <span className="mt-2 block">To see who can take more, open <strong>Team</strong> &rarr; Reviewers. Each reviewer shows
        two figures: <strong>Awaiting review</strong> (cases they have not started) and <strong>Interviewing</strong>
        (cases they are working on). A grey 0 under Awaiting review means they can take a new case now, even
        while their interviews are still running.</span></>
      ),
      img: '/manual/org-admin-assign.png',
      alt: 'The Assigned column on Applications (placeholder)',
    },
    {
      anchor: 'org-admin-reviewer-notes',
      title: 'Org admin and reviewer notes',
      body: (
        <>On an applicant&rsquo;s page, under <strong>Reviewer assigned</strong>, <strong>Org admin and reviewer
        notes</strong> is a conversation between you and the assigned reviewer: the points you would like
        explored, and their replies. Type in <strong>Add a note</strong> (up to 2,000 characters; the counter
        shows how many you have used) and press <strong>Add note</strong>. Each note shows who wrote it, their
        side (<em>Org admin</em> or <em>Reviewer</em>, the reviewer&rsquo;s tinted, with <em>(you)</em> on your own)
        and the date, oldest first. When the reviewer replies you get an email (it never contains the note; while
        one is unread, no second one for that student for ten minutes), a <strong>New note</strong> mark by the
        student&rsquo;s name on the
        applications table and a line in the bell; they clear when you open the student&rsquo;s page. Your fellow
        org admins&rsquo; notes do not mark or email you. Notes can be added from Awaiting review until the
        reviewer records a recommendation; after that they
        stay on the file for good, read-only.
        A note written before a reviewer is assigned reaches them as a New note once the case is assigned to
        them. If the case moves to another reviewer, the new one reads the whole conversation. QC can read the notes
        (as can colleagues who may open the file); the student and sponsors never do, and the notes are never
        used in the AI-written profile or summary.</>
      ),
    },
    {
      anchor: 'org-admin-reject-before-interview',
      title: 'Rejecting before interview',
      body: (
        <>Some students&rsquo; documents already show they do not qualify. For a student at
        <strong> Awaiting review</strong> with no reviewer, the applicant&rsquo;s page offers
        <strong> Reject before interview</strong> under <strong>Assign a reviewer</strong>. No interview is held.
        If a reviewer is already on the case, set the reviewer back to <em>Unassigned</em> first. Whoever holds
        the quality control permission can do this (organisation admins and QC hold it); a reviewer never can.
        <span className="mt-2 block">First fill in the <strong>Reviewer Assessment</strong> box above, as a reviewer
        does, for Identity, Academic, Pathway and Income. You are assessing the student: mark <strong>Pass</strong> if
        this fact is true for them, and <strong>Fail</strong> if it is not true or not proven. Every Fail asks <em>Why?</em>, with <em>Other</em> already chosen. Until all four
        are rated, a red line shows in the reject panel and Reject stays greyed. You can change them until someone
        submits: <strong>Yes, reject</strong> here, or a reviewer&rsquo;s recommendation. Taps alone save nothing. They are kept on the case where a reviewer&rsquo;s assessment goes, unless an
        assessment is already recorded there: that one stays as it is. Either way, the four facts and reasons you
        gave are kept with your reject, and <strong>Cancel decline</strong> never removes that record.</span>
        <span className="mt-2 block">Under <strong>Why are you rejecting?</strong>, choose the reason, then add
        <strong> Additional details</strong> (required, up to 2,000 characters). Both are confidential and are not
        shared with the student. Press <strong>Reject student</strong>, check the summary, then press
        <strong> Yes, reject</strong>.</span>
        <span className="mt-2 block">The decision is recorded at once: the case shows <strong>Rejected</strong> with a
        <em> before interview</em> chip, and it never counts against a reviewer. Its page then shows only two cards
        on the right: <em>Rejected before interview</em> (the four facts you rated) and, below it,
        <em> Rejection reason</em>. The student gets the same kind decline email
        as after an interview, but only when the quality control hold ends; until then they still see
        <em> Awaiting review</em>, and <strong>Cancel decline</strong> on the applicant&rsquo;s page puts them
        back at Awaiting review with no reviewer. Once the email has gone, the page says <em>Decline email sent
        on</em> and the date. The Overview counts these students, in total and by main reason.</span></>
      ),
    },
    {
      anchor: 'org-admin-acting',
      title: 'Acting on cases, and QC',
      noConflictBanner: true,
      body: (
        <>You can act on <strong>any</strong> case in your organisation — the three action boxes (outstanding
        checks, interview stage, recommendation) work for you like a reviewer&rsquo;s, and you can QC too. The
        <strong> no-conflict rule</strong> applies to you exactly as it does to a QC: you can never QC a case whose
        verdict you recorded, and never QC a case you reviewed — it must go to someone else. That&rsquo;s
        two-person control, and it protects the integrity of every award.</>
      ),
    },
    {
      anchor: 'org-admin-sponsors',
      title: 'Vetting sponsors',
      body: (
        <>On <strong>Sponsors</strong> you review the organisations and people who want to fund students. You can
        <strong> Approve</strong>, <strong>Reject</strong> or <strong>Suspend</strong> a sponsor account — approval
        lets them into the funding flow; suspend pauses an approved sponsor. (This vetting used to sit with
        reviewers; it now belongs to you.)</>
      ),
      img: '/manual/org-admin-sponsors.png',
      alt: 'The Sponsors vetting list with approve/reject/suspend (placeholder)',
    },
    {
      anchor: 'org-admin-sponsor-record',
      title: 'A sponsor’s record and their wallet',
      body: (
        <>Click a sponsor&rsquo;s name to open their whole record: what they have <strong>given</strong>, what is
        already <strong>committed</strong> to students, what is still <strong>available</strong> — one set of
        figures per gift, because a wallet belongs to a gift and the money is not interchangeable between them.
        Below that sit the credits behind those figures, the students they are funding (by the anonymous code the
        sponsor sees, so you and they mean the same person), and the people they have invited.
        <br /><br />
        <strong>Wallet credits are the money coming in.</strong> A sponsor transfers to us off the platform, and a
        <strong> general admin</strong> records it against the gift with the bank transfer reference and signs as
        recorder. <strong>You countersign</strong> — and only then is that money spendable on a student. Every
        signature must be a different person and each typed name must match that account&rsquo;s name exactly. If
        an admin holds the <strong>Check payment runs</strong> switch there is a middle step, and until they have checked
        it you will see &ldquo;waiting for the finance check&rdquo; instead of a countersign button. (Credits
        keep this chain; payment runs changed in October 2026 &mdash; see Payment runs.)
        <br /><br />
        You cannot record a credit yourself, deliberately: the person who opens a chain cannot also close it. An
        unconfirmed credit can be <strong>voided</strong> if it was mis-keyed; a confirmed one never can, and is
        corrected by a balancing entry instead.</>
      ),
    },
    {
      anchor: 'org-admin-sponsor-emails',
      title: 'What sponsors hear from us',
      body: (
        <>Open <strong>Sponsors</strong> and switch to the <strong>Emails</strong> badge. Nine
        emails sit there — a welcome when someone registers, the outcome of your vetting decision
        either way, a confirmation when a gift is recorded, the alerts about students waiting, and
        the invitation a sponsor sends to a friend. Each one has its own switch and its own
        wording, and you can edit both.
        <br /><br />
        This exists because until now a sponsor was <em>approved and never told</em>. The decision
        flipped a field on our side and nothing reached them.
        <br /><br />
        <strong>Two things have to be true before anything sends:</strong> the feature must be
        turned on for the whole programme, and that particular email must be switched on. Until
        the first is done the panel says so plainly at the top — your switches still save, but
        nothing goes out. Three of the nine are <em>already</em> reaching sponsors through the
        older system; those are marked <strong>Sending today</strong>, so an unlit switch never
        means an email is silent when it isn&rsquo;t.
        <br /><br />
        <strong>Two things the editor will refuse to save.</strong> A detail we cannot fill in for
        that email (the chips under the box are the ones that work — anything else would print as
        <code>{'{'}like_this{'}'}</code> in someone&rsquo;s inbox, and the same list is what stops
        a template ever naming a student). And three kinds of wording: every claim about
        <strong> tax relief</strong> — we hold no approval for that and it is the one line that
        could cost a donor money — anything calling someone &ldquo;your student&rdquo;, because a
        sponsor funds a student rather than acquiring one, and pressure wording, because these are
        account emails and not marketing.</>
      ),
    },
    {
      anchor: 'org-admin-administration',
      title: 'Your organisation in the menu',
      body: (
        <>The menu — the strip of icons on the left, which opens when you point at it — groups everything
        by what it belongs to. Your organisation&rsquo;s group holds
        <strong> Programmes</strong>, <strong>Invitations</strong>, <strong>Team</strong>,
        <strong> Sources</strong>, <strong>Sponsors</strong>, <strong>Contract templates</strong>,
        <strong> Usage &amp; Billing</strong>, <strong>Requests</strong> and, last,
        <strong> Organisation Settings</strong>. Two of those are worth knowing about before you need them.
        <strong> Programmes</strong> is your organisation&rsquo;s front page: it lists your <strong>gift
        programmes</strong> and is where a new one is created — the gifts you run are what your organisation
        IS, so they sit there rather than off in a menu entry of their own. <strong>Organisation Settings</strong>
        holds the choices that belong to the whole organisation: your <strong>colours</strong> (one colour,
        applying to every gift you run), your <strong>configuration</strong>, and your <strong>billing</strong>
        &mdash; the name printed on your invoices, the address under it, and the inboxes each invoice is sent
        to. Billing applies to your <em>next</em> invoice; one already sent keeps what it was sent with. What
        you are charged for, and at what rate, stays with us. A team member given Settings (or Programme
        Settings) <em>View</em> only sees those pages read-only; <em>View and change</em> lets them edit.
        <br /><br />
        Your programme&rsquo;s own group — <strong>Overview</strong>, <strong>Applications</strong>,
        <strong> Programme Settings</strong> (everything you set about one gift — its rules, what it asks applicants
        for, which organisations its &ldquo;Who referred you?&rdquo; list offers — and whether that list also
        offers <strong>Facebook / WhatsApp</strong> and <strong>Halatuju.xyz</strong>; <strong>Other</strong> is
        always there; <strong>Academic results</strong> is always required, like household income: the SPM
        results slip, or STPM-level results for a degree course where the intake sets a minimum CGPA — switch
        the post-SPM results group off on <strong>Rules</strong> and the intake is SPM-only, with STPM-level holders
        tested on their SPM grades; each rule there has its own switch, and an intake whose rules cannot be read
        shows a prompt to close it — and its intake year — a source
        switched on in <strong>Sources</strong> joins no gift until you switch it on there),
        <strong> Payments</strong> and <strong>Spending</strong> —
        <strong> appears only once you are inside a gift</strong>. Open <strong>Programmes</strong> and choose a
        gift, and the group unfolds beneath your organisation&rsquo;s; step back to an organisation page and it
        folds away again. <strong>Overview is where a gift opens</strong>: click a gift&rsquo;s card and you land
        there — how many applications came in and where they have got to, what has been committed, paid and
        spent, what is waiting for somebody, and six charts over time.
        It is a page to read; everyone on your team can open it, and each of them sees the
        part that belongs to their job. Two things on it are yours to set. An <strong>intake year</strong>
        picker at the top narrows every figure on the page to one round &mdash; every figure, the money
        included. And <strong>Customise</strong>, at the top right, lets you switch each panel on or off
        and put them in order <em>for that gift</em>: what you hide is hidden for every colleague on the
        gift, and your other gifts are not affected. A gift with no layout of its own shows the
        <em> organisation layout</em>, which you set from Customise with no gift chosen; <strong>Use the
        organisation layout</strong> sends a gift back to it. A reviewer&rsquo;s own cases and a QC&rsquo;s
        queue are not panels and cannot be switched off. An <strong>AI prediction</strong> card, showing how good the
        AI&rsquo;s prediction was in marks, is on this page and at the foot of the <strong>Programmes</strong> page
        (all your gifts together). Reviewers do not see it. Each decided fact lands in one of five outcomes:
        <strong> Right, sure</strong> (+2), <strong>Right, leaning</strong> (+1), <strong>Unsure</strong> (0),
        <strong> Wrong, leaning</strong> (&minus;3 or &minus;1) and <strong>Wrong, sure</strong> (&minus;10). The
        <strong> AI score</strong> is the points won out of the best possible, as a whole percentage:
        100% means sure and right on every fact, 0% means no better than &ldquo;Unsure&rdquo; on every fact, and
        below 0% means its confident mistakes cost more than its right answers won. <strong>Points lost</strong>
        and the <strong>By fact</strong> table show where it lost most. Each part folds open and shut from its
        heading; <strong>How scoring works</strong> opens the list of outcomes and marks. The line graph is the AI
        score by month, with a gap for a month that has no decided application. <strong>By reviewer</strong>
        (organisation admins and super admins) has two columns: <strong>Reviewer score</strong>, how often the AI agreed with
        the reviewer&rsquo;s own call, and <strong>QC score</strong>, how often the AI agreed with the final
        recorded call after QC. Both score the AI, not the person. Only cases QC accepted count for the QC score
        (a case sent back or rejected does not, nor do QC checks made before this record began; if a decided case is
        reopened and no new verdict is recorded, the earlier QC accept still counts), so it shows a
        dash until QC has accepted one of that reviewer&rsquo;s cases. An <strong>AI score</strong> card (the score and how many
        applications it covers) is the last card with the Applications figures here, and the last card in the
        row at the top of the Programmes page. Super admins, organisation admins, admins who see every case and
        reviewers with Quality check see the block (they do not get the card on an Overview); other reviewers, partners and mentors see neither.
        <strong> AI prediction</strong> is also a switch in Customise, and the card follows it. Anyone who holds
        the settings permission that opens Customise can switch it on or off, even if they cannot see AI data
        themselves: they see only the switch, never the AI data, as with the other five switches. Each layout has
        its own switch: the organisation layout has one, and a gift with its own layout keeps its own, so
        switching it off in the organisation layout does not change that gift. Where it is off, the block and
        the card are hidden for everyone who opens that page, including QC, organisation admins and super
        admins. A super admin&rsquo;s platform-wide Overview with no gift chosen applies no layout, so the
        block and the card always show there. The Programmes page does not
        follow the switch: the block and the card always show there for those allowed to see them. Platform-only tools —
        adding organisations or referral partners — never appear for you; those stay with the HalaTuju
        platform team.</>
      ),
      img: '/manual/org-admin-administration.png',
      alt: 'The organisation group in the menu (placeholder)',
    },
    {
      anchor: 'org-admin-timings',
      title: 'When students hear from us',
      body: (
        <>Open <strong>Organisation Settings</strong> and choose <strong>Configuration</strong>. The timing of
        every message a student receives is set there, for your whole organisation. Each has a smallest and
        a largest value, so the process keeps working (the usual value is in brackets):
          <ul className="mt-2 list-disc space-y-1 pl-5">
            <li><strong>Shortlisted email</strong>: 30–180 minutes after the student submits (60).
            <strong> Not-shortlisted email</strong>: 24–48 hours (48 — the public page promises 48).</li>
            <li><strong>Reminders to finish the application</strong>, counted from the shortlist email: first
            1–3 days (2), second 7–14 (9), third 18–30 (23), final 45–60 (53). The application closes 3–7 days
            after the final reminder (5), and the final reminder states that number.</li>
            <li><strong>Questions after submission</strong>: 3–7 days to answer (5), with one reminder 1–2 days
            before the deadline (2).</li>
            <li><strong>A decline</strong> is held 3–10 days before the student is told (7), or 12–48 hours once
            QC has confirmed it (24), so it can still be undone.</li>
            <li><strong>The award email</strong> waits 12–48 hours after a sponsor funds the student (24).
            Where agreements are not signed on the platform, funding is confirmed 1–3 days after the student
            accepts (2).</li>
          </ul>
          <span className="mt-2 block">Some timings must fit together — each reminder at least two days after
          the one before, the questions email well before the questions reminder — and a save that breaks one
          is refused with a note under the box concerned. <strong>The time to answer questions also decides
          when a case can be given to a reviewer:</strong> a case with questions still open can be assigned
          once that many days have passed since the student submitted. A blank box follows the platform
          default.</span>
          <span className="mt-2 block"><strong>When a change takes effect.</strong> The shortlisting emails,
          both decline holds and the funding-confirmed wait are fixed for each student at the moment they are
          set, so a change reaches only later students. The reminder days, the time to answer questions and
          the award-email wait also apply to students and awards already waiting. The close is never sooner
          than the student&rsquo;s final reminder promised: lowering it keeps the number already stated to
          a warned student, and raising it gives them the longer wait.</span></>
      ),
    },
    {
      anchor: 'org-admin-apply-link',
      title: 'The link applicants follow',
      body: (
        <>Every gift programme has its own <strong>apply link</strong>. Open <strong>Programmes</strong>, press the
        <strong> ⋮</strong> at the top-right of a gift&rsquo;s card and choose <strong>Copy apply link</strong>
        — that is the address to put on a poster, in an email, or on your own website. It belongs to the
        <em> gift</em>, not to one intake year, so the same link keeps working every year; it opens whichever
        intake is taking applications at the time, and says so plainly when none is.
        <br /><br />
        The last part of the link is the gift&rsquo;s <strong>short code</strong>. You can change it later —
        <strong> ⋮</strong> then <strong>Change the short code</strong>, which shows you the current link
        beside the box. <strong>The old code keeps working.</strong> Anything already printed or sent still
        reaches this gift, so a rename never strands an applicant part-way. A code another gift uses, or used
        to use, is refused.
        <br /><br />
        To change what a gift is <em>called</em>, press <strong>⋮</strong> then <strong>Change the name</strong>.
        The English name is required; the Malay and Tamil names are optional, and where one is left blank the
        English name is shown instead. Changing the name does not change the short code or the apply link.
        (The name students see for one intake year is separate and is changed under <strong>Settings</strong>,
        <strong> Intake year</strong>, <strong>Edit</strong>.)</>
      ),
    },
    {
      anchor: 'org-admin-payments',
      title: 'Payment runs',
      body: (
        <>Each month a payment run is built in <strong>Payments</strong>. It lists the students
        who qualify for that month, with the amount each is due, and greys out the rest with the reason (no
        eWallet confirmed yet, already paid this month, no balance left, and so on). A general admin prepares
        and signs it, then an admin with the <strong>Approve payment runs</strong> switch approves it. Only at that approval is the payment
        instruction emailed to Vircle with the file attached — nothing moves before that. You still create, edit
        and cancel runs, and you still put the organisation&rsquo;s money into Vircle (outside HalaTuju); what
        changed in October 2026 is that you <strong>no longer countersign</strong> each run. You are still
        <strong>copied</strong> on every instruction sent to Vircle, so you know what has been released.</>
      ),
      img: '/manual/org-admin-payments.png',
      alt: 'A payment run awaiting approval (placeholder)',
    },
    {
      anchor: 'org-admin-payments-signing',
      title: 'Who approves, and what breaks a signature',
      body: (
        <>Every signature on a run must belong to a <strong>different person</strong>, and each typed name must
        match that account&rsquo;s name exactly. The approver is an admin who holds the <strong>Approve payment runs</strong> switch; you
        give it to an Admin on <strong>Team</strong>, and the moment it is on they approve &mdash; including a run
        already waiting. <strong>You approve a
        run only when nobody else can</strong>: nobody else holds that switch, the only one has not yet
        signed in to HalaTuju, or the only one has already signed that run. The run then tells you so above the approve box, and the &ldquo;ready&rdquo; email comes
        to you. <strong>Editing a run after any signature returns it to draft and clears every signature
        collected so far</strong> — deliberately, so nobody signs one list and a different one goes out.</>
      ),
    },
    {
      anchor: 'org-admin-guardian-contact',
      title: 'Correcting a parent’s phone number',
      body: (
        <>The parent or guardian phone a student gave when applying is the number we will later text a PIN to
        when the bursary agreement is signed, so a typo matters. On an applicant&rsquo;s page, in <strong>Family
        &amp; finances</strong>, press <strong>Edit</strong> beside it to fix the name or number. You (and the
        platform team) can do this at any time &mdash; except while the student is signing an agreement with
        another organisation; students can fix it themselves on their profile, except while they are signing.
        Every change made here is recorded &mdash; who made it, and the old and new values.</>
      ),
    },
    {
      anchor: 'org-admin-parent-call',
      title: 'Calling the parent',
      body: (
        <>When a student gives their own phone number as their parent&rsquo;s, the applicant page says
        <strong> &ldquo;Shared phone: call parent&rdquo;</strong>. It is not an accusation &mdash; many
        families share a phone &mdash; it asks for a reasonable, recorded step: call, then press the <strong>phone
        icon</strong> beside the parent phone in Family &amp; finances (the pencil icon beside it edits the parent contact)
        and choose the outcome, whether the parent was told about the bursary and agreed, the name
        they gave, and a note &mdash; choose Yes or No for consent; nothing is pre-selected. A confirmed call with
        consent clears the flag; until then the award good-news email waits, and so does signing the bursary
        agreement. If the parent gives a different number, &ldquo;Corrected&rdquo; saves it
        as the parent phone in the same step. The <strong>Shared phone: call parent</strong> button
        above the Applications list shows everyone still waiting for a call.</>
      ),
    },
    {
      anchor: 'org-admin-manage-applications',
      title: 'Manage applications',
      body: (
        <>The <strong>Manage applications</strong> switch (Team, then Permissions, under Applications) lets
        someone:
          <ul className="mt-2 list-disc space-y-1 pl-5">
            <li><strong>Close an application</strong>, before the award or after it.</li>
            <li><strong>Reopen a recorded decision</strong>, and <strong>cancel that reopen</strong>.</li>
            <li><strong>Allow a student extra uploads</strong> for one document &mdash; up to 4 at a time, and 8 in
            total for that document.</li>
          </ul>
        You hold it, and you can give it to a team member. <strong>Reject applications</strong> is a separate
        switch that only turns down a shortlisted applicant.</>
      ),
    },
    {
      anchor: 'org-admin-what-stays-platform',
      title: 'What stays with the platform',
      body: (
        <>So expectations are clear, a few powers are deliberately kept with the HalaTuju platform team (not any
        organisation role):
          <ul className="mt-2 list-disc space-y-1 pl-5">
            <li><strong>Setting the award amount</strong> — a reviewer recommends; the amount is fixed by
            pathway. (The <strong>Approve payment runs</strong> switch approves payment runs —
            it does not set award amounts.)</li>
            <li><strong>Countersigning the bursary agreement.</strong></li>
            <li><strong>Appointing another organisation admin, or adding an organisation</strong> — ask the
            platform team and they&rsquo;ll set it up.</li>
          </ul></>
      ),
    },
  ],
}
