import { ApiError, isSupportedFilename, uploadDocument } from './api'

export type ImportSummary = {
  accepted: string[]
  skipped: number
  failed: number
  issues: Array<{ path: string; message: string }>
}

export async function importDirectory(
  files: File[],
  onProgress: (completed: number) => void,
  preserveRelativePath = true,
): Promise<ImportSummary> {
  const report: ImportSummary = { accepted: [], skipped: 0, failed: 0, issues: [] }

  // One request at a time keeps multipart buffering bounded and uses normal upload limits.
  for (const [index, file] of files.entries()) {
    const path = file.webkitRelativePath || file.name
    if (!isSupportedFilename(file.name.trim())) {
      report.skipped++
      report.issues.push({ path, message: 'Unsupported format.' })
    } else {
      try {
        if (!file.size) throw new Error('The document is empty.')
        const document = await uploadDocument(file, preserveRelativePath ? path : undefined)
        report.accepted.push(document.id)
      } catch (error) {
        if (error instanceof ApiError && error.code === 'duplicate_document') {
          report.skipped++
        } else {
          report.failed++
        }
        report.issues.push({
          path,
          message: error instanceof Error ? error.message : 'Upload failed.',
        })
      }
    }
    onProgress(index + 1)
  }
  return report
}
