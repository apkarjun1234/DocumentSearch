import { useCallback, useEffect, useState } from 'react'
import { Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Pagination, Paper, Skeleton, Stack, SvgIcon, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Tooltip, Typography } from '@mui/material'
import { apiFetch } from '../../services/apiFetch'
import { LabeledInput } from '../../components/LabeledInput'
import { DocumentActionIcon } from '../documents/DocumentActionIcon'

type AuditEvent = { id: string; category: string; action: string; description: string; status: string; document_id: string | null; document_name: string | null; search_query: string | null; details: Record<string, unknown>; created_at: string }
type Summary = { total: number; uploads: number; searches: number; downloads: number; previews: number; failed: number }
type Filters = { from_date: string; to_date: string; category: string; action: string; status: string; query: string }
const emptyFilters: Filters = { from_date: '', to_date: '', category: '', action: '', status: '', query: '' }
const actions = ['upload', 'import', 'import_summary', 'delete', 'preview', 'download', 'processing', 'search', 'conversation_created', 'conversation_deleted', 'message_submitted', 'response_generated', 'response_failed', 'response_cancelled', 'request_failed']
const label = (value: string) => value.replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase())
const statusLabel = (event: AuditEvent) => event.action === 'response_cancelled' ? 'Cancelled' : label(event.status)
function readableDetails(details: Record<string, unknown>): Array<[string, string]> {
  const fields: Array<[string, string]> = []
  const labels: Record<string, string> = { mode: 'Search mode', result_count: 'Results found', duration_ms: 'Search duration', formats: 'Formats', from_date: 'From date', to_date: 'To date', format: 'File format', reason: 'Reason', result: 'Processing result', message: 'Details', accepted: 'Files accepted', skipped: 'Files skipped', failed: 'Files failed', http_status: 'Response status' }
  for (const [key, title] of Object.entries(labels)) {
    const value = details[key]
    if (value === null || value === undefined || value === '' || (Array.isArray(value) && !value.length)) continue
    if (Array.isArray(value) && !value.every(item => typeof item === 'string')) continue
    if (!Array.isArray(value) && typeof value !== 'string' && typeof value !== 'number') continue
    const text = Array.isArray(value) ? value.join(', ') : String(value)
    fields.push([title, key === 'duration_ms' ? `${text} ms` : text])
  }
  const sources = details.source_documents
  if (Array.isArray(sources)) {
    const names = sources.flatMap(item => item && typeof item === 'object' && typeof item.name === 'string' ? [item.name] : [])
    if (names.length) fields.push(['Source documents', names.join(', ')])
  }
  return fields
}
function ActivityIcon({ category }: { category: string }) {
  const path = category === 'search' ? 'M15.5 14h-.79l-.28-.27A6.5 6.5 0 1 0 14 15.5l5 5 1.5-1.5-5-5zM4 9.5a5.5 5.5 0 1 1 11 0 5.5 5.5 0 0 1-11 0z' : category === 'chat' ? 'M4 4h16v12H8l-4 4V4z' : 'M6 2h8l4 4v16H6V2zm7 1.5V7h3.5L13 3.5zM8 11v2h8v-2H8zm0 4v2h8v-2H8z'
  return <SvgIcon aria-hidden="true" sx={{ fontSize: 17, color: 'primary.main', flexShrink: 0 }}><path d={path} /></SvgIcon>
}
function params(filters: Filters) {
  const values = new URLSearchParams()
  Object.entries(filters).forEach(([key, value]) => { if (value) values.set(key, value) })
  return values
}
function dateValue(value: string) {
  const normalized = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : `${value}Z`
  return new Date(normalized)
}
function relative(value: string) {
  const minutes = Math.floor((Date.now() - dateValue(value).getTime()) / 60000)
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes} min ago`
  if (minutes < 1440) return `${Math.floor(minutes / 60)} hr ago`
  return `${Math.floor(minutes / 1440)} days ago`
}

export function AuditPage() {
  const [draft, setDraft] = useState<Filters>(emptyFilters)
  const [filters, setFilters] = useState<Filters>(emptyFilters)
  const [page, setPage] = useState(1)
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [summary, setSummary] = useState<Summary | null>(null)
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [failure, setFailure] = useState('')
  const [loadFailed, setLoadFailed] = useState(false)
  const [selected, setSelected] = useState<AuditEvent | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [exporting, setExporting] = useState(false)
  const dateRangeInvalid = Boolean(draft.from_date && draft.to_date && draft.from_date > draft.to_date)
  const filtersActive = Object.values(draft).some(Boolean) || Object.values(filters).some(Boolean)
  const load = useCallback(async (signal: AbortSignal) => {
    setLoading(true); setFailure(''); setLoadFailed(false)
    try {
      const query = params(filters); query.set('page', String(page)); query.set('page_size', '25')
      const summaryQuery = new URLSearchParams()
      if (filters.from_date) summaryQuery.set('from_date', filters.from_date)
      if (filters.to_date) summaryQuery.set('to_date', filters.to_date)
      const [list, totals] = await Promise.all([apiFetch(`/api/v1/audit-logs?${query}`, { signal }), apiFetch(`/api/v1/audit-logs/summary?${summaryQuery}`, { signal })])
      if (!list.ok || !totals.ok) throw new Error('Unable to load audit activity. Check that the database migration has been applied.')
      const data: { items: AuditEvent[]; total: number } = await list.json()
      setEvents(data.items); setTotal(data.total); setSummary(await totals.json() as Summary)
    } catch (error) { if (!signal.aborted) { setLoadFailed(true); setFailure(error instanceof Error ? error.message : 'Unable to load activity.') } }
    finally { if (!signal.aborted) setLoading(false) }
  }, [filters, page])
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort() }, [load, refresh])
  function apply() { if (!dateRangeInvalid) { setPage(1); setFilters({ ...draft }) } }
  function clear() { setDraft(emptyFilters); setFilters(emptyFilters); setPage(1) }
  async function exportCsv() {
    setExporting(true); setFailure('')
    try {
      const response = await apiFetch(`/api/v1/audit-logs/export.csv?${params(filters)}`)
      if (!response.ok) throw new Error('Unable to export activity.')
      const url = URL.createObjectURL(await response.blob()); const link = document.createElement('a')
      link.href = url; link.download = 'docuvault-audit-activity.csv'; link.click(); URL.revokeObjectURL(url)
    } catch (error) { setFailure(error instanceof Error ? error.message : 'Unable to export activity.') }
    finally { setExporting(false) }
  }
  const stats = [ ['Total activities', summary?.total], ['Uploads', summary?.uploads], ['Searches', summary?.searches], ['Downloads', summary?.downloads], ['Previews', summary?.previews], ['Failed activities', summary?.failed] ] as const
  return <Box sx={{ p: { xs: 2, md: 4 }, maxWidth: 1500, mx: 'auto' }}>
    <Stack direction={{ xs: 'column', sm: 'row' }} justifyContent="space-between" spacing={2} sx={{ mb: 3 }}>
      <Box><Typography variant="h4" fontWeight={700}>Audit Activity</Typography><Typography color="text.secondary" sx={{ mt: 0.5 }}>Track and monitor all activities performed within DocuVault.</Typography></Box>
      <Stack direction="row" spacing={1} alignItems="flex-start"><Button variant="outlined" startIcon={<DocumentActionIcon name="retry" />} disabled={loading} onClick={() => setRefresh(x => x + 1)}>Refresh</Button><Button variant="contained" startIcon={exporting ? <CircularProgress size={16} color="inherit" /> : <DocumentActionIcon name="download" />} disabled={exporting} onClick={() => void exportCsv()}>{exporting ? 'Exporting…' : 'Export CSV'}</Button></Stack>
    </Stack>
    {failure && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setFailure('')}>{failure}</Alert>}
    <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>Activity totals reflect the applied date range.</Typography>
    <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'repeat(2, 1fr)', md: 'repeat(6, 1fr)' }, gap: 1.5, mb: 3 }}>
      {stats.map(([title, count]) => <Paper key={title} variant="outlined" sx={{ p: 2, minWidth: 0 }}><Typography variant="caption" color="text.secondary">{title}</Typography>{loading && !summary ? <Skeleton width={45} /> : <Typography variant="h5" fontWeight={700}>{count ?? 0}</Typography>}</Paper>)}
    </Box>
    <Paper className="workspace-card" variant="outlined" sx={{ p: { xs: 1.5, sm: 2 }, mb: 2 }} component="form" aria-label="Filter audit activity" onSubmit={event => { event.preventDefault(); apply() }}>
      <Box sx={{ display: 'grid', gap: 1.5, alignItems: 'end', gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(auto-fit, minmax(170px, 1fr))' } }}>
        <LabeledInput fullWidth label="Search activity" placeholder="Search description, document or query" value={draft.query} onChange={e => setDraft({ ...draft, query: e.target.value })} />
        <LabeledInput fullWidth select label="Category" value={draft.category} SelectProps={{ displayEmpty: true }} onChange={e => setDraft({ ...draft, category: e.target.value })}><MenuItem value="">All categories</MenuItem>{['document', 'search', 'chat'].map(v => <MenuItem value={v} key={v}>{label(v)}</MenuItem>)}</LabeledInput>
        <LabeledInput fullWidth select label="Action" value={draft.action} SelectProps={{ displayEmpty: true }} onChange={e => setDraft({ ...draft, action: e.target.value })}><MenuItem value="">All actions</MenuItem>{actions.map(v => <MenuItem value={v} key={v}>{label(v)}</MenuItem>)}</LabeledInput>
        <LabeledInput fullWidth select label="Status" value={draft.status} SelectProps={{ displayEmpty: true }} onChange={e => setDraft({ ...draft, status: e.target.value })}><MenuItem value="">All statuses</MenuItem><MenuItem value="success">Success</MenuItem><MenuItem value="failed">Failed</MenuItem><MenuItem value="skipped">Skipped</MenuItem></LabeledInput>
        <LabeledInput fullWidth type="date" label="From Date (UTC)" value={draft.from_date} inputProps={{ max: draft.to_date || undefined }} onChange={e => setDraft({ ...draft, from_date: e.target.value })} />
        <LabeledInput fullWidth type="date" label="To Date (UTC)" value={draft.to_date} inputProps={{ min: draft.from_date || undefined }} error={dateRangeInvalid} helperText={dateRangeInvalid ? 'To Date must be on or after From Date.' : undefined} onChange={e => setDraft({ ...draft, to_date: e.target.value })} />
        <Stack direction="row" spacing={0.5} alignItems="center" sx={{ justifySelf: { sm: 'end' } }}><Button type="submit" variant="contained" disabled={dateRangeInvalid}>Apply filters</Button><Tooltip title="Clear filters"><span><IconButton aria-label="Clear audit filters" onClick={clear} disabled={!filtersActive}><DocumentActionIcon name="clear" /></IconButton></span></Tooltip></Stack>
      </Box>
      <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1 }}>Apply filters to update the activity list and CSV export. Dates use UTC.</Typography>
    </Paper>
    <TableContainer component={Paper} variant="outlined" tabIndex={0} aria-label="Audit activity table, scroll to view more rows" sx={{ maxHeight: { xs: 440, md: 'min(60vh, 640px)' }, overflow: 'auto' }}><Table stickyHeader size="small" sx={{ width: '100%', minWidth: { xs: 800, lg: 0 }, tableLayout: 'fixed', '& .MuiTableCell-root': { px: 1.25 } }}>
      <colgroup><col style={{ width: '17%' }} /><col style={{ width: '23%' }} /><col style={{ width: '18%' }} /><col style={{ width: '9%' }} /><col style={{ width: '9%' }} /><col style={{ width: '19%' }} /><col style={{ width: '5%' }} /></colgroup>
      <TableHead><TableRow>{['Activity', 'Description', 'Document', 'Category', 'Status', 'Date & time', ''].map((heading, i) => <TableCell key={i}>{heading}</TableCell>)}</TableRow></TableHead>
      <TableBody>{loading ? Array.from({ length: 5 }, (_, i) => <TableRow key={i}><TableCell colSpan={7}><Skeleton height={35} /></TableCell></TableRow>) : loadFailed ? <TableRow><TableCell colSpan={7} align="center" sx={{ py: 6 }}><Typography color="text.secondary" sx={{ mb: 1 }}>Unable to load activity.</Typography><Button onClick={() => setRefresh(x => x + 1)}>Try again</Button></TableCell></TableRow> : events.length === 0 ? <TableRow><TableCell colSpan={7} align="center" sx={{ py: 6, color: 'text.secondary' }}>No activity found. Try adjusting the filters.</TableCell></TableRow> : events.map(event => <TableRow hover key={event.id} onClick={() => setSelected(event)} sx={{ cursor: 'pointer' }}>
        <TableCell><Stack direction="row" alignItems="center" spacing={1} sx={{ minWidth: 0 }}><ActivityIcon category={event.category} /><Typography variant="body2" fontWeight={600} noWrap title={label(event.action)}>{label(event.action)}</Typography></Stack></TableCell><TableCell><Typography variant="body2" noWrap title={event.description}>{event.description}</Typography></TableCell><TableCell><Typography variant="body2" noWrap title={event.document_name ?? ''}>{event.document_name ?? '—'}</Typography></TableCell><TableCell>{label(event.category)}</TableCell><TableCell><Chip size="small" label={statusLabel(event)} color={event.status === 'failed' ? 'error' : event.status === 'success' && event.action !== 'response_cancelled' ? 'success' : 'default'} variant="outlined" /></TableCell><TableCell><Tooltip title={dateValue(event.created_at).toLocaleString()}><Box><Typography variant="body2" noWrap>{relative(event.created_at)}</Typography><Typography variant="caption" color="text.secondary" noWrap display="block">{dateValue(event.created_at).toLocaleString()}</Typography></Box></Tooltip></TableCell><TableCell><IconButton aria-label="View activity details" size="small" onClick={e => { e.stopPropagation(); setSelected(event) }}>⋯</IconButton></TableCell>
      </TableRow>)}</TableBody>
    </Table></TableContainer>
    <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mt: 2 }}><Typography variant="body2" color="text.secondary">{total} activities</Typography>{loading && <CircularProgress size={18} />}<Pagination count={Math.max(1, Math.ceil(total / 25))} page={page} onChange={(_, value) => setPage(value)} color="primary" /></Stack>
    <Dialog open={!!selected} onClose={() => setSelected(null)} fullWidth maxWidth="sm"><DialogTitle>Activity details</DialogTitle><DialogContent>{selected && <Stack spacing={2} sx={{ pt: 1, overflowWrap: 'anywhere' }}>
      {([['Action', label(selected.action)], ['Description', selected.description], ['Document', selected.document_name], ['Search query', selected.search_query], ['Status', statusLabel(selected)], ['Date and time', dateValue(selected.created_at).toLocaleString()], ...readableDetails(selected.details)] as Array<[string, string | null]>).filter(([, value]) => value !== null && value !== '').map(([title, value]) => <Box key={title}><Typography variant="caption" color="text.secondary">{title}</Typography><Typography variant="body2">{value}</Typography></Box>)}
    </Stack>}</DialogContent><DialogActions><Button onClick={() => setSelected(null)}>Close</Button></DialogActions></Dialog>
  </Box>
}
