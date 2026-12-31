import { isValidElement, useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import {
  Alert, Box, Button, Chip, CircularProgress, Collapse, Dialog, DialogActions, DialogContent, DialogTitle,
  Divider, Drawer, IconButton, InputAdornment, InputBase, List, ListItemButton, Menu, MenuItem, Paper,
  Stack, TextField, Tooltip, Typography, SvgIcon,
} from '@mui/material'
import { alpha } from '@mui/material/styles'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ApiError, request } from '../documents/api'
import { apiFetch } from '../../services/apiFetch'
import { DocumentPreviewDialog, type PreviewDocument } from '../../components/DocumentPreviewDialog'
import { DocumentActionIcon } from '../documents/DocumentActionIcon'
import { useSnackbar } from '../../components/snackbar/useSnackbar'
import { CodeBlock } from './CodeBlock'
import { formatChatError } from './formatChatError'
import { DocumentContext, documentLabel, mentionQueryBeforeCursor, useDocumentSearch, type ContextDocument } from './DocumentContext'
import './chatMarkdown.css'

type Conversation = { id: string; title: string; model: string; created_at: string; updated_at: string; last_message_at: string }
type Source = { source_identifier: string; document_id: string | null; document_name: string; document_format: string | null; page_number: number | null; section_name: string | null; chunk_id: string; source_excerpt: string; relevance_score: number; contribution_percentage?: number | null }
type DocumentSourceSnippet = { source_identifier: string; chunk_id: string; page_number: number | null; section_name: string | null; source_excerpt: string; relevance_score: number; contribution_percentage?: number | null }
type DocumentSource = { document_id: string | null; document_name: string; document_format: string | null; contribution_percentage?: number | null; chunk_ids: string[]; page_numbers: number[]; max_relevance_score: number; snippets: DocumentSourceSnippet[] }
type Message = { id: string; role: 'user' | 'assistant'; content: string; status: 'pending' | 'generating' | 'completed' | 'cancelled' | 'failed'; created_at?: string; execution_time_ms?: number | null; retrieval_mode?: 'hybrid' | 'keyword'; error_message?: string | null; sources: Source[]; scope_documents?: { document_id: string; document_name: string }[]; document_sources?: DocumentSource[]; total_contribution?: number | null; attribution_status?: string | null }
type ChatStatus = { enabled: boolean; available: boolean; model_available: boolean; model: string; embedding_status?: 'loading' | 'ready' | 'failed'; error?: string | null }
type Confirmation = { kind: 'delete' | 'clear'; conversation?: Conversation }
type EventPacket = { event: string; data: Record<string, unknown> }
const activeConversationStorageKey = 'docuvault.chat.activeConversation'

const SUGGESTION_PROMPTS = [
  'Summarize the employee leave policy.',
  'Compare the information in my project documents.',
  'Which documents describe data security?',
  'What requirements are listed in the available documents?',
] as const

function initialConversationId() {
  const fromUrl = new URLSearchParams(window.location.search).get('conversation')
  if (fromUrl) return fromUrl
  try { return window.localStorage.getItem(activeConversationStorageKey) ?? '' } catch { return '' }
}

function persistConversationId(id: string) {
  const url = new URL(window.location.href)
  if (id) {
    url.searchParams.set('conversation', id)
    try { window.localStorage.setItem(activeConversationStorageKey, id) } catch { /* URL state still restores the selection. */ }
  } else {
    url.searchParams.delete('conversation')
    try { window.localStorage.removeItem(activeConversationStorageKey) } catch { /* Selection can still be cleared in memory. */ }
  }
  window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`)
}

const actionPaths = {
  add: 'M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6z',
  sidebar: 'M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zm1 2v10h4V7H5zm6 0v10h8V7h-8z',
  copy: 'M16 1H4c-1.1 0-2 .9-2 2v14h2V3h12zm3 4H8c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h11c1.1 0 2-.9 2-2V7c0-1.1-.9-2-2-2zm0 16H8V7h11z',
  check: 'M9 16.17 4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z',
  edit: 'M3 17.25V21h3.75L17.81 9.94l-3.75-3.75zM20.71 7.04a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75z',
  stop: 'M7 7h10v10H7z',
  arrowUp: 'M12 4 5 11l1.42 1.42L11 7.83V20h2V7.83l4.58 4.59L19 11z',
  arrowRight: 'M10 6 8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z',
  refresh: 'M17.65 6.35A7.95 7.95 0 0 0 12 4a8 8 0 1 0 7.93 9h-2.02A6 6 0 1 1 12 6c1.66 0 3.14.69 4.22 1.78L13 11h7V4z',
  chat: 'M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z',
  spark: 'M12 2l1.9 5.8a2 2 0 0 0 1.3 1.3L21 11l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 20l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 11l5.8-1.9a2 2 0 0 0 1.3-1.3L12 2z',
  chevronDown: 'M7.41 8.59 12 13.17l4.59-4.58L18 10l-6 6-6-6z',
  chevronUp: 'M7.41 15.41 12 10.83l4.59 4.58L18 14l-6-6-6 6z',
  document: 'M14 2H6c-1.1 0-2 .9-2 2v16c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V8l-6-6zm4 18H6V4h7v5h5v11z',
  close: 'M18.3 5.7 16.9 4.3 12 9.2 7.1 4.3 5.7 5.7l4.9 4.9-4.9 4.9 1.4 1.4 4.9-4.9 4.9 4.9 1.4-1.4-4.9-4.9z',
  more: 'M6 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm6 0a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm6 0a2 2 0 1 0 0 4 2 2 0 0 0 0-4z',
} as const

function formatDuration(ms?: number | null): string {
  if (!ms || ms < 0) return ''
  if (ms < 1000) return `${Math.round(ms)} ms`
  const seconds = ms / 1000
  if (seconds < 60) return `${seconds.toFixed(1)}s`
  const minutes = Math.floor(seconds / 60)
  const remainder = Math.round(seconds % 60)
  return `${minutes}m ${remainder}s`
}

function formatPercentage(value: number): string {
  const rounded = Math.round(value * 10) / 10
  return Number.isInteger(rounded) ? `${rounded}%` : `${rounded.toFixed(1)}%`
}

function groupSourcesFallback(sources: Source[]): DocumentSource[] {
  const grouped = new Map<string, DocumentSource>()
  for (const source of sources) {
    const key = source.document_id ?? `name:${source.document_name}`
    let entry = grouped.get(key)
    if (!entry) {
      entry = {
        document_id: source.document_id,
        document_name: source.document_name,
        document_format: source.document_format,
        contribution_percentage: null,
        chunk_ids: [],
        page_numbers: [],
        max_relevance_score: source.relevance_score,
        snippets: [],
      }
      grouped.set(key, entry)
    }
    if (source.chunk_id && !entry.chunk_ids.includes(source.chunk_id)) entry.chunk_ids.push(source.chunk_id)
    if (source.page_number !== null && !entry.page_numbers.includes(source.page_number)) entry.page_numbers.push(source.page_number)
    if (source.relevance_score > entry.max_relevance_score) entry.max_relevance_score = source.relevance_score
    entry.snippets.push({
      source_identifier: source.source_identifier,
      chunk_id: source.chunk_id,
      page_number: source.page_number,
      section_name: source.section_name,
      source_excerpt: source.source_excerpt,
      relevance_score: source.relevance_score,
      contribution_percentage: source.contribution_percentage ?? null,
    })
  }
  return [...grouped.values()].map((entry) => ({
    ...entry,
    page_numbers: [...entry.page_numbers].sort((a, b) => a - b),
  }))
}

function sourceDomId(messageId: string, identifier: string): string {
  return `source-${messageId}-${identifier}`
}

function ActionGlyph({ name, size = 18 }: { name: keyof typeof actionPaths; size?: number }) {
  return <SvgIcon sx={{ fontSize: size }} aria-hidden="true"><path d={actionPaths[name]} /></SvgIcon>
}

function conversationGroup(dateValue: string) {
  const date = new Date(dateValue)
  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const day = new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime()
  const diff = Math.floor((today - day) / 86_400_000)
  if (diff <= 0) return 'Today'
  if (diff === 1) return 'Yesterday'
  if (diff < 7) return 'Previous 7 days'
  return 'Older'
}

function parseSseBlock(block: string): EventPacket | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    const normalized = line.endsWith('\r') ? line.slice(0, -1) : line
    if (normalized.startsWith('event:')) event = normalized.slice(6).trim()
    else if (normalized.startsWith('data:')) data.push(normalized.slice(5).trimStart())
  }
  if (!data.length) return null
  try {
    return { event, data: JSON.parse(data.join('\n')) as Record<string, unknown> }
  } catch {
    return null
  }
}

function statusMeta(status: ChatStatus | null): { color: string; label: string; pulse: boolean } {
  if (!status) return { color: '#94A39B', label: 'Checking model status…', pulse: true }
  if (status.enabled === false) return { color: '#94A39B', label: 'AI chat disabled', pulse: false }
  if (!status.available || !status.model_available) return { color: '#C23B32', label: 'Local model unavailable', pulse: false }
  if (status.embedding_status === 'loading') return { color: '#C87D16', label: 'Search model loading…', pulse: true }
  if (status.embedding_status === 'failed') return { color: '#C87D16', label: 'Search model unavailable', pulse: false }
  return { color: '#18794E', label: 'Ready · Local documents', pulse: false }
}

export function ChatPage() {
  const notify = useSnackbar()
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [conversationTotal, setConversationTotal] = useState(0)
  const [loadingMoreConversations, setLoadingMoreConversations] = useState(false)
  const [activeId, setActiveId] = useState(initialConversationId)
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState('')
  const [context, setContext] = useState<ContextDocument[] | null>(null)
  const [contextSaving, setContextSaving] = useState(false)
  const [contextError, setContextError] = useState('')
  const [contextReload, setContextReload] = useState(0)
  const [mentions, setMentions] = useState<ContextDocument[]>([])
  const [mentionQuery, setMentionQuery] = useState<string | null>(null)
  const [mentionIndex, setMentionIndex] = useState(0)
  const mentionSearch = useDocumentSearch(mentionQuery ?? '', mentionQuery !== null)
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<ChatStatus | null>(null)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [messagesLoading, setMessagesLoading] = useState(false)
  const [messagesHaveMore, setMessagesHaveMore] = useState(false)
  const [messagesOffset, setMessagesOffset] = useState(0)
  const [olderLoading, setOlderLoading] = useState(false)
  const [sidebarLoading, setSidebarLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [preview, setPreview] = useState<{ document: PreviewDocument; page: number | null } | null>(null)
  const [confirm, setConfirm] = useState<Confirmation | null>(null)
  const [renameTarget, setRenameTarget] = useState<Conversation | null>(null)
  const [renameValue, setRenameValue] = useState('')
  const [menuAnchor, setMenuAnchor] = useState<HTMLElement | null>(null)
  const [menuConversation, setMenuConversation] = useState<Conversation | null>(null)
  const [streamStage, setStreamStage] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const activeRef = useRef(activeId)
  const streamController = useRef<AbortController | null>(null)
  const streamMessageId = useRef<string | null>(null)
  const messagesPane = useRef<HTMLDivElement>(null)
  const composerRef = useRef<HTMLTextAreaElement>(null)
  const nearBottom = useRef(true)
  const loadSequence = useRef(0)

  const activeConversation = useMemo(() => conversations.find((item) => item.id === activeId), [conversations, activeId])
  const modelStatus = statusMeta(status)

  const clearMissingConversation = useCallback((id: string) => {
    if (activeRef.current !== id) return
    activeRef.current = ''
    loadSequence.current += 1
    setActiveId('')
    persistConversationId('')
    setConversations(current => current.filter(conversation => conversation.id !== id))
    setMessages([])
    setMessagesLoading(false)
    setMessagesHaveMore(false)
    setMessagesOffset(0)
    setContext([])
    setContextError('')
    setMentions([])
    setMentionQuery(null)
  }, [])

  const selectConversation = useCallback((id: string) => {
    if (activeRef.current) setDrafts((current) => ({ ...current, [activeRef.current]: draft }))
    activeRef.current = id
    setActiveId(id)
    persistConversationId(id)
    setMessages([])
    setContext(null)
    setMentions([])
    setMentionQuery(null)
    setDraft(drafts[id] ?? '')
    setSidebarOpen(false)
  }, [draft, drafts])

  const loadConversations = useCallback(async (search: string) => {
    setSidebarLoading(true)
    try {
      const result = await request<{ items: Conversation[]; total: number }>(`/api/v1/chat/conversations?page=1&page_size=100${search.trim() ? `&query=${encodeURIComponent(search.trim())}` : ''}`)
      setConversations(result.items)
      setConversationTotal(result.total)
    } catch (error) {
      notify({ message: (error as Error).message, severity: 'error' })
    } finally {
      setSidebarLoading(false)
    }
  }, [notify])

  async function loadMoreConversations() {
    if (loadingMoreConversations || conversations.length >= conversationTotal) return
    const page = Math.floor(conversations.length / 100) + 1
    setLoadingMoreConversations(true)
    try {
      const result = await request<{ items: Conversation[]; total: number }>(`/api/v1/chat/conversations?page=${page}&page_size=100${query.trim() ? `&query=${encodeURIComponent(query.trim())}` : ''}`)
      setConversations((current) => {
        const known = new Set(current.map((item) => item.id))
        return [...current, ...result.items.filter((item) => !known.has(item.id))]
      })
      setConversationTotal(result.total)
    } catch (error) { notify({ message: (error as Error).message, severity: 'error' }) }
    finally { setLoadingMoreConversations(false) }
  }

  useEffect(() => { void loadConversations('') }, [loadConversations])
  useEffect(() => {
    if (!activeId) { setContext([]); setContextError(''); return }
    const controller = new AbortController()
    setContext(null)
    setContextError('')
    void request<ContextDocument[]>(`/api/v1/chat/conversations/${activeId}/documents`, { signal: controller.signal }).then((documents) => {
      if (!controller.signal.aborted && activeRef.current === activeId) setContext(documents)
    }).catch((error: Error) => {
      if (error.name === 'AbortError' || activeRef.current !== activeId) return
      if (error instanceof ApiError && error.code === 'conversation_not_found') clearMissingConversation(activeId)
      else setContextError(`Could not load document context: ${error.message}`)
    })
    return () => controller.abort()
  }, [activeId, contextReload, clearMissingConversation])
  useEffect(() => {
    const timer = window.setTimeout(() => { void loadConversations(query) }, query ? 250 : 0)
    return () => window.clearTimeout(timer)
  }, [query, loadConversations])
  useEffect(() => {
    const controller = new AbortController()
    void request<ChatStatus>('/api/v1/chat/status', { signal: controller.signal }).then(setStatus).catch((error: Error) => {
      if (error.name !== 'AbortError') setStatus({ enabled: true, available: false, model_available: false, model: 'Local model', error: error.message })
    })
    return () => controller.abort()
  }, [])
  useEffect(() => {
    const current = ++loadSequence.current
    if (!activeId) { setMessages([]); setMessagesLoading(false); setMessagesHaveMore(false); setMessagesOffset(0); return }
    const controller = new AbortController()
    setMessagesLoading(true)
    void request<{ messages: Message[]; messages_have_more: boolean; messages_offset: number }>(`/api/v1/chat/conversations/${activeId}`, { signal: controller.signal }).then((result) => {
      if (current === loadSequence.current && activeRef.current === activeId) {
        setMessages(result.messages)
        setMessagesHaveMore(result.messages_have_more)
        setMessagesOffset(result.messages_offset)
      }
    }).catch((error: Error) => {
      if (error.name === 'AbortError' || current !== loadSequence.current || activeRef.current !== activeId) return
      if (error instanceof ApiError && error.code === 'conversation_not_found') clearMissingConversation(activeId)
      else notify({ message: error.message, severity: 'error' })
    }).finally(() => { if (current === loadSequence.current) setMessagesLoading(false) })
    return () => controller.abort()
  }, [activeId, notify, clearMissingConversation])
  useEffect(() => {
    if (nearBottom.current) messagesPane.current?.scrollTo({ top: messagesPane.current.scrollHeight, behavior: 'smooth' })
  }, [messages, streamStage])
  useEffect(() => () => streamController.current?.abort(), [])

  async function createConversation() {
    try {
      const created = await request<Conversation>('/api/v1/chat/conversations', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) })
      setConversations((current) => [created, ...current.filter((item) => item.id !== created.id)])
      selectConversation(created.id)
      setMessages([])
      composerRef.current?.focus()
    } catch (error) { notify({ message: (error as Error).message, severity: 'error' }) }
  }

  async function updateContext(documents: ContextDocument[]) {
    if (contextSaving || busy) return
    setContextSaving(true)
    let createdId = ''
    try {
      let id = activeRef.current
      if (!id) {
        const created = await request<Conversation>('/api/v1/chat/conversations', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
        id = created.id
        createdId = id
        setConversations(current => [created, ...current])
      }
      const saved = await request<ContextDocument[]>(`/api/v1/chat/conversations/${id}/documents`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ document_ids: documents.map(document => document.id) }) })
      if (!activeRef.current) { activeRef.current = id; setActiveId(id); persistConversationId(id) }
      if (activeRef.current === id) setContext(saved)
    } catch (error) {
      if (createdId) {
        await request(`/api/v1/chat/conversations/${createdId}`, { method: 'DELETE' }).catch(() => undefined)
        setConversations(current => current.filter(item => item.id !== createdId))
      }
      notify({ severity: 'error', message: (error as Error).message })
    }
    finally { setContextSaving(false) }
  }

  function chooseMention(document: ContextDocument) {
    const cursor = composerRef.current?.selectionStart ?? draft.length
    const before = draft.slice(0, cursor)
    if (mentionQueryBeforeCursor(before, before.length) === null) return
    const start = before.lastIndexOf('@')
    setDraft(`${draft.slice(0, start)}${draft.slice(cursor)}`)
    setMentions(current => current.some(item => item.id === document.id) ? current : [...current, document])
    setMentionQuery(null)
    setMentionIndex(0)
    composerRef.current?.focus()
  }

  async function refreshMessages(id: string) {
    try {
      const result = await request<{ messages: Message[]; messages_have_more: boolean; messages_offset: number }>(`/api/v1/chat/conversations/${id}`)
      if (activeRef.current === id) {
        setMessages(result.messages)
        setMessagesHaveMore(result.messages_have_more)
        setMessagesOffset(result.messages_offset)
      }
      void loadConversations(query)
    } catch (error) { notify({ message: (error as Error).message, severity: 'error' }) }
  }

  async function loadOlderMessages() {
    if (!activeId || !messagesHaveMore || olderLoading) return
    const previousOffset = Math.max(0, messagesOffset - 100)
    const limit = messagesOffset - previousOffset
    const pane = messagesPane.current
    const previousHeight = pane?.scrollHeight ?? 0
    setOlderLoading(true)
    try {
      const result = await request<{ items: Message[]; has_more: boolean; offset: number }>(`/api/v1/chat/conversations/${activeId}/messages?offset=${previousOffset}&limit=${limit}`)
      if (activeRef.current !== activeId) return
      setMessages((current) => [...result.items, ...current])
      setMessagesOffset(result.offset)
      setMessagesHaveMore(result.has_more)
      requestAnimationFrame(() => {
        if (pane) pane.scrollTop += pane.scrollHeight - previousHeight
      })
    } catch (error) { notify({ message: (error as Error).message, severity: 'error' }) }
    finally { setOlderLoading(false) }
  }

  async function consumeStream(url: string, init: RequestInit, id: string, optimisticUser?: string, optimisticScope: ContextDocument[] = []) {
    const controller = new AbortController()
    streamController.current = controller
    streamMessageId.current = null
    setBusy(true)
    setStreamStage('Starting…')
    const temporaryId = `local-assistant-${crypto.randomUUID()}`
    const scopeDocuments = optimisticScope.map(document => ({ document_id: document.id, document_name: document.name }))
    if (optimisticUser) setMessages((current) => [...current, { id: `local-user-${crypto.randomUUID()}`, role: 'user', content: optimisticUser, status: 'completed', sources: [], scope_documents: scopeDocuments }, { id: temporaryId, role: 'assistant', content: '', status: 'generating', sources: [], scope_documents: scopeDocuments }])
    else setMessages((current) => current.map((message) => message.id === id ? { ...message, status: 'generating', error_message: null } : message))
    try {
      const response = await apiFetch(url, { ...init, signal: controller.signal })
      if (!response.ok) {
        const body = await response.json().catch(() => null)
        const detail = body?.detail
        throw new Error(typeof detail === 'string' ? detail : detail?.message ?? `Chat request failed (HTTP ${response.status}).`)
      }
      if (!response.body) throw new Error('The server did not provide a streaming response.')
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let eventName = 'message'
      let eventData: string[] = []
      const applyPacket = (packet: EventPacket) => {
        const payload = packet.data
        if (packet.event === 'created') {
          streamMessageId.current = String(payload.message_id)
          setMessages((current) => current.map((message) => message.id === temporaryId ? { ...message, id: String(payload.message_id) } : message))
        } else if (packet.event === 'retrieval_started') setStreamStage('Searching your documents…')
        else if (packet.event === 'retrieval') {
          const mode = payload.retrieval_mode === 'keyword' ? 'keyword' : 'hybrid'
          const count = Number(payload.count ?? (payload.sources as Source[] | undefined)?.length ?? 0)
          setStreamStage(`Found ${count} passage${count === 1 ? '' : 's'} · Preparing answer…`)
          setMessages((current) => current.map((message) => message.id === (streamMessageId.current ?? temporaryId) ? { ...message, retrieval_mode: mode } : message))
        } else if (packet.event === 'generation_started') setStreamStage('Generating answer…')
        else if (packet.event === 'progress') {
          const stage = String(payload.stage ?? 'preparing')
          const elapsedSec = Math.max(1, Math.round(Number(payload.elapsed_ms ?? 0) / 1000))
          const hiddenTokens = Number(payload.hidden_tokens ?? 0)
          if (stage === 'thinking') setStreamStage(hiddenTokens > 0 ? `Drafting answer… (${elapsedSec}s)` : `Analyzing passages… (${elapsedSec}s)`)
          else if (stage === 'writing') setStreamStage('Drafting answer…')
          else if (stage === 'validating') setStreamStage('Checking document evidence…')
          else setStreamStage(`Preparing answer… (${elapsedSec}s)`)
        } else if (packet.event === 'delta') {
          setStreamStage('Writing answer…')
          const text = String(payload.text ?? '')
          setMessages((current) => current.map((message) => message.id === (streamMessageId.current ?? temporaryId) ? { ...message, content: message.content + text } : message))
        } else if (packet.event === 'completed') {
          const messageId = String(payload.message_id ?? streamMessageId.current ?? temporaryId)
          const duration = typeof payload.execution_time_ms === 'number' ? payload.execution_time_ms : undefined
          setMessages((current) => current.map((message) => message.id === (streamMessageId.current ?? temporaryId) ? {
            ...message,
            id: messageId,
            content: String(payload.content ?? message.content),
            status: 'completed',
            execution_time_ms: duration ?? message.execution_time_ms,
            sources: Array.isArray(payload.sources) ? payload.sources as Source[] : message.sources,
            document_sources: Array.isArray(payload.document_sources) ? payload.document_sources as DocumentSource[] : message.document_sources,
            total_contribution: typeof payload.total_contribution === 'number' ? payload.total_contribution : null,
            attribution_status: typeof payload.attribution_status === 'string' ? payload.attribution_status : null,
          } : message))
          setStreamStage('')
        } else if (packet.event === 'cancelled') {
          const duration = typeof payload.execution_time_ms === 'number' ? payload.execution_time_ms : undefined
          setMessages((current) => current.map((message) => message.id === (streamMessageId.current ?? temporaryId) ? {
            ...message,
            status: 'cancelled',
            content: String(payload.content ?? message.content),
            execution_time_ms: duration ?? message.execution_time_ms,
            sources: Array.isArray(payload.sources) ? payload.sources as Source[] : message.sources,
            document_sources: Array.isArray(payload.document_sources) ? payload.document_sources as DocumentSource[] : message.document_sources,
            total_contribution: typeof payload.total_contribution === 'number' ? payload.total_contribution : null,
            attribution_status: typeof payload.attribution_status === 'string' ? payload.attribution_status : null,
          } : message))
          setStreamStage('')
        } else if (packet.event === 'failed') {
          const message = formatChatError(payload.message)
          setMessages((current) => current.map((item) => item.id === (streamMessageId.current ?? temporaryId) ? { ...item, status: 'failed', error_message: message } : item))
          setStreamStage('')
          notify({ message, severity: 'error' })
        }
      }
      const dispatch = () => {
        if (!eventData.length) { eventName = 'message'; return }
        const packet = parseSseBlock(`event: ${eventName}\n${eventData.map((line) => `data: ${line}`).join('\n')}`)
        if (packet) applyPacket(packet)
        eventName = 'message'
        eventData = []
      }
      while (true) {
        const { value, done } = await reader.read()
        buffer += decoder.decode(value, { stream: !done })
        const lines = buffer.split('\n')
        buffer = lines.pop() ?? ''
        for (const rawLine of lines) {
          const line = rawLine.endsWith('\r') ? rawLine.slice(0, -1) : rawLine
          if (!line) dispatch()
          else if (line.startsWith('event:')) eventName = line.slice(6).trim()
          else if (line.startsWith('data:')) eventData.push(line.slice(5).trimStart())
        }
        if (done) {
          if (buffer) {
            const line = buffer.endsWith('\r') ? buffer.slice(0, -1) : buffer
            if (line.startsWith('event:')) eventName = line.slice(6).trim()
            else if (line.startsWith('data:')) eventData.push(line.slice(5).trimStart())
          }
          dispatch()
          break
        }
      }
      await refreshMessages(id)
    } catch (error) {
      if ((error as Error).name !== 'AbortError') {
        const message = formatChatError((error as Error).message)
        setMessages((current) => current.map((item) => item.id === (streamMessageId.current ?? temporaryId) || item.id === temporaryId ? { ...item, status: 'failed', error_message: message } : item))
        notify({ message, severity: 'error' })
      }
      await refreshMessages(id)
    } finally {
      if (activeRef.current === id) {
        setContext(null)
        setContextError('')
        try {
          const saved = await request<ContextDocument[]>(`/api/v1/chat/conversations/${id}/documents`)
          if (activeRef.current === id) setContext(saved)
        } catch (error) {
          if (activeRef.current === id) setContextError(`Could not load document context: ${(error as Error).message}`)
        }
      }
      setBusy(false)
      setStreamControllerIfCurrent(controller)
      setStreamStage('')
    }
  }

  function setStreamControllerIfCurrent(controller: AbortController) {
    if (streamController.current === controller) streamController.current = null
  }

  async function send(event?: FormEvent) {
    event?.preventDefault()
    const question = draft.trim()
    if (!question || busy || context === null || contextSaving) return
    if (!mentions.length && context.some(document => document.status !== 'ready')) {
      notify({ severity: 'warning', message: 'Remove unavailable selected documents before sending.' }); return
    }
    const content = `${mentions.map(document => `@${document.name}`).join(' ')}${mentions.length ? ' ' : ''}${question}`
    const mentionedIds = mentions.map(document => document.id)
    let id = activeRef.current
    try {
      if (!id) {
        const created = await request<Conversation>('/api/v1/chat/conversations', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) })
        id = created.id
        activeRef.current = id
        setActiveId(id)
        persistConversationId(id)
        setConversations((current) => [created, ...current])
        setMessages([])
      }
      setDraft('')
      setMentions([])
      setMentionQuery(null)
      setDrafts((current) => ({ ...current, [id]: '' }))
      nearBottom.current = true
      await consumeStream(`/api/v1/chat/conversations/${id}/messages`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content, request_id: crypto.randomUUID(), mentioned_document_ids: mentionedIds }) }, id, content, mentions.length ? mentions : context)
    } catch (error) { notify({ message: (error as Error).message, severity: 'error' }) }
  }

  async function stopGeneration() {
    const id = streamMessageId.current
    if (!id) { streamController.current?.abort(); return }
    try { await request(`/api/v1/chat/messages/${id}/cancel`, { method: 'POST' }) }
    catch (error) { notify({ message: (error as Error).message, severity: 'error' }) }
  }

  async function retryMessage(message: Message, regenerate = false) {
    if (busy) return
    const endpoint = regenerate ? 'regenerate' : 'retry'
    await consumeStream(`/api/v1/chat/messages/${message.id}/${endpoint}`, { method: 'POST' }, activeRef.current, undefined)
  }

  function openSource(source: Source) {
    if (!source.document_id) return
    setPreview({
      document: {
        id: source.document_id,
        name: source.document_name,
        format: source.document_format || source.document_name.split('.').pop() || 'txt',
      },
      page: source.page_number,
    })
  }

  async function copyMessage(content: string) {
    try {
      await navigator.clipboard.writeText(content)
      notify({ message: 'Copied to clipboard.', severity: 'success' })
    } catch {
      notify({ message: 'Unable to copy this message.', severity: 'error' })
    }
  }

  async function renameConversation() {
    if (!renameTarget || !renameValue.trim()) return
    try {
      const updated = await request<Conversation>(`/api/v1/chat/conversations/${renameTarget.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: renameValue.trim() }) })
      setConversations((current) => current.map((item) => item.id === updated.id ? updated : item))
      setRenameTarget(null)
    } catch (error) { notify({ message: (error as Error).message, severity: 'error' }) }
  }

  async function performDelete() {
    if (!confirm) return
    try {
      if (confirm.kind === 'clear') {
        await request('/api/v1/chat/conversations', { method: 'DELETE' })
        setConversations([]); setConversationTotal(0); activeRef.current = ''; setActiveId(''); setMessages([]); persistConversationId('')
      } else if (confirm.conversation) {
        await request(`/api/v1/chat/conversations/${confirm.conversation.id}`, { method: 'DELETE' })
        setConversations((current) => current.filter((item) => item.id !== confirm.conversation?.id))
        if (activeRef.current === confirm.conversation.id) { activeRef.current = ''; setActiveId(''); setMessages([]); persistConversationId('') }
      }
      setConfirm(null)
    } catch (error) { notify({ message: (error as Error).message, severity: 'error' }) }
  }

  function groupConversations() {
    const groups = new Map<string, Conversation[]>()
    for (const item of conversations) {
      const group = conversationGroup(item.last_message_at)
      groups.set(group, [...(groups.get(group) ?? []), item])
    }
    return groups
  }

  const sidebar = <Box
    sx={{
      display: 'flex',
      flexDirection: 'column',
      height: '100%',
      minHeight: 0,
      bgcolor: '#F8FAF9',
    }}
  >
    <Stack direction="row" spacing={0.75} alignItems="center" sx={{ px: 1.5, pt: 1.5, pb: 1.25 }}>
      <Button
        fullWidth
        variant="contained"
        startIcon={<ActionGlyph name="add" size={18} />}
        onClick={() => void createConversation()}
        sx={{
          minHeight: 38,
          borderRadius: '10px',
          fontSize: '0.84rem',
          fontWeight: 600,
          justifyContent: 'center',
        }}
      >
        New chat
      </Button>
      <Tooltip title="Clear all conversations">
        <span>
          <IconButton
            aria-label="Clear all conversations"
            disabled={!conversations.length}
            onClick={() => setConfirm({ kind: 'clear' })}
            sx={{
              width: 38,
              height: 38,
              borderRadius: '10px',
              border: 1,
              borderColor: 'divider',
              bgcolor: 'background.paper',
              color: 'text.secondary',
              '&:hover': {
                color: 'error.main',
                borderColor: alpha('#C23B32', 0.35),
                bgcolor: alpha('#C23B32', 0.06),
              },
              '&.Mui-disabled': { bgcolor: 'transparent', borderColor: 'divider' },
            }}
          >
            <DocumentActionIcon name="clear" />
          </IconButton>
        </span>
      </Tooltip>
    </Stack>

    <Box sx={{ px: 1.5, pb: 1.25 }}>
      <TextField
        size="small"
        fullWidth
        placeholder="Search conversations…"
        inputProps={{ 'aria-label': 'Search conversations' }}
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        sx={{
          '& .MuiOutlinedInput-root': {
            bgcolor: 'background.paper',
            borderRadius: '10px',
            fontSize: '0.8125rem',
            minHeight: 34,
            '& fieldset': { borderColor: '#E2E8E5' },
            '&:hover fieldset': { borderColor: '#C2CFC8' },
            '&.Mui-focused fieldset': { borderColor: 'primary.main', borderWidth: 1 },
          },
          '& .MuiOutlinedInput-input': { py: 0.7 },
        }}
        InputProps={{
          startAdornment: (
            <InputAdornment position="start" sx={{ color: 'text.secondary', mr: 0.5 }}>
              <DocumentActionIcon name="search" />
            </InputAdornment>
          ),
          endAdornment: query ? (
            <InputAdornment position="end">
              <IconButton
                size="small"
                aria-label="Clear search"
                onClick={() => setQuery('')}
                sx={{ width: 22, height: 22, color: 'text.secondary' }}
              >
                <ActionGlyph name="close" size={14} />
              </IconButton>
            </InputAdornment>
          ) : null,
        }}
      />
    </Box>

    <Box className="chat-scroll-region" sx={{ flex: 1, minHeight: 0, overflowY: 'auto', px: 1, pb: 1.5 }}>
      {sidebarLoading ? (
        <Stack alignItems="center" justifyContent="center" sx={{ py: 4 }}>
          <CircularProgress size={20} thickness={4} />
        </Stack>
      ) : !conversations.length ? (
        <Stack alignItems="center" sx={{ px: 2, py: 4, textAlign: 'center' }} spacing={0.75}>
          <Box sx={{ width: 34, height: 34, borderRadius: 2, display: 'grid', placeItems: 'center', bgcolor: 'rgba(0, 72, 44, 0.06)', color: 'text.secondary' }}>
            <ActionGlyph name="chat" size={16} />
          </Box>
          <Typography color="text.secondary" variant="body2" sx={{ fontSize: '0.8rem' }}>
            {query ? 'No conversations match this search.' : 'No conversations yet. Start a new chat above.'}
          </Typography>
        </Stack>
      ) : [...groupConversations()].map(([group, rows]) => (
        <Box key={group} sx={{ mb: 1.75 }}>
          <Typography
            variant="caption"
            sx={{
              display: 'block',
              px: 1.25,
              pb: 0.5,
              fontSize: '0.6875rem',
              fontWeight: 700,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              color: 'text.secondary',
              opacity: 0.85,
            }}
          >
            {group}
          </Typography>
          <List disablePadding sx={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
            {rows.map((item) => {
              const selected = item.id === activeId
              const menuOpenForItem = Boolean(menuAnchor && menuConversation?.id === item.id)
              return (
                <ListItemButton
                  key={item.id}
                  selected={selected}
                  onClick={() => selectConversation(item.id)}
                  sx={{
                    borderRadius: '10px',
                    minWidth: 0,
                    minHeight: 36,
                    px: 1.25,
                    py: 0.6,
                    pr: 0.5,
                    border: '1px solid',
                    borderColor: selected ? 'rgba(0, 72, 44, 0.16)' : 'transparent',
                    color: selected ? 'primary.main' : 'text.primary',
                    bgcolor: selected ? 'rgba(0, 72, 44, 0.08)' : 'transparent',
                    boxShadow: selected ? '0 1px 2px rgba(0, 72, 44, 0.05)' : 'none',
                    transition: 'background-color 140ms ease, border-color 140ms ease, color 140ms ease',
                    '&:hover': {
                      bgcolor: selected ? 'rgba(0, 72, 44, 0.11)' : 'rgba(23, 35, 29, 0.045)',
                    },
                    '&.Mui-selected': {
                      bgcolor: 'rgba(0, 72, 44, 0.08)',
                      borderColor: 'rgba(0, 72, 44, 0.16)',
                    },
                    '&.Mui-selected:hover': {
                      bgcolor: 'rgba(0, 72, 44, 0.11)',
                    },
                    '&:hover .conversation-actions, &:focus-within .conversation-actions': { opacity: 1 },
                  }}
                >
                  <Box sx={{ minWidth: 0, flex: 1 }}>
                    <Typography
                      variant="body2"
                      noWrap
                      title={item.title}
                      sx={{
                        fontSize: '0.825rem',
                        fontWeight: selected ? 600 : 450,
                        color: selected ? 'primary.main' : 'text.primary',
                        lineHeight: 1.4,
                      }}
                    >
                      {item.title || 'New chat'}
                    </Typography>
                  </Box>
                  <Tooltip title="Conversation actions">
                    <IconButton
                      className="conversation-actions"
                      size="small"
                      aria-label={`Actions for ${item.title}`}
                      onClick={(event) => {
                        event.stopPropagation()
                        setMenuAnchor(event.currentTarget)
                        setMenuConversation(item)
                      }}
                      sx={{
                        width: 26,
                        height: 26,
                        borderRadius: 1.25,
                        ml: 0.25,
                        color: 'text.secondary',
                        opacity: { xs: 1, md: selected || menuOpenForItem ? 0.9 : 0 },
                        transition: 'opacity 140ms ease, background-color 140ms ease',
                        '&:hover': { bgcolor: 'rgba(23, 35, 29, 0.08)', color: 'text.primary' },
                      }}
                    >
                      <ActionGlyph name="more" size={16} />
                    </IconButton>
                  </Tooltip>
                </ListItemButton>
              )
            })}
          </List>
        </Box>
      ))}
      {!sidebarLoading && conversations.length < conversationTotal && (
        <Button
          fullWidth
          size="small"
          disabled={loadingMoreConversations}
          onClick={() => void loadMoreConversations()}
          sx={{ mt: 0.5, minHeight: 32, fontSize: '0.78rem', color: 'text.secondary' }}
        >
          {loadingMoreConversations ? 'Loading…' : 'Load more conversations'}
        </Button>
      )}
    </Box>

    <Divider />
    <Stack direction="row" spacing={1.1} alignItems="center" sx={{ px: 1.75, py: 1.3, bgcolor: '#F4F7F5' }}>
      <Box
        className={modelStatus.pulse ? 'chat-status-dot-pulse' : undefined}
        aria-hidden="true"
        sx={{
          width: 8,
          height: 8,
          borderRadius: '50%',
          flexShrink: 0,
          bgcolor: modelStatus.color,
          boxShadow: `0 0 0 3px ${alpha(modelStatus.color, 0.16)}`,
        }}
      />
      <Box sx={{ minWidth: 0, flex: 1 }}>
        <Typography
          variant="caption"
          display="block"
          noWrap
          sx={{
            fontSize: '0.74rem',
            fontWeight: 600,
            color: 'text.primary',
            lineHeight: 1.3,
          }}
        >
          AI Chat
        </Typography>
        <Typography variant="caption" display="block" noWrap sx={{ fontSize: '0.7rem', color: 'text.secondary', lineHeight: 1.3 }}>
          {modelStatus.label}
        </Typography>
      </Box>
    </Stack>
  </Box>

  const composerDisabled = busy || status?.enabled === false

  return <Box
    sx={{
      height: { xs: 'calc(100dvh - 56px)', sm: 'calc(100dvh - 64px)', md: '100dvh' },
      minHeight: 460,
      display: 'grid',
      gridTemplateColumns: {
        xs: 'minmax(0, 1fr)',
        md: sidebarCollapsed ? '60px minmax(0, 1fr)' : '248px minmax(0, 1fr)',
        lg: sidebarCollapsed ? '60px minmax(0, 1fr)' : '276px minmax(0, 1fr)',
      },
      minWidth: 0,
      bgcolor: 'background.paper',
      transition: 'grid-template-columns 180ms ease',
    }}
  >
    {/* Desktop / Tablet Sidebar */}
    <Box
      component="aside"
      aria-label="Conversation history"
      sx={{
        minHeight: 0,
        height: '100%',
        overflow: 'hidden',
        display: { xs: 'none', md: 'flex' },
        flexDirection: 'column',
        borderRight: 1,
        borderColor: 'divider',
        bgcolor: '#F8FAF9',
      }}
    >
      {sidebarCollapsed ? (
        <Stack alignItems="center" spacing={1} sx={{ py: 1.5, px: 0.75, height: '100%' }}>
          <Tooltip title="New chat" placement="right">
            <IconButton
              aria-label="New chat"
              onClick={() => void createConversation()}
              sx={{
                width: 38,
                height: 38,
                borderRadius: 2,
                bgcolor: 'primary.main',
                color: 'primary.contrastText',
                '&:hover': { bgcolor: 'primary.dark' },
              }}
            >
              <ActionGlyph name="add" size={18} />
            </IconButton>
          </Tooltip>
          <Tooltip title="Expand conversation sidebar" placement="right">
            <IconButton
              aria-label="Expand conversation sidebar"
              onClick={() => setSidebarCollapsed(false)}
              sx={{ width: 38, height: 38, borderRadius: 2, color: 'text.secondary' }}
            >
              <ActionGlyph name="sidebar" size={18} />
            </IconButton>
          </Tooltip>
          <Box sx={{ flex: 1 }} />
          <Tooltip title={modelStatus.label} placement="right">
            <Box
              className={modelStatus.pulse ? 'chat-status-dot-pulse' : undefined}
              sx={{
                width: 10,
                height: 10,
                borderRadius: '50%',
                bgcolor: modelStatus.color,
                mb: 0.75,
                boxShadow: `0 0 0 3px ${alpha(modelStatus.color, 0.16)}`,
              }}
            />
          </Tooltip>
        </Stack>
      ) : sidebar}
    </Box>

    {/* Main Chat Workspace */}
    <Box
      component="section"
      aria-label="AI chat conversation"
      sx={{
        minWidth: 0,
        minHeight: 0,
        height: '100%',
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        position: 'relative',
        bgcolor: 'background.paper',
      }}
    >
      {/* Clean Header */}
      <Stack
        direction="row"
        alignItems="center"
        spacing={1}
        sx={{
          px: { xs: 1.25, sm: 2.25 },
          minHeight: 56,
          height: 56,
          flexShrink: 0,
          borderBottom: 1,
          borderColor: 'divider',
          bgcolor: 'rgba(255, 255, 255, 0.92)',
          backdropFilter: 'blur(8px)',
        }}
      >
        <Tooltip title={sidebarCollapsed ? 'Show sidebar' : 'Toggle sidebar'}>
          <IconButton
            aria-label="Conversation sidebar"
            onClick={() => {
              if (window.matchMedia('(min-width: 900px)').matches) setSidebarCollapsed((value) => !value)
              else setSidebarOpen(true)
            }}
            sx={{ width: 34, height: 34, borderRadius: 1.75, color: 'text.secondary', '&:hover': { color: 'text.primary', bgcolor: 'action.hover' } }}
          >
            <ActionGlyph name="sidebar" size={18} />
          </IconButton>
        </Tooltip>

        <Stack direction="row" alignItems="center" spacing={1.25} sx={{ minWidth: 0, flex: 1 }}>
          <Typography
            variant="subtitle1"
            noWrap
            sx={{
              fontWeight: 650,
              fontSize: '0.9375rem',
              letterSpacing: '-0.015em',
              color: 'text.primary',
            }}
          >
            {activeConversation?.title ?? 'DocuVault AI'}
          </Typography>

          <Box
            sx={{
              display: { xs: 'none', sm: 'inline-flex' },
              alignItems: 'center',
              gap: 0.65,
              px: 1,
              py: 0.3,
              borderRadius: 999,
              bgcolor: '#F1F4F5',
              border: '1px solid #E2E8E5',
              flexShrink: 0,
              maxWidth: 260,
            }}
          >
            <Box
              className={modelStatus.pulse ? 'chat-status-dot-pulse' : undefined}
              sx={{ width: 6, height: 6, borderRadius: '50%', bgcolor: modelStatus.color, flexShrink: 0 }}
            />
            <Typography
              variant="caption"
              noWrap
              sx={{
                fontSize: '0.7rem',
                fontWeight: 600,
                color: 'text.secondary',
              }}
            >
              {modelStatus.label}
            </Typography>
          </Box>

          {streamStage && (
            <Typography
              variant="caption"
              noWrap
              sx={{
                display: { xs: 'none', lg: 'inline-block' },
                color: 'primary.main',
                fontWeight: 500,
                fontSize: '0.74rem',
              }}
            >
              · {streamStage}
            </Typography>
          )}
        </Stack>

        <Tooltip title="New chat">
          <IconButton
            aria-label="New chat"
            onClick={() => void createConversation()}
            sx={{
              width: 34,
              height: 34,
              borderRadius: 1.75,
              color: 'text.secondary',
              '&:hover': { color: 'primary.main', bgcolor: 'rgba(0, 72, 44, 0.07)' },
            }}
          >
            <ActionGlyph name="add" size={19} />
          </IconButton>
        </Tooltip>
      </Stack>

      {/* Unavailable / Disabled Alert */}
      {!status?.available || !status?.model_available ? (
        <Box sx={{ px: { xs: 1.5, sm: 3 }, pt: 1.25 }}>
          <Alert
            severity={status?.enabled === false ? 'info' : 'warning'}
            sx={{ maxWidth: 780, mx: 'auto', borderRadius: 2.5 }}
          >
            {status?.enabled === false
              ? 'AI Chat is disabled in backend configuration.'
              : status?.error || 'The local AI model is unavailable. Check that Ollama is running and the configured model is installed.'}
          </Alert>
        </Box>
      ) : null}

      {/* Scrollable Message Canvas */}
      <Box
        ref={messagesPane}
        className="chat-scroll-region"
        onScroll={(event) => {
          const node = event.currentTarget
          nearBottom.current = node.scrollHeight - node.scrollTop - node.clientHeight < 120
        }}
        sx={{
          flex: 1,
          minHeight: 0,
          overflowY: 'auto',
          overflowX: 'hidden',
          px: { xs: 1.5, sm: 3, md: 4 },
          pt: { xs: 2.25, sm: 3.5 },
          pb: 2,
        }}
      >
        {messagesLoading ? (
          <Stack alignItems="center" justifyContent="center" spacing={1.5} sx={{ height: '100%', minHeight: 220 }}>
            <CircularProgress size={22} thickness={4} />
            <Typography variant="body2" color="text.secondary">Loading conversation…</Typography>
          </Stack>
        ) : !messages.length ? (
          <Stack
            alignItems="center"
            justifyContent="center"
            sx={{ maxWidth: 680, mx: 'auto', minHeight: '100%', py: { xs: 3, sm: 5 } }}
          >
            <Box
              sx={{
                width: 48,
                height: 48,
                borderRadius: 3,
                display: 'grid',
                placeItems: 'center',
                bgcolor: 'rgba(0, 72, 44, 0.08)',
                color: 'primary.main',
                border: '1px solid rgba(0, 72, 44, 0.14)',
                mb: 2,
              }}
            >
              <ActionGlyph name="spark" size={24} />
            </Box>
            <Typography
              variant="h4"
              textAlign="center"
              sx={{
                fontSize: { xs: '1.45rem', sm: '1.85rem' },
                fontWeight: 700,
                letterSpacing: '-0.03em',
                color: 'text.primary',
                mb: 1,
              }}
            >
              Ask your documents anything
            </Typography>
            <Typography
              color="text.secondary"
              textAlign="center"
              sx={{ maxWidth: 460, fontSize: '0.9rem', lineHeight: 1.6, mb: 3.5 }}
            >
              DocuVault searches your indexed library and returns grounded answers with cited passages.
            </Typography>
            <Box
              sx={{
                display: 'grid',
                gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' },
                gap: 1.25,
                width: '100%',
              }}
            >
              {SUGGESTION_PROMPTS.map((suggestion) => (
                <Paper
                  key={suggestion}
                  component="button"
                  type="button"
                  variant="outlined"
                  className="chat-suggestion-card"
                  onClick={() => {
                    setDraft(suggestion)
                    composerRef.current?.focus()
                  }}
                  sx={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 1.25,
                    p: 1.75,
                    textAlign: 'left',
                    borderRadius: 2.5,
                    bgcolor: 'background.paper',
                    borderColor: '#E2E8E5',
                    cursor: 'pointer',
                    fontFamily: 'inherit',
                    color: 'text.primary',
                    transition: 'border-color 150ms ease, background-color 150ms ease, box-shadow 150ms ease',
                    '&:hover': {
                      borderColor: 'rgba(0, 72, 44, 0.35)',
                      bgcolor: '#FAFCFB',
                      boxShadow: '0 6px 18px -12px rgba(0, 72, 44, 0.22)',
                    },
                    '&:focus-visible': { outline: '2px solid', outlineColor: 'primary.main', outlineOffset: 2 },
                  }}
                >
                  <Typography variant="body2" sx={{ fontSize: '0.84rem', fontWeight: 500, lineHeight: 1.45 }}>
                    {suggestion}
                  </Typography>
                  <Box component="span" className="chat-suggestion-arrow" sx={{ color: 'primary.main', display: 'inline-flex', flexShrink: 0 }}>
                    <ActionGlyph name="arrowRight" size={18} />
                  </Box>
                </Paper>
              ))}
            </Box>
          </Stack>
        ) : (
          <Stack spacing={3.25} sx={{ maxWidth: 780, mx: 'auto', pb: 2 }}>
            {messagesHaveMore && (
              <Button
                size="small"
                variant="outlined"
                disabled={olderLoading}
                onClick={() => void loadOlderMessages()}
                sx={{ alignSelf: 'center', minHeight: 32, borderRadius: 999, px: 2, fontSize: '0.78rem' }}
              >
                {olderLoading ? 'Loading earlier messages…' : 'Load earlier messages'}
              </Button>
            )}
            {messages.map((message, index) => (
              <MessageBlock
                key={message.id}
                message={message}
                scopeDocuments={message.role === 'assistant' && !message.scope_documents?.length ? messages.slice(0, index).reverse().find(item => item.role === 'user')?.scope_documents : message.scope_documents}
                isLatest={index === messages.length - 1}
                streamStage={message.status === 'generating' && index === messages.length - 1 ? streamStage : ''}
                onPreview={openSource}
                onRetry={() => void retryMessage(message)}
                onRegenerate={() => void retryMessage(message, true)}
                onCopy={() => void copyMessage(message.content)}
              />
            ))}
          </Stack>
        )}
      </Box>

      {/* Elevated Modern Composer */}
      <Box
        component="form"
        onSubmit={(event: FormEvent) => void send(event)}
        sx={{
          flexShrink: 0,
          px: { xs: 1.25, sm: 3, md: 4 },
          pt: 1.25,
          pb: { xs: 1.25, sm: 1.75 },
          background: 'linear-gradient(180deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.96) 24%, #FFFFFF 100%)',
        }}
      >
        <Box sx={{ maxWidth: 780, mx: 'auto' }}>
          {context === null ? contextError ? <Alert severity="error" action={<Button size="small" onClick={() => setContextReload(current => current + 1)}>Retry</Button>}>{contextError}</Alert> : <Typography variant="caption">Loading document context…</Typography> : <DocumentContext value={context} mentions={mentions} disabled={busy || contextSaving} onChange={documents => void updateContext(documents)} />}
          {!!mentions.length && <Stack direction="row" spacing={0.5} useFlexGap flexWrap="wrap" sx={{ mb: 1 }}>
            <Typography variant="caption" sx={{ alignSelf: 'center' }}>This message only:</Typography>
            {mentions.map(document => <Chip key={document.id} size="small" color="primary" variant="outlined" label={`@${document.name}`} title={documentLabel(document)} onDelete={() => setMentions(current => current.filter(item => item.id !== document.id))} />)}
          </Stack>}
          {mentionQuery !== null && <Paper variant="outlined" role="listbox" aria-label="Mention documents" sx={{ maxHeight: 220, overflow: 'auto', mb: 1 }}>
            {mentionSearch.loading ? <Typography sx={{ p: 1 }} variant="body2">Searching documents…</Typography> : mentionSearch.error ? <Typography sx={{ p: 1 }} color="error" variant="body2">{mentionSearch.error}</Typography> : mentionSearch.documents.length === 0 ? <Typography sx={{ p: 1 }} variant="body2">No matching ready documents.</Typography> : mentionSearch.documents.map((document, index) => <ListItemButton key={document.id} role="option" aria-selected={index === mentionIndex} selected={index === mentionIndex} onMouseDown={event => event.preventDefault()} onClick={() => chooseMention(document)}><Typography variant="body2">{documentLabel(document)}</Typography></ListItemButton>)}
          </Paper>}
          <Stack
            direction="row"
            spacing={0.75}
            alignItems="flex-end"
            sx={{
              pl: 2,
              pr: 0.9,
              py: 0.75,
              border: '1px solid #D7E0DC',
              borderRadius: '20px',
              bgcolor: composerDisabled ? '#F6F8F7' : '#FFFFFF',
              boxShadow: '0 6px 24px -14px rgba(3, 42, 32, 0.16), 0 1px 2px rgba(3, 42, 32, 0.04)',
              transition: 'border-color 150ms ease, box-shadow 150ms ease, background-color 150ms ease',
              '&:focus-within': {
                borderColor: 'primary.main',
                boxShadow: '0 0 0 3px rgba(0, 72, 44, 0.09), 0 8px 26px -14px rgba(3, 42, 32, 0.18)',
              },
            }}
          >
            <InputBase
              fullWidth
              multiline
              maxRows={7}
              inputRef={composerRef}
              value={draft}
              disabled={composerDisabled}
              onChange={(event) => {
                setDraft(event.target.value)
                const before = event.target.value.slice(0, event.target.selectionStart ?? event.target.value.length)
                setMentionQuery(mentionQueryBeforeCursor(before, before.length))
                setMentionIndex(0)
                if (activeRef.current) setDrafts((current) => ({ ...current, [activeRef.current]: event.target.value }))
              }}
              onKeyDown={(event: KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>) => {
                if (mentionQuery !== null) {
                  if (event.key === 'Escape') { event.preventDefault(); setMentionQuery(null); return }
                  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); setMentionIndex(current => Math.max(0, Math.min(mentionSearch.documents.length - 1, current + (event.key === 'ArrowDown' ? 1 : -1)))); return }
                  if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); if (!mentionSearch.loading && mentionSearch.documents[mentionIndex]) chooseMention(mentionSearch.documents[mentionIndex]); return }
                }
                if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault()
                  void send()
                }
              }}
              placeholder={status?.enabled === false ? 'AI chat is disabled' : busy ? 'Generating response…' : 'Ask a question or type @ to select documents…'}
              inputProps={{ 'aria-label': 'Message DocuVault AI' }}
              sx={{
                flex: 1,
                fontSize: '0.925rem',
                lineHeight: 1.55,
                py: 0.75,
                px: 0.25,
                color: 'text.primary',
                alignItems: 'flex-end',
                '& .MuiInputBase-input': {
                  p: 0,
                  outline: 'none',
                  '&::placeholder': { color: 'text.secondary', opacity: 0.8 },
                },
              }}
            />
            {busy ? (
              <Tooltip title="Stop generating">
                <IconButton
                  aria-label="Stop generating"
                  onClick={() => void stopGeneration()}
                  sx={{
                    width: 36,
                    height: 36,
                    flexShrink: 0,
                    borderRadius: '50%',
                    bgcolor: '#17231D',
                    color: '#FFFFFF',
                    mb: 0.1,
                    '&:hover': { bgcolor: '#C23B32' },
                  }}
                >
                  <ActionGlyph name="stop" size={16} />
                </IconButton>
              </Tooltip>
            ) : (
              <Tooltip title="Send message (Enter)">
                <span>
                  <IconButton
                    type="submit"
                    aria-label="Send message"
                    disabled={!draft.trim() || status?.enabled === false || context === null || contextSaving}
                    sx={{
                      width: 36,
                      height: 36,
                      flexShrink: 0,
                      borderRadius: '50%',
                      bgcolor: 'primary.main',
                      color: 'primary.contrastText',
                      mb: 0.1,
                      transition: 'background-color 140ms ease, transform 120ms ease',
                      '&:hover': { bgcolor: '#063D25', transform: 'translateY(-1px)' },
                      '&.Mui-disabled': { bgcolor: '#E5EAE7', color: '#94A39B' },
                    }}
                  >
                    <ActionGlyph name="arrowUp" size={19} />
                  </IconButton>
                </span>
              </Tooltip>
            )}
          </Stack>
          <Typography
            variant="caption"
            color="text.secondary"
            sx={{ display: 'block', mt: 0.85, textAlign: 'center', fontSize: '0.72rem', opacity: 0.88 }}
          >
            Grounded in your indexed documents · Enter to send · Shift + Enter for new line
          </Typography>
        </Box>
      </Box>
    </Box>

    {/* Mobile Sidebar Drawer */}
    <Drawer
      anchor="left"
      open={sidebarOpen}
      onClose={() => setSidebarOpen(false)}
      PaperProps={{ sx: { width: 'min(88vw, 320px)', bgcolor: '#F8FAF9' } }}
    >
      {sidebar}
    </Drawer>

    {/* Conversation Actions Menu */}
    <Menu
      anchorEl={menuAnchor}
      open={Boolean(menuAnchor)}
      onClose={() => { setMenuAnchor(null); setMenuConversation(null) }}
      PaperProps={{ sx: { minWidth: 160, borderRadius: 2.25 } }}
    >
      <MenuItem
        onClick={() => {
          if (menuConversation) { setRenameTarget(menuConversation); setRenameValue(menuConversation.title) }
          setMenuAnchor(null)
        }}
        sx={{ fontSize: '0.84rem', gap: 1.25, py: 0.9 }}
      >
        <ActionGlyph name="edit" size={16} />
        Rename
      </MenuItem>
      <MenuItem
        onClick={() => {
          if (menuConversation) setConfirm({ kind: 'delete', conversation: menuConversation })
          setMenuAnchor(null)
        }}
        sx={{ fontSize: '0.84rem', gap: 1.25, py: 0.9, color: 'error.main' }}
      >
        <DocumentActionIcon name="delete" />
        Delete
      </MenuItem>
    </Menu>

    {/* Rename Dialog */}
    <Dialog open={Boolean(renameTarget)} onClose={() => setRenameTarget(null)} fullWidth maxWidth="xs">
      <DialogTitle>Rename conversation</DialogTitle>
      <DialogContent>
        <TextField
          autoFocus
          fullWidth
          label="Conversation name"
          value={renameValue}
          onChange={(event) => setRenameValue(event.target.value)}
          onKeyDown={(event) => { if (event.key === 'Enter') void renameConversation() }}
          sx={{ mt: 1 }}
        />
      </DialogContent>
      <DialogActions>
        <Button onClick={() => setRenameTarget(null)}>Cancel</Button>
        <Button variant="contained" onClick={() => void renameConversation()} disabled={!renameValue.trim()}>Save</Button>
      </DialogActions>
    </Dialog>

    {/* Delete / Clear Confirmation */}
    <Dialog open={Boolean(confirm)} onClose={() => setConfirm(null)} fullWidth maxWidth="xs">
      <DialogTitle>{confirm?.kind === 'clear' ? 'Clear all conversations?' : 'Delete conversation?'}</DialogTitle>
      <DialogContent>
        <Typography color="text.secondary">
          {confirm?.kind === 'clear'
            ? 'This permanently deletes all conversations and their messages.'
            : `“${confirm?.conversation?.title}” and its messages will be permanently deleted.`}
        </Typography>
      </DialogContent>
      <DialogActions>
        <Button onClick={() => setConfirm(null)}>Cancel</Button>
        <Button color="error" variant="contained" onClick={() => void performDelete()}>Delete</Button>
      </DialogActions>
    </Dialog>

    <DocumentPreviewDialog document={preview?.document ?? null} page={preview?.page} onClose={() => setPreview(null)} showOpenButton />
  </Box>
}

export function MessageBlock({
  message,
  scopeDocuments,
  isLatest,
  streamStage,
  onPreview,
  onRetry,
  onRegenerate,
  onCopy,
}: {
  message: Message
  scopeDocuments?: { document_id: string; document_name: string }[]
  isLatest: boolean
  streamStage: string
  onPreview: (source: Source) => void
  onRetry: () => void
  onRegenerate: () => void
  onCopy: () => void
}) {
  const assistant = message.role === 'assistant'
  const displayScope = scopeDocuments ?? message.scope_documents ?? []
  const waitingForText = assistant && message.status === 'generating' && !message.content
  const isStreamingText = assistant && message.status === 'generating' && Boolean(message.content)
  const [sourcesExpanded, setSourcesExpanded] = useState(false)
  const [expandedDocs, setExpandedDocs] = useState<Record<string, boolean>>({})
  const [highlightedSource, setHighlightedSource] = useState<string | null>(null)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [copied, setCopied] = useState(false)
  const [showUnverified, setShowUnverified] = useState(false)
  const highlightTimer = useRef<number | null>(null)
  const copyTimer = useRef<number | null>(null)
  const sourceById = useMemo(() => new Map(message.sources.map((source) => [source.source_identifier, source])), [message.sources])
  const documentSources = useMemo(
    () => (message.document_sources?.length ? message.document_sources : groupSourcesFallback(message.sources)),
    [message.document_sources, message.sources],
  )
  const hasAttribution =
    (message.attribution_status === 'available' || message.attribution_status === 'partial' || message.attribution_status === 'filtered' || message.attribution_status === 'extractive') &&
    documentSources.some((doc) => typeof doc.contribution_percentage === 'number')
  const noResults = message.attribution_status === 'no_results' || (
    (message.attribution_status == null || message.attribution_status === 'unavailable') &&
    message.sources.length === 0 &&
    message.content === "I couldn't find relevant information in the selected documents. Please try another question or select additional documents."
  )
  const unverifiedHistory = assistant && message.status === 'completed' &&
    (message.attribution_status == null || message.attribution_status === 'partial' || message.attribution_status === 'unavailable') &&
    Boolean(message.content) &&
    !noResults &&
    !message.content.startsWith('Hello! Ask me a question about the documents in your DocuVault library.') &&
    !message.content.startsWith("You're welcome. Let me know if you have another question about your documents.") &&
    !message.content.startsWith("I couldn't verify an answer from the available document passages.") &&
    !message.content.startsWith('I could not find enough information in the available documents')
  const hideUnverified = unverifiedHistory && !showUnverified

  useEffect(() => {
    if (!waitingForText) { setElapsedSeconds(0); return }
    const startedAt = Date.now()
    const timer = window.setInterval(() => setElapsedSeconds(Math.floor((Date.now() - startedAt) / 1000)), 1000)
    return () => window.clearInterval(timer)
  }, [waitingForText])

  useEffect(() => () => {
    if (highlightTimer.current !== null) window.clearTimeout(highlightTimer.current)
    if (copyTimer.current !== null) window.clearTimeout(copyTimer.current)
  }, [])

  const showSources =
    assistant &&
    message.status !== 'generating' &&
    message.status !== 'pending' &&
    documentSources.length > 0
  const showNoAttributionNote =
    assistant &&
    message.status === 'completed' &&
    documentSources.length === 0 &&
    message.attribution_status === 'unavailable' && !noResults
  const durationLabel = assistant && message.status !== 'generating' ? formatDuration(message.execution_time_ms) : ''

  const revealSource = useCallback((identifier: string) => {
    if (!showSources) return
    setSourcesExpanded(true)
    const owningDoc = documentSources.find((doc) => doc.snippets.some((snippet) => snippet.source_identifier === identifier))
    if (owningDoc) {
      const key = owningDoc.document_id ?? `name:${owningDoc.document_name}`
      setExpandedDocs((current) => ({ ...current, [key]: true }))
    }
    setHighlightedSource(identifier)
    if (highlightTimer.current !== null) window.clearTimeout(highlightTimer.current)
    highlightTimer.current = window.setTimeout(() => setHighlightedSource(null), 2200)
    window.setTimeout(() => {
      document.getElementById(sourceDomId(message.id, identifier))?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }, 160)
  }, [documentSources, message.id, showSources])

  function handleCopy() {
    onCopy()
    setCopied(true)
    if (copyTimer.current !== null) window.clearTimeout(copyTimer.current)
    copyTimer.current = window.setTimeout(() => setCopied(false), 1600)
  }

  const body: ReactNode = <ReactMarkdown
    remarkPlugins={[remarkGfm]}
    components={{
      a: ({ href, children }) => {
        const citation = href?.match(/^#(S\d+)$/)?.[1]
        const source = citation ? sourceById.get(citation) : undefined
        if (citation && source) {
          const tooltipLabel = [source.document_name, source.page_number ? `Page ${source.page_number}` : null].filter(Boolean).join(' · ')
          return (
            <Tooltip title={showSources ? `${tooltipLabel} — click to view excerpt` : tooltipLabel}>
              <Box
                component="a"
                href={`#${sourceDomId(message.id, citation)}`}
                onClick={(event) => { event.preventDefault(); revealSource(citation) }}
                sx={(theme) => ({
                  display: 'inline-flex',
                  alignItems: 'center',
                  verticalAlign: 'baseline',
                  mx: 0.25,
                  px: 0.65,
                  py: '1px',
                  borderRadius: '6px',
                  fontSize: '0.7rem',
                  fontWeight: 700,
                  lineHeight: 1.5,
                  textDecoration: 'none',
                  cursor: showSources ? 'pointer' : 'default',
                  color: theme.palette.primary.main,
                  bgcolor: alpha(theme.palette.primary.main, 0.08),
                  border: `1px solid ${alpha(theme.palette.primary.main, 0.18)}`,
                  transition: 'background-color 140ms ease, border-color 140ms ease',
                  '&:hover': showSources ? {
                    bgcolor: alpha(theme.palette.primary.main, 0.15),
                    borderColor: alpha(theme.palette.primary.main, 0.34),
                  } : undefined,
                })}
              >
                {children}
              </Box>
            </Tooltip>
          )
        }
        return (
          <Box
            component="a"
            href={href}
            target="_blank"
            rel="noreferrer"
            sx={{ color: 'primary.main', textDecorationColor: 'rgba(0, 72, 44, 0.35)', textUnderlineOffset: '2px', '&:hover': { textDecorationColor: 'primary.main' } }}
          >
            {children}
          </Box>
        )
      },
      table: ({ children }) => (
        <Box
          className="chat-scroll-region"
          sx={{
            overflowX: 'auto',
            maxWidth: '100%',
            my: 1.5,
            border: 1,
            borderColor: '#E2E8E5',
            borderRadius: 2,
            bgcolor: 'background.paper',
            '& table': { borderCollapse: 'collapse', width: '100%', fontSize: '0.845rem' },
            '& th, & td': { borderBottom: '1px solid #EDF1EE', px: 1.5, py: 0.95, textAlign: 'left', verticalAlign: 'top' },
            '& th': { bgcolor: '#F5F8F6', fontWeight: 650, color: 'text.primary', whiteSpace: 'nowrap' },
            '& tbody tr:hover': { bgcolor: '#FAFDFB' },
            '& tr:last-of-type td': { borderBottom: 0 },
          }}
        >
          <table>{children}</table>
        </Box>
      ),
      pre: ({ children }) => {
        const child = Array.isArray(children) ? children[0] : children
        if (isValidElement<{ className?: string; children?: ReactNode }>(child)) {
          const langMatch = child.props.className?.match(/language-([\w-]+)/)
          return <CodeBlock language={langMatch?.[1]} code={markdownText(child.props.children)} />
        }
        return <CodeBlock code={markdownText(children)} />
      },
      code: ({ children, className }) => (
        <Box
          component="code"
          className={className}
          sx={{
            fontFamily: 'var(--docuvault-mono, ui-monospace, SFMono-Regular, Consolas, monospace)',
            fontSize: '0.85em',
            fontWeight: 500,
            bgcolor: '#EFF3F1',
            color: '#0B5C3B',
            px: 0.6,
            py: 0.15,
            borderRadius: '5px',
          }}
        >
          {children}
        </Box>
      ),
    }}
  >
    {message.content.replace(/\[(S\d+)\]/g, (whole, identifier: string) => sourceById.has(identifier) ? `[${identifier}](#${identifier})` : `${whole} (source not attributed)`)}
  </ReactMarkdown>

  if (!assistant) {
    return (
      <Box className="chat-message-group chat-user-group" sx={{ display: 'flex', justifyContent: 'flex-end', minWidth: 0 }}>
        <Box sx={{ minWidth: 0, maxWidth: { xs: '88%', sm: '78%' } }}>
          <Box
            sx={{
              px: { xs: 1.75, sm: 2.15 },
              py: 1.25,
              borderRadius: '18px 18px 4px 18px',
              bgcolor: 'primary.main',
              color: 'primary.contrastText',
              boxShadow: '0 4px 14px -8px rgba(0, 72, 44, 0.38)',
              overflowWrap: 'anywhere',
              whiteSpace: 'pre-wrap',
              fontSize: '0.93rem',
              lineHeight: 1.55,
            }}
          >
            {message.content}
          </Box>
          {message.scope_documents && <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.5, textAlign: 'right' }}>{message.scope_documents.length ? `Scope: ${message.scope_documents.map(document => document.document_name).join(', ')}` : 'Scope: All Documents'}</Typography>}
          <Stack
            direction="row"
            justifyContent="flex-end"
            alignItems="center"
            spacing={0.5}
            className="chat-message-actions"
            sx={{ mt: 0.45, pr: 0.25 }}
          >
            {message.created_at && (
              <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.72rem' }}>
                {new Date(message.created_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}
              </Typography>
            )}
            <Tooltip title={copied ? 'Copied' : 'Copy message'}>
              <IconButton
                size="small"
                aria-label="Copy message"
                onClick={handleCopy}
                sx={{ width: 26, height: 26, borderRadius: 1.25, color: copied ? 'success.main' : 'text.secondary' }}
              >
                <ActionGlyph name={copied ? 'check' : 'copy'} size={14} />
              </IconButton>
            </Tooltip>
          </Stack>
        </Box>
      </Box>
    )
  }

  return (
    <Box className="chat-message-group" sx={{ display: 'flex', alignItems: 'flex-start', gap: { xs: 1.25, sm: 1.75 }, minWidth: 0 }}>
      {/* Subtle Assistant Identity Mark */}
      <Box
        aria-hidden="true"
        sx={{
          width: 28,
          height: 28,
          mt: 0.15,
          borderRadius: 2,
          flexShrink: 0,
          display: 'grid',
          placeItems: 'center',
          bgcolor: 'rgba(0, 72, 44, 0.08)',
          color: 'primary.main',
          border: '1px solid rgba(0, 72, 44, 0.14)',
        }}
      >
        <ActionGlyph name="spark" size={15} />
      </Box>

      <Box sx={{ minWidth: 0, flex: 1 }}>
        <Stack direction="row" alignItems="center" spacing={1} sx={{ mb: 0.5, minHeight: 24 }}>
          <Typography variant="caption" sx={{ fontWeight: 700, fontSize: '0.8rem', color: 'text.primary', letterSpacing: '-0.01em' }}>
            DocuVault AI
          </Typography>
        </Stack>

        {displayScope.length > 0 && <Box sx={{ mb: 1.25 }}>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 0.5, fontWeight: 600 }}>Documents selected for this response</Typography>
          <Stack direction="row" spacing={0.75} useFlexGap flexWrap="wrap">
            {displayScope.map(document => <Chip key={document.document_id} size="small" variant="outlined" icon={<ActionGlyph name="document" size={15} />} label={document.document_name} title={`${document.document_name} · ${document.document_id}`} sx={{ bgcolor: '#F2F8F4', borderColor: '#B9D8C4', color: 'primary.main', maxWidth: '100%' }} />)}
          </Stack>
        </Box>}

        {unverifiedHistory && <Alert severity="warning" sx={{ mb: 1.25 }} action={<Button color="inherit" size="small" onClick={() => setShowUnverified(value => !value)}>{showUnverified ? 'Hide' : 'Show response'}</Button>}>
          This earlier response could not be fully checked against document passages. Treat it as unverified.
        </Alert>}

        {message.content && !hideUnverified ? (
          <Box
            className={isStreamingText ? 'chat-streaming-caret' : undefined}
            sx={{
              lineHeight: 1.7,
              fontSize: '0.945rem',
              color: 'text.primary',
              overflowWrap: 'anywhere',
              '& h1, & h2, & h3, & h4': {
                fontFamily: 'var(--dv-heading)',
                fontWeight: 700,
                letterSpacing: '-0.02em',
                lineHeight: 1.35,
                color: 'text.primary',
                mt: 2,
                mb: 0.75,
              },
              '& h1': { fontSize: '1.25rem' },
              '& h2': { fontSize: '1.1rem' },
              '& h3': { fontSize: '0.99rem' },
              '& h4': { fontSize: '0.94rem' },
              '& h1:first-of-type, & h2:first-of-type, & h3:first-of-type': { mt: 0.25 },
              '& p': { my: 0.85 },
              '& p:first-of-type': { mt: 0 },
              '& p:last-child': { mb: 0 },
              '& ul, & ol': { my: 0.75, pl: 2.75 },
              '& li': { my: 0.4, pl: 0.25 },
              '& li::marker': { color: 'primary.main', fontWeight: 600 },
              '& blockquote': {
                m: 0,
                my: 1.25,
                pl: 2,
                pr: 1.5,
                py: 0.65,
                borderLeft: '3px solid',
                borderColor: 'primary.main',
                bgcolor: '#F6F9F7',
                borderRadius: '0 8px 8px 0',
                color: 'text.secondary',
              },
              '& hr': { border: 0, borderTop: '1px solid #E2E8E5', my: 1.75 },
              '& strong': { fontWeight: 650, color: '#101B16' },
            }}
          >
            {body}
          </Box>
        ) : waitingForText ? (
          <Stack spacing={1.25} sx={{ py: 0.75 }}>
            <Stack direction="row" alignItems="center" spacing={1}>
              <CircularProgress size={16} thickness={4.5} />
              <Typography variant="body2" sx={{ fontSize: '0.86rem', color: 'text.primary', fontWeight: 500 }}>
                {streamStage || 'Searching documents and preparing an answer…'}
              </Typography>
              {!/\(\d+s\)$/.test(streamStage) && elapsedSeconds > 0 && (
                <Typography variant="caption" color="text.secondary" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                  {elapsedSeconds}s
                </Typography>
              )}
            </Stack>
          </Stack>
        ) : null}

        {message.status === 'failed' && (
          <Alert severity="error" sx={{ mt: 1.25, borderRadius: 2 }}>
            {formatChatError(message.error_message)}
          </Alert>
        )}

        {message.status === 'cancelled' && (
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.85, fontStyle: 'italic' }}>
            {message.content ? 'Generation stopped. The partial response was saved.' : 'Generation stopped before the answer was checked.'}
          </Typography>
        )}

        {/* Sources Section — grouped by unique document, hidden while generating, collapsed by default */}
        {showSources && !hideUnverified && (
          <Box sx={{ mt: 1.5 }}>
            <Stack direction="row" alignItems="center" spacing={1.25} flexWrap="wrap" useFlexGap>
              <Button
                size="small"
                variant="outlined"
                onClick={() => setSourcesExpanded((current) => !current)}
                startIcon={<ActionGlyph name="document" size={14} />}
                endIcon={<ActionGlyph name={sourcesExpanded ? 'chevronUp' : 'chevronDown'} size={16} />}
                sx={{
                  minHeight: 28,
                  px: 1.15,
                  borderRadius: 999,
                  fontSize: '0.76rem',
                  fontWeight: 600,
                  color: sourcesExpanded ? 'primary.main' : 'text.secondary',
                  borderColor: sourcesExpanded ? alpha('#00482C', 0.35) : '#E2E8E5',
                  bgcolor: sourcesExpanded ? alpha('#00482C', 0.05) : '#FAFBFA',
                  '&:hover': {
                    borderColor: alpha('#00482C', 0.4),
                    bgcolor: alpha('#00482C', 0.07),
                    color: 'primary.main',
                  },
                  '& .MuiButton-startIcon': { mr: 0.5 },
                  '& .MuiButton-endIcon': { ml: 0.35 },
                }}
              >
                Sources ({documentSources.length})
              </Button>
              <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.72rem' }}>
                {hasAttribution && typeof message.total_contribution === 'number'
                  ? message.attribution_status === 'extractive' ? 'Shares of displayed excerpt text' : `Shares of matched evidence${message.attribution_status === 'partial' ? ' · some claims unverified' : ''}`
                  : 'Attribution unavailable'}
              </Typography>
            </Stack>

            <Collapse in={sourcesExpanded} unmountOnExit>
              <Stack spacing={1} sx={{ mt: 1.15 }}>
                {documentSources.map((doc) => {
                  const docKey = doc.document_id ?? `name:${doc.document_name}`
                  const isDocExpanded = Boolean(expandedDocs[docKey])
                  const pct = typeof doc.contribution_percentage === 'number' ? doc.contribution_percentage : null
                  const pagesLabel = doc.page_numbers.length
                    ? `Page${doc.page_numbers.length === 1 ? '' : 's'} ${doc.page_numbers.join(', ')}`
                    : null
                  const previewSource: Source = {
                    source_identifier: doc.snippets[0]?.source_identifier ?? 'S1',
                    document_id: doc.document_id,
                    document_name: doc.document_name,
                    document_format: doc.document_format,
                    page_number: doc.page_numbers[0] ?? null,
                    section_name: doc.snippets[0]?.section_name ?? null,
                    chunk_id: doc.chunk_ids[0] ?? '',
                    source_excerpt: doc.snippets[0]?.source_excerpt ?? '',
                    relevance_score: doc.max_relevance_score,
                    contribution_percentage: pct,
                  }

                  return (
                    <Box
                      key={docKey}
                      sx={{
                        px: 1.4,
                        py: 1.1,
                        borderRadius: 2,
                        border: '1px solid #E5EBE8',
                        bgcolor: '#FAFCFB',
                        minWidth: 0,
                      }}
                    >
                      <Stack direction="row" alignItems="center" justifyContent="space-between" spacing={1}>
                        <Stack direction="row" alignItems="center" spacing={0.85} sx={{ minWidth: 0, flex: 1 }}>
                          <Box component="span" sx={{ display: 'inline-flex', color: 'primary.main', flexShrink: 0 }}>
                            <ActionGlyph name="document" size={15} />
                          </Box>
                          <Button
                            size="small"
                            onClick={() => onPreview(previewSource)}
                            disabled={!doc.document_id}
                            sx={{
                              p: 0,
                              minWidth: 0,
                              minHeight: 0,
                              fontSize: '0.84rem',
                              fontWeight: 650,
                              color: 'text.primary',
                              textTransform: 'none',
                              justifyContent: 'flex-start',
                              textAlign: 'left',
                              overflow: 'hidden',
                              textOverflow: 'ellipsis',
                              whiteSpace: 'nowrap',
                              '&:hover': { color: 'primary.main', bgcolor: 'transparent' },
                            }}
                          >
                            {doc.document_name}
                          </Button>
                        </Stack>

                        <Stack direction="row" alignItems="center" spacing={0.75} sx={{ flexShrink: 0 }}>
                          {hasAttribution && pct !== null && (
                            <Box sx={{ position: 'relative', display: 'inline-flex', width: 36, height: 36, alignItems: 'center', justifyContent: 'center' }}>
                              <CircularProgress
                                variant="determinate"
                                value={100}
                                size={36}
                                thickness={3.5}
                                aria-hidden="true"
                                sx={{ position: 'absolute', color: '#E5EBE8' }}
                              />
                              <CircularProgress
                                variant="determinate"
                                value={Math.max(0, Math.min(100, pct))}
                                size={36}
                                thickness={3.5}
                                aria-label={`${doc.document_name} contribution ${formatPercentage(pct)}`}
                                sx={{ position: 'absolute', color: 'primary.main', '& .MuiCircularProgress-circle': { strokeLinecap: 'round' } }}
                              />
                              <Typography variant="caption" sx={{ fontSize: '0.52rem', fontWeight: 700, color: 'primary.main', fontVariantNumeric: 'tabular-nums' }}>
                                {formatPercentage(pct)}
                              </Typography>
                            </Box>
                          )}
                          <Tooltip title={isDocExpanded ? 'Hide evidence snippets' : 'Show evidence snippets'}>
                            <IconButton
                              size="small"
                              aria-label={`${isDocExpanded ? 'Hide' : 'Show'} evidence from ${doc.document_name}`}
                              onClick={() => setExpandedDocs((current) => ({ ...current, [docKey]: !current[docKey] }))}
                              sx={{ width: 24, height: 24, color: 'text.secondary' }}
                            >
                              <ActionGlyph name={isDocExpanded ? 'chevronUp' : 'chevronDown'} size={16} />
                            </IconButton>
                          </Tooltip>
                        </Stack>
                      </Stack>

                      <Stack direction="row" alignItems="center" justifyContent="space-between" spacing={1} sx={{ mt: 0.55 }}>
                        <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.72rem' }}>
                          {[
                            doc.document_format?.toUpperCase(),
                            pagesLabel,
                            `${doc.snippets.length} passage${doc.snippets.length === 1 ? '' : 's'}`,
                          ].filter(Boolean).join(' · ')}
                        </Typography>
                        {doc.document_id && (
                          <Button
                            size="small"
                            variant="text"
                            onClick={() => onPreview(previewSource)}
                            sx={{ minHeight: 22, px: 0.65, fontSize: '0.72rem', fontWeight: 600 }}
                          >
                            Preview
                          </Button>
                        )}
                      </Stack>

                      <Collapse in={isDocExpanded} unmountOnExit>
                        <Stack spacing={0.75} sx={{ mt: 0.9, pt: 0.85, borderTop: '1px solid #E8EEEA' }}>
                          {doc.snippets.map((snippet) => {
                            const isHighlighted = highlightedSource === snippet.source_identifier
                            return (
                              <Box
                                id={sourceDomId(message.id, snippet.source_identifier)}
                                key={snippet.source_identifier}
                                sx={(theme) => ({
                                  p: 0.95,
                                  borderRadius: 1.5,
                                  bgcolor: isHighlighted ? alpha(theme.palette.primary.main, 0.08) : '#FFFFFF',
                                  border: '1px solid',
                                  borderColor: isHighlighted ? theme.palette.primary.main : '#E9EFEC',
                                  transition: 'background-color 200ms ease, border-color 200ms ease',
                                })}
                              >
                                <Stack direction="row" alignItems="center" justifyContent="space-between" spacing={1}>
                                  <Stack direction="row" alignItems="center" spacing={0.65}>
                                    <Typography
                                      variant="caption"
                                      sx={{
                                        px: 0.6,
                                        py: '1px',
                                        borderRadius: 1,
                                        fontSize: '0.68rem',
                                        fontWeight: 700,
                                        color: 'primary.main',
                                        bgcolor: 'rgba(0, 72, 44, 0.08)',
                                      }}
                                    >
                                      {snippet.source_identifier}
                                    </Typography>
                                    {snippet.page_number !== null && (
                                      <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.7rem' }}>
                                        Page {snippet.page_number}
                                      </Typography>
                                    )}
                                  </Stack>
                                  <Tooltip title="Retrieval ranking score (separate from answer contribution percentage)">
                                    <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.69rem', fontVariantNumeric: 'tabular-nums' }}>
                                      Retrieval {snippet.relevance_score.toFixed(4)}
                                    </Typography>
                                  </Tooltip>
                                </Stack>
                                <Typography
                                  variant="body2"
                                  color="text.secondary"
                                  sx={{
                                    mt: 0.45,
                                    fontSize: '0.79rem',
                                    lineHeight: 1.5,
                                    whiteSpace: 'pre-wrap',
                                    overflowWrap: 'anywhere',
                                  }}
                                >
                                  {snippet.source_excerpt}
                                </Typography>
                              </Box>
                            )
                          })}
                        </Stack>
                      </Collapse>
                    </Box>
                  )
                })}
              </Stack>

              <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.85, fontSize: '0.71rem' }}>
                {hasAttribution && typeof message.total_contribution === 'number'
                  ? message.attribution_status === 'extractive' ? 'Percentages show the share of quoted text from each document, not model contribution.' : `Estimated shares of matched evidence. ${message.attribution_status === 'partial' ? 'Some answer claims could not be linked to a source.' : 'Matching does not verify every claim.'}`
                  : 'Source attribution unavailable for this response.'}
              </Typography>
            </Collapse>
          </Box>
        )}

        {showNoAttributionNote && !hideUnverified && (
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1, fontSize: '0.72rem' }}>
            Source attribution unavailable — no reliable link to a supporting passage was found.
          </Typography>
        )}
        {assistant && message.status === 'completed' && message.attribution_status === 'filtered' && (
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1, fontSize: '0.72rem' }}>
            Some generated details were omitted because they could not be matched to a source. Evidence matching is an estimate.
          </Typography>
        )}
        {assistant && message.status === 'completed' && message.attribution_status === 'extractive' && (
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1, fontSize: '0.72rem' }}>
            This information is taken directly from document passages, not an AI-generated summary.
          </Typography>
        )}
        {assistant && message.status === 'completed' && message.attribution_status === 'not_applicable' && (
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1, fontSize: '0.72rem' }}>
            Based on current library filenames; no document passages were used.
          </Typography>
        )}

        {/* Understated Message Actions */}
        {message.status !== 'generating' && (
          <Stack direction="row" alignItems="center" spacing={0.25} className="chat-message-actions" sx={{ mt: 0.85, ml: -0.5 }}>
            <Tooltip title={copied ? 'Copied' : 'Copy message'}>
              <span>
              <IconButton
                size="small"
                aria-label="Copy message"
                disabled={hideUnverified || !message.content}
                onClick={handleCopy}
                sx={{ width: 28, height: 28, borderRadius: 1.25, color: copied ? 'success.main' : 'text.secondary' }}
              >
                <ActionGlyph name={copied ? 'check' : 'copy'} size={15} />
              </IconButton>
              </span>
            </Tooltip>
            {isLatest && message.status === 'failed' && (
              <Tooltip title="Retry response">
                <IconButton
                  size="small"
                  aria-label="Retry response"
                  onClick={onRetry}
                  sx={{ width: 28, height: 28, borderRadius: 1.25, color: 'text.secondary' }}
                >
                  <ActionGlyph name="refresh" size={16} />
                </IconButton>
              </Tooltip>
            )}
            {isLatest && message.status === 'completed' && (
              <Tooltip title="Regenerate response">
                <IconButton
                  size="small"
                  aria-label="Regenerate response"
                  onClick={onRegenerate}
                  sx={{ width: 28, height: 28, borderRadius: 1.25, color: 'text.secondary' }}
                >
                  <ActionGlyph name="refresh" size={16} />
                </IconButton>
              </Tooltip>
            )}
            {(message.created_at || durationLabel) && (
              <Typography variant="caption" color="text.secondary" sx={{ ml: 0.65, fontSize: '0.72rem', fontVariantNumeric: 'tabular-nums' }}>
                {[message.created_at ? new Date(message.created_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : null, durationLabel || null].filter(Boolean).join(' · ')}
              </Typography>
            )}
          </Stack>
        )}
      </Box>
    </Box>
  )
}

function markdownText(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(markdownText).join('')
  if (node && typeof node === 'object' && 'props' in node) return markdownText((node as { props: { children?: ReactNode } }).props.children)
  return ''
}
