import { Box, Button, Chip, CircularProgress, Collapse, Dialog, DialogActions, DialogContent, DialogTitle, LinearProgress, MenuItem, Pagination, Paper, Stack, Typography } from '@mui/material'
import { IconButton, Tooltip } from '@mui/material'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { createPortal } from 'react-dom'
import { request } from '../documents/api'
import { useSnackbar } from '../../components/snackbar/useSnackbar'
import { getHistory, historyUrl, type HistoryEntry, type HistoryPage } from './api'
import { DocumentActionIcon } from '../documents/DocumentActionIcon'
import { LabeledInput } from '../../components/LabeledInput'

type Filters = { query: string; mode: string; start_date: string; end_date: string; sort: string }
const initialFilters: Filters = { query: '', mode: '', start_date: '', end_date: '', sort: 'newest' }

function SearchHistoryRow({ item, onRun, onDelete }: {
  item: HistoryEntry
  onRun: (item: HistoryEntry) => void
  onDelete: (item: HistoryEntry) => void
}) {
  const [expanded, setExpanded] = useState(false)
  const formats = item.formats ?? []
  const hasFilters = formats.length > 0 || item.from_date || item.to_date
  const formatsSummary = formats.length > 3
    ? `${formats.slice(0, 3).map(format => format.toUpperCase()).join(', ')} +${formats.length - 3}`
    : formats.map(format => format.toUpperCase()).join(', ')

  return <Paper className="workspace-card history-row" variant="outlined" sx={{ p: { xs: 1.5, sm: 2 } }}>
    <Box className="history-row-icon" aria-hidden="true"><DocumentActionIcon name="search" /></Box>
    <Box className="history-row-content">
      <Typography variant="h6" title={item.query} noWrap>{item.query}</Typography>
      <Stack direction="row" alignItems="center" flexWrap="wrap" useFlexGap gap={0.75} sx={{ mt: 0.75 }}>
        <Chip size="small" color={item.result_count ? 'success' : 'default'} label={item.result_count ? 'Results found' : 'No results'} />
        <Typography variant="body2" color="text.secondary">
          {item.result_count} ranked documents · {Math.round(item.took_ms)} ms · <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
        </Typography>
        {(!item.filter_metadata_known || (item.occurrence_count ?? 1) > 1) && <Tooltip title={item.filter_metadata_known ? 'Earlier equivalent saved entries are grouped under this latest search.' : 'Older entries are grouped because their original filters were not stored.'}>
          <Chip size="small" variant="outlined" label={item.occurrence_count ? `${item.occurrence_count} saved occurrences` : 'Legacy grouped'} />
        </Tooltip>}
      </Stack>
      {hasFilters && <Stack direction="row" alignItems="center" flexWrap="wrap" useFlexGap gap={0.75} sx={{ mt: 0.75 }}>
        {formats.length > 0 && <Tooltip title={formats.map(format => format.toUpperCase()).join(', ')}>
          <Chip size="small" variant="outlined" label={`Formats: ${formatsSummary}`} />
        </Tooltip>}
        {(item.from_date || item.to_date) && <Chip size="small" variant="outlined" label={`Created: ${item.from_date ?? 'Any'} – ${item.to_date ?? 'Any'}`} />}
        {formats.length > 3 && <Button size="small" onClick={() => setExpanded(value => !value)} aria-expanded={expanded}>
          {expanded ? 'Hide formats' : 'Show all formats'}
        </Button>}
      </Stack>}
      {formats.length > 3 && <Collapse in={expanded}>
        <Stack direction="row" flexWrap="wrap" useFlexGap gap={0.5} sx={{ mt: 0.75 }} aria-label="All document format filters">
          {formats.map(format => <Chip key={format} size="small" label={format.toUpperCase()} />)}
        </Stack>
      </Collapse>}
    </Box>
    <Stack className="history-row-actions" direction="row" spacing={0.5}>
      <Tooltip title="Run search"><IconButton aria-label="Run search" color="primary" onClick={() => onRun(item)}><DocumentActionIcon name="run" /></IconButton></Tooltip>
      <Tooltip title="Delete"><IconButton aria-label="Delete search" color="error" onClick={() => onDelete(item)}><DocumentActionIcon name="delete" /></IconButton></Tooltip>
    </Stack>
  </Paper>
}

export function SearchHistory({ onRun, controlsTarget, refreshKey }: { onRun: (item: HistoryEntry) => void; controlsTarget: HTMLElement | null; refreshKey: number }) {
  const showSnackbar = useSnackbar()
  const [filters, setFilters] = useState<Filters>(initialFilters)
  const [filtersOpen, setFiltersOpen] = useState(true)
  const [appliedFilters, setAppliedFilters] = useState<Filters>(initialFilters)
  const searchTimer = useRef<number | undefined>(undefined)
  const [page, setPage] = useState(1)
  const [data, setData] = useState<HistoryPage | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [version, setVersion] = useState(0)
  const [remove, setRemove] = useState<HistoryEntry | 'all' | null>(null)
  const [busy, setBusy] = useState(false)

  const reload = useCallback(() => setVersion(value => value + 1), [])
  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams({ page: String(page), page_size: '10', sort: appliedFilters.sort })
    for (const key of ['query', 'mode', 'start_date', 'end_date'] as const) if (appliedFilters[key]) params.set(key, appliedFilters[key])
    async function load() {
      setLoading(true); setError(false)
      try {
        const result = await getHistory(params, controller.signal)
        if (!controller.signal.aborted) setData(result)
      } catch (failure) {
        if (!controller.signal.aborted) { setError(true); showSnackbar({ severity: 'error', message: (failure as Error).message }) }
      } finally { if (!controller.signal.aborted) setLoading(false) }
    }
    void load()
    return () => controller.abort()
  }, [appliedFilters, page, version, refreshKey, showSnackbar])

  useEffect(() => {
    window.clearTimeout(searchTimer.current)
    const query = filters.query.trim()
    if (query === appliedFilters.query) return
    searchTimer.current = window.setTimeout(() => {
      setPage(1)
      setAppliedFilters(previous => previous.query === query ? previous : { ...previous, query })
    }, 300)
    return () => window.clearTimeout(searchTimer.current)
  }, [filters.query, appliedFilters.query])

  function invalidRange(next: Filters) {
    return !!next.start_date && !!next.end_date && next.start_date > next.end_date
  }

  function applyFilters(next: Filters) {
    window.clearTimeout(searchTimer.current)
    setPage(1)
    setAppliedFilters({ ...next, query: next.query.trim() })
  }

  function setFilterValues(values: Partial<Filters>) {
    window.clearTimeout(searchTimer.current)
    const next = { ...filters, ...values }
    setFilters(next)
    if (invalidRange(next)) {
      showSnackbar({ severity: 'error', message: 'Start date must not be after end date.' })
      return
    }
    applyFilters(next)
  }

  function flushFilters(event: FormEvent) {
    event.preventDefault()
    if (invalidRange(filters)) {
      showSnackbar({ severity: 'error', message: 'Start date must not be after end date.' }); return
    }
    applyFilters(filters)
  }
  function runEntry(item: HistoryEntry) {
    if (!item.filter_metadata_known) {
      showSnackbar({ severity: 'info', message: 'This older search did not save its original filter selections.' })
    }
    onRun(item)
  }
  async function confirmDelete() {
    if (!remove) return
    setBusy(true)
    try {
      await request(remove === 'all' ? historyUrl : `${historyUrl}/${remove.id}`, { method: 'DELETE' })
      showSnackbar({ severity: 'success', message: remove === 'all' ? 'Search history cleared.' : 'Search removed from history.' })
      setRemove(null); setPage(1); reload()
    } catch (failure) { showSnackbar({ severity: 'error', message: (failure as Error).message }) }
    finally { setBusy(false) }
  }
  const removeDescription = remove === 'all'
    ? 'All saved searches will be removed.'
    : remove && !remove.filter_metadata_known
      ? 'This legacy entry is grouped with older searches that share its query and mode. Deleting it removes the group; original filters were not stored.'
    : remove && (remove.occurrence_count ?? 1) > 1
      ? `This search and its ${(remove.occurrence_count ?? 1) - 1} older grouped entries will be removed. Their original filters were not stored.`
      : 'This saved search will be removed from history.'
  return <>
    <Stack spacing={2}>
      <Stack className="history-heading" direction="row" justifyContent="space-between" alignItems="center" spacing={2}>
        <Stack direction="row" spacing={1} alignItems="center"><Typography component="h2" variant="h6">Search history</Typography>{data && <Chip size="small" variant="outlined" label={`${data.total} searches`} />}</Stack>
        <Tooltip title="Clear history"><span><IconButton aria-label="Clear history" color="error" disabled={busy || (data?.total === 0 && !appliedFilters.query && !appliedFilters.mode && !appliedFilters.start_date && !appliedFilters.end_date)} onClick={() => setRemove('all')}><DocumentActionIcon name="clear" /></IconButton></span></Tooltip>
      </Stack>
      {controlsTarget && createPortal(<Paper className="workspace-card history-filters" component="form" variant="outlined" onSubmit={flushFilters} sx={{ p: { xs: 1.5, sm: 2 } }}>
        <Stack direction="row" alignItems="center" justifyContent="space-between" spacing={1}>
          <Typography variant="subtitle1">Filter search history</Typography>
          <Button size="small" onClick={() => setFiltersOpen(open => !open)} aria-expanded={filtersOpen} aria-controls="history-filters">{filtersOpen ? 'Hide filters' : 'Show filters'}</Button>
        </Stack>
        <Collapse in={filtersOpen}>
        <Box id="history-filters" sx={{ pt: 2 }}>
        <Box sx={{ display: 'grid', gap: 1.5, alignItems: 'end', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))' }}>
          <LabeledInput fullWidth label="Filter queries" placeholder="Search previous queries" value={filters.query}
            onChange={event => setFilters({ ...filters, query: event.target.value })} />
          <LabeledInput fullWidth select label="Search type" value={filters.mode}
            onChange={event => setFilterValues({ mode: event.target.value })}>
            <MenuItem value="">All types</MenuItem><MenuItem value="keyword">Keyword</MenuItem><MenuItem value="semantic">Semantic</MenuItem><MenuItem value="hybrid">Hybrid</MenuItem>
          </LabeledInput>
          <LabeledInput fullWidth label="From date (UTC)" type="date" value={filters.start_date}
            onChange={event => setFilterValues({ start_date: event.target.value })} />
          <LabeledInput fullWidth label="To date (UTC)" type="date" value={filters.end_date}
            onChange={event => setFilterValues({ end_date: event.target.value })} />
          <LabeledInput fullWidth select label="Sort" value={filters.sort}
            onChange={event => setFilterValues({ sort: event.target.value })}><MenuItem value="newest">Newest</MenuItem><MenuItem value="oldest">Oldest</MenuItem></LabeledInput>
        </Box>
        </Box>
        </Collapse>
      </Paper>, controlsTarget)}
      {loading && !data && <Stack direction="row" spacing={1} alignItems="center" role="status"><CircularProgress size={20} /><Typography>Loading search history…</Typography></Stack>}
      {loading && data && <LinearProgress aria-label="Updating search history" />}
      {error && <Box><Tooltip title="Retry loading history"><IconButton aria-label="Retry loading history" onClick={reload}><DocumentActionIcon name="retry" /></IconButton></Tooltip></Box>}
      {!error && data?.total === 0 && <Paper className="workspace-card" variant="outlined" sx={{ p: { xs: 2, sm: 3 }, textAlign: 'center' }}><Typography variant="h6">No search history found</Typography><Typography color="text.secondary">Search your documents or adjust the filters.</Typography></Paper>}
      {!error && data?.items.map(item => <SearchHistoryRow key={item.id} item={item} onRun={runEntry} onDelete={setRemove} />)}
      {!error && data && data.total > data.page_size && <Box sx={{ display: 'flex', justifyContent: 'center' }}><Pagination count={Math.ceil(data.total / data.page_size)} page={page} onChange={(_, value) => setPage(value)} /></Box>}
    </Stack>
    <Dialog open={remove !== null} onClose={() => { if (!busy) setRemove(null) }}><DialogTitle>{remove === 'all' ? 'Clear search history?' : 'Delete this search?'}</DialogTitle><DialogContent><Typography>{removeDescription}</Typography></DialogContent><DialogActions><Button disabled={busy} onClick={() => setRemove(null)}>Cancel</Button><Button disabled={busy} color="error" onClick={() => void confirmDelete()}>{remove === 'all' ? 'Clear history' : 'Delete'}</Button></DialogActions></Dialog>
  </>
}


