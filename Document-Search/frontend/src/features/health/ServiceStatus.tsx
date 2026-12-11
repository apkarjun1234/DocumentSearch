import { apiFetch } from '../../services/apiFetch'
import { Box, Chip, CircularProgress, Container, IconButton, List, ListItem, ListItemText, Paper, Stack, Tooltip, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { useSnackbar } from '../../components/snackbar/useSnackbar'
import { request } from '../documents/api'
import { DocumentActionIcon } from '../documents/DocumentActionIcon'
import { getHistory, type HistoryPage } from '../history/api'

type Health = {
  status: 'ready' | 'unavailable'
  postgres: boolean
  opensearch: boolean
  embedding_model: 'loading' | 'ready' | 'failed'
  rerank_model: 'disabled' | 'loading' | 'ready' | 'failed'
}
type DocumentPage = { total: number }

export function ServiceStatus() {
  const showSnackbar = useSnackbar()
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<Health | 'error' | null>(null)
  const [documents, setDocuments] = useState<number | null>(null)
  const [history, setHistory] = useState<HistoryPage | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    async function check() {
      const [health, docs, searches] = await Promise.allSettled([
        apiFetch('/api/v1/health', { signal: controller.signal }).then(async response => {
          if (!response.ok && response.status !== 503) throw new Error('Health request failed')
          return await response.json() as Health
        }),
        request<DocumentPage>('/api/v1/documents/paged?offset=0&limit=1', { signal: controller.signal }),
        getHistory(new URLSearchParams({ page_size: '3' }), controller.signal),
      ])
      if (controller.signal.aborted) return
      if (health.status === 'fulfilled') setResult(health.value)
      else { setResult('error'); showSnackbar({ severity: 'error', message: 'Your workspace is temporarily unavailable. Please try again.' }) }
      setDocuments(docs.status === 'fulfilled' ? docs.value.total : null)
      setHistory(searches.status === 'fulfilled' ? searches.value : null)
    }
    void check()
    return () => controller.abort()
  }, [attempt, showSnackbar])

  const available = result !== null && result !== 'error'
  const searchStatus = available && result.postgres && result.opensearch && result.embedding_model === 'ready' && result.rerank_model !== 'loading' && result.rerank_model !== 'failed'
  const searchLabel = result === null ? 'Checking' : searchStatus ? 'Ready'
    : available && result.postgres && result.opensearch && result.embedding_model !== 'failed' && result.rerank_model !== 'failed'
      && (result.embedding_model === 'loading' || result.rerank_model === 'loading') ? 'Loading' : 'Unavailable'
  const workspaceReady = !!(available && result.postgres && documents !== null && history !== null && searchStatus)
  const workspaceMessage = result === null ? 'Checking your workspace…'
    : result === 'error' ? 'Your workspace is temporarily unavailable. Please try again.'
      : !result.postgres || documents === null ? 'Documents are temporarily unavailable. Please try again.'
        : searchLabel === 'Loading' ? 'Search is getting ready.'
          : !searchStatus ? 'Search is temporarily unavailable. Please try again.'
            : history === null ? 'Search history is temporarily unavailable. Please try again.'
              : 'Everything is ready.'
  return <Container className="dashboard-page" component="main" maxWidth={false} sx={{ p: 2}}>
    <Stack spacing={2}>
      <Stack className="page-heading" direction="row" justifyContent="space-between" alignItems="center" spacing={2}>
        <Box><Typography component="h1" variant="h4">Dashboard</Typography><Typography color="text.secondary" sx={{ mt: 0.5 }}>Overview of your documents and searches.</Typography></Box>
        <Tooltip title="Refresh dashboard"><span><IconButton aria-label="Refresh dashboard" disabled={result === null} onClick={() => { setResult(null); setAttempt(value => value + 1) }}><DocumentActionIcon name="retry" /></IconButton></span></Tooltip>
      </Stack>
      {result === null && <Stack direction="row" spacing={1} alignItems="center" role="status"><CircularProgress size={20} /><Typography>Checking your workspace…</Typography></Stack>}
      <Box component="section" aria-label="Workspace overview" className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Paper className="workspace-card metric-card" variant="outlined" sx={{ p: 2 }}><Box className="metric-icon" aria-hidden="true"><DocumentActionIcon name="folder" /></Box><Typography variant="body2" color="text.secondary">Documents</Typography><Typography variant="h4" sx={{ my: 1 }}>{documents ?? '—'}</Typography><Typography variant="body2" color="text.secondary">In your library</Typography></Paper>
        <Paper className="workspace-card metric-card metric-card-accent" variant="outlined" sx={{ p: 2 }}><Box className="metric-icon" aria-hidden="true"><DocumentActionIcon name="search" /></Box><Typography variant="body2" color="text.secondary">Search</Typography><Typography variant="h4" color={searchStatus ? 'primary' : 'text.primary'} sx={{ my: 1 }}>{searchLabel}</Typography><Typography variant="body2" color="text.secondary">Find documents</Typography></Paper>
        <Paper className="workspace-card metric-card" variant="outlined" sx={{ p: 2 }}><Box className="metric-icon" aria-hidden="true"><DocumentActionIcon name="retry" /></Box><Typography variant="body2" color="text.secondary">Search history</Typography><Typography variant="h4" sx={{ my: 1 }}>{history?.total ?? '—'}</Typography><Typography variant="body2" color="text.secondary">Saved searches</Typography></Paper>
      </Box>
      <Box className="dashboard-sections grid grid-cols-1 items-start gap-3 md:grid-cols-2">
        <Paper className="workspace-card" variant="outlined" sx={{ p: 2 }}><Stack direction="row" justifyContent="space-between" alignItems="center"><Typography component="h2" variant="h6">Workspace status</Typography>{result !== null && <Chip size="small" color={workspaceReady ? 'success' : 'default'} label={workspaceReady ? 'Ready' : 'Attention'} />}</Stack>
          <Typography color="text.secondary" role="status" sx={{ mt: 2 }}>{workspaceMessage}</Typography>
        </Paper>
        <Paper className="workspace-card" variant="outlined" sx={{ p: 2 }}><Stack direction="row" justifyContent="space-between" alignItems="center"><Typography component="h2" variant="h6">Recent searches</Typography><Tooltip title="Open search"><IconButton component="a" href="/search" aria-label="Open search"><DocumentActionIcon name="run" /></IconButton></Tooltip></Stack>
          {history === null ? <Typography color="text.secondary" sx={{ mt: 2 }}>{result === null ? 'Loading recent searches…' : 'Search history unavailable.'}</Typography> : history.items.length === 0 ? <Typography color="text.secondary" sx={{ mt: 2 }}>No recent searches.</Typography> : <List className="dashboard-recent-list" disablePadding aria-label="Recent searches">{history.items.map(item => <ListItem disableGutters key={item.id}><ListItemText primary={item.query} secondary={`${item.result_count} results · ${new Date(item.created_at).toLocaleString()}`} sx={{ overflowWrap: 'anywhere' }} /></ListItem>)}</List>}
        </Paper>
      </Box>
    </Stack>
  </Container>
}
