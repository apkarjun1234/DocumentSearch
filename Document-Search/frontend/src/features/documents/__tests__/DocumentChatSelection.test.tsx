// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { SnackbarProvider } from '../../../components/snackbar/SnackbarProvider'

const mocks = vi.hoisted(() => ({ request: vi.fn() }))
vi.mock('../api', async importOriginal => ({ ...(await importOriginal<typeof import('../api')>()), request: mocks.request }))

import { DocumentLibrary } from '../DocumentLibrary'

afterEach(() => { cleanup(); mocks.request.mockReset() })

it('opens a new conversation with the selected document IDs', async () => {
  window.history.replaceState(null, '', '/documents')
  mocks.request.mockImplementation(async (url: string, options?: RequestInit) => {
    if (url.includes('/documents/paged')) return { items: [
      { id: 'document-1', name: 'one.txt', format: 'txt', status: 'ready', size: 1, created_at: '2026-01-01T00:00:00Z', error: null },
      { id: 'document-2', name: 'two.txt', format: 'txt', status: 'failed', size: 1, created_at: '2026-01-01T00:00:00Z', error: null },
    ], total: 2, offset: 0, has_more: false }
    if (url === '/api/v1/chat/conversations') return { id: 'new-conversation' }
    if (url.endsWith('/documents') && options?.method === 'PUT') return []
    throw new Error(`Unexpected request ${url}`)
  })
  render(<SnackbarProvider><DocumentLibrary /></SnackbarProvider>)
  fireEvent.click(await screen.findByRole('checkbox', { name: 'Select one.txt' }))
  expect((screen.getByRole('checkbox', { name: 'Select two.txt' }) as HTMLInputElement).disabled).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: 'Chat with AI' }))
  await waitFor(() => expect(window.location.pathname).toBe('/chat'))
  expect(window.location.search).toBe('?conversation=new-conversation')
  const put = mocks.request.mock.calls.find(([, options]) => options?.method === 'PUT')
  expect(JSON.parse(put?.[1].body as string)).toEqual({ document_ids: ['document-1'] })
})
