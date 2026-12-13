/** The Permissions-tab Q&As of the admin FAQ, moved out of `faq.tsx` whole when that file reached the
 *  600-line standard. Moves only: each Q&A is the text it was, in the same order; `FAQ` spreads this
 *  list in where they stood. */
import type { QA } from './types'

export const PERMISSIONS_FAQ: QA[] = [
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
]
