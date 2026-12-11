import { SvgIcon } from '@mui/material'

const paths = {
  preview: 'M12 4.5C7 4.5 2.73 7.61 1 12c1.73 4.39 6 7.5 11 7.5s9.27-3.11 11-7.5c-1.73-4.39-6-7.5-11-7.5zm0 13a5.5 5.5 0 1 1 0-11 5.5 5.5 0 0 1 0 11zm0-9a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z',
  download: 'M11 3h2v10l3.5-3.5L18 11l-6 6-6-6 1.5-1.5L11 13V3zM5 19h14v2H5v-2z',
  retry: 'M17.65 6.35A7.95 7.95 0 0 0 12 4a8 8 0 1 0 7.93 9h-2.02A6 6 0 1 1 12 6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z',
  delete: 'M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM9 9h2v9H9V9zm4 0h2v9h-2V9zm2.5-5-1-1h-5l-1 1H5v2h14V4h-3.5z',
  upload: 'M11 17h2V7l3.5 3.5L18 9l-6-6-6 6 1.5 1.5L11 7v10zM5 19h14v2H5v-2z',
  folder: 'M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2zm10 14H4V8h16v10z',
} as const

export function DocumentActionIcon({ name }: { name: keyof typeof paths }) {
  return <SvgIcon fontSize="small"><path d={paths[name]} /></SvgIcon>
}
