# Damaged PDF uploads (plan code DPU)

Date: 2026-12-17. Author: Opus planner (read only). Base read: main checkout at `fd437bccc`; origin/main `79e4a7541` changes no file this plan touches.
To be filed as `docs/plans/2026-12-17-damaged-pdf-uploads-plan.md` after the owner approves.

## In short

Some students upload PDF files that are broken. Our system cannot open them.
Today each broken file counts as a try. After three tries the case goes to an officer, and the slot can also run out of uploads.
This plan stops that. A broken file will not count as a try, and it will not use up an upload.
The browser checks the file first, for free, before it is sent. The server checks it again, for free, before any paid read.
When a student sends broken files again and again, the message says: "Take a photo of the document instead." The student is never locked out.
After 20 broken or refused files in one hour, that account must wait before it can upload again.
A good new copy will now replace a broken live copy. A stranger's STR and a worse copy still stay hidden.
The officer's document viewer will get a fresh link when the old one is too old, and will show a plain message instead of a technical error.
After release, one command (only with your yes) finds the cases already stuck. It sends no messages and makes no paid calls.
The work is one release: about 47 files (tests included) and 28 hours, built in three parts.

Size by sprint: DPU-01 about 22 files, 15 h; DPU-02 about 22 files, 9 h; DPU-03 3 files, 4 h.

## Status

| ID | Goal | Status | Commit |
|----|------|--------|--------|
| DPU-00 | Owner steps: approve plan, answer the 2 decisions, phone check, yes for the live sha, yes for the S4 `--apply` run | waiting | - |
| DPU-01 | Server: arrival check, attempts and upload-count exemption, promotion over an unopenable live copy, abuse guard (S1, S2, S3) | not started | - |
| DPU-02 | Web: browser byte pre-check and messages; viewer fresh link (W1, W2) | not started | - |
| DPU-03 | Re-evaluation command for cases already stuck (S4); runs only after live, with the owner's yes | not started | - |

DPU-01 and DPU-02 can be built at the same time (2 lanes). DPU-03 starts when DPU-01's `upload_arrival.py` is merged on the branch. All three ship as ONE release sha.

## Goal

A damaged or unopenable file is the file's fault, not the student's try. It must never count toward the
attempts circuit breaker or the H6 slot cap, never reach a paid read, and never keep a usable new copy hidden.
Abuse is capped by a free, per-account guard. Officers never see a raw storage error.

## What exists today (read in code, 17 Dec)

| Area | Where | What it does now |
|------|-------|------------------|
| Render failure | `pdf_page_render.pdf_first_page_png(data, reason_out=None)` l.88; codes in `pdf_render_reason.py` | Returns None. `reason_out` gets `pdf_password`, `pdf_gate_refused` or `pdf_render_busy`. A damaged file gets NO code. |
| Supporting-doc read | `vision/ocr.py` `_vision_words` l.102-110 via `gemini_read._as_image_for_gemini` l.61-70 | Passes no `reason_out`; stores `'no image'`. So `'no image'` mixes damaged files AND our busy renderer. |
| Stored error | `vision/match.py` l.131-148 | `vision_name_match='unreadable'`, `vision_error='no image'`. |
| IC read | `vision/ic.py` l.320 (audit fix 1.1b) | Stores the three reason codes. Only IC / parent_ic. |
| Error helpers | `read_errors.py` | `'no image'` is in `_OCR_NOT_A_SERVICE_ERROR` (counted as the student's fault). `is_ai_service_error` is a pinned name (model_table `higher_pages`). |
| Attempts | `views/document_attempts.py` `_our_side_failed` l.12 | The one gate: AI service error, busy IC, or a pending stamp. A damaged file is counted. K = `org_config 'doc_stage_max_attempts'`; `_flag_needs_officer_eye` l.136. |
| H6 slot cap | `document_replace.py` `record_upload` l.253, `SlotBook` l.122 | Every accepted upload counts, "never lowered". `grant_uploads` l.305 does not touch `needs_officer_eye`. |
| Upload door | `views/documents.py` | `DocumentSignUploadView` l.26 has NO throttle. `DocumentListCreateView` l.54 has `UploadRateThrottle` (`'upload': '40/hour'`, settings/base.py l.112). `_refuse_bad_file` l.105: format + max size; NO minimum size. |
| Read flow | `upload_read.py` (597 lines, cap 600) | `read_and_judge` l.78 -> `_read_copy` l.90 (paid) -> `judge` l.284 (`should_promote` l.327, breaker l.354, `_note_unresolved_attempts` l.399). |
| Promotion | `promotion.py` `should_promote` l.180, `doc_quality` l.72 | See root cause below. |
| Officer Re-run | `rerun_rejudge.py` `_rerun_rejudge_in_slot` l.82 | Re-judges a hidden copy, no mail, no attempt notes. Has `_str_names_a_stranger` (stricter than upload). |
| Cache | settings/production.py l.49 | `DatabaseCache` (`django_cache` table): shared across Cloud Run instances. A cache counter needs no migration. |
| Viewer link | `serializers/documents.py` `get_download_url` l.245-254 -> `storage.create_signed_download_url(expires_in=3600)` | Signed once per payload. `src/components/DocViewer.tsx` (103 lines) shows it in `<img>` / `<iframe>`. |
| Browser upload | `halatuju-web/src/lib/api/documents.ts` `uploadFileToSignedUrl` l.447 | Plain PUT. Five callers: `bursary/page.tsx`, `ActionCard.tsx`, `ReplaceDocument.tsx`, `PostAwardTasks.tsx`, `ScholarshipDocuments.tsx`. |
| Bundle | `code-standards.json` `first_load_js["/scholarship/apply"]` = 197, build 196.563 | 0.437 kB of room; `NEAR_LINE_KB` 0.25. |
| Model digests | `model_table.py` | `apps/scholarship/pdf*.py` is in BOTH `results_doc` and `offer_parse`. `income_engine/*.py` is in `verdict_engine`. `promotion.py`, `upload_read.py`, `document_attempts.py`, `document_replace.py`, `vision/ocr.py`, `vision/match.py` are in no digest. |

### Root cause of "an unreadable live copy beats a usable new copy"

1. STR: `doc_quality` = `str_proof_quality` = `(currency_rank, source_rank)`. A damaged live STR has no fields,
   so `_str_currency` gives `'unreadable'` = rank 2. A readable new copy that is stale / future / not_approved
   ranks 1. So the broken copy wins. (`doc_match_verdict` for an STR has no unreadable branch: a damaged STR is
   `'pending'`, so `_usable` treats it as usable.)
2. Other types: `doc_quality` = `(usable, genuine, completeness|recency, id)`, where `usable` = verdict `'ok'`
   only. A new copy that `_usable` passes but whose verdict is `'pending'`/`'insufficient'` scores usable 0,
   like the damaged live copy; then `_doc_genuine_rank` decides, and an unread copy can rank above a read
   copy with a genuineness doubt. The broken copy wins on a check it never took.

## Gap table

| # | Gap | Part | Size | Tag |
|---|-----|------|------|-----|
| G1 | No free arrival check; a damaged PDF reaches the paid read path | S1 | M | [MONEY] |
| G2 | Damaged file counts as an attempt (circuit breaker) | S1 | S | |
| G3 | Damaged file counts toward the H6 slot cap (second lock, not in the brief) | S1 | S | |
| G4 | `'no image'` mixes damaged files with our busy renderer | S1 | S | |
| G5 | Unopenable live copy outranks a usable new copy | S2 | M | [IDENTITY] (stranger STR guard) |
| G6 | No damaged-file abuse guard; sign-upload unthrottled; no minimum size | S3 | S | [MONEY] |
| G7 | Cases already stuck (4 hidden-behind-broken; officer-eye holds from damaged tries) | S4 | M | [IDENTITY] |
| G8 | No browser pre-check | W1 | M | |
| G9 | Viewer link expires after 1 hour; raw "InvalidJWT exp" shown | W2 | S | |

---

## Part S - server (DPU-01 and DPU-03; Opus builder)

Pre-reads for the builder: `upload_read.py` l.78-160 and l.284-410, `views/document_attempts.py`, `document_replace.py`,
`promotion.py`, `rerun_rejudge.py`, `read_errors.py`, `pdf_page_render.py`, `refile_lock.py` (`stamped`, `fit`),
`resolution.doc_match_verdict` l.332, `income_engine/str_route.py` l.265-361, and the 2026-07-09 STAGE-JUDGE-PROMOTE entry in `docs/decisions.md`.

### S1 - the damaged-file read result and the attempts exemption

Design:
- New module `apps/scholarship/upload_arrival.py` (do NOT name it `pdf_*.py`: that glob is in two model digests).
  `arrival_check(doc) -> str | None`: fetch the stored bytes once (the same storage download the read uses; free),
  then, for a PDF only:
  - size < 1024 bytes -> `file_damaged`;
  - no `%PDF-` in the first 1024 bytes -> `file_damaged`;
  - no `%%EOF` in the last 2048 bytes -> `file_damaged`;
  - else open with pdfium through the existing child process (`pdf_page_render.pdf_first_page_png(data, reason_out)`,
    unchanged) and map: empty reason + None -> `file_damaged`; `pdf_password` -> `file_password`;
    `pdf_gate_refused` -> `file_too_complex`; `pdf_render_busy` -> None (our side; the read is deferred as today).
  Returns None for a file that opens. Hand the rendered PNG on to the read so the page is not rendered twice
  (pass it through `read_plan`/an argument; builder's choice, but no second pdfium call per upload).
- New codes and helper in `read_errors.py` (leaf; not a pinned name): `FILE_DAMAGED='file_damaged'`,
  `FILE_PASSWORD='file_password'`, `FILE_TOO_COMPLEX='file_too_complex'`, `FILE_UNOPENABLE=(...)`, and
  `is_file_unopenable(doc)` = stored `vision_error` in `FILE_UNOPENABLE`. Also `legacy_no_image(doc)` for S2/S4:
  `vision_error in ('no image','Bad image data.')` and verdict unreadable and no fields read.
- Hook: one call at the very start of `upload_read.read_and_judge` (before `_read_copy`, so before any paid call).
  On a code: store `vision_error=<code>`, `vision_name_match='unreadable'`, `read_state` done, skip `_read_copy`,
  then run `judge` as today. `upload_read.py` must stay at or under 600 lines: the hook replaces lines, net +0
  (move a helper out to `upload_arrival.py` if needed, moves only).
- `vision/ocr.py` `_vision_words` and `gemini_read._as_image_for_gemini`: pass `reason_out`; a busy renderer stores
  `pdf_render_busy` instead of `'no image'` (our side). A damaged file that still gets past the arrival check
  (rare) stores `file_damaged`.
- Attempts: `document_attempts._our_side_failed` gains `or is_file_unopenable(doc) or render_busy(doc)`. Rename
  nothing; add a one-line docstring note. This exempts it from `_note_unresolved_attempts`, `_stage_attempts_exhausted`
  and `upload_read` l.313 `counts`.
- H6 cap: new `document_replace.unrecord_upload(doc)`: `uploads=F('uploads')-1` where `uploads>0`, once per doc
  (mark `vision_fields['h6_uncounted']=True` inside the same transaction; idempotent). Called by the hook when a
  code is stored. Needs a dated `decisions.md` exception to H6 "never lowered" (one entry together with S2's).
  Document why not a `SlotBook` subtraction: a Remove would re-add the copy.
- Student message: the student document serializer adds `file_unopenable: bool` and `unopenable_in_slot: int`
  (copies in the same exact slot with a code). Coach words (W1) read them: 1 -> "We could not open this file.
  Save it again or take a photo"; 2 or more -> "Take a photo of the document instead". Never a lock.

Tests (new `tests/test_upload_arrival.py`, `tests/test_damaged_not_an_attempt.py`):
- `test_tiny_pdf_is_damaged_no_paid_call` - 500 bytes; Gemini/Vision mocks never called.
- `test_missing_header_and_missing_eof_are_damaged` - two cases.
- `test_pdfium_open_fail_is_damaged` - the child returns None with an empty reason.
- `test_password_and_gate_refused_map_to_codes` - and neither is counted.
- `test_busy_renderer_is_our_side_not_damaged` - stores `pdf_render_busy`, read deferred, not counted.
- `test_good_pdf_renders_once` - pdfium called once per upload.
- `test_three_damaged_uploads_no_hold` - #706 pattern: 3 damaged copies in one slot; `attempts` unchanged,
  `needs_officer_eye` not set, H6 `uploads` back to its prior value, a 4th upload accepted.
- `test_unrecord_upload_is_idempotent` - two calls lower the count once; never below 0.
- `test_image_upload_unchanged` - a JPEG skips the arrival check.
- `test_serializer_unopenable_fields` - 1 then 2 copies.

Risks: the extra storage download per PDF (latency on the read, not the POST; reads run queued); pdfium child
timeouts must map to busy, never to damaged (test above); `upload_read.py` line cap.
Size: 10 files (2 new modules, `read_errors.py`, `upload_read.py`, `document_attempts.py`, `document_replace.py`,
`vision/ocr.py`, `vision/gemini_read.py`, `serializers/documents.py`, 2 test files counted separately below), 7 h.

### S2 - promotion over an unopenable live copy

Rule (new, in `promotion.should_promote`, after `if not usable: return False` and `_unread_over_a_read_ic`, before
`qe = doc_quality(existing_doc)`):
`if live_unopenable(existing_doc) and not str_names_a_stranger(new_doc): return True`
where `live_unopenable` = `is_file_unopenable(existing)` or `legacy_no_image(existing)`.

Every other guard is kept, in order: the refile stamp (first and alone), empty slot, news, the `usable` floor,
the busy-IC guard, TD-409, pathway switch, the quality compare. A readable live copy is never affected.
- Move `rerun_rejudge._str_names_a_stranger` to `income_str_ownership.py` (moves only; `income_str_ownership.py`
  is outside `income_engine/`, so no `verdict_engine` digest move) and import it in both places.
- After the interview lock `stamped(new_doc)` decides first. The builder checks `refile_lock.fit` for the same
  case; if it keeps a usable copy behind an unopenable live one, add the same clause there (refile_lock.py is 580
  lines: moves-only split first if needed). Report what was found.
- Do NOT change `str_proof_quality` or `_STR_CURRENCY_RANK` (that would move `verdict_engine` and the household
  de-dupe). The fix lives in promotion only.
- `decisions.md`: new entry "2026-12-17 - A file we cannot open never holds the live slot, and never counts as
  a try (DPU)" with: the rule, the kept guards, the H6 exception from S1, why not a currency-rank change.
- `promotion.py` module docstring and `should_promote` docstring: add the bullet.

Tests (new `tests/test_promotion_unopenable_live.py`):
- `test_damaged_live_usable_new_promoted` - #706 pattern, higher_results.
- `test_damaged_live_str_readable_stale_new_promoted` - the STR rank-2 trap.
- `test_legacy_no_image_live_usable_new_promoted` - old rows without a code.
- `test_stranger_str_stays_hidden_over_damaged_live` - IC not on file -> hidden.
- `test_not_usable_new_stays_hidden_over_damaged_live` - mismatch / wrong slip.
- `test_readable_worse_copy_stays_hidden` - readable live, readable worse new: unchanged.
- `test_busy_renderer_live_not_treated_as_damaged` - a `pdf_render_busy` live copy keeps today's rules.
- `test_refile_stamp_still_first` - stamp says keep -> kept.
- `test_rerun_rejudge_uses_moved_stranger_check` - the officer Re-run still refuses a stranger.

Risks: the stranger check reads IC data that may arrive late (TD-718 history) - the rule only ever keeps a copy
hidden when in doubt, never promotes a stranger; the `legacy_no_image` marker could also catch an old busy-render
row - accepted: S4 re-checks the bytes before acting on old rows.
Size: 5 files (`promotion.py`, `income_str_ownership.py`, `rerun_rejudge.py`, `refile_lock.py` maybe,
`docs/decisions.md`) + 1 test file, 5 h.

### S3 - the abuse guard (no migration)

- New `halatuju/throttling.py` class `DamagedUploadGuard`: a counter in the shared `DatabaseCache`, key
  `damaged_upload:<supabase user id>`, window 1 hour (fixed window from the first hit), limit 20 from
  `org_config` key `damaged_upload_limit_per_hour` with default 20 (no migration; same pattern as other
  org_config defaults). Bumped by: an S1 code stored; a `_refuse_bad_file` refusal (format, too large, new too small).
  Checked at the top of `DocumentSignUploadView.post` and `DocumentListCreateView.post`: over the limit -> 429
  `too_many_damaged_files` with `retry_after` seconds. The cron path (no request) only bumps.
- `_refuse_bad_file`: add a minimum size (reported `size < 1024` for a PDF -> 400 `file_damaged`).
- `DocumentSignUploadView`: add a throttle class with a new scope `'upload_sign': '120/hour'` (two signs per
  upload is normal: a retry). Do not reuse `'upload'` (it would halve the record budget).
Tests (new `tests/test_damaged_upload_guard.py`):
- `test_twenty_damaged_then_wait` - the 21st sign and record get 429 with `retry_after`; after the window, allowed.
- `test_good_uploads_do_not_count` ; `test_guard_is_per_account` ; `test_tiny_pdf_refused_at_door_and_counted` ;
  `test_sign_upload_has_throttle`.
Risks: DatabaseCache write per damaged file (negligible); clock window edge. Size: 3 files + 1 test, 3 h.

### Version bumps

Expected: no digest moves, because no `pdf*.py`, `income_engine/*.py` or pinned name changes. The builder runs
`tests/test_model_versions.py` and `tests/test_model_digest.py`. If either fails, bump that model's constant and
append a dated note to `model_versions/<model>.json` (new version string, reason, "no verdict changes"). Never a
`_NOT_LOGIC` exemption. If the builder finds it must touch `pdf_page_render.py` or `pdf_render_reason.py`, that is
two bumps (`results_doc`, `offer_parse`): report it to the lead first.

### S4 - re-evaluation after deploy (DPU-03; runs only with the owner's yes)

New command `apps/scholarship/management/commands/rejudge_unopenable_live.py`:
`python manage.py rejudge_unopenable_live [--apply] [--app-id N ...] [--since 2026-10-01]`
- Default is a dry run: prints per application id the slot, the live doc id, the hidden candidate ids, and what
  would change. No names, ICs or file names in the output.
- Scope: PDFs with `vision_error` in (`'no image'`, `'Bad image data.'`) or an S1 code, uploaded since `--since`.
- Per doc: run `upload_arrival.arrival_check` on the stored bytes (storage download only; NO Gemini, NO Vision,
  NO OCR; free). A busy result is skipped and listed.
- With `--apply`, inside one transaction per application:
  1. store the code on each damaged doc; `unrecord_upload` once each;
  2. recount `attempts` without damaged copies; clear `needs_officer_eye` only when the recount is below K and
     no other hold reason exists (builder lists the other reasons from `_flag_needs_officer_eye` callers);
  3. for a slot whose live copy is now unopenable: run the officer Re-run path (`_rerun_rejudge_in_slot`) on the
     newest hidden copy, which applies S2 with every guard;
  4. write one `AUDIT dpu_rejudge` line with before/after values, and keep the before-values in
     `vision_fields['dpu_s4_before']` so a reversal is possible.
- Sends no email, no WhatsApp, no staff notification (tests assert `mail.outbox` empty and the notification
  helpers not called). Makes no paid call. Does not re-score decisions; decided cases (`DECIDED_STATUSES`) are
  listed and left alone.
- Run as a Cloud Run job only with the owner's yes (job flags `DOC_GENUINENESS_CHECK_ENABLED=1`,
  `BILLING_USAGE_ENABLED=true` per CLAUDE.md, although no paid read runs). Dry run first; the lead reads the
  counts (expect about 79 candidates, 31 live, 4 hidden-behind-broken slots, #706 among them) and asks the owner.
Tests (new `tests/test_rejudge_unopenable_live.py`): dry run writes nothing; apply on the #706 shape promotes
the usable higher_results copy, leaves the stranger STR hidden, lifts the officer-eye hold; busy rows skipped;
decided case untouched; second apply is a no-op; no mail; no paid-call mock touched.
Risks: an open ask (item `higher_results_declare_requested`) may stay open after promotion because the Re-run path
does no request closing. The builder checks whether `resolution.resolve_doc_items_for_upload` sends anything; if
it sends nothing, call it after a promotion; if it sends anything, leave items open and list them for the officer.
Size: 2 files + 1 test, 4 h.

---

## Part W - web (DPU-02; Opus builder)

### W1 - browser byte pre-check

- New leaf `src/lib/pdfPrecheck.ts`: `checkPdf(file): Promise<'ok'|'damaged'|'encrypted'>`. Only for a PDF
  (type or `.pdf` name). Reads `file.slice(0,1024)` and `file.slice(-2048)` (two small reads, never the whole file):
  size >= 1024; `%PDF-` in the head; `%%EOF` in the tail; `/Encrypt` in the tail -> `'encrypted'`. No pdf.js.
- `src/lib/api/documents.ts` `uploadFileToSignedUrl`: before the PUT, `await import('@/lib/pdfPrecheck')` (dynamic,
  so the checker is its own chunk) and throw a typed `DamagedFileError` on `'damaged'`. `'encrypted'` does not
  block (an owner-password-only PDF opens fine; the server's pdfium check decides).
- Better: the five callers call the check BEFORE `signUploadDocument` so a damaged file never asks for a link.
  Add one helper `precheckUpload(file)` in `documents.ts` and call it first in each caller; keep the check inside
  `uploadFileToSignedUrl` as the backstop.
- Message: one shared mapper `uploadErrorMessage(err, t)`; a per-slot count in `sessionStorage`
  (`dpu:<slot key>`): first damaged file -> "This file looks damaged. Save it again, or take a photo of the
  document."; second and later -> "Take a photo of the document instead." The server 429 -> "Too many files
  could not be opened. Please wait a while and try again." English keys in the slice the five callers already
  load (the documents slice; `sliceReach.test.ts` must stay green). ms/ta drafted by script; `sol_tag` after merge.
- Bundle impact: the checker is a lazy chunk (0 kB first load). `documents.ts` gains the error class, the dynamic
  import stub and the mapper: estimate +0.10 to 0.20 kB gz on `/scholarship/apply` (room 0.437). The gate must
  stay above `NEAR_LINE_KB` (0.25 room). If it does not, move the mapper into the lazy Action Centre chunk.
  Never raise the line.
Tests: `src/lib/pdfPrecheck.test.ts` (tiny, no header, no EOF, encrypted, good, non-PDF skipped);
`src/lib/api/documents.precheck.test.ts` (damaged -> no sign call, no PUT); `ActionCard.damaged.test.tsx`
(first vs second message); `uploadErrorMessage.test.ts` (429 words).
Risks: a valid PDF with trailing junk after `%%EOF` beyond 2 KB (rare; the tail window is 2 KB, and the server is
the real judge only when the browser passes); messages in the wrong slice (budget).
Size: 9 files (2 new, `documents.ts`, 5 callers, 3 message files counted as 1 change each -> about 11), 6 h.

### W2 - viewer gets a fresh link

- New leaf `src/lib/signedUrlExpiry.ts`: read the `token` query value of a Supabase signed URL, decode the JWT
  payload, return `exp`. `isStale(url, marginSec=300)`.
- `src/components/DocViewer.tsx`: optional prop `refreshUrl?: () => Promise<string | null>`. On open, if the link
  is stale, call it first and show "Loading..." meanwhile. `<img onError>` -> refresh once -> on second failure
  show "This document could not be shown. Close and open it again." An `<iframe>` cannot report a cross-origin
  error, so the expiry check before rendering is its guard; add a small "Reload document" link under the frame.
  Never show the raw storage text.
- Callers: `DocumentsDrawer.tsx` and `view.tsx` pass `refreshUrl` = refetch the case query (React Query) and pick
  the same doc id's new `download_url`. No server change, no new endpoint. Other callers (`ScholarContract`,
  `ScholarResults`, `OrgRequestAttachments`, `SourceWitness`) keep working without the prop (follow-up).
- Words in the admin slice (no student budget impact).
Tests: `signedUrlExpiry.test.ts`; `DocViewer.refresh.test.tsx` (stale -> refresh before render; img error ->
one refresh -> friendly message; no prop -> unchanged).
Size: 5 files + 2 tests, 3 h.

---

## TD entries (lead files them at merge, numbers from `next-td`, skipping any on `origin/td/batch-*`)

- TD-a: damaged PDF counted as attempt and H6 upload (closed by DPU-01).
- TD-b: unopenable live copy outranks a usable new copy (closed by DPU-01).
- TD-c: sign-upload unthrottled; no minimum size; no damaged-file guard (closed by DPU-01).
- TD-d: viewer shows "InvalidJWT exp" after 1 hour (closed by DPU-02).
- TD-e..i: the five follow-ups below (open).

## Gates

- Builders: targeted tests only (the new test files plus `test_upload_read*`, `test_promotion*`,
  `test_rerun_rejudge.py`, `test_document_attempts*`, `test_document_replace*`, `test_model_versions.py`,
  `test_model_digest.py`; web: the new jest files plus the five callers' tests).
- Lead, once, on the joined branch, through `test_queue.py`: full pytest (`-n auto`), `manage.py check`,
  `makemigrations --check --dry-run` (must show nothing: no migration), `npm run gates` (jest + tsc), `next build`,
  `npm run bundle-budget -- --gate`, `npm run mobile-check`.
- Opus adversarial review of the whole diff (max 3 rounds), then the owner's phone check.

## Rollout

1. DPU-01 and DPU-02 built in parallel lanes; DPU-03 after `upload_arrival.py` exists. Join on one branch.
2. Gates, review, commit trailers: `Phone-check:` (the script below), `Migration: none`, `Services: both`.
3. Push to main (saves only). Owner yes for the exact sha. `git push origin <sha>:live`, on its own, before the
   merge queue, in a release window (11:00 / 16:00 / 21:00 MYT).
4. After the api deploy: render one known PDF and check the logs for `pdfium child` / `pdfium budget`.
5. Owner phone check. 6. S4 dry run (job), lead reads counts, owner yes, S4 `--apply`.

## Owner phone-check script (live site)

1. On a test application, upload a text file renamed `.pdf` (under 1 KB). Expect: "This file looks damaged..."
   at once; nothing is uploaded.
2. Do it again in the same slot. Expect: "Take a photo of the document instead." You can still upload.
3. Upload a real PDF cut short (prepared by the lead: the first half of a good PDF). Expect: the slot says we
   could not open it; the case's tries and upload count do not change.
4. Upload a good photo in that slot. Expect: it is read and goes live.
5. Admin: open any document, wait over an hour (or use the prepared old link), open it again. Expect: it shows,
   or a plain message; never "InvalidJWT".

## Rollback

No migration and no stored-shape change, so `git push origin <previous live sha>:live` undoes the code. Codes
stored by S1 (`file_damaged` etc.) read as plain unreadable errors on the old code: safe. S4 writes keep
`vision_fields['dpu_s4_before']`; a reversal is a small command (not built unless needed). The cache counter
expires on its own.

## After live: re-evaluation

S4 as above: dry run, read the counts (expect about 79 candidates; some will be busy-render rows, not damaged),
owner yes, apply, re-check #706 (the higher_results copy promoted if usable, the stranger STR still hidden, the
officer-eye hold lifted unless another reason holds it). Report counts only.

## Out of scope (follow-ups)

- A stranger STR is hidden without telling the reviewer or the student.
- `higher_results` ranks completeness before recency.
- A usable-but-not-better hidden upload counts as an attempt. Advice: keep counting it (it was a paid read the
  student chose to send), but show the student why it was not used.
- The stale admin tab keeps polling and gets 401s.
- Plan A for the cloud test step.
- W2 refresh for the other four DocViewer callers.

## Decisions for the owner

1. Is a password-protected PDF a "damaged file" (not a try) or the student's try?
   - (a) Not a try, same as damaged; message "Remove the password, or take a photo".
   - (b) A try, as today.
   Recommendation: (a). The file cannot be opened by us; the owner rule says "damaged or unopenable".
2. Should S4 lift existing officer-eye holds made by damaged tries, or only promote hidden copies?
   - (a) Lift a hold when the recount without damaged tries is under the limit and nothing else holds it.
   - (b) Only promote; officers lift holds by hand.
   Recommendation: (a). It applies the new engine rule to old cases, which is not a hand-patch; every change is
   audited and reversible.
