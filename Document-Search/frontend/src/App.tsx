import { AppBar, Box, ButtonBase, Container, Drawer, List, ListItemButton, ListItemIcon, ListItemText, Stack, SvgIcon, Toolbar, Tooltip, Typography, useMediaQuery, useTheme } from '@mui/material'
import { useEffect, useState, type MouseEvent } from 'react'
import { NotFound } from './components/NotFound'
import { DocumentLibrary } from './features/documents/DocumentLibrary'
import { ServiceStatus } from './features/health/ServiceStatus'
import { SearchWorkspace } from './features/search/SearchWorkspace'
import { ChatPage } from './features/chat/ChatPage'
import { AuditPage } from './features/audit/AuditPage'

type Route = '/dashboard' | '/documents' | '/search' | '/chat' | '/audit'
type CurrentRoute = Route | 'not-found'
const navigationStorageKey = 'docuvault.navigation.collapsed'
const links: { route: Route; label: string; icon: 'dashboard' | 'documents' | 'search' | 'chat' | 'audit' }[] = [
  { route: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
  { route: '/documents', label: 'Documents', icon: 'documents' },
  { route: '/search', label: 'Search', icon: 'search' },
  { route: '/chat', label: 'AI Chat', icon: 'chat' },
  { route: '/audit', label: 'Audit Activity', icon: 'audit' },
]
function NavigationIcon({ name }: { name: 'documents' | 'search' | 'dashboard' | 'menu' | 'close' | 'chat' | 'audit' }) {
  const paths = {
    documents: 'M10 4H3a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h18a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-9l-2-2zm11 14H3V8h18v10z',
    search: 'M15.5 14h-.79l-.28-.27A6.47 6.47 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0A4.5 4.5 0 1 1 14 9.5 4.5 4.5 0 0 1 9.5 14z',
    chat: 'M4 4h16v12H8l-4 4V4z',
    audit: 'M12 3a9 9 0 1 0 9 9h-2a7 7 0 1 1-2-4.9L14 10h7V3l-2.6 2.6A9 9 0 0 0 12 3zm-1 4v6l5 3 1-1.7-4-2.3V7h-2z',
    dashboard: 'M3 3h8v8H3V3zm10 0h8v5h-8V3zm0 7h8v11h-8V10zM3 13h8v8H3v-8z',
    menu: 'M3 6h18v2H3V6zm0 5h18v2H3v-2zm0 5h18v2H3v-2z',
    close: 'M18.3 5.7 16.9 4.3 12 9.2 7.1 4.3 5.7 5.7l4.9 4.9-4.9 4.9 1.4 1.4 4.9-4.9 4.9 4.9 1.4-1.4-4.9-4.9z',
  }
  return <SvgIcon fontSize="small" aria-hidden="true"><path d={paths[name]} /></SvgIcon>
}
function currentRoute(): CurrentRoute {
  const path = window.location.pathname.replace(/\/+$/, '') || '/'
  if (path === '/') return '/dashboard'
  return links.find(item => item.route === path)?.route ?? 'not-found'
}

export function App() {
  const desktop = useMediaQuery(useTheme().breakpoints.up('md'))
  const [route, setRoute] = useState<CurrentRoute>(currentRoute)
  const [collapsed, setCollapsed] = useState(() => {
    try { return window.localStorage.getItem(navigationStorageKey) === 'true' } catch { return false }
  })
  const [drawerOpen, setDrawerOpen] = useState(false)
  useEffect(() => {
    try { window.localStorage.setItem(navigationStorageKey, String(collapsed)) } catch { /* Navigation remains usable when storage is unavailable. */ }
  }, [collapsed])
  useEffect(() => {
    const syncRoute = () => {
      if (window.location.pathname === '/') window.history.replaceState(null, '', `/dashboard${window.location.search}${window.location.hash}`)
      setRoute(currentRoute())
    }
    syncRoute()
    window.addEventListener('popstate', syncRoute)
    return () => window.removeEventListener('popstate', syncRoute)
  }, [])
  function navigate(next: Route) {
    if (window.location.pathname !== next) window.history.pushState(null, '', next)
    setRoute(next); setDrawerOpen(false)
  }
  function follow(event: MouseEvent<HTMLAnchorElement>, next: Route) {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault(); navigate(next)
  }
  const compact = desktop && collapsed
  const navigation = <Box component="nav" className="workspace-nav" aria-label="Main navigation" sx={{ height: '100%', p: 1.25, overflow: 'hidden' }}>
    <Box className="sidebar-waves" aria-hidden="true" />
    <Stack direction="row" alignItems="center" justifyContent="flex-start" sx={{ mb: 2.5, pl: 0.5 }}>
      <Tooltip title={desktop ? (collapsed ? 'Expand navigation' : 'Collapse navigation') : 'Close navigation'}>
        <ButtonBase aria-label={desktop ? (collapsed ? 'Expand navigation' : 'Collapse navigation') : 'Close navigation'}
          aria-expanded={desktop ? !collapsed : drawerOpen} onClick={() => desktop ? setCollapsed(!collapsed) : setDrawerOpen(false)}
          sx={{ borderRadius: 2, textAlign: 'left', '&.Mui-focusVisible': { outline: 2, outlineColor: 'primary.main', outlineOffset: 3 } }}>
          <Stack direction="row" alignItems="center"><Box className="brand-mark" aria-hidden="true">D</Box><Typography aria-hidden={compact} variant="subtitle1" sx={{ overflow: 'hidden', whiteSpace: 'nowrap', maxWidth: compact ? 0 : 150, opacity: compact ? 0 : 1, ml: compact ? 0 : 1.25, transition: 'max-width 220ms ease, opacity 150ms ease, margin 220ms ease' }}>DocuVault</Typography></Stack>
        </ButtonBase>
      </Tooltip>
    </Stack>
    <List className="workspace-nav-list" disablePadding sx={{ mt: 0.5 }}>
      {links.map(item => <Tooltip key={item.route} title={compact ? item.label : ''} placement="right"><ListItemButton component="a" href={item.route} selected={route === item.route} aria-label={item.label} aria-current={route === item.route ? 'page' : undefined} onClick={(event: MouseEvent<HTMLAnchorElement>) => follow(event, item.route)} sx={{ borderRadius: compact ? '50%' : 2, width: compact ? 44 : '100%', height: 44, mx: compact ? 'auto' : 0, mb: 0.5, minHeight: 44, justifyContent: compact ? 'center' : 'flex-start', overflow: 'hidden', px: compact ? 0 : 1.5, '&.Mui-selected': { bgcolor: 'background.paper', color: 'primary.main', boxShadow: '0 3px 16px rgba(0, 76, 34, 0.08)' } }}>
        <ListItemIcon sx={{ minWidth: 20, width: 20, flexShrink: 0, color: 'inherit' }}><NavigationIcon name={item.icon} /></ListItemIcon>
        <ListItemText aria-hidden={compact} primary={item.label} primaryTypographyProps={{ fontWeight: route === item.route ? 700 : 500, noWrap: true }} sx={{ flex: '0 0 auto', overflow: 'hidden', maxWidth: compact ? 0 : 150, opacity: compact ? 0 : 1, ml: compact ? 0 : 1.75, transition: 'max-width 220ms ease, opacity 150ms ease, margin 220ms ease' }} />
      </ListItemButton></Tooltip>)}
    </List>
  </Box>
  return <Box className="workspace-backdrop min-h-screen" sx={{ minHeight: '100vh', display: { xs: 'block', md: 'flex' } }}>
    {desktop ? <Box component="aside" className="workspace-sidebar motion-reduce:transition-none" sx={{ width: collapsed ? 72 : 256, flexShrink: 0, bgcolor: 'action.hover', borderRight: 1, borderColor: 'divider', transition: 'width 220ms ease' }}><Box sx={{ position: 'sticky', top: 0 }}>{navigation}</Box></Box> : <>
      <AppBar className="workspace-mobile-header" position="sticky" color="inherit" elevation={0} sx={{ borderBottom: 1, borderColor: 'divider' }}><Toolbar><Tooltip title="Open navigation"><ButtonBase aria-label="Open navigation" aria-expanded={drawerOpen} onClick={() => setDrawerOpen(true)} sx={{ borderRadius: 2, '&.Mui-focusVisible': { outline: 2, outlineColor: 'primary.main', outlineOffset: 3 } }}><Stack direction="row" spacing={1.25} alignItems="center"><Box className="brand-mark" aria-hidden="true">D</Box><Typography variant="subtitle1">DocuVault</Typography></Stack></ButtonBase></Tooltip></Toolbar></AppBar>
      <Drawer open={drawerOpen} onClose={() => setDrawerOpen(false)} slotProps={{ paper: { sx: { width: 256, bgcolor: 'action.hover' } } }}>{navigation}</Drawer>
    </>}
    <Box sx={{ flex: 1, minWidth: 0 }}><Container maxWidth="xl" disableGutters>
      {route === '/dashboard' ? <ServiceStatus onNavigate={navigate} /> : route === '/documents' ? <DocumentLibrary /> : route === '/search' ? <SearchWorkspace /> : route === '/chat' ? <ChatPage /> : route === '/audit' ? <AuditPage /> : <NotFound onDashboard={() => navigate('/dashboard')} />}
    </Container></Box>
  </Box>
}
