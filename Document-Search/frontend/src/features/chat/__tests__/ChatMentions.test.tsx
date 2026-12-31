// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { SnackbarProvider } from '../../../components/snackbar/SnackbarProvider'

const mocks = vi.hoisted(() => ({ request: vi.fn(), apiFetch: vi.fn() }))
vi.mock('../../documents/api', async importOriginal => ({ ...(await importOriginal<typeof import('../../documents/api')>()), request: mocks.request }))
vi.mock('../../../services/apiFetch', () => ({ apiFetch: mocks.apiFetch }))

import { ChatPage } from '../ChatPage'

const documents = [
  { id: '11111111-1111-4111-8111-111111111111', name: 'invoice.pdf', format: 'pdf', status: 'ready' },
  { id: '22222222-2222-4222-8222-222222222222', name: 'invoice.pdf', format: 'pdf', status: 'ready' },
]

beforeEach(() => {
  window.history.replaceState(null, '', '/chat')
  Element.prototype.scrollTo = vi.fn()
  mocks.request.mockReset()
  mocks.apiFetch.mockReset()
  mocks.request.mockImplementation(async (url: string) => {
    if (url.includes('/documents/paged')) return { items: documents, total: 2, has_more: false }
    if (url === '/api/v1/chat/status') return { enabled: true, available: true, model_available: true, model: 'test' }
    if (url.startsWith('/api/v1/chat/conversations?')) return { items: [], total: 0 }
    if (url === '/api/v1/chat/conversations') return { id: 'conversation', title: 'New chat' }
    if (url.endsWith('/documents')) return []
    if (url.endsWith('/conversation')) return { messages: [], messages_have_more: false, messages_offset: 0 }
    throw new Error(`Unexpected request ${url}`)
  })
  mocks.apiFetch.mockImplementation(async () => new Response('event: completed\ndata: {"content":"Done"}\n\n', { status: 200, headers: { 'content-type': 'text/event-stream' } }))
})
afterEach(() => cleanup())

it('submits multiple selected mentions by ID without changing saved context', async () => {
  render(<SnackbarProvider><ChatPage /></SnackbarProvider>)
  const composer = await screen.findByLabelText('Message DocuVault AI')
  fireEvent.change(composer, { target: { value: '@invoice' } })
  const options = await screen.findAllByRole('option')
  fireEvent.mouseDown(options[0])
  fireEvent.click(options[0])
  await screen.findByText('@invoice.pdf')
  fireEvent.change(composer, { target: { value: '@invoice' } })
  const next = await screen.findAllByRole('option')
  fireEvent.mouseDown(next[1])
  fireEvent.click(next[1])
  await waitFor(() => expect(screen.getAllByText('@invoice.pdf')).toHaveLength(2))
  fireEvent.change(composer, { target: { value: 'Compare totals' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
  await waitFor(() => expect(mocks.apiFetch).toHaveBeenCalled())
  const payload = JSON.parse(mocks.apiFetch.mock.calls[0][1].body as string)
  expect(payload.mentioned_document_ids).toEqual(documents.map(document => document.id))
  expect(payload.content).toContain('Compare totals')
  expect(mocks.request.mock.calls.some(([, options]) => options?.method === 'PUT')).toBe(false)
})
