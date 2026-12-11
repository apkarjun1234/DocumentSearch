import { Box, Container, IconButton, Paper, Stack, Tab, Tabs, Tooltip, Typography, useMediaQuery, useTheme } from '@mui/material'
import { useCallback, useEffect, useRef, useState } from 'react'
import { DocumentPreviewFrame, DocumentPreviewHeader, type PreviewDocument } from '../../components/DocumentPreviewDialog'
import { SearchHistory } from '../history/SearchHistory'
import type { SearchMode } from '../history/api'
import { SearchPage } from './SearchPage'
import { DocumentActionIcon } from '../documents/DocumentActionIcon'

type SearchTab = 'search' | 'history'

function currentTab(): SearchTab {
  return new URLSearchParams(window.location.search).get('tab') === 'history' ? 'history' : 'search'
}

export function SearchWorkspace() {
  const [tab, setTab] = useState<SearchTab>(currentTab)
  const [filtersTarget, setFiltersTarget] = useState<HTMLDivElement | null>(null)
  const [preview, setPreview] = useState<{ document: PreviewDocument; page: number | null } | null>(null)
  const [selectedSearch, setSelectedSearch] = useState<{ query: string; mode: SearchMode; token: string } | null>(null)
  const [historyVersion, setHistoryVersion] = useState(0)
  const timer = useRef<number | undefined>(undefined)
  const panel = useRef<HTMLDivElement>(null)
  const mobile = useMediaQuery(useTheme().breakpoints.down('md'))

  const selectTab = useCallback((next: SearchTab, replace = false) => {
    const url = new URL(window.location.href)
    url.searchParams.set('tab', next)
    if (url.href !== window.location.href) window.history[replace ? 'replaceState' : 'pushState'](null, '', url)
    setTab(next)
  }, [])
  useEffect(() => {
    const syncTab = () => setTab(currentTab())
    const value = new URLSearchParams(window.location.search).get('tab')
    if (value !== 'search' && value !== 'history') selectTab('search', true)
    window.addEventListener('popstate', syncTab)
    return () => window.removeEventListener('popstate', syncTab)
  }, [selectTab])

  const searchComplete = useCallback(() => {
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setHistoryVersion(value => value + 1), 500)
  }, [])
  useEffect(() => () => window.clearTimeout(timer.current), [])
  useEffect(() => {
    if (!preview) return
    panel.current?.focus({ preventScroll: true })
    if (mobile) panel.current?.scrollIntoView({ behavior: 'auto', block: 'start' })
  }, [mobile, preview])

  return <Container className="search-workspace" component="main" maxWidth={false} sx={{ p: 2 }}>
    <Tabs value={tab} onChange={(_, value: SearchTab) => selectTab(value)} aria-label="Search pages"
      sx={{ mb: 2, borderBottom: 1, borderColor: 'divider', '& .MuiTab-root': { minHeight: 48, px: 3 }, '& .Mui-selected': { color: 'primary.main', fontWeight: 700, bgcolor: 'action.hover', borderRadius: '8px 8px 0 0' }, '& .MuiTabs-indicator': { height: 3, borderRadius: 2 } }}>
      <Tab id="search-tab" aria-controls="search-panel" value="search" label="Search" />
      <Tab id="history-tab" aria-controls="history-panel" value="history" label="Search history" />
    </Tabs>
    <Box role="tabpanel" id="search-panel" aria-labelledby="search-tab" hidden={tab !== 'search'} sx={{ minWidth: 0 }}>
      <Box className={preview ? 'grid grid-cols-1 items-start gap-4 md:grid-cols-2' : undefined}>
        <Box sx={{ minWidth: 0 }}>
          <SearchPage key={selectedSearch?.token ?? 'search'} initialSearch={selectedSearch}
            onPreview={(document, page) => setPreview({ document, page })} onSearchComplete={searchComplete} />
        </Box>
        {preview && <Box ref={panel} tabIndex={-1} sx={{ minWidth: 0 }}>
          <Paper className="workspace-card" component="section" variant="outlined" aria-label="Document preview" sx={{ overflow: 'hidden' }}>
            <Stack direction="row" spacing={1.5} alignItems="center" sx={{ p: 2 }}>
              <Box sx={{ minWidth: 0, flex: 1 }}><DocumentPreviewHeader document={preview.document} page={preview.page} /></Box>
              <Tooltip title="Close preview"><IconButton aria-label="Close preview" onClick={() => setPreview(null)}><DocumentActionIcon name="back" /></IconButton></Tooltip>
            </Stack>
            <DocumentPreviewFrame document={preview.document} page={preview.page} />
            <Stack direction="row" justifyContent="flex-end" sx={{ p: 2 }}>
              <Tooltip title="Download"><IconButton aria-label="Download" href={`/api/v1/documents/${preview.document.id}/download`} download><DocumentActionIcon name="download" /></IconButton></Tooltip>
            </Stack>
          </Paper>
        </Box>}
      </Box>
    </Box>
    <Box role="tabpanel" id="history-panel" aria-labelledby="history-tab" hidden={tab !== 'history'} sx={{ minWidth: 0 }}>
      <Stack spacing={2}>
        <Box className="page-heading"><Typography component="h1" variant="h4">Search history</Typography><Typography color="text.secondary" sx={{ mt: 0.5 }}>Review and rerun your previous searches.</Typography></Box>
        <Box ref={setFiltersTarget} />
        <SearchHistory controlsTarget={filtersTarget} refreshKey={historyVersion}
          onRun={(query, mode) => { setSelectedSearch({ query, mode, token: crypto.randomUUID() }); setPreview(null); selectTab('search') }} />
      </Stack>
    </Box>
  </Container>
}
