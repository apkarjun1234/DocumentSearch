import { Box } from '@mui/material'

const formats: Record<string, { symbol: string; color: string; background: string }> = {
  html: { symbol: '</>', color: '#087a2c', background: '#dcf3e3' },
  htm: { symbol: '</>', color: '#087a2c', background: '#dcf3e3' },
  xml: { symbol: '</>', color: '#087a2c', background: '#dcf3e3' },
  json: { symbol: '{ }', color: '#8b36f5', background: '#f0e5ff' },
  md: { symbol: 'M↓', color: '#174e49', background: '#e7efed' },
  markdown: { symbol: 'M↓', color: '#174e49', background: '#e7efed' },
  pdf: { symbol: 'PDF', color: '#e53935', background: '#fde8e7' },
  docx: { symbol: 'W', color: '#2563b7', background: '#e5efff' },
  txt: { symbol: '≡', color: '#53697b', background: '#eaf0f4' },
  xlsx: { symbol: 'X', color: '#198049', background: '#e0f2e7' },
  csv: { symbol: '▦', color: '#198049', background: '#e0f2e7' },
  tsv: { symbol: '▦', color: '#198049', background: '#e0f2e7' },
  pptx: { symbol: 'P', color: '#cc5b2f', background: '#fff0e9' },
}

export function DocumentFormatBadge({ format }: { format: string }) {
  const style = formats[format.toLowerCase()] ?? { symbol: '≡', color: '#53697b', background: '#eaf0f4' }
  return <Box className="format-badge" aria-hidden="true" sx={{ '--format-color': style.color, '--format-background': style.background }}>
    <Box className="format-badge-symbol">{style.symbol}</Box>
    <Box className="format-badge-label">{format.toUpperCase()}</Box>
  </Box>
}
