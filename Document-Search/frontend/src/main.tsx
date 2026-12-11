import './styles.css'
import { CssBaseline, ThemeProvider } from '@mui/material'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { AppErrorBoundary } from './components/AppErrorBoundary'
import { BackendAvailability } from './components/BackendAvailability'
import { appTheme } from './theme'
import { SnackbarProvider } from './components/snackbar/SnackbarProvider'

createRoot(document.getElementById('root')!).render(
  <ThemeProvider theme={appTheme}>
    <CssBaseline />
    <SnackbarProvider><AppErrorBoundary><BackendAvailability><App /></BackendAvailability></AppErrorBoundary></SnackbarProvider>
  </ThemeProvider>,
)
