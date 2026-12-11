import { Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, Stack, Tooltip, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { DocumentFormatBadge } from './DocumentFormatBadge'
import { DocumentActionIcon } from '../features/documents/DocumentActionIcon'
import { apiFetch } from '../services/apiFetch'

export type PreviewDocument = { id: string; name: string; format: string }

type TextPreview = { id: string; text?: string; error?: boolean }

export function DocumentPreviewHeader({ document, page }: { document: PreviewDocument; page?: number | null }) {
  return <Stack className="preview-header" direction="row" spacing={1.5} alignItems="center" sx={{ minWidth: 0 }}>
    <DocumentFormatBadge format={document.format} />
    <Box sx={{ minWidth: 0, flex: 1 }}>
      <Typography variant="overline" color="text.secondary" sx={{ fontWeight: 700, letterSpacing: '0.08em', lineHeight: 1.3 }}>Document preview</Typography>
      <Typography variant="subtitle1" sx={{ overflowWrap: 'anywhere', lineHeight: 1.35 }}>{document.name}</Typography>
      <Stack direction="row" spacing={0.75} useFlexGap flexWrap="wrap" sx={{ mt: 0.75 }}>
        <Chip size="small" variant="outlined" label={document.format.toUpperCase()} />
        {page != null && <Chip size="small" variant="outlined" label={`Page ${page}`} />}
      </Stack>
    </Box>
  </Stack>
}

export function DocumentPreviewFrame({ document, page, expanded = false }: { document: PreviewDocument; page?: number | null; expanded?: boolean }) {
  const [result, setResult] = useState<TextPreview | null>(null)
  const [attempt, setAttempt] = useState(0)
  const url = `/api/v1/documents/${document.id}/preview`
  const isPdf = document.format.toLowerCase() === 'pdf'
  const source = isPdf && page ? `${url}#page=${page}` : url

  useEffect(() => {
    if (isPdf) return
    const controller = new AbortController()
    void apiFetch(url, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Preview unavailable')
      const text = await response.text()
      if (!controller.signal.aborted) setResult({ id: document.id, text })
    }).catch(() => {
      if (!controller.signal.aborted) setResult({ id: document.id, error: true })
    })
    return () => controller.abort()
  }, [document.id, isPdf, url, attempt])

  if (isPdf) return <Box className="preview-canvas" sx={{ p: { xs: 0.5, sm: 1 } }}>
    <Box component="iframe" title={`Preview of ${document.name}`} src={source}
      sx={{ width: '100%', height: expanded ? { xs: '60dvh', md: '75dvh' } : { xs: '52dvh', sm: '65dvh' }, minHeight: 260, border: 0, borderRadius: 1, display: 'block' }} />
  </Box>

  const current = result?.id === document.id ? result : null
  return <Box className="preview-canvas" role="region" aria-label={`Preview of ${document.name}`}
    tabIndex={0} sx={{ height: expanded ? { xs: '60dvh', md: '75dvh' } : { xs: '52dvh', sm: '65dvh' }, minHeight: 260, overflow: 'auto', p: { xs: 1.5, sm: 3 } }}>
    {!current ? <Stack role="status" alignItems="center" justifyContent="center" spacing={1.5} sx={{ minHeight: 240 }}>
      <CircularProgress size={24} /><Typography color="text.secondary">Loading preview?</Typography>
    </Stack> : current.error ? <Stack role="alert" alignItems="center" justifyContent="center" spacing={1.5} sx={{ minHeight: 240 }}>
      <Typography color="text.secondary">Unable to load this preview.</Typography>
      <Button variant="outlined" onClick={() => { setResult(null); setAttempt(value => value + 1) }}>Try again</Button>
    </Stack> : <Box className="preview-document" component="article">
      <Typography component="div" sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', lineHeight: 1.8 }}>{current.text}</Typography>
    </Box>}
  </Box>
}

export function DocumentPreviewDialog({ document, page, onClose, showOpenButton = false }: {
  document: PreviewDocument | null
  page?: number | null
  onClose: () => void
  showOpenButton?: boolean
}) {
  const url = document ? `/api/v1/documents/${document.id}/preview` : ''
  return <Dialog open={document !== null} onClose={onClose} fullWidth maxWidth="md" aria-labelledby="document-preview-title">
    {document && <><DialogTitle id="document-preview-title"><DocumentPreviewHeader document={document} page={page} /></DialogTitle>
      <DialogContent dividers sx={{ p: 0 }}>
        <DocumentPreviewFrame document={document} page={page} />
      </DialogContent>
      <DialogActions>
        {showOpenButton && <Tooltip title="Open preview"><IconButton aria-label="Open preview" href={url} target="_blank" rel="noreferrer"><DocumentActionIcon name="open" /></IconButton></Tooltip>}
        <Tooltip title="Close"><IconButton aria-label="Close preview" onClick={onClose}><DocumentActionIcon name="close" /></IconButton></Tooltip>
      </DialogActions>
    </>}
  </Dialog>
}
