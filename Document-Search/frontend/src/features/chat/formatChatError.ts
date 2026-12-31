const searchUnavailable = 'Search is temporarily unavailable. Check the search service and try again.'

export function formatChatError(value: unknown): string {
  if (value && typeof value === 'object') {
    const error = value as { code?: unknown; message?: unknown; detail?: unknown }
    if (error.code === 'search_unavailable') return searchUnavailable
    if (error.detail) return formatChatError(error.detail)
    if (typeof error.message === 'string') return formatChatError(error.message)
    return 'The response could not be generated. Please try again.'
  }
  if (typeof value !== 'string' || !value.trim()) return 'The response could not be generated. Please try again.'
  if (value.includes('search_unavailable')) return searchUnavailable
  const legacyMessage = value.match(/^\s*\d{3}:\s*\{[^\n]*['"]message['"]\s*:\s*['"]([^'"]+)['"]/)
  return legacyMessage ? legacyMessage[1] : value
}
