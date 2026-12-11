import { Box, Button, Chip, CircularProgress, Container, MenuItem, Pagination, Paper, Stack, TextField, Typography } from '@mui/material'
import { useEffect, useState, type FormEvent } from 'react'
import { request } from '../documents/api'
import { useSnackbar } from '../../components/snackbar/useSnackbar'
import { DocumentPreviewDialog } from '../../components/DocumentPreviewDialog'

type Chunk = { chunk_id: string; snippet: string; score: number; page_start: number | null; page_end: number | null }
type Result = { document_id: string; title: string; format: string; score: number; chunks: Chunk[] }
type Response = { results: Result[]; total: number; page: number; page_size: number; took_ms: number; candidate_limit: number }
type Mode = 'keyword' | 'semantic' | 'hybrid'

function Highlight({ text, query }: { text: string; query: string }) {
  const terms = query.match(/[\p{L}\p{N}_]+/gu) ?? []
  if (!terms.length) return <>{text}</>
  const pattern = new RegExp(`(${terms.map(term => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'giu')
  const matches = new Set(terms.map(term => term.toLowerCase()))
  return <>{text.split(pattern).map((part, index) => matches.has(part.toLowerCase()) ? <mark key={index}>{part}</mark> : part)}</>
}

export function SearchPage() {
  const showSnackbar = useSnackbar()
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<Mode>('hybrid')
  const [submitted, setSubmitted] = useState<{ query: string; mode: Mode } | null>(null)
  const [response, setResponse] = useState<Response | null>(null)
  const [loading, setLoading] = useState(false)
  const [preview, setPreview] = useState<{ document: Result; chunk: Chunk } | null>(null)
  const [modelStatus, setModelStatus] = useState<'loading' | 'ready' | 'failed' | 'unknown'>('unknown')
  const [rerankStatus, setRerankStatus] = useState<'disabled' | 'loading' | 'ready' | 'failed'>('disabled')

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    async function checkModel() {
      try {
        const response = await fetch('/api/v1/health', { signal: controller.signal })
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

  async function run(search: { query: string; mode: Mode }, page: number) {
    setLoading(true)
    try {
      const result = await request<Response>('/api/v1/search', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...search, page, page_size: 10 }),
      })
      setSubmitted(search)
      setResponse(result)
    } catch (failure) {
      setResponse(null)
      showSnackbar({ severity: 'error', message: (failure as Error).message })
    } finally {
      setLoading(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (query.trim() && !loading) void run({ query: query.trim(), mode }, 1)
  }

  return <Container component="main" maxWidth="md" sx={{ py: { xs: 3, md: 5 } }}>
    <Stack spacing={3}>
      <Box><Typography component="h1" variant="h4">Search documents</Typography>
        <Typography color="text.secondary">Find passages across your document library.</Typography></Box>
      <Box component="form" onSubmit={submit}>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
          <TextField fullWidth label="Search query" value={query} inputProps={{ maxLength: 1000 }}
            onChange={event => setQuery(event.target.value)} />
          <TextField select label="Search mode" value={mode} onChange={event => setMode(event.target.value as Mode)} sx={{ minWidth: 150 }}>
            <MenuItem value="hybrid">Hybrid</MenuItem><MenuItem value="keyword">Keyword</MenuItem><MenuItem value="semantic">Semantic</MenuItem>
          </TextField>
          <Button type="submit" variant="contained" disabled={loading || !query.trim()}>Search</Button>
        </Stack>
      </Box>
      {mode !== 'keyword' && modelStatus === 'loading' && <Stack direction="row" spacing={1} alignItems="center" role="status"><CircularProgress size={18} /><Typography>Search model is loading. Keyword search is available.</Typography></Stack>}
      {mode !== 'keyword' && modelStatus === 'failed' && <Typography color="error">Search model failed to load. Restart the backend or use Keyword search.</Typography>}
      {mode === 'hybrid' && rerankStatus === 'loading' && <Stack direction="row" spacing={1} alignItems="center" role="status"><CircularProgress size={18} /><Typography>Search reranker is loading. Keyword search is available.</Typography></Stack>}
      {mode === 'hybrid' && rerankStatus === 'failed' && <Typography color="error">Search reranker failed to load. Restart the backend or use another mode.</Typography>}
      {loading && <Stack direction="row" spacing={1} alignItems="center" role="status"><CircularProgress size={20} /><Typography>Searching documents…</Typography></Stack>}
      {response && !loading && <Typography color="text.secondary">{response.total} documents found in {Math.round(response.took_ms)} ms</Typography>}
      {response?.total === 0 && !loading && <Typography>No matching passages found.</Typography>}
      {!loading && response?.results.map(result => <Paper key={result.document_id} variant="outlined" sx={{ p: 2.5 }}>
        <Stack spacing={1.5}>
          <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
            <Typography variant="h6" sx={{ overflowWrap: 'anywhere' }}>{result.title}</Typography>
            <Chip size="small" label={result.format.toUpperCase()} />
          </Stack>
          {result.chunks.map(chunk => <Box key={chunk.chunk_id}>
            {chunk.page_start !== null && <Typography variant="body2" color="text.secondary">
              {chunk.page_end !== null && chunk.page_end !== chunk.page_start ? `Pages ${chunk.page_start}–${chunk.page_end}` : `Page ${chunk.page_start}`}
            </Typography>}
            <Typography sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}><Highlight text={chunk.snippet} query={submitted?.query ?? ''} /></Typography>
            <Button size="small" onClick={() => setPreview({ document: result, chunk })}>Preview passage</Button>
          </Box>)}
          <Button href={`/api/v1/documents/${result.document_id}/download`} download sx={{ alignSelf: 'flex-start' }}>Download</Button>
        </Stack>
      </Paper>)}
      {response && response.total > response.page_size && submitted && <Pagination count={Math.ceil(response.total / response.page_size)} page={response.page}
        disabled={loading} onChange={(_, page) => void run(submitted, page)} />}
    </Stack>
    <DocumentPreviewDialog document={preview ? { id: preview.document.document_id, name: preview.document.title, format: preview.document.format } : null}
      page={preview?.chunk.page_start} onClose={() => setPreview(null)} />
  </Container>
}
