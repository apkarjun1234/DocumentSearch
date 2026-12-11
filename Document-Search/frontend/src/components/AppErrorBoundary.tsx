import { Button, Container, Paper, Stack, Typography } from '@mui/material'
import { Component, type ErrorInfo, type ReactNode } from 'react'

type Props = { children: ReactNode }
type State = { failed: boolean }

export class AppErrorBoundary extends Component<Props, State> {
  state: State = { failed: false }

  static getDerivedStateFromError(): State { return { failed: true } }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Unexpected application error', error, info.componentStack)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return <Container component="main" maxWidth="sm" sx={{ py: { xs: 6, md: 10 }, px: 2 }}>
      <Paper className="workspace-card" variant="outlined" sx={{ p: { xs: 3, sm: 5 }, textAlign: 'center' }}>
        <Stack spacing={2} alignItems="center">
          <Typography color="error" variant="overline" fontWeight={700}>Application error</Typography>
          <Typography component="h1" variant="h4">Something went wrong</Typography>
          <Typography color="text.secondary">The application could not display this page. Please try again.</Typography>
          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap justifyContent="center">
            <Button variant="contained" onClick={() => window.location.reload()}>Reload page</Button>
            <Button href="/dashboard">Go to dashboard</Button>
          </Stack>
        </Stack>
      </Paper>
    </Container>
  }
}
