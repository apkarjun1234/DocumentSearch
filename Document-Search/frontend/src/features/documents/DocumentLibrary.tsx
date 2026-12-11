import {
  Box, Button, Chip, Container, Dialog, DialogActions, DialogContent,
  DialogTitle, IconButton, LinearProgress, Paper, Stack, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, Tooltip, Typography,
} from '@mui/material'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ACCEPTED_FILE_TYPES, documentsUrl, request, SUPPORTED_FORMAT_LABEL, type DocumentInfo } from './api'
import { importDirectory, type ImportSummary } from './directoryImport'
import { DocumentActionIcon } from './DocumentActionIcon'
import { useSnackbar } from '../../components/snackbar/useSnackbar'
import { DocumentPreviewDialog } from '../../components/DocumentPreviewDialog'

const statusLabels = {
  queued: 'Queued',
  processing: 'Processing',
  ready: 'Ready',
  failed: 'Failed',
} as const

const stageLabels = {
  extracting: 'Extracting text',
  chunking: 'Splitting into chunks',
  embedding: 'Generating embeddings',
  indexing: 'Writing to OpenSearch',
} as const

const columnWidths = [272, 96, 210, 168]
const tableMinWidth = columnWidths.reduce((total, width) => total + width, 0)

function fileSize(size: number) {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

export function DocumentLibrary() {
  const showSnackbar = useSnackbar()
  const uploadInput = useRef<HTMLInputElement>(null)
  const folderInput = useRef<HTMLInputElement>(null)
  const lastLoadError = useRef('')
  const [documents, setDocuments] = useState<DocumentInfo[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [report, setReport] = useState<ImportSummary | null>(null)
  const [reportKind, setReportKind] = useState<'folder' | 'files'>('folder')
  const [showImportDetails, setShowImportDetails] = useState(false)
  const [importProgress, setImportProgress] = useState<{ completed: number; total: number } | null>(null)
  const [preview, setPreview] = useState<DocumentInfo | null>(null)
  const [remove, setRemove] = useState<DocumentInfo | null>(null)

  const refresh = useCallback(async (signal?: AbortSignal) => {
    try {
      const latest = await request<DocumentInfo[]>(documentsUrl, { signal })
      if (!signal?.aborted) {
        setDocuments(latest)
        setLoadError('')
        lastLoadError.current = ''
      }
    } catch (error) {
      if (signal?.aborted) return
      const text = (error as Error).message
      setLoadError(text)
      if (text !== lastLoadError.current) {
        lastLoadError.current = text
        showSnackbar({ message: text, severity: 'error' })
      }
    }
  }, [showSnackbar])

  useEffect(() => {
    const controller = new AbortController()
    async function run() {
      await refresh(controller.signal)
    }
    void run()
    return () => controller.abort()
  }, [refresh])

  const processing = documents?.some(row => ['queued', 'processing'].includes(row.status))
  useEffect(() => {
    if (!processing || busy) return
    const controller = new AbortController()
    let timer: number
    async function poll() {
      await refresh(controller.signal)
      if (!controller.signal.aborted) timer = window.setTimeout(() => void poll(), 1500)
    }
    timer = window.setTimeout(() => void poll(), 1500)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [busy, processing, refresh])

  async function act(action: () => Promise<unknown>) {
    setBusy(true)
    try {
      await action()
    } catch (error) {
      showSnackbar({ severity: 'error', message: (error as Error).message })
    } finally {
      await refresh()
      setBusy(false)
    }
  }

  function selectFolder() {
    const input = folderInput.current
    if (!input || !('webkitdirectory' in input)) {
      showSnackbar({ severity: 'info', message: 'This browser does not support folder selection. Upload files individually.' })
      return
    }
    input.click()
  }

  function importFiles(files: File[], kind: 'folder' | 'files' = 'folder') {
    if (!files.length) {
      showSnackbar({ severity: 'info', message: `The selected folder contains no supported files (${SUPPORTED_FORMAT_LABEL}).` })
      return
    }
    setImportProgress({ completed: 0, total: files.length })
    void act(async () => {
      try {
        const summary = await importDirectory(files, completed =>
          setImportProgress({ completed, total: files.length }), kind === 'folder')
        setReport(summary)
        setReportKind(kind)
        showSnackbar({
          severity: summary.failed ? 'warning' : 'success',
          message: `${kind === 'folder' ? 'Folder upload' : 'Upload'} complete. ${summary.accepted.length} accepted, ${summary.skipped} skipped, ${summary.failed} failed to upload.`,
          action: { label: 'Details', onClick: () => setShowImportDetails(true) },
        })
      } finally {
        setImportProgress(null)
      }
    })
  }

  const importedIds = new Set(report?.accepted)
  const imported = documents?.filter(document => importedIds.has(document.id)) ?? []
  const readyImports = imported.filter(document => document.status === 'ready').length
  const failedImports = imported.filter(document => document.status === 'failed')
  const importMessage = report && (
    `${report.accepted.length} accepted, ${report.skipped} skipped, ${report.failed} failed to upload.`
  )

  return (
    <Container maxWidth="lg" sx={{ py: { xs: 3, md: 5 } }}>
      <Stack spacing={2.5}>
        <Stack direction={{ xs: 'column', sm: 'row' }} useFlexGap flexWrap="wrap" gap={2}
          justifyContent="space-between" alignItems={{ xs: 'stretch', sm: 'flex-start' }}>
          <Box>
            <Typography component="h1" variant="h4">Documents</Typography>
            <Typography color="text.secondary">Supported formats: {SUPPORTED_FORMAT_LABEL}</Typography>
          </Box>
          <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap" alignItems="center">
            <Button variant="contained" startIcon={<DocumentActionIcon name="upload" />}
              disabled={busy} onClick={() => uploadInput.current?.click()}>
              Upload documents
            </Button>
            <input
              ref={uploadInput} type="file" hidden multiple accept={ACCEPTED_FILE_TYPES}
              onChange={event => {
                const files = Array.from(event.target.files ?? [])
                event.target.value = ''
                if (files.length) importFiles(files, 'files')
              }}
            />
            <Button variant="outlined" startIcon={<DocumentActionIcon name="folder" />}
              disabled={busy} onClick={selectFolder}>
              Import directory
            </Button>
            <input
              ref={folderInput} type="file" hidden webkitdirectory="" multiple
              onChange={event => {
                const files = Array.from(event.target.files ?? [])
                event.target.value = ''
                importFiles(files)
              }}
            />
          </Stack>
        </Stack>

        {importProgress && (
          <Stack spacing={1}>
            <Typography role="status">Importing files: {importProgress.completed} of {importProgress.total} checked.</Typography>
            <LinearProgress variant="determinate" aria-label="Import progress"
              value={100 * importProgress.completed / importProgress.total} />
          </Stack>
        )}
        {!importProgress && (busy || (documents === null && !loadError)) && (
          <LinearProgress aria-label={busy ? 'Updating documents' : 'Loading documents'} />
        )}
        {loadError && (
          <Box><Button onClick={() => {
            lastLoadError.current = ''
            void refresh()
          }}>Reload documents</Button></Box>
        )}
        {documents?.length === 0 && (
          <Paper variant="outlined" sx={{ p: 4 }}>
            <Typography>No documents yet. Upload a file or choose a folder to import.</Typography>
          </Paper>
        )}
        {!!documents?.length && (
          <TableContainer component={Paper} variant="outlined" role="region"
            aria-label="Document table" tabIndex={0} sx={{ maxWidth: '100%', overflowX: 'auto' }}>
            <Table aria-label="Document library" sx={{ tableLayout: 'fixed', minWidth: tableMinWidth }}>
              <colgroup>
                {columnWidths.map((width, index) => <col key={index} style={{ width }} />)}
              </colgroup>
              <TableHead>
                <TableRow>
                  <TableCell>Document</TableCell>
                  <TableCell>Size</TableCell>
                  <TableCell>Status</TableCell>
                  <TableCell align="center">Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {documents.map(document => (
                  <TableRow key={document.id} hover>
                    <TableCell component="th" scope="row" sx={{ overflowWrap: 'anywhere' }}>
                      {document.name}
                      {document.relative_path && (
                        <Typography variant="body2" color="text.secondary">{document.relative_path}</Typography>
                      )}
                    </TableCell>
                    <TableCell sx={{ whiteSpace: 'nowrap' }}>{fileSize(document.size)}</TableCell>
                    <TableCell sx={{ overflowWrap: 'anywhere' }}>
                      <Chip label={
                        document.status === 'processing' && document.processing_stage
                          ? stageLabels[document.processing_stage]
                          : statusLabels[document.status]
                      } size="small" sx={{ maxWidth: '100%' }}
                        color={document.status === 'ready' ? 'success' : document.status === 'failed' ? 'error' : 'default'} />
                      {document.error && <Typography variant="body2" color="error">{document.error}</Typography>}
                    </TableCell>
                    <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                      <Stack direction="row" spacing={0.5} justifyContent="flex-end">
                        {document.status === 'failed' ? (
                          <Tooltip title="Retry">
                            <span>
                              <IconButton aria-label="Retry" color="primary" disabled={busy} onClick={() => void act(() =>
                                request(`${documentsUrl}/${document.id}/retry`, { method: 'POST' }))}>
                                <DocumentActionIcon name="retry" />
                              </IconButton>
                            </span>
                          </Tooltip>
                        ) : (
                          <Tooltip title="Preview">
                            <span>
                              <IconButton aria-label="Preview" color="primary"
                                disabled={document.status !== 'ready'} onClick={() => setPreview(document)}>
                                <DocumentActionIcon name="preview" />
                              </IconButton>
                            </span>
                          </Tooltip>
                        )}
                        <Tooltip title="Download">
                          <IconButton aria-label="Download" color="primary"
                            href={`${documentsUrl}/${document.id}/download`} download>
                            <DocumentActionIcon name="download" />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Delete">
                          <span>
                            <IconButton aria-label="Delete" color="error" disabled={busy} onClick={() => setRemove(document)}>
                              <DocumentActionIcon name="delete" />
                            </IconButton>
                          </span>
                        </Tooltip>
                      </Stack>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        )}
      </Stack>

      <Dialog open={showImportDetails} onClose={() => setShowImportDetails(false)} fullWidth maxWidth="sm">
        <DialogTitle>{reportKind === 'folder' ? 'Folder import details' : 'Upload details'}</DialogTitle>
        <DialogContent dividers>
          <Typography>{importMessage}</Typography>
          {!!imported.length && (
            <Typography variant="body2">
              {readyImports} ready, {imported.length - readyImports - failedImports.length} processing, {failedImports.length} failed processing.
            </Typography>
          )}
          {!!(report?.issues.length || failedImports.length) && (
            <ul>
              {report?.issues.map((item, index) => (
                <li key={index}>{item.path} — {item.message}</li>
              ))}
              {failedImports.map(document => (
                <li key={document.id}>{document.relative_path ?? document.name} — {document.error}</li>
              ))}
            </ul>
          )}
        </DialogContent>
        <DialogActions><Button onClick={() => setShowImportDetails(false)}>Close</Button></DialogActions>
      </Dialog>

      <DocumentPreviewDialog document={preview} onClose={() => setPreview(null)} showOpenButton />

      <Dialog open={remove !== null} onClose={() => setRemove(null)}>
        <DialogTitle>Delete document?</DialogTitle>
        <DialogContent>
          <Typography>The managed copy of {remove?.name} will be deleted.</Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setRemove(null)}>Cancel</Button>
          <Button color="error" onClick={() => {
            if (!remove) return
            const id = remove.id
            setRemove(null)
            void act(() => request(`${documentsUrl}/${id}`, { method: 'DELETE' }))
          }}>Delete</Button>
        </DialogActions>
      </Dialog>
    </Container>
  )
}
