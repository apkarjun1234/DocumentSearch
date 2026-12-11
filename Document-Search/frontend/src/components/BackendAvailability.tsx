import { Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material'
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { BACKEND_UNAVAILABLE_EVENT } from '../services/apiFetch'

export function BackendAvailability({ children }: { children: ReactNode }) {
  const [unavailable, setUnavailable] = useState(false)
  const [checking, setChecking] = useState(false)

  const check = useCallback(async (signal?: AbortSignal) => {
    setChecking(true)
    try {
      const response = await fetch('/api/v1/health/live', { signal, cache: 'no-store' })
      if (!signal?.aborted) setUnavailable(!response.ok)
    } catch {
      if (!signal?.aborted) setUnavailable(true)
    } finally {
      if (!signal?.aborted) setChecking(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const onUnavailable = () => setUnavailable(true)
    window.addEventListener(BACKEND_UNAVAILABLE_EVENT, onUnavailable)
    void check(controller.signal)
    return () => { controller.abort(); window.removeEventListener(BACKEND_UNAVAILABLE_EVENT, onUnavailable) }
  }, [check])

  return <>
    <Box sx={{ display: unavailable ? 'none' : 'contents' }}>{children}</Box>
    {unavailable && <Container component="main" maxWidth="sm" sx={{ py: { xs: 6, md: 10 }, px: 2 }}>
      <Paper className="workspace-card" variant="outlined" sx={{ p: { xs: 3, sm: 5 }, textAlign: 'center' }}>
        <Stack spacing={2} alignItems="center">
          <Typography color="error" variant="overline" fontWeight={700}>Service unavailable</Typography>
          <Typography component="h1" variant="h4">Unable to reach the application</Typography>
          <Typography color="text.secondary">The application service is unavailable or encountered an error. Please try again when it is running.</Typography>
          <Button variant="contained" disabled={checking} onClick={() => void check()} startIcon={checking ? <CircularProgress size={16} color="inherit" /> : undefined}>
            {checking ? 'Checking?' : 'Try again'}
          </Button>
        </Stack>
      </Paper>
    </Container>}
  </>
}
