/**
 * Role-aware manual — visibility, landing, anchor integrity, FAQ filtering.
 * Pure helpers only (no rendering); guards the role→content contract against drift.
 */
import {
  CHAPTERS, visibleChapters, defaultChapterSlug, resolveTarget, manualRole,
  type ManualRole,
} from '../index'
import {
  FAQ, defaultFaqAudiences, canSeeAllFaq, ALL_FAQ_AUDIENCES, type QA,
} from '../faq'
import type { Audience } from '../types'
import path from 'path'
import { NAV_ITEMS } from '@/lib/navigation'
import { readWeb, walkFloor, floorCount, WEB_ROOT } from '@/test/sourceGuard'
import { manualPerms, GIVEN_BLURB } from '../index'
import { servedPermissions } from '@/test/staffPresets'
import { STAFF_PERMISSIONS } from '@/lib/staffPermissions'
import en from '@/messages/en.json'

// TD-168 (2026-10-04): DERIVED from the registry, never hand-listed. The hand-kept array let the
// finance chapter (Sprint 14) register while every test here stayed green covering nothing new.
// Now a chapter is covered the moment it is registered; the drift test below catches a role
// chapter FILE that never made it into the registry. The per-role assertions stay hand-written —
// they are the contract `visibleChapters` is deliberately role-filtered to keep.
const ROLE_CHAPTERS = floorCount(
  CHAPTERS.filter((c) => c.group === 'role').map((c) => c.slug), 4, 'role chapters',
  'TD-168: org_admin and super must see every role chapter; five were registered on 2026-10-04, four since S6c folded the Finance chapter into General admin.')
const slugs = (role: ManualRole | undefined) => visibleChapters(role).map((c) => c.slug)

describe('chapter visibility per role', () => {
  test('basics + help are always visible', () => {
    for (const r of [undefined, 'reviewer', 'org_admin', 'admin', 'super'] as (ManualRole | undefined)[]) {
      const s = slugs(r)
      expect(s).toEqual(expect.arrayContaining([
        'basics-programme', 'basics-four-checks', 'basics-statuses', 'basics-confidentiality', 'help-getting-help',
      ]))
    }
  })

  test('a single-role staff sees ONLY their own role chapter', () => {
    expect(slugs('reviewer')).toContain('role-reviewer')
    expect(slugs('reviewer')).not.toContain('role-qc')
    expect(slugs('reviewer')).not.toContain('role-org-admin')
    expect(slugs('admin')).toContain('role-admin-general')
    expect(slugs('admin')).not.toContain('role-qc')
  })

  test('S6c: there is no Finance chapter; a leftover finance / qc login reads as Admin / Reviewer', () => {
    expect(CHAPTERS.map((c) => c.slug)).not.toContain('role-finance')
    expect(manualRole({ role: 'finance' })).toBe('admin')
    expect(manualRole({ role: 'qc' })).toBe('reviewer')
    expect(slugs(manualRole({ role: 'finance' }))).toContain('role-admin-general')
  })

  test('the Quality check chapter belongs to the switch: a Reviewer holding it reads its sections', () => {
    expect(slugs('reviewer')).not.toContain('role-qc')
    const seen = visibleChapters('reviewer', ['review', 'qc']).find((c) => c.slug === 'role-qc')!
    expect(seen.sections.length).toBeGreaterThan(0)
  })

  test('org_admin and super see ALL role chapters', () => {
    for (const r of ['org_admin', 'super'] as ManualRole[]) {
      expect(slugs(r)).toEqual(expect.arrayContaining(ROLE_CHAPTERS))
    }
  })

  test('every role chapter file is registered as a role chapter (TD-168 drift test)', () => {
    const why = 'TD-168: a role-*.tsx chapter that is not in CHAPTERS (group "role") is invisible '
      + 'to every reader and to every test above; register it in src/content/manual/index.ts.'
    const files = walkFloor(path.join(WEB_ROOT, 'src', 'content', 'manual'), 5, why, { exts: ['.tsx'] })
      .map((f) => path.basename(f, '.tsx'))
      .filter((b) => b.startsWith('role-'))
    expect(floorCount(files, 4, 'role chapter files', why).sort()).toEqual([...ROLE_CHAPTERS].sort())
  })

  test('a partner / unknown role sees no role chapter', () => {
    expect(manualRole({ role: 'partner' })).toBeUndefined()
    for (const rc of ROLE_CHAPTERS) expect(slugs(undefined)).not.toContain(rc)
  })
})

describe('default landing chapter', () => {
  test.each([
    ['reviewer', 'role-reviewer'],
    ['org_admin', 'role-org-admin'],
    ['admin', 'role-admin-general'],
  ] as [ManualRole, string][])('%s lands on its own chapter', (role, slug) => {
    expect(defaultChapterSlug(role)).toBe(slug)
  })

  test('super and unknown land on the first Basics chapter', () => {
    expect(defaultChapterSlug('super')).toBe('basics-programme')
    expect(defaultChapterSlug(undefined)).toBe('basics-programme')
  })
})

describe('manualRole normalisation', () => {
  test('is_super_admin flag wins', () => {
    expect(manualRole({ role: 'reviewer', is_super_admin: true })).toBe('super')
    expect(manualRole({ role: 'super' })).toBe('super')
  })
  test('concrete roles pass through, others drop', () => {
    expect(manualRole({ role: 'org_admin' })).toBe('org_admin')
    expect(manualRole({ role: 'partner' })).toBeUndefined()
    expect(manualRole(null)).toBeUndefined()
  })
})

describe('resolveTarget (deep links)', () => {
  test('a visible chapter slug resolves to itself', () => {
    expect(resolveTarget('#role-org-admin', 'org_admin')).toEqual({ slug: 'role-org-admin' })
  })
  test('a visible section anchor resolves to its chapter + anchor', () => {
    expect(resolveTarget('#org-admin-assigning', 'org_admin')).toEqual({
      slug: 'role-org-admin', anchor: 'org-admin-assigning',
    })
  })
  test('a hidden chapter falls back to the default (no anchor, no error)', () => {
    // A reviewer deep-linked to the QC chapter lands on their own chapter instead.
    expect(resolveTarget('#role-qc', 'reviewer')).toEqual({ slug: 'role-reviewer' })
    expect(resolveTarget('#qc-gap-floor', 'reviewer')).toEqual({ slug: 'role-reviewer' })
  })
  test('an empty or unknown hash lands on the default chapter', () => {
    expect(resolveTarget('#nope', 'admin')).toEqual({ slug: 'role-admin-general' })
  })
})

describe('anchor integrity', () => {
  test('chapter slugs are unique', () => {
    const s = CHAPTERS.map((c) => c.slug)
    expect(new Set(s).size).toBe(s.length)
  })
  test('section anchors are unique across the whole manual', () => {
    const anchors = CHAPTERS.flatMap((c) => c.sections.map((x) => x.anchor))
    expect(anchors.every((a) => a && a.length > 0)).toBe(true)
    expect(new Set(anchors).size).toBe(anchors.length)
  })
  test('every chapter (a sidebar link) has at least one rendered section', () => {
    for (const c of CHAPTERS) expect(c.sections.length).toBeGreaterThan(0)
  })
})

// TD-297: Payments and Spending moved to the programme group (TD-241, 2026-09-11) and the
// manual's grouping sentence went on placing "the money" under the organisation. The sentence is
// now read against the menu itself, so the next move of a money page makes this red.
describe('"Finding your way around" names each money page in the group the menu puts it in', () => {
  const src = readWeb('src/content/manual/basics-programme.tsx', 'the Basics chapter owns the grouping sentence')
  const sentence = src.match(/The pages are grouped by what they belong to:([\s\S]*?)\. If your organisation/)
  const flat = (s: string) => s.replace(/<[^>]+>/g, '').replace(/\s+/g, ' ')
  test('the sentence is still there', () => { expect(sentence).not.toBeNull() })
  const [orgPart, programmePart] = flat(sentence![1]).split('your programme')
  for (const id of ['payments', 'spending'] as const) {
    test(`${id} is a programme page and the sentence says so`, () => {
      const item = NAV_ITEMS.find((i) => i.id === id)
      expect(item?.scope).toBe('programme')
      const word = id === 'payments' ? 'Payments' : 'Spending'
      expect(programmePart).toContain(word)
      expect(orgPart).not.toContain(word)
    })
  }
  // Review: Billing is money too and stays in the ORGANISATION menu — the sentence must say so,
  // read against the menu's scope rather than against a word.
  test('billing is an organisation page and the sentence puts it there', () => {
    expect(NAV_ITEMS.find((i) => i.id === 'billing')?.scope).toBe('organisation')
    expect(orgPart).toMatch(/billing/i)
    expect(programmePart).not.toMatch(/billing/i)
  })
})

describe('FAQ audience filtering', () => {
  test('every audience has at least one Q&A', () => {
    for (const a of ALL_FAQ_AUDIENCES) expect((FAQ[a] as QA[]).length).toBeGreaterThan(0)
  })
  test('default filter = Everyone + own role', () => {
    expect(defaultFaqAudiences('reviewer')).toEqual(['everyone', 'reviewer'])
    expect(defaultFaqAudiences('org_admin')).toEqual(['everyone', 'org_admin'])
    expect(defaultFaqAudiences('admin')).toEqual(['everyone', 'admin'])
  })
  test('super defaults to all audiences', () => {
    expect(defaultFaqAudiences('super') as Audience[]).toEqual(ALL_FAQ_AUDIENCES)
  })
  test('only org_admin and super may widen to All', () => {
    expect(canSeeAllFaq('org_admin')).toBe(true)
    expect(canSeeAllFaq('super')).toBe(true)
    expect(canSeeAllFaq('reviewer')).toBe(false)
    expect(canSeeAllFaq('admin')).toBe(false)
  })
})

describe('#39 Sprint 4: permissions a person was GIVEN open those sections of other chapters', () => {
  const TEAM: ManualRole[] = ['reviewer', 'admin']
  const asServed = (role: string, permissions: string[]) => manualPerms({ role, permissions })

  test('on its preset every team role still sees ONLY its own role chapter (nothing moved)', () => {
    for (const r of TEAM) {
      const own = visibleChapters(r).map((c) => c.slug)
      expect(visibleChapters(r, asServed(r, servedPermissions(r))).map((c) => c.slug)).toEqual(own)
    }
  })

  test("every tag names a key that only its OWN chapter's preset holds", () => {
    // A tag held by another role's preset would grow that role a chapter it never had.
    for (const c of CHAPTERS.filter((x) => x.group === 'role' && x.role)) {
      for (const sec of c.sections.filter((x) => x.perm)) {
        expect(STAFF_PERMISSIONS).toContain(sec.perm)
        for (const r of TEAM.filter((x) => x !== c.role)) {
          expect([r, servedPermissions(r).includes(sec.perm!)]).toEqual([r, false])
        }
      }
    }
  })

  test("Rohini (Reviewer + Spending) reads her chapter whole and ONLY the Spending section of General admin", () => {
    const seen = visibleChapters('reviewer', asServed('reviewer', ['review', 'spending']))
    const admin = seen.find((c) => c.slug === 'role-admin-general')!
    expect(admin.sections.map((x) => x.anchor)).toEqual(['admin-general-spending'])
    expect(admin.blurb).toBe(GIVEN_BLURB)
    const own = seen.find((c) => c.slug === 'role-reviewer')!
    expect(own.sections.length).toBe(CHAPTERS.find((c) => c.slug === 'role-reviewer')!.sections.length)
    // A deep link to that section resolves for her, and to nobody without Spending.
    expect(resolveTarget('#admin-general-spending', 'reviewer', ['review', 'spending']))
      .toEqual({ slug: 'role-admin-general', anchor: 'admin-general-spending' })
    expect(resolveTarget('#admin-general-spending', 'reviewer', ['review']).slug).toBe('role-reviewer')
  })

  test("Admin + Review opens the reviewer's case-work sections, never the reviewer overview", () => {
    const rev = visibleChapters('admin', asServed('admin', ['review', 'payments_approve']))
      .find((c) => c.slug === 'role-reviewer')!
    expect(rev.sections.map((x) => x.anchor)).toContain('reviewer-working-a-case')
    expect(rev.sections.map((x) => x.anchor)).not.toContain('reviewer-overview')
  })

  test('S6c: the four Payments sections follow the Approve payments switch', () => {
    const sections = (r: ManualRole | undefined, perms: string[]) =>
      (visibleChapters(r, perms).find((c) => c.slug === 'role-admin-general')?.sections ?? []).map((x) => x.anchor)
    const tagged = CHAPTERS.find((c) => c.slug === 'role-admin-general')!.sections
      .filter((x) => x.perm === 'payments_approve').map((x) => x.anchor)
    expect(tagged).toEqual(['admin-payments-where', 'admin-payments-approving', 'admin-payments-not-right', 'admin-payments-funding-summary'])
    expect(sections('admin', ['review', 'payments_approve'])).toEqual(expect.arrayContaining(tagged))
    for (const a of tagged) expect(sections('admin', ['review'])).not.toContain(a)
    for (const a of tagged) expect(sections('org_admin', [])).toContain(a)
    for (const a of tagged) expect(sections('super', [])).toContain(a)
  })

  test('S6c: the qc-overview section opens for a Reviewer holding the qc switch only', () => {
    const qc = (perms: string[]) => visibleChapters('reviewer', perms).find((c) => c.slug === 'role-qc')
    expect(qc(['review', 'qc'])?.sections.map((x) => x.anchor)).toContain('qc-overview')
    expect(qc(['review'])).toBeUndefined()
  })

  test('an organisation admin, a super and a partner carry no given permissions', () => {
    expect(manualPerms({ role: 'org_admin', permissions: ['see_all', 'qc'] })).toEqual([])
    expect(manualPerms({ role: 'reviewer', is_super_admin: true, permissions: ['review'] })).toEqual([])
    expect(manualPerms({ role: 'partner', permissions: ['review'] })).toEqual([])
    expect(manualPerms(null)).toEqual([])
  })

  test('the org admin chapter carries "Changing what someone can do"', () => {
    const org = CHAPTERS.find((c) => c.slug === 'role-org-admin')!
    expect(org.sections.map((x) => x.anchor)).toContain('org-admin-permissions')
  })

  test('every editable permission has a name and a description in the admin words', () => {
    const perm = (en as unknown as { admin: { perm: Record<string, { name: string; desc: string }> } })
      .admin.perm
    for (const k of STAFF_PERMISSIONS.filter((x) => x !== 'manage_team')) {
      expect([k, !!perm[k]?.name, !!perm[k]?.desc]).toEqual([k, true, true])
    }
  })
})

// TD-126: the three interview-scheduling screenshots shipped in public/ are wired into the Guide.
describe('reviewer guide scheduling screenshots (TD-126)', () => {
  test('each scheduling PNG is used by a section and exists on disk', () => {
    const fs = require('fs') as typeof import('fs')
    const reviewer = CHAPTERS.find((c) => c.slug === 'role-reviewer')
    const imgs = (reviewer?.sections ?? []).map((s) => s.img)
    for (const n of ['scheduling-1-propose', 'scheduling-2-proposed', 'scheduling-3-booked']) {
      const url = `/reviewer-guide/${n}.png`
      expect(imgs).toContain(url)
      expect(fs.existsSync(path.join(WEB_ROOT, 'public', url))).toBe(true)
    }
  })
})

describe('chip standard S9 C: the Guide and FAQ describe the served chips', () => {
  // TD-1007 scope: exactly these two files, no wider. The "fallback" and "B40" bans belong to this chip
  // passage only. "B40" in basics-programme.tsx is the programme's real name, so the whole Guide must not be banned.
  test('basics-four-checks.tsx and faq-reviewer.tsx only: the server sends the chips, the student screen still works out three things, a no-chip document is a grey Unread pill; no "fallback", no "B40"', () => {
    for (const f of ['basics-four-checks.tsx', 'faq-reviewer.tsx']) {
      const src = readWeb(`src/content/manual/${f}`, 'the chip pill passage').replace(/\s+/g, ' ')
      expect(src).toContain('Document chips and the pill come from the server. The student screen still works out three things itself: the supporting-document chip, the genuineness note, and when the IC and SPM results cards fold into a green done summary. The officer screen works out none of them. When the server sends no chips, the officer screen shows a grey')
      expect(src).toContain('and the student screen shows no status apart from those three.')
      expect(src).not.toMatch(/fallback/i)
      expect(src).not.toMatch(/B40/)
    }
  })
})
