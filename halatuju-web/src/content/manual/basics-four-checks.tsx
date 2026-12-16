import type { ManualChapter } from './types'
import { INCOME_DOC_CURRENT_MONTHS } from '@/lib/incomeChecks'

/** Basics 2 — the four checks + colour code (lifted from the reviewer guide's step 3/4). */
export const basicsFourChecks: ManualChapter = {
  slug: 'basics-four-checks',
  title: 'The four checks',
  group: 'basics',
  blurb: 'The four facts every case turns on, and what the colours mean.',
  sections: [
    {
      anchor: 'the-four-facts',
      title: 'The four facts',
      body: (
        <>Every review comes down to <strong>four facts</strong>: <strong>Identity</strong>,
        <strong> Academic record</strong>, <strong>Pathway</strong> (their study plan or offer), and
        <strong> Income</strong> (within the gift&rsquo;s own income cut-off). The &ldquo;Verification verdict&rdquo; on a case shows what the system
        is confident about and what still needs a human eye.</>
      ),
      img: '/reviewer-guide/step3-checks.png',
      alt: 'The Verification verdict showing the four checks',
    },
    {
      anchor: 'the-colour-code',
      title: 'The colour code',
      body: (
        <>Each fact tile is colour-coded by how certain the evidence is:
          <ul className="mt-2 list-disc space-y-1 pl-5">
            <li><strong className="text-positive-700">Green — Certain.</strong> The documents back it up.</li>
            <li><strong className="text-info-700">Blue — Probable.</strong> Likely fine, but worth a glance.</li>
            <li><strong className="text-caution-700">Amber — Unsure.</strong> Needs a human judgement.</li>
            <li><strong className="text-critical-700">Red — Can&rsquo;t verify.</strong> The evidence is missing or
            unreadable — someone must act on it.</li>
            <li><strong className="text-critical-700">Red — Rule not met.</strong> A gift rule is broken (for example,
            income above the gift&rsquo;s income cut-off, a fully funded or overseas programme, a course that started outside the
            allowed years, or an offer that is not official). The card is always red, even when proof was found.</li>
          </ul>
          <span className="mt-2 block">Green tiles you can move past quickly; the real work is the
          <strong> amber</strong> and <strong>red</strong> ones. A red <em>Pathway</em> usually means no offer
          letter yet; an amber <em>Income</em> often means the STR proof isn&rsquo;t clearly approved. An STR page
          that only says <em>Permohonan Diterima</em> or <em>Dalam Proses</em> (incl. <em>Dalam Proses
          Kelulusan</em>) is not an approval: its Status chip is red, it fails like a SALINAN and the salary
          documents are judged instead. Such a page never replaces an STR already on file that is approved,
          rejected or amber (status unread), whoever it was uploaded for; an approved STR whose name or IC
          number matches a family member&rsquo;s IC card is kept even against a rejection or an unread page
          uploaded for another family member.
          Any other approved STR (someone outside the family, a parent whose IC is not uploaded yet, or a
          match found only through the birth certificate) holds
          no such place: the usual order decides (a dated page first, then the newest). A MySTR
          application details page (<em>Maklumat Pemohon</em> with age and address, and no status) fails too:
          it has no Type chip, and its Status chip is red, and the Checks panel gives the reason &ldquo;Not an STR approval page (no
          approval shown)&rdquo;. An amber
          <em> Academic</em> means a results document needs your eye: open it, and the Checks panel shows what
          the document says beside what the student entered.</span></>
      ),
    },
    {
      anchor: 'the-documents',
      title: 'The documents behind each check',
      body: (
        <>The documents the student uploaded sit under those same four facts, each with the system&rsquo;s
        reading and a status. Click to view a document, or <strong>Re-run</strong> to read it again. Re-run on a
        copy under <strong>Old / Replaced</strong> also compares it with the live copy for the same person and
        request, and keeps the better one (not for an offer letter, a salary slip or a copy marked as a sample:
        ask for those again). The
        system&rsquo;s reading is a <em>starting point, not the last word</em> — a person always decides.
        <br /><br />Each document carries one <strong>pill</strong>: <strong>Verified</strong> (every check is
        green), <strong>Check</strong> (something is amber and needs your eye), <strong>Problem</strong> (red:
        at least one check failed), or <strong>Unread</strong> (nothing could be checked yet). Each check on a
        document is a small chip with a symbol: a tick (&#10003;) is green, an exclamation mark (!) is amber and a
        cross (&#10005;) is red. A grey chip has no symbol: it means not checked yet, or nothing to compare. A plain value is the value shown with no colour. Document chips and the pill come from the server. The student screen still works out three things itself: the supporting-document chip, the genuineness note, and when the IC and SPM results cards fold into a green done summary. The officer screen works out none of them. When the server sends no chips, the officer screen shows a grey <strong>Unread</strong> pill and no chips, and the student screen shows no status apart from those three. Under the
        file name the drawer shows when the document was last read (for example &ldquo;read 25 Nov, 09:12&rdquo;;
        the year appears only when it is not this year) or &ldquo;not read yet&rdquo;. Open a document and the
        <strong> Checks</strong> panel beside it lists every check with the full read and upload times.
        <br /><br /><strong>Water and electricity bills</strong> carry four chips and a plain amount:
        <strong> Type</strong> (the right kind of bill),
        <strong> Name</strong>, <strong>Address</strong> and <strong>Date</strong>. The amount is a plain
        value with no colour. <strong>Name</strong> is green when the holder is the student or someone in the
        family, grey when the bill shows no name, and red when it is in an unrelated person&rsquo;s name.
        <strong> Address</strong> is green when it matches the application, red when it does not, and amber when
        it could not be checked. <strong>Date</strong> is green up to 3 months old, amber from 3 to 6 months
        (or when no date shows) and red over 6 months. The drawer shows the chips only, with no reason line:
        open the bill to see why. The <strong>Checks</strong> panel gives the reason under each amber or red
        chip, sets the bill beside the application (names and addresses appear only there), and lists the
        amount as a plain value, with the period only when it differs from the bill date.
        <br /><br /><strong>Salary slips, EPF statements and support documents</strong> follow the same pattern.
        A slip or EPF statement shows <strong>Type</strong>, <strong>Name</strong> and <strong>IC No</strong>,
        read against the IC on file for the same person; a slip adds <strong>Date</strong>. Name and IC No
        are green when they match and red when they do not. Grey means nothing was compared: a name or IC
        No was not read on one side, or there is no IC on file for that person. IC No is amber only when
        the whole document could not be read or reads as a different document, so an unreadable slip shows
        IC No amber but Name grey. When the document&rsquo;s own IC No was not read and the document itself
        was read, there is no IC No chip at all. A wrong type turns Name red, and IC No red when an IC No
        was read. A slip&rsquo;s <strong>Date</strong> is green when the pay period is within the last{' '}
        {INCOME_DOC_CURRENT_MONTHS} months and amber when it is older or no date shows; it is never red. An EPF statement date is shown as a plain value because nothing checks it. The slip
        amount, the EPF contribution and any copied value have no colour. If the amount looks misread, the
        amount chip is amber, and a support document that could not be read is amber.
        The drawer shows the chips only: open the document and the <strong>Checks</strong> panel gives the reason
        under each amber or red chip, sets the name and IC No on the document beside the IC on file, and lists the amount or
        contribution, balance, months averaged, statement date and address with their field names.
        <br /><br /><strong>A salary voucher</strong> is a small employer&rsquo;s payment voucher (for example
        <em> Baucar Gaji</em> or <em>Payment Voucher</em>) that pays a wage in place of a payslip. It is read as
        an <strong>informal slip</strong> when it names the person paid, a pay month, an amount and a wage paid
        (not a bonus, arrears, overtime or commission on its own): its Type chip is amber, never green, and the
        Checks panel says it is a payment voucher with no payslip layout, to be checked against the IC and the
        amount. Like every informal document it counts only when it has a letterhead (the issuing body) with a
        stamp, or a signature with a named approver; a government letterhead does not lift it out of that rule. A
        voucher for aid, a claim, a loan, an advance or another payment that is not a wage is not a salary slip: its
        Type chip is red. The one exception is a voucher headed as a wage voucher (<em>Baucar Gaji</em> or
        <em> Salary Voucher</em>) whose only odd line is a loan, advance or claim deduction: that still reads as an
        informal slip, so its Type chip is amber. Name, IC No and Date are read as on a payslip. When a voucher has several pages, the newest one decides
        the Date. A wage paid late (from the 16th of the next month) can be read as that next month, so check
        the month by eye, and ask for a proper payslip if you doubt it.
        <br /><br /><strong>An STR page</strong> shows up to five chips: <strong>Type</strong>,
        <strong> Name</strong>, <strong>IC No</strong>, <strong>Status</strong> and <strong>Year</strong>.
        Name and IC No are checked against the family&rsquo;s IC cards and read like the slip&rsquo;s: green for
        a match, red for a mismatch, grey when nothing could be compared. IC No appears only when a number was
        read. <strong>Status</strong> is green when an approval is shown, red when the page only says
        <em> Permohonan Diterima</em> or <em>Dalam Proses</em>, when the application was rejected, or when
        no approval is shown at all, amber when the status could not be read, and grey when the page is
        another year&rsquo;s. <strong>Year</strong> is green for this year&rsquo;s approval and amber when the
        page is older, is for a later year, does not prove this year (an approval with no date, or a
        dashboard) or its status could not be read; it is never red, and grey when there is no approval. A document
        that is not an STR page at all shows a red Type chip, with Name, IC No and Status red. The drawer shows
        the chips only: open the page and the <strong> Checks</strong> panel gives the reason under each amber or red chip (when
        the Type chip is red, its reason explains the chips it turns red), and sets the name and IC No on the page beside the IC on file for
        the family member it was checked against, with the status word and the year read.
        <br /><br /><strong>The student&rsquo;s own IC</strong> shows <strong>Type</strong> (only when the card may not be a
        genuine IC: amber when doubtful, red when it is another document), <strong>Name</strong> and <strong>IC No</strong>,
        read against the application. Each is green for a match, red for a mismatch and amber when the card could not be read
        (the student is asked to upload it again); Name is also amber for a partial match, and grey when nothing was read. A red Type
        turns Name and IC No red too. The address is a plain value on the student screen only.
        <strong> A parent&rsquo;s or guardian&rsquo;s IC</strong> shows <strong>Name</strong> and <strong>IC No</strong>, read
        against that person&rsquo;s income document: green for a match, grey when there is nothing to compare or when they
        do not agree (see the income document, which shows the red) and amber when the card could not be read. A card that looks like another family member&rsquo;s shows both
        amber with a reason line; the student sees &ldquo;We will check this for you&rdquo;. The drawer gives one reason line under each
        amber or red chip, with no names or numbers: open the card and the <strong>Checks</strong> panel shows them.
        <br /><br /><strong>A birth certificate</strong> shows <strong>Type</strong> (only when the page may not be a
        genuine birth certificate: amber when doubtful, red when it is another document), <strong>Child</strong>,{' '}
        <strong>Mother</strong> and <strong>Father</strong>. Each is green for a match, amber when it needs your eye
        (a spelling that differs, or an IC number one digit off), red for a mismatch and grey when there was nothing to
        compare: <strong>Father</strong> is grey when the certificate names no father. A certificate we could not read
        at all shows every name chip amber, with no single &ldquo;Could not read&rdquo; chip. A red Type turns Child,
        Mother and Father red, because nothing on a wrong document counts. A <strong>guardianship letter</strong> shows{' '}
        <strong>Guardian</strong> and <strong>Ward</strong> the same way, with no Type chip. The drawer shows no names:
        open the document and the <strong>Checks</strong> panel shows each name read off the document and what it was
        compared with: Mother and Guardian with the IC uploaded for them, Child with the student&rsquo;s name and IC
        number, Ward with the student&rsquo;s name, and Father with the student&rsquo;s name. It gives the reason under
        each amber or red chip.
        <br /><br /><strong>An offer letter</strong> shows <strong>Type</strong> (only when the letter may not be a genuine
        offer: amber when it looks unusual, red when it is not an offer letter from a public institution),{' '}
        <strong>Name</strong>, <strong>IC No</strong>, <strong>Pathway</strong> and <strong>Reporting date</strong>. Name
        and IC No are green for a match, amber when they need your eye or could not be read, and red only when they do
        not match. <strong>IC No</strong> is also amber when the letter was read but the student&rsquo;s profile has no IC
        to compare it with (so the pill reads <strong>Check</strong> unless another chip is red). It is grey, with no symbol, when the issuer prints no IC on its letters: that is
        not a fault. <strong>Pathway</strong> is green when the course is the student&rsquo;s choice, amber when it
        differs or when the letter replaces an earlier offer for another course (the Checks panel shows the course it
        switched from), grey when there is nothing to compare, and never red. A red Type turns Pathway and a Reporting date chip grey, and leaves Name and IC No with their own colours.
        <strong> Reporting date</strong> is green only when the letter carries an official registration summons;
        otherwise it is the plain date, and amber when the letter shows none. A letter not read yet shows Name, IC No, Pathway and Reporting date grey
        (a Type chip still shows once the genuineness check has spoken) and the pill reads <strong>Unread</strong> (<strong>Check</strong> when an amber Type chip shows); a red
        Type, or a Name or IC No mismatch, makes it <strong>Problem</strong>. The drawer
        shows no names, schools or addresses: open the document and the <strong>Checks</strong> panel shows the name and
        IC No on the letter, the course, the institution, who issued it, its date and its address, with the reason under
        each amber or red chip.
        <br /><br /><strong>Results slips, higher results, semester results and school-leaving certificates</strong>{' '}
        carry the academic chips. A results slip shows <strong>Name</strong>, <strong>Subjects</strong>,{' '}
        <strong>Results</strong> and the exam year (such as <strong>SPM 2025</strong>); a higher result (STPM,
        matriculation, foundation or diploma) shows <strong>Name</strong>, <strong>Qualification</strong>,{' '}
        <strong>CGPA</strong>, <strong>Results</strong> and the year (such as <strong>STPM 2025</strong>). Each is green when it matches the application, amber
        when it needs your eye (a part match, a grade to check by eye, or a page that could not be read), red when
        it does not match, and grey when there was nothing to compare. A <strong>Type</strong> chip comes first
        only when the document may not be genuine: amber when it looks doubtful, red when it is not a results
        document at all. A red Type turns the other chips red, because nothing on a wrong document counts; the year keeps its own colour in the drawer, and the Checks panel does not show it. A
        higher result uploaded on the SPM slot shows one red Type chip with Name and the year beside it; it turns nothing
        else red, so ask for the SPM slip. An amber Type whose Checks panel says &ldquo;Not the final result. The final one is
        still owed.&rdquo; means a final transcript is owed: ask for it. A semester result shows <strong>Name</strong> and{' '}
        <strong>IC No</strong>; its CGPA is a plain value with no colour, because nothing checks it. A newer read also says why a blank is blank
        (amber <strong>Not on this page</strong>; grey when the institution never prints the IC, or the CGPA); an
        officer-only amber CGPA, &ldquo;May not be the latest semester&rdquo;, in two cases (a file of more than one page
        where the CGPA came from page 1, and a file of more than four pages, where the reader did not see every
        page: check the latest semester); an officer-only <strong>Institution</strong> chip; and a red <strong>Type</strong> when it is not a semester result,
        when the student is asked for the right slip again. A
        school-leaving certificate shows <strong>School</strong>, <strong>Name</strong>, <strong>IC No</strong>{' '}
        and <strong>Behaviour</strong>: good is green, a concern is amber, bad is red, and a rating the system
        could not place is amber. The drawer shows no names: open the document and the{' '}
        <strong>Checks</strong> panel sets the name, IC No and school on the document beside the application,
        and lists the subjects not entered, the subjects not on the document and the grades that differ.
        The school-leaving notes (activities) are read there too. The AI&rsquo;s notes on any document are not
        written on the drawer row: a small grey note icon with a count shows instead. Open the document to read
        them under <strong>AI notes</strong> in the Checks panel.</>
      ),
      img: '/reviewer-guide/step4-documents.png',
      alt: 'A student document opened for viewing',
    },
  ],
}
