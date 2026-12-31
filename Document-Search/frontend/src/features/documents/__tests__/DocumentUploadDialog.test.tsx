// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { DocumentUploadDialog } from '../DocumentUploadDialog'
import { importDirectory } from '../directoryImport'

vi.mock('../directoryImport', async importOriginal => {
  const actual = await importOriginal<typeof import('../directoryImport')>()
  return { ...actual, importDirectory: vi.fn() }
})

afterEach(() => { cleanup(); vi.clearAllMocks() })

async function selectAndUpload(result: { accepted: string[]; skipped: number; failed: number; issues: Array<{ path: string; message: string }> }) {
  vi.mocked(importDirectory).mockResolvedValue(result)
  const onClose = vi.fn()
  const onComplete = vi.fn()
  render(<DocumentUploadDialog open onClose={onClose} onComplete={onComplete} onUploadingChange={vi.fn()} />)
  const input = document.body.querySelector('input[type="file"]') as HTMLInputElement
  fireEvent.change(input, { target: { files: [new File(['test'], 'policy.txt', { type: 'text/plain' })] } })
  fireEvent.click(screen.getByRole('button', { name: 'Upload' }))
  await waitFor(() => expect(onComplete).toHaveBeenCalledWith(result))
  return { onClose }
}

describe('upload dialog', () => {
  it('closes after all selected files upload successfully', async () => {
    const { onClose } = await selectAndUpload({ accepted: ['id'], skipped: 0, failed: 0, issues: [] })
    expect(onClose).toHaveBeenCalledOnce()
  })

  it.each([
    { accepted: [], skipped: 1, failed: 0, issues: [{ path: 'policy.txt', message: 'Duplicate' }] },
    { accepted: [], skipped: 0, failed: 1, issues: [{ path: 'policy.txt', message: 'Upload failed' }] },
  ])('stays open when files are skipped or fail', async result => {
    const { onClose } = await selectAndUpload(result)
    expect(onClose).not.toHaveBeenCalled()
  })
})
