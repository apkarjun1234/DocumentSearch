// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { DocumentContext, documentLabel, mentionQueryBeforeCursor } from '../DocumentContext'

afterEach(() => cleanup())

it('opens mention search only for a standalone @ at the cursor', () => {
  expect(mentionQueryBeforeCursor('Compare @invoice jan', 20)).toBe('invoice jan')
  expect(mentionQueryBeforeCursor('mail user@example.com', 21)).toBeNull()
  expect(mentionQueryBeforeCursor('ordinary text', 13)).toBeNull()
  expect(mentionQueryBeforeCursor('@', 1)).toBe('')
})

it('distinguishes duplicate names by document identity', () => {
  const first = { id: '12345678-first', name: 'invoice.pdf', format: 'pdf', status: 'ready' }
  const second = { ...first, id: '87654321-second' }
  expect(documentLabel(first)).not.toBe(documentLabel(second))
})

it('shows unavailable selections and allows clearing them', () => {
  const onChange = vi.fn()
  render(<DocumentContext value={[{ id: 'deleted', name: 'old.pdf', format: null, status: 'deleted' }]} disabled={false} onChange={onChange} />)
  expect(screen.getByText(/selected documents \(1\)/i)).toBeTruthy()
  expect(screen.getByText(/selected document is unavailable/i)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Clear all' }))
  expect(onChange).toHaveBeenCalledWith([])
})

it('shows that mentions override an existing document selection', () => {
  const selected = { id: 'one', name: 'selected.pdf', format: 'pdf', status: 'ready' }
  const mentioned = { id: 'two', name: 'mentioned.pdf', format: 'pdf', status: 'ready' }
  render(<DocumentContext value={[selected]} mentions={[mentioned]} disabled={false} onChange={vi.fn()} />)
  expect(screen.getByText('Mentioned Documents (1)')).toBeTruthy()
  expect(screen.getByText(/mentions override the selected documents/i)).toBeTruthy()
  expect(screen.queryByRole('button', { name: /select documents/i })).toBeNull()
})
