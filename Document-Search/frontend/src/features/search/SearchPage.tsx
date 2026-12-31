import { apiFetch } from '../../services/apiFetch'
import { Box, Button, Checkbox, Chip, CircularProgress, Collapse, Container, IconButton, ListItemText, ListSubheader, MenuItem, Paper, Stack, Tooltip, Typography } from '@mui/material'
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, DOCUMENT_FORMAT_OPTIONS, request } from '../documents/api'
import { useSnackbar } from '../../components/snackbar/useSnackbar'
import type { PreviewDocument } from '../../components/DocumentPreviewDialog'
import { DocumentFormatBadge } from '../../components/DocumentFormatBadge'
import { useInfiniteScroll } from '../../hooks/useInfiniteScroll'
import { getHistory, type HistoryEntry, type SearchMode } from '../history/api'
import { DocumentActionIcon } from '../documents/DocumentActionIcon'
import { LabeledInput } from '../../components/LabeledInput'
import { SearchResultsSummary } from './SearchResultsSummary'

type Chunk = { chunk_id: string; snippet: string; score: number; page_start: number | null; page_end: number | null }
type Result = { document_id: string; title: string; format: string; score: number; chunks: Chunk[] }
type Response = { results: Result[]; total: number; page: number; page_size: number; took_ms: number; candidate_limit: number; has_next_page?: boolean; candidate_limit_reached?: boolean }

function Highlight({ text, query }: { text: string; query: string }) {
  const terms = query.match(/[\p{L}\p{N}_]+/gu) ?? []
  if (!terms.length) return <>{text}</>
  const pattern = new RegExp(`(${terms.map(term => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'giu')
  const matches = new Set(terms.map(term => term.toLowerCase()))
  return <>{text.split(pattern).map((part, index) => matches.has(part.toLowerCase()) ? <mark key={index}>{part}</mark> : part)}</>
}

function sameValues(left: string[], right: string[]) {
  if (left.length !== right.length) return false
  const sortedLeft = [...left].sort()
  const sortedRight = [...right].sort()
  return sortedLeft.every((value, index) => value === sortedRight[index])
}

type SearchExecution = {
  query: string
  mode: SearchMode
  execution_id: string
  formats?: string[]
  from_date?: string
  to_date?: string
}

function buildSearch(query: string, mode: SearchMode, formats: string[], fromDate: string, toDate: string): SearchExecution {
  return {
    query, mode, execution_id: crypto.randomUUID(),
    ...(formats.length ? { formats } : {}),
    ...(fromDate ? { from_date: fromDate } : {}),
    ...(toDate ? { to_date: toDate } : {}),
  }
}

export function SearchPage({ initialSearch, onPreview, onSearchComplete, preview }: {
  initialSearch: Pick<HistoryEntry, 'query' | 'mode' | 'formats' | 'from_date' | 'to_date'> | null
  onPreview: (document: PreviewDocument, page: number | null) => void
  onSearchComplete: () => void
  preview: ReactNode
}) {
  const [filtersOpen, setFiltersOpen] = useState(true)
  const showSnackbar = useSnackbar()
  const [query, setQuery] = useState(initialSearch?.query ?? '')
  const [selectedFormats, setSelectedFormats] = useState<string[]>(initialSearch?.formats ?? [])
  const [fromDate, setFromDate] = useState(initialSearch?.from_date ?? '')
  const [toDate, setToDate] = useState(initialSearch?.to_date ?? '')
  const [submitted, setSubmitted] = useState<SearchExecution | null>(null)
  const [recent, setRecent] = useState<HistoryEntry[]>([])
  const [latestExecution, setLatestExecution] = useState<string | null>(null)
  const [response, setResponse] = useState<Response | null>(null)
  const [loading, setLoading] = useState(false)
  const [searchError, setSearchError] = useState(false)
  const [hasNextPage, setHasNextPage] = useState(false)
  const requestInFlight = useRef(false)
  const requestNumber = useRef(0)
  const autoTimer = useRef<number | undefined>(undefined)
  const autoSkip = useRef(true)
  const [modelStatus, setModelStatus] = useState<'loading' | 'ready' | 'failed' | 'unknown'>('unknown')
  const [rerankStatus, setRerankStatus] = useState<'disabled' | 'loading' | 'ready' | 'failed'>('disabled')

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    async function checkModel() {
      try {
        const response = await apiFetch('/api/v1/health', { signal: controller.signal })
        const health = await response.json()
        if (controller.signal.aborted) return
        const status = health.embedding_model as 'loading' | 'ready' | 'failed' | undefined
        const reranker = health.rerank_model as 'disabled' | 'loading' | 'ready' | 'failed' | undefined
        setModelStatus(status ?? 'unknown')
        setRerankStatus(reranker ?? 'disabled')
        if (status === 'loading' || reranker === 'loading') timer = window.setTimeout(() => void checkModel(), 2000)
      } catch {
        if (!controller.signal.aborted) setModelStatus('unknown')
      }
    }
    void checkModel()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [])

  const run = useCallback(async (search: SearchExecution, page: number, recordHistory = true) => {
    if (requestInFlight.current) return
    requestInFlight.current = true
    const current = ++requestNumber.current
    setLoading(true)
    setSearchError(false)
    if (page === 1) {
      setSubmitted(search)
      setResponse(null)
    }
    try {
      const result = await request<Response>('/api/v1/search', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...search, page, page_size: 5, record_history: recordHistory }),
      })
      if (requestNumber.current !== current) return
      setSubmitted(search)
      if (page === 1 && recordHistory) { setLatestExecution(search.execution_id); onSearchComplete() }
      setHasNextPage(result.has_next_page ?? (result.results.length > 0 && result.page * result.page_size < result.total))
      setResponse(previous => {
        if (page === 1 || !previous) return result
        const known = new Set(previous.results.map(item => item.document_id))
        return { ...result, results: [...previous.results, ...result.results.filter(item => !known.has(item.document_id))] }
      })
    } catch (failure) {
      if (requestNumber.current !== current) return
      setSearchError(true)
      const message = failure instanceof ApiError && ['model_loading', 'model_failed', 'reranker_loading', 'reranker_failed', 'reranker_unavailable'].includes(failure.code ?? '')
        ? 'Search is temporarily unavailable. Please try again shortly.' : (failure as Error).message
      showSnackbar({ severity: 'error', message })
    } finally {
      if (requestNumber.current === current) { requestInFlight.current = false; setLoading(false) }
    }
  }, [onSearchComplete, showSnackbar])

  useEffect(() => {
    if (initialSearch) {
      void run(buildSearch(
        initialSearch.query,
        initialSearch.mode,
        initialSearch.formats ?? [],
        initialSearch.from_date ?? '',
        initialSearch.to_date ?? '',
      ), 1)
    }
  }, [initialSearch, run])

  const latestFilters = useRef({ query, selectedFormats, fromDate, toDate })
  const lastSelection = useRef({ formats: [] as string[], fromDate: '', toDate: '' })
  useEffect(() => {
    latestFilters.current = { query, selectedFormats, fromDate, toDate }
  }, [query, selectedFormats, fromDate, toDate])

  const startAutoSearch = useCallback((delay: number, selection?: { formats: string[]; fromDate: string; toDate: string }) => {
    window.clearTimeout(autoTimer.current)
    function execute() {
      if (requestInFlight.current) {
        autoTimer.current = window.setTimeout(execute, 200)
        return
      }
      const latest = latestFilters.current
      const trimmed = latest.query.trim()
      if (!trimmed || modelStatus !== 'ready' || rerankStatus === 'loading' || rerankStatus === 'failed') return
      const formats = selection?.formats ?? latest.selectedFormats
      const selectedFromDate = selection?.fromDate ?? latest.fromDate
      const selectedToDate = selection?.toDate ?? latest.toDate
      if (selectedFromDate && selectedToDate && selectedFromDate > selectedToDate) return
      lastSelection.current = { formats, fromDate: selectedFromDate, toDate: selectedToDate }
      void run(buildSearch(trimmed, 'hybrid', formats, selectedFromDate, selectedToDate), 1, false)
    }
    autoTimer.current = window.setTimeout(execute, delay)
  }, [modelStatus, rerankStatus, run])

  function applySelection() {
    const { selectedFormats: formats, fromDate: selectedFromDate, toDate: selectedToDate } = latestFilters.current
    if (sameValues(formats, lastSelection.current.formats) && selectedFromDate === lastSelection.current.fromDate && selectedToDate === lastSelection.current.toDate) return
    startAutoSearch(0)
  }

  useEffect(() => {
    if (autoSkip.current) { autoSkip.current = false; return }
    startAutoSearch(450)
    return () => window.clearTimeout(autoTimer.current)
  }, [query, startAutoSearch])

  useEffect(() => {
    const controller = new AbortController()
    let timer: number
    let attempts = 0
    function loadRecent() {
      attempts++
      void getHistory(new URLSearchParams({ page_size: '5' }), controller.signal)
        .then(result => {
          if (controller.signal.aborted) return
          setRecent(result.items)
          if (latestExecution && !result.items.some(item => item.id === latestExecution) && attempts < 3) {
            timer = window.setTimeout(loadRecent, 500)
          }
        })
        .catch(() => { /* History is optional; a search can still succeed. */ })
    }
    timer = window.setTimeout(loadRecent, latestExecution ? 300 : 0)
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [latestExecution])

  useEffect(() => () => {
    requestNumber.current++
    window.clearTimeout(autoTimer.current)
  }, [])
  const hasMore = !!response && hasNextPage
  const sentinel = useInfiniteScroll(hasMore && !loading && !searchError, () => {
    if (submitted && response) void run(submitted, response.page + 1)
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    window.clearTimeout(autoTimer.current)
    if (fromDate && toDate && fromDate > toDate) {
      showSnackbar({ severity: 'error', message: 'From Date must not be later than To Date.' })
      return
    }
    if (query.trim() && !loading) void run(buildSearch(query.trim(), 'hybrid', selectedFormats, fromDate, toDate), 1)
  }

  function clearFilters() {
    setSelectedFormats([])
    setFromDate('')
    setToDate('')
    startAutoSearch(0, { formats: [], fromDate: '', toDate: '' })
  }

  const dateRangeInvalid = Boolean(fromDate && toDate && fromDate > toDate)
  const filtersActive = selectedFormats.length > 0 || Boolean(fromDate || toDate)

  return <Container className="search-page" component="section" maxWidth={false} disableGutters>
    <Stack spacing={2}>
      <Box className="page-heading"><Typography component="h1" variant="h4">Search documents</Typography>
        <Typography color="text.secondary" sx={{ mt: 0.5 }}>Find relevant passages across your document library.</Typography></Box>
      <Paper className="workspace-card search-form" component="form" variant="outlined" onSubmit={submit} sx={{ p: { xs: 1.5, sm: 2 } }}>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} alignItems={{ xs: 'stretch', sm: 'flex-end' }}>
          <LabeledInput fullWidth label="Search query" placeholder="Enter a question or keywords" value={query} inputProps={{ maxLength: 1000 }}
            onChange={event => setQuery(event.target.value)} />
          <Button type="submit" variant="contained" startIcon={<DocumentActionIcon name="search" />} disabled={loading || !query.trim() || modelStatus === 'loading' || modelStatus === 'failed' || rerankStatus === 'loading' || rerankStatus === 'failed'}>Search</Button>
        </Stack>
        <Button size="small" onClick={() => setFiltersOpen(open => !open)} aria-expanded={filtersOpen} aria-controls="search-filters" sx={{ mt: 1 }}>
          {filtersOpen ? 'Hide filters' : 'Show filters'}
        </Button>
        <Collapse in={filtersOpen}>
        <Box id="search-filters">
        <Box sx={{ display: 'grid', gap: 1.5, alignItems: 'end', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))' }}>
          <LabeledInput fullWidth select label="Formats" value={selectedFormats}
            SelectProps={{
              multiple: true,
              displayEmpty: true,
              onClose: applySelection,
              MenuProps: { PaperProps: { sx: { maxHeight: 360 } } },
              renderValue: (selected: unknown) => {
                const values = selected as string[]
                return values.length ? `${values.length} format${values.length === 1 ? '' : 's'} selected` : 'All formats'
              },
            }}
            onChange={event => {
              const value = event.target.value as string | string[]
              const next = Array.isArray(value) ? value : [value]
              latestFilters.current = { ...latestFilters.current, selectedFormats: next }
              setSelectedFormats(next)
            }}>
            <ListSubheader sx={{ lineHeight: 'normal', py: 0.5 }}>
              <Stack direction="row" justifyContent="space-between" spacing={1}>
                <Button size="small" onMouseDown={event => event.preventDefault()} onClick={event => { event.stopPropagation(); latestFilters.current = { ...latestFilters.current, selectedFormats: [...DOCUMENT_FORMAT_OPTIONS] }; setSelectedFormats([...DOCUMENT_FORMAT_OPTIONS]) }}>Select all</Button>
                <Button size="small" onMouseDown={event => event.preventDefault()} onClick={event => { event.stopPropagation(); latestFilters.current = { ...latestFilters.current, selectedFormats: [] }; setSelectedFormats([]) }}>Clear all</Button>
              </Stack>
            </ListSubheader>
            {DOCUMENT_FORMAT_OPTIONS.map(format => <MenuItem key={format} value={format} dense>
              <Checkbox size="small" checked={selectedFormats.includes(format)} tabIndex={-1} />
              <ListItemText primary={format.toUpperCase()} />
            </MenuItem>)}
          </LabeledInput>
          <LabeledInput fullWidth label="From Date" type="date" value={fromDate} inputProps={{ max: toDate || undefined }} onChange={event => {
            const value = event.target.value
            setFromDate(value)
            startAutoSearch(450, { formats: latestFilters.current.selectedFormats, fromDate: value, toDate: latestFilters.current.toDate })
          }} />
          <LabeledInput fullWidth label="To Date" type="date" value={toDate} inputProps={{ min: fromDate || undefined }} error={dateRangeInvalid} helperText={dateRangeInvalid ? 'To Date must be on or after From Date.' : undefined} onChange={event => {
            const value = event.target.value
            setToDate(value)
            startAutoSearch(450, { formats: latestFilters.current.selectedFormats, fromDate: latestFilters.current.fromDate, toDate: value })
          }} />
          <Tooltip title="Clear filters"><Box component="span" sx={{ justifySelf: 'end', gridColumn: { sm: '-2 / -1' } }}><IconButton aria-label="Clear search filters" onClick={clearFilters} disabled={!filtersActive}><DocumentActionIcon name="clear" /></IconButton></Box></Tooltip>
        </Box>
        </Box>
        </Collapse>
      </Paper>
      {!!recent.length && <Paper className="workspace-card recent-searches" variant="outlined" sx={{ p: { xs: 1.5, sm: 2 } }}>
        <Typography variant="subtitle1">Recent searches</Typography>
        <Stack direction="row" flexWrap="wrap" useFlexGap gap={1} sx={{ mt: 1 }}>
          {recent.map(item => <Tooltip key={item.id} title={`${item.mode} · ${item.result_count} ranked documents${item.formats?.length ? ` · ${item.formats.map(format => format.toUpperCase()).join(', ')}` : ''}${item.from_date || item.to_date ? ` · ${item.from_date || 'Any'} to ${item.to_date || 'Any'}` : ''}${item.filter_metadata_known ? '' : ' · Original filters were not saved'}`}>
            <Chip label={item.query} variant="outlined" clickable onClick={() => {
              const formats = item.formats ?? []
              const start = item.from_date ?? ''
              const end = item.to_date ?? ''
              if (!item.filter_metadata_known) {
                showSnackbar({ severity: 'info', message: 'This older search did not save its original filter selections.' })
              }
              if (query !== item.query) autoSkip.current = true
              latestFilters.current = { query: item.query, selectedFormats: formats, fromDate: start, toDate: end }
              setQuery(item.query)
              setSelectedFormats(formats)
              setFromDate(start)
              setToDate(end)
              void run(buildSearch(item.query, item.mode, formats, start, end), 1)
            }} />
          </Tooltip>)}
        </Stack>
      </Paper>}
      {(modelStatus === 'loading' || rerankStatus === 'loading') && modelStatus !== 'failed' && rerankStatus !== 'failed' && <Stack direction="row" spacing={1} alignItems="center" justifyContent="center" role="status"><CircularProgress size={18} /><Typography color="text.secondary">Search is getting ready. Please wait.</Typography></Stack>}
      {(modelStatus === 'failed' || rerankStatus === 'failed') && <Typography color="error">Search is temporarily unavailable. Please try again later.</Typography>}
      {loading && (response
        ? <Stack direction="row" spacing={1.25} alignItems="center" justifyContent="center" role="status" sx={{ py: 1 }}><CircularProgress size={18} /><Typography color="text.secondary">Updating results…</Typography></Stack>
        : <Paper className="workspace-card" variant="outlined" role="status" sx={{ minHeight: 220, display: 'grid', placeItems: 'center', p: 3 }}>
          <Stack alignItems="center" spacing={1.5} textAlign="center">
            <Box sx={{ display: 'grid', placeItems: 'center', width: 64, height: 64, borderRadius: '50%', bgcolor: 'action.hover' }}><CircularProgress size={30} thickness={3.5} /></Box>
            <Box><Typography variant="subtitle1">Searching your documents</Typography><Typography variant="body2" color="text.secondary">Finding relevant passages…</Typography></Box>
          </Stack>
        </Paper>)}
      {response && <SearchResultsSummary total={response.total} shown={response.results.length} tookMs={response.took_ms} candidateLimitReached={response.candidate_limit_reached} />}
      {response?.total === 0 && !loading && <Paper className="workspace-card" variant="outlined" sx={{ p: { xs: 2, sm: 3 }, textAlign: 'center' }}><Typography variant="h6" gutterBottom>No matching passages in these results</Typography><Typography color="text.secondary">Try a different question or different words.</Typography></Paper>}
      {searchError && submitted && <Box><Tooltip title="Retry search"><IconButton aria-label="Retry search" onClick={() => void run(submitted, response ? response.page + 1 : 1)}><DocumentActionIcon name="retry" /></IconButton></Tooltip></Box>}
      <Box sx={{ display: 'grid', gridTemplateColumns: preview ? { xs: 'minmax(0, 1fr)', md: 'minmax(0, 2fr) minmax(0, 3fr)' } : 'minmax(0, 1fr)', gap: 2, alignItems: 'start' }}>
      {!!response?.results.length && <Box role="region" aria-label="Search results" tabIndex={0}
        sx={{ minHeight: 240, maxHeight: preview ? { xs: '55dvh', md: 'calc(75dvh + 96px)' } : 'clamp(240px, 55dvh, 700px)', overflowY: 'auto', pr: 1, scrollPaddingTop: 1 }}>
        <Stack spacing={2}>
      {response?.results.map(result => <Paper key={result.document_id} className="workspace-card search-result" variant="outlined" sx={{ p: { xs: 1.5, sm: 2 } }}>
        <Stack direction="row" spacing={1.5} alignItems="flex-start">
            <DocumentFormatBadge format={result.format} />
          <Stack spacing={1} sx={{ flex: 1, minWidth: 0 }}>
          <Stack direction="row" spacing={1} alignItems="center" useFlexGap sx={{ minWidth: 0 }}>
            <Typography variant="h6" title={result.title} noWrap sx={{ minWidth: 0 }}>{result.title}</Typography>
            {/* <Chip size="small" variant="outlined" label={result.format.toUpperCase()} /> */}
            <Box sx={{ flex: 1 }} />
            <Tooltip title="Download"><IconButton aria-label={`Download ${result.title}`} href={`/api/v1/documents/${result.document_id}/download`} download><DocumentActionIcon name="download" /></IconButton></Tooltip>
          </Stack>
          {result.chunks.map(chunk => <Box className="search-excerpt" key={chunk.chunk_id} sx={{ bgcolor: 'action.hover', borderRadius: 1, p: 2 }}>
            {chunk.page_start !== null && <Typography variant="body2" color="text.secondary">
              {chunk.page_end !== null && chunk.page_end !== chunk.page_start ? `Pages ${chunk.page_start}–${chunk.page_end}` : `Page ${chunk.page_start}`}
            </Typography>}
            <Typography sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}><Highlight text={chunk.snippet} query={submitted?.query ?? ''} /></Typography>
            <Button size="small" startIcon={<DocumentActionIcon name="preview" />} onClick={event => {
              const card = event.currentTarget.closest('.search-result')
              const region = event.currentTarget.closest('[aria-label="Search results"]')
              if (card && region) region.scrollTop += card.getBoundingClientRect().top - region.getBoundingClientRect().top
              onPreview({ id: result.document_id, name: result.title, format: result.format }, chunk.page_start)
            }}>View</Button>
          </Box>)}
          </Stack>
        </Stack>
      </Paper>)}
      {hasMore && !searchError && <Box ref={sentinel} sx={{ textAlign: 'center' }}>
        <Tooltip title="Load more results"><span><IconButton aria-label="Load more results" disabled={loading} onClick={() => { if (submitted && response) void run(submitted, response.page + 1) }}><DocumentActionIcon name="more" /></IconButton></span></Tooltip>
      </Box>}
        </Stack>
      </Box>}
      {preview}
      </Box>
    </Stack>
  </Container>
}
