// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { AuditPage } from '../AuditPage'

vi.mock('../../../services/apiFetch', () => ({
  apiFetch: vi.fn(async (url: string) => ({
    ok: true,
    json: async () => url.includes('/summary')
      ? { total: 1, uploads: 0, searches: 1, downloads: 0, previews: 0, failed: 0 }
      : { items: [{ id: 'private-id', category: 'search', action: 'search', description: 'Hybrid search', status: 'success', document_id: null, document_name: null, search_query: 'leave policy', created_at: '2026-01-01T00:00:00Z', details: { mode: 'hybrid', result_count: 3, conversation_id: 'internal-id', source_documents: [{ id: 'doc-id', name: 'policy.pdf' }] } }], total: 1 },
  })),
}))

afterEach(() => cleanup())

it('shows readable details without internal identifiers or raw JSON', async () => {
  render(<AuditPage />)
  await screen.findByText('Hybrid search')
  fireEvent.click(screen.getByRole('button', { name: 'View activity details' }))
  const dialog = screen.getByRole('dialog')
  expect(within(dialog).getByText('leave policy')).toBeTruthy()
  expect(within(dialog).getByText('Search mode')).toBeTruthy()
  expect(within(dialog).getByText('policy.pdf')).toBeTruthy()
  expect(dialog.textContent).not.toContain('internal-id')
  expect(dialog.textContent).not.toContain('private-id')
  expect(dialog.textContent).not.toContain('doc-id')
  fireEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})
