import { request } from '../documents/api'

export type SearchMode = 'keyword' | 'semantic' | 'hybrid'
export type HistoryEntry = {
  id: string
  query: string
  mode: SearchMode
  result_count: number
  took_ms: number
  formats?: string[]
  filter_metadata_known?: boolean
  from_date?: string | null
  to_date?: string | null
  created_at: string
  occurrence_count?: number
}
export type HistoryPage = { items: HistoryEntry[]; total: number; page: number; page_size: number }
export const historyUrl = '/api/v1/search-history'
export function getHistory(params: URLSearchParams, signal?: AbortSignal) {
  return request<HistoryPage>(`${historyUrl}?${params}`, { signal })
}
