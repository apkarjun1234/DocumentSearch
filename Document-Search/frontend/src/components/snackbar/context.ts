import { createContext } from 'react'
import type { AlertColor } from '@mui/material'

export type SnackbarMessage = {
  message: string
  severity?: AlertColor
  action?: { label: string; onClick: () => void }
}

export const SnackbarContext = createContext<((message: SnackbarMessage) => void) | null>(null)
