import { useEffect, useState } from 'react'
import { Alert, Box, Button, Chip, Stack, SvgIcon, Typography } from '@mui/material'
import { documentPageUrl, request, type DocumentInfo } from '../documents/api'

export type ContextDocument = { id: string; name: string; format: string | null; status: string; relative_path?: string | null }

export function mentionQueryBeforeCursor(text: string, cursor: number): string | null {
  const match = /(?:^|\s)@([^\n@]*)$/.exec(text.slice(0, cursor))
  return match ? match[1] : null
}

export function useDocumentSearch(query: string, enabled: boolean) {
  const [documents, setDocuments] = useState<DocumentInfo[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    setLoading(true)
    const timer = window.setTimeout(() => {
      const url = documentPageUrl({ search: query, status: ['ready'], formats: [], fromDate: '', toDate: '' }, 0, 30)
      void request<{ items: DocumentInfo[] }>(url, { signal: controller.signal }).then(result => {
        setDocuments(result.items); setError('')
      }).catch((reason: Error) => { if (reason.name !== 'AbortError') { setDocuments([]); setError(reason.message) } })
        .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    }, 250)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [query, enabled])
  return { documents, loading, error }
}

export function documentLabel(document: ContextDocument) {
  return `${document.name} · ${document.format?.toUpperCase() ?? 'unavailable'} · ${document.relative_path || document.id.slice(0, 8)}`
}

export function DocumentContext({ value, mentions = [], disabled, onChange }: { value: ContextDocument[]; mentions?: ContextDocument[]; disabled: boolean; onChange: (documents: ContextDocument[]) => void }) {
  return <Box sx={{ mb: 1 }}>
    <Stack direction="row" alignItems="center" justifyContent="space-between" gap={1} useFlexGap flexWrap="wrap">
      <Stack direction="row" spacing={1} alignItems="center" sx={{ minWidth: 0 }}>
        <Box sx={{ width: 32, height: 32, display: 'grid', placeItems: 'center', borderRadius: 1.75, bgcolor: '#EAF4ED', color: 'primary.main', flexShrink: 0 }}>
          <SvgIcon aria-hidden="true" sx={{ fontSize: 17 }}><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zm-1 1.5L18.5 9H13zM6 20V4h5v7h7v9z" /></SvgIcon>
        </Box>
        <Box sx={{ minWidth: 0 }}>
          <Typography variant="body2" fontWeight={700} sx={{ lineHeight: 1.25 }}>{mentions.length ? `Mentioned Documents (${mentions.length})` : value.length ? `Selected Documents (${value.length})` : 'All Documents (Default)'}</Typography>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', lineHeight: 1.35 }}>{mentions.length ? (value.length ? 'Mentions override the selected documents for this message.' : 'Using mentioned documents for this message.') : value.length ? 'Clears after this response · Type @ to mention documents' : 'Type @ in your message to select documents'}</Typography>
        </Box>
      </Stack>
      <Stack direction="row" spacing={0.5} alignItems="center" sx={{ ml: 'auto' }}>
        {!!value.length && <Button size="small" disabled={disabled} onClick={() => onChange([])} sx={{ minWidth: 0, px: 1, color: 'text.secondary' }}>Clear all</Button>}
      </Stack>
    </Stack>
    {!!value.length && <Stack direction="row" spacing={0.75} useFlexGap flexWrap="wrap" sx={{ mt: 0.9, maxHeight: 96, overflowY: 'auto' }} aria-label="Selected documents">
      {value.map(item => <Chip key={item.id} size="small" label={`${item.name}${item.status !== 'ready' ? ` (${item.status})` : ''}`} title={documentLabel(item)} color={item.status === 'ready' ? 'primary' : 'warning'} variant="outlined" onDelete={disabled ? undefined : () => onChange(value.filter(document => document.id !== item.id))} sx={{ maxWidth: '100%', bgcolor: '#F5FAF6', borderColor: '#C9DFD0' }} />)}
    </Stack>}
    {value.some(document => document.status !== 'ready') && <Alert severity="warning" sx={{ mt: 1 }}>A selected document is unavailable. Remove it or wait until it is ready before sending a message without mentions.</Alert>}
  </Box>
}
