import { Box, Button, Dialog, DialogActions, DialogContent, DialogTitle } from '@mui/material'

type PreviewDocument = { id: string; name: string; format: string }

export function DocumentPreviewDialog({ document, page, onClose, showOpenButton = false }: {
  document: PreviewDocument | null
  page?: number | null
  onClose: () => void
  showOpenButton?: boolean
}) {
  const url = document ? `/api/v1/documents/${document.id}/preview` : ''
  const source = document?.format === 'pdf' && page ? `${url}#page=${page}` : url
  return <Dialog open={document !== null} onClose={onClose} fullWidth maxWidth="md">
    {document && <><DialogTitle>{document.name}</DialogTitle>
      <DialogContent dividers sx={{ p: 0 }}>
        <Box component="iframe" title={`Preview of ${document.name}`} src={source}
          sx={{ width: '100%', height: '65dvh', border: 0, display: 'block' }} />
      </DialogContent>
      <DialogActions>
        {showOpenButton && <Button href={url} target="_blank" rel="noreferrer">Open preview</Button>}
        <Button onClick={onClose}>Close</Button>
      </DialogActions>
    </>}
  </Dialog>
}
