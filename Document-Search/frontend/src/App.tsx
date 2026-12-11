import { AppBar, Box, Container, Tab, Tabs, Toolbar, Typography } from '@mui/material'
import { useState } from 'react'
import { DocumentLibrary } from './features/documents/DocumentLibrary'
import { ServiceStatus } from './features/health/ServiceStatus'
import { SearchPage } from './features/search/SearchPage'

export function App() {
  const [tab, setTab] = useState(0)
  return (
    <>
      <AppBar position="static" color="inherit" elevation={0} sx={{ borderBottom: 1, borderColor: 'divider' }}>
        <Container maxWidth="lg">
          <Toolbar disableGutters sx={{ gap: { xs: 0, sm: 3 }, flexWrap: 'wrap', pt: { xs: 1, sm: 0 } }}>
            <Typography variant="subtitle1" sx={{ fontWeight: 700, width: { xs: '100%', sm: 'auto' }, overflowWrap: 'anywhere' }}>
              Intelligent Document Search
            </Typography>
            <Tabs value={tab} onChange={(_, value: number) => setTab(value)} aria-label="Workspace"
              variant="scrollable" scrollButtons="auto" allowScrollButtonsMobile
              sx={{ maxWidth: '100%', width: { xs: '100%', sm: 'auto' } }}>
              <Tab label="Documents" id="documents-tab" aria-controls="documents-panel" />
              <Tab label="Search" id="search-tab" aria-controls="search-panel" />
              <Tab label="Service status" id="status-tab" aria-controls="status-panel" />
            </Tabs>
          </Toolbar>
        </Container>
      </AppBar>
      {tab === 0
        ? <Box component="main" role="tabpanel" id="documents-panel" aria-labelledby="documents-tab"><DocumentLibrary /></Box>
        : tab === 1
          ? <Box role="tabpanel" id="search-panel" aria-labelledby="search-tab"><SearchPage /></Box>
          : <Box role="tabpanel" id="status-panel" aria-labelledby="status-tab"><ServiceStatus /></Box>}
    </>
  )
}
