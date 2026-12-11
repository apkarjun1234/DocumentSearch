import { Box } from '@mui/material'

export function DocumentFormatBadge({ format }: { format: string }) {
  return <Box className="format-badge" aria-hidden="true" sx={{
    flexShrink: 0, minWidth: 42, height: 42, display: 'grid', placeItems: 'center',
    bgcolor: 'action.hover', color: 'primary.main', borderRadius: 1,
    fontSize: '0.625rem', fontWeight: 700, fontFamily: 'var(--docuvault-mono)',
  }}>{format.toUpperCase()}</Box>
}
