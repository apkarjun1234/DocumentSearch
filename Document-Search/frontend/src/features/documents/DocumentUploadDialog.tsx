import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  IconButton, LinearProgress, Paper, Stack, Tooltip, Typography,
} from '@mui/material'
import { useMemo, useRef, useState, type DragEvent } from 'react'
import { ACCEPTED_FILE_TYPES, SUPPORTED_FORMAT_LABEL } from './api'
import { importDirectory, selectionFromFile, type ImportSummary, type UploadSelection } from './directoryImport'
import { DocumentActionIcon } from './DocumentActionIcon'
import { DocumentFormatBadge } from '../../components/DocumentFormatBadge'

type DroppableItem = DataTransferItem & { webkitGetAsEntry?: () => FileSystemEntry | null }

function entryFile(entry: FileSystemEntry): Promise<File> {
  const fileEntry = entry as FileSystemFileEntry
  return new Promise((resolve, reject) => {
    fileEntry.file(resolve, reject)
  })
}

function entryChildren(entry: FileSystemEntry): Promise<FileSystemEntry[]> {
  const directoryEntry = entry as FileSystemDirectoryEntry
  return new Promise((resolve, reject) => {
    const reader = directoryEntry.createReader()
    const children: FileSystemEntry[] = []
    const readBatch = () => reader.readEntries(batch => {
      if (!batch.length) { resolve(children); return }
      children.push(...batch)
      readBatch()
    }, reject)
    readBatch()
  })
}

async function collectEntry(entry: FileSystemEntry): Promise<Array<{ file: File; path?: string }>> {
  if (entry.isFile) {
    const file = await entryFile(entry)
    const path = entry.fullPath.replace(/^\/+/, '')
    return [{ file, path: path.includes('/') ? path : undefined }]
  }
  if (!entry.isDirectory) return []
  const children = await entryChildren(entry)
  const nested = await Promise.all(children.map(collectEntry))
  return nested.flat()
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

function statusLabel(item: UploadSelection) {
  if (item.status === 'pending') return 'Ready to upload'
  if (item.status === 'uploading') return 'Uploading'
  if (item.status === 'uploaded') return 'Uploaded'
  if (item.status === 'skipped') return item.message?.includes('Unsupported') ? 'Unsupported' : 'Skipped duplicate'
  return item.message ?? 'Upload failed'
}

export function DocumentUploadDialog({ open, onClose, onComplete, onUploadingChange }: {
  open: boolean
  onClose: () => void
  onComplete: (summary: ImportSummary) => void
  onUploadingChange: (uploading: boolean) => void
}) {
  const fileInput = useRef<HTMLInputElement>(null)
  const folderInput = useRef<HTMLInputElement>(null)
  const [items, setItems] = useState<UploadSelection[]>([])
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [selectionError, setSelectionError] = useState('')

  const totalSize = useMemo(() => items.reduce((total, item) => total + item.file.size, 0), [items])
  const eligible = items.filter(item => item.status === 'pending' || item.status === 'failed')
  const completed = items.filter(item => ['uploaded', 'skipped', 'failed'].includes(item.status)).length
  const hasResults = items.some(item => item.status !== 'pending')

  function addFiles(entries: Array<{ file: File; path?: string }>) {
    if (uploading || !entries.length) return
    const additions = entries.map(({ file, path }) => selectionFromFile(file, path))
    setItems(existing => {
      const known = new Set(existing.map(item => item.id))
      const unique = additions.filter(item => {
        if (known.has(item.id)) return false
        known.add(item.id)
        return true
      })
      return [...existing, ...unique]
    })
    setSelectionError('')
  }

  async function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setDragging(false)
    const dropped = Array.from(event.dataTransfer.items) as DroppableItem[]
    try {
      if (dropped.length) {
        const groups = await Promise.all(dropped.map(async item => {
          const entry = item.webkitGetAsEntry?.()
          if (entry) return collectEntry(entry)
          const file = item.getAsFile()
          return file ? [{ file }] : []
        }))
        const files = groups.flat()
        if (files.length) addFiles(files)
        else setSelectionError('The dropped folder contains no files.')
      } else {
        const files = Array.from(event.dataTransfer.files).map(file => ({ file }))
        if (files.length) addFiles(files)
        else setSelectionError('No files were found in the dropped items.')
      }
    } catch (error) {
      setSelectionError(error instanceof Error ? error.message : 'The dropped folder could not be read.')
    }
  }

  function handleInput(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? [])
    event.target.value = ''
    if (files.length) addFiles(files.map(file => ({ file, path: file.webkitRelativePath || undefined })))
    else setSelectionError('No files were selected. Choose files or a folder to add documents.')
  }

  function browseFolder() {
    const input = folderInput.current
    if (input && 'webkitdirectory' in input) input.click()
    else setSelectionError('This browser does not support folder selection. You can still add files or drop a folder here.')
  }

  function close() {
    if (uploading) return
    setItems([])
    setSelectionError('')
    onClose()
  }

  async function upload() {
    if (uploading || eligible.length === 0) return
    setUploading(true)
    onUploadingChange(true)
    try {
      const summary = await importDirectory(eligible, (id, status, message) => {
        setItems(current => current.map(item => item.id === id ? { ...item, status, message } : item))
      })
      onComplete(summary)
      if (summary.accepted.length === eligible.length && summary.failed === 0 && summary.skipped === 0 && !items.some(item => item.status === 'skipped')) {
        setItems([])
        setSelectionError('')
        onClose()
      }
    } finally {
      setUploading(false)
      onUploadingChange(false)
    }
  }

  return <Dialog open={open} onClose={close} fullWidth maxWidth="md" aria-labelledby="document-upload-title" disableEscapeKeyDown={uploading}>
    <DialogTitle id="document-upload-title" sx={{ pb: 1 }}>Upload documents</DialogTitle>
    <DialogContent dividers sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      <Paper
        variant="outlined"
        onDragEnter={event => { event.preventDefault(); setDragging(true) }}
        onDragOver={event => event.preventDefault()}
        onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false) }}
        onDrop={event => void handleDrop(event)}
        sx={{ p: { xs: 2.5, sm: 4 }, textAlign: 'center', borderStyle: 'dashed', borderWidth: dragging ? 2 : 1,
          borderColor: dragging ? 'primary.main' : 'divider', bgcolor: dragging ? 'action.hover' : 'background.paper', transition: 'border-color 160ms, background-color 160ms' }}
      >
        <Box sx={{ width: 52, height: 52, mx: 'auto', mb: 1.5, display: 'grid', placeItems: 'center', borderRadius: 2, bgcolor: 'action.hover', color: 'primary.main' }}>
          <DocumentActionIcon name="upload" />
        </Box>
        <Typography variant="h6">Drag and drop your files or folders here</Typography>
        <Typography color="text.secondary" variant="body2" sx={{ mt: 0.5 }}>Add multiple files, folders, or both. Nested folder paths are retained.</Typography>
        <Stack direction={{ xs: 'column', sm: 'row' }} justifyContent="center" spacing={1} sx={{ mt: 2 }}>
          <Button variant="outlined" disabled={uploading} onClick={() => fileInput.current?.click()}>Browse files</Button>
          <Button variant="outlined" disabled={uploading} startIcon={<DocumentActionIcon name="folder" />} onClick={browseFolder}>Browse folder</Button>
        </Stack>
        <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1.25 }}>Supported: {SUPPORTED_FORMAT_LABEL}</Typography>
        <input ref={fileInput} hidden type="file" multiple accept={ACCEPTED_FILE_TYPES} onChange={handleInput} />
        <input ref={folderInput} hidden type="file" multiple webkitdirectory="" onChange={handleInput} />
      </Paper>

      {selectionError && <Alert severity="error">{selectionError}</Alert>}
      {items.length > 0 && <>
        <Stack direction={{ xs: 'column', sm: 'row' }} justifyContent="space-between" alignItems={{ xs: 'flex-start', sm: 'center' }} spacing={1}>
          <Stack direction="row" spacing={1} alignItems="center"><Typography variant="subtitle1">Selected files</Typography><Chip size="small" label={`${items.length} ${items.length === 1 ? 'file' : 'files'}`} /></Stack>
          <Typography variant="body2" color="text.secondary">Total size: {formatBytes(totalSize)}</Typography>
        </Stack>
        {uploading && <Box><Typography variant="caption" color="text.secondary">Processed {completed} of {items.length}</Typography><LinearProgress variant="determinate" value={items.length ? completed / items.length * 100 : 0} /></Box>}
        <Stack spacing={0.75} sx={{ maxHeight: 320, overflowY: 'auto', pr: 0.5 }} aria-label="Selected upload files">
          {items.map(item => <Paper key={item.id} variant="outlined" sx={{ p: 1, display: 'flex', alignItems: 'center', gap: 1.25, minWidth: 0 }}>
            <DocumentFormatBadge format={item.file.name.split('.').pop() ?? ''} />
            <Box sx={{ minWidth: 0, flex: 1 }}>
              <Typography variant="body2" fontWeight={600} title={item.file.name} noWrap>{item.file.name}</Typography>
              <Typography variant="caption" color={item.status === 'failed' ? 'error.main' : 'text.secondary'} title={item.message ?? item.relativePath} noWrap>
                {item.relativePath ? `${item.relativePath.split('/').slice(0, -1).join('/')} · ` : ''}{formatBytes(item.file.size)} · {statusLabel(item)}
              </Typography>
            </Box>
            {item.status === 'uploading' && <LinearProgress sx={{ width: 64, flexShrink: 0 }} />}
            <Tooltip title="Remove from selection"><span><IconButton size="small" aria-label={`Remove ${item.file.name}`} disabled={uploading} onClick={() => setItems(current => current.filter(selected => selected.id !== item.id))}><DocumentActionIcon name="close" /></IconButton></span></Tooltip>
          </Paper>)}
        </Stack>
      </>}
    </DialogContent>
    <DialogActions sx={{ px: 2.5, py: 1.5, justifyContent: 'space-between', flexWrap: 'wrap', gap: 1 }}>
      <Typography variant="caption" color="text.secondary">{items.length ? `${items.length} selected · ${formatBytes(totalSize)}` : 'Choose files or a folder to begin.'}</Typography>
      <Stack direction="row" spacing={1}>
        <Button onClick={close} disabled={uploading}>{hasResults ? 'Close' : 'Cancel'}</Button>
        <Button variant="contained" startIcon={uploading ? undefined : <DocumentActionIcon name="upload" />} disabled={!eligible.length || uploading} onClick={() => void upload()}>
          {uploading ? 'Uploading…' : items.some(item => item.status === 'failed') ? 'Retry failed' : 'Upload'}
        </Button>
      </Stack>
    </DialogActions>
  </Dialog>
}
