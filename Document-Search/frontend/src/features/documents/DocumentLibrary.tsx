import {
  Box, Button, Checkbox, Chip, Container, Dialog, DialogActions, DialogContent,
  DialogTitle, IconButton, LinearProgress, MenuItem, Paper, Skeleton, Stack, Table, TableBody, CircularProgress,
  TableCell, TableContainer, TableHead, TableRow, Tooltip, Typography,
} from '@mui/material'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import {
  DOCUMENT_FORMAT_OPTIONS, DOCUMENT_STATUS_OPTIONS, documentPageUrl,
  documentExportUrl, documentsUrl, request, SUPPORTED_FORMAT_LABEL, type DocumentInfo, type DocumentListFilters,
} from './api'
import type { ImportSummary } from './directoryImport'
import { DocumentUploadDialog } from './DocumentUploadDialog'
import { DocumentActionIcon } from './DocumentActionIcon'
import { useSnackbar } from '../../components/snackbar/useSnackbar'
import { DocumentPreviewDialog } from '../../components/DocumentPreviewDialog'
import { DocumentFormatBadge } from '../../components/DocumentFormatBadge'
import { LabeledInput } from '../../components/LabeledInput'
import { useInfiniteScroll } from '../../hooks/useInfiniteScroll'
import { apiFetch } from '../../services/apiFetch'

const statusLabels = {
  queued: 'Queued',
  processing: 'Processing',
  ready: 'Ready',
  failed: 'Failed',
} as const

const stageLabels = {
  extracting: 'Extracting text',
  chunking: 'Splitting into chunks',
  embedding: 'Generating embeddings',
  indexing: 'Writing to OpenSearch',
} as const

const columnWidths = [300, 132, 96, 180, 168]
const tableMinWidth = columnWidths.reduce((total, width) => total + width, 0)
const pageSize = 20
type DocumentPage = { items: DocumentInfo[]; total: number; offset: number; has_more: boolean }
const blankFilters = (): DocumentListFilters => ({ search: '', status: [], formats: [], fromDate: '', toDate: '' })

function sameValues(left: string[], right: string[]) {
  if (left.length !== right.length) return false
  const sortedLeft = [...left].sort()
  const sortedRight = [...right].sort()
  return sortedLeft.every((value, index) => value === sortedRight[index])
}

function sameDocumentFilters(left: DocumentListFilters, right: DocumentListFilters) {
  return left.search === right.search && sameValues(left.status, right.status) && sameValues(left.formats, right.formats) && left.fromDate === right.fromDate && left.toDate === right.toDate
}

function fileSize(size: number) {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function createdDate(value: string) {
  return new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(value))
}

export function DocumentLibrary() {
  const showSnackbar = useSnackbar()
  const lastLoadError = useRef('')
  const generation = useRef(0)
  const pageInFlight = useRef(false)
  const nextOffset = useRef(0)
  const [documents, setDocuments] = useState<DocumentInfo[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [openingChat, setOpeningChat] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [bulkDeleteOpen, setBulkDeleteOpen] = useState(false)
  const [exporting, setExporting] = useState<'pdf' | 'xlsx' | null>(null)
  const [loadError, setLoadError] = useState('')
  const [loadErrorPage, setLoadErrorPage] = useState(false)
  const [pageLoading, setPageLoading] = useState(false)
  const [hasMore, setHasMore] = useState(false)
  const [total, setTotal] = useState(0)
  const [report, setReport] = useState<ImportSummary | null>(null)
  const [reportDocuments, setReportDocuments] = useState<DocumentInfo[] | null>(null)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [showImportDetails, setShowImportDetails] = useState(false)
  const [preview, setPreview] = useState<DocumentInfo | null>(null)
  const [remove, setRemove] = useState<DocumentInfo | null>(null)
  const [filters, setFilters] = useState<DocumentListFilters>(blankFilters)
  const [appliedFilters, setAppliedFilters] = useState<DocumentListFilters>(blankFilters)
  const searchTimer = useRef<number | undefined>(undefined)

  const refresh = useCallback(async (signal?: AbortSignal) => {
    const current = ++generation.current
    pageInFlight.current = false
    setLoadError('')
    setPageLoading(true)
    try {
      const latest = await request<DocumentPage>(documentPageUrl(appliedFilters, 0, pageSize), { signal })
      if (!signal?.aborted && generation.current === current) {
        setDocuments(latest.items)
        setTotal(latest.total)
        setHasMore(latest.has_more)
        nextOffset.current = latest.items.length
        setLoadError('')
        lastLoadError.current = ''
      }
    } catch (error) {
      if (signal?.aborted || generation.current !== current) return
      const text = (error as Error).message
      setLoadError(text)
      setLoadErrorPage(false)
      if (text !== lastLoadError.current) {
        lastLoadError.current = text
        showSnackbar({ message: text, severity: 'error' })
      }
    } finally {
      if (generation.current === current && !signal?.aborted) setPageLoading(false)
    }
  }, [appliedFilters, showSnackbar])

  const loadMore = useCallback(async (retry = false) => {
    if (pageInFlight.current || pageLoading || busy || !hasMore || (loadError && !retry)) return
    if (retry) setLoadError('')
    pageInFlight.current = true
    setPageLoading(true)
    const current = generation.current
    const offset = nextOffset.current
    try {
      const page = await request<DocumentPage>(documentPageUrl(appliedFilters, offset, pageSize))
      if (generation.current !== current) return
      setDocuments(existing => {
        const known = new Set(existing?.map(document => document.id))
        return [...(existing ?? []), ...page.items.filter(document => !known.has(document.id))]
      })
      nextOffset.current = offset + page.items.length
      setTotal(page.total)
      setHasMore(page.has_more && page.items.length > 0)
    } catch (error) {
      if (generation.current !== current) return
      const message = (error as Error).message
      setLoadError(message)
      setLoadErrorPage(true)
      showSnackbar({ severity: 'error', message })
    } finally {
      if (generation.current === current) {
        pageInFlight.current = false
        setPageLoading(false)
      }
    }
  }, [appliedFilters, busy, hasMore, loadError, pageLoading, showSnackbar])
  const sentinel = useInfiniteScroll(hasMore && !pageLoading && !busy && !loadError, () => void loadMore())

  useEffect(() => {
    window.clearTimeout(searchTimer.current)
    const search = filters.search.trim()
    if (search === appliedFilters.search) return
    searchTimer.current = window.setTimeout(() => {
      setAppliedFilters(previous => previous.search === search ? previous : { ...previous, search })
    }, 300)
    return () => window.clearTimeout(searchTimer.current)
  }, [filters.search, appliedFilters.search])

  function applySelectedFilters() {
    window.clearTimeout(searchTimer.current)
    if (filters.fromDate && filters.toDate && filters.fromDate > filters.toDate) {
      showSnackbar({ severity: 'error', message: 'From Date must not be later than To Date.' })
      return
    }
    setAppliedFilters(previous => sameDocumentFilters(previous, filters) ? previous : { ...filters, search: filters.search.trim() })
  }

  function flushFilters(event: FormEvent) {
    event.preventDefault()
    window.clearTimeout(searchTimer.current)
    if (filters.fromDate && filters.toDate && filters.fromDate > filters.toDate) {
      showSnackbar({ severity: 'error', message: 'From Date must not be later than To Date.' })
      return
    }
    setAppliedFilters({
      search: filters.search.trim(),
      status: [...filters.status],
      formats: [...filters.formats],
      fromDate: filters.fromDate,
      toDate: filters.toDate,
    })
  }

  function updateDateFilter(field: 'fromDate' | 'toDate', value: string) {
    const next = { ...filters, [field]: value }
    setFilters(next)
    if (next.fromDate && next.toDate && next.fromDate > next.toDate) return
    window.clearTimeout(searchTimer.current)
    setAppliedFilters(previous => sameDocumentFilters(previous, next) ? previous : { ...next, search: next.search.trim() })
  }

  function resetFilters() {
    window.clearTimeout(searchTimer.current)
    setFilters(blankFilters())
    setAppliedFilters(blankFilters())
  }

  const filtersActive = !!appliedFilters.search || appliedFilters.status.length > 0 || appliedFilters.formats.length > 0 || !!appliedFilters.fromDate || !!appliedFilters.toDate
  const dateRangeInvalid = !!filters.fromDate && !!filters.toDate && filters.fromDate > filters.toDate
  const hasHiddenSelection = selectedIds.some(id => !documents?.some(document => document.id === id)) || !sameDocumentFilters({ ...filters, search: filters.search.trim() }, appliedFilters)

  async function openChat(documentIds: string[]) {
    if (!documentIds.length || openingChat) return
    setOpeningChat(true)
    let createdId = ''
    try {
      const conversation = await request<{ id: string }>('/api/v1/chat/conversations', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      createdId = conversation.id
      await request(`/api/v1/chat/conversations/${conversation.id}/documents`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ document_ids: documentIds }) })
      window.history.pushState(null, '', `/chat?conversation=${encodeURIComponent(conversation.id)}`)
      window.dispatchEvent(new PopStateEvent('popstate'))
    } catch (error) {
      if (createdId) await request(`/api/v1/chat/conversations/${createdId}`, { method: 'DELETE' }).catch(() => undefined)
      showSnackbar({ severity: 'error', message: (error as Error).message })
    }
    finally { setOpeningChat(false) }
  }

  async function downloadSelected() {
    if (!selectedIds.length || downloading) return
    setDownloading(true)
    try {
      const response = await apiFetch(`${documentsUrl}/download-bundle`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ document_ids: selectedIds }),
      })
      if (!response.ok) {
        const payload = await response.json().catch(() => null)
        throw new Error(payload?.detail?.message ?? `Download failed (HTTP ${response.status}).`)
      }
      const url = URL.createObjectURL(await response.blob())
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = 'DocuVault_Documents.zip'
      document.body.append(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      showSnackbar({ severity: 'error', message: (error as Error).message })
    } finally { setDownloading(false) }
  }

  async function deleteSelected() {
    const ids = [...selectedIds]
    setBusy(true)
    const deleted: string[] = []
    let failed = 0
    try {
      for (let index = 0; index < ids.length; index += 4) {
        const batch = ids.slice(index, index + 4)
        const results = await Promise.allSettled(batch.map(id => request(`${documentsUrl}/${id}`, { method: 'DELETE' })))
        results.forEach((result, position) => {
          if (result.status === 'fulfilled') deleted.push(batch[position])
          else failed++
        })
      }
      setSelectedIds(current => current.filter(id => !deleted.includes(id)))
      setBulkDeleteOpen(false)
      showSnackbar({ severity: failed ? 'warning' : 'success', message: failed ? `${deleted.length} deleted; ${failed} could not be deleted. Please retry.` : `${deleted.length} document${deleted.length === 1 ? '' : 's'} deleted.` })
      await refresh()
    } finally { setBusy(false) }
  }

  async function exportDocuments(format: 'pdf' | 'xlsx') {
    if (total === 0) {
      showSnackbar({ severity: 'info', message: 'There are no documents matching the current filters to export.' })
      return
    }
    setExporting(format)
    try {
      const response = await apiFetch(documentExportUrl(appliedFilters, format))
      if (!response.ok) {
        const payload = await response.json().catch(() => null)
        throw new Error(payload?.detail?.message ?? `Export failed (HTTP ${response.status}).`)
      }
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      const today = new Date().toISOString().slice(0, 10)
      anchor.href = url
      anchor.download = `DocuVault_Documents_${today}.${format}`
      document.body.append(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      showSnackbar({ severity: 'success', message: `Exported ${total} matching document${total === 1 ? '' : 's'}.` })
    } catch (error) {
      showSnackbar({ severity: 'error', message: (error as Error).message })
    } finally {
      setExporting(null)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    async function run() {
      await refresh(controller.signal)
    }
    void run()
    return () => { generation.current++; controller.abort() }
  }, [refresh])

  const activeIds = documents?.filter(row => ['queued', 'processing'].includes(row.status)).map(row => row.id).join(',') ?? ''
  useEffect(() => {
    if (!activeIds || busy) return
    const controller = new AbortController()
    let timer: number
    async function poll() {
      try {
        const updated = await Promise.all(activeIds.split(',').map(id =>
          request<DocumentInfo>(`${documentsUrl}/${id}`, { signal: controller.signal })))
        if (!controller.signal.aborted) {
          const byId = new Map(updated.map(document => [document.id, document]))
          setDocuments(existing => existing?.map(document => byId.get(document.id) ?? document) ?? null)
        }
      } catch {
        if (!controller.signal.aborted) await refresh(controller.signal)
      }
      if (!controller.signal.aborted) timer = window.setTimeout(() => void poll(), 1500)
    }
    timer = window.setTimeout(() => void poll(), 1500)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [activeIds, busy, refresh])

  async function act(action: () => Promise<unknown>) {
    setBusy(true)
    try {
      await action()
    } catch (error) {
      showSnackbar({ severity: 'error', message: (error as Error).message })
    } finally {
      await refresh()
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!showImportDetails || !report?.accepted.length) return
    const controller = new AbortController()
    let timer: number | undefined
    async function updateReport() {
      const results = await Promise.all(report!.accepted.map(id =>
        request<DocumentInfo>(`${documentsUrl}/${id}`, { signal: controller.signal }).catch(() => null)))
      if (controller.signal.aborted) return
      const found = results.filter((document): document is DocumentInfo => document !== null)
      setReportDocuments(found)
      if (found.some(document => document.status === 'queued' || document.status === 'processing')) {
        timer = window.setTimeout(() => void updateReport(), 1500)
      }
    }
    void updateReport()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [report, showImportDetails])

  const importedIds = new Set(report?.accepted)
  const imported = reportDocuments ?? documents?.filter(document => importedIds.has(document.id)) ?? []
  const readyImports = imported.filter(document => document.status === 'ready').length
  const failedImports = imported.filter(document => document.status === 'failed')
  const importMessage = report && (
    `${report.accepted.length} accepted, ${report.skipped} skipped, ${report.failed} failed to upload.`
  )

  return (
    <Container className="documents-page" maxWidth={false} sx={{ p: 2, width: 'calc(100% - 32px)', minWidth: 0, boxSizing: 'content-box', overflowX: 'hidden' }}>
      <Stack spacing={2}>
        <Stack className="page-heading" direction={{ xs: 'column', sm: 'row' }} useFlexGap flexWrap="wrap" gap={2}
          justifyContent="space-between" alignItems={{ xs: 'stretch', sm: 'flex-start' }}>
          <Box>
            <Typography component="h1" variant="h4">Documents</Typography>
            <Typography color="text.secondary" sx={{ mt: 0.5 }}>Manage and explore your document collection.</Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 0.75 }}>Supported formats: {SUPPORTED_FORMAT_LABEL}</Typography>
          </Box>
          <Stack className="page-actions" direction={{ xs: 'column', sm: 'row' }} spacing={1} useFlexGap flexWrap="wrap"
            alignItems={{ xs: 'stretch', sm: 'center' }} sx={{ width: { xs: '100%', sm: 'auto' }, '& .MuiButton-root': { minWidth: 0, px: { xs: 1, sm: 2 } } }}>
            <Button variant="contained" startIcon={<DocumentActionIcon name="upload" />} disabled={busy} onClick={() => setUploadOpen(true)}>Upload</Button>
            <Button variant="outlined" startIcon={exporting === 'pdf' ? <CircularProgress size={16} /> : <DocumentActionIcon name="pdf" />} disabled={total === 0 || busy || pageLoading || dateRangeInvalid || exporting !== null} onClick={() => void exportDocuments('pdf')}>Export PDF</Button>
            <Button variant="outlined" startIcon={exporting === 'xlsx' ? <CircularProgress size={16} /> : <DocumentActionIcon name="excel" />} disabled={total === 0 || busy || pageLoading || dateRangeInvalid || exporting !== null} onClick={() => void exportDocuments('xlsx')}>Export Excel</Button>
          </Stack>
        </Stack>

        <Paper className="workspace-card documents-filters" component="form" variant="outlined" onSubmit={flushFilters}
          aria-label="Filter documents" sx={{ p: { xs: 1.5, sm: 2 } }}>
          <Box sx={{ display: 'grid', gap: 1.5, alignItems: 'end', gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(auto-fit, minmax(180px, 1fr))' } }}>
            <LabeledInput fullWidth label="Search documents" placeholder="Filter by name or path" value={filters.search}
              onChange={event => setFilters({ ...filters, search: event.target.value })} />
            <LabeledInput fullWidth select label="Status" value={filters.status}
              SelectProps={{
                multiple: true,
                displayEmpty: true,
                onClose: applySelectedFilters,
                renderValue: (selected: unknown) => {
                  const values = selected as string[]
                  return values.length ? values.map(value => statusLabels[value as keyof typeof statusLabels]).join(', ') : 'All'
                },
              }}
              onChange={event => {
                const value = event.target.value as string | string[]
                setFilters(previous => ({ ...previous, status: Array.isArray(value) ? value : [value] }))
              }}>
              {DOCUMENT_STATUS_OPTIONS.map(status => <MenuItem key={status} value={status}>{statusLabels[status]}</MenuItem>)}
            </LabeledInput>
            <LabeledInput fullWidth select label="Format" value={filters.formats}
              SelectProps={{
                multiple: true,
                displayEmpty: true,
                onClose: applySelectedFilters,
                renderValue: (selected: unknown) => {
                  const values = selected as string[]
                  return values.length ? values.map(value => value.toUpperCase()).join(', ') : 'All'
                },
              }}
              onChange={event => {
                const value = event.target.value as string | string[]
                setFilters(previous => ({ ...previous, formats: Array.isArray(value) ? value : [value] }))
              }}>
              {DOCUMENT_FORMAT_OPTIONS.map(format => <MenuItem key={format} value={format}>{format.toUpperCase()}</MenuItem>)}
            </LabeledInput>
            <LabeledInput fullWidth label="From Date" type="date" value={filters.fromDate} inputProps={{ max: filters.toDate || undefined }} onChange={event => updateDateFilter('fromDate', event.target.value)} />
            <LabeledInput fullWidth label="To Date" type="date" value={filters.toDate} inputProps={{ min: filters.fromDate || undefined }} error={dateRangeInvalid} helperText={dateRangeInvalid ? 'To Date must be on or after From Date.' : undefined} onChange={event => updateDateFilter('toDate', event.target.value)} />
            <Tooltip title="Clear filters"><Box component="span" sx={{ justifySelf: 'end', gridColumn: { sm: '-2 / -1' } }}><IconButton aria-label="Clear document filters" onClick={resetFilters} disabled={!filtersActive && !filters.search && !filters.status.length && !filters.formats.length && !filters.fromDate && !filters.toDate}><DocumentActionIcon name="clear" /></IconButton></Box></Tooltip>
          </Box>
        </Paper>

        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap aria-label="Selected document actions">
          <Typography variant="body2" sx={{ mr: 1 }}>{selectedIds.length} selected</Typography>
          {selectedIds.length > 0 && <>
          {hasHiddenSelection && <Typography variant="body2" color="text.secondary">Some selected documents are hidden. Clear the selection or restore the document list to continue.</Typography>}
          <Button size="small" disabled={busy || openingChat || downloading} onClick={() => setSelectedIds([])}>Clear selection</Button>
          <Button variant="contained" startIcon={<DocumentActionIcon name="chat" />} disabled={hasHiddenSelection || busy || openingChat || downloading} onClick={() => void openChat(selectedIds)}>{openingChat ? 'Opening chat…' : 'Chat with AI'}</Button>
          <Button variant="outlined" startIcon={<DocumentActionIcon name="download" />} disabled={hasHiddenSelection || busy || openingChat || downloading} onClick={() => void downloadSelected()}>{downloading ? 'Preparing download…' : 'Download'}</Button>
          <Button variant="outlined" color="error" startIcon={<DocumentActionIcon name="delete" />} disabled={hasHiddenSelection || busy || openingChat || downloading} onClick={() => setBulkDeleteOpen(true)}>Delete selected</Button>
          </>}
        </Stack>

        {busy || (documents === null && !loadError) ? (
          <LinearProgress aria-label={busy ? 'Updating documents' : 'Loading documents'} />
        ) : null}
        {documents === null && !loadError && <Paper className="workspace-card" variant="outlined" sx={{ p: 2 }} aria-label="Loading document list">
          {[0, 1, 2].map(row => <Skeleton key={row} variant="rounded" height={56} sx={{ my: 1 }} />)}
        </Paper>}
        {loadError && (
          <Box><Tooltip title={loadErrorPage ? 'Retry loading documents' : 'Reload documents'}><IconButton aria-label={loadErrorPage ? 'Retry loading documents' : 'Reload documents'} onClick={() => {
            lastLoadError.current = ''
            if (loadErrorPage) void loadMore(true)
            else void refresh()
          }}><DocumentActionIcon name="retry" /></IconButton></Tooltip></Box>
        )}
        {documents?.length === 0 && (
          <Paper className="workspace-card" variant="outlined" sx={{ p: { xs: 2, sm: 3 }, textAlign: 'center' }}>
            <Typography variant="h6" gutterBottom>{filtersActive ? 'No documents match your filters' : 'Your document library is empty'}</Typography>
            <Typography color="text.secondary">{filtersActive ? 'Adjust or clear the filters to see more documents.' : 'Upload a file or choose a folder to import.'}</Typography>
          </Paper>
        )}
        {!!documents?.length && (
          <TableContainer className="workspace-card" component={Paper} variant="outlined" role="region"
            aria-label="Document table" tabIndex={0} sx={{ maxWidth: '100%', minHeight: 240, maxHeight: 'clamp(240px, 60dvh, 720px)', overflow: 'auto' }}>
            <Table stickyHeader aria-label="Document library" sx={{ tableLayout: 'fixed', minWidth: tableMinWidth }}>
              <colgroup>
                {columnWidths.map((width, index) => <col key={index} style={{ width }} />)}
              </colgroup>
              <TableHead>
                <TableRow>
                  <TableCell><Checkbox size="small" disabled={busy || openingChat || downloading} inputProps={{ 'aria-label': 'Select all loaded ready documents' }} checked={documents.some(doc => doc.status === 'ready') && documents.filter(doc => doc.status === 'ready').every(doc => selectedIds.includes(doc.id))} indeterminate={documents.some(doc => doc.status === 'ready' && selectedIds.includes(doc.id)) && !documents.filter(doc => doc.status === 'ready').every(doc => selectedIds.includes(doc.id))} onChange={event => setSelectedIds(current => event.target.checked ? [...new Set([...current, ...documents.filter(doc => doc.status === 'ready').map(doc => doc.id)])] : [])} />Document</TableCell>
                  <TableCell>Date Created</TableCell>
                  <TableCell>Size</TableCell>
                  <TableCell>Status</TableCell>
                  {/* <TableCell>Format</TableCell> */}
                  <TableCell align="center">Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {documents.map(document => (
                  <TableRow key={document.id} hover>
                    <TableCell component="th" scope="row">
                      <Stack direction="row" spacing={1.5} alignItems="flex-start">
                        <Checkbox size="small" checked={selectedIds.includes(document.id)} disabled={document.status !== 'ready' || busy || openingChat || downloading} inputProps={{ 'aria-label': `Select ${document.name}` }} onChange={event => setSelectedIds(current => event.target.checked ? [...current, document.id] : current.filter(id => id !== document.id))} />
                        <DocumentFormatBadge format={document.format} />
                        <Box sx={{ minWidth: 0 }}><Typography variant="body2" title={document.name} sx={{ fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{document.name}</Typography>
                          {document.relative_path && <Typography variant="body2" title={document.relative_path} color="text.secondary" sx={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{document.relative_path}</Typography>}
                        </Box>
                      </Stack>
                    </TableCell>
                    <TableCell sx={{ whiteSpace: 'nowrap' }}>{createdDate(document.created_at)}</TableCell>
                    <TableCell sx={{ whiteSpace: 'nowrap', fontFamily: 'var(--docuvault-mono)' }}>{fileSize(document.size)}</TableCell>
                    <TableCell>
                      {document.status === 'processing' ? (() => {
                        const total = document.total_chunks
                        const completed = document.indexed_chunks
                        const measured = typeof total === 'number' && total > 0 && typeof completed === 'number' && completed >= 0 && completed <= total
                        const percent = measured ? Math.floor(completed / total * 100) : null
                        return <Stack direction="row" spacing={1} alignItems="center">
                          <Box sx={{ position: 'relative', display: 'inline-flex', flexShrink: 0 }}>
                            <CircularProgress size={36} thickness={4} variant={measured ? 'determinate' : 'indeterminate'} value={percent ?? undefined} aria-label={measured ? `Indexing ${percent}%` : 'Document processing'} />
                            {measured && <Box sx={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}><Typography sx={{ fontSize: 9, fontWeight: 700 }}>{percent}%</Typography></Box>}
                          </Box>
                          <Box sx={{ minWidth: 0 }}><Typography variant="body2">{measured ? 'Indexing chunks' : document.processing_stage ? stageLabels[document.processing_stage] : 'Processing'}</Typography>
                            {measured && <Typography variant="caption" color="text.secondary">{completed} of {total} chunks</Typography>}
                          </Box>
                        </Stack>
                      })() : <Chip label={statusLabels[document.status]} size="small" sx={{ maxWidth: '100%', '& .MuiChip-label': { overflow: 'hidden', textOverflow: 'ellipsis' } }}
                        color={document.status === 'ready' ? 'success' : document.status === 'failed' ? 'error' : 'default'} />}
                      {document.error && <Typography variant="body2" color="error" title={document.error} sx={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{document.error}</Typography>}
                    </TableCell>
                    {/* <TableCell><Chip size="small" variant="outlined" label={document.format.toUpperCase()} /></TableCell> */}
                    <TableCell align="center" sx={{ whiteSpace: 'nowrap' }}>
                      <Stack direction="row" spacing={0.5} justifyContent="center">
                        {document.status === 'failed' ? (
                          <Tooltip title="Retry">
                            <span>
                              <IconButton aria-label="Retry" color="primary" disabled={busy} onClick={() => void act(() =>
                                request(`${documentsUrl}/${document.id}/retry`, { method: 'POST' }))}>
                                <DocumentActionIcon name="retry" />
                              </IconButton>
                            </span>
                          </Tooltip>
                        ) : (
                          <Tooltip title="Preview">
                            <span>
                              <IconButton aria-label="Preview" color="primary"
                                disabled={document.status !== 'ready'} onClick={() => setPreview(document)}>
                                <DocumentActionIcon name="preview" />
                              </IconButton>
                            </span>
                          </Tooltip>
                        )}
                        <Tooltip title={document.status === 'ready' ? 'Chat with this document' : 'Chat is available when the document is ready'}>
                          <span><IconButton size="small" aria-label={`Chat with ${document.name}`} color="primary" disabled={document.status !== 'ready' || busy || openingChat || downloading} onClick={() => void openChat([document.id])}><DocumentActionIcon name="chat" /></IconButton></span>
                        </Tooltip>
                        <Tooltip title="Download">
                          <IconButton aria-label="Download" color="primary"
                            href={`${documentsUrl}/${document.id}/download`} download>
                            <DocumentActionIcon name="download" />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Delete">
                          <span>
                            <IconButton aria-label="Delete" color="error" disabled={busy} onClick={() => setRemove(document)}>
                              <DocumentActionIcon name="delete" />
                            </IconButton>
                          </span>
                        </Tooltip>
                      </Stack>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {pageLoading && <LinearProgress aria-label="Loading more documents" />}
            {hasMore && !loadError && <Box ref={sentinel} sx={{ textAlign: 'center', py: 1 }}>
              <Tooltip title="Load more documents"><span><IconButton aria-label="Load more documents" onClick={() => void loadMore()} disabled={pageLoading || busy}><DocumentActionIcon name="more" /></IconButton></span></Tooltip>
            </Box>}
          </TableContainer>
        )}
        {!!documents?.length && <Typography color="text.secondary">Showing {documents.length} of {total} documents</Typography>}
      </Stack>

      <DocumentUploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} onUploadingChange={setBusy} onComplete={summary => {
        setReport(summary)
        setReportDocuments(null)
        showSnackbar({
          severity: summary.failed ? 'warning' : 'success',
          message: `Upload complete. ${summary.accepted.length} accepted, ${summary.skipped} skipped, ${summary.failed} failed.`,
          action: { label: 'Details', onClick: () => setShowImportDetails(true) },
        })
        void refresh()
      }} />

      <Dialog open={showImportDetails} onClose={() => setShowImportDetails(false)} fullWidth maxWidth="sm">
        <DialogTitle>Upload details</DialogTitle>
        <DialogContent dividers>
          <Typography>{importMessage}</Typography>
          {!!imported.length && (
            <Typography variant="body2">
              {readyImports} ready, {imported.length - readyImports - failedImports.length} processing, {failedImports.length} failed processing.
            </Typography>
          )}
          {!!(report?.issues.length || failedImports.length) && (
            <ul>
              {report?.issues.map((item, index) => (
                <li key={index}>{item.path} — {item.message}</li>
              ))}
              {failedImports.map(document => (
                <li key={document.id}>{document.relative_path ?? document.name} — {document.error}</li>
              ))}
            </ul>
          )}
        </DialogContent>
        <DialogActions><Button onClick={() => setShowImportDetails(false)}>Close</Button></DialogActions>
      </Dialog>

      <DocumentPreviewDialog document={preview} onClose={() => setPreview(null)} showOpenButton />

      <Dialog open={remove !== null} onClose={() => setRemove(null)}>
        <DialogTitle>Delete document?</DialogTitle>
        <DialogContent>
          <Typography>The managed copy of {remove?.name} will be deleted.</Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setRemove(null)}>Cancel</Button>
          <Button color="error" onClick={() => {
            if (!remove) return
            const id = remove.id
            setRemove(null)
            void act(async () => { await request(`${documentsUrl}/${id}`, { method: 'DELETE' }); setSelectedIds(current => current.filter(selected => selected !== id)) })
          }}>Delete</Button>
        </DialogActions>
      </Dialog>
      <Dialog open={bulkDeleteOpen} onClose={() => { if (!busy) setBulkDeleteOpen(false) }}>
        <DialogTitle>Delete selected documents?</DialogTitle>
        <DialogContent><Typography>The managed copies of {selectedIds.length} selected document{selectedIds.length === 1 ? '' : 's'} will be deleted. Original files outside DocuVault are not affected.</Typography></DialogContent>
        <DialogActions><Button disabled={busy} onClick={() => setBulkDeleteOpen(false)}>Cancel</Button><Button color="error" disabled={busy} onClick={() => void deleteSelected()}>{busy ? 'Deleting…' : 'Delete documents'}</Button></DialogActions>
      </Dialog>
    </Container>
  )
}
