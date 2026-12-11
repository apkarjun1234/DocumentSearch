import { alpha, createTheme } from '@mui/material/styles'

const primary = '#244bb5'
const divider = '#dbe3ef'

export const appTheme = createTheme({
  palette: {
    primary: { main: primary },
    background: { default: '#f5f7fb', paper: '#ffffff' },
    text: { primary: '#17243a', secondary: '#51627b' },
    divider,
  },
  shape: { borderRadius: 10 },
  typography: {
    fontFamily: '"Segoe UI", system-ui, sans-serif',
    h4: { fontSize: 'clamp(1.6rem, 3vw, 2.125rem)', fontWeight: 700, letterSpacing: '-0.035em' },
    h6: { fontWeight: 650 },
    button: { fontWeight: 650, textTransform: 'none' },
  },
  components: {
    MuiCssBaseline: {
      styleOverrides: { html: { scrollbarGutter: 'stable' } },
    },
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: { minHeight: 40, paddingInline: 14, whiteSpace: 'nowrap' },
        outlined: { backgroundColor: '#fff', borderColor: divider },
      },
    },
    MuiIconButton: {
      styleOverrides: {
        root: {
          borderRadius: 8,
          width: 40,
          height: 40,
          '&.Mui-focusVisible': { outline: `2px solid ${primary}`, outlineOffset: 2 },
        },
      },
    },
    MuiTab: {
      styleOverrides: { root: { minWidth: 0, textTransform: 'none', fontWeight: 650 } },
    },
    MuiTableCell: {
      styleOverrides: {
        head: { backgroundColor: '#f8faff', color: '#51627b', fontWeight: 650 },
      },
    },
    MuiTableRow: {
      styleOverrides: { root: { '&.MuiTableRow-hover:hover': { backgroundColor: alpha(primary, 0.035) } } },
    },
    MuiTooltip: {
      defaultProps: { arrow: true, enterDelay: 350 },
      styleOverrides: { tooltip: { fontSize: '0.75rem', backgroundColor: '#22324a' }, arrow: { color: '#22324a' } },
    },
    MuiSnackbar: {
      defaultProps: { anchorOrigin: { vertical: 'bottom', horizontal: 'right' } },
    },
    MuiAlert: {
      styleOverrides: { message: { minWidth: 0, overflowWrap: 'anywhere' } },
    },
    MuiDialog: {
      styleOverrides: {
        paper: ({ theme }) => ({
          overflowWrap: 'anywhere',
          [theme.breakpoints.down('sm')]: {
            margin: 12,
            maxWidth: 'calc(100% - 24px)',
            maxHeight: 'calc(100% - 24px)',
            '&.MuiDialog-paperFullWidth': { width: 'calc(100% - 24px)' },
          },
        }),
      },
    },
    MuiDialogActions: {
      styleOverrides: { root: { flexWrap: 'wrap', rowGap: 8 } },
    },
  },
})
