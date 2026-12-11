import { alpha, createTheme } from '@mui/material/styles'

const palette = {
  primary: '#004C22', primaryLight: '#166534', secondary: '#AC3400',
  background: '#FAF9F6', paper: '#FFFFFF', surface: '#F4F3F1',
  text: '#1A1C1A', muted: '#404940', border: '#BFC9BD',
  success: '#166534', error: '#BA1A1A', successSurface: '#DCFCE7',
  errorSurface: '#FFDAD6', highlight: '#FFD8CC',
}
const heading = '"Plus Jakarta Sans", "Segoe UI", sans-serif'
const body = '"Commissioner", "Segoe UI", sans-serif'

export const appTheme = createTheme({
  palette: {
    primary: { main: palette.primary, light: palette.primaryLight, contrastText: palette.paper },
    secondary: { main: palette.secondary, contrastText: palette.paper },
    success: { main: palette.success }, error: { main: palette.error },
    background: { default: palette.background, paper: palette.paper },
    text: { primary: palette.text, secondary: palette.muted }, divider: palette.border,
    action: { hover: palette.surface },
  },
  shape: { borderRadius: 8 },
  typography: {
    fontFamily: body, fontSize: 14,
    h4: { fontFamily: heading, fontSize: 'clamp(1.375rem, 2vw, 1.55rem)', lineHeight: 1.3, fontWeight: 700, letterSpacing: '-0.025em' },
    h6: { fontFamily: heading, fontSize: '1rem', fontWeight: 700 },
    subtitle1: { fontFamily: heading, fontSize: '0.9375rem', fontWeight: 700 },
    body1: { fontSize: '0.875rem' },
    body2: { fontSize: '0.8125rem' },
    button: { fontWeight: 600, textTransform: 'none' },
  },
  components: {
    MuiCssBaseline: { styleOverrides: {
      ':root': { '--docuvault-mono': '"Red Hat Mono", ui-monospace, Consolas, monospace', '--dv-brand': palette.primary, '--dv-accent': palette.secondary, '--dv-canvas': palette.background, '--dv-paper': palette.paper, '--dv-surface': palette.surface, '--dv-text': palette.text, '--dv-muted': palette.muted, '--dv-border': palette.border, '--dv-heading': heading, '--dv-body': body },
      html: { scrollbarGutter: 'stable' },
      body: { fontVariantNumeric: 'tabular-nums' },
      mark: { backgroundColor: palette.highlight, color: palette.text, borderRadius: 3, padding: '0 2px' },
      '@media (prefers-reduced-motion: reduce)': { '*, *::before, *::after': { scrollBehavior: 'auto !important', animationDuration: '0.01ms !important', transitionDuration: '0.01ms !important' } },
    } },
    MuiButton: { defaultProps: { disableElevation: true }, styleOverrides: {
      root: { minHeight: 40, paddingInline: 16, borderRadius: 10, whiteSpace: 'nowrap', transition: 'background-color 160ms ease-out, border-color 160ms ease-out, box-shadow 160ms ease-out', '&.Mui-focusVisible': { outline: `2px solid ${palette.primary}`, outlineOffset: 2 } },
      outlined: { backgroundColor: palette.paper, borderColor: palette.border },
    } },
    MuiIconButton: { styleOverrides: { root: {
      borderRadius: 8, width: 40, height: 40,
      '&.Mui-focusVisible': { outline: `2px solid ${palette.primary}`, outlineOffset: 2 },
    } } },
    MuiTab: { styleOverrides: { root: {
      minWidth: 0, textTransform: 'none', fontWeight: 600,
      '&.Mui-focusVisible': { outline: `2px solid ${palette.primary}`, outlineOffset: -2 },
    } } },
    MuiPaper: { styleOverrides: { rounded: { borderRadius: 16 }, outlined: { borderColor: alpha(palette.border, 0.65) } } },
    MuiListItemButton: { styleOverrides: { root: { transition: 'background-color 160ms ease-out, color 160ms ease-out', '&.Mui-focusVisible': { outline: `2px solid ${palette.primary}`, outlineOffset: -2 } } } },
    MuiTableCell: { styleOverrides: {
      root: { borderColor: alpha(palette.border, 0.55), padding: '10px 12px' },
      head: { backgroundColor: palette.surface, color: palette.muted, fontSize: '0.75rem', fontWeight: 700, letterSpacing: '0.035em' },
    } },
    MuiTableRow: { styleOverrides: { root: { '&.MuiTableRow-hover:hover': { backgroundColor: alpha(palette.primary, 0.035) } } } },
    MuiChip: { styleOverrides: { root: { fontWeight: 600, borderRadius: 999 }, colorSuccess: { backgroundColor: palette.successSurface, color: palette.success }, colorError: { backgroundColor: palette.errorSurface, color: palette.error } } },
    MuiMenu: { defaultProps: { disableScrollLock: true } },
    MuiPopover: { defaultProps: { disableScrollLock: true } },
    MuiTooltip: { defaultProps: { arrow: true, enterDelay: 350 }, styleOverrides: { tooltip: { fontSize: '0.75rem', backgroundColor: palette.text }, arrow: { color: palette.text } } },
    MuiSnackbar: { defaultProps: { anchorOrigin: { vertical: 'bottom', horizontal: 'right' } } },
    MuiAlert: { styleOverrides: { message: { minWidth: 0, overflowWrap: 'anywhere' } } },
    MuiDialog: { styleOverrides: { paper: ({ theme }) => ({
      overflowWrap: 'anywhere',
      [theme.breakpoints.down('sm')]: { margin: 12, maxWidth: 'calc(100% - 24px)', maxHeight: 'calc(100% - 24px)', '&.MuiDialog-paperFullWidth': { width: 'calc(100% - 24px)' } },
    }) } },
    MuiDialogTitle: { styleOverrides: { root: { fontFamily: heading, fontWeight: 700 } } },
    MuiDialogActions: { styleOverrides: { root: { flexWrap: 'wrap', rowGap: 8, padding: '12px 20px' } } },
    MuiTextField: { defaultProps: { size: 'small' } },
    MuiOutlinedInput: { styleOverrides: { root: { backgroundColor: palette.paper, borderRadius: 10, '&:hover .MuiOutlinedInput-notchedOutline': { borderColor: palette.primaryLight } } } },
  },
})
