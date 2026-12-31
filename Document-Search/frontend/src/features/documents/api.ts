import { apiFetch } from '../../services/apiFetch'

export type DocumentInfo = {
  id: string
  name: string
  relative_path?: string | null
  format: string
  size: number
  status: 'queued' | 'processing' | 'ready' | 'failed'
  processing_stage?: 'extracting' | 'chunking' | 'embedding' | 'indexing' | null
  indexed_chunks?: number | null
  total_chunks?: number | null
  error: string | null
  created_at: string
}

export const SUPPORTED_EXTENSIONS = [
  'pdf', 'png', 'jpg', 'jpeg', 'docx', 'txt', 'xlsx', 'csv', 'md', 'markdown', 'json', 'html', 'htm', 'pptx', 'xml', 'tsv',
] as const

export const ACCEPTED_FILE_TYPES = SUPPORTED_EXTENSIONS.map((ext) => `.${ext}`).join(',')
export const SUPPORTED_FORMAT_LABEL = 'PDF, PNG, JPG, JPEG, DOCX, TXT, XLSX, CSV, MD, JSON, HTML, PPTX, XML, TSV'

export const DOCUMENT_STATUS_OPTIONS = ['queued', 'processing', 'ready', 'failed'] as const
export const DOCUMENT_FORMAT_OPTIONS = ['pdf', 'png', 'jpg', 'docx', 'txt', 'xlsx', 'csv', 'md', 'json', 'html', 'pptx', 'xml', 'tsv'] as const

export type DocumentListFilters = { search: string; status: string[]; formats: string[]; fromDate: string; toDate: string }
export const EMPTY_DOCUMENT_FILTERS: DocumentListFilters = { search: '', status: [], formats: [], fromDate: '', toDate: '' }

export function documentPageUrl(filters: DocumentListFilters, offset: number, limit: number) {
  const params = new URLSearchParams({ offset: String(offset), limit: String(limit) })
  if (filters.search.trim()) params.set('search', filters.search.trim())
  for (const status of filters.status) params.append('status', status)
  for (const format of filters.formats) params.append('formats', format)
  if (filters.fromDate) params.set('from_date', filters.fromDate)
  if (filters.toDate) params.set('to_date', filters.toDate)
  return `${documentsUrl}/paged?${params}`
}

export function documentExportUrl(filters: DocumentListFilters, format: 'pdf' | 'xlsx') {
  const params = new URLSearchParams()
  if (filters.search.trim()) params.set('search', filters.search.trim())
  for (const status of filters.status) params.append('status', status)
  for (const fileFormat of filters.formats) params.append('formats', fileFormat)
  if (filters.fromDate) params.set('from_date', filters.fromDate)
  if (filters.toDate) params.set('to_date', filters.toDate)
  return `${documentsUrl}/export.${format}?${params}`
}

export function isSupportedFilename(name: string) {
  const ext = name.toLowerCase().split('.').pop() ?? ''
  return (SUPPORTED_EXTENSIONS as readonly string[]).includes(ext)
}

export class ApiError extends Error {
  constructor(message: string, readonly code?: string) {
    super(message)
  }
}

export const documentsUrl = '/api/v1/documents'

export async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await apiFetch(url, options)
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    const detail = data?.detail
    const message = detail?.message ?? (typeof detail === 'string' && detail !== 'Not Found' ? detail : null)
    throw new ApiError(
      message ?? (response.status === 404 && url === '/api/v1/search'
        ? 'Search endpoint is unavailable. Restart the backend to load the latest application code.'
        : `Request failed (HTTP ${response.status}).`),
      data?.detail?.code,
    )
  }
  return (response.status === 204 ? undefined : await response.json()) as T
}

export function uploadDocument(file: File, relativePath?: string) {
  const body = new FormData()
  body.append('file', file)
  if (relativePath) body.append('relative_path', relativePath)
  return request<DocumentInfo>(documentsUrl, { method: 'POST', body })
}
