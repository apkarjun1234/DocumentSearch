import { Button, Container, Paper, Stack, Typography } from '@mui/material'

export function NotFound({ onDashboard }: { onDashboard: () => void }) {
  return <Container component="main" maxWidth="sm" sx={{ py: { xs: 6, md: 10 }, px: 2 }}>
    <Paper className="workspace-card" variant="outlined" sx={{ p: { xs: 3, sm: 5 }, textAlign: 'center' }}>
      <Stack spacing={2} alignItems="center">
        <Typography color="primary" variant="overline" fontWeight={700}>404</Typography>
        <Typography component="h1" variant="h4">Page not found</Typography>
        <Typography color="text.secondary">The page you are looking for does not exist.</Typography>
        <Button variant="contained" onClick={onDashboard}>Go to dashboard</Button>
      </Stack>
    </Paper>
  </Container>
}
