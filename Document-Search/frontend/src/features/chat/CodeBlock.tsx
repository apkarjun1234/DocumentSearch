import { useEffect, useMemo, useRef, useState } from 'react'
import { Box, Button, SvgIcon, Typography } from '@mui/material'

type TokenKind = 'plain' | 'comment' | 'string' | 'keyword' | 'number' | 'function' | 'property' | 'type' | 'operator' | 'tag'

type Token = {
  kind: TokenKind
  value: string
}

const TOKEN_COLORS: Record<TokenKind, string> = {
  plain: '#E5EFEA',
  comment: '#789488',
  string: '#9ADBA8',
  keyword: '#8EE4C4',
  number: '#F4C98B',
  function: '#93C5FD',
  property: '#B7E4D1',
  type: '#F5B8DA',
  operator: '#A8BDBA',
  tag: '#7CE0B9',
}

const KEYWORDS_BY_FAMILY: Record<string, Set<string>> = {
  js: new Set([
    'async', 'await', 'break', 'case', 'catch', 'class', 'const', 'continue', 'default', 'delete',
    'else', 'export', 'extends', 'false', 'finally', 'for', 'from', 'function', 'if', 'import',
    'in', 'instanceof', 'interface', 'let', 'new', 'null', 'of', 'return', 'switch', 'this',
    'throw', 'true', 'try', 'type', 'typeof', 'undefined', 'var', 'void', 'while', 'yield',
  ]),
  py: new Set([
    'and', 'as', 'assert', 'async', 'await', 'break', 'class', 'continue', 'def', 'del', 'elif',
    'else', 'except', 'False', 'finally', 'for', 'from', 'if', 'import', 'in', 'is', 'lambda',
    'None', 'nonlocal', 'not', 'or', 'pass', 'raise', 'return', 'True', 'try', 'while', 'with',
    'yield',
  ]),
  sql: new Set([
    'ADD', 'ALL', 'ALTER', 'AND', 'AS', 'ASC', 'BETWEEN', 'BY', 'CASE', 'CREATE', 'DELETE',
    'DESC', 'DISTINCT', 'DROP', 'ELSE', 'END', 'FROM', 'GROUP', 'HAVING', 'IN', 'INDEX', 'INNER',
    'INSERT', 'INTO', 'IS', 'JOIN', 'LEFT', 'LIMIT', 'NOT', 'NULL', 'OFFSET', 'ON', 'OR', 'ORDER',
    'OUTER', 'PRIMARY', 'RIGHT', 'SELECT', 'SET', 'TABLE', 'THEN', 'UNION', 'UPDATE', 'VALUES',
    'WHEN', 'WHERE', 'WITH',
  ]),
  shell: new Set([
    'cd', 'do', 'done', 'echo', 'elif', 'else', 'export', 'fi', 'for', 'function', 'if', 'in',
    'local', 'param', 'return', 'set', 'then', 'while', 'Get-Content', 'Get-ChildItem',
    'Select-Object', 'Where-Object', 'Invoke-RestMethod', 'Set-Location',
  ]),
}

const LANGUAGE_ALIASES: Record<string, { label: string; family: 'js' | 'py' | 'sql' | 'shell' | 'json' | 'markup' | 'yaml' | 'plain' }> = {
  js: { label: 'JavaScript', family: 'js' },
  javascript: { label: 'JavaScript', family: 'js' },
  jsx: { label: 'JSX', family: 'js' },
  ts: { label: 'TypeScript', family: 'js' },
  typescript: { label: 'TypeScript', family: 'js' },
  tsx: { label: 'TSX', family: 'js' },
  py: { label: 'Python', family: 'py' },
  python: { label: 'Python', family: 'py' },
  sql: { label: 'SQL', family: 'sql' },
  postgres: { label: 'SQL', family: 'sql' },
  sh: { label: 'Shell', family: 'shell' },
  bash: { label: 'Bash', family: 'shell' },
  shell: { label: 'Shell', family: 'shell' },
  ps1: { label: 'PowerShell', family: 'shell' },
  powershell: { label: 'PowerShell', family: 'shell' },
  json: { label: 'JSON', family: 'json' },
  html: { label: 'HTML', family: 'markup' },
  xml: { label: 'XML', family: 'markup' },
  svg: { label: 'SVG', family: 'markup' },
  yaml: { label: 'YAML', family: 'yaml' },
  yml: { label: 'YAML', family: 'yaml' },
  css: { label: 'CSS', family: 'plain' },
  md: { label: 'Markdown', family: 'plain' },
  markdown: { label: 'Markdown', family: 'plain' },
  text: { label: 'Text', family: 'plain' },
  txt: { label: 'Text', family: 'plain' },
}

const TOKEN_PATTERN = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/|#[^\n]*|--[^\n]*|"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|<\/?[A-Za-z][A-Za-z0-9:-]*|\b\d+(?:\.\d+)?\b|\b[A-Za-z_$][\w$-]*(?=\s*:)|\b[A-Za-z_$][\w$-]*(?=\s*\()|\b[A-Za-z_$][\w$-]*\b|[^\s])/g

function tokenizeLineAware(code: string, family: 'js' | 'py' | 'sql' | 'shell' | 'json' | 'markup' | 'yaml' | 'plain'): Token[] {
  if (family === 'plain') return [{ kind: 'plain', value: code }]
  const tokens: Token[] = []
  let lastIndex = 0
  TOKEN_PATTERN.lastIndex = 0
  let match: RegExpExecArray | null
  while ((match = TOKEN_PATTERN.exec(code)) !== null) {
    if (match.index > lastIndex) {
      tokens.push({ kind: 'plain', value: code.slice(lastIndex, match.index) })
    }
    const raw = match[0]
    let kind: TokenKind = 'plain'

    if (
      (raw.startsWith('//') && (family === 'js' || family === 'json')) ||
      (raw.startsWith('/*') && (family === 'js' || family === 'sql')) ||
      (raw.startsWith('#') && (family === 'py' || family === 'shell' || family === 'yaml')) ||
      (raw.startsWith('--') && family === 'sql')
    ) {
      kind = 'comment'
    } else if (
      raw.startsWith('"') ||
      raw.startsWith("'") ||
      raw.startsWith('`')
    ) {
      if (family === 'json' && raw.startsWith('"')) {
        const after = code.slice(match.index + raw.length).trimStart()
        kind = after.startsWith(':') ? 'property' : 'string'
      } else {
        kind = 'string'
      }
    } else if (family === 'markup' && (raw.startsWith('<') && raw.length > 1)) {
      kind = 'tag'
    } else if (/^\d/.test(raw)) {
      kind = 'number'
    } else if (family === 'yaml' && /^[A-Za-z_$][\w$-]*$/.test(raw)) {
      const after = code.slice(match.index + raw.length)
      kind = after.startsWith(':') ? 'property' : raw === 'true' || raw === 'false' || raw === 'null' ? 'keyword' : 'plain'
    } else if (family === 'json' && (raw === 'true' || raw === 'false' || raw === 'null')) {
      kind = 'keyword'
    } else if (family === 'sql' && KEYWORDS_BY_FAMILY.sql.has(raw.toUpperCase())) {
      kind = 'keyword'
    } else if ((family === 'js' || family === 'py' || family === 'shell') && KEYWORDS_BY_FAMILY[family].has(raw)) {
      kind = 'keyword'
    } else if (/^[A-Za-z_$][\w$-]*$/.test(raw)) {
      const after = code.slice(match.index + raw.length)
      if (after.startsWith('(') && (family === 'js' || family === 'py' || family === 'sql')) kind = 'function'
      else if (family === 'js' && /^[A-Z]/.test(raw)) kind = 'type'
      else kind = 'plain'
    } else if (/^[=+\-*/<>!&|?:;.,()[\]{}]+$/.test(raw)) {
      kind = 'operator'
    }

    tokens.push({ kind, value: raw })
    lastIndex = match.index + raw.length
  }
  if (lastIndex < code.length) {
    tokens.push({ kind: 'plain', value: code.slice(lastIndex) })
  }
  return tokens
}

function CopyGlyph({ copied }: { copied: boolean }) {
  return <SvgIcon sx={{ fontSize: 14 }}>
    {copied
      ? <path d="M9 16.17 4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z" />
      : <path d="M16 1H4c-1.1 0-2 .9-2 2v14h2V3h12zm3 4H8c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h11c1.1 0 2-.9 2-2V7c0-1.1-.9-2-2-2zm0 16H8V7h11z" />}
  </SvgIcon>
}

export function CodeBlock({ language, code }: { language?: string; code: string }) {
  const [copied, setCopied] = useState(false)
  const resetTimer = useRef<number | null>(null)
  const normalized = (language ?? '').trim().toLowerCase()
  const meta = LANGUAGE_ALIASES[normalized] ?? {
    label: normalized ? normalized.toUpperCase() : 'Code',
    family: 'plain' as const,
  }
  const cleanCode = code.replace(/\n$/, '')
  const tokens = useMemo(() => tokenizeLineAware(cleanCode, meta.family), [cleanCode, meta.family])

  useEffect(() => () => {
    if (resetTimer.current !== null) window.clearTimeout(resetTimer.current)
  }, [])

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(cleanCode)
      setCopied(true)
      if (resetTimer.current !== null) window.clearTimeout(resetTimer.current)
      resetTimer.current = window.setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  return <Box
    sx={{
      my: 1.5,
      borderRadius: 2.5,
      overflow: 'hidden',
      bgcolor: '#0D1C17',
      border: '1px solid rgba(142, 228, 196, 0.14)',
      boxShadow: '0 8px 24px -18px rgba(3, 42, 32, 0.45)',
      maxWidth: '100%',
    }}
  >
    <Box
      sx={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        px: 1.5,
        py: 0.65,
        bgcolor: 'rgba(255, 255, 255, 0.04)',
        borderBottom: '1px solid rgba(255, 255, 255, 0.07)',
      }}
    >
      <Typography
        variant="caption"
        sx={{
          fontFamily: 'var(--docuvault-mono, ui-monospace, Consolas, monospace)',
          fontSize: '0.72rem',
          fontWeight: 600,
          letterSpacing: '0.02em',
          color: '#A8C3B8',
        }}
      >
        {meta.label}
      </Typography>
      <Button
        size="small"
        onClick={() => void handleCopy()}
        startIcon={<CopyGlyph copied={copied} />}
        aria-label={copied ? 'Code copied' : 'Copy code'}
        sx={{
          minHeight: 26,
          px: 1,
          py: 0.2,
          borderRadius: 1.5,
          fontSize: '0.72rem',
          fontWeight: 600,
          color: copied ? '#8EE4C4' : '#C9DCD4',
          bgcolor: copied ? 'rgba(142, 228, 196, 0.12)' : 'transparent',
          '&:hover': { bgcolor: 'rgba(255, 255, 255, 0.09)', color: '#FFFFFF' },
          '& .MuiButton-startIcon': { mr: 0.5 },
        }}
      >
        {copied ? 'Copied' : 'Copy'}
      </Button>
    </Box>
    <Box
      component="pre"
      sx={{
        m: 0,
        p: 1.75,
        overflowX: 'auto',
        fontSize: '0.84rem',
        lineHeight: 1.65,
        fontFamily: 'var(--docuvault-mono, ui-monospace, SFMono-Regular, Consolas, monospace)',
        color: TOKEN_COLORS.plain,
        '& code': {
          fontFamily: 'inherit',
          whiteSpace: 'pre',
        },
      }}
    >
      <code>
        {tokens.map((token, index) => (
          token.kind === 'plain'
            ? token.value
            : <span key={index} style={{ color: TOKEN_COLORS[token.kind] }}>{token.value}</span>
        ))}
      </code>
    </Box>
  </Box>
}
