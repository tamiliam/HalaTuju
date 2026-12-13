import type { Audience, ManualRole, QA } from './types'
import { REVIEWER_FAQ } from './faq-reviewer'

export type { QA }

/** FAQ grouped by audience. `everyone` shows for all roles; the rest are role-scoped.
 *  Every existing reviewer Q&A is re-homed here (not rewritten). New QC / org-admin /
 *  general-admin Q&As trace to docs/scholarship/role-matrix.md. */
export const FAQ: Record<Audience, QA[]> = {
  everyone: [
    {
      q: <>A panel is missing from my <strong>Overview</strong>, or the page says everything is switched off.</>,
      a: <>Your organisation admin chooses which panels the Overview shows &mdash; for each gift, with an
        organisation layout as the starting point. A panel you expected and cannot see has been switched off
        for everybody on that gift, not just for you &mdash; ask them, and they can switch it back on from
        <strong> Customise</strong>. Your own cases (reviewers) and your queue (QC) are never switched off.</>,
    },
    {
      q: <>Is this paid? Do I get any compensation?</>,
      a: <>No — helping to run and review the programme is <strong>voluntary</strong>, and there&rsquo;s no
        payment. Thank you for giving your time to these students.</>,
    },
    {
      q: <>The sign-in page says my access has been withdrawn.</>,
      a: <>Your organisation has revoked your access, or cancelled your invitation before you first signed in.
        Contact the person who invited you &mdash; they can restore you, or invite you again.</>,
    },
    {
      q: <>How do I sign in next time?</>,
      a: <>Go to <strong>halatuju.xyz/admin/login</strong> and enter your email and password, or sign in with
        Google.</>,
    },
    {
      q: <>How do I change or reset my password?</>,
      a: <>On the sign-in page, click <strong>Forgot password</strong>, enter your email, and follow the link we
        send to set a new one.</>,
    },
    {
      q: <>Does my email have to be Gmail?</>,
      a: <>No — any email address works.</>,
    },
    {
      q: <>Is the information I see confidential?</>,
      a: <>Yes. Treat everything about an applicant as <strong>private</strong> — only discuss it with the
        HalaTuju team. Please don&rsquo;t download, share or keep applicant details.</>,
    },
    {
      q: <>What do the application statuses mean?</>,
      a: <>In order: <strong>Shortlisted</strong> (invited to complete their application) → <strong>Awaiting
        review</strong> (details and documents confirmed, not yet reviewed) → <strong>Interviewing</strong> →
        <strong> Interviewed</strong> (awaiting QC) → <strong>Recommended</strong> (QC accepted) →
        <strong> Awarded</strong> and beyond. <strong>Rejected</strong>/<strong>Expired</strong> close a case.</>,
    },
    {
      q: <>What are the four checks?</>,
      a: <>Identity (is this really them), Academic record (do the grades match the slip), Pathway (is their study
        plan or offer in order), and Income (is the family within the gift&rsquo;s own income cut-off / genuinely in need).</>,
    },
    {
      q: <>Should I just trust the AI?</>,
      a: <>No — the AI gives a <em>suggestion</em> for each fact and a draft profile. <strong>A person
        decides.</strong> Always check its reading against the documents.</>,
    },
    {
      q: <>What does the <strong>AI prediction</strong> block mean?</>,
      a: <>It shows how good the AI&rsquo;s prediction was, in marks. Each fact a reviewer decided gets one of
        five outcomes, from what the AI said and what the reviewer decided: <strong>Right, sure</strong> (+2),
        <strong> Right, leaning</strong> (+1), <strong>Unsure</strong> (0), <strong>Wrong, leaning</strong>
        (&minus;3 or &minus;1) and <strong>Wrong, sure</strong> (&minus;10). The <strong>AI score</strong> is the
        points won out of the best possible (+2 for every fact), as a whole percentage. 100% means the AI was sure
        and right on every fact. 0% means it did no better than saying &ldquo;Unsure&rdquo; on every fact.
        <strong> Below 0%</strong> means its confident mistakes cost more than its right answers won. <strong>Points
        lost</strong> adds up the negative marks, and <strong>By fact</strong> shows where. A Pass or Fail tap
        records the student&rsquo;s fact; it does not rate the reviewer. Each part folds: tap its heading to
        close or open it, and <strong>How scoring works</strong> opens the list of outcomes and marks. The line
        graph is the AI score month by month; a month with no decided application is left as a gap. Super
        admins, organisation admins, admins who see every case, and reviewers with Quality check see the block;
        other reviewers, partners and mentors do not. It sits on a programme&rsquo;s <strong>Overview</strong> and at the foot of
        the <strong>Programmes</strong> page.</>,
    },
    {
      q: <>What do <strong>Reviewer score</strong> and <strong>QC score</strong> in <strong>By reviewer</strong> mean?</>,
      a: <>Only organisation admins and super admins see <strong>By reviewer</strong>. <strong>Reviewer score</strong> is how often
        the AI agreed with the reviewer&rsquo;s own call. <strong>QC score</strong> is how often the AI agreed
        with the final recorded call after QC. Both score the <strong>AI</strong>, not the person. Only cases QC
        accepted count for the QC score: a case QC sent back or rejected does not, and nor do QC checks made before
        this record began. If someone with Manage applications reopens a decided case and no new verdict is recorded, the earlier
        QC accept still counts. The QC score shows a dash (&ndash;) until QC has accepted one of that reviewer&rsquo;s
        cases.</>,
    },
    {
      q: <>What is the <strong>AI score</strong> card?</>,
      a: <>A small card with the AI score as a percentage and, under it, how many applications it covers. It is
        the last card in the row of figures on a programme&rsquo;s Overview (with the Applications figures) and
        the last card in the row at the top of the <strong>Programmes</strong> page. The same people who see the
        AI prediction block see the card; nobody else sees either. On a programme&rsquo;s Overview the card
        belongs to the Applications panel, so where that panel is not shown (QC does not get it, or it is
        switched off) the card is not shown either.</>,
    },
    {
      q: <>Can the AI prediction block be switched off?</>,
      a: <>Yes. <strong>AI prediction</strong> is one of the switches in <strong>Customise</strong> on a
        programme&rsquo;s Overview, and the AI score card follows the same switch. Anyone who holds the settings
        permission that opens Customise can switch it on or off, even if they cannot see AI data themselves:
        they see only the switch, never the AI data, the same as the other five switches. Each layout has its own
        switch: the organisation layout has one, and a gift with its own layout keeps its own. Where it is off,
        the block and the card are hidden for everyone who opens that page, including QC, organisation admins
        and super admins. A super admin&rsquo;s platform-wide Overview with no gift chosen applies no layout,
        so the block always shows there. The switch works on programme
        Overviews only: the <strong>Programmes</strong> page does not follow it, so the block and the card always
        show there for the people allowed to see them.</>,
    },
    {
      q: <>I&rsquo;m stuck, or something looks wrong — whom do I contact?</>,
      a: <>Email the HalaTuju team at <strong>help@halatuju.xyz</strong> and we&rsquo;ll help.</>,
    },
    {
      q: <>Who can see <strong>My activity</strong> on my profile? Why are some entries missing?</>,
      a: <>Only you. The list shows what you did, newest first, and nobody else can open it. Older entries were
        rebuilt from past records when the list began, so a few early ones may be missing. A student you can no longer open shows as &ldquo;a student&rdquo; rather than by name.</>,
    },
    {
      q: <>I can see a page my role doesn&rsquo;t usually have. Is that a mistake?</>,
      a: <>Probably not. Your organisation admin can give a person more than their role&rsquo;s usual set
        &mdash; a reviewer who also looks after <strong>Spending</strong>, for example &mdash; or take something
        away. The Guide then shows you the parts that describe what you were given. If you think it is wrong,
        ask your organisation admin; only they can change it, and you can&rsquo;t change your own.</>,
    },
  ],
  reviewer: REVIEWER_FAQ,
  qc: [
    {
      q: <>What is the <strong>Overview</strong> I land on when I sign in?</>,
      a: <>Your queue. It shows the cases waiting for QC, <strong>how long the oldest has been waiting</strong>,
        and the list with the longest wait first &mdash; plus how many you have checked and how long a case
        typically sits before QC picks it up. That last figure is the case&rsquo;s wait, not a score on you.
        There is no money on the page and no programme-wide total: what you see is the work in front of
        you.</>,
    },
    {
      q: <>Can I review cases now, not just QC them?</>,
      a: <>Yes. QC is a <strong>review-all</strong> role — you can act on any case in your organisation and step in
        as an overflow reviewer. Assignment still routes most cases to reviewers; this is for clearing the
        queue.</>,
    },
    {
      q: <>Why was my QC refused on a case I reviewed?</>,
      a: <>Two-person control: you can never QC a case whose verdict <em>you</em> recorded, or that you were the
        assigned reviewer of. It routes to another QC (or a super-admin). This protects every award&rsquo;s
        integrity.</>,
    },
    {
      q: <>What is the <strong>Facts in doubt</strong> box?</>,
      a: <>A second look at the facts the reviewer failed where the AI had passed the fact when the reviewer decided, or where the reviewer still
        recommended the student. Each fact shows what the AI says now (the same word as the AI prediction card) and the reviewer&rsquo;s Fail with the reason. It also appears on a declined case. You may tap
        <strong> Pass</strong> or <strong>Fail</strong> on a fact; nothing is chosen at the start, and a second tap
        on the chosen button removes your answer. Your answer goes with <strong>Accept</strong>,
        <strong> Confirm decline</strong>, <strong>Reopen</strong> or <strong>Reject</strong> and never holds the decision up. A fact you do not
        touch records nothing. On Accept or Confirm decline a Pass and a Fail are recorded; on Reopen or Reject only a Pass is. It
        never changes the case, the reviewer&rsquo;s answer, the AI&rsquo;s result, the award or what the student
        sees. The <strong>QC score</strong> in the <strong>By reviewer</strong> table counts only cases you
        Accept, compared with the final recorded call after your check; a case you send back or reject is not counted, nor is an accept made before the QC activity log began.</>,
    },
    {
      q: <>Why is Accept blocked on this case?</>,
      a: <>A verdict fact is still <strong className="text-critical-700">red</strong> — the gap floor blocks Accept so a
        red fact never reaches sponsors unexamined. Resolve the gap or reopen to the reviewer; if you&rsquo;re
        certain despite it, override with a recorded reason.</>,
    },
  ],
  org_admin: [
    {
      q: <>When do I <strong>close</strong> an application, and when do I decline it instead?</>,
      a: <>Before an award, <strong>Close</strong> works at two stages only: <strong>Submitted</strong> (the
        case did not move on) and <strong>Recommended</strong> (for example, no sponsor comes, the student stops
        responding, or she says she no longer wants the scholarship). Closing needs the permission
        <em> Manage applications</em>, which also covers closing after an award and reopening a decision: a super
        admin and an organisation admin hold it, and an organisation admin can give it to a team member. The
        separate <em>Reject applications</em> permission only turns down a shortlisted applicant; it does not close. At the other stages the Close card is hidden. Drop a stuck Shortlisted student with
        <strong> Reject</strong>. Once a reviewer has the case, the reviewer writes it in the interview findings
        and declines, and the decline goes to <strong>Quality check</strong>; nobody, a super admin included,
        can decline it directly. A student at <strong>Awaiting review</strong> with no reviewer whose documents
        already show they do not qualify can be declined without an interview: see the next question. The
        student gets an email when a case is closed, and can apply again in a later round.</>,
    },
    {
      q: <>Can I reject a student <strong>before an interview</strong>?</>,
      a: <>Yes, while the student is at <strong>Awaiting review</strong> and has no reviewer. On the
        applicant&rsquo;s page, fill in the <strong>Reviewer Assessment</strong> box first (<strong>Pass</strong> or
        <strong> Fail</strong> for each of the four facts; every Fail asks <em>Why?</em>, with <em>Other</em> already
        chosen; Reject stays greyed until all four are rated), press <strong>Reject before interview</strong>, choose the reason under <em>Why are you
        rejecting?</em> and add the details (confidential, not shared with the student), then confirm. It shows as
        <strong> Rejected</strong> with a <em>before interview</em> chip, and never counts against a reviewer. The decline email waits
        for the quality control hold, and until it goes you can press <strong>Cancel decline</strong> to put the
        student back at Awaiting review. See <em>Rejecting before interview</em> in your chapter of the Guide.</>,
    },
    {
      q: <>How do I let somebody do more (or less) than their role?</>,
      a: <>On <strong>Team</strong>, click the person&rsquo;s name (on the Admins, Reviewers or Mentors tab) and open
        the <strong>Permissions</strong> tab on their page &mdash; the only place permissions are set. It has a
        section for each table they sit in (Admin permissions, Reviewer permissions; a mentor has one, Mentor permissions). Switch permissions on or off, read the line underneath
        &mdash; it says what saving would do &mdash; and press <strong>Save changes</strong>. <strong>Reset</strong>
        returns them to their role&rsquo;s usual set, and <strong>Changes</strong> underneath lists who changed
        what, and when. See <em>Changing what someone can do</em> in your chapter of the Guide.</>,
    },
    {
      q: <>What can an <strong>organisation admin</strong> do, and what stays with the role?</>,
      a: <>Like everyone else, what you can do is your <strong>permissions</strong>, set on your page by the
        platform team. Your powers can be given to other staff (each is tagged <em>Can be given</em> on your
        card). Only two stay with your role and are never given to anyone: the payment fallback, and inviting an
        Admin. Payments come with the role until they move to permissions: you start payment runs and approve one
        when nobody else can, but you never prepare one. You give cases to reviewers and nudge them, never to
        yourself, and you can only give or take away a permission you hold yourself.</>,
    },
    {
      q: <>What do <strong>No access</strong>, <strong>View</strong> and <strong>View and change</strong> mean on a
        person&rsquo;s Permissions tab?</>,
      a: <>Every page row has these three choices. <em>View</em> opens the page to read; <em>View and change</em>
        lets the person act on it (and brings View with it). A page&rsquo;s actions answer to that page&rsquo;s own
        permission. <strong>Mentoring</strong> is one switch under Scholars: it lets the person manage mentoring on
        the scholars&rsquo; files, and needs <em>View scholars</em>.</>,
    },
    {
      q: <>What can somebody do on <strong>Team</strong> with View, and with View and change?</>,
      a: <>With <strong>View</strong> they open all six tabs (Members, Admins, Reviewers, Mentors, Emails and
        Terms) and can read everything but change nothing. With <strong>View and change</strong> they can add and
        remove reviewers and mentors, edit the wording on the Emails tab, and suspend or delete Members who hold no
        role at all (never an Admin, a Reviewer, a mentor or anyone seated at a table). People who have not yet signed
        in stay on Invitations. Inviting a mentor, or revoking a mentor&rsquo;s invitation, is on <strong>Invitations</strong> (View
        and change); that page opens with Invitations View and Team View.</>,
    },
    {
      q: <>Why can&rsquo;t I switch off <strong>Review assigned students</strong> for somebody?</>,
      a: <>Because they still have cases assigned to them, and without it they could not open those cases.
        Hand the cases to someone else first (open each applicant&rsquo;s page and change the reviewer there), then try
        again. The same holds for <strong>Applications</strong> on an admin who is holding a case.</>,
    },
    {
      q: <>Why can&rsquo;t I switch off <strong>Mentor assigned students</strong> for a mentor?</>,
      a: <>It is the mentor&rsquo;s version of <em>Review assigned students</em>, and the same rule holds: they still
        have current scholars assigned to them, and without it they could not support those scholars. The red box
        under the switches says how many. Hand the scholars to another mentor first, then try again. Every mentor
        has the same two switches, <strong>Mentor assigned students</strong> (on by default) and <strong>Super
        mentor</strong> (off by default, and marked <em>Not active yet</em>: it does nothing until that feature is
        built). Open the <strong>Permissions</strong> tab on their page under <strong>Team</strong>, on the Mentors tab.</>,
    },
    {
      q: <>What does <strong>Remove from Admins</strong> (or Reviewers) do?</>,
      a: <>It takes away that table&rsquo;s permissions only; their other tables, their sign-in and their cases
        stay as they are, and it asks first. It is not offered on somebody&rsquo;s only table (revoke them
        instead) or while they still have cases assigned (hand them on first). Somebody removed from Reviewers
        who is still in Admins becomes an Admin and will open the admin work pages (Announcements, Surveys and
        the like); the question says so first.</>,
    },
    {
      q: <>An applicant shows <strong>&ldquo;Shared phone: call parent&rdquo;</strong>. What do I do?</>,
      a: <>The parent phone they gave is also their own number. That is often a genuine family phone, so it is
        not refused &mdash; but we want a parent to know about the bursary and agree. Call the number, then press
        the <strong>phone icon</strong> beside the parent phone in <strong>Family &amp; finances</strong> and choose what happened.
        The pencil icon beside it edits the parent contact. If the parent confirmed and agreed, the
        flag clears. If they gave you a different number, choose <strong>Corrected</strong>
        and type it: it is saved as the parent phone in the same step. Until a call clears the flag, the
        student&rsquo;s award good-news email waits, and so does signing the bursary agreement. To see every
        student who still needs a call, press <strong>Shared phone: call parent</strong> above the
        Applications list.</>,
    },
    {
      q: <>A student says their <strong>parent&rsquo;s phone number</strong> is wrong. Can I fix it?</>,
      a: <>Yes. On the applicant&rsquo;s page, in <strong>Family &amp; finances</strong>, press
        the <strong>pencil icon</strong> beside the parent or guardian phone, enter the right name and number, and save.
        You can do this at any time, even while the student is signing their bursary agreement (when they cannot
        change it themselves) &mdash; unless that agreement is with another organisation, when the platform team
        does it. Every change made here is recorded with who made it. Students can also correct it on their
        own profile, except while they are signing.</>,
    },
    {
      q: <>Can I choose which panels the <strong>Overview</strong> shows?</>,
      a: <>Yes, for each gift. Open a gift&rsquo;s Overview and press <strong>Customise</strong> at the top right.
        Each panel has a switch and arrows; turn off the ones you do not want, put them in order and press
        <strong> Save</strong>. That layout is <em>this gift&rsquo;s own</em>: a panel you hide is hidden for every
        colleague on this gift, and your other gifts are not affected. A gift with no layout of its own shows
        the <em>organisation layout</em> &mdash; set it from Customise on the Overview with no gift chosen; it
        is the starting point for every such gift. To send a gift back to the organisation layout, press
        <strong> Use the organisation layout</strong> in Customise (it appears only when the gift has its
        own). Customise needs <strong>Settings Change</strong>, for the organisation Overview and for a
        gift&rsquo;s alike. The organisation Overview itself is open to all staff. A reviewer&rsquo;s own cases and a QC&rsquo;s queue are not panels &mdash; they cannot be switched off. If you switch off every panel a colleague could see,
        their Overview says so rather than showing an empty page. (The platform team, looking across every
        organisation, has to open a gift before Customise appears.)</>,
    },
    {
      q: <>Can the Overview show just one <strong>intake year</strong>?</>,
      a: <>Yes. The picker under the heading narrows <em>every</em> figure on the page to one round &mdash; the
        applications, the money, the charts, and your colleagues&rsquo; queues. With no round chosen the page
        shows the whole gift, and its money strip matches the Payments footer to the cent; with a round chosen
        there is no such footer to match, so the heading names the round.</>,
    },
    {
      q: <>How do I change which students pass a gift&rsquo;s <strong>rules</strong>?</>,
      a: <>Open the gift&rsquo;s <strong>Programme Settings</strong> and the <strong>Rules</strong> tab. Each test
        has a switch: a test switched off is not applied. Switch on the results the gift accepts (post-SPM,
        SPM, or both) and set their values; income, born-in and course start are optional. The screen lists
        anything that would stop a save, and <strong>Save</strong> waits until it is fixed. A saved change
        applies at once, to students already in as well. A student outside the course-start years is
        flagged for the reviewer, never declined. If a colleague saved first, press <strong>Reload</strong>
        and make your change again.</>,
    },
    {
      q: <>Can a gift stop offering <strong>Facebook / WhatsApp</strong> or <strong>Halatuju.xyz</strong> as
        &ldquo;Who referred you?&rdquo;</>,
      a: <>Yes, each on its own, for one gift at a time. Open the gift&rsquo;s <strong>Programme Settings</strong>; under
        &ldquo;Who referred you?&rdquo;, below your organisation&rsquo;s sources, <strong>Fixed choices</strong> has a
        switch for each. Turn one off and press <strong>Save</strong>: that gift&rsquo;s apply form stops offering
        it, and your other gifts are not affected. Every gift starts with both on. <strong>Other</strong> is
        always offered and cannot be switched off, so a student is never made to name somebody who did not
        refer them. Students who already chose one keep their answer, and the Source filter on Applications
        still finds them; a student who returns to the form is asked to choose again.</>,
    },
    {
      q: <>Why does my <strong>Overview</strong> look different from my colleague&rsquo;s?</>,
      a: <>Because the page is shaped by what each person&rsquo;s role is for, and that is decided before the
        page is even sent &mdash; nothing is merely hidden. <strong>You, and a general admin, see all of
        it</strong>: the application funnel, the money, what needs attention, the charts and the intake. An
        <strong> admin</strong> without the Applications switch sees the money figures and the money charts, in totals only &mdash;
        never a name, a document or a verdict. A reviewer with <strong>Quality check</strong> sees the cases waiting to be checked. A
        <strong> reviewer</strong> sees their own cases and when each verdict is due, and no money at all.
        So if a colleague says their Overview has no money on it, that is correct, not a fault.</>,
    },
    {
      q: <>A sponsor was approved. Do they get told?</>,
      a: <>They do now, if you switch that email on. Open <strong>Sponsors → Emails</strong>: there
        is one for the welcome, one for each vetting outcome, one for a recorded gift, and the
        student alerts. Before this they were approved in silence. Nothing sends until the feature
        is turned on for the whole programme <em>and</em> the individual email is switched on — the
        panel says at the top if the first is still pending.</>,
    },
    {
      q: <>Can I change what those emails say?</>,
      a: <>Yes — <strong>Edit wording</strong> on any of them, with a live preview of what the
        sponsor receives. Two things are refused: a detail we cannot fill in for that email (use
        the chips under the box), and wording that claims <strong>tax relief</strong> (we hold no
        approval for that), calls someone &ldquo;your student&rdquo;, or presses the reader. If a
        save is refused the message names exactly what to change.</>,
    },
    {
      q: <>A sponsor&rsquo;s wallet is short. Who adds the money?</>,
      a: <>A <strong>general admin</strong> records the credit against the gift with its bank transfer reference and
        signs as recorder; <strong>you countersign</strong>, and only then is it spendable on a student. You
        deliberately cannot record one yourself — whoever opens a chain cannot also close it. Open the sponsor from
        the <strong>Sponsors</strong> list to see the credits and their signatures.</>,
    },
    {
      q: <>Who approves a payment run?</>,
      a: <>An admin who holds the <strong>Approve payment runs</strong> switch. A general admin prepares the run and signs it; the approver approves
        it, and that approval sends the instruction to Vircle. You no longer countersign runs. You approve one
        only when <strong>nobody else can</strong> &mdash; nobody else holds that switch, the
        only one has not yet signed in, or the only one already signed that run &mdash; and the run then says so above the approve box. Moving your
        organisation&rsquo;s money into Vircle stays with you, outside HalaTuju.</>,
    },
    {
      q: <>How does a payment run work?</>,
      a: <>Open the menu (point at the icons on the left), choose <strong>Payments</strong> and create a run for the month. The system lists the
        students who qualify and skips the rest with a reason. Someone signs it as the preparer, and an admin with the Approve switch
        approves it &mdash; and only then is the instruction emailed to Vircle with the payment file. Every
        signature must be a different person, and editing the list after any signature returns the run to
        <strong> draft</strong> and clears the signatures collected so far. You can still create, edit and
        cancel a run.</>,
    },
    {
      q: <>Can I appoint somebody to approve payment runs myself?</>,
      a: <>Yes. Invite them as an <strong>Admin</strong> on <strong>Invitations</strong> (or use <strong>Add
        Admin</strong> on Team for somebody already in your team), then on Team &rarr; Admins click their name, open
        <strong> Permissions</strong> and switch on <strong>Approve payment runs</strong>. Once they have signed in,
        they approve your payment runs instead of you &mdash; including a run already waiting for approval.</>,
    },
    {
      q: <>How do I know which reviewer can take another case?</>,
      a: <>Open <strong>Team</strong> &rarr; Reviewers. <strong>Awaiting review</strong> counts the cases a reviewer has not
        started; <strong>Interviewing</strong> counts the ones they are working on. A grey 0 under Awaiting
        review means they can take a new case now, even while interviews are still running. Click either
        heading to sort by it.</>,
    },
    {
      q: <>How do I tell a reviewer what to look into on a case?</>,
      a: <>Use <strong>Org admin and reviewer notes</strong> on the applicant&rsquo;s page, under Reviewer
        assigned. The assigned reviewer can reply there, and each side is told by email (never the note itself),
        a <strong>New note</strong> mark by the name and a line in the bell. Notes can be added from Awaiting
        review until the reviewer records a recommendation, up to 2,000 characters each. They stay on the file afterwards, and only staff who may open the file can read them.</>,
    },
    {
      q: <>Can one person be an admin and a reviewer?</>,
      a: <>Yes. On <strong>Team</strong>, <strong>Add Admin</strong> or <strong>Add Reviewer</strong> puts somebody
        already in your team into that table too, starting with that table&rsquo;s minimum permission
        (<em>Applications</em>, or <em>Review assigned students</em>). Nothing they had is taken away, and no
        email is sent. You can add yourself to Reviewers; you will never quality-check a case you reviewed.</>,
    },
    {
      q: <>Which emails does my team receive?</>,
      a: <>Open <strong>Team &rarr; Emails</strong>. <strong>Admin emails</strong> lists what your admins are sent
        today, when, and to whom (by role, never an address); the wording cannot be edited yet.
        <strong> Reviewer emails</strong> are the five you can edit and switch off (with Team <em>View and
        change</em>; Team <em>View</em> only reads them). <strong>Mentor emails</strong>
        is the mentor&rsquo;s invitation &mdash; mentors receive no other email from HalaTuju (a password reset
        they ask for when signing in comes from the sign-in service).</>,
    },
    {
      q: <>I cancelled an invitation, or deleted someone, by mistake. Can I invite them again?</>,
      a: <>Yes. Invite the same email address again from <strong>Invitations</strong>, with the role you choose
        this time. They are sent a fresh temporary password &mdash; or, if they already sign in to HalaTuju
        with a password of their own, told to sign in as usual. The old temporary password stopped working
        when you cancelled.</>,
    },
    {
      q: <>Why can&rsquo;t I revoke my other organisation admin?</>,
      a: <>You can&rsquo;t revoke the <strong>last</strong> organisation admin — the Revoke option isn&rsquo;t
        offered on the sole admin, so your organisation is never left without one. Invite or appoint another admin
        first (adding an org admin is a platform action — ask the HalaTuju team); an invited admin counts only once
        they have signed in.</>,
    },
    {
      q: <>Why was my QC refused on a case I reviewed?</>,
      a: <>The same two-person-control rule applies to you as to a QC: you can never QC a case whose verdict you
        recorded or that you reviewed. It goes to someone else.</>,
    },
    {
      q: <>Can I add another organisation admin?</>,
      a: <>No — appointing another organisation admin (and adding a whole organisation) stays with the HalaTuju
        platform team. Ask us and we&rsquo;ll set it up.</>,
    },
    {
      q: <>What will &ldquo;Billing &amp; usage&rdquo; show?</>,
      a: <>Three things, top to bottom. <strong>Usage</strong>: what your organisation used this month &mdash; AI
        calls, document reading, emails, messages, and the files you store (measured the way Supabase measures
        them). <strong>Shared platform services</strong>: the services that run the whole platform, such as
        Google Workspace and Supabase, and whether each is paid or on a free plan. <strong>Invoices</strong>: the
        invoices we have sent you, each with
        a PDF, and a receipt for every payment we have recorded. An invoice for a month is issued on the
        15th of the next month, and it appears here only once it has been sent to you.</>,
    },
    {
      q: <>Can I set the award amount?</>,
      a: <>No — the amount is fixed by pathway, and setting/overriding it stays with the platform (approving
        payment runs does not set amounts either). You recommend; the platform confirms.</>,
    },
    {
      q: <>Who can give a student a mentor, and does the mentor see the student&rsquo;s file?</>,
      a: <>An organisation admin or an admin assigns, changes and ends a mentor on the scholar file&rsquo;s
        <strong> Mentoring</strong> tab, and logs the meetings there. Reviewers do not see that tab. The
        mentor opens <strong>Scholars</strong> and sees only their current students&rsquo; files: name,
        programme, email and phone, what the student asked for help with, the latest result and the Mentoring
        tab. They log their own meetings and add notes there, and can tell the team they are worried. They never
        see money, documents, family details, letters or the activity log. A mentor can never be assigned to their own application, and a
        deactivated mentor&rsquo;s students lose them at once. A member of staff (an organisation admin,
        admin or reviewer) can also be a mentor on their own sign-in: an organisation
        admin adds them with <strong>Add Mentor</strong> on Team &rarr; Mentors (no email is sent). Each
        mentor&rsquo;s page (click their name there) shows their scholars, meetings and concerns &mdash; never the
        meeting notes. <strong>Stop mentoring</strong>, or a revoke ends their mentoring;
        their staff sign-in is never touched.</>,
    },
    {
      q: <>How do I send news to all our scholars?</>,
      a: <>Open the gift, then <strong>Announcements</strong> (organisation admins and admins). Write a title and a
        plain-text message, choose who it is for (all your scholars, or one gift), and publish now or at a chosen
        time, or save a draft. Scholars read it on My Bursary &rarr; <strong>News</strong>, newest first with pinned
        ones on top. Turn on <strong>Also email it to the scholars</strong> to email it once to each of them within
        the hour, while the &ldquo;Announcement&rdquo; email is switched on in Student communications. Editing later
        changes what they see and marks it &ldquo;edited&rdquo;; it never emails again. A published one is withdrawn,
        never deleted. Sponsors and partners never see announcements.</>,
    },
    {
      q: <>How do I ask our scholars questions (a survey)?</>,
      a: <>Open the gift, then <strong>Surveys</strong> (organisation admins and admins). Give it a title, a short
        introduction, who it is for (all your scholars, or one gift), when it opens and closes, and up to 30
        questions: one choice, several choices, a rating from 1 to 5, yes or no, a short or a long answer. Scholars
        answer on My Bursary &rarr; <strong>Surveys</strong> and can change their answers until it closes. You can
        email them when it opens and remind those who have not answered 3 days before it closes, while the
        &ldquo;A survey for you&rdquo; email is switched on in Student communications. <strong>Results</strong> shows
        each question&rsquo;s answers with who gave them, each scholar&rsquo;s answers, who has not answered (with a
        Remind button), and a CSV download. Once anybody answers, the questions are locked; a survey with answers is
        closed, never deleted. Answers carry the scholar&rsquo;s name and are for staff only &mdash; sponsors and
        partners never see them.</>,
    },
    {
      q: <>How do I give our scholars a development module?</>,
      a: <>Open the gift, then <strong>Development</strong> (organisation admins and admins). Give it a title, a
        short summary, who it is for (all your scholars, or one gift), when it is published, an optional due date,
        and up to 20 lessons &mdash; each a title and plain text, with one YouTube or Vimeo link or one file (PDF,
        JPEG or PNG, up to 10 MB; save the module first, then attach). Choose the task at the end: none, a written
        reflection or a file to upload. Scholars do it on My Bursary &rarr; <strong>Growth</strong>, one lesson at a
        time, and can change their task until you mark it reviewed. <strong>Progress</strong> shows who is done, in
        progress or not started, who is &ldquo;Late&rdquo; after the due date, each reflection or upload to review
        (your comment goes to the scholar), a Remind button and a CSV. The scholar&rsquo;s file has a Growth tab, and
        their current mentor sees it on that file in Scholars. Once a scholar starts, the task type is locked; a started
        module is archived, never deleted. It is optional and never touches money; sponsors and partners never see
        it.</>,
    },
  ],
  admin: [
    {
      q: <>Where can I see how a gift is doing overall?</>,
      a: <>Open <strong>Programmes</strong> and click the gift &mdash; you now land on its
        <strong> Overview</strong>, the first entry in that gift&rsquo;s group in the menu. It counts every
        application by the stage it has reached, shows what has been committed, paid, is still outstanding and
        has been spent, lists what is waiting for somebody, draws six charts over time, and says whether this
        year&rsquo;s intake is open. It is a read like the rest of your remit &mdash; there is nothing on it
        that changes anything. Your colleagues see the part of it that belongs to their own job, so their page
        will not look like yours.</>,
    },
    {
      q: <>Why can&rsquo;t I click anything on a case?</>,
      a: <>On cases and staff your role is <strong>read-only</strong>: you see everything in your organisation
        (applications, the Sponsors list, the Invitations page) but the buttons that change those
        aren&rsquo;t shown to you. Ask your organisation admin. <strong>Money is the exception</strong> — you
        prepare payment runs (an admin with the Approve switch approves them) and record wallet credits (your organisation
        admin countersigns them).</>,
    },
    {
      q: <>A sponsor has transferred us money. How do I put it in their wallet?</>,
      a: <>Open <strong>Sponsors</strong>, click their name, then <strong>Record a credit</strong>. Pick the gift
        the money was given to, enter the amount and the <strong>bank transfer reference</strong> — one credit per
        transfer, so it can be matched to a line on the statement. It is saved as a draft; <strong>sign as
        recorder</strong> (type your full name exactly as it appears on your account), then your organisation admin
        countersigns. The money only becomes spendable on a student after that countersignature.</>,
    },
    {
      q: <>Why is a student&rsquo;s balance negative?</>,
      a: <>Money other people send the student by DuitNow goes into the same wallet and can be spent too, so
        the spending can be more than the bursary we paid. Check the <strong>DuitNow</strong> column on the
        Spending page&rsquo;s Students tab: it shows what came in from other people.</>,
    },
    {
      q: <>I typed the wrong amount on a credit. Can I fix it?</>,
      a: <>If it is not yet confirmed, use <strong>Void this credit</strong> and record it again — the voided row
        stays visible as history. Once a credit has been confirmed it cannot be voided; tell your organisation
        admin, and the correction is made by recording a balancing entry so the trail shows exactly what
        happened.</>,
    },
    {
      q: <>Why can&rsquo;t I countersign the credit I just recorded?</>,
      a: <>Because every step of a money chain must be a <strong>different person</strong> — that is the whole
        point of it. You record and sign as recorder; your <strong>organisation admin</strong> countersigns.</>,
    },
    {
      q: <>What can I do with the <strong>Approve payment runs</strong> switch?</>,
      a: <>You <strong>approve</strong> payment runs. Somebody prepares the month&rsquo;s list and signs it; you
        check it and approve it, and your approval releases the money &mdash; the instruction goes to Vircle with
        the payment file, and you and your organisation admins are copied. Runs waiting for you are listed at the
        top of <strong>Payments</strong>, and the menu shows how many. You also <strong>check</strong> wallet
        credits before your organisation admin countersigns them, and you can read the <strong>funding
        summary</strong>. You cannot approve a run you prepared or signed yourself.</>,
    },
    {
      q: <>Why can&rsquo;t I approve this run, or why won&rsquo;t it accept my signature?</>,
      a: <>Usually because you already signed it or created it &mdash; every signature on a run must be a
        different person, so if you prepared it your organisation admin approves it instead. Or your organisation
        has given someone the separate <strong>check</strong> step, and the run is waiting for that first. Also
        your typed name must match the name on your account <strong>exactly</strong>. If you found a mistake, don&rsquo;t
        approve: tell whoever prepared it, and when they correct it the run goes back to <strong>draft</strong> and
        every signature so far is cleared.</>,
    },
    {
      q: <>Why can&rsquo;t I open a student&rsquo;s application?</>,
      a: <>If you hold the <strong>Approve payment runs</strong> switch but not <strong>Applications</strong>, it is
        because checking a payment doesn&rsquo;t require it: you see the payment figures, not applicant files,
        documents, income details or verdicts. If you need something about a student explained, ask your
        organisation admin.</>,
    },
    {
      q: <>Where is Payments? I don&rsquo;t see it in the menu.</>,
      a: <>The menu is the strip of icons down the left, and it only shows the names when you point at
        it. Do that, and <strong>Payments</strong> is there under your organisation (admins with the Approve
        payment runs switch see it). If you would rather it stayed open, use the <strong>pin</strong> at the top of the page.</>,
    },
  ],
}

const ROLE_TO_AUDIENCE: Record<ManualRole, Audience | null> = {
  reviewer: 'reviewer', org_admin: 'org_admin', admin: 'admin', super: null,
}

/** Which audience sections a caller sees by default (Everyone + their own role). super/org_admin
 *  can widen to `all` (handled by the page via a chip); this is the default-filter set. */
export function defaultFaqAudiences(role: ManualRole | undefined, permissions: readonly string[] = []): Audience[] {
  const own = role ? ROLE_TO_AUDIENCE[role] : null
  // super has no own section → default to everything so it isn't an empty page.
  if (role === 'super') return ['everyone', 'reviewer', 'qc', 'org_admin', 'admin']
  // S6c: QC is a switch, not a login: the Quality check answers show to whoever holds it
  const qc: Audience[] = permissions.includes('qc') && own !== 'qc' ? ['qc'] : []
  return own ? ['everyone', own, ...qc] : ['everyone', ...qc]
}

/** Whether the caller may widen the FAQ to all audiences (the "All" chip). */
export function canSeeAllFaq(role: ManualRole | undefined): boolean {
  return role === 'super' || role === 'org_admin'
}

export const ALL_FAQ_AUDIENCES: Audience[] = ['everyone', 'reviewer', 'qc', 'org_admin', 'admin']

export const AUDIENCE_LABEL: Record<Audience, string> = {
  everyone: 'Everyone', reviewer: 'Reviewer', qc: 'Quality check', org_admin: 'Org admin',
  admin: 'General admin',
}
