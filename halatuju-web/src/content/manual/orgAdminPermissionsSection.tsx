import type { ManualSection } from './types'

/** Org admin chapter: the "Changing what someone can do" section. Split out of role-org-admin.tsx to hold the 600-line cap. */
export const orgAdminPermissionsSection: ManualSection = {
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
        <li>You cannot change your own permissions or another organisation admin&rsquo;s.</li>
        <li>You can only give or take away a permission you hold yourself. One you do not hold shows a padlock,
        and the same holds for a colleague you have given Team Change: they cannot give or take away a key they do
        not hold.</li>
        <li>Your own permissions are set the same way, by the platform team. Your powers can be given to other
        staff: each one is tagged <em>Can be given</em> on your card, with the switch that gives it. Only two stay
        with the organisation admin role and are never given to anyone: the payment fallback (approving a payment
        run when nobody else can), and <strong>Invite an Admin</strong> (the card has a line for it). Both show
        <em> Organisation admin only</em>. Taking your powers away from an organisation admin also takes away
        mentor management, because that rides on the same keys.</li>
        <li>Every page row in the editor has three choices: <strong>No access</strong>, <strong>View</strong> and
        <strong> View and change</strong>. A page&rsquo;s actions answer to that page&rsquo;s own permission. Turning
        on View and change brings View with it, and View stays on while a switch that needs it is on.</li>
        <li><strong>Mentoring</strong> is one switch under Scholars. It lets the person manage mentoring on the
        scholars&rsquo; files, brings read-only mentoring, and needs <em>View scholars</em>. The Mentors tab on Team
        follows Team View, not this switch.</li>
        <li><strong>Team</strong> has the same rule as every page. With <strong>View</strong> the person opens all
        six tabs (Members, Admins, Reviewers, Mentors, Emails and Terms) and can change nothing. With <strong>View
        and change</strong> they can add and remove reviewers and mentors, edit the wording on the Emails tab, and
        suspend or delete Members who hold no role at all (never an Admin, a Reviewer, a mentor or anyone seated at a table). Inviting a mentor or revoking a mentor&rsquo;s invitation is on
        <strong> Invitations</strong> (View and change), which has its own door: Invitations View with Team View. People who have not yet signed in stay on Invitations; they show on the Team lists only to someone who can also read Invitations.</li>
        <li>The organisation <strong>Overview</strong> is open to every member of staff; there is no key for it. The
        money on a programme&rsquo;s Overview opens with <strong>Spending View</strong> or <strong>Payments View</strong>. Customising either Overview
        (the organisation&rsquo;s, or a programme&rsquo;s) follows <strong>Settings Change</strong>.</li>
        <li><strong>Spending</strong> has View and View and change. Settings reads on View and writes on Change.</li>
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
};
