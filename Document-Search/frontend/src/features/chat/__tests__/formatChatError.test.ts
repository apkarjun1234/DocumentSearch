import { describe, expect, it } from 'vitest'
import { formatChatError } from '../formatChatError'

describe('chat error messages', () => {
  it('formats saved search errors without a raw status or object', () => {
    expect(formatChatError("503: {'code': 'search_unavailable', 'message': 'Search is temporarily unavailable.'}")).toBe('Search is temporarily unavailable. Check the search service and try again.')
  })
  it('handles structured errors and ordinary messages', () => {
    expect(formatChatError({ detail: { message: 'The model is unavailable.' } })).toBe('The model is unavailable.')
    expect(formatChatError('Please try again.')).toBe('Please try again.')
  })
})
