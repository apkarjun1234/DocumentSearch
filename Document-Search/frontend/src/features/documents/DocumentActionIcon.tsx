import { SvgIcon } from '@mui/material'

const paths = {
  preview: 'M12 4.5C7 4.5 2.73 7.61 1 12c1.73 4.39 6 7.5 11 7.5s9.27-3.11 11-7.5c-1.73-4.39-6-7.5-11-7.5zm0 13a5.5 5.5 0 1 1 0-11 5.5 5.5 0 0 1 0 11zm0-9a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z',
  download: 'M11 3h2v10l3.5-3.5L18 11l-6 6-6-6 1.5-1.5L11 13V3zM5 19h14v2H5v-2z',
  retry: 'M17.65 6.35A7.95 7.95 0 0 0 12 4a8 8 0 1 0 7.93 9h-2.02A6 6 0 1 1 12 6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z',
  delete: 'M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM9 9h2v9H9V9zm4 0h2v9h-2V9zm2.5-5-1-1h-5l-1 1H5v2h14V4h-3.5z',
  upload: 'M11 17h2V7l3.5 3.5L18 9l-6-6-6 6 1.5 1.5L11 7v10zM5 19h14v2H5v-2z',
  folder: 'M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2zm10 14H4V8h16v10z',
  back: 'M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.42-1.41L7.83 13H20v-2z',
  run: 'M8 5v14l11-7z',
  clear: 'M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zm3-10h2v9H9V9zm4 0h2v9h-2V9zm2.5-5-1-1h-5l-1 1H5v2h14V4z',
  search: 'M15.5 14h-.79l-.28-.27A6.47 6.47 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zM9.5 14A4.5 4.5 0 1 1 14 9.5 4.5 4.5 0 0 1 9.5 14z',
  filter: 'M3 5h18v2H3V5zm3 6h12v2H6v-2zm4 6h4v2h-4v-2z',
  more: 'M5 11h14v2H5zm7-7 8 8-8 8-1.41-1.41L16.17 13H5v-2h11.17l-5.58-5.59L12 4z',
  open: 'M14 3h7v7h-2V6.41l-9.29 9.3-1.42-1.42L17.59 5H14V3zM5 5h6v2H5v12h12v-6h2v6c0 1.1-.9 2-2 2H5c-1.1 0-2-.9-2-2V7c0-1.1.9-2 2-2z',
  close: 'M18.3 5.7 16.9 4.3 12 9.2 7.1 4.3 5.7 5.7l4.9 4.9-4.9 4.9 1.4 1.4 4.9-4.9 4.9 4.9 1.4-1.4-4.9-4.9z',
  pdf: 'M6 2h9l5 5v15H6V2zm8 2v4h4M8 12h2.2c1.2 0 1.8.7 1.8 1.6s-.6 1.6-1.8 1.6H9v2H8v-5.2zm1 1v1.2h1.1c.6 0 .9-.2.9-.6s-.3-.6-.9-.6H9zm4-1h1.7c1.6 0 2.3 1 2.3 2.6s-.7 2.6-2.3 2.6H13V12zm1 1v3.2h.6c.9 0 1.4-.5 1.4-1.6s-.5-1.6-1.4-1.6H14z',
  chat: 'M4 4h16v12H8l-4 4V4z',
  excel: 'M4 3h16v18H4V3zm2 2v4h4V5H6zm6 0v4h6V5h-6zM6 11v3h4v-3H6zm6 0v3h6v-3h-6zM6 16v3h4v-3H6zm6 0v3h6v-3h-6z',
} as const

export function DocumentActionIcon({ name }: { name: keyof typeof paths }) {
  return <SvgIcon fontSize="small"><path d={paths[name]} /></SvgIcon>
}
