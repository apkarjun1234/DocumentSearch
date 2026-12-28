import { Box, Paper, Stack, SvgIcon, Typography, useTheme } from '@mui/material'
import type { ReactNode } from 'react'

export type DashboardIconName = 'documents' | 'storage' | 'today' | 'month' | 'folders' | 'recent' | 'processing' | 'failed'

const iconPaths: Record<DashboardIconName, string> = {
  documents: 'M6 2h9l5 5v15H6V2zm8 1.5V8h4.5M8 12h8v1.6H8zm0 4h8v1.6H8z',
  storage: 'M4 4h16v5H4zm0 7h16v9H4zm3 2v5h2v-5zm4 0v5h2v-5z',
  today: 'M7 2v2H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-2V2h-2v2H9V2zm12 7H5v10h14z',
  month: 'M4 4h16v16H4zm2 4v10h12V8zm2 2h2v2H8zm4 0h2v2h-2zm4 0h2v2h-2z',
  folders: 'M10 4H3a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h18a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-9zm11 14H3V8h18z',
  recent: 'M12 3a9 9 0 1 0 8.94 10h-2.02A7 7 0 1 1 12 5a6.96 6.96 0 0 1 4.95 2.05L14 10h7V3l-2.63 2.63A8.96 8.96 0 0 0 12 3zm-1 4v6l5 3 .99-1.64L13 12V7z',
  processing: 'M12 3a9 9 0 1 0 9 9h-2a7 7 0 1 1-7-7zm0 4a5 5 0 1 0 5 5h-2a3 3 0 1 1-3-3z',
  failed: 'M12 2 1 21h22L12 2zm0 5 6.5 12h-13zM11 10v5h2v-5zm0 6v2h2v-2z',
}

export function DashboardIcon({ name }: { name: DashboardIconName }) {
  return <SvgIcon fontSize="small" aria-hidden="true"><path d={iconPaths[name]} /></SvgIcon>
}

export function DashboardMetric({ label, value, detail, icon, accent }: {
  label: string
  value: string
  detail: string
  icon: DashboardIconName
  accent?: 'success' | 'warning' | 'error'
}) {
  const theme = useTheme()
  const color = accent === 'error' ? theme.palette.error.main : accent === 'warning' ? theme.palette.warning.main : theme.palette.primary.main
  const bg = accent === 'error' ? theme.palette.error.light : accent === 'warning' ? theme.palette.warning.light : theme.palette.success.light
  return <Paper variant="outlined" sx={{ minWidth: 0, p: 1.75, height: '100%', borderRadius: 2.5, display: 'flex', alignItems: 'flex-start', gap: 1.25 }}>
    <Box sx={{ width: 38, height: 38, borderRadius: 1.5, flexShrink: 0, bgcolor: bg, color, display: 'grid', placeItems: 'center' }}><DashboardIcon name={icon} /></Box>
    <Box sx={{ minWidth: 0 }}>
      <Typography variant="caption" color="text.secondary" display="block">{label}</Typography>
      <Typography variant="h6" sx={{ fontSize: '1.35rem', lineHeight: 1.25, mt: 0.2 }}>{value}</Typography>
      <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.3 }}>{detail}</Typography>
    </Box>
  </Paper>
}

export function SectionTitle({ title, detail, action }: { title: string; detail?: string; action?: ReactNode }) {
  return <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1} sx={{ mb: 1.5, minWidth: 0 }}>
    <Box sx={{ minWidth: 0 }}><Typography component="h2" variant="subtitle1">{title}</Typography>{detail && <Typography variant="caption" color="text.secondary">{detail}</Typography>}</Box>
    {action}
  </Stack>
}

export type UploadPoint = { date: string; count: number }
export type FormatMetric = { format: string; count: number; size_bytes: number }

function shortDate(value: string, withMonth: boolean) {
  const date = new Date(`${value}T00:00:00Z`)
  return new Intl.DateTimeFormat('en-GB', withMonth ? { day: '2-digit', month: 'short', timeZone: 'UTC' } : { day: '2-digit', timeZone: 'UTC' }).format(date)
}

export function UploadActivityChart({ data }: { data: UploadPoint[] }) {
  const theme = useTheme()
  const width = 600
  const height = 180
  const left = 24
  const right = 20
  const top = 16
  const bottom = 28
  const max = Math.max(1, ...data.map(point => point.count))
  const plotWidth = width - left - right
  const plotHeight = height - top - bottom
  const point = (index: number, count: number) => ({
    x: left + (data.length > 1 ? index * plotWidth / (data.length - 1) : plotWidth / 2),
    y: top + plotHeight - count / max * plotHeight,
  })
  const points = data.map((item, index) => ({ ...point(index, item.count), ...item }))
  const polyline = points.map(item => `${item.x},${item.y}`).join(' ')
  const area = points.length ? `M ${points[0].x} ${height - bottom} L ${points.map(item => `${item.x} ${item.y}`).join(' L ')} L ${points.at(-1)!.x} ${height - bottom} Z` : ''
  const labels = data.length > 14 ? data.filter((_, index) => index % 5 === 0 || index === data.length - 1) : data
  return <Box sx={{ width: '100%', minWidth: 0 }}>
    {data.length === 0 ? <Typography color="text.secondary" variant="body2">No upload activity for this period.</Typography> : <Box component="svg" role="img" aria-label="Daily document uploads" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" sx={{ width: '100%', height: { xs: 150, sm: 185 }, overflow: 'visible' }}>
      {[0, 0.5, 1].map(ratio => {
        const y = top + plotHeight * ratio
        return <g key={ratio}><line x1={left} x2={width - right} y1={y} y2={y} stroke={theme.palette.divider} strokeDasharray="3 5" /><text x={2} y={y + 4} fill={theme.palette.text.secondary} fontSize="11">{Math.round(max * (1 - ratio))}</text></g>
      })}
      <path d={area} fill={theme.palette.primary.main} opacity="0.09" />
      <polyline points={polyline} fill="none" stroke={theme.palette.primary.main} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      {points.map(item => <circle key={item.date} cx={item.x} cy={item.y} r="3.5" fill={theme.palette.background.paper} stroke={theme.palette.primary.main} strokeWidth="2"><title>{`${shortDate(item.date, true)}: ${item.count} uploads`}</title></circle>)}
      {labels.map(item => {
        const index = data.findIndex(entry => entry.date === item.date)
        const x = point(index, item.count).x
        return <text key={item.date} x={x} y={height - 5} textAnchor="middle" fill={theme.palette.text.secondary} fontSize="11">{shortDate(item.date, data.length <= 14)}</text>
      })}
    </Box>}
  </Box>
}

export function FormatDistribution({ data, total }: { data: FormatMetric[]; total: number }) {
  const theme = useTheme()
  const colors = [theme.palette.primary.main, theme.palette.secondary.main, theme.palette.success.main, theme.palette.info.main, theme.palette.warning.main, theme.palette.error.main, theme.palette.text.secondary]
  let cursor = 0
  const stops = data.map((item, index) => {
    const start = cursor
    cursor += total ? item.count / total * 100 : 0
    return `${colors[index % colors.length]} ${start}% ${cursor}%`
  })
  const gradient = stops.length ? `conic-gradient(${stops.join(', ')})` : theme.palette.divider
  return <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2.5} alignItems="center">
    <Box sx={{ width: 136, height: 136, flexShrink: 0, borderRadius: '50%', display: 'grid', placeItems: 'center', background: gradient, position: 'relative', '&::before': { content: '""', position: 'absolute', inset: 16, borderRadius: '50%', bgcolor: 'background.paper' } }}>
      <Box sx={{ zIndex: 1, textAlign: 'center' }}><Typography variant="h6">{total}</Typography><Typography variant="caption" color="text.secondary">documents</Typography></Box>
    </Box>
    <Stack spacing={0.65} sx={{ minWidth: 0, width: '100%' }}>
      {data.length === 0 ? <Typography color="text.secondary" variant="body2">No document types yet.</Typography> : data.map((item, index) => <Stack key={item.format} direction="row" alignItems="center" spacing={0.8} sx={{ minWidth: 0 }}>
        <Box sx={{ width: 9, height: 9, borderRadius: '50%', flexShrink: 0, bgcolor: colors[index % colors.length] }} />
        <Typography variant="body2" sx={{ textTransform: 'uppercase', width: 54, flexShrink: 0 }}>{item.format}</Typography>
        <Box sx={{ flex: 1, minWidth: 20, height: 5, bgcolor: 'action.hover', borderRadius: 999, overflow: 'hidden' }}><Box sx={{ width: `${total ? item.count / total * 100 : 0}%`, height: '100%', bgcolor: colors[index % colors.length] }} /></Box>
        <Typography variant="caption" color="text.secondary" sx={{ width: 58, textAlign: 'right', flexShrink: 0 }}>{item.count} · {total ? Math.round(item.count / total * 100) : 0}%</Typography>
      </Stack>)}
    </Stack>
  </Stack>
}

export function StorageByType({ data, totalBytes }: { data: FormatMetric[]; totalBytes: number }) {
  const theme = useTheme()
  const colors = [theme.palette.primary.main, theme.palette.secondary.main, theme.palette.success.main, theme.palette.info.main, theme.palette.warning.main, theme.palette.error.main, theme.palette.text.secondary]
  if (!totalBytes) return <Typography variant="body2" color="text.secondary">Storage usage will appear as documents are added.</Typography>
  return <Stack spacing={1}>
    <Box sx={{ display: 'flex', width: '100%', height: 8, overflow: 'hidden', bgcolor: 'action.hover', borderRadius: 999 }}>
      {data.map((item, index) => <Box key={item.format} sx={{ width: `${item.size_bytes / totalBytes * 100}%`, bgcolor: colors[index % colors.length] }} />)}
    </Box>
    {data.slice(0, 5).map((item, index) => <Stack key={item.format} direction="row" justifyContent="space-between" spacing={1}>
      <Typography variant="body2" color="text.secondary" sx={{ textTransform: 'uppercase' }}>{item.format}</Typography>
      <Typography variant="body2" fontWeight={600}>{formatSize(item.size_bytes)}</Typography>
      <Typography variant="caption" color="text.secondary">{totalBytes ? Math.round(item.size_bytes / totalBytes * 100) : 0}%</Typography>
      <Box sx={{ width: 5, height: 5, bgcolor: colors[index % colors.length], borderRadius: '50%', alignSelf: 'center' }} />
    </Stack>)}
  </Stack>
}

export function formatSize(value: number) {
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  if (value < 1024 * 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`
  return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`
}
