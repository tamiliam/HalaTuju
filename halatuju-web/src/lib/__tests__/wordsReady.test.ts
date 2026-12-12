/** #90 bundle trim: callers draw once this resolves, so a failed load must resolve too (English fallback). */
import { loadCatalogue } from '@/lib/messages'
import { wordsReady } from '@/lib/wordsReady'

jest.mock('@/lib/messages', () => ({ loadCatalogue: jest.fn() }))
const load = loadCatalogue as unknown as jest.Mock

beforeEach(() => load.mockReset())

it('English needs no load', async () => {
  await wordsReady('en')
  await wordsReady(undefined)
  expect(load).not.toHaveBeenCalled()
})

it('waits for the catalogue of the language asked for', async () => {
  load.mockResolvedValue({})
  await wordsReady('ta')
  expect(load).toHaveBeenCalledWith('ta')
})

it('a failed load resolves, never rejects', async () => {
  load.mockRejectedValue(new Error('chunk'))
  await expect(wordsReady('ms')).resolves.toBeUndefined()
})
