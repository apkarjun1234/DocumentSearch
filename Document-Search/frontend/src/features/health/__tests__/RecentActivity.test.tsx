// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { RecentActivity } from '../RecentActivity'
import { request } from '../../documents/api'

vi.mock('../../documents/api', () => ({ request: vi.fn() }))
afterEach(() => { cleanup(); vi.resetAllMocks() })

it('shows recent recorded events and opens the full audit page', async () => {
  vi.mocked(request).mockResolvedValue({ items: [{ id: '1', description: 'Document uploaded', document_name: 'policy.pdf', status: 'success', created_at: '2026-01-01T00:00:00Z' }] })
  const onViewAll = vi.fn()
  render(<RecentActivity refreshKey={0} onViewAll={onViewAll} />)
  expect(await screen.findByText('Document uploaded')).toBeTruthy()
  expect(screen.getByText('policy.pdf')).toBeTruthy()
  expect(request).toHaveBeenCalledWith('/api/v1/audit-logs?page=1&page_size=5', expect.anything())
  fireEvent.click(screen.getByRole('button', { name: 'View all' }))
  expect(onViewAll).toHaveBeenCalledOnce()
})

it('shows a retry option when activity cannot be loaded', async () => {
  vi.mocked(request).mockRejectedValue(new Error('unavailable'))
  render(<RecentActivity refreshKey={0} onViewAll={vi.fn()} />)
  expect(await screen.findByText('Recent activity is unavailable.')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Retry' })).toBeTruthy()
})
