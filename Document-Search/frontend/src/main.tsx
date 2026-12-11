import { CssBaseline, ThemeProvider } from '@mui/material'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { appTheme } from './theme'
import { SnackbarProvider } from './components/snackbar/SnackbarProvider'

createRoot(document.getElementById('root')!).render(
  <ThemeProvider theme={appTheme}>
    <CssBaseline />
    <SnackbarProvider><App /></SnackbarProvider>
  </ThemeProvider>,
)
