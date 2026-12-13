# Brief — HalaTuju Data Safety S0: finish the audit (read-only)

(Station brief C:/Users/tamil/.claude/plans/halatuju-data-safety-s0-brief.md, received from the lead 10 Dec 2026; paths adapted to the laptop. Runs in the laptop session "Wipe Guard" on branch wipe-guard.)

Read the approved roadmap first: docs/plans/data-safety-roadmap.md (all four decisions = A).

## Goal
Close the "not yet audited" list, so the S1-S4 scopes are final. Read only.

## Audit these, each with a file:line, the fields at risk, what can trigger it, and a severity (High/Medium/Low)
1. The /profile page PUT payload (halatuju-web): which fields it sends, and whether it can send blanks or stale values.
2. Consent withdrawal: what it changes or deletes on a submitted case.
3. Management commands and crons that write live rows: reextract_documents, reextract_offers,
   align_profile_names_to_ic, align_institution_to_catalogue, split_combined_results, standardise_*, repair_*,
   refresh_sponsor_profiles, purge_sponsor_referrals, lapse_expired_offers, plus any newer live-writing command
   (e.g. rechip_salary_vouchers, align_route_to_documents). For each: default preview or write; can it blank or
   replace student data.
4. Other deletes: outcomes.py ~L139, views_staff.py ~L190, saved_courses.py.
5. Case 458 (profile_complete): its activity log for writes after its Submit (25 Nov). Did the mother's job go
   blank after Submit, or was it blank at Submit?

## Rules
- No code changes. No live writes. Live DB: SELECT only, counts/IDs/field names only, each read wrapped in
  BEGIN READ ONLY; ... COMMIT; one SELECT per call; never a session-level read-only on the :6543 pooler.
  No names, NRICs, phones or emails in any output.
- Never open or print .env or .env.local. Never re-extract or download live documents. No paid calls.
- Set `model` on every Agent call.

## Output
1. A findings table in the roadmap file (same shape as the existing table); S1-S4 scopes updated if needed.
2. Commit the roadmap on the local branch (explicit paths, -F, no backticks, Co-Authored-By line). Never push to main.
   Send the lead the branch name and head sha.
3. A new High finding goes to the lead at once.
