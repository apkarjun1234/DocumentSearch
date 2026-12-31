import { ApiError, isSupportedFilename, uploadDocument } from './api'

export type ImportItemStatus = 'pending' | 'uploading' | 'uploaded' | 'skipped' | 'failed'

export type UploadSelection = {
  id: string
  file: File
  relativePath?: string
  status: ImportItemStatus
  message?: string
}

export type ImportSummary = {
  accepted: string[]
  skipped: number
  failed: number
  issues: Array<{ path: string; message: string }>
}

export function selectionFromFile(file: File, relativePath?: string): UploadSelection {
  const browserPath = relativePath ?? file.webkitRelativePath ?? ''
  const normalizedPath = browserPath.replaceAll('\\', '/').split('/').filter(part => part && part !== '.').join('/')
  const safePath = normalizedPath.split('/').some(part => part === '..') ? file.name : normalizedPath
  const path = safePath || file.name
  return {
    id: `${path}\u0000${file.size}\u0000${file.lastModified}`,
    file,
    relativePath: safePath.includes('/') ? safePath : undefined,
    status: 'pending',
  }
}

export async function importDirectory(
  items: UploadSelection[],
  onUpdate: (id: string, status: ImportItemStatus, message?: string) => void,
): Promise<ImportSummary> {
  const report: ImportSummary = { accepted: [], skipped: 0, failed: 0, issues: [] }

  // Keep multipart buffering bounded and reuse the normal upload API and backend validation.
  for (const item of items) {
    const { file, relativePath, id } = item
    const path = relativePath ?? file.name
    if (!isSupportedFilename(file.name.trim())) {
      report.skipped++
      report.issues.push({ path, message: 'Unsupported format.' })
      onUpdate(id, 'skipped', 'Unsupported format.')
      continue
    }
    if (!file.size) {
      report.failed++
      report.issues.push({ path, message: 'The document is empty.' })
      onUpdate(id, 'failed', 'The document is empty.')
      continue
    }

    onUpdate(id, 'uploading')
    try {
      const document = await uploadDocument(file, relativePath)
      report.accepted.push(document.id)
      onUpdate(id, 'uploaded')
    } catch (error) {
      const skipped = error instanceof ApiError && error.code === 'duplicate_document'
      const message = error instanceof Error ? error.message : 'Upload failed.'
      if (skipped) report.skipped++
      else report.failed++
      report.issues.push({ path, message })
      onUpdate(id, skipped ? 'skipped' : 'failed', message)
    }
  }
  if (items.some(item => item.relativePath)) {
    void fetch('/api/v1/audit-logs/import-summary', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ accepted: report.accepted.length, skipped: report.skipped, failed: report.failed }),
    }).then(response => { if (!response.ok) console.warn('Could not record the directory import summary.') })
      .catch(() => console.warn('Could not record the directory import summary.'))
  }
  return report
}
