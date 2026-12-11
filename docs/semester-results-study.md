# Reading semester results: study

Status: **evidence complete (parts 1 and 2); method reviewed by the OCR lane in 3 rounds, review closed with no open must-fix; method APPROVED by the owner on 1 Dec 2026 (choices 1a, 2a, 3a, 4a, 5a; see 3.6).** The build has not started. It is its own sprint, after the trains of 1 Dec 2026 and after the Check 2 asks work, and it starts only on the lead's go.

This file holds no personal data. A document is named only by its corpus doc id. Institution names are not personal data.

## Why this study exists

An owner phone check on a case failed. The semester result slip was a crop of the grade table. It had no institution name or logo, and no student name or IC number. The officer's drawer said Name / IC "Could not be read". That is wrong: the details are **absent** from the page, not unreadable. The owner asked us to compare all semester results we hold and to find a method to read them properly.

Scope: `semester_result` documents and non-STPM `higher_results` documents (transcripts, mini transcripts, matriculation, diploma, semester slips). STPM slips are out of scope: MPM issues them and they print no institution by design.

## Part 1. Local corpus census (1 Dec 2026)

Source: the local eval corpus (`halatuju_api/apps/scholarship/eval/`, gitignored data). Code read at `4124875f3`. Rules kept: read-only, no network, no live database, no paid calls, no document read again. Images were opened only inside a short-lived agent, which recorded layout facts only.

### 1.1 Corpus size

| Measure | semester_result | higher_results, non-STPM |
|---|---|---|
| Documents in the local corpus | **0** | 100 (from 153 snapshots; 44 STPM and 9 SPM/SVM left out) |
| With a stored read (`vision_fields`) | 0 | 100 |
| With an image or PDF | 0 | 91 (64 also have stored OCR text) |
| With a human label (ground truth) | 0 | 0 |
| Live scale, for comparison (Part 2) | 55 current rows, 47 of them in scope | about 290 |

**Verdict: the local corpus is too thin.** It holds none of the live semester results. Only 8 of the 100 in-scope documents have a semester-slip title, at 1 to 4 per institution. The corpus is rich only for full transcripts.

### 1.2 Layout groups

Counts by title, from stored reads of all 100 documents: transcript 75, mini transcript 8, semester slip 8, unclear 9. There are 28 distinct institution strings: matriculation colleges about 45, polytechnics about 30, UiTM 9, other universities and colleges about 15.

Layout facts from the 8 images that were looked at:

| Group | Seen | Institution | Logo | Name | IC | Matric / student no | Semester | Grade table | GPA / CGPA | Stamp / QR |
|---|---|---|---|---|---|---|---|---|---|---|
| Matriculation semester slip (official, ministry crest) | 2 | printed | crest | yes | yes | yes | yes | yes | both | stamp |
| Matriculation portal screenshot | 1 | printed as text | none | yes | yes | yes | yes, two semesters in one file | yes | both | none |
| Public university official slip (three universities) | 3 | printed | yes | yes | yes | yes | yes | yes | yes | stamp; QR on one |
| Vocational college slip, phone photo turned 90 degrees | 1 | printed | crest | yes | yes | no | yes | yes | yes | stamp, signature |
| Mini transcript, plain text, **no header** | 1 (8 in corpus) | **absent** | none | yes | yes | student no | per session | yes | CGPA | none ("computer generated") |
| Full transcripts (75 documents) | 0 | not judged | not judged | not judged | not judged | not judged | not judged | not judged | not judged | not judged |

### 1.3 What we read today

Stored reads, all 100 documents: name not blank 99; institution not blank 93; CGPA not blank 94; IC stored 6.

Checked against the page, 8 documents only (92 are not judged):

| Field | Printed | Read right | Printed but blank or wrong | Truly absent |
|---|---|---|---|---|
| Institution | 7 | 6 | **1** (doc a161: printed, stored blank) | 1 (doc a392: blank is correct) |
| Name | 8 | stored on 8; values not compared | not judged | 0 |
| IC | 8 | **0 stored** | 8 | 0 |
| Matric / student no | 7 | not a read field | not applicable | 1 |
| Semester label | 8 | no such field for higher_results | not applicable | 0 |
| CGPA | 8 | stored on 7; values not compared | **1** (doc a161) | 0 |

Notes:

- IC is printed on almost every document (a 12-digit pattern is in the OCR text of 56 of 64 documents). It is not stored, because the `higher_results` read has no IC field.
- **Absent but shown as unreadable:** measured on 1 of 8 (institution on doc a392). Three mini transcripts (a392, a399, a422) have a blank institution; only a392 was confirmed on the page.
- The owner's layout (a cropped grade table with no name and no IC) is **not in the local corpus**. Name and IC behaviour for `semester_result` could not be measured locally.
- Name and CGPA **values** were not compared with the page. That check needs personal data and was not done.

### 1.4 Where "absent" becomes "Could not be read"

1. The read. `vision/schemas.py:195`: the `semester_result` fields are name, nric, institution, programme, semester, cgpa. `higher_results.py:38`: the `higher_results` fields are candidate_name, exam, cgpa, cgpa_label, institution. There is no IC field.
2. The warning is dropped. `vision/sanitize.py:154-170`: for `semester_result`, any warning that says missing / not printed / not found / unclear / absent and names one of the fields is removed before the read is stored. So the AI's "not printed" signal is lost at store time.
3. The check. `academic_engine.py:693` (`semester_check`) returns name, IC and CGPA only. It gives `no_ref` when either side is blank. It does not use the institution.
4. The chip. `doc_chips_academic.py:189` (`_id_row`): `no_ref` with a blank value becomes amber with the reason `unreadable`. **This is the point where absent and unreadable become one.**
5. The words. `halatuju-web/src/app/admin/scholarship/[id]/view/docChipRow.tsx:155-157` maps the reason to `docsDrawer.reason.acadUnreadable`: "Could not be read." (`src/messages/en.json`, with Malay and Tamil twins). On the student side the same reason asks for a new upload (`doc_chips_academic.py:326`).
6. Genuineness. `genuineness/stpm_doc.py:147` scores a `semester_result` only when the page has an STPM mark. Matriculation and polytechnic pages are scored only in the `higher_results` slot.

Parts we could reuse:

- `higher_results.py:125-143` (`_is_institution_noise`): already treats "institution not printed" as normal, but only for STPM reads.
- `doc_chips_academic.py` `_kind_row`: an amber "kind unknown" state.
- Offer letters in `vision/sanitize.py`: optional fields that are absent are treated as noise, not as a fault.
- The eval README's `blank_correct` score for offer letters (the field is not printed and was not read): the closest existing measure of "absent, and we said so".

### 1.5 Surprises and risks for any method

1. **Blank does not prove absent.** Doc a161 prints the institution and the CGPA, but both are stored blank. Blank can be a read miss.
2. One institution can have several layouts: an official PDF slip, a phone photo of a slip, and a portal screenshot.
3. One file can hold two semesters, so "the CGPA" is not one number.
4. Some files have two pages, with the stamp, signature or grade key on page 2 only.
5. The same kind of page can sit in either slot (`semester_result` or `higher_results`). A method must not assume the slot.
6. IC is printed but not read for `higher_results`, so a rule cannot use the stored read to say "no IC on the page".
7. Some documents come from private institutions. HalaTuju funds public courses only.
8. Phone photos can be turned 90 degrees.

### 1.6 What is still unknown

- Per-institution layouts and accuracy for the live semester results (Part 2 gives the stored reads, not the pages).
- How often a field is absent but shown as unreadable on semester results.
- The live spread of institutions.
- The layouts of the 92 local documents that were not looked at.
- Whether stored names and CGPAs are correct.

## Part 2. Live evidence

### 2.1 Read 1: stored reads (1 Dec 2026)

The lead ran one read-only query on `applicant_documents`. Filter: current rows only (`superseded_at IS NULL`), with a stored read; `semester_result`, or `higher_results` whose exam title is not STPM. It returned doc ids, the stored institution string, and blank / not blank flags for name, IC and CGPA. No names, IC numbers, student numbers or grades left the database. The numbers below are doc ids.

An earlier count of 70 semester results included replaced copies. The current rows are fewer.

**semester_result: 55 current rows.** 8 are STPM semester slips (institution read as Majlis Peperiksaan Malaysia). They are kept as a separate group and are out of scope. **47 are in scope.**

| Institution as stored | Docs | Name blank | IC blank | CGPA blank |
|---|---|---|---|---|
| Universiti Malaysia Sabah | 13 | 0 | 4 (4742, 5264, 6664, 4844) | 2 (4844, 4996) |
| (blank) | 7 | 3 (2383, 9264, 9265) | 5 (2383, 9264, 9265, 1971, 3807) | 2 (2383, 9264) |
| Universiti Malaya | 6 | 0 | 0 | 1 (8243) |
| Universiti Teknologi MARA | 6 | 0 | 0 | 1 (5511) |
| Sultan Idris Education University | 4 | 0 | 0 | 0 |
| Politeknik Kota Kinabalu | 2 | 0 | 0 | 0 |
| Institut Pendidikan Guru Kampus Keningau | 2 | 0 | 0 | 0 |
| Universiti Utara Malaysia | 1 | 0 | 1 (1780) | 1 (1780) |
| Universiti Malaysia Pahang Al-Sultan Abdullah | 1 | 0 | 1 (2661) | 0 |
| Universiti Malaysia Terengganu | 1 | 0 | 1 (10247) | 1 (10247) |
| Politeknik Sandakan Sabah | 1 | 0 | 0 | 0 |
| Universiti Putra Malaysia | 1 | 0 | 0 | 0 |
| Universiti Sains Malaysia | 1 | 0 | 0 | 0 |
| Universiti Teknologi Malaysia | 1 | 0 | 0 | 0 |
| **All in scope** | **47** | **3** | **12** | **8** |

Stored or blank, for these 47:

| Field | Stored | Blank | What the officer sees for a blank today |
|---|---|---|---|
| Institution | 40 | 7 | Nothing. The institution is not shown at all. |
| Name | 44 | 3 | "Could not be read." (section 1.4, step 4) |
| IC | 35 | 12 | "Could not be read." (section 1.4, step 4) |
| CGPA | 39 | 8 | A plain value row; how a blank shows was not checked. |

- 17 of the 47 documents have at least one of the four fields blank.
- 3 documents have no name and no IC (2383, 9264, 9265). These match the owner's case: the page is probably a crop with no header.
- 2 documents have a blank institution but name, IC and CGPA all stored (1311, 7097). The page probably has no header (like the mini transcripts in Part 1), or the institution is a read miss. The stored read cannot say which.
- Universiti Malaysia Sabah has a blank IC on 4 of 13. Either one of its layouts prints no IC, or the read misses it. The stored read cannot say which.

**higher_results, not STPM: about 290 current rows.**

- About 95 institution strings. The same institution appears under several spellings (Malay name, English name, or both).
- Largest groups: matriculation colleges, polytechnics, then universities, vocational colleges and others. Some are private institutions.
- Almost all have a name and a CGPA stored. IC is stored on about 20 only, because this read has no IC field. A blank IC here means "not asked", not "absent".
- Blank institution: 9 documents. 7 have name and CGPA (3021, 4002, 4251, 4462, 6986, 8989, 10654). 2 have neither (6995, 10533).
- No name stored: 3 (6995, 10533, 5233). No CGPA stored: 9 (9658, 5836, 6503, 8655, 8676, 5185, 10404, 6995, 10533).

**Blank institution outside STPM: 16 documents in total** (7 semester results, 9 higher results).

### 2.2 What Read 1 cannot tell us

A blank stored value has two possible causes: the detail is not printed (absent), or it is printed and we missed it (a read miss). Part 1 found both in the local corpus. The AI's "not printed" warnings would tell them apart, but they are dropped before the read is stored (section 1.4, step 2). So **no stored data can measure how often "absent" is shown as "Could not be read"**. Only the page can.

Upper limits from Read 1, semester results in scope: name at most 3 of 47, IC at most 12 of 47, CGPA at most 8 of 47.

### 2.3 Read 2: a look at the pages (done, 1 Dec 2026)

The owner said yes. The lead fetched 36 documents read-only by doc id (current versions). Three short-lived agents looked at the pages. They recorded layout facts only (what is printed: institution, logo, name, IC, student number, semester, grade table, GPA / CGPA, stamp or QR; and whether the page is a crop, a screenshot, a photo or a full page). They wrote no personal values anywhere. There were no paid calls, and no document was read again by the AI. PDF pages were turned into pictures on the local machine only. The fetched files and the pictures are deleted after this write-up.

Limit of this look: a verdict of "read" means the detail is printed and a value is stored. Nobody compared the stored value with the printed value. So a wrong stored value is not measured here.

| Why | Doc ids | Count |
|---|---|---|
| Semester result, blank institution | 2383, 9264, 9265, 1971, 3807, 1311, 7097 | 7 |
| Semester result, blank IC (institution stored) | 4742, 5264, 6664, 4844, 1780, 2661, 10247 | 7 |
| Semester result, blank CGPA only | 8243, 4996, 5511 | 3 |
| Semester result, all fields stored: one per institution, as the normal layout | 3149, 5110, 4418, 6594, 3397, 3515, 8622, 8010, 5519, 9020 | 10 |
| Higher results (not STPM), blank institution | 3021, 4002, 4251, 4462, 6986, 8989, 10654, 6995, 10533 | 9 |
| **Total** | | **36** |

All 36 were seen: 27 semester results (all in scope) and 9 higher results.

#### 2.3.1 What each blank really is (semester results, 47 in scope)

Every one of the 17 semester results with a blank field was seen. So these counts cover the whole live group, not a sample.

| Field | Blank | Printed but missed (read miss) | Not printed (absent) |
|---|---|---|---|
| Institution | 7 | 3 (9264, 7097, 3807) | 4 (2383, 9265, 1971, 1311) |
| Name | 3 | 1 (9264) | 2 (2383, 9265) |
| IC | 12 | 6 (9264, 3807, 4742, 5264, 6664, 4844) | 6 (2383, 9265, 1971, 1780, 2661, 10247) |
| CGPA | 8 | 3 (9264, 4844, 10247) | 5 (2383, 1780, 8243, 4996, 5511) |
| **Total** | **30** | **13** | **17** |

**17 of 30 blank fields are absent, not unreadable.** For name and IC, the two rows that say "Could not be read" today (section 1.4): 8 of 15 blanks are absent. So the message is wrong about half the time.

Read accuracy per field, as "printed on the page, and a value is stored":

| Field | Printed on | Read | Rate |
|---|---|---|---|
| Institution | 43 | 40 | 93% |
| Name | 45 | 44 | 98% |
| IC | 41 | 35 | 85% |
| CGPA | 42 | 39 | 93% |

Assumption: the 20 semester results that were not seen have all four fields stored, and we count them as printed. In the 27 seen, a stored value was always printed on the page (0 cases of a stored value with nothing printed).

#### 2.3.2 Why a detail is absent: four causes

| Cause | Docs | What is missing |
|---|---|---|
| The file is not a result | 1780 (offer letter), 4996 (exam timetable slip), 5511 (exam registration slip), 2383 (a typed sentence that says the exam has not happened) | No grades, no CGPA; some have no IC |
| A real result that does not print the detail | 2661 (UMPSA), 10247 (UMT): no IC on the layout. 8243 (UM medicine, stage result): no GPA or CGPA; the notes say CGPA is set at graduation | IC, or CGPA |
| A capture of an app or portal screen that does not name the institution | 1971 (app screen, also no IC), 1311 (portal screenshot; only the cut-off end of a URL) | Institution |
| A crop of the grade table | 9265 | Institution, name, IC |

The last row is the kind of file that failed the owner's phone check. In the 47 it is one file. The more common problem is the first row: 4 of 47 files in the semester result slot are not results at all.

#### 2.3.3 Why a printed detail is missed

- **UMS "Examination Result for Semester", IC (4742, 5264, 6664, 4844).** The IC is printed in full, with the label "IC/PASSPORT NO", in a two-column header block. All four files have 3 pages for each semester. The same layout and label is read on 3149, which is a one-page capture. So the layout alone is not the cause; the multi-page file may be. The 7 other UMS results with all fields stored were not seen.
- **Institution only inside a picture (9264 and 7097 UKM; 3807 UMS "General Report").** The name is in the logo image and a watermark. There is no line of text with the name.
- **Same layout, different result (UKM).** 9264 lost all four fields on a clean page. 7097 has the same layout and lost only the institution. The reader is not steady on this layout. Also the UKM name line has no label, and the cumulative figure sits under "PNG" in a "KUMULATIF" row with no "PNGK" label.
- **CGPA (9264, 4844, 10247).** 4844 holds two semesters in one file; the latest CGPA is on page 4 of 6. 10247 prints PNGK in a summary box; its text layer is garbled, so only the page picture can be read.

#### 2.3.4 What a normal slip prints (10 files, one per institution)

Institutions seen: UMS, UM, UiTM, UPSI, UPM, USM, UTM, Politeknik Kota Kinabalu, Politeknik Sandakan, IPG Kampus Keningau.

The common minimum, on all 10:

1. The institution on page 1, as a crest or logo, as a line of text, or both.
2. The student name, a full IC number and a student number.
3. A programme and a semester or session label.
4. A table of course grades.
5. A cumulative average (most also print the semester average).

Where they differ:

| Item | Forms seen |
|---|---|
| IC label | IC/PASSPORT NO, NRIC/Passport No, Identitiy Card No (as printed), No. K/Pengenalan, NO.KP, NO. KAD PENGENALAN, IC/ISID NO., Identification No. |
| Student number label | STUDENT NO, Student No, Registration No, No. Pendaftaran, NO.PEND, ANGKA GILIRAN, NO. MATRIK, MATRIC NO., or no label (USM) |
| Name label | Name, NAMA, NAMA PELAJAR, Nama / Name, or no label (USM: an address-style block) |
| Cumulative average label | CGPA, CUMMULATIVE (CGPA), PNGK, PNGK / CGPA, HPNM, PURATA NILAI GRED TERKUMPUL, "All Sem", a second "Grade Point Average" row (UiTM portal) |
| Pages | 1 to 4. Later pages hold a grade key, a second semester, or a stamp |
| Capture | Official PDF, scan-app export, portal screenshot |
| Trust marks | 6 of 10 print a "computer generated, no signature" line. Only 1 of 10 has a QR code, a signature and a seal (UM). 1 has a stamp, on page 2 only (UPSI). Watermarks and site URLs are common |

So a stamp or a QR code cannot be the test for "genuine": most real slips have none.

The stored institution text does not always match the printed form. UM prints the Malay name; the stored text is English. IPG stores the campus line, not the top line. A method that matches by institution name needs a list of known forms.

#### 2.3.5 Higher results with a blank institution (9 files)

| Group | Docs | Finding |
|---|---|---|
| "Academic Mini Transcript" with no header | 4002, 4251, 4462, 6986, 8989, 10654 | The blank is correct. The page prints a Faculty line only: no university name, logo, URL, stamp or QR. Name and CGPA are printed and stored. It looks like UiTM by indirect clues (faculty names, course code style), but the page does not prove it |
| STPM slip, cropped | 3021 | The header is cut off. The exam board shows only as a watermark. Blank is correct. This is an STPM file that our "not STPM" filter let through |
| STPM slip, full page | 6995 | Name and PNGK are printed but stored blank: a read miss. Also an STPM file that the filter let through |
| Matriculation transcript and certificate in one file | 10533 | Institution, name and CGPA are all printed, on both pages, and all stored blank: a read miss |

All 9 print a full IC number. The higher results read does not ask for the IC, so it is never checked there.

#### 2.3.6 Other facts a method must handle

- 9020 (UTM): page 1 carries a red note "For reference only, not an OFFICIAL result slip". Page 2 is a bare strip of a portal screen with no institution, name or IC. Every field is stored, so today this file looks normal.
- 3149 (UMS): the footer says page 1 of 3. Only page 1 was uploaded.
- More than one CGPA in a file: 3807 prints 5 semesters and one block twice; 4844 and 5110 hold 2 semesters; 5519 has one semester per page. A method needs a rule for which figure to take.
- At least six files of the 27 are screen captures of a portal or an app. They are common and most are complete, so "screenshot" alone is not a reason to refuse.

## Part 3. Method

Written 1 Dec 2026, from parts 1 and 2 and the code at the same commit. Revised the same day after OCR review round 1 (findings M1 to M6, each checked against the code). Nothing here is built.

### 3.0 The method in one paragraph

Read every semester result the same way, by looking at page 1 at high detail with its text (not the text alone), and make the reader say, for each key detail, one of three things: **read**, **printed but not legible**, or **not printed on this page**. Keep that answer when the read is stored. Then the officer and the student see one of five plain states instead of one "Could not be read": read, could not be read, not on this page, not printed by this institution, or not a semester result. A page that shows neither where it is from nor whose it is gets its own amber flag. The method does **not** prove a slip genuine (3.9).

### 3.1 A code fact the evidence points to

Decision: **read the semester result from the page image, like the higher results, not from text alone.**

Today a semester result goes through `vision/field_extraction.py` `_read_labelled_doc`: the page is turned into text (a PDF's own text layer, or Cloud Vision OCR), and the AI reads **that text only** (`vision/gemini_read.py` `extract_document_fields`, text branch, first 6,000 characters). `doc_parse.py` has no semester rule, so it always falls to the AI. This fits the read misses in 2.3.3 (likely causes, not measured one by one):

| Read miss (2.3.3) | Why a text-only read misses it |
|---|---|
| Institution only in a logo or watermark (9264, 7097, 3807) | A logo has no text |
| UMS IC in a two-column header (4742, 5264, 6664, 4844) | Flattened text puts all labels first, then all values |
| UMT CGPA (10247) | The PDF text layer is garbled; only the picture is clear |
| UMS CGPA on page 4 of 6 (4844) | May fall past the 6,000-character cut |

A crop, a portal screen or a missing logo can only be judged from the picture. Two more facts:

- `_read_labelled_doc` does not run `_empty_answer_failed`, which the slip and higher-results reads do (`field_extraction.py` lines 220, 251).
- The higher results image read sends **page 1 only**: `gemini_read._as_image_for_gemini` turns a PDF into its first page (lines 61-70). This matters for 10533 (two pages) and for any later IC work on higher results.

**The model to copy is the offer reader 2.1.0, not "many pages in one call".** Its adversarial review (H1, `offer_reader.py` lines 29-36) found that in a call with more than one image, each image falls back to 258 tokens (a low-detail view), and name and IC got worse on 4 letters each, none better. So the offer reader sends **page 1 alone at `MEDIA_RESOLUTION_HIGH`** (line 158) with page 1's text layer, and pages 2-3 go in a **second call** at default detail only when page 1 left a later field blank; page 1 always wins (lines 381-386, 423-435).

### 3.2 How to read each group

Decision: **one reader for all layouts, with a list of label forms. No per-institution templates.**

Why: 14 institutions in 47 files, several layouts per institution (portal, PDF, photo), and no group bigger than 13. Templates would cover few files each and break when a portal changes. The one exception is a short, owner-approved list of institutions whose slips print no IC (3.3).

What the reader is asked for (new `semester_result` schema in `vision/schemas.py`, hint in `_DOC_HINTS['semester_result']`):

Every new key that says how the page was read starts `semester_`, so it can never clash with a field of another type (`income_support_doc` already has a real `kind` field, `schemas.py` line 185, and `BOOKKEEPING_FIELDS` is shared by every type).

| Item | Value key | State key (closed list) |
|---|---|---|
| Student name | `name` (as today) | `semester_name_state`: `read` / `not_legible` / `not_printed` |
| IC number | `nric` (as today), 12 digits | `semester_nric_state`: same three |
| Student number | `student_no` (new, display only) | `semester_student_no_state`: same three |
| Institution | `institution` (as today), from text **or** the logo / crest wordmark | `semester_institution_state`: `text` / `logo_only` / `not_legible` / `not_printed` |
| CGPA | `cgpa` (as today) | `semester_cgpa_state`: `read` / `not_legible` / `not_printed` |
| CGPA label | `semester_cgpa_label`: as printed (PNGK, HPNM, CGPA ...) | none |
| CGPA term | `semester_cgpa_term`: the semester or session the figure belongs to | none |
| Document kind | `semester_doc_kind`: `semester_result`, `stage_or_year_result`, `transcript`, `exam_slip`, `registration_slip`, `offer_letter`, `other_document`, `not_a_document` | none |
| Capture | `semester_capture`: `document`, `screen_capture`, `photo` | none |
| Cut off | `semester_cut_off`: `yes` if the header or student details are cut off | none |
| Programme, semester | as today | none |

The hint lists the label forms seen in 2.3.4 (IC: IC/PASSPORT NO, NRIC/Passport No, No. K/Pengenalan, NO.KP, IC/ISID NO., Identification No. ...; cumulative: CGPA, PNGK, HPNM, PURATA NILAI GRED TERKUMPUL, "All Sem", a KUMULATIF row under a PNG column, a second Grade Point Average row). It also says: a name may sit unlabelled at the top of an address block (UKM, USM); and "not printed" means it is not anywhere on the pages in that call, including the logo.

**Which CGPA.** The cumulative figure of the **latest** semester or session in the file. A repeated block (3807) counts once. A semester-only average (PNGS, GPA, PNM) is never the CGPA. If no cumulative figure is printed (a stage result, a first-semester slip), the state is `not_printed`.

**Pages (as the offer reader 2.1.0).** Call 1: **page 1 alone at high detail**, with page 1's text layer. It reads everything, and name, IC, student number, institution, kind and capture come **only** from page 1. Call 2: pages 2 to 4 at default detail, made **only** when page 1 left the CGPA (or programme / semester) blank or not legible; it fills only those blanks, and page 1 always wins. Known limit: a file holding two slips (4844) gets page 1's CGPA when page 1 prints one, not the latest. 1 file of 27 seen; not measured further.

**Guards after the read** go in a new semester helper (for example `vision/semester_read.py`), **not** in `sanitize._sanitize_extracted_fields` or `_drop_expected_warnings`: both are pinned by the offer reader's version lock (`model_registry.py` lines 129-130), so editing them forces an `OFFER_READER_VERSION` bump.

- A state of `read` with a blank value becomes `not_legible`.
- A value with a state of `not_printed` keeps the value and becomes `read`.
- An IC that is not 12 digits after clean-up is blanked and becomes `not_legible`.
- Every `semester_*` key joins `vision/judge.py` `BOOKKEEPING_FIELDS`, so none makes an empty read count as filled.
- The new branch runs `_empty_answer_failed` like the slip and higher-results reads, **with one exception**: a read whose `semester_doc_kind` is a wrong kind keeps its kind, so Rule 2 (3.4) can fire (2383 has every other field blank). See the reader table in 3.3 for what a failed read does today.

**Reader version.** A new `SEMESTER_READER_VERSION` is stamped on each read, and registered in `model_registry.MODELS` with its files and pins (or the test in `tests/test_model_versions.py` lines 476-498 fails).

### 3.3 How to tell absent from unreadable, end to end

Decision: **carry the reader's state all the way to the screen. Old reads with no state keep today's words.**

| Step | File and function | Change |
|---|---|---|
| Read | `vision/schemas.py` (`_FIELD_SCHEMAS['semester_result']`, `_DOC_HINTS`); `vision/field_extraction.py` (a semester branch in the dispatcher, beside `_read_higher_results`); the new semester helper | The schema, pages and guards in 3.2 |
| Store | `vision/sanitize.py` `_drop_expected_warnings` (not edited) | It keeps dropping the free-text "missing" warnings (noise to the officer). The signal now travels in the `semester_*` keys, stored with the read |
| Engine | `academic_engine.py` `semester_check` | New statuses beside `no_ref` (below); also serve `institution`, `institution_status`, `kind_status`, `cgpa_status` |
| Chip | `doc_chips_academic.py` `_id_row`, `semester_rows`, `_plain_rows`, `type_rows`, `student_action` | New reasons; a Type row for a wrong document; an Institution row; CGPA shown even when blank |
| Officer words | `halatuju-web/.../view/docChipRow.tsx` `ACADEMIC_REASON_WORDS`; `src/messages/en.json` `docsDrawer.reason.*` | New keys (3.5). Malay and Tamil twins in the same change as the chips, not later |
| Student words | `halatuju-web/src/components/ScholarshipDocuments/checklists.tsx` `academicActionKey`; `en.json` | New action lines (3.5) |

New engine statuses for name and IC (`name_status`, `nric_status`). `no_ref` stays for "the student's own profile has no value".

| Status | When | Chip |
|---|---|---|
| `no_ref` (unchanged) | a blank with no state: every old read | as today |
| `not_legible` | state `not_legible` | amber, reason `unreadable` (today's words) |
| `not_on_page` | state `not_printed` | amber, reason `not_on_page` |
| `not_printed` | IC only: state `not_printed` **and** the institution read is on the no-IC list | grey, reason `not_printed` |

**Why a list, not the reader's word alone, for the grey state.** A grey "not printed" asks nothing of anyone. If the reader wrongly says "not printed" for a printed IC (the UMS layout, 2.3.3), a grey chip would hide it. So grey needs both the reader's word and an owner-approved list: today **UMPSA and UMT** (2661, 10247). It follows the offer letter rule (OCR-13) but is a **separate semester list** in the semester helper, not a reuse of `offer_exact.ISSUER_PRINTS_NO_IC`, which the verdict engine's version lock pins (`model_registry.py` line 70). The list matches known name forms, because the stored name does not always match the printed one (2.3.4). Every other "not printed" is amber `not_on_page`: true whatever the cause, and it still sends a person to look.

**Every reader of a semester read, and what the build must do** (checked in code, 1 Dec). Most read `student_verdict`, not `semester_check`.

| Reader | Reads | Moved by the method? | Build must |
|---|---|---|---|
| `resolution_doc_match._academic_doc` (lines 164-172, 225) via `resolution.doc_match_verdict` (line 349) | `student_verdict`: blank or `review_manually` holds; `wrong_doc` holds as unreadable; **anything else, `unreadable` included, falls through to `ok`** | Yes, if `_empty_answer_failed` turns today's all-blank `wrong_doc` into `unreadable`: that read would then resolve the request | Hold `unreadable` for `semester_result` **only** before using `_empty_answer_failed`: the same function serves `school_leaving_cert` (line 224), which must not move. OCR confirmed the fall-through is live today: a semester upload with no OCR text already stores `unreadable` (`field_extraction.py` lines 313-315, 338) and already clears the request. `resolution_doc_match` is not pinned in `model_registry.py`, so the hold forces no version bump. Choice 5 also moves it |
| `income_engine.occupation._has_read_doc` (lines 132-143) → `epf_evidence.semester_result_gap` (23-42) → the `semester_result_missing` ask (`check2_queries.py` 135, 404-405; `check2_deferred.py` 41) | `student_verdict == 'ok'` | Only through choice 5. Today a wrong document with any field filled is `ok` and clears the ask | Follow choice 5 |
| `promotion.doc_quality` (lines 72-105) | `doc_match_verdict == 'ok'`, then `_slip_completeness` (count of name / nric / cgpa filled) | Yes, when a re-read fills or blanks a field | Keep counting values, not states |
| `services/read_retry.py` line 53 | retries a failed `semester_result` read within 72 hours | Possibly: more reads may now fail | None for an empty answer: it is never retried. `EMPTY_ANSWER` (`read_errors.py` line 33) is not a service-error prefix (lines 23-24), and `read_retry` picks only service errors (lines 68-72). Checked by OCR |
| `serializers/documents.py` `get_semester_check` (365-370); `doc_chips_academic`; `doc_chips_student` (line 56) | `semester_check` | Yes | The new statuses and keys (3.3, 3.5) |
| Web `cockpitDocFacts.ts` lines 257-268 | `name_status`, `nric_status`: anything but `match` / `partial` is **red** | Yes: every new status would show red | Map `not_legible` / `not_on_page` amber, `not_printed` grey; old reads still serve `no_ref`, so they look as today |
| Web `academicChecks.ts` lines 141-148 | name, IC, CGPA, **no wrong-document cap** | Yes, for Rule 2 | Add the cap |
| Web `admin-api/documents.ts` line 82 (`SemesterCheck`); `en` / `ms` / `ta.json` line 1771 (`semesterCheck`: name, IC, CGPA only) | types and labels | Yes | New keys and labels |
| The decided-case fingerprint (`verdict_context`) | the whole `vision_fields` | Yes, by any re-read | 3.7 |
| Genuineness (`vision/authenticity.py` lines 85-97) | scores a semester result only when it is an STPM page, by text | No | Nothing |

### 3.4 "Cannot tell where it is from" and the wrong document

**Rule 1: institution not shown.** The institution state is `not_printed`: no name as text and no wordmark in a logo, crest or watermark, on page 1. An exam board (Majlis Peperiksaan Malaysia on an STPM slip) counts as shown. Not used as a test: stamp, QR, signature, screenshot, URL, or indirect clues such as faculty names. Most real slips have no stamp or QR (2.3.4), screenshots are common and mostly complete (2.3.6), and a guess such as "looks like UiTM" is never stored.

| Case | Test | Officer | Student |
|---|---|---|---|
| Institution not shown, name and IC read | Rule 1, and name and IC both `read` | Institution row amber: "Institution not shown on this page." | Nothing new (no Institution chip for the student) |
| **Cannot tell where it is from or whose it is** | Rule 1, and name or IC is `not_on_page` | Institution row amber: "Cannot tell where this is from or whose it is." Name / IC rows amber as in 3.3 | Name / IC amber, action: upload the full slip |

The header-less "Academic Mini Transcript" (6 files, higher results slot) prints name and IC, so it would fall in the first case: an officer note, no ask of the student, who cannot get a header that the template does not print. The owner's crop (9265) and the app screen (1971) fall in the second.

**Rule 2: not a semester result.** The document kind is `exam_slip`, `registration_slip`, `offer_letter`, `other_document` or `not_a_document`, **and** no CGPA was read. The second test protects a real result that the reader mislabels. Then: a red Type row with the existing word `not_semester_result` ("Not a semester result.", already in `docChipRow.tsx` `NOT_TYPE` and `en.json`, but never served for this type today: `type_rows` returns nothing for `semester_result`). Name and IC are capped with the existing "Not checked: wrong document." The student is asked for the right document.

Rule 2 on its own changes chips and words only: the read stays `student_verdict = 'ok'` (a field is filled), so a wrong document **still clears the "semester result missing" ask** (3.3 reader table). Whether Rule 2 also stores the read as `wrong_doc` is choice 5. If yes, the place to set it is `vision/judge.py` `doc_student_verdict` (lines 66-107), which has no semester branch today; the build adds one.

**A real result with a detail missing by design.** UM medicine stage result (8243): kind `stage_or_year_result`, CGPA `not_printed`. The CGPA row shows "Not printed on this slip." in grey; nothing is asked. UMPSA and UMT with no IC: grey IC row, nothing asked (3.3).

### 3.5 What the officer and the student see

English only. Malay and Tamil need translation. "(exists)" marks words already in `en.json`.

| Situation | Officer text | Student text | Student action |
|---|---|---|---|
| Name / IC read and matches | (green, as today) | (green, as today) | none |
| Name / IC printed but not legible | "Could not be read." (exists) | amber Name / IC No | "Upload a clearer copy of the whole slip." (new; today "Upload the full document") |
| Name / IC not on this page | "Not on this page." (new) | amber Name / IC No | "Upload the full slip, showing your name and IC number." (new) |
| IC not printed by this institution (listed) | "This institution's slips do not print the IC." (new) | grey IC No | none |
| Institution not shown, name and IC fine | Institution: "Institution not shown on this page." (new) | (no chip) | none |
| Cannot tell where it is from or whose it is | Institution: "Cannot tell where this is from or whose it is." (new) | amber Name / IC No | "Upload the full slip, showing your name and IC number." (new) |
| Not a semester result | Type: "Not a semester result." (exists); Name / IC: "Not checked: wrong document." (exists) | red Type | "This is not a semester result. Upload your latest semester result slip." (new) |
| CGPA not printed by design | CGPA: "Not printed on this slip." (new, grey) | CGPA: "Not on this slip" (new) | none |
| CGPA printed but not read | CGPA: "Could not be read." (grey; today no row at all) | (no chip) | none: CGPA stays optional (owner rule in `_drop_expected_warnings`) |

New chip key: `institution` (officer only), with a label under `scholarship.docs.semesterCheck`. New reason words: `not_on_page`, `not_printed`, `institution.not_shown`, `institution.untied`.

### 3.6 Owner choices (decided 1 Dec 2026)

**Decision.** The owner approved the method on 1 Dec 2026 and took option (a) on all five choices: **1a, 2a, 3a, 4a, 5a**. The lead relayed the decision to the Misc lane the same day. What that fixes:

| Choice | Decided | In plain words |
|---|---|---|
| 1 | (a) | A slip with no name and no IC never counts as proof by itself. An officer may still accept it by hand. |
| 2 | (a) | Re-read the current `semester_result` rows less the decided cases, through the service's own job. The lead supplies the live count of decided cases first. |
| 3 | (a) | Page 1 image at high detail plus its text layer; later pages in a second call only for blanks. |
| 4 | (a) | "Institution not shown" alone is an officer note. The student is not asked to do anything. |
| 5 | (a) | A file that is not a semester result is stored as `wrong_doc`, so the "semester result missing" ask comes back. |

What the decision does **not** do:

- It does not start the build. The build is its own sprint (order in 3.10) and starts on the lead's go.
- It does not replace the gates in this file. Choice 5 changes what the student is asked, so the adversarial review and the owner's phone check before live still apply. The pilot in 3.9 still comes first.
- It is not the yes for the re-read run. Choice 2a approves the approach; the run itself is a live action on the service and is asked for again, with the count, when the sprint reaches it.
- It does not cover IC on the higher results read (see the note under the list).

The choices as they were put to the owner are kept below for the record. Each had at most two options; the pick was first.

1. **Can a slip with no name and no IC ever count as proof?** (a) No: it stays amber "cannot tell whose it is" and the student is asked for the full slip; an officer may still accept it by hand. (b) Yes, if the CGPA matches the one the student entered. **Pick (a).** Nothing on the page ties it to the student; a matching number is easy to copy.
2. **Re-read stored documents, or new uploads only?** (a) Re-read the 55 current `semester_result` rows **less the decided cases** (number not known; a live count by the lead) through the service's own job, with the owner's yes. (b) New uploads only. **Pick (a).** It is small, and old reads lost the "not printed" signal at store time, so without a re-read every old crop keeps saying "Could not be read". Decided cases keep their old read and today's words.
3. **Send the page image, or keep the text read and only add the states?** (a) Page 1 image at high detail plus its text layer; later pages in a second call only for blanks (3.2). (b) Text only. **Pick (a).** A text read cannot see a logo, a crop or a garbled text layer, and it scrambles a two-column header; together these fit 12 of the 13 read misses (likely, not measured).
4. **Should "institution not shown" alone ask the student to do anything?** (a) No: officer note only, unless name or IC is also missing. (b) Yes, always. **Pick (a).** The header-less template is real and common; its students cannot fix it.
5. **Does Rule 2 (not a semester result) store the read as `wrong_doc`?** (a) Yes: the Action Centre holds the upload, and the "semester result missing" ask comes back for the student. (b) No: chips and words only; the ask stays cleared. **Pick (a).** A typed sentence or an exam timetable is not a semester result, and Rule 2 already spares any page with a CGPA. **This changes what the student is asked**, so it needs the adversarial review and the owner's phone check.

Not offered as a choice: IC on the higher results read. It is a follow-on, not part of this method: all 9 seen print a full IC, but it touches about 290 documents, three exact readers (`stpm_parse`, `matric_parse`, `poly_diploma_parse`) and a page-1-only image read, and identity work needs its own review. The owner can ask for it.

### 3.7 Cost

The service meters no prices (`usage.py`: "NO prices anywhere"), but the eval files do. Counted in calls first:

| Run | Paid AI calls | Paid OCR calls |
|---|---|---|
| Each new semester upload | 1 Gemini call; 2 when page 1 leaves the CGPA blank and the file has more pages | 0 or 1 Cloud Vision call, as today |
| Pilot re-read: the 27 seen, less decided cases | at most 2 each | at most 1 each |
| Full re-read: the 55 current (47 in scope + 8 STPM), less decided cases | at most 2 each (110 for all 55) | at most 1 each |

**Money, from the eval files (not measured on semester results).** `eval/offer_fresh_gemini.py` lines 21-42 and `eval/README.md` lines 268 and 287-288:

- Page 1 at high detail: 3,354 input tokens (one synthetic A4 page, measured on 2.5 Flash). Each page at default detail: 258.
- So call 1 is page 1 plus its text layer and the prompt, and call 2 adds about 258 per later page: roughly 4,000 to 6,000 input tokens per document. This is an **estimate**: the text and prompt tokens are not measured, and a dry run must measure them before the full re-read. The text layer sent with page 1 keeps a cap of 6,000 characters, as today and as the offer reader does (`offer_reader.py`, `MAX_OCR_CHARS = 6000`).
- 3.6 Flash input: US$0.75 per million (price row read 28 Nov 2026; valid to 31 Dec 2026, then US$1.50). About US$0.004 per document, about US$0.25 for 55, **before output and thinking** (US$3.75 per million).
- The first model in the cascade is 3.8 Flash (`profile_engine.MODEL_CASCADE`), which has **no price row**. A failed call walks the cascade and can add calls (not counted).

**Genuineness adds no paid AI call.** A semester result is scored only when it is an STPM page, by text (`vision/authenticity.py` lines 85-97). The job's pre-flight refuses to run without `DOC_GENUINENESS_CHECK_ENABLED` unless `--allow-without-genuineness` is passed (`reextract.py` lines 23-50); a re-read that scores nothing keeps the stored score (`field_extraction.py` line 363).

Rules: the reader change bumps `genuineness/results_doc.py` `MODEL_VERSION` (1.38.0 today), because the slot now recognises a wrong document, and stamps `SEMESTER_READER_VERSION` (3.2). Documents are never re-extracted from a local checkout. Re-reads run only through the service's `reextract-documents` job (`management/commands/reextract_documents.py`, with `REEXTRACT_DOC_TYPE` and a new `REEXTRACT_PASS`), with the owner's yes. That command has no list-of-ids option, and it **does not skip decided cases** (lines 142-150), while `reread_academic_ocr.py` does (lines 31-35): a decided case's fingerprint hashes the whole stored read, so any new key moves it. The build adds the same decided-case skip (known skip `decided_record`, opt-in to include) to `reextract_documents`, and the pilot list leaves decided cases out as well.

**Scope of the re-read job (OCR review, round 2).** `reextract_documents` picks rows by document type only (line 146). So `REEXTRACT_DOC_TYPE=semester_result` alone would also read two groups that are not in the 55:

| Group | Why it must stay out |
|---|---|
| Replaced copies (`superseded_at` is set) | They are not the current document. The earlier count of 70 (2.1) included them. Reading them is paid work with no use |
| In-programme slips (`request_code = 'in_programme'`) | A person reads these by hand. They are never field-read on upload (`results_review.py` lines 11-16, 99-102), and `read_retry` leaves them out (line 74). A read would write onto evidence that is locked |

So the list-of-ids option, or a filter in the job, must leave out replaced rows, in-programme slips and decided cases. The pilot list and the full list come from the same query as Read 1 in 2.1 (current rows, with a stored read), less decided cases. The counts in the table above assume this scope.

### 3.8 The documents it would move

From the 27 semester results seen in 2.3. The 20 not seen have all four fields stored; they would change only if the new read differs (not measured).

**Absent fields: all 8 name / IC rows that wrongly say "Could not be read" stop saying it.**

| Doc | Today | After |
|---|---|---|
| 2383 (typed sentence), 1780 (offer letter) | Name and / or IC: "Could not be read." | Red Type "Not a semester result."; Name / IC capped |
| 4996 (exam timetable slip), 5511 (registration slip) | Name and IC read; nothing flags the wrong document | Red Type "Not a semester result."; Name / IC capped |
| 9265 (crop) | Name and IC: "Could not be read." | Name / IC "Not on this page."; Institution "Cannot tell where this is from or whose it is." |
| 1971 (app screen) | IC: "Could not be read." | IC "Not on this page."; Institution "Cannot tell where this is from or whose it is." |
| 2661 (UMPSA), 10247 (UMT) | IC: "Could not be read."; student asked to upload again | IC grey "This institution's slips do not print the IC."; nothing asked |
| 1311 (portal screenshot) | Institution: nothing shown | Institution "Institution not shown on this page." (officer only) |
| 8243 (UM medicine stage result) | CGPA: nothing shown | CGPA "Not printed on this slip." |

So: 4 files become "not a semester result"; 2 become "cannot tell where it is from or whose it is"; 2 lose a false re-upload request.

**Read misses (13 fields on 8 files): these may be fixed by the image read. Not measured.**

| Doc | Missed | Expected effect |
|---|---|---|
| 9264, 7097 (UKM), 3807 (UMS general report) | Institution (logo only) | Likely fixed: the wordmark is in the picture |
| 4742, 5264, 6664, 4844 (UMS), 3807 | IC | Possibly fixed: the label is known (read on 3149); the two-column layout is visible in the picture |
| 9264 | Name, IC, CGPA | Possibly fixed: unlabelled name and the KUMULATIF row are now in the hint |
| 10247 | CGPA | Likely fixed: the picture is clear, only the text layer is garbled |
| 4844 | CGPA (page 4 of 6) | Fixed only if page 1 prints no CGPA (then call 2 reads pages 2-4); else page 1's older CGPA stands (3.2) |

A miss that stays a miss keeps "Could not be read.", which is then true. If the reader wrongly says "not printed", the officer sees "Not on this page." and the student is asked for the full slip: a safe failure, not a hidden one.

**What the method does not fix:**

- Wrong values. Nobody compared a stored value with the page (2.3, limit).
- Genuineness. A non-STPM semester result is not scored (1.4, step 6). The method flags absent details and wrong documents; it does not say a slip is genuine.
- 9020's "For reference only, not an OFFICIAL result slip" note, and 3149's missing pages 2 and 3. Neither is asked for.
- The higher results slot: its read misses (6995, 10533) and the 6 header-less mini transcripts are untouched. Its image read sends page 1 only, so 10533's second page is never seen.
- Decided cases left out of the re-read keep "Could not be read" where a field is absent.
- How often a new upload is a crop or a wrong document in future. The rates here are from 47 files.

### 3.9 How to prove it before it goes live

The local eval corpus holds 0 semester results (1.1), so proof comes in three layers.

1. **Unit tests, no AI.** Synthetic reads with made-up values: every row of the tables in 3.3 to 3.5 (each state, the no-IC list, rules 1 and 2, old reads with no state, the sanitize guards). They cover `semester_check`, `_id_row`, `semester_rows`, `_plain_rows`, `type_rows`, `student_action`, and the web word map.
2. **Reader tests, AI mocked.** The schema passes `gemini_schema_problems`; call 1 carries page 1 alone at high detail; call 2 happens only on a blank and never overwrites page 1; an all-blank answer fails except a wrong kind; a mocked answer flows to the stored read with its states; the version test passes.
3. **A pilot on live documents through the service's own job**, with the owner's yes: the 27 semester results seen in 2.3, less decided cases (count not known; a live count by the lead). Part 2.3 is a ready answer key that holds no personal values: for each file and field, printed or not printed. Score: for the 17 absent fields, did the reader say `not_printed`; for the 13 misses, is a value now stored; for the 4 wrong documents, did Rule 2 fire; and for the 10 normal files, did nothing get worse. Only counts and doc ids leave the service. A doc id left out as decided is scored as "not run". Then the owner's phone check on 9265, 2661 and one wrong document, before the other 28 (less decided cases) are re-read.

Name and IC are identity checks, so the build gets an adversarial review before the push (project rule).

### 3.10 Suggested build order

1. **Reader.** New schema and hint; the two-call page read; the semester helper (guards, no-IC list); `semester_*` keys in `BOOKKEEPING_FIELDS`; `_empty_answer_failed` with the wrong-kind exception, together with the `_academic_doc` hold on `unreadable`; `SEMESTER_READER_VERSION` registered; `MODEL_VERSION` bump. Stored only: no screen changes yet. Tests from 3.9 layers 1 and 2.
2. **Engine, chips and words.** `semester_check` statuses; chip reasons, Type row, Institution row, CGPA states; the web readers in the 3.3 table; officer and student words in English, Malay and Tamil in the same change; choice 5 if the owner says yes. Adversarial review.
3. **Pilot re-read.** Add a list-of-ids option and the decided-case skip to `reextract_documents`, and keep replaced rows and in-programme slips out (3.7); run the 27 less decided cases with the owner's yes; score against 2.3; phone check; then the rest.

(Follow-on, only if the owner asks: IC on the higher results read.)

**Risks for the build**

- **Clash:** the `spm-slip-guard-2` work also edits `field_extraction.py` near the dispatcher (lines 386-395). Expect a rebase.
- **Version locks:** do not edit `sanitize._sanitize_extracted_fields` or `_drop_expected_warnings` (offer reader lock, `model_registry.py` 129-130), and do not reuse `offer_exact.ISSUER_PRINTS_NO_IC` (verdict engine lock, line 70). `judge._any_field_filled` and `field_extraction._read_higher_results` are pinned by `results_doc` (lines 79-80), which is bumped anyway.
- **The `_academic_doc` hold** also changes today's semester reads that failed for other reasons (for example no OCR text): they stop resolving the request. That is the right outcome, but it moves live cases, so it goes through the adversarial review.

## As built after review (3 Dec 2026)

Review rounds r4 to r6 changed the method as follows. The body of this study is unchanged.

- The officer sees the CGPA with its term on the CGPA row.
- Amber "check the latest semester" (check_latest, officer only; the student is served 'read'): every right kind of document in a file of more than one page when the CGPA came from page 1, and a CGPA from the later pages when the file has more pages than the reader was really shown. No extra AI call. A one-page slip keeps today's result.
- A comma CGPA is served with a dot ("3,45" to "3.45"). A zero CGPA ("0", "0.00") counts as not read.
- The student's copy carries no institution read, no CGPA term and no reader stamp. The officer's copy is unchanged.
- Still open: TD-891 (always read the later pages; paid; the owner's yes needed), TD-902 (the academic re-read job can re-read a decided case), TD-905 (a multi-page file of the wrong kind with a CGPA stays green), TD-906 (the student's copy still carries free-text warnings and three fields), TD-907 (a failed PDF page count means unread later pages are never flagged).
