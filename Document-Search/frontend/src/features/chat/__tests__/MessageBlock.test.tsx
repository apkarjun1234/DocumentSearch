// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { MessageBlock } from '../ChatPage'

afterEach(() => cleanup())
const actions = { isLatest: true, streamStage: '', onPreview: vi.fn(), onRetry: vi.fn(), onRegenerate: vi.fn(), onCopy: vi.fn() }

it('shows selected documents on the assistant response', () => {
  render(<MessageBlock {...actions} message={{ id: 'scope', role: 'assistant', status: 'completed', content: 'No matching passages.', attribution_status: 'no_results', sources: [], scope_documents: [{ document_id: 'id-one', document_name: 'policy.pdf' }, { document_id: 'id-two', document_name: 'report.pdf' }] }} />)
  expect(screen.getByText('Documents selected for this response')).toBeTruthy()
  expect(screen.getByText('policy.pdf')).toBeTruthy()
  expect(screen.getByText('report.pdf')).toBeTruthy()
})

it('keeps previous unverified answers behind a warning', () => {
  render(<MessageBlock {...actions} message={{ id: 'a', role: 'assistant', status: 'completed', content: 'An unsupported answer.', attribution_status: 'unavailable', sources: [] }} />)
  expect(screen.getByText(/could not be fully checked/i)).toBeTruthy()
  expect(screen.queryByText('An unsupported answer.')).toBeNull()
  expect((screen.getByRole('button', { name: 'Copy message' }) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: 'Show response' }))
  expect(screen.getByText('An unsupported answer.')).toBeTruthy()
})

it('shows the new insufficient-evidence response without collapsing it', () => {
  const content = "I couldn't verify an answer from the available document passages. Try a more specific question or check the original documents."
  render(<MessageBlock {...actions} message={{ id: 'b', role: 'assistant', status: 'completed', content, attribution_status: 'unavailable', sources: [] }} />)
  expect(screen.getByText(content)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Show response' })).toBeNull()
})

it.each(['unavailable', 'no_results'] as const)('shows selected-document no-results messages with %s status', (attributionStatus) => {
  const content = "I couldn't find relevant information in the selected documents. Please try another question or select additional documents."
  render(<MessageBlock {...actions} message={{ id: 'scoped-empty', role: 'assistant', status: 'completed', content, attribution_status: attributionStatus, sources: [] }} />)
  expect(screen.getByText(content)).toBeTruthy()
  expect(screen.queryByText(/could not be fully checked/i)).toBeNull()
  expect(screen.queryByText(/source attribution unavailable/i)).toBeNull()
})

it('does not assume older answers without attribution were verified', () => {
  render(<MessageBlock {...actions} message={{ id: 'c', role: 'assistant', status: 'completed', content: 'An older answer.', sources: [] }} />)
  expect(screen.getByText(/could not be fully checked/i)).toBeTruthy()
  expect(screen.queryByText('An older answer.')).toBeNull()
})

it('labels extractive percentages as shares of quoted text', () => {
  const source = { source_identifier: 'S1', document_id: 'doc', document_name: 'textiles.html', document_format: 'html', page_number: null, section_name: null, chunk_id: 'chunk', source_excerpt: 'Textiles report.', relevance_score: 0.03, contribution_percentage: 100 }
  const documentSource = { document_id: 'doc', document_name: 'textiles.html', document_format: 'html', contribution_percentage: 100, chunk_ids: ['chunk'], page_numbers: [], max_relevance_score: 0.03, snippets: [source] }
  render(<MessageBlock {...actions} message={{ id: 'd', role: 'assistant', status: 'completed', content: 'Matching excerpt [S1]', attribution_status: 'extractive', total_contribution: 100, sources: [source], document_sources: [documentSource] }} />)
  expect(screen.getByText('Shares of displayed excerpt text')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /Sources \(1\)/i }))
  expect(screen.getByText(/not model contribution/i)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Show response' })).toBeNull()
})

it('shows a combined filtered answer with an omission notice', () => {
  render(<MessageBlock {...actions} message={{ id: 'e', role: 'assistant', status: 'completed', content: 'Employees receive 18 days.', attribution_status: 'filtered', sources: [] }} />)
  expect(screen.getByText('Employees receive 18 days.')).toBeTruthy()
  expect(screen.getByText(/some generated details were omitted/i)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Show response' })).toBeNull()
})
