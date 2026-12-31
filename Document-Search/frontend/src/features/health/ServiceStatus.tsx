import {
  Alert, Box, Button, Chip, Container, IconButton, LinearProgress,
  MenuItem, Paper, Skeleton, Stack, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, Tooltip, Typography,
} from '@mui/material'
import { useCallback, useEffect, useRef, useState } from 'react'
import { DocumentActionIcon } from '../documents/DocumentActionIcon'
import { DocumentFormatBadge } from '../../components/DocumentFormatBadge'
import { DocumentPreviewDialog } from '../../components/DocumentPreviewDialog'
import { LabeledInput } from '../../components/LabeledInput'
import { request, documentsUrl, type DocumentInfo } from '../documents/api'
import { useSnackbar } from '../../components/snackbar/useSnackbar'
import { DocumentUploadDialog } from '../documents/DocumentUploadDialog'
import type { ImportSummary } from '../documents/directoryImport'
import { RecentActivity } from './RecentActivity'
import {
  DashboardIcon, DashboardMetric, FormatDistribution, SectionTitle, StorageByType,
  UploadActivityChart, formatSize,
} from './DashboardVisuals'

type DashboardSummary = {
  total_documents: number
  storage_bytes: number
  uploaded_today: number
  uploaded_this_month: number
  uploaded_last_7_days: number
  folder_count: number
  processing_count: number
  failed_count: number
  activity_days: number
  upload_activity: Array<{ date: string; count: number }>
  formats: Array<{ format: string; count: number; size_bytes: number }>
  recent_documents: DocumentInfo[]
  largest_documents: DocumentInfo[]
}

type DashboardRoute = '/documents' | '/search' | '/chat' | '/audit'

function formatDate(value: string) {
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(value))
}

function statusColor(status: DocumentInfo['status']): 'success' | 'error' | 'default' {
  return status === 'ready' ? 'success' : status === 'failed' ? 'error' : 'default'
}

export function ServiceStatus({ onNavigate }: { onNavigate: (route: DashboardRoute) => void }) {
  const showSnackbar = useSnackbar()
  const [days, setDays] = useState<7 | 30>(7)
  const [attempt, setAttempt] = useState(0)
  const [summary, setSummary] = useState<DashboardSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [modelStatus, setModelStatus] = useState<'loading' | 'ready' | 'failed' | 'unknown'>('unknown')
  const [uploadOpen, setUploadOpen] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [preview, setPreview] = useState<DocumentInfo | null>(null)
  const loadingStart = useRef<number | null>(null)

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError('')
    try {
      const value = await request<DashboardSummary>(`/api/v1/dashboard/summary?days=${days}`, { signal })
      if (!signal?.aborted) setSummary(value)
    } catch (failure) {
      if (!signal?.aborted) {
        const message = (failure as Error).message
        setError(message)
        showSnackbar({ severity: 'error', message })
      }
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [days, showSnackbar])

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [attempt, load])

  // -------------------------------------------------------------------
  // Health‑check for the local Ollama model.
  // -------------------------------------------------------------------
  useEffect(() => {
    const healthController = new AbortController()
    async function fetchModelStatus() {
      try {
        const response = await fetch('/api/v1/health', { signal: healthController.signal })
        const health = await response.json()
        const status = health.embedding_model as 'loading' | 'ready' | 'failed' | undefined
        setModelStatus(status ?? 'unknown')
        if (status === 'loading' && loadingStart.current === null) {
          loadingStart.current = Date.now()
        }
      } catch {
        setModelStatus('unknown')
      }
    }
    fetchModelStatus()
    const interval = window.setInterval(fetchModelStatus, 5000)
    return () => {
      healthController.abort()
      window.clearInterval(interval)
    }
  }, [])

  function finishUpload(result: ImportSummary) {
    showSnackbar({
      severity: result.failed ? 'warning' : 'success',
      message: `Upload complete. ${result.accepted.length} accepted, ${result.skipped} skipped, ${result.failed} failed.`,
    })
    setAttempt(value => value + 1)
  }

  const greetingDate = new Intl.DateTimeFormat('en-GB', {
    weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
  }).format(new Date())

  return <Container className="dashboard-page" component="main" maxWidth={false} sx={{ p: { xs: 1.5, sm: 2 }, minWidth: 0 }}>
    <Stack spacing={2.25}>
      <Stack direction={{ xs: 'column', sm: 'row' }} justifyContent="space-between" alignItems={{ xs: 'stretch', sm: 'center' }} spacing={1.5}>
        <Box>
          <Typography component="h1" variant="h4">Welcome to your workspace</Typography>
          <Typography color="text.secondary" sx={{ mt: 0.4 }}>Your document library, at a glance.</Typography>
          <Typography variant="caption" color="text.secondary">{greetingDate}</Typography>
        </Box>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} alignItems={{ xs: 'stretch', sm: 'center' }}>
          <Button variant="outlined" startIcon={<DocumentActionIcon name="folder" />} onClick={() => onNavigate('/documents')}>Browse documents</Button>
          <Button variant="contained" startIcon={<DocumentActionIcon name="upload" />} onClick={() => setUploadOpen(true)}>Upload documents</Button>
          <Tooltip title="Refresh dashboard"><IconButton aria-label="Refresh dashboard" disabled={loading} onClick={() => setAttempt(value => value + 1)}><DocumentActionIcon name="retry" /></IconButton></Tooltip>
        </Stack>
      </Stack>

      {loading && !summary && <Box role="status" aria-label="Loading dashboard" sx={{ display: 'grid', gridTemplateColumns: { xs: 'repeat(2, minmax(0, 1fr))', lg: 'repeat(3, minmax(0, 1fr))' }, gap: 1.25 }}>{Array.from({ length: 6 }, (_, index) => <Skeleton key={index} variant="rounded" height={102} />)}</Box>}
      {loading && summary && <LinearProgress aria-label="Refreshing dashboard" />}
      {error && !summary && <Alert severity="error" action={<Button color="inherit" size="small" onClick={() => setAttempt(value => value + 1)}>Retry</Button>}>Dashboard data is unavailable. {error}</Alert>}
      {error && summary && <Alert severity="warning" action={<Button color="inherit" size="small" onClick={() => setAttempt(value => value + 1)}>Retry</Button>}>Dashboard refresh failed. Showing the last loaded data.</Alert>}

      {modelStatus === 'loading' && loadingStart.current !== null && Date.now() - loadingStart.current > 3000 && (
        <Alert severity="error" action={<Button color="inherit" size="small" onClick={() => setAttempt(value => value + 1)}>Retry</Button>}>The local AI model is unavailable. Check that Ollama is running and the configured model is installed.</Alert>
      )}

      {summary && <>
        <Box component="section" aria-label="Repository statistics" sx={{ display: 'grid', gridTemplateColumns: { xs: 'repeat(2, minmax(0, 1fr))', md: 'repeat(3, minmax(0, 1fr))', xl: 'repeat(6, minmax(0, 1fr))' }, gap: 1.25 }}>
          <DashboardMetric label="Total documents" value={summary.total_documents.toLocaleString()} detail="In your library" icon="documents" />
          <DashboardMetric label="Storage used" value={formatSize(summary.storage_bytes)} detail="No configured storage cap" icon="storage" />
          <DashboardMetric label="Uploaded today" value={summary.uploaded_today.toLocaleString()} detail="UTC calendar day" icon="today" />
          <DashboardMetric label="Uploaded this month" value={summary.uploaded_this_month.toLocaleString()} detail="UTC calendar month" icon="month" />
          <DashboardMetric label="Folders" value={summary.folder_count.toLocaleString()} detail="From imported folder paths" icon="folders" />
          <DashboardMetric label="Recently added" value={summary.uploaded_last_7_days.toLocaleString()} detail="Uploaded in the last 7 days" icon="recent" />
        </Box>

        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', lg: 'minmax(0, 1.45fr) minmax(320px, 1fr)' }, gap: 1.5 }}>
          <Paper variant="outlined" sx={{ minWidth: 0, p: { xs: 1.5, sm: 2 } }}>
            <SectionTitle title="Upload activity" detail={`${summary.upload_activity.reduce((total, point) => total + point.count, 0)} documents added in the last ${days} days`} action={<LabeledInput select label="Time range" value={days} onChange={event => setDays(Number(event.target.value) as 7 | 30)} sx={{ minWidth: 112 }}>
              <MenuItem value={7}>7 days</MenuItem><MenuItem value={30}>30 days</MenuItem>
            </LabeledInput>} />
            <UploadActivityChart data={summary.upload_activity} />
          </Paper>
          <Paper variant="outlined" sx={{ minWidth: 0, p: { xs: 1.5, sm: 2 } }}>
            <SectionTitle title="Document types" detail="Share of documents by file format" />
            <FormatDistribution data={summary.formats} total={summary.total_documents} />
          </Paper>
        </Box>

        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', lg: 'minmax(0, 1.6fr) minmax(280px, 1fr)' }, gap: 1.5, alignItems: 'stretch' }}>
          <Paper id="recent-documents" variant="outlined" sx={{ minWidth: 0, p: { xs: 1.5, sm: 2 }, scrollMarginTop: 20 }}>
            <SectionTitle title="Recent documents" detail="Latest items added to your library" action={<Button size="small" onClick={() => onNavigate('/documents')}>View all</Button>} />
            {summary.recent_documents.length === 0 ? <Box sx={{ py: 3, textAlign: 'center' }}><Typography variant="body2" color="text.secondary">Your library is empty.</Typography><Button size="small" sx={{ mt: 1 }} onClick={() => setUploadOpen(true)}>Upload your first document</Button></Box> : <TableContainer sx={{ maxWidth: '100%', overflowX: 'auto' }}>
              <Table size="small" sx={{ minWidth: { xs: 520, sm: 0 }, width: '100%', tableLayout: 'fixed', '& .MuiTableCell-root': { px: 1 } }} aria-label="Recent documents">
                <TableHead><TableRow><TableCell sx={{ width: '38%' }}>Document</TableCell><TableCell sx={{ width: '13%' }}>Size</TableCell><TableCell sx={{ width: '19%' }}>Added</TableCell><TableCell sx={{ width: '14%' }}>Status</TableCell><TableCell align="right" sx={{ width: '16%', minWidth: 72 }}>Actions</TableCell></TableRow></TableHead>
                <TableBody>{summary.recent_documents.slice(0, 5).map(document => <TableRow key={document.id} hover>
                  <TableCell><Stack direction="row" alignItems="center" spacing={1} sx={{ minWidth: 0 }}><DocumentFormatBadge format={document.format} /><Box sx={{ minWidth: 0 }}><Typography variant="body2" fontWeight={600} noWrap title={document.name}>{document.name}</Typography>{document.relative_path && <Typography variant="caption" color="text.secondary" noWrap title={document.relative_path}>{document.relative_path}</Typography>}</Box></Stack></TableCell>
                  <TableCell><Typography variant="caption">{formatSize(document.size)}</Typography></TableCell>
                  <TableCell><Typography variant="caption" color="text.secondary">{formatDate(document.created_at)}</Typography></TableCell>
                  <TableCell><Chip size="small" color={statusColor(document.status)} label={document.status === 'processing' && document.processing_stage ? document.processing_stage : document.status} /></TableCell>
                  <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                    <Tooltip title="Preview"><span><IconButton size="small" aria-label={`Preview ${document.name}`} disabled={document.status !== 'ready'} onClick={() => setPreview(document)}><DocumentActionIcon name="preview" /></IconButton></span></Tooltip>
                    <Tooltip title="Download"><IconButton size="small" aria-label={`Download ${document.name}`} component="a" href={`${documentsUrl}/${document.id}/download`}><DocumentActionIcon name="download" /></IconButton></Tooltip>
                  </TableCell>
                </TableRow>)}</TableBody>
              </Table>
            </TableContainer>}
          </Paper>

            <Paper variant="outlined" sx={{ p: { xs: 1.5, sm: 2 } }}>
              <SectionTitle title="Repository insights" detail="Storage and processing at a glance" />
              <Stack direction="row" spacing={1} sx={{ mb: 1.5 }}>
                <Chip size="small" icon={<DashboardIcon name="processing" />} label={`${summary.processing_count} processing`} />
                <Chip size="small" color={summary.failed_count ? 'error' : 'success'} icon={<DashboardIcon name="failed" />} label={`${summary.failed_count} failed`} />
              </Stack>
              <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 0.8 }}>Storage by file type · {formatSize(summary.storage_bytes)} total</Typography>
              <StorageByType data={summary.formats} totalBytes={summary.storage_bytes} />
              {summary.largest_documents.length > 0 && <>
                <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1.75, mb: 0.5 }}>Largest documents</Typography>
                <Stack spacing={0.4}>{summary.largest_documents.map(document => <Stack key={document.id} direction="row" justifyContent="space-between" spacing={1} sx={{ minWidth: 0 }}>
                  <Typography variant="body2" title={document.name} noWrap sx={{ minWidth: 0 }}>{document.name}</Typography><Typography variant="caption" color="text.secondary" sx={{ flexShrink: 0 }}>{formatSize(document.size)}</Typography>
                </Stack>)}</Stack>
              </>}
            </Paper>
        </Box>
        <Paper variant="outlined" sx={{ p: { xs: 1.5, sm: 2 } }}>
          <RecentActivity refreshKey={attempt} onViewAll={() => onNavigate('/audit')} />
        </Paper>
      </>}
    </Stack>

    <DocumentUploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} onUploadingChange={setUploading} onComplete={finishUpload} />
    <DocumentPreviewDialog document={preview} onClose={() => setPreview(null)} showOpenButton />
    {uploading && <Box sx={{ position: 'fixed', bottom: 12, right: 12, zIndex: theme => theme.zIndex.snackbar - 1, width: 180 }}><LinearProgress aria-label="Uploading documents" /></Box>}
  </Container>
}
