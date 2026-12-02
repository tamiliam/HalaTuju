/**
 * @jest-environment jsdom
 */
/**
 * TD-803: the document retry controls keep a 44px touch height. The student's "Try again" under a failed
 * income-answer save is at least 44px (min-h-11 = 2.75rem); the officer's drawer Re-run is 44px on a phone.
 * jsdom has no layout, so the test pins the height classes.
 */
import { render } from '@testing-library/react'
import { readFileSync } from 'fs'
import { join } from 'path'
import { SaveFailedAlert } from './failedSaves'

test('the failed-save Try again button has a 44px minimum height', () => {
  const { getByRole } = render(
    <SaveFailedAlert saves={{ failed: { income_route: 'str' }, pending: {} }} fields={['income_route']}
      onRetry={() => {}} iq={(k) => k} />)
  expect(getByRole('button').className).toContain('min-h-11')
  expect(getByRole('button').className).not.toMatch(/\b(h-10|min-h-10)\b/)
})

test('the drawer Re-run button has a 44px minimum height on a phone', () => {
  const src = readFileSync(join(__dirname, '../../app/admin/scholarship/[id]/view/DocumentsDrawer.tsx'), 'utf8')
  const line = src.split('\n').find((l) => l.includes('max-md:min-h-11') && l.includes('text-ground-500'))
  expect(line).toBeDefined()
  expect(line).toContain('max-md:min-w-11')
})
