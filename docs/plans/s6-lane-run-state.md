# S6 lane run state (Team Work, laptop)

**Grant (owner, 6 Dec, direct):** "Can you start work on s6b? I don't want you stop work. I want all the work under
you to be completed so that we could audit and release the next version."
Scope: build S6a, S6b, S6c, S6d to review-ready, on stacked branches. Landing, data steps and publishing stay with
the lead and the owner's yes. Never push main or side/laptop.

**Brief:** docs/plans/2026-12-06-s6-membership-brief.md (all 8 owner questions ruled; D2 deletes 2 rows).
**Order (owner):** S6a > S6b > S6c > TD-921 (Misc lane); S6d after S5 (live 6 Dec) and S6b.

## Cursor

| Part | Branch | State |
|---|---|---|
| S5 | main | DONE, live 6 Dec (384586c6c), phone check OK |
| S6a | access-s6a (from 384586c6c) | stages 1-3 done (4158d0421, 02a602c40, 39fa7cfce); stages 4-6 (D1 command, drift + nobody-changes tests, docs) building |
| S6b | access-s6b (stacked on access-s6a 39fa7cfce) | 6efbdc829 WIP: invite = bare account, first sign-in joins in one transaction (503 sign_in_retry). Split: 2a (Sonnet) 35 old-order tests - BUILDING; 2b (Opus) reader flip to stored membership, drop REVIEWER_ROLES/REVIEWERS_TAB_ROLES/would_leave_people, writers call explicit join/leave; 2c (Sonnet) Add = members only, Cancel/Revoke delete never-signed-in, Waiting API, make _record_invitation transactional; 2d (Opus) D2 prune_never_signed_in + invitee_pending matrix caller + docs; then web half |
| S6c | access-s6c (stacked on access-s6b) | pending |
| S6d | access-s6d (stacked on access-s6b) | pending |

## Open risks and rules

- NULL design (lead): S6a keeps NULL = label default; D1 fills NULLs; lead checks 0 left; a later small S6a-flip
  makes NULL = no switches with a DB guard. See docs/plans/s6a-deploy-order.md on access-s6a.
- courses migration 0103 clashes with Misc's planned 0103: renumber against origin/main just before push.
- Each part: Opus builder, fresh review, Opus adversarial review (identity/auth), owner phone check after live.
- At most 2 builders at once.

## Stops waiting on the owner

- D1, D2, D3, D4 data steps: owner yes at run time (lead runs them).
- Publishing: owner yes in the lead session.
