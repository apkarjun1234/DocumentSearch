import { useEffect, useState } from 'react'
import { Box, Button, Skeleton, Stack, Typography } from '@mui/material'
import { request } from '../documents/api'
import { SectionTitle } from './DashboardVisuals'

type Activity = { id: string; description: string; document_name: string | null; status: string; created_at: string }

export function RecentActivity({ refreshKey, onViewAll }: { refreshKey: number; onViewAll: () => void }) {
  const [items, setItems] = useState<Activity[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    request<{ items: Activity[] }>('/api/v1/audit-logs?page=1&page_size=5', { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) { setItems(result.items); setFailed(false) } })
      .catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [refreshKey, retry])

  return <Box component="section" aria-label="Recent activity">
    <SectionTitle title="Recent activity" detail="Latest recorded events" action={<Button size="small" onClick={onViewAll}>View all</Button>} />
    {failed ? <Box><Typography variant="body2" color="text.secondary">Recent activity is unavailable.</Typography><Button size="small" onClick={() => setRetry(value => value + 1)}>Retry</Button></Box>
      : items === null ? <Stack spacing={1} aria-label="Loading recent activity">{[0, 1, 2].map(index => <Skeleton key={index} height={40} />)}</Stack>
        : items.length === 0 ? <Typography variant="body2" color="text.secondary">No activity recorded yet.</Typography>
          : <Box component="ul" sx={{ listStyle: 'none', p: 0, m: 0 }}>{items.map(item => {
            const time = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(item.created_at) ? item.created_at : `${item.created_at}Z`)
            return <Box component="li" key={item.id} sx={{ display: 'flex', flexDirection: { xs: 'column', sm: 'row' }, alignItems: { xs: 'flex-start', sm: 'center' }, justifyContent: 'space-between', gap: { xs: 0.25, sm: 2 }, py: 1, minWidth: 0, borderBottom: 1, borderColor: 'divider', '&:last-child': { borderBottom: 0, pb: 0 } }}>
              <Box sx={{ minWidth: 0 }}>
                <Typography variant="body2" fontWeight={600} noWrap title={item.description}>{item.description}</Typography>
                {item.document_name && <Typography variant="caption" color="text.secondary" display="block" noWrap title={item.document_name}>{item.document_name}</Typography>}
              </Box>
              <Typography variant="caption" color="text.secondary" sx={{ flexShrink: 0 }}>{Number.isNaN(time.getTime()) ? 'Time unavailable' : time.toLocaleString()}{item.status === 'failed' ? ' · Failed' : item.status === 'skipped' ? ' · Skipped' : ''}</Typography>
            </Box>
          })}</Box>}
  </Box>
}
