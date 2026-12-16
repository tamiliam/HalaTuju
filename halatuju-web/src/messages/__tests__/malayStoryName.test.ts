/**
 * TD-935: the Malay name for the applicant's "Your story" step is "Kisah anda"
 * (the owner's pick), on every screen. The review summary card used "Cerita anda".
 */
import ms from '../ms.json'

function leaves(o: unknown, p: string, out: Array<[string, string]>): void {
  if (typeof o === 'string') out.push([p, o])
  else if (o && typeof o === 'object')
    Object.entries(o as Record<string, unknown>).forEach(([k, v]) => leaves(v, p ? `${p}.${k}` : k, out))
}

describe('Malay story name (TD-935)', () => {
  it('the review summary story card says Kisah anda', () => {
    expect((ms as any).scholarship.summary.section.story).toBe('Kisah anda')
  })
  it('no message still calls the step "Cerita anda"', () => {
    const out: Array<[string, string]> = []
    leaves(ms, '', out)
    expect(out.filter(([, v]) => /cerita anda/i.test(v)).map(([k]) => k)).toEqual([])
  })
})
