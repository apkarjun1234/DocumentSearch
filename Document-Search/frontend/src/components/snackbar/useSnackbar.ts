import { useContext } from 'react'
import { SnackbarContext } from './context'

export function useSnackbar() {
  const showSnackbar = useContext(SnackbarContext)
  if (!showSnackbar) throw new Error('useSnackbar must be used within SnackbarProvider')
  return showSnackbar
}
