import type { ManualChapter } from './types'

/** General admin chapter. S6c (TD-663): the Finance chapter folded in (its Payments sections are below, shown by the
 *  Approve payment runs switch); there is no view-only admin and no Finance role. */
export const roleAdminGeneral: ManualChapter = {
  slug: 'role-admin-general',
  title: 'General admin',
  group: 'role',
  role: 'admin',
  blurb: 'Oversight of your whole organisation — and you prepare the money.',
  sections: [
    {
      anchor: 'admin-general-remit',
      title: 'Your remit',
      body: (
        <>As a <strong>general admin</strong> you can <strong>read</strong> your organisation&rsquo;s applications, the
        Sponsors list and the Invitations page, and you <em>prepare</em> the money that goes out. What more you can do
        is set by the <strong>switches</strong> your organisation admin turns on for you on Team. No verdicts,
        no assignments and no staff changes come with the role itself. See <em>Money: you prepare, someone else
        approves</em> below.
        <br /><br />
        <em>Your organisation may have given you more than this role&rsquo;s usual set</em> &mdash; for
        example the Spending page. If it has, the parts of the Guide that describe it appear in the
        sidebar under the role they come from.</>
      ),
    },
    {
      anchor: 'admin-general-what-you-see',
      title: 'What you can see',
      body: (
        <>Your organisation&rsquo;s <strong>Applications</strong> (all of them, to read), the
        <strong> Sponsors</strong> list, and the <strong>Invitations</strong> page&rsquo;s organisation staff
        table. You won&rsquo;t see another organisation&rsquo;s data, and you won&rsquo;t see the platform-only
        tools.</>
      ),
    },
    {
      anchor: 'admin-general-scholars',
      title: 'Scholars',
      body: (
        <><strong>Scholars</strong> (in the menu, inside a gift) lists every funded student, from award
        acceptance to closure, with tiles for how many are in the programme, on probation, on hold and ready to
        close. Open a student for her <strong>file</strong>: her latest result, the money paid and remaining,
        the contract, and an <strong>Activity</strong> log where you can add a note, call or meeting. Because you
        prepare payment runs, you can also put a student <strong>on hold</strong> (she is left out of runs until
        you resume) from the file&rsquo;s header &mdash; on a student assigned to you, where you may also change her
        status or close the file. The <strong>Results</strong> tab is where you accept or query each result she
        sends, on any scholar in your organisation; only an accepted result counts. Every result needs the slip she
        uploaded at the portal &mdash; one sent by email is not accepted, and you cannot attach it for her: query
        her to upload it. The <strong>Money</strong> tab shows her award, paid and remaining (the Payments
        page&rsquo;s figures), her last three payments and her spending this term by category; the
        <strong> Contract</strong> tab shows the contract signed on the platform and its signed PDF. The
        <strong> Mentoring</strong> tab is where you assign, change or end a student&rsquo;s mentor and log their
        meetings (notes are for staff only; the student is emailed &ldquo;You have a mentor&rdquo; if you leave
        that on, and the mentor is never emailed); the list&rsquo;s <strong>No mentor</strong> and <strong>Asked
        for help</strong> filters find who needs one. Mentors log their own meetings too, and when a mentor is
        worried the scholar shows <strong>Mentor concerned</strong>: read the meeting, then press <strong>Mark as
        handled</strong>. <em>View scholars</em> lets you read every file; accepting or querying a result, adding
        a note, letters and changing or closing the file need <em>Manage scholar files</em>, and putting a student
        on hold needs <em>View scholars</em> with <em>Prepare payment runs</em>. The mentor and meeting work
        follows the Mentoring switches.</>
      ),
    },
    {
      anchor: 'admin-general-overview',
      title: 'The gift’s overview',
      body: (
        <>Clicking a gift on <strong>Programmes</strong> now opens its <strong>Overview</strong> — the first
        entry in that gift&rsquo;s group in the menu, and the page to read before any other. You see every
        application counted by the stage it has reached; what has been committed, paid, is still outstanding
        and has been spent; what is waiting for somebody (nobody assigned, with a reviewer, due soon, overdue,
        awaiting QC); and six charts showing how applications, awards and money have moved over time. A stage
        with nobody in it is not shown. An <strong>intake year</strong> picker at the top narrows every figure
        to one round. Your organisation admin may have switched some panels off for your organisation or for one programme;
        a panel you expected and cannot see is that, not a fault. It is a read, like the rest of your remit — there is nothing on it to
        click that changes anything. Everyone on the team can open it (the money on it opens with <em>Spending View</em> or <em>Payments View</em>; Customise needs <em>Settings Change</em>), and each of them sees the part that
        belongs to their job, so your colleague&rsquo;s Overview will not look like yours.</>
      ),
    },
    {
      anchor: 'admin-general-spending',
      perm: 'spending',
      title: 'The Spending page',
      body: (
        <><strong>Spending</strong> (in the menu, inside a gift) shows what each student has spent from their
        wallet, sorted into categories, so you can see where the money goes. You can sort a purchase into a
        different category and <strong>flag a shop</strong> to look into it, with a note; a flag is your
        organisation&rsquo;s own working note and never changes any money or total. Like the rest of your
        remit it is about the students&rsquo; spending, not their applications: it opens no application file.
        On the Students tab, the <strong>DuitNow</strong> column shows the money a student received from other
        people by DuitNow transfer. Bursary top-ups are not counted in it. Someone given Spending
        <em> View</em> only sees the same page, categories and flags, but cannot change a category or a flag.</>
      ),
    },
    {
      anchor: 'admin-general-money',
      perm: 'payments_prepare',
      title: 'Money: you prepare, someone else approves',
      body: (
        <>On both money paths you are the <strong>maker</strong> — the person who prepares the entry and signs it
        first. Nothing you prepare pays out or becomes spendable on your signature alone.
        <br /><br />
        <strong>A payment run</strong> (<strong>Payments</strong> in the menu): you build the month&rsquo;s run and sign it,
        then an admin with the <strong>Approve payment runs</strong> switch approves it — and only at that approval is the
        instruction emailed to Vircle. (If nobody else holds that switch, or the only one has already signed that
        run, your organisation admin approves instead.) Runs waiting for your signature are listed at the top of
        Payments under <strong>Waiting for you</strong>.
        <br /><br />
        <strong>A wallet credit</strong> (Sponsors → open a sponsor → <em>Record a credit</em>): when a sponsor
        transfers money to us off the platform, you record it against the gift it was given to, with the
        <strong> bank transfer reference</strong> — one row per transfer, so every credit can be matched back to a
        line on the statement. It is recorded as a <em>draft</em> and you then <strong>sign as recorder</strong>;
        your organisation admin countersigns, and only then is the money spendable on a student. Type your full
        name exactly as it appears on your account — a click on its own is not a signature.
        <br /><br />
        If you mis-key an amount or a reference, <strong>Void this credit</strong> while it is still unconfirmed;
        the row stays on the record as history. Once a credit is confirmed it can never be voided — a mistake
        after that is corrected by recording a balancing entry, so the trail always shows what happened.</>
      ),
    },
    {
      anchor: 'admin-payments-where',
      perm: 'payments_approve',
      title: 'Payments: where to find it',
      body: (
        <>Point at the strip of icons on the left to open the menu, and choose <strong>Payments</strong> under
        your organisation. You&rsquo;ll see the list of payment runs, newest first. A run waiting for your
        approval is listed above them under <strong>Waiting for you</strong>, and the Payments row in the menu
        carries a number when one is waiting.</>
      ),
      img: '/manual/finance-payments.png',
      alt: 'The Payments page, reached from the organisation section of the menu',
    },
    {
      anchor: 'admin-payments-approving',
      perm: 'payments_approve',
      title: 'Payments: approving a run',
      body: (
        <>With the <strong>Approve payment runs</strong> switch you approve what another admin prepared. Open a run
        to see every student on it, the amount each is due, and the total. Download the <strong>CSV</strong>
        &mdash; that is the exact file the payment instruction is built from, so check it, not just the screen.
        When you are satisfied, type your <strong>full name</strong> in the <strong>Approved</strong> box and
        click <strong>Approve &amp; send to Vircle</strong>. Your name must match the name on your account exactly,
        and it is recorded against the run permanently. The instruction is emailed to Vircle at once, with you and
        your organisation admins copied. For <strong>wallet credits</strong> you are the <strong>check</strong>
        step: an admin records the credit, you check it, and your organisation admin countersigns.</>
      ),
      img: '/manual/finance-signature.png',
      alt: 'The signature steps on a payment run',
    },
    {
      anchor: 'admin-payments-not-right',
      perm: 'payments_approve',
      title: 'Payments: if something isn’t right',
      body: (
        <>Then <strong>don&rsquo;t approve</strong>. Ask whoever prepared it to correct it. Editing a run sends it
        back to <strong>draft</strong> and clears every signature collected so far, so the corrected list is signed
        again and comes back to you. That is deliberate: nobody should sign one list and have a different one go
        out. Every signature on a run must belong to a <strong>different person</strong>, so you cannot approve a
        run you prepared yourself; when no one else can approve it, your <strong>organisation admin</strong> does,
        and the run says so. Your organisation may also give somebody a separate <strong>check</strong> step before
        the approval; a run then shows three steps and waits for that check.</>
      ),
    },
    {
      anchor: 'admin-payments-funding-summary',
      perm: 'payments_approve',
      title: 'Payments: the funding summary',
      body: (
        <>Below the runs list is the <strong>funding summary</strong>: every student your organisation is currently
        funding, what they were awarded, what has been paid so far, what remains, their eWallet ID, and when they
        were last paid. Use it to answer &ldquo;how much of this award is left?&rdquo; without opening anything
        else. If Vircle has given a student a wallet but has not yet told us it is switched on, an amber line above
        the table <strong>names those students</strong>: ask Vircle to activate the wallet, or to press
        <em> Get Details</em> on that student&rsquo;s row.</>
      ),
      img: '/manual/finance-funding-summary.png',
      alt: 'The funding summary table on the Payments page',
    },
    {
      anchor: 'admin-general-why-no-buttons',
      title: 'Why other action buttons don’t appear',
      body: (
        <>Outside the money paths above and the switches you hold, the buttons that <em>change</em> things simply aren&rsquo;t shown to
        you — no invite, resend or revoke on the staff table, no approve/reject on sponsors, no verdict controls on
        a case. With <em>Invitations</em> Change switched on you may invite, resend and cancel a Reviewer&rsquo;s
        invitation, but only if you hold every key a Reviewer starts with; only an organisation admin invites an
        Admin. If you need something done, ask your <strong>organisation admin</strong> (or the HalaTuju team).
        This keeps a clean line between who <em>sees</em> and who <em>acts</em>, and it is also why you cannot
        approve or countersign your own work: every step of a money chain needs a different person.</>
      ),
    },
  ],
}
