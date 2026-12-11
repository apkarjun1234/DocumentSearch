import { Alert, Button, Snackbar } from '@mui/material'
import { useCallback, useRef, useState, type ReactNode } from 'react'
import { SnackbarContext, type SnackbarMessage } from './context'

export function SnackbarProvider({ children }: { children: ReactNode }) {
  const nextId = useRef(0)
  const [notice, setNotice] = useState<(SnackbarMessage & { id: number }) | null>(null)
  const showSnackbar = useCallback((message: SnackbarMessage) => {
    setNotice({ ...message, id: ++nextId.current })
  }, [])

  return <SnackbarContext.Provider value={showSnackbar}>
    {children}
    <Snackbar key={notice?.id} open={notice !== null} autoHideDuration={5000}
      anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      onClose={(_, reason) => { if (reason !== 'clickaway') setNotice(null) }}>
      {notice ? <Alert variant="filled" severity={notice.severity ?? 'info'} onClose={() => setNotice(null)}>
        {notice.message}
        {notice.action && <Button color="inherit" size="small" onClick={() => {
          notice.action?.onClick()
          setNotice(null)
        }}>{notice.action.label}</Button>}
      </Alert> : undefined}
    </Snackbar>
  </SnackbarContext.Provider>
}
