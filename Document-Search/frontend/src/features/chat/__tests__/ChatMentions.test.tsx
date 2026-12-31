// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { SnackbarProvider } from '../../../components/snackbar/SnackbarProvider'
import { ApiError } from '../../documents/api'

const mocks = vi.hoisted(() => ({ request: vi.fn(), apiFetch: vi.fn() }))
vi.mock('../../documents/api', async importOriginal => ({ ...(await importOriginal<typeof import('../../documents/api')>()), request: mocks.request }))
vi.mock('../../../services/apiFetch', () => ({ apiFetch: mocks.apiFetch }))

import { ChatPage } from '../ChatPage'

const documents = [
  { id: '11111111-1111-4111-8111-111111111111', name: 'invoice.pdf', format: 'pdf', status: 'ready' },
  { id: '22222222-2222-4222-8222-222222222222', name: 'invoice.pdf', format: 'pdf', status: 'ready' },
]

beforeEach(() => {
  const storage = new Map<string, string>()
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => { storage.set(key, value) },
    removeItem: (key: string) => { storage.delete(key) },
  } })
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

it.each(['context', 'conversation'])('clears a deleted conversation when the %s request returns not found', async missing => {
  const deletedId = 'deleted-conversation'
  window.localStorage.setItem('docuvault.chat.activeConversation', deletedId)
  window.history.replaceState(null, '', `/chat?conversation=${deletedId}`)
  mocks.request.mockImplementation(async (url: string) => {
    if (url === '/api/v1/chat/status') return { enabled: true, available: true, model_available: true, model: 'test' }
    if (url.startsWith('/api/v1/chat/conversations?')) return { items: [], total: 0 }
    if (url === `/api/v1/chat/conversations/${deletedId}/documents`) {
      if (missing === 'context') throw new ApiError('Conversation not found.', 'conversation_not_found')
      return []
    }
    if (url === `/api/v1/chat/conversations/${deletedId}`) {
      if (missing === 'conversation') throw new ApiError('Conversation not found.', 'conversation_not_found')
      return { messages: [], messages_have_more: false, messages_offset: 0 }
    }
    throw new Error(`Unexpected request ${url}`)
  })
  render(<SnackbarProvider><ChatPage /></SnackbarProvider>)
  await waitFor(() => expect(window.localStorage.getItem('docuvault.chat.activeConversation')).toBeNull())
  expect(new URLSearchParams(window.location.search).has('conversation')).toBe(false)
  expect(await screen.findByText('All Documents (Default)')).toBeTruthy()
  expect(screen.queryByText(/Could not load document context/i)).toBeNull()
  expect((screen.getByLabelText('Message DocuVault AI') as HTMLTextAreaElement).disabled).toBe(false)
})

it('keeps the conversation selected when context loading fails temporarily', async () => {
  window.localStorage.setItem('docuvault.chat.activeConversation', 'existing-conversation')
  window.history.replaceState(null, '', '/chat?conversation=existing-conversation')
  mocks.request.mockImplementation(async (url: string) => {
    if (url === '/api/v1/chat/status') return { enabled: true, available: true, model_available: true, model: 'test' }
    if (url.startsWith('/api/v1/chat/conversations?')) return { items: [], total: 0 }
    if (url.endsWith('/documents')) throw new ApiError('Service unavailable.', 'database_unavailable')
    if (url.endsWith('/existing-conversation')) return { messages: [], messages_have_more: false, messages_offset: 0 }
    throw new Error(`Unexpected request ${url}`)
  })
  render(<SnackbarProvider><ChatPage /></SnackbarProvider>)
  expect(await screen.findByText('Could not load document context: Service unavailable.')).toBeTruthy()
  expect(window.localStorage.getItem('docuvault.chat.activeConversation')).toBe('existing-conversation')
  expect(new URLSearchParams(window.location.search).get('conversation')).toBe('existing-conversation')
})

it('submits multiple selected mentions by ID without changing saved context', async () => {
  render(<SnackbarProvider><ChatPage /></SnackbarProvider>)
  const composer = await screen.findByLabelText('Message DocuVault AI')
  fireEvent.change(composer, { target: { value: '@invoice' } })
  const options = await screen.findAllByRole('option')
  fireEvent.mouseDown(options[0])
  fireEvent.click(options[0])
  await screen.findByText('@invoice.pdf')
  expect(screen.getByText('Mentioned Documents (1)')).toBeTruthy()
  fireEvent.change(composer, { target: { value: '@invoice' } })
  const next = await screen.findAllByRole('option')
  fireEvent.mouseDown(next[1])
  fireEvent.click(next[1])
  await waitFor(() => expect(screen.getAllByText('@invoice.pdf')).toHaveLength(2))
  expect(screen.getByText('Mentioned Documents (2)')).toBeTruthy()
  fireEvent.change(composer, { target: { value: 'Compare totals' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
  await waitFor(() => expect(mocks.apiFetch).toHaveBeenCalled())
  const payload = JSON.parse(mocks.apiFetch.mock.calls[0][1].body as string)
  expect(payload.mentioned_document_ids).toEqual(documents.map(document => document.id))
  expect(payload.content).toContain('Compare totals')
  expect(mocks.request.mock.calls.some(([, options]) => options?.method === 'PUT')).toBe(false)
})

it('shows the response scope and refreshes the cleared selection after completion', async () => {
  window.history.replaceState(null, '', '/chat?conversation=conversation')
  let completed = false
  mocks.request.mockImplementation(async (url: string) => {
    if (url === '/api/v1/chat/status') return { enabled: true, available: true, model_available: true, model: 'test' }
    if (url.startsWith('/api/v1/chat/conversations?')) return { items: [], total: 0 }
    if (url.endsWith('/documents')) return completed ? [] : [documents[0]]
    if (url.endsWith('/conversation')) return { messages: completed ? [
      { id: 'answer', role: 'assistant', status: 'completed', content: 'No matching passages.', attribution_status: 'no_results', sources: [], scope_documents: [{ document_id: documents[0].id, document_name: documents[0].name }] },
    ] : [], messages_have_more: false, messages_offset: 0 }
    throw new Error(`Unexpected request ${url}`)
  })
  mocks.apiFetch.mockImplementation(async () => {
    completed = true
    return new Response('event: completed\ndata: {"content":"No matching passages."}\n\n', { status: 200 })
  })
  render(<SnackbarProvider><ChatPage /></SnackbarProvider>)
  await screen.findByText('Selected Documents (1)')
  fireEvent.change(screen.getByLabelText('Message DocuVault AI'), { target: { value: 'What is in this document?' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
  await screen.findByText('Documents selected for this response')
  await screen.findByText('All Documents (Default)')
  expect(screen.getByText('invoice.pdf')).toBeTruthy()
})
