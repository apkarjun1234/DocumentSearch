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

it('opens a row chat with only that document, even when another is selected', async () => {
  window.history.replaceState(null, '', '/documents')
  mocks.request.mockImplementation(async (url: string, options?: RequestInit) => {
    if (url.includes('/documents/paged')) return { items: [
      { id: 'document-1', name: 'one.txt', format: 'txt', status: 'ready', size: 1, created_at: '2026-01-01T00:00:00Z', error: null },
      { id: 'document-2', name: 'two.txt', format: 'txt', status: 'ready', size: 1, created_at: '2026-01-01T00:00:00Z', error: null },
    ], total: 2, offset: 0, has_more: false }
    if (url === '/api/v1/chat/conversations') return { id: 'row-conversation' }
    if (url.endsWith('/documents') && options?.method === 'PUT') return []
    throw new Error(`Unexpected request ${url}`)
  })
  render(<SnackbarProvider><DocumentLibrary /></SnackbarProvider>)
  fireEvent.click(await screen.findByRole('checkbox', { name: 'Select one.txt' }))
  fireEvent.click(screen.getByRole('button', { name: 'Chat with two.txt' }))
  await waitFor(() => expect(window.location.search).toBe('?conversation=row-conversation'))
  const put = mocks.request.mock.calls.find(([, options]) => options?.method === 'PUT')
  expect(JSON.parse(put?.[1].body as string)).toEqual({ document_ids: ['document-2'] })
})

it('asks for confirmation before deleting selected documents', async () => {
  mocks.request.mockImplementation(async (url: string, options?: RequestInit) => {
    if (url.includes('/documents/paged')) return { items: [
      { id: 'document-1', name: 'one.txt', format: 'txt', status: 'ready', size: 1, created_at: '2026-01-01T00:00:00Z', error: null },
    ], total: 1, offset: 0, has_more: false }
    if (options?.method === 'DELETE') return undefined
    throw new Error(`Unexpected request ${url}`)
  })
  render(<SnackbarProvider><DocumentLibrary /></SnackbarProvider>)
  fireEvent.click(await screen.findByRole('checkbox', { name: 'Select one.txt' }))
  expect(screen.getAllByRole('button', { name: 'Download' }).length).toBeGreaterThan(0)
  fireEvent.click(screen.getByRole('button', { name: 'Delete selected' }))
  expect(mocks.request.mock.calls.some(([, options]) => options?.method === 'DELETE')).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'Delete documents' }))
  await waitFor(() => expect(mocks.request).toHaveBeenCalledWith('/api/v1/documents/document-1', { method: 'DELETE' }))
})
