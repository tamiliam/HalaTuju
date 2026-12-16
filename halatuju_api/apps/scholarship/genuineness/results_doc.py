"""Probabilistic genuineness for SPM results documents (slip + certificate) via SIGNATURE
presence. Moved here from apps/scholarship/doc_signatures.py (which is now a back-compat shim).

Unlike the IC / supporting-doc checks (which ask a model a holistic question), almost every
distinctive feature of an SPM slip/cert is a fixed PRINTED STRING, so we detect it
deterministically in the OCR text — no model guess, fully auditable, identical every run.
Only two signatures are visual (the JATA NEGARA crest and the QR code), passed in as flags.

We score against TWO lists — a results SLIP and a CERTIFICATE — and take the better fit, which
also tells us WHICH one it is. The score is a PROBABILITY (weighted fraction of expected
signatures present), not a yes/no: a student may photograph a slip with the bottom cut off, so
a genuine document can be missing its trailing signatures (QR / PENGARAH / disclaimer) and must
still score as likely-genuine on everything else. Forge-hard signatures carry more weight, so
their PRESENCE lifts confidence while their ABSENCE alone never condemns a complete document.

SOFT signal only; the reviewer is the authority.
"""
import re
import unicodedata

from .bands import GENUINE_MIN, SUSPECT_MAX, band_for  # noqa: F401 — re-exported for callers
from .epf_app_doc import epf_app_scores, screen_at_most_suspect
from .offer_issuers import PRIVATE_ARM_OPENING
from .stpm_doc import STPM_LISTS
# The five offer-letter families + the 20 UA names moved verbatim to `offer_signatures` (offer
# exact-read S6 split); re-exported here, so every existing import keeps working.
from .offer_signatures import MATRIC_OFFER_SIGNATURES as MATRIC_OFFER_SIGNATURES  # explicit re-exports
from .offer_signatures import PISMP_OFFER_SIGNATURES as PISMP_OFFER_SIGNATURES
from .offer_signatures import POLY_OFFER_SIGNATURES as POLY_OFFER_SIGNATURES
from .offer_signatures import STPM_OFFER_SIGNATURES as STPM_OFFER_SIGNATURES
from .offer_signatures import UA_OFFER_SIGNATURES as UA_OFFER_SIGNATURES
from .offer_signatures import _UA_NAMES as _UA_NAMES
from .offer_signatures import english_ua_lists

# Version of the deterministic document-recognition model — the signature FAMILIES + weights +
# identity gates + bands in THIS module. **Bump on ANY calibration change** (a new family, a
# weight/anchor/threshold tweak) so a stored genuineness result can be traced to the model that
# produced it and performance compared across versions. It travels on every result as
# ``model_version`` (and is persisted in ``vision_fields['authenticity']``). History:
#   1.0 (2026-06-27) — first full Layer-1 set held-out-validated on unseen prod docs: results_slip +
#       certificate, birth_certificate (text-only, visual signatures dropped), epf (+ wrong-type backstop), offer_letter
#       families (stpm / matriculation / polytechnic / pismp / ua_offer, identity-anchor gated), STR (identity gated).
#   1.1 (2026-06-27) — ua_offer offer-line now requires the OFFICIAL offer wording ("Tawaran
#       Kemasukan" / "Surat Tawaran") only; a "Pemakluman Kemasukan" admission notification
#       (UM SATU / UPU-rayuan pre-offer, #31) no longer matches → floors at suspect. Owner policy:
#       official offer letters only. (Only a31 used the dropped 'PEMAKLUMAN KEMASUKAN' anchor.)
#   1.2 (2026-06-29) — STR-proof rework (docs/scholarship/str-proof-spec.md): structured currency states
#       (wrong_type / rejected / unreadable / stale / unconfirmed / current); a non-STR in the STR slot
#       (SALINAN / SARA / payslip) is wrong_type (RED); a dateless approved STR is unconfirmed (BLUE); the
#       status VALUE is read, not its label; dates only from letter/payment (not nav chrome); sharper
#       dashboard-vs-semakan split. No family/weight change; the STR verdict it feeds did → bump.
#   1.2.1 (2026-07-01) — STR-proof refinement (docs/scholarship/str-proof-spec.md): (a) a positive
#       PAID amount ("Jumlah … STR RM…") now corroborates approval, rescuing a doc whose "Lulus"
#       token was misread as the "STR" label (payment is EXTRA — "Lulus" alone still suffices, a
#       zero/absent amount never downgrades); (b) the STR band matrix — Lulus+dated→Certain,
#       Lulus+no-date→Probable, Lulus+prior-year(stale)/approval-unread→Unsure, Ditolak/non-STR→Fail
#       (salary route the net beneath); (c) the officer Status/Current chips split cleanly (Status =
#       approval, Current = date-only, dateless → "we don't know" grey). No signature-family/weight
#       change; the STR currency/verdict logic it feeds changed → bump for traceability.
#   1.3.0 (2026-07-05) — light NEGATIVE wrong-type backstop (`misfiled_as`) for document types we do
#       not yet positively fingerprint (salary_slip now; utility bills / semester results later): a
#       doc is flagged not_<declared> when its OCR text UNAMBIGUOUSLY clears the genuine band on a
#       DIFFERENT known family (EPF / BC / results / STR). Catches an EPF filed as a salary slip. No
#       change to any existing signature family/weight; a new recognition path → bump. When a full
#       POSITIVE signature list is added for salary/utility/semester, bump again + register it here.
#   1.4.0 (2026-07-07) — the OFFER-letter identity anchor is DROPPED (offer_letter removed from
#       `_IDENTITY`): an offer is now scored purely by `band_for` like the slip / BC / EPF, so a
#       recognised-issuer offer that scores below the suspect floor reads `not_offer_letter` (fake)
#       instead of being floored at `suspect`. This makes the genuineness STEP uniform-by-score for
#       every signature-scored document (genuine ≥0.70 → 0, suspect 0.35–0.70 → −1, fake <0.35 → −2),
#       feeding the verdict red-chip LADDER (verdict_engine._apply_genuineness_ladder, owner 2026-07-07).
#       STR keeps its anchor (the SALINAN/SARA gate). The submission gate is UNCHANGED — `offer_official_status`
#       already collapsed suspect+unrecognised → not_genuine, and not_offer_letter maps there too.
#       → RE-RUN all offers on the live cockpit so stored authenticity carries the new by-score status.
#   1.5.0 (2026-07-08) — reporting-date BONUS (owner; docs/scholarship/offer-letter-catalogue.md):
#       a VALIDATED official registration summons (the issuer family's own Malay label — Tarikh
#       Mendaftar / Lapor Diri / Pendaftaran / dan Masa Daftar — + the family's public-issuer
#       signature present on the page + no "Sdn. Bhd." private marker) lifts the offer's EFFECTIVE
#       genuineness step one band in the verdict ladder (suspect→treated-genuine, fake→treated-
#       suspect). Extraction gains `reporting_date_label` (the verbatim label heading). No signature
#       family/weight change; the verdict logic the scores feed changed + a new extraction field →
#       bump for traceability (1.2/1.2.1 precedent). Backfill: re-run the <0.70 offers
#       (reextract_offers pass 2026_07b) so the label lands; genuine ≥0.70 docs don't need it (step 0).
#   1.6.0 (2026-07-10) — PRIVATE / continuing-education ARM veto (owner: "SPACE is an IPTS —
#       disqualifying, like AIMST / UTAR; treat all private the same"). A public university's
#       fee-paying continuing-education arm (UTM SPACE, UM CCE, …) prints the PARENT UA name, so the
#       ua_offer NAME anchor fires and the letter scored 'genuine' off a UA it is not a mainstream
#       public intake for (#13 genuine while the identical #12 read not_offer_letter — the scorer
#       was inconsistent). `_private_arm_offer` reads the ARM's own 'tell' straight off the OCR text
#       (it names itself: Pendidikan Berterusan / (SPACE) / Continuing Education, or a Sdn. Bhd.
#       operator) and forces `not_offer_letter` — the −2 genuineness step, exactly as a private
#       college that misses the UA list. Pairs with the reporting-bonus gate-3b block
#       (pathway_engine) so the +1 date bonus can't lift it back to amber. Backfill: re-run offers
#       (reextract_offers) — a private-arm offer that stored 'genuine' pre-1.6.0 re-scores to fake.
#   1.7.0 (2026-10-04) — TD-145: Saluran Terbuka (SATU) joins the private-arm veto (owner option 1; #31's
#       UM "(SATU)" read 'suspect'). Backfill: re-run #31's offer from the LIVE cockpit, never locally.
#   1.8.0 (2026-10-26) — corpus-gaps C1 (owner rulings A-C): a SUSPECT-band offer with offer wording from
#       a KNOWN public TVET issuer named on its letterhead (Belia & Sukan / MARA / JTM — `offer_issuers`)
#       reads NOT CHECKED (`bands.NOT_CHECKED`, no signal) instead of the nearest family's band; a
#       private college gets an honest reason. No family/weight change. Backfill: roadmap C4 (live).
#   1.8.1 (2026-10-26) — corpus-gaps C2: UiTM joins the UA family on its own offer line, office (Bahagian
#       Pengambilan Pelajar) and "hadir mendaftar pada tarikh" (0.40 → 0.80–0.90). Backfill: C4 (live). 1.8.2: a UiTM PDF's text layer (no letterhead) is named by UiTM's own clauses.
#   1.9.0 (2026-10-26) — corpus-gaps C3: the STPM family (slip + certificate, `stpm_doc`) beside the
#       untouched SPM pair, in the results and semester-result slots. Backfill: C4 (live only).
#   1.10.0 / 1.11.0 (2026-10-27) — STPM exact-read S2: read Exact (`stpm_parse`) / S3: scored + 1A. Backfill: S4.
#   1.12.0 / 1.14.0 / 1.15.0 (2026-10-28) — stpm_parse 1.1.0 column layer / SPM cert by rows (`spm_cert_parse`) + 1.2.0 / 1.3.0 pypdf-5.9 merged lines.
#   1.13.0 / 1.16.0 (2026-10-28) — #374: income declarations (salary_doc 1.2.0 + 4 approval fields) / the approver read never takes a printed label. Backfill: live list.
#   1.17.0 (2026-10-28) — TD-411: a PDF text layer that is only a scanner app's stamp is no layer (`pdf_pages.usable_text_layer`, all doc types) + the KWSP app balance screen (`EPF_APP_SIGNATURES`, at most suspect). Backfill: live re-read of the affected list. 1.17.1: letter-spaced headings around real prose keep the layer (doc 3919).
#   1.18.0 (2026-10-29) — Bumi Sprint C: the 13 Islamic SPM subjects read by their slip names (`academic_engine._SUBJECT_BM`, e.g. "Manahij Al-'Ulum Al-Islamiah", was "Manahij"); an apostrophe is dropped, not spaced; the cert reader reads a subject's words together ("USUL AL-DIN", "AL - QURAN"); "&" = "dan"; old short names stay aliases. No family/weight change. Backfill: NONE BY DESIGN — 18 of 2,313 stored reads carry Islamic names (some the old short ones); the aliases and the code/band-tolerant slip key keep them matching without a re-read.
#   1.25.0 (2026-11-04) — offer exact-read S6: the owner's bursary rulings on top of the UNCHANGED pre-S6 call (`baseline_genuineness`), only on clear proof (`offer_rulings`, round 7 the narrowing): BLOCK a private letterhead (Sdn Bhd / Berhad, GMI / UniKL / KPTM / UM SATU / UMS PPPL, tie-up words) not_offer_letter; LIFT a closed-list public TVET offer (JMTI / CIAST included) or a polytechnic / UMS / Form-6 confirmation of studies with the full letter shape and no private marker genuine, and a ministry family's letter vetoed only for an incidental 'Sdn Bhd'; a portal page / e-Daftar printout and a TVET slip suspect, not a fail. Everything else keeps its pre-S6 call. No family/weight change. Backfill: S7 (live re-score).
#   1.26.0 (2026-11-08) — request #66: IIUM writes in ENGLISH (its letterhead is an image). IIUM's own English offer — its offer sentence with IIUM as the SUBJECT ("… that the International Islamic University Malaysia (IIUM) has accepted and approved your application for the following programme"), its office (AMAD) on the page, no other organisation (or campus) before the sentence or in the signature block, no tie-up word anywhere, no conditional / provisional / notification word up to the sentence — reads the UA family with English twins added (`offer_signatures.UA_OFFER_SIGNATURES_EN`: name, sentence, office, "This offer is valid for", "Registration Date"); same rows and weights. Every other page scores as under 1.25.0. The IIUM Academy (private: owner ruling 2026-11-08) and CENPACE join the private-arm veto; "collaboration" joins the S6 tie-up words. Backfill: doc 5105, one cockpit Re-run (owner's yes).
#   1.27.0 (2026-11-09) - A2.7a offer reader lines: the campus reader reads a short type form (KK / POLY / METRO) as the type, a line opening with a type names by words only a campus of that type (TD-451 / 452), an apostrophe in a campus name is dropped; a one-word town line above the postcode is never joined to the institution (TD-474, offer_parse 2.0.1); the confirm reads a hostel line against the letter's own course (TD-447). Same version, A2.7b (nothing deployed between): the free re-score runs the Bumi-only realign for the live latest offer it scores (TD-448); no scoring or reading rule changed. No family/weight change. Backfill: none (owner-driven re-read only).
#       Same version, A2.8a (nothing deployed between; no reading, family, weight or band change): (1) TD-393: the hourly sweep
#       judges a copy our AI outage kept out of its slot after re-reading it, as an upload is judged (`upload_read.judge`), before QC
#       accept only; (2) the kept-out query holds the whole rule (review_manually, a staged read plan, not pending, no newer decided
#       upload in its slot or its keeper's slot); (3) the sweep's kept-out re-read runs the upload's own EPF reslot step, nothing else
#       reslots; (4) TD-397: a deferred read's Check 2 hold ends with the sweep's retry window, an unchecked informal copy past its one
#       approval re-read goes to the officer (`approval_unreadable`); (5) TD-398: one member's deferred letter no longer holds a resolve
#       for another letter that was read; (6) TD-396: a deferred offer gives the officer the `offer_not_read_yet` reason line (no band
#       moves); (7) TD-400: inside the TD-390 window a half-read parent IC answers `parent_ic_service_down` ("try later") at consent and
#       the guarantor check (`identity.guarantor_mismatch`); (8) TD-378: a Re-verify IC card at Awaiting QC calls the existing
#       verify-accept; (9) the re-lock keeps the reviewer's stamp only while the digest of the verified NRIC and name (`verified_ic`)
#       still matches, and records the press under `relock`. Backfill: none.
#       Same version, A2.8b (2026-11-09): TD-119: on the STR route only the DECLARED EARNER's parent IC is cross-checked against the STR (`student_income_ic_check`, as `parent_ic_reference` already did; architecture doc section 4); a non-earner parent's card has no proof to match and its proof statuses read no_ref, so it no longer holds its task on a name / number mismatch with the other parent's STR. Its relationship check is unchanged. No reading, family, weight or band change. Backfill: none (the check is computed live on every read).
#   1.28.0 (2026-11-15) student help H1 (application #552): the approval read (`income_declaration.APPROVAL_PROMPT`) takes the approver's stamp from ANYWHERE in the approver's section (beside or over the signature, on the Nama / Jawatan / Alamat lines, or in the box); an EMPTY printed "Cop Rasmi" box never cancels a stamp found elsewhere in that section; a stamp outside it (the applicant's own part) is not the approver's. Printed text, an empty box alone and handwriting are still not a stamp. Rules (`approval_missing`) unchanged. Backfill: none automatic — stored reads keep their answer until an owner-approved re-read.
#   1.29.0 (2026-11-15) help H2, owner option B (decisions.md 2026-11-15, ruling 4): a confirmation of studies from every OTHER
#       public institution (matriculation, IPG, KV, community college, the TVET institutes, the other public universities, an
#       English title) and KPM's ENGLISH matriculation offer are recognised but read `suspect` at most - a person checks; never
#       genuine by themselves, never a course pick (`offer_rulings._confirmation_lift` / `_matric_offer_en`). Owner 2026-11-16,
#       same version: the polytechnic / UMS / Form-6 confirmations (main's recognition rule unchanged) read `suspect` too, never
#       genuine. Every family, weight and private veto unchanged. Backfill: none automatic (the owner's Re-run).
#   1.31.0 (2026-11-18) OCR-first S-visible, owner decision 2026-11-18 ("what we see is what we can defend"): a PDF page
#       whose text is INVISIBLE (a scanner app's OCR overlay on a photo, render mode 3 / 7) has no text layer, for EVERY
#       document type (`pdf_pages.pdf_text_layer` / `pdf_page_texts`). A hidden page 1 is read like a scanned PDF (page 1,
#       one Cloud Vision read) so every scorer sees the visible page; a later hidden page is left out of the layer; drawn
#       text (a born-digital PDF) keeps its layer; a check that fails (or runs past its operation budget) is the Vision
#       route. Every family, weight, band and veto unchanged. Backfill: none automatic (the owner's Re-run).
#   1.32.0 (2026-11-21) OCR-11, owner decision 2026-11-21: a read that found NOTHING on the page is a failed read, never a
#       stored good read. The approval read (`income_declaration.read_approval`) whose page IMAGE is (nearly) all white
#       (`approval_page_white`: under `WHITE_PAGE_INK_SHARE` ink pixels) goes to `failed()` with no paid call (one
#       sweep retry, then "could not read"), never a checked read `approval_missing` calls unapproved; a genuine
#       unmarked document is still read and stays checked and unapproved. The student verdict
#       (`vision/judge._any_field_filled`) no longer counts the reader's own bookkeeping (`BOOKKEEPING_FIELDS`: the offer's
#       `candidate_nric_source`, the slip's `_slip_ocr_diag`, the higher-results `results_kind_*` detection), nor a
#       list or dict with nothing filled inside, as a field read; an all-empty AI answer on the results slip / higher
#       results is a failed read
#       (`vision/field_extraction._empty_answer_failed`). The offer reader's own change is `offer_reader` 2.8.0.
#       Every family, weight, band and veto unchanged.
#       Backfill: none automatic (the owner's Re-run).
#   1.33.0 (2026-11-21) OCR-11 review round 2: the white check judges no image over `WHITE_CHECK_MAX_PIXELS` (16 MP,
#       read from the header; a JPEG after its reduced-scale draft) and no 16/32-bit or float image (modes I, I;16...,
#       F, which PIL clips instead of scaling): those are "not white", so the approval read goes ahead as before 1.32.0.
#       The register now pins the CALLERS (`read_approval`, `field_extraction._read_higher_results`), so deleting the
#       white check, the one-retry window close or the higher-results empty check moves the digest. Backfill: none.
#   1.34.0 (2026-11-21) OCR-11 review round 3: the white check opens only `WHITE_CHECK_FORMATS` (JPEG, PNG, GIF, BMP,
#       TIFF, WEBP; HEIF while registered) — PIL's ICO opener decodes the whole image inside `open`; and an image over
#       the cap that is not a baseline JPEG is not white BEFORE the draft (a progressive JPEG's full buffer). Both are
#       "not white", so the approval read goes ahead as before 1.32.0. Backfill: none.
#   1.35.0 (2026-11-21) OCR-11 review round 4: the 16 MP cap applies to EVERY format by the header size, before any
#       draft or decode (a baseline JPEG with one scan per colour is not marked progressive, yet libjpeg holds its
#       full buffer), so a white 48/50 MP phone photo gets the paid read as before 1.32.0; and TIFF is no longer
#       opened (a small header over one huge tile is decoded whole). Both are "not white". Backfill: none.
#   1.36.0 (2026-11-26) TD-701: the white check pastes a transparent page in greyscale (an 'L' page and an 'L' mask,
#       not four full-size RGBA copies; about 192 MB to 47 MB at 16 MP) and no longer opens HEIF (HEIC is turned into
#       JPEG at upload), so a HEIF page gets the paid read. Verdicts for every other image are unchanged. Backfill: none.
#   1.37.0 (2026-11-28) OCR-16: the QR + crest read (`results_visual_markers`) goes through `ai_model.ask`, behind
#       `GENUINENESS_MODEL` (default empty = the 2.5 call exactly as before) or on 3.8 Flash, checked, one retry.
#   1.38.0 (2026-11-30) #1057: IIUM's short English offer (Sept 2025) prints no office line. The English reading
#       (`offer_signatures.english_ua_lists`) now opens on a sign-off after the offer sentence too (with no office
#       line, only a bare "Director" line opens it; a closing only widens the signature block), reads the
#       signature block from it, and counts the terms sentence ("This offer
#       has to be read together with the Terms and Conditions") as the finality twin. No band, weight or threshold.
#   1.40.0 (2026-12-12) `_read_higher_results` also takes the latest cumulative CGPA from a PDF's later pages
#       (`vision/higher_pages.py`, its own model). No marker, family, band, weight or threshold moved here.
#   1.42.0 (2026-12-16) TD-1044 part A: a results slip or higher-results read keeps a parser's own IC, else
#       stores the one IC the page prints (`slip_ic.py`, now in this model) with its source, and is stamped
#       `slip_ic_reader` (no stamp on an error, wrong_doc, unreadable or review_manually read). No chip or verdict
#       reads it yet. No marker, family, band, weight or threshold moved. (1.41.0 is part 2.7's.)
MODEL_VERSION = '1.42.0'   # 1.41.0 (2026-12-16) TD-1089: offer_wing joins this model's files; no answer here moves (UTMSPACE in one word is read only on the read institution field, by offer_private). 1.19.0 (2026-10-29) Matric/Diploma M2: a Matriculation transcript read Exact (`matric_parse`; the S2 1.10.0 precedent). 1.20.0 (2026-10-29) M3: a polytechnic transcript read Exact (`poly_diploma_parse`). No family/weight/band change. 1.21.0 (2026-10-29) M4: the Matriculation + polytechnic transcript families (`matric_poly_doc`), higher-results slot. 1.22.0 (2026-10-29) M4b: the owner's rulings — only a FINAL transcript scores; a semester slip / the portal page / a transcript with no completion status reads not-final (no signal, the final transcript owed); a Matriculation offer letter not_matric_result. Backfill: M5 (live). 1.23.0 (2026-11-03) request #53: the approval read (`income_declaration.APPROVAL_PROMPT`) takes a rubber-stamped NAME BLOCK, bordered or not, as a stamp; text in the form's own print still is not; and asks `has_signature` (owner ruling 2026-11-03: a non-payslip informal document needs a hand signature). Backfill: live re-read of the affected list; stamped support reads lacking `has_signature` are re-read once by the hourly sweep. 1.24.0 (2026-11-03) #53 follow-up: the approval read asks the stamp as its own yes/no question (`has_stamp`, like `has_signature`) — the one-word mark had said "signature" for a signed AND stamped village form (docs 3023 / 3235 / 4185 / 4204); `has_stamp_or_signature` kept as a secondary summary. Rules unchanged. Backfill: owner-driven re-read of the affected list (no new sweep clause). 1.25.0 (2026-11-04) offer exact-read S6: the owner's rulings on the pre-S6 call (note above). 1.26.0 (2026-11-08) request #66: IIUM's English offers (note above). 1.27.0 (2026-11-09) A2.7a: the offer reader's campus lines and town line (note above); A2.7b changed no rule (TD-448 realign only). A2.8a and A2.8b, same version (note above). 1.28.0 (2026-11-15) student help H1: the approver's stamp is looked for in the whole approver's section (note above). 1.29.0 (2026-11-15) help H2: confirmations of studies and the English matric offer (note above). 1.31.0 (2026-11-18) S-visible: an invisible PDF text layer is no layer, every doc type (note above). 1.32.0 (2026-11-21) OCR-11: a read that found nothing on the page is a failed read (note above). 1.33.0 (2026-11-21) OCR-11 round 2: the white check's size and mode guards (note above). 1.34.0 (2026-11-21) OCR-11 round 3: the white check opens only the allowed formats, and caps a progressive JPEG before its draft (note above). 1.35.0 (2026-11-21) OCR-11 round 4: the cap applies to every format before the draft, and TIFF is not opened (note above). 1.36.0 (2026-11-26) TD-701: greyscale paste, no HEIF (note above). 1.37.0 (2026-11-28) OCR-16: the QR + crest read behind GENUINENESS_MODEL (note above). 1.38.0 (2026-11-30) #1057: IIUM's short English offer, no office line (note above). 1.39.0 (2026-12-01) semester method Phase 1: the semester_* keys join judge.BOOKKEEPING_FIELDS (no other key moves).

# Each signature: (label, [match patterns], weight, kind). kind 'text' is matched against the
# OCR text; kind 'visual' is satisfied by a passed-in flag (crest / QR). Weights: 1 = ordinary
# label, 2 = distinctive, 3 = forge-hard / near-unique to the genuine document.
SLIP_SIGNATURES = [
    ('JATA NEGARA',                  ['__crest__'],                          2, 'visual'),
    ('KEMENTERIAN PENDIDIKAN',       ['KEMENTERIAN PENDIDIKAN'],             1, 'text'),
    ('LEMBAGA PEPERIKSAAN',          ['LEMBAGA PEPERIKSAAN'],                2, 'text'),
    ('SIJIL PELAJARAN MALAYSIA',     ['SIJIL PELAJARAN MALAYSIA'],           1, 'text'),
    ('NO. PENGENALAN DIRI',          ['PENGENALAN DIRI'],                    1, 'text'),
    ('ANGKA GILIRAN',                ['ANGKA GILIRAN'],                      2, 'text'),
    ('SEKOLAH',                      ['SEKOLAH'],                            1, 'text'),
    ('JUMLAH MATA PELAJARAN',        ['JUMLAH MATA PELAJARAN'],              1, 'text'),
    ('KOD',                          ['KOD'],                                1, 'text'),
    ('NAMA MATA PELAJARAN',          ['NAMA MATA PELAJARAN'],                1, 'text'),
    ('GRED',                         ['GRED'],                               1, 'text'),
    ('LAYAK MENDAPAT SIJIL',         ['LAYAK MENDAPAT SIJIL'],               2, 'text'),
    ('UJIAN LISAN BAHASA MELAYU',    ['UJIAN LISAN BAHASA MELAYU'],          1, 'text'),
    ('disclaimer (bukan sijil)',     ['SLIP KEPUTUSAN INI BUKAN SIJIL',
                                      'BUKAN SIJIL/PERNYATAAN',
                                      'BUKAN SIJIL PERNYATAAN'],             3, 'text'),
    ('QR CODE',                      ['__qr__'],                             3, 'visual'),
    ('PENGARAH PEPERIKSAAN',         ['PENGARAH PEPERIKSAAN'],               2, 'text'),
]

CERT_SIGNATURES = [
    ('JATA NEGARA',                  ['__crest__'],                          2, 'visual'),
    ('KEMENTERIAN PENDIDIKAN MALAYSIA', ['KEMENTERIAN PENDIDIKAN MALAYSIA',
                                         'KEMENTERIAN PENDIDIKAN'],          1, 'text'),
    ('MINISTRY OF EDUCATION MALAYSIA', ['MINISTRY OF EDUCATION'],            2, 'text'),
    ('LEMBAGA PEPERIKSAAN',          ['LEMBAGA PEPERIKSAAN'],                1, 'text'),
    ('EXAMINATIONS SYNDICATE',       ['EXAMINATIONS SYNDICATE'],             2, 'text'),
    ('Calon yang namanya',           ['CALON YANG NAMANYA'],                 2, 'text'),
    ('SIJIL PELAJARAN MALAYSIA',     ['SIJIL PELAJARAN MALAYSIA'],           1, 'text'),
    ('Mata Pelajaran',               ['MATA PELAJARAN'],                     1, 'text'),
    ('Gred',                         ['GRED'],                               1, 'text'),
    ('Subject',                      ['SUBJECT'],                            1, 'text'),
    ('Grade',                        ['GRADE'],                              1, 'text'),
    ('UJIAN LISAN BAHASA MELAYU',    ['UJIAN LISAN BAHASA MELAYU'],          1, 'text'),
    ('JUMLAH MATA PELAJARAN',        ['JUMLAH MATA PELAJARAN'],              1, 'text'),
    ('PEPERIKSAAN TAHUN',            ['PEPERIKSAAN TAHUN'],                   1, 'text'),
    ('QR CODE',                      ['__qr__'],                             3, 'visual'),
    ('Director of Examinations',     ['DIRECTOR OF EXAMINATIONS'],           2, 'text'),
]

# Birth certificate (JPN Sijil Kelahiran) — standard document, same signature approach: fixed printed
# strings, plus two visual markers (the crest, and the barcode encoding the child's IC, ~ the slip's
# QR). NOTE: scored TEXT-ONLY (no image read is wired for the BC), so those visuals could never be
# credited — they only ever dragged a genuine plain BC toward 'suspect' (3/13 unseen BCs dipped
# to 0.63–0.67 in held-out testing) while catching zero fakes. They are DROPPED here so the
# text signatures alone score the doc honestly. (To escalate to a visual read later — "option b"
# — re-add `('JATA NEGARA', ['__crest__'], 2, 'visual')` + `('barcode', ['__barcode__'], 3,
# 'visual')` AND fetch `results_visual_markers` for the BC in vision.run_field_extraction.)
BC_SIGNATURES = [
    ('KERAJAAN MALAYSIA',             ['KERAJAAN MALAYSIA'],                            1, 'text'),
    ('SIJIL KELAHIRAN',               ['SIJIL KELAHIRAN'],                              2, 'text'),
    ('Akta Pendaftaran 1957',         ['PENDAFTARAN KELAHIRAN DAN KEMATIAN'],           3, 'text'),
    ('KANAK-KANAK',                   ['KANAK KANAK'],                                  2, 'text'),
    ('BAPA',                          ['BAPA'],                                         1, 'text'),
    ('IBU',                           ['IBU'],                                          1, 'text'),
    ('No. Kad Pengenalan',            ['KAD PENGENALAN'],                               1, 'text'),
    ('Taraf Kewarganegaraan',         ['KEWARGANEGARAAN', 'WARGANEGARA'],               1, 'text'),
    ('Kawasan Pendaftaran',           ['KAWASAN PENDAFTARAN'],                          2, 'text'),
    ('Tempat Kelahiran',              ['TEMPAT KELAHIRAN'],                             1, 'text'),
    ('No. Daftar',                    ['NO DAFTAR'],                                    2, 'text'),
    ('certification line',            ['DISAHKAN BAHAWA MAKLUMAT'],                     2, 'text'),
    ('PENDAFTAR BESAR',               ['PENDAFTAR BESAR'],                              2, 'text'),
    ('Kelahiran & Kematian Malaysia', ['KELAHIRAN DAN KEMATIAN MALAYSIA',
                                       'KELAHIRAN KEMATIAN MALAYSIA'],                  1, 'text'),
]

# EPF (KWSP Penyata Ahli) — standard statement. No Jata Negara crest / no QR; the visual anchor
# is the KWSP logo, and the distinctive "computer print, no signature" line + kwsp.gov.my play the
# machine-token role. Covers both the 2-account (older) and 3-account (2024+) formats.
EPF_SIGNATURES = [
    ('KWSP logo',                  ['__crest__'],                                         2, 'visual'),
    ('KWSP / EPF',                 ['KWSP', 'KUMPULAN WANG SIMPANAN PEKERJA'],            2, 'text'),
    ('SULIT DAN PERSENDIRIAN',     ['SULIT DAN PERSENDIRIAN'],                            2, 'text'),
    ('PENYATA AHLI',               ['PENYATA AHLI'],                                      3, 'text'),
    ('No. Ahli KWSP',              ['NO AHLI KWSP', 'AHLI KWSP'],                         2, 'text'),
    ('No. Kad Pengenalan',         ['KAD PENGENALAN'],                                    1, 'text'),
    ('No. Majikan',                ['NO MAJIKAN', 'MAJIKAN'],                             1, 'text'),
    ('RINGKASAN AKAUN',            ['RINGKASAN AKAUN'],                                   2, 'text'),
    ('Akaun',                      ['JENIS AKAUN', 'AKAUN PERSARAAN', 'AKAUN 1'],         1, 'text'),
    ('CARUMAN',                    ['CARUMAN'],                                           1, 'text'),
    ('JUMLAH SIMPANAN',            ['JUMLAH SIMPANAN'],                                   2, 'text'),
    ('CARUMAN SEMASA',             ['CARUMAN SEMASA'],                                    1, 'text'),
    ('computer-print disclaimer',  ['CETAKAN KOMPUTER DAN TIDAK MEMERLUKAN TANDATANGAN'], 3, 'text'),
    ('kwsp.gov.my',                ['KWSP GOV MY'],                                       2, 'text'),
    ('Cetakan myEPF',              ['CETAKAN MYEPF', 'MYEPF'],                            1, 'text'),
    ('KWSP address',               ['MENARA KWSP', 'JALAN SULTAN'],                       1, 'text'),
]

# STR (Sumbangan Tunai Rahmah) — THREE genuine approval artefacts (owner-specified 2026-06-27), each its
# own form, best fit wins. Each form's IDENTITY anchor is its DISTINCTIVE PAGE MARKER, NOT the shared
# "Maklumat Pemohon" / "Sumbangan Tunai Rahmah" strings, which also sit on an LHDN **SALINAN** copy (a8,
# a23); a **SARA** letter (a63) has none — both fall to 'unrecognised' → holistic, never a genuine STR.
# (Approval vs not — diluluskan / Lulus — is the extraction `status` field, a separate axis.)
STR_LETTER_SIGNATURES = [          # MOF approval letter (Kementerian Kewangan)
    ('Kementerian Kewangan Malaysia', ['KEMENTERIAN KEWANGAN MALAYSIA'],         3, 'text'),
    ('Sumbangan Tunai Rahmah (STR)',  ['SUMBANGAN TUNAI RAHMAH'],                 2, 'text'),
    ('STR application approved body', ['SUKACITA DIMAKLUMKAN BAHAWA PERMOHONAN STR'], 2, 'text'),
    ('MOF Putrajaya address',         ['62592 PUTRAJAYA', 'PERSIARAN PERDANA'],   1, 'text'),
    ('mof.gov.my',                    ['MOF GOV MY'],                             1, 'text'),
    ('No. Rujukan',                   ['NO RUJUKAN'],                             1, 'text'),
    ('kelayakan STR enquiry clause',  ['BERHUBUNG KELAYAKAN STR', 'PERTANYAAN LANJUT'], 1, 'text'),
]
STR_DASHBOARD_SIGNATURES = [       # MySTR app dashboard
    ('Status Permohonan STR',         ['STATUS PERMOHONAN STR'],                  3, 'text'),
    ('Dashboard',                     ['DASHBOARD'],                              2, 'text'),
    ('Profil',                        ['PROFIL'],                                 1, 'text'),
    ('Jumlah Telah Dibayar',          ['JUMLAH TELAH DIBAYAR'],                   1, 'text'),
    ('Jumlah Bayaran Keseluruhan',    ['JUMLAH BAYARAN KESELURUHAN'],             1, 'text'),
]
STR_SEMAKAN_SIGNATURES = [         # MySTR Semakan Status check page
    # 'Status Permohonan Semasa' (the approval status field) outweighs the 'Semakan Status'
    # page title — real Semakan screenshots are commonly cropped to start at 'Maklumat
    # Pemohon', dropping the title, so the status field is the more reliable anchor (and it's
    # ABSENT on an LHDN SALINAN application copy, which carries Umur/Jantina/Pekerjaan instead).
    ('Status Permohonan Semasa',      ['STATUS PERMOHONAN SEMASA'],               3, 'text'),
    ('Semakan Status',                ['SEMAKAN STATUS'],                         2, 'text'),
    ('Maklumat Pemohon',              ['MAKLUMAT PEMOHON'],                       1, 'text'),
    ('No. MyKad',                     ['NO MYKAD'],                               1, 'text'),
    ('Fasa Bayaran',                  ['FASA BAYARAN'],                           1, 'text'),
    # The MySTR Semakan co-displays the SARA sub-section "Sumbangan Asas Rahmah" (SARA, the
    # sibling scheme). A weight-1 corroborating signal only — NOT an identity anchor, so a
    # SARA-only doc (no Semakan Status / Status Permohonan Semasa) still can't pass as STR.
    ('Sumbangan Asas Rahmah',         ['SUMBANGAN ASAS RAHMAH'],                  1, 'text'),
    ('Status Pedalaman',              ['STATUS PEDALAMAN'],                       1, 'text'),
]

# A doc_type is scored against its FAMILY of lists (best fit wins + names the type); slip + cert together.
_RESULTS_LISTS = {'results_slip': SLIP_SIGNATURES, 'certificate': CERT_SIGNATURES,   # SPM FIRST: max()
                  **STPM_LISTS}                       # gives a tie to the first key (1.9.0, `stpm_doc`)
_STR_LISTS = {'str_letter': STR_LETTER_SIGNATURES, 'str_dashboard': STR_DASHBOARD_SIGNATURES,
              'str_semakan': STR_SEMAKAN_SIGNATURES}
_OFFER_LISTS = {'stpm': STPM_OFFER_SIGNATURES, 'matriculation': MATRIC_OFFER_SIGNATURES,
                'polytechnic': POLY_OFFER_SIGNATURES, 'pismp': PISMP_OFFER_SIGNATURES,
                'ua_offer': UA_OFFER_SIGNATURES}
_FAMILIES = {'results_slip': _RESULTS_LISTS, 'certificate': _RESULTS_LISTS,
             'birth_certificate': {'birth_certificate': BC_SIGNATURES},
             'epf': {'epf': EPF_SIGNATURES}, 'stpm_result': STPM_LISTS,
             'offer_letter': _OFFER_LISTS,
             'str': _STR_LISTS}
_LISTS = _RESULTS_LISTS   # back-compat default (slip/cert)

# Issuer "identity" anchors — STR only (1.4.0 dropped the offer anchor: an offer is banded by score).
# Its DISTINCTIVE page marker guards the LHDN SALINAN / SARA copies that share the generic strings.
_IDENTITY = {'str': {
    # The DISTINCTIVE page marker per STR approval form (see the STR lists above for why).
    'str_letter':    ['KEMENTERIAN KEWANGAN MALAYSIA'],
    'str_dashboard': ['STATUS PERMOHONAN STR'],
    # Any of three anchors recognises a genuine Semakan — robust to crop AND OCR layout noise:
    #  • 'Semakan Status' (page title) — lost when cropped above it;
    #  • 'Status Permohonan Semasa' (status field) — can be OCR-split on the desktop layout, where
    #    the label wraps and the value lands between ("Status Permohonan" / Lulus / "Semasa", a51);
    #  • 'Status Pedalaman' (rural-status field) — present on EVERY Semakan (mobile + desktop),
    #    absent on the letter / dashboard / SALINAN / SARA, and OCR-stable. The backstop anchor.
    'str_semakan':   ['SEMAKAN STATUS', 'STATUS PERMOHONAN SEMASA', 'STATUS PEDALAMAN'],
}}


def _norm_fold_upper_alnum(s: str) -> str:
    """Upper-case, strip accents, collapse runs of non-alphanumerics to a single space.

    ⚠ Named for its exact rule since code health H7, because this app had FOUR functions called
    `_norm` and they were four different contracts: `academic_engine` lower-cases and DELETES
    accented letters, `bc_parse` keeps letters only and drops every digit, `funding_estimate`
    merely strips and lower-cases. Merging any two would have silently changed a name match in an
    eligibility or genuineness path, so they were renamed instead. This is the accent-FOLDING one
    — 'Café' becomes 'CAFE', not 'CAF' — and every marker probe in this package matches through
    it, which is why it is shared with the four sibling doc modules rather than copied.
    """
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^A-Z0-9]+', ' ', s.upper()).strip()


def _any_token(tokens, tn):
    """True when any of `tokens`, normalised, appears in the already-normalised text `tn`.

    ⚠ ONE HOME since code health H7. This was defined four times, byte-identical, in
    `electricity_doc`, `salary_doc`, `school_leaving_doc` and `water_doc` — all four of which
    already imported the normaliser above from here, so this is where it belonged all along. It
    lives beside `_norm_fold_upper_alnum` because the two are one rule: a probe and the text it
    is matched against must be normalised the same way or the probe silently never fires.
    """
    return any(_norm_fold_upper_alnum(t) in tn for t in tokens)


def _score_list(signatures, text_norm, has_qr, has_crest, has_seal=False):
    present, missing, got, total = [], [], 0, 0
    for label, patterns, weight, kind in signatures:
        total += weight
        if kind == 'visual':
            # __crest__ → the crest flag; __seal__ → an official round stamp/seal (e.g. the
            # JPPKK seal on a polytechnic offer); __qr__/__barcode__ → the machine-token flag.
            if patterns == ['__crest__']:
                hit = has_crest
            elif patterns == ['__seal__']:
                hit = has_seal
            else:
                hit = has_qr
        else:
            hit = any(_norm_fold_upper_alnum(p) in text_norm for p in patterns)
        (present if hit else missing).append(label)
        if hit:
            got += weight
    return {'weight_got': got, 'weight_total': total,
            'probability': round(got / total, 3) if total else 0.0,
            'present': present, 'missing': missing}


def score_signatures(ocr_text: str, has_qr: bool = False, has_crest: bool = False,
                     doc_type: str = None, has_seal: bool = False) -> dict:
    """Score OCR text against the slip + certificate signature lists. Returns
    ``{type, probability, weight_got, weight_total, present, missing, scores}`` for the
    better-fitting list. Pure + deterministic for the text signatures."""
    tn = _norm_fold_upper_alnum(ocr_text)
    lists = _FAMILIES.get(doc_type, _LISTS)
    if doc_type == 'offer_letter':
        lists, tn = english_ua_lists(lists, tn, ocr_text)        # 1.26.0 (#66): IIUM's English letters
    scores = {name: _score_list(sig, tn, has_qr, has_crest, has_seal) for name, sig in lists.items()}
    scores.update(epf_app_scores(tn) if doc_type == 'epf' else {})     # 1.17.0 — only with an app anchor
    best = max(scores, key=lambda k: scores[k]['probability'])
    b = scores[best]
    return {'type': best, 'probability': b['probability'],
            'weight_got': b['weight_got'], 'weight_total': b['weight_total'],
            'present': b['present'], 'missing': b['missing'], 'scores': scores}


# The two NON-text signatures (QR + crest) are visual: a tiny multimodal read reports them (more robust
# than decoding a blurry QR). Soft: an AI outage / no image → both absent, never a penalty.
_VISUAL_SCHEMA = {'type': 'object', 'properties': {
    'has_qr_code': {'type': 'boolean'}, 'has_jata_negara_crest': {'type': 'boolean'}},
    'required': ['has_qr_code', 'has_jata_negara_crest']}
_VISUAL_PROMPT = (
    'This image was uploaded as a Malaysian SPM or STPM results slip or certificate. Ignore the text '
    'and report two VISUAL features: has_qr_code — is a QR code / 2D barcode present anywhere on '
    'the document? has_jata_negara_crest — is the Malaysian national crest (Jata Negara, the '
    'tiger-and-shield coat of arms) present in the header?')


def results_visual_markers(data: bytes, content_type: str = '', *, model=None) -> dict:
    """Soft multimodal read of the two visual signatures → ``{'has_qr', 'has_crest'}``, or
    ``{}`` on no image / AI outage (both then treated as absent — never penalising). The Gemini
    seam is ``vision._call_gemini_json`` via ``ai_model.ask`` (lazy imports keep this module's top
    pure). `model` forces a 3.8 Flash model (the paid eval); None reads `GENUINENESS_MODEL`."""
    from apps.scholarship import vision
    from .ai_model import ask
    img, mime = vision._as_image_for_gemini(data, content_type)
    if img is None:
        return {}
    # OCR-16 (1.37.0): 2.5 Flash by default; 3.8 Flash only once `GENUINENESS_MODEL` names it.
    r = ask(_VISUAL_PROMPT, _VISUAL_SCHEMA, image=img, mime_type=mime, model=model)
    if not isinstance(r, dict) or r.get('_error'):
        return {}
    return {'has_qr': bool(r.get('has_qr_code')), 'has_crest': bool(r.get('has_jata_negara_crest'))}


# A public university's fee-paying, self-funded continuing-education ARM (UTM SPACE, UM CCE, …) is an
# IPTS option — disqualifying, like any private college (owner 2026-07-10). It prints the PARENT UA
# name, so the ua_offer NAME anchor fires and the letter would read 'genuine'. The ARM names itself
# on the letterhead / "Entiti Pengendali", which is the forge-resistant 'tell'. 'SPACE' is matched as
# a standalone token (never AEROSPACE); the phrases are safe as substrings.
# Saluran Terbuka (SATU) — a public university's OWN open, self-funded admission channel outside
# UPU (UM's "SALURAN TERBUKA UNIVERSITI MALAYA (SATU)", #31) — is the same IPTS option: red at once,
# no question (owner, TD-145, 2026-10-04). Matched as the two-word phrases ONLY: the lone word
# 'SATU' is Malay for "one" and sits on ordinary letters ("Semester Satu").
_PRIVATE_ARM_PHRASES = ('PENDIDIKAN BERTERUSAN', 'CONTINUING EDUCATION', 'SDN BHD',
                        'SALURAN TERBUKA', 'SALURAN SATU',
                        'IIUM ACADEMY', 'ACADEMY OF GRADUATE', 'CENPACE')   # 1.26.0 (#66): IIUM's fee-paying arms
# 1.26.0 (#66): IIUM's English name now anchors its letters, so its fee-paying, self-funded arms keep reading
# not_offer_letter exactly as before: the IIUM Academy (of Graduate & Professional Studies; "&" folds away; PRIVATE,
# owner ruling 2026-11-08) and
# CENPACE (its Centre for Professional and Continuing Education, also caught by "CONTINUING EDUCATION").
# (S6, 1.25.0: unchanged — the pre-S6 veto IS the baseline; UMS PPPL / "Sendirian Berhad" on the letterhead
# are the S6 BLOCK overlay's, `offer_rulings`.)


def _private_arm_offer(ocr_text: str) -> bool:
    """True when an offer is from a public university's PRIVATE arm (SPACE / Pendidikan Berterusan /
    Continuing Education / Saluran Terbuka (SATU)) or a Sdn. Bhd. operator — an IPTS option. Read
    off the OCR text; pure + deterministic."""
    tn = _norm_fold_upper_alnum(ocr_text)
    if any(p in tn for p in _PRIVATE_ARM_PHRASES):
        return True
    return ' SPACE ' in f' {tn} '


def signature_genuineness(ocr_text: str, has_qr: bool = False, has_crest: bool = False,
                          doc_type: str = None, has_seal: bool = False) -> dict:
    """The soft genuineness signal for a standard document from its signatures:
    ``{status, probability, type, present, missing, reason}``. ``status`` maps onto the cap
    vocabulary via ``band_for``. ``doc_type`` selects the signature family (slip/cert by default,
    'birth_certificate' for the BC). Pure + deterministic given the inputs; never raises."""
    r = score_signatures(ocr_text, has_qr=has_qr, has_crest=has_crest, doc_type=doc_type,
                         has_seal=has_seal)
    out = baseline_genuineness(ocr_text, r, doc_type)
    if doc_type == 'offer_letter':
        # 1.25.0 (S6): the owner's rulings change the BASELINE call only on clear proof (`offer_rulings`).
        from .offer_rulings import apply_rulings
        return apply_rulings(ocr_text, r, out, MODEL_VERSION)
    return out


def baseline_genuineness(ocr_text: str, r: dict, doc_type: str = None) -> dict:
    """The genuineness call exactly as before offer exact-read S6 (1.22.0's path) from the scores `r`: the
    private-arm veto, the band, and (offers) the 1.8.0 unfingerprinted-issuer net. S6 keeps it as the default."""
    n_have, n_all = len(r['present']), len(r['present']) + len(r['missing'])

    # PRIVATE / continuing-education ARM veto (MODEL_VERSION 1.6.0): a private / IPTS option is
    # disqualifying — force not_offer_letter (fake) so the ladder applies the −2 step, exactly as a
    # private college that misses the UA list. Overrides the UA-name anchor a SPACE letter would
    # otherwise ride on. Offers only.
    if doc_type == 'offer_letter' and _private_arm_offer(ocr_text):
        return {'status': 'not_offer_letter', 'probability': r['probability'], 'type': r['type'],
                'present': r['present'], 'missing': r['missing'],
                'reason': (f'{PRIVATE_ARM_OPENING} (SPACE / Pendidikan Berterusan / '
                           'Saluran Terbuka (SATU) / Sdn Bhd) — an IPTS option, not a supported '
                           'public offer')[:300],
                'model_version': MODEL_VERSION}

    identity = _IDENTITY.get(doc_type)
    if identity:
        # STR only (MODEL_VERSION 1.4.0 dropped the offer anchor): score as a genuine STR ONLY if a
        # form's DISTINCTIVE page marker is present; otherwise defer to the holistic check — an LHDN
        # SALINAN application copy / a SARA letter carries the generic strings but no form marker and
        # must never pass as a genuine STR. Recognised-but-incomplete → suspect, never not_<type>.
        tn = _norm_fold_upper_alnum(ocr_text)
        recognised = any(_norm_fold_upper_alnum(p) in tn for p in identity.get(r['type'], []))
        if not recognised:
            return {'status': 'unrecognised', 'probability': r['probability'], 'type': r['type'],
                    'present': r['present'], 'missing': r['missing'],
                    'reason': (f"not one of the standard {doc_type.replace('_', ' ')} issuers "
                               f"(p={r['probability']:.2f}) — defer to holistic check")[:300],
                    'model_version': MODEL_VERSION}
        status = 'genuine' if r['probability'] >= GENUINE_MIN else 'suspect'
        reason = (f"{n_have}/{n_all} {r['type']} signatures present "
                  f"(p={r['probability']:.2f}); missing: {', '.join(r['missing'][:4]) or 'none'}")
        return {'status': status, 'probability': r['probability'], 'type': r['type'],
                'present': r['present'], 'missing': r['missing'], 'reason': reason[:300],
                'model_version': MODEL_VERSION}

    status = band_for(r['probability'])
    if status == 'not_type':                       # <0.35 → not recognisably that document
        status = 'not_' + (doc_type or r['type'])
    reason = (f"{n_have}/{n_all} {r['type'].replace('_', ' ')} signatures present "
              f"(p={r['probability']:.2f}); missing: {', '.join(r['missing'][:4]) or 'none'}")
    status, reason = screen_at_most_suspect(r['type'], status, reason)     # 1.17.0 — `epf_app_doc`
    if doc_type == 'offer_letter' and status != 'genuine':     # 1.8.0 — see `offer_issuers`
        from .offer_issuers import unfingerprinted_offer
        return unfingerprinted_offer(ocr_text, r, status, reason, MODEL_VERSION)
    return {'status': status, 'probability': r['probability'], 'type': r['type'],
            'present': r['present'], 'missing': r['missing'], 'reason': reason[:300],
            'model_version': MODEL_VERSION}


# Families a misfiled document is checked AGAINST — each a self-recognising type (a high score on
# its own signatures IS the recognition; no image / identity anchor needed). STR is handled
# separately via `signature_genuineness` because its identity anchor guards the SALINAN/SARA copies.
# Excludes the multi-issuer offer family and IC (multimodal). Extend as self-recognising families land.
_MISFILE_FAMILIES = {
    'epf': EPF_SIGNATURES,
    'birth_certificate': BC_SIGNATURES,
    'results_slip': SLIP_SIGNATURES,
    'certificate': CERT_SIGNATURES,
    **STPM_LISTS,                          # 1.9.0 — an STPM slip / certificate in the wrong slot
}


def misfiled_as(declared_type: str, ocr_text: str) -> dict:
    """LIGHT negative wrong-type backstop for a document type we don't yet POSITIVELY fingerprint
    (salary_slip today; utility bills / semester results later). Returns
    ``{status: 'not_<declared>', doc_seen, probability, reason, model_version}`` when the OCR text
    UNAMBIGUOUSLY reads as a DIFFERENT known document (clears the genuine band on another family's
    signatures — e.g. an EPF statement filed as a salary slip) — else ``{}`` (no signal). It does
    NOT try to positively confirm the declared type (that's the future full signature list); it only
    catches a clear misfile. Pure + deterministic; a real payslip matches no other family."""
    tn = _norm_fold_upper_alnum(ocr_text)
    if not tn:
        return {}
    best_type, best_p = '', 0.0
    for cand, sig in _MISFILE_FAMILIES.items():
        if cand == declared_type:
            continue
        p = _score_list(sig, tn, has_qr=False, has_crest=False)['probability']
        if p >= GENUINE_MIN and p > best_p:
            best_type, best_p = cand, p
    # STR via the identity-anchored scorer, so an LHDN SALINAN / SARA copy never counts as an STR.
    if declared_type != 'str':
        s = signature_genuineness(ocr_text, doc_type='str')
        if s.get('status') == 'genuine' and s['probability'] > best_p:
            best_type, best_p = 'str', s['probability']
    if not best_type:
        return {}
    return {'status': 'not_' + declared_type, 'doc_seen': best_type, 'probability': round(best_p, 3),
            'reason': (f"reads as a {best_type.replace('_', ' ')} (p={best_p:.2f}), "
                       f"not a {declared_type.replace('_', ' ')}")[:300],
            'model_version': MODEL_VERSION}
