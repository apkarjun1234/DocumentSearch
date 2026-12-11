import { Button, CircularProgress, Container, List, ListItem, ListItemText, Stack, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { useSnackbar } from '../../components/snackbar/useSnackbar'

type Health = {
  status: 'ready' | 'unavailable'
  postgres: boolean
  opensearch: boolean
  embedding_model: 'loading' | 'ready' | 'failed'
  rerank_model: 'disabled' | 'loading' | 'ready' | 'failed'
}

export function ServiceStatus() {
  const showSnackbar = useSnackbar()
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<Health | 'error' | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    async function check() {
      try {
        const response = await fetch('/api/v1/health', { signal: controller.signal })
        if (!response.ok && response.status !== 503) throw new Error('Health request failed')
        const health: Health = await response.json()
        setResult(health)
      } catch {
        if (!controller.signal.aborted) {
          setResult('error')
          showSnackbar({ severity: 'error', message: 'FastAPI could not be reached.' })
        }
      }
    }
    void check()
    return () => controller.abort()
  }, [attempt, showSnackbar])

  return (
    <Container component="main" maxWidth="sm" sx={{ py: { xs: 3, sm: 6, md: 8 } }}>
      <Stack spacing={{ xs: 2, sm: 3 }}>
        <Typography component="h1" variant="h4">Intelligent Document Search</Typography>
        <Typography component="h2" variant="h6">Local service status</Typography>
        {result === null && <Stack direction="row" spacing={1} alignItems="center" role="status"><CircularProgress size={20} /><Typography>Checking services…</Typography></Stack>}
        {result === 'error' && <List disablePadding aria-label="Local services"><ListItem disableGutters><ListItemText primary="FastAPI" secondary="Unavailable" /></ListItem></List>}
        {result && result !== 'error' && (
          <List disablePadding aria-label="Local services">
            <ListItem disableGutters><ListItemText primary="FastAPI" secondary="Reachable" /></ListItem>
            <ListItem disableGutters><ListItemText primary="PostgreSQL" secondary={result.postgres ? 'Ready' : 'Unavailable'} /></ListItem>
            <ListItem disableGutters><ListItemText primary="OpenSearch" secondary={result.opensearch ? 'Ready' : 'Unavailable'} /></ListItem>
            <ListItem disableGutters><ListItemText primary="Search model" secondary={result.embedding_model === 'ready' ? 'Ready' : result.embedding_model === 'failed' ? 'Failed' : 'Loading'} /></ListItem>
            <ListItem disableGutters><ListItemText primary="Search reranker" secondary={result.rerank_model ?? 'Unknown'} /></ListItem>
          </List>
        )}
        <Button variant="outlined" disabled={result === null} sx={{ alignSelf: { xs: 'stretch', sm: 'start' } }}
          onClick={() => { setResult(null); setAttempt(attempt + 1) }}>
          Check again
        </Button>
      </Stack>
    </Container>
  )
}
