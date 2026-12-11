import { Box, TextField, Typography, type TextFieldProps } from '@mui/material'

type Props = Omit<TextFieldProps, 'label' | 'placeholder'> & {
  label: string
  placeholder?: string
}

export function LabeledInput({ label, placeholder, id, ...props }: Props) {
  const inputId = id ?? `field-${label.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`
  return <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'stretch', minWidth: 0, width: props.fullWidth ? '100%' : undefined }}>
    <Typography component="label" htmlFor={inputId} variant="body2" sx={{ mb: 0.5, fontWeight: 600, textAlign: 'left' }}>
      {label}
    </Typography>
    <TextField {...props} id={inputId} placeholder={placeholder ?? label} />
  </Box>
}
