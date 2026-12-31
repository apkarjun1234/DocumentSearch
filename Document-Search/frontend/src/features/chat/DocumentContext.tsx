import { useEffect, useState } from 'react'
import { Alert, Autocomplete, Box, Button, Chip, CircularProgress, Stack, TextField, Typography } from '@mui/material'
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

export function DocumentContext({ value, disabled, onChange }: { value: ContextDocument[]; disabled: boolean; onChange: (documents: ContextDocument[]) => void }) {
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const { documents, loading, error } = useDocumentSearch(query, open)
  const options = [...value, ...documents.filter(document => !value.some(item => item.id === document.id))]
  return <Box sx={{ mb: 1 }}>
    <Stack direction="row" alignItems="center" spacing={1} useFlexGap flexWrap="wrap">
      <Typography variant="caption" fontWeight={700}>{value.length ? `Selected Documents (${value.length})` : 'All Documents (Default)'}</Typography>
      {!!value.length && <Button size="small" disabled={disabled} onClick={() => onChange([])}>Clear all</Button>}
    </Stack>
    <Autocomplete<ContextDocument, true, false, false>
      multiple size="small" open={open} onOpen={() => setOpen(true)} onClose={() => setOpen(false)}
      value={value} options={options} disabled={disabled} loading={loading} filterOptions={items => items}
      isOptionEqualToValue={(a, b) => a.id === b.id} getOptionLabel={documentLabel}
      onInputChange={(_, text, reason) => { if (reason === 'input' || reason === 'clear') setQuery(text) }}
      onChange={(_, documents) => onChange(documents)}
      noOptionsText={error || (query ? 'No matching ready documents' : 'No ready documents available')}
      renderOption={(props, option) => <li {...props} key={option.id}>{documentLabel(option)}</li>}
      renderTags={(items, getTagProps) => items.map((item, index) => {
        const { key, ...props } = getTagProps({ index })
        return <Chip {...props} key={key} size="small" label={`${item.name}${item.status !== 'ready' ? ` (${item.status})` : ''}`} color={item.status === 'ready' ? 'default' : 'warning'} />
      })}
      renderInput={params => <TextField {...params} placeholder="Add documents" aria-label="Manage document context" InputProps={{ ...params.InputProps, endAdornment: <>{loading && <CircularProgress size={16} />}{params.InputProps.endAdornment}</> }} />}
    />
    {value.some(document => document.status !== 'ready') && <Alert severity="warning" sx={{ mt: 1 }}>A selected document is unavailable. Remove it or wait until it is ready before sending a message without mentions.</Alert>}
    {error && <Typography color="error" variant="caption">{error}</Typography>}
  </Box>
}
