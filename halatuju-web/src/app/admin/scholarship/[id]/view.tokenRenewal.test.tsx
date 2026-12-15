/**
 * @jest-environment jsdom
 *
 * TD-1073: a sign-in renewal must not wipe what the officer has typed and not yet saved.
 *
 * The cockpit's load effect used to list the token itself, so every renewal (about hourly) re-ran it:
 * it cleared the interview boxes and refilled them from the saved copy. Now it depends on "is there a
 * token" and the case id only. A different case still clears the boxes and reads again (TD-216).
 */
import { act, fireEvent, screen } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit } from '@/test/renderCockpit'
import { buildInterviewSession } from '@/test/adminApplicationDetail'
import { AdminScholarshipDetailView } from './view'

installCockpitConsoleGuard()

const authCell = () => (jest.requireMock('@/lib/admin-auth-context') as
  { __cockpitAuth: { token: string | null } }).__cockpitAuth
const nav = () => jest.requireMock('next/navigation') as { useParams: () => { id: string } }

afterEach(() => { jest.restoreAllMocks() })

const note = () => screen.getByPlaceholderText('admin.scholarship.interview.notePlaceholder') as HTMLTextAreaElement
const reason = () => screen.getByPlaceholderText('admin.scholarship.recordVerdict.reasonPlaceholder') as HTMLTextAreaElement

it('keeps typed boxes when the token is renewed, and clears them when the case changes', async () => {
  const { api, rerender } = renderCockpit({ role: 'super', writes: true, stage: 'interviewing',
    build: { interview_session: buildInterviewSession({ status: 'draft', findings: {} }) } })
  await screen.findByText('Test Student 07')
  await screen.findByPlaceholderText('admin.scholarship.interview.notePlaceholder')
  fireEvent.change(note(), { target: { value: 'They spoke clearly about the bills.' } })
  fireEvent.change(reason(), { target: { value: 'Income is well within the limit.' } })
  expect(api.getScholarshipApplication).toHaveBeenCalledTimes(1)

  // A renewal: the same officer, a new token string.
  authCell().token = 'renewed-token'
  await act(async () => { rerender(<AdminScholarshipDetailView />); await new Promise((r) => setTimeout(r, 0)) })
  expect(note().value).toBe('They spoke clearly about the bills.')
  expect(reason().value).toBe('Income is well within the limit.')
  expect(api.getScholarshipApplication).toHaveBeenCalledTimes(1)

  // Another case: the boxes start empty and the case is read again.
  jest.spyOn(nav(), 'useParams').mockReturnValue({ id: '8' })
  api.getScholarshipApplication.mockClear()
  await act(async () => { rerender(<AdminScholarshipDetailView />); await new Promise((r) => setTimeout(r, 0)) })
  expect(api.getScholarshipApplication).toHaveBeenCalledTimes(1)
  expect(api.getScholarshipApplication.mock.calls[0][0]).toBe(8)
  expect(screen.queryByPlaceholderText('admin.scholarship.interview.notePlaceholder')).toBeNull()
})

it('reloads the case when a DIFFERENT staff account signs in, but not for the same one with a new token', async () => {
  const cell = () => (jest.requireMock('@/lib/admin-auth-context') as
    { __cockpitAuth: { token: string | null; role: { admin_id?: number } | null } }).__cockpitAuth
  const { api, rerender } = renderCockpit({ role: 'super', writes: true, stage: 'interviewing',
    build: { interview_session: buildInterviewSession({ status: 'draft', findings: {} }) } })
  await screen.findByText('Test Student 07')
  expect(api.getScholarshipApplication).toHaveBeenCalledTimes(1)

  // Same person, new token: no reload.
  cell().token = 'renewed-token'
  await act(async () => { rerender(<AdminScholarshipDetailView />); await new Promise((r) => setTimeout(r, 0)) })
  expect(api.getScholarshipApplication).toHaveBeenCalledTimes(1)

  // Another person signs in from another tab: the case is read again, with the new token.
  cell().token = 'second-account-token'
  cell().role = { ...cell().role, admin_id: 9999 }
  await act(async () => { rerender(<AdminScholarshipDetailView />); await new Promise((r) => setTimeout(r, 0)) })
  expect(api.getScholarshipApplication).toHaveBeenCalledTimes(2)
  expect(api.getScholarshipApplication.mock.calls[1][1]).toEqual({ token: 'second-account-token' })
})

it('keeps a Pass rating that is chosen and not yet saved when the token is renewed', async () => {
  const { api, rerender } = renderCockpit({ role: 'super', writes: true, stage: 'interviewing',
    build: { interview_session: buildInterviewSession({ status: 'draft', findings: {} }) } })
  await screen.findByText('Test Student 07')
  const pass = () => document.getElementById('rate-fact-identity-pass') as HTMLButtonElement
  const chosen = () => pass().className.includes('bg-positive-fill')
  expect(chosen()).toBe(false)
  fireEvent.click(pass())
  expect(chosen()).toBe(true)

  authCell().token = 'renewed-token'
  await act(async () => { rerender(<AdminScholarshipDetailView />); await new Promise((r) => setTimeout(r, 0)) })
  expect(chosen()).toBe(true)
  expect(api.getScholarshipApplication).toHaveBeenCalledTimes(1)
})
