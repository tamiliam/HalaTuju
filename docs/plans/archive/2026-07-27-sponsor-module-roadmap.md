Status: done / archived 17 Dec 2026

# Sponsor module enrichment — roadmap (S4 remaining)

## Sprint IDs (standard of 17 Dec 2026)

Plan code `SPN` (see `docs/plans/plan-codes.md`). IDs are permanent; the old names below stay in the body in brackets.

| ID | Goal | Status | Commit |
|---|---|---|---|
| SPN-01 | S1 sponsor module first sprint | done | f69be3c48 |
| SPN-02 | S1.1 | done | a9b2d97dc (close) |
| SPN-03 | S2 wallet-credit interface | done | 5c96b0010 |
| SPN-04 | S3 org admin decides what sponsors hear | done | e9cd62e95 |
| SPN-05a | S4 reason on reject / suspend | moved to TD-1255 (no sprint) |  |
| SPN-05b | S4 per-sponsor email log on the detail page | dropped (owner, 17 Dec 2026) |  |
| SPN-05c | S4 CSV export of a sponsor's statement | dropped (owner, 17 Dec 2026) |  |

Old name -> new ID: S1 -> SPN-01; S1.1 -> SPN-02; S2 -> SPN-03; S3 -> SPN-04; S4 -> SPN-05 (split 17 Dec 2026 into 05a, 05b, 05c).

> **Status (17 Dec 2026): done / archived.** SPN-01 to SPN-04 and the sortable tables shipped (on origin/main). Of S4, the reason on reject / suspend is now TD-1255 (no sprint); the email log and the CSV statement export are dropped (owner, 17 Dec 2026; no request in months, and the per-kind email counts already show in the admin panel). Reopen from a real finance or sponsor request.

**Design of record:** <https://claude.ai/code/artifact/9eec1f75-e38d-49d3-9df9-d4ad7a7b9fe3>
(both screens + the email panel, built on real production figures).
**Moved here 2026-07-28** from `.claude/plans/snazzy-whistling-biscuit.md` at sprint close, so the
unbuilt half of the roadmap lives in the repo rather than a scratch file. S1/S1.1/S2 detail is in
`docs/retrospectives/retrospective-2026-07-28-sponsor-fixes-and-credit-ui.md` and
`docs/retrospectives/retrospective-2026-07-27-sponsor-detail-s1.md`.

## Shipped

- **S1 (2026-07-27)** — the sponsor detail page, read-only. Migration `0132` (`last_seen_at`).
- **S1.1 (2026-07-28)** — referral attribution by email, honest last-seen copy, Students column.
- **S2 (2026-07-28)** — the wallet-credit interface: record / sign / void. No migration.
- **S3 (2026-07-28)** — nine editable sponsor emails, each with its own switch. Migration `0133`
  (`sponsor_email_templates` + `sponsor_email_log`). **Platform flag `SPONSOR_COMMS_ENABLED=1` is
  ON**; three templates seeded on, six off for the owner to review. Retro
  `docs/retrospectives/retrospective-2026-07-28-sponsor-comms-s3.md`. Section pruned from this file at close.
- **Tables (2026-07-28)** — sorting on every sponsor-list header except Actions, and the paging
  footer on all four sponsor tables above 10 rows. Client-side (TD-190). Retro
  `docs/retrospectives/retrospective-2026-07-28-sponsor-tables-sort-paginate.md`.

## Owner decisions still governing the remainder (2026-07-27)

1. ~~The three existing hardcoded sponsor emails become editable too, via a `{student_cards}`
   structural token — so the panel covers all eleven and is not a half-truth.~~ *(Done in S3 —
   though the count settled at **nine**, not eleven: `low_balance` and `annual_statement` were
   deferred by the owner as marketing-adjacent against consent we cannot inspect, TD-186.)*
2. Sponsorship history shows the anonymous `pool_ref` only, hyperlinked to the cockpit. *(Done in S1.)*
3. The mockup is approved before any code (CLAUDE.md design-first rule).

---

## SPN-05 [S4] — reason, log, export (05a = TD-1255; 05b and 05c dropped, owner 17 Dec 2026)

- **A suspension or rejection needs a reason.** There is no field for one today. If we start
  emailing the sponsor we must be able to say why — so a mandatory note on reject/suspend, stored,
  shown on the detail page, available to the template as `{reason}`. (A hand-declared serializer
  field needs an explicit `max_length` — L289.)
- **The per-sponsor email log** rendered on the detail page ("Emails we have sent", collapsed).
- **CSV export** of a sponsor's statement — finance will ask, and the payments module already has
  the CSV idiom to copy.

---

## Risks that still apply

- **Anonymity is load-bearing.** Sponsor-facing serializers are allowlists by deliberate design,
  with planted-identifier leak tests. A template placeholder that could resolve to a student's name
  would breach that from a new direction — so the per-kind placeholder allowlist and the
  `unknown_placeholders` guard are not optional.
- **Consent.** `consent_at` / `consent_version` records PDPA consent at registration. Transactional
  account mail (approved, suspended, credit confirmed) is covered; `annual_statement` and
  `low_balance` edge toward marketing and want an owner decision before they are switched on.
- **Tax receipts are a question, not a build.** A donor receipt is only meaningful with LHDN
  s44(6) status, which turns on the Foundation entity question that is still open. Flagged, not
  scoped.
- **Two agents share this repo.** Work in a worktree, stage explicit paths, never `git add -A`.

## Constraint carried from the nav/IA sprint

`halatuju-web/src/lib/navigation.ts` is the one route registry and `navigation.test.ts` fails the
build on drift. **S3 adds no route** — the Emails panel is a badge on `/admin/sponsors`, and nested
dynamic routes are exempt — so it should not trip the guard. A new TOP-LEVEL
`app/admin/<segment>/page.tsx` would need a `NAV_GROUPS` entry **and** an i18n label in en/ms/ta.

## Verification (both sprints)

- `pytest apps/scholarship` — plus: `credit_confirmed` never firing on a draft, placeholder +
  banned-phrase rejection, the template payload's exact key set, and a leak test asserting no
  student identifier can reach a sponsor email.
- `npx jest` — the badge swap, the panel's pure decisions.
- Prod read-only checks: `sponsor_email_log` empty while dark; `SPONSOR_COMMS_ENABLED` unset.
- Migrate-first for S3's migration (hand-written Postgres DDL via MCP, `django_migrations` row,
  RLS + one `service_role` policy), then push. A hand-written `CreateModel` must use
  `BigAutoField` (L113), and run `makemigrations --check` before committing.

## Lessons that bit this module (apply them again)

- **L277** — the admin payload is a curated allowlist and the FE type is a second copy; they change
  in the SAME diff, and `tsc`/`next build` is the check (jest is node-env and never type-checks a page).
- **L252** — for a hard boundary use a plain dict/Serializer, never a `ModelSerializer`.
- **L109** — i18n parity does not prove a key EXISTS; ~47 `sponsorPortal.*` keys shipped as raw key
  paths for four sprints because all three locales were equally missing. New keys go into the
  key-existence guard, and any server-code→copy mapping goes through an allowlist (see
  `creditErrorKey`).
- **L380** — "dark by default" in a comment is not a flag check. S3's panel gates on a real
  `comms_enabled` the backend returns, exactly as the partner card does.
- **2026-07-28** — when a sprint gives a role a new power, re-read that role's SUMMARY row in
  `docs/scholarship/role-matrix.md` and its manual chapter's opening sentence, not only the section
  being added. S3 gives `org_admin` control of what sponsors hear; that is a role power.
