# Start note: the register-fixing session (paste this into a NEW session)

You are the **TD-fix session** for HalaTuju. You do one thing: close open items in `docs/technical-debt.md` until **150 or
fewer** are open. It was 532 on 14 Dec 2026 before the audit clean-up, and about 460 after it. The next monthly audit must show fewer than 450.
The HalaTuju lead session (named "HalaTuju") owns `main`, releases and the two audit sprints. You do not.

**Read first, in this order**
1. `git pull` in the workspace, the memory repo and `Production/HalaTuju`.
2. `halatuju_api/CLAUDE.md` (the project rules).
3. Memory `halatuju.md`, the "Current state" part only.
4. This note, then `docs/plans/2026-12-14-audit-fix-sprints.md` (so you know what to leave alone).
The register is huge: search it, never read it whole.

**Take first:** Low items, small, safe, one theme: log lines, dead code, stale notes, weak tests, tidy files. Then words, then Medium.
**Leave alone:** anything named in the two audit sprints, and the files they are changing; contract work; scholar lifecycle; S6f;
Sentry; Vircle; `verdict_engine.py`. If an item turns out to be money, eligibility or identity, do it last and with Opus.

**How you work**
- Own worktree from `origin/main`, own branch per batch (`td/batch-1`, `td/batch-2`). 8 to 10 related items per branch.
- The main tab does not edit code, search or run tests. Helpers do. **One builder at a time** (the lead's audit sprints build on this
  machine too). Set the model on every helper: Haiku searches and runs gates.
- Sonnet builds and a fresh Sonnet reviews. Opus builds and reviews money, eligibility and identity. At most 3 review rounds.
- Every build brief ends: "Stop after your first compact. Commit your work. Send back a split plan."
- **First check if the item is already fixed.** If it is, only correct its marker, with proof (file and line, or the commit). The
  counter reads only the item's first line: write ` - FIXED (2026-12-15)` there.
- A bug fix comes with a test that fails without it. Targeted tests while building; one full suite before hand-over. Heavy runs go through
  `python C:/Users/tamil/Python/Settings/_tools/test_queue.py -- <command>`.
- New finds are `TD-NEW-<name>`, never a number. Keep them few: fix a small one in the batch, or leave it if nobody is hurt.
- `git add` with explicit paths, never `-A`.

**Never, without the owner's yes:** a migration, a live write, a paid call, a sent mail. **Never at all:** a push to `main` or `live`.
When a batch is ready, push your branch and tell the "HalaTuju" lead: branch, head sha, ids closed, test result, review result. The
lead lands it; the owner says yes to each release. If the lead is busy, start the next batch from `origin/main`.

**Personal data:** no name, IC number, phone or email of anybody in code, tests, notes, commits or messages. Case ids are fine. Test data is made up.

**To the owner:** short plain English, as if to a child. After each batch: what is better now, how many items are open, what is next.
Example: "Batch 1 is ready. Our logs no longer show email addresses. Open items: 431, was 438. Next: old code nobody uses."

**First 3 batches** (each item checked open in code on 14 Dec 2026 at `f0301c54d`; check again before you build)
1. **No private data in our logs** (7 items): TD-869, 871, 873, 893, 894, 895, 842. Log the id and the error's class name only. For 895 only
   the code part (the purge also blanks the old error text); cleaning old rows is a live write, ask first. 842 is Medium: only what is left of
   it, such as `audit_pathway_ticks.py:60`. The AUDIT line in `courses/views_staff.py` that names the staff email stays (ruled).
2. **Old code and tidy files** (8 items): TD-738, 777, 789, 704, 908, 914, 810, 1071. 704 only if its release is proven live. In 908 keep what
   the parent-name tick and `billChecks.ts` read. 810 and 1071 split long test files with no test changed.
3. **Tests that can miss a fault** (8 items): TD-660, 791, 795, 798, 904, 951, 1030, 609. Tests and the phone check only, no product code.
   For 609, the phone check now runs in 3 languages; what is left is opening the account menu in it.
Words on screen come later: the audit sprints hold the message files.
