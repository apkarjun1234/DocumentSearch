import { Typography } from '@mui/material'

export function SearchResultsSummary({ total, shown, tookMs, candidateLimitReached }: {
  total: number
  shown: number
  tookMs: number
  candidateLimitReached?: boolean
}) {
  return <div>
    <Typography color="text.secondary">{total} ranked document{total === 1 ? '' : 's'} in the current candidate set · Showing {shown} · {Math.round(tookMs)} ms</Typography>
    {candidateLimitReached && <Typography variant="body2" color="text.secondary">The search candidate limit was reached. Other matching documents may not be shown; refine your search.</Typography>}
  </div>
}
